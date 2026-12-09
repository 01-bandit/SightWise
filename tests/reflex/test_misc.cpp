// =============================================================================
// test_misc.cpp - unit tests for config, scenario, PCM/WAV, sonar math, percentile
// =============================================================================
#include <cstdio>
#include <unistd.h>

#include "check.h"
#include "config.h"
#include "latency.h"
#include "pcm.h"
#include "scenario.h"
#include "sonar_math.h"

using namespace sw;

TEST(config_ini_and_overrides) {
    Config c;
    std::string err;
    CHECK(c.load_string("# comment\n[tof]\nclose_mm = 450 ; inline\nleft_addr=0x30\n[floor]\ndrop_mm=250\n"
                        "[audio]\ndevice = plughw:Headphones\n",
                        &err));
    CHECK(c.set("floor.drop_mm=300", &err));
    CHECK(!c.set("nodot=1", &err));
    std::vector<std::string> unknown;
    CHECK(c.set("floor.drop_m=1", &err));  // typo
    Settings s = settings_from(c, &unknown);
    CHECK_EQ(s.tof.close_mm, 450);
    CHECK_EQ(s.tof_hw.left_addr, 0x30);
    CHECK_EQ(s.floor.drop_mm, 300);  // --set wins over the file
    CHECK_EQ(s.floor.obstacle_mm, 180);  // default kept
    CHECK(s.audio.device == "plughw:Headphones");
    CHECK_EQ(static_cast<int>(unknown.size()), 1);
    CHECK(!c.load_string("[bad\n", &err));
}

TEST(sonar_ping_interval_clamped) {
    Config c;
    c.set("sonar.ping_interval_ms=20", nullptr);
    CHECK_EQ(settings_from(c).sonar_hw.ping_interval_ms, 60);
}

TEST(shipped_ini_has_no_unknown_keys) {
    Config c;
    std::string err;
    bool ok = c.load_file(REFLEX_SOURCE_DIR "/reflex.ini", &err);
    CHECK(ok);
    std::vector<std::string> unknown;
    settings_from(c, &unknown);
    for (auto& k : unknown) std::printf("    unknown key in reflex.ini: %s\n", k.c_str());
    CHECK(unknown.empty());
}

TEST(scenario_steps_ramps_and_loop) {
    Scenario sc;
    std::string err;
    CHECK(sc.parse("loop 10\n0 sonar 2400\n2 sonar none\n3 sonar 2400\n0 tof_left 1000\n4 tof_left 200 ramp\n", &err));
    CHECK_EQ(sc.value_at("sonar", 1.0), 2400);
    CHECK_EQ(sc.value_at("sonar", 2.5), -1);
    CHECK_EQ(sc.value_at("sonar", 12.5), -1);  // loops: 12.5 -> 2.5
    CHECK_EQ(sc.value_at("tof_left", 2.0), 600);  // halfway 1000 -> 200
    CHECK_EQ(sc.value_at("tof_right", 1.0), -1);  // no track = none
    CHECK(!sc.parse("1 laser 100\n", &err));
    CHECK(sc.parse(Scenario::builtin_text(), &err));
}

TEST(beep_is_stereo_routed_and_faded) {
    PcmPtr p = make_side_beep(Channel::Left, 0.5, 48000);
    CHECK(p->frames() > 0);
    long left_energy = 0, right_energy = 0;
    for (std::size_t i = 0; i < p->frames(); ++i) {
        left_energy += std::abs(p->samples[2 * i]);
        right_energy += std::abs(p->samples[2 * i + 1]);
    }
    CHECK(left_energy > 0);
    CHECK_EQ(right_energy, 0L);
    CHECK(std::abs(p->samples[0]) < 50);  // fade-in: starts near silence
}

TEST(wav_roundtrip_and_resample) {
    // 22050 Hz mono S16 clip (the phrase clip format) -> 48000 Hz stereo
    std::vector<int16_t> mono(22050);
    for (std::size_t i = 0; i < mono.size(); ++i) mono[i] = static_cast<int16_t>(i % 1000);
    PcmPtr up = convert_s16(mono.data(), mono.size(), 1, 22050, 48000);
    CHECK_EQ(static_cast<int>(up->frames()), 48000);  // same 1 s duration
    CHECK(up->samples[0] == up->samples[1]);         // mono copied to both ears

    char path[] = "/tmp/sw_reflex_test_XXXXXX";
    int fd = mkstemp(path);
    CHECK(fd >= 0);
    close(fd);
    CHECK(save_wav(path, up->samples, 48000));
    std::string err;
    PcmPtr back = load_wav(path, 48000, &err);
    CHECK(back != nullptr);
    CHECK(back && back->frames() == up->frames());
    CHECK(back && back->samples[1000] == up->samples[1000]);
    std::remove(path);
    CHECK(load_wav("/nonexistent/clip.wav", 48000, &err) == nullptr);
}

TEST(sonar_width_to_mm) {
    // 2400 mm floor -> 13994 us pulse
    CHECK_EQ(sonar_reading_mm(13994000LL, 20, 4500, 30), 2400);
    CHECK_EQ(sonar_reading_mm(0, 20, 4500, 30), -1);              // no pulse
    CHECK_EQ(sonar_reading_mm(31000000LL, 20, 4500, 30), -1);     // > 30 ms = no echo
    CHECK_EQ(sonar_reading_mm(29000000LL, 20, 4500, 30), -1);     // 4973 mm > max
    CHECK_EQ(sonar_reading_mm(50000LL, 20, 4500, 30), -1);        // 9 mm < blind zone
}

TEST(percentile_nearest_rank) {
    std::vector<double> v;
    for (int i = 1; i <= 20; ++i) v.push_back(i);
    CHECK(percentile(v, 50) == 10);
    CHECK(percentile(v, 95) == 19);
    CHECK(percentile(v, 100) == 20);
    CHECK(percentile({}, 95) == 0);
}

TEST_MAIN()
