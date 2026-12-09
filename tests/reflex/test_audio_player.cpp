// =============================================================================
// test_audio_player.cpp - the real audio thread with the null sink
//
// Checks the threaded part of the arbiter: a P1 submitted while a P2 is
// playing actually cuts the P2 short (in ~one period), and the first-write
// hook fires for beeps (that is what the latency log uses).
// =============================================================================
#include <chrono>
#include <thread>

#include "../../reflex/src/app/audio_player.h"
#include "../../reflex/src/core/clock.h"
#include "check.h"

using namespace sw;

namespace {
AudioItem item(int prio, double seconds, const char* label) {
    AudioItem it;
    it.priority = prio;
    it.pcm = make_beep_pattern({{440, static_cast<int>(seconds * 1000), 0}}, Channel::Both, 0.3, 48000);
    it.t_wall = wall_s();
    it.ttl_ms = 3000;
    it.label = label;
    return it;
}
}  // namespace

TEST(p1_cuts_p2_short_in_real_time) {
    auto sink = make_null_sink("", 10000);
    sink->open(48000, nullptr);
    AudioPlayer p(std::move(sink));
    int hooks = 0;
    p.set_first_write_hook([&](const AudioItem&, int64_t) { ++hooks; });
    p.start();
    auto t0 = std::chrono::steady_clock::now();
    p.submit(item(2, 2.0, "long_info"));
    std::this_thread::sleep_for(std::chrono::milliseconds(300));
    CHECK(p.submit(item(1, 0.3, "hazard")) == SubmitResult::Preempt);
    CHECK(p.wait_idle(3000));
    double total = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    // 0.3 s of info + 0.3 s of hazard (+ small slack), far less than 2.3 s
    CHECK(total < 1.0);
    CHECK_EQ(p.interrupted(), 1);
    CHECK_EQ(p.played(), 1);
    CHECK_EQ(hooks, 2);
    p.stop();
}

TEST(beep_latency_hook_reports_small_delay) {
    auto sink = make_null_sink("", 10000);
    sink->open(48000, nullptr);
    AudioPlayer p(std::move(sink));
    double latency_ms = -1;
    p.set_first_write_hook([&](const AudioItem& it, int64_t t) {
        latency_ms = static_cast<double>(t - it.sensor_t_ns) / 1e6;
    });
    p.start();
    AudioItem b = item(0, 0.2, "beep");
    b.sensor_t_ns = mono_ns();
    p.submit(b);
    CHECK(p.wait_idle(2000));
    CHECK(latency_ms >= 0 && latency_ms < 20);
    p.stop();
}

TEST_MAIN()
