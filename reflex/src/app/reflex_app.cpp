// =============================================================================
// reflex_app.cpp - the logic thread and the command handler (see reflex_app.h)
// =============================================================================
#include "reflex_app.h"

#include <chrono>

#include "../core/clock.h"
#include "../core/floor_detector.h"
#include "../core/log.h"
#include "../core/protocol.h"
#include "../core/tof_policy.h"

namespace sw {

namespace {
std::optional<int> opt_mm(int mm) { return mm >= 0 ? std::optional<int>(mm) : std::nullopt; }
}  // namespace

ReflexApp::ReflexApp(const Settings& s, std::unique_ptr<SensorSource> sensors, std::unique_ptr<AudioPlayer> audio,
                     std::unique_ptr<Ipc> ipc, bool log_latency)
    : s_(s),
      sensors_(std::move(sensors)),
      audio_(std::move(audio)),
      ipc_(std::move(ipc)),
      log_latency_(log_latency),
      sensor_log_(s.log) {}

ReflexApp::~ReflexApp() { stop(); }

bool ReflexApp::start(std::string* error) {
    // Synthesise the P0 beeps once, at the device's real sample rate.
    int rate = audio_->rate();
    double vol = s_.audio.beep_volume;
    beep_left_ = make_side_beep(Channel::Left, vol, rate);
    beep_right_ = make_side_beep(Channel::Right, vol, rate);
    beep_drop_ = make_drop_beep(vol, rate);
    beep_obstacle_ = make_obstacle_beep(vol, rate);

    // Latency = time the first period of a beep reached the sink minus the
    // time the triggering sensor reading was taken.
    audio_->set_first_write_hook([this](const AudioItem& it, int64_t t_write_ns) {
        if (it.sensor_t_ns <= 0) return;
        double ms = static_cast<double>(t_write_ns - it.sensor_t_ns) / 1e6;
        latency_.add(ms);
        if (log_latency_) logf("latency", "%s sensor->ALSA write %.2f ms", it.label.c_str(), ms);
    });
    audio_->start();

    if (!ipc_->start([this](const std::string& t) { on_command(t); }, error)) return false;
    logf("reflex", "IPC: %s", ipc_->describe().c_str());

    // Per-sensor CSV logs (before the logic thread starts: only that thread writes to them).
    if (s_.log.enabled) {
        std::string log_err;
        if (sensor_log_.open(&log_err))
            logf("log", "sensor logs: %s/{tof_left,tof_right,sonar}.csv", sensor_log_.run_dir().c_str());
        else
            logf("log", "sensor logging off: %s", log_err.c_str());  // not fatal: beeps work without it
    }

    running_ = true;
    logic_thread_ = std::thread([this] { logic_loop(); });
    if (!sensors_->start(hub_, error)) return false;
    if (s_.sonar_hw.mode == "floor")
        logf("reflex", "sensors: %s; sonar = floor monitor, calibration: stand still for %.1f s",
             sensors_->name().c_str(), s_.floor.calib_ms / 1000.0);
    else
        logf("reflex", "sensors: %s; sonar = front guard, beep under %d mm", sensors_->name().c_str(),
             s_.front.close_mm);
    return true;
}

void ReflexApp::stop() {
    if (sensors_) sensors_->stop();
    running_ = false;
    hub_.notifier.notify();
    if (logic_thread_.joinable()) logic_thread_.join();
    sensor_log_.flush();  // the last <1 s of rows
    sensor_log_.close();
    if (ipc_) ipc_->stop();
    if (audio_) audio_->stop();
}

void ReflexApp::beep(PcmPtr pcm, const char* sensor, int mm, int64_t sensor_t_ns) {
    if (!beeps_on_) return;  // "safety off": the rule still runs and logs, but nothing is played
    AudioItem it;
    it.priority = 0;
    it.pcm = std::move(pcm);
    it.t_wall = mono_to_wall(sensor_t_ns);
    it.ttl_ms = s_.audio.beep_ttl_ms;
    it.sensor_t_ns = sensor_t_ns;
    it.label = std::string("beep:") + sensor;
    audio_->submit(std::move(it));
    ipc_->publish(beep_event(sensor, opt_mm(mm), mono_to_wall(sensor_t_ns)));
}

void ReflexApp::logic_loop() {
    TofBeepPolicy left(s_.tof), right(s_.tof);
    // The HC-SR04 runs ONE of two rules, chosen by sonar.mode (D51): the front guard (default)
    // reuses the side-ToF rule with its own thresholds; the floor monitor is kept for mode=floor.
    const bool front_mode = s_.sonar_hw.mode != "floor";
    TofBeepPolicy front(s_.front);
    FloorDetector floor(s_.floor);
    struct Track {
        const char* name;
        Mailbox* mb;
        uint64_t seq;
        int64_t last_pub_ns;
    };
    Track tracks[3] = {{"tof_left", &hub_.tof_left, 0, 0},
                       {"tof_right", &hub_.tof_right, 0, 0},
                       {"sonar", &hub_.sonar, 0, 0}};
    // Range events are rate-limited: at most range_hz per sensor (default 10 Hz,
    // i.e. one every 100 ms). The world model does not need 30 Hz and it keeps
    // the Python side's work small.
    const int64_t min_gap_ns = s_.ipc.range_hz > 0 ? static_cast<int64_t>(1e9 / s_.ipc.range_hz) : 0;
    uint64_t seen = 0;

    while (running_) {
        seen = hub_.notifier.wait(seen, std::chrono::milliseconds(100));
        if (!beeps_on_) {  // safety off: nothing is announced, so nothing counts as announced
            left.rearm();
            right.rearm();
            front.rearm();
        }
        if (recalibrate_.exchange(false)) {
            if (front_mode) {
                logf("floor", "recalibrate ignored: sonar is in front mode (no floor baseline)");
            } else {
                floor.start_calibration(mono_ms());
                logf("floor", "recalibrating: stand still for %.1f s", s_.floor.calib_ms / 1000.0);
                ipc_->publish(floor_event("unknown", std::nullopt, std::nullopt, wall_s()));
            }
        }
        for (int i = 0; i < 3; ++i) {
            Track& tr = tracks[i];
            Reading r = tr.mb->get();
            if (r.seq == tr.seq) continue;  // nothing new from this sensor
            tr.seq = r.seq;
            int64_t now_ms = r.t_ns / 1000000;

            if (r.t_ns - tr.last_pub_ns >= min_gap_ns) {
                tr.last_pub_ns = r.t_ns;
                ipc_->publish(range_event(tr.name, opt_mm(r.mm), mono_to_wall(r.t_ns)));
            }

            const double t_wall = mono_to_wall(r.t_ns);
            const auto log_sensor = static_cast<SensorLog::Sensor>(i);  // same order as tracks[]

            if (i < 2) {  // side ToFs
                TofBeepPolicy& pol = (i == 0) ? left : right;
                auto res = pol.update(r.mm, now_ms);
                sensor_log_.write(log_sensor, t_wall, r.mm, res.median_mm,
                                  res.median_mm >= 0 && res.median_mm < s_.tof.close_mm, res.beep, now_ms);
                if (res.beep) {
                    logf("tof", "BEEP %s: median %d mm < %d mm", tr.name, res.median_mm, s_.tof.close_mm);
                    beep(i == 0 ? beep_left_ : beep_right_, tr.name, res.median_mm, r.t_ns);
                }
                continue;
            }

            if (front_mode) {  // HC-SR04 front guard (D51)
                auto res = front.update(r.mm, now_ms);
                sensor_log_.write(log_sensor, t_wall, r.mm, res.median_mm,
                                  res.median_mm >= 0 && res.median_mm < s_.front.close_mm, res.beep, now_ms);
                if (res.beep) {
                    logf("front", "BEEP sonar: median %d mm < %d mm", res.median_mm, s_.front.close_mm);
                    beep(beep_obstacle_, tr.name, res.median_mm, r.t_ns);
                }
                continue;
            }

            // HC-SR04 floor monitor (mode=floor, D47)
            FloorUpdate u = floor.update(r.mm, now_ms);
            sensor_log_.write(log_sensor, t_wall, r.mm, u.median_mm.value_or(-1), u.state == FloorState::Drop || u.state == FloorState::Obstacle, u.beep,
                              now_ms);
            if (u.calibrated_now) logf("floor", "baseline %d mm (flat floor slant range)", *u.baseline_mm);
            if (u.calib_failed) logf("floor", "calibration failed: < %.0f%% valid echoes, retrying",
                                     s_.floor.calib_min_valid * 100);
            if (u.state_changed) {
                logf("floor", "state -> %s (median %s, delta %s)", to_string(u.state),
                     u.median_mm ? std::to_string(*u.median_mm).c_str() : "-",
                     u.delta_mm ? std::to_string(*u.delta_mm).c_str() : "-");
                ipc_->publish(floor_event(to_string(u.state), u.baseline_mm, u.delta_mm, mono_to_wall(r.t_ns)));
            }
            if (u.beep) {
                logf("floor", "BEEP %s", to_string(u.state));
                beep(u.state == FloorState::Drop ? beep_drop_ : beep_obstacle_, "sonar", u.median_mm.value_or(-1),
                     r.t_ns);
            }
        }
    }
}

PcmPtr ReflexApp::get_clip(const std::string& id) {
    std::lock_guard<std::mutex> lock(clip_mutex_);
    auto it = clip_cache_.find(id);
    if (it != clip_cache_.end()) return it->second;
    std::string path = s_.audio.clips_dir + "/" + id + ".wav";
    std::string err;
    PcmPtr pcm = load_wav(path, audio_->rate(), &err);
    if (!pcm) {
        logf("ipc", "clip '%s' not available (%s), skipped", id.c_str(), err.c_str());
        return nullptr;  // not cached: the file may be generated later
    }
    clip_cache_[id] = pcm;  // keep in RAM: the next use costs no disk access
    return pcm;
}

void ReflexApp::on_command(const std::string& text) {
    Command c = parse_command(text, s_.ipc.default_ttl_ms);
    switch (c.type) {
        case CmdType::Invalid:
            logf("ipc", "ignored command: %s", c.error.c_str());
            break;
        case CmdType::Alert: {
            PcmPtr pcm;
            std::string label;
            if (!c.clip.empty()) {
                pcm = get_clip(c.clip);
                label = "clip:" + c.clip;
            } else {
                std::string err;
                pcm = load_wav(c.wav, audio_->rate(), &err);  // not cached: TTS files get overwritten
                if (!pcm) logf("ipc", "wav '%s' not playable (%s), skipped", c.wav.c_str(), err.c_str());
                label = "wav:" + c.wav;
            }
            if (!pcm) break;
            AudioItem it;
            it.priority = c.priority;
            it.pcm = pcm;
            it.t_wall = c.t > 0 ? c.t : wall_s();
            it.ttl_ms = c.ttl_ms;
            it.label = label;
            SubmitResult r = audio_->submit(std::move(it));
            logf("ipc", "alert P%d %s -> %s", c.priority, label.c_str(), to_string(r));
            break;
        }
        case CmdType::Mute:
            audio_->set_muted(c.mute_on);
            logf("ipc", "mute %s (P1/P2 only; P0 beeps always play)", c.mute_on ? "on" : "off");
            break;
        case CmdType::Beeps:
            beeps_on_ = c.beeps_on;
            logf("ipc", "range-sensor beeps %s", c.beeps_on ? "ON" : "OFF (safety off)");
            break;
        case CmdType::Recalibrate:
            recalibrate_ = true;
            hub_.notifier.notify();  // wake the logic thread now
            break;
        case CmdType::Ping:
            ipc_->publish(pong_event(c.id, wall_s()));
            break;
    }
}

}  // namespace sw
