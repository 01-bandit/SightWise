// =============================================================================
// main.cpp - sw-reflex entry point: command line, config, run modes
//
// sw-reflex is the C++ "reflex layer" of the SightWise glasses (decision D31):
// it reads the two side VL53L0X ToF sensors and the floor-facing HC-SR04, beeps
// within milliseconds when something is too close, and is the ONLY program that
// plays audio: the Python side sends spoken alerts to it over ZeroMQ and the
// arbiter decides what plays when (P0 beep > P1 hazard > P2 info).
//
// Modes:
//   sw-reflex                    normal service mode (real sensors)
//   sw-reflex --fake             simulated sensors (built-in timeline or --scenario)
//   sw-reflex --sensors-only     print readings + rates, no audio/IPC (bring-up)
//   sw-reflex --selftest         audio-only test: beeps, then P1 interrupts P2
//   sw-reflex --latency-log 60   run 60 s, log sensor->ALSA latency per beep, print p50/p95
// Options: --config FILE, --set section.key=value (repeatable), --audio-device DEV,
//   --no-ipc, --scenario FILE, --duration SECONDS, --help
// =============================================================================
#include <unistd.h>

#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include "../core/clock.h"
#include "../core/config.h"
#include "../core/log.h"
#include "../core/pcm.h"
#include "../core/scenario.h"
#include "../hw/audio_sink.h"
#include "../hw/gpio.h"
#include "../hw/ipc.h"
#include "../hw/sensors.h"
#include "audio_player.h"
#include "reflex_app.h"

using namespace sw;

namespace {

std::atomic<bool> g_stop{false};
void on_signal(int) { g_stop = true; }  // SIGINT (Ctrl-C) / SIGTERM (systemctl stop)

struct Args {
    bool fake = false, sensors_only = false, selftest = false, no_ipc = false, help = false;
    double latency_s = 0, duration_s = 0;
    std::string config, scenario, audio_device;
    std::vector<std::string> sets;
};

void usage() {
    std::printf(
        "usage: sw-reflex [--fake] [--sensors-only | --selftest | --latency-log SECONDS]\n"
        "                 [--config FILE] [--set section.key=value ...] [--audio-device DEV]\n"
        "                 [--scenario FILE] [--no-ipc] [--duration SECONDS]\n"
        "  --fake            simulated sensors (scripted timeline, see reflex/scenarios/)\n"
        "  --sensors-only    print sensor readings and rates (no audio, no IPC)\n"
        "  --selftest        play beeps, then a P2 clip interrupted by a P1 clip\n"
        "  --latency-log S   run S seconds, log sensor->ALSA write latency, print p50/p95\n"
        "  --audio-device D  ALSA device, or 'null', or 'file:/path/out.wav'\n"
        "  --duration S      exit after S seconds (testing)\n");
}

bool parse_args(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        auto need = [&](const char* what) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "%s needs %s\n", k.c_str(), what);
                return nullptr;
            }
            return argv[++i];
        };
        const char* v = nullptr;
        if (k == "--fake") a.fake = true;
        else if (k == "--sensors-only") a.sensors_only = true;
        else if (k == "--selftest") a.selftest = true;
        else if (k == "--no-ipc") a.no_ipc = true;
        else if (k == "--help" || k == "-h") a.help = true;
        else if (k == "--latency-log") { if (!(v = need("seconds"))) return false; a.latency_s = std::atof(v); }
        else if (k == "--duration") { if (!(v = need("seconds"))) return false; a.duration_s = std::atof(v); }
        else if (k == "--config") { if (!(v = need("a path"))) return false; a.config = v; }
        else if (k == "--scenario") { if (!(v = need("a path"))) return false; a.scenario = v; }
        else if (k == "--audio-device") { if (!(v = need("a device"))) return false; a.audio_device = v; }
        else if (k == "--set") { if (!(v = need("section.key=value"))) return false; a.sets.push_back(v); }
        else {
            std::fprintf(stderr, "unknown option %s\n", k.c_str());
            return false;
        }
    }
    return true;
}

std::string exe_dir() {
    char buf[4096];
    ssize_t n = readlink("/proc/self/exe", buf, sizeof buf - 1);
    if (n <= 0) return ".";
    buf[n] = '\0';
    std::string p(buf);
    return p.substr(0, p.find_last_of('/'));
}

bool file_exists(const std::string& p) { return std::ifstream(p).good(); }

bool is_raspberry_pi() {
    std::ifstream f("/proc/device-tree/model");
    std::string model;
    std::getline(f, model);
    return model.find("Raspberry Pi") != std::string::npos;
}

// The Pi's preferred output (D52): first "sightwise_out", the PipeWire output
// that copies every sound to the jack (wearer) AND the Bluetooth speaker
// (panel); if PipeWire is not running (e.g. sw-reflex started before the
// desktop login), the headphone jack directly. The beeps never depend on
// Bluetooth or on PipeWire being up.
const char* kPiAudioChain = "pipewire:NODE=sightwise_out|plughw:Headphones";

std::unique_ptr<AudioSink> open_one_audio(std::string dev, const AudioParams& ap, bool last);

// Picks the audio sink. ap.device may be a chain "devA|devB|...": each device is
// tried in order and the first one that opens wins ('|' because ALSA device
// names already use ',' for their own arguments, e.g. pipewire:NODE=x,ROLE=y).
// If none opens we fall back to the null sink (no sound, but the program runs).
std::unique_ptr<AudioSink> open_audio(const AudioParams& ap) {
    std::string chain = ap.device;
    if (chain == "auto") chain = is_raspberry_pi() ? kPiAudioChain : "default";
    std::vector<std::string> devs;
    for (size_t start = 0;;) {                 // split on '|'
        size_t bar = chain.find('|', start);
        devs.push_back(chain.substr(start, bar - start));
        if (bar == std::string::npos) break;
        start = bar + 1;
    }
    for (size_t i = 0; i < devs.size(); ++i) {
        bool last = (i + 1 == devs.size());
        if (auto sink = open_one_audio(devs[i], ap, last)) return sink;
        logf("audio", "trying the next device in the chain: %s", devs[i + 1].c_str());
    }
    return nullptr;  // not reached: the last device always returns a sink
}

// Opens ONE device: explicit null/file, else ALSA. Returns nullptr when ALSA
// fails and this is not the last device (so the caller tries the next one);
// the last device falls back to the null sink instead.
std::unique_ptr<AudioSink> open_one_audio(std::string dev, const AudioParams& ap, bool last) {
    std::unique_ptr<AudioSink> sink;
    std::string err;
    if (dev == "null") {
        sink = make_null_sink("", ap.period_us);
    } else if (dev.rfind("file:", 0) == 0) {
        sink = make_null_sink(dev.substr(5), ap.period_us);
    } else if (alsa_available()) {
        // "alsa:NAME" forces ALSA device NAME (e.g. alsa:null = ALSA's silent
        // null plugin, which runs the real ALSA code path without sound).
        if (dev.rfind("alsa:", 0) == 0) dev = dev.substr(5);
        sink = make_alsa_sink(dev, ap.period_us, ap.buffer_periods);
        if (!sink->open(ap.rate, &err)) {
            logf("audio", "ALSA open failed: %s%s", err.c_str(),
                 last ? " -> using the null sink (no sound)" : "");
            sink.reset();
            if (!last) return nullptr;   // let open_audio() try the next device
        } else {
            return sink;
        }
    } else {
        logf("audio", "built without ALSA -> using the null sink (no sound)");
    }
    if (!sink) sink = make_null_sink("", ap.period_us);
    sink->open(ap.rate, &err);
    return sink;
}

// ---------------------------------------------------------------- --selftest
int run_selftest(const Settings& s) {
    auto player = std::make_unique<AudioPlayer>(open_audio(s.audio));
    logf("selftest", "audio sink: %s", player->describe().c_str());
    player->start();
    int rate = player->rate();
    double vol = s.audio.beep_volume;
    int failures = 0;

    auto item = [&](int prio, PcmPtr pcm, const char* label) {
        AudioItem it;
        it.priority = prio;
        it.pcm = std::move(pcm);
        it.t_wall = wall_s();
        it.ttl_ms = 3000;
        it.label = label;
        return it;
    };
    // A clip from data/clips if present, otherwise a synthetic stand-in.
    auto clip_or_tone = [&](const char* id, std::vector<Tone> tones) {
        std::string err;
        PcmPtr p = load_wav(s.audio.clips_dir + "/" + id + ".wav", rate, &err);
        if (p) return p;
        logf("selftest", "clip %s not found (%s): using a synthetic tone instead", id, err.c_str());
        return make_beep_pattern(tones, Channel::Both, vol * 0.6, rate);
    };

    logf("selftest", "1) P0 beeps: left ear, right ear, drop pattern, obstacle pattern");
    player->submit(item(0, make_side_beep(Channel::Left, vol, rate), "beep:left"));
    player->submit(item(0, make_side_beep(Channel::Right, vol, rate), "beep:right"));
    player->submit(item(0, make_drop_beep(vol, rate), "beep:drop"));
    player->submit(item(0, make_obstacle_beep(vol, rate), "beep:obstacle"));
    player->wait_idle(5000);
    std::this_thread::sleep_for(std::chrono::milliseconds(300));

    logf("selftest", "2) P2 info clip, interrupted after 0.6 s by a P1 hazard clip");
    int interrupted_before = player->interrupted();
    PcmPtr info = clip_or_tone("selftest_info", {{500, 400, 100}, {600, 400, 100}, {500, 400, 100}, {600, 400, 100}, {500, 400, 0}});
    PcmPtr hazard = clip_or_tone("selftest_hazard", {{900, 150, 60}, {900, 150, 60}, {900, 150, 0}});
    player->submit(item(2, info, "clip:selftest_info"));
    std::this_thread::sleep_for(std::chrono::milliseconds(600));
    SubmitResult r = player->submit(item(1, hazard, "clip:selftest_hazard"));
    if (r != SubmitResult::Preempt) { logf("selftest", "FAIL: P1 did not preempt (%s)", to_string(r)); ++failures; }
    player->wait_idle(5000);
    if (player->interrupted() != interrupted_before + 1) {
        logf("selftest", "FAIL: expected exactly one interruption");
        ++failures;
    }

    logf("selftest", "3) mute: P2 must be dropped, P0 must still play");
    player->set_muted(true);
    if (player->submit(item(2, info, "clip:muted_info")) != SubmitResult::DroppedMuted) {
        logf("selftest", "FAIL: P2 played while muted");
        ++failures;
    }
    if (player->submit(item(0, make_side_beep(Channel::Both, vol, rate), "beep:while_muted")) == SubmitResult::DroppedMuted) {
        logf("selftest", "FAIL: P0 was muted");
        ++failures;
    }
    player->wait_idle(3000);
    player->set_muted(false);
    player->stop();
    logf("selftest", "%s (played %d, interrupted %d)", failures ? "FAILED" : "PASSED", player->played(),
         player->interrupted());
    return failures ? 1 : 0;
}

// ------------------------------------------------------------ --sensors-only
int run_sensors_only(const Settings& s, std::unique_ptr<SensorSource> sensors, double duration_s) {
    SensorHub hub;
    std::string err;
    if (!sensors->start(hub, &err)) {
        logf("sensors", "start failed: %s", err.c_str());
        return 1;
    }
    (void)s;
    Mailbox* mbs[3] = {&hub.tof_left, &hub.tof_right, &hub.sonar};
    uint64_t last_seq[3] = {0, 0, 0};
    double rate[3] = {0, 0, 0};
    auto t_start = std::chrono::steady_clock::now();
    auto t_rate = t_start;
    int tick = 0;
    auto fmt = [](int mm) {
        char b[16];
        if (mm < 0) std::snprintf(b, sizeof b, " none");
        else std::snprintf(b, sizeof b, "%5d", mm);
        return std::string(b);
    };
    while (!g_stop) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        auto now = std::chrono::steady_clock::now();
        Reading r[3];
        for (int i = 0; i < 3; ++i) r[i] = mbs[i]->get();
        if (++tick % 10 == 0) {  // once a second: readings per second per sensor
            double dt = std::chrono::duration<double>(now - t_rate).count();
            for (int i = 0; i < 3; ++i) {
                rate[i] = (r[i].seq - last_seq[i]) / dt;
                last_seq[i] = r[i].seq;
            }
            t_rate = now;
        }
        logf("sensors", "tof_left=%s tof_right=%s sonar=%s mm   rate %.1f / %.1f / %.1f Hz", fmt(r[0].mm).c_str(),
             fmt(r[1].mm).c_str(), fmt(r[2].mm).c_str(), rate[0], rate[1], rate[2]);
        if (duration_s > 0 && std::chrono::duration<double>(now - t_start).count() >= duration_s) break;
    }
    sensors->stop();
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    Args a;
    if (!parse_args(argc, argv, a)) { usage(); return 2; }
    if (a.help) { usage(); return 0; }
    std::signal(SIGINT, on_signal);
    std::signal(SIGTERM, on_signal);

    // ----- configuration: defaults -> reflex.ini -> --set / CLI flags -----
    Config cfg;
    std::string err;
    std::string cfg_path = a.config;
    if (cfg_path.empty()) {
        for (const std::string& p : {std::string("reflex.ini"), std::string("reflex/reflex.ini"),
                                     exe_dir() + "/../reflex.ini", exe_dir() + "/reflex.ini"})
            if (file_exists(p)) { cfg_path = p; break; }
    }
    if (!cfg_path.empty()) {
        if (!cfg.load_file(cfg_path, &err)) { logf("reflex", "config error: %s", err.c_str()); return 2; }
        logf("reflex", "config: %s", cfg_path.c_str());
    } else {
        logf("reflex", "no reflex.ini found, using built-in defaults");
    }
    for (const auto& kv : a.sets)
        if (!cfg.set(kv, &err)) { logf("reflex", "%s", err.c_str()); return 2; }
    if (!a.audio_device.empty()) cfg.set("audio.device=" + a.audio_device, nullptr);
    if (a.no_ipc) cfg.set("ipc.enabled=false", nullptr);
    std::vector<std::string> unknown;
    Settings s = settings_from(cfg, &unknown);
    for (const auto& k : unknown) logf("reflex", "warning: unknown config key '%s' (typo?)", k.c_str());

    logf("reflex", "sw-reflex starting. backends: gpiod=%s alsa=%s zmq=%s",
         GpioRequest::available() ? "yes" : "no", alsa_available() ? "yes" : "no", zmq_available() ? "yes" : "no");

    if (a.selftest) return run_selftest(s);

    // ----- sensors -----
    std::unique_ptr<SensorSource> sensors;
    if (a.fake) {
        Scenario sc;
        const char* builtin = s.sonar_hw.mode == "floor" ? Scenario::builtin_floor_text() : Scenario::builtin_text();
        bool ok = a.scenario.empty() ? sc.parse(builtin, &err) : sc.load_file(a.scenario, &err);
        if (!ok) { logf("reflex", "%s", err.c_str()); return 2; }
        sensors = make_fake_sensors(sc, s);
    } else {
        sensors = make_real_sensors(s);
    }
    if (a.sensors_only) return run_sensors_only(s, std::move(sensors), a.duration_s);

    // ----- audio + IPC -----
    auto player = std::make_unique<AudioPlayer>(open_audio(s.audio));
    logf("reflex", "audio: %s", player->describe().c_str());
    std::unique_ptr<Ipc> ipc;
    if (s.ipc.enabled && zmq_available()) ipc = make_zmq_ipc(s.ipc.cmd_endpoint, s.ipc.evt_endpoint);
    if (!ipc) {
        if (s.ipc.enabled) logf("reflex", "built without ZeroMQ -> no-IPC mode");
        ipc = make_null_ipc();
    }

    ReflexApp app(s, std::move(sensors), std::move(player), std::move(ipc), a.latency_s > 0);
    if (!app.start(&err)) {
        logf("reflex", "start failed: %s", err.c_str());
        app.stop();
        return 1;
    }

    double run_s = a.latency_s > 0 ? a.latency_s : a.duration_s;
    auto t0 = std::chrono::steady_clock::now();
    while (!g_stop) {
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        if (run_s > 0 && std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() >= run_s) break;
    }
    logf("reflex", "stopping");
    app.stop();
    logf("reflex", "beep latency (sensor timestamp -> ALSA write): %s", app.latency().summary().c_str());
    return 0;
}
