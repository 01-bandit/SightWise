// =============================================================================
// test_floor.cpp - unit tests for the HC-SR04 floor monitor (core/floor_detector)
//
// Readings are fed at 15 Hz (every 66 ms) with a fake clock, like the real sensor.
// =============================================================================
#include "check.h"
#include "floor_detector.h"

using namespace sw;

namespace {

constexpr int kDt = 66;  // ms between readings

struct Feed {
    FloorDetector det{FloorParams{}};
    int64_t t = 0;
    int changes = 0, beeps = 0;
    FloorUpdate last;
    FloorUpdate push(int mm) {
        last = det.update(mm, t);
        t += kDt;
        if (last.state_changed) ++changes;
        if (last.beep) ++beeps;
        return last;
    }
    void calibrate(int mm = 2400) {
        while (det.calibrating() && t < 10000) push(mm);
    }
};

}  // namespace

TEST(baseline_is_median_after_two_seconds) {
    Feed f;
    int vals[] = {2390, 2410, 2400, 2405, 2395};
    int i = 0;
    while (f.det.calibrating() && f.t < 5000) f.push(vals[i++ % 5]);
    CHECK(!f.det.calibrating());
    CHECK(f.det.baseline().has_value());
    CHECK_EQ(*f.det.baseline(), 2400);
    CHECK(f.det.state() == FloorState::Ok);
    CHECK(f.t >= 2000 && f.t <= 2200);  // finished right after the 2 s window
}

TEST(calibration_needs_half_valid_and_retries) {
    Feed f;
    // 2/3 of the pings lost -> no baseline, state unknown, keeps retrying
    for (int k = 0; k < 60; ++k) f.push(k % 3 == 0 ? 2400 : -1);
    CHECK(f.det.calibrating());
    CHECK(f.det.state() == FloorState::Unknown);
    CHECK(!f.det.baseline().has_value());
    // floor starts echoing well -> baseline found in the next window
    for (int k = 0; k < 40; ++k) f.push(2400);
    CHECK(!f.det.calibrating());
    CHECK(f.det.state() == FloorState::Ok);
}

TEST(drop_after_four_consecutive) {
    Feed f;
    f.calibrate();
    int to_drop = 0;
    for (int k = 0; k < 20 && f.det.state() != FloorState::Drop; ++k) {
        f.push(2750);
        ++to_drop;
    }
    CHECK(f.det.state() == FloorState::Drop);
    // median-of-5 needs 3 high readings before the median moves, then 4
    // consecutive high medians: 3 + 4 - 1 = 6 readings.
    CHECK_EQ(to_drop, 6);
    CHECK(f.last.beep);
    CHECK(f.last.delta_mm.has_value() && *f.last.delta_mm > 200);
}

TEST(obstacle_after_four_consecutive) {
    Feed f;
    f.calibrate();
    for (int k = 0; k < 20 && f.det.state() != FloorState::Obstacle; ++k) f.push(2150);
    CHECK(f.det.state() == FloorState::Obstacle);
    CHECK(f.last.beep);
    CHECK(*f.last.delta_mm < -180);
}

TEST(three_high_medians_are_not_enough) {
    // Use a window of 1 so every reading IS the median: tests the 4-rule alone.
    FloorParams p;
    p.median_window = 1;
    FloorDetector d(p);
    int64_t t = 0;
    while (d.calibrating()) { d.update(2400, t); t += kDt; }
    for (int k = 0; k < 3; ++k) { d.update(2700, t); t += kDt; }
    CHECK(d.state() == FloorState::Ok);
    d.update(2400, t); t += kDt;  // run broken
    for (int k = 0; k < 3; ++k) { d.update(2700, t); t += kDt; }
    CHECK(d.state() == FloorState::Ok);
    d.update(2700, t);  // 4th in a row
    CHECK(d.state() == FloorState::Drop);
}

TEST(head_nod_spike_of_two_readings_ignored) {
    Feed f;
    f.calibrate();
    int changes_before = f.changes;
    for (int k = 0; k < 5; ++k) f.push(2400);
    f.push(2780);
    f.push(2780);  // nod: +380 mm for 2 readings
    for (int k = 0; k < 10; ++k) f.push(2400);
    CHECK(f.det.state() == FloorState::Ok);
    CHECK_EQ(f.changes, changes_before);
    // and a 2-reading dip (nod up) too
    f.push(2150);
    f.push(2150);
    for (int k = 0; k < 10; ++k) f.push(2400);
    CHECK(f.det.state() == FloorState::Ok);
}

TEST(no_echo_gives_unknown_never_drop) {
    Feed f;
    f.calibrate();
    for (int k = 0; k < 30; ++k) {
        f.push(-1);
        CHECK(f.det.state() != FloorState::Drop);
    }
    CHECK(f.det.state() == FloorState::Unknown);
    CHECK_EQ(f.beeps, 0);
    // echoes come back -> ok again
    f.push(2400);
    CHECK(f.det.state() == FloorState::Ok);
}

TEST(lost_pings_break_the_drop_run) {
    Feed f;
    f.calibrate();
    // high, high, none, high, high, none ... never 4 consecutive evidence readings
    for (int k = 0; k < 30; ++k) f.push(k % 3 == 2 ? -1 : 2750);
    CHECK(f.det.state() != FloorState::Drop);
}

TEST(beep_cooldown_four_seconds) {
    Feed f;
    f.calibrate();
    auto go = [&](int mm, FloorState want) {
        for (int k = 0; k < 20 && f.det.state() != want; ++k) f.push(mm);
    };
    go(2750, FloorState::Drop);
    CHECK_EQ(f.beeps, 1);
    go(2400, FloorState::Ok);
    go(2150, FloorState::Obstacle);  // < 4 s later: state event but no beep
    CHECK_EQ(f.beeps, 1);
    CHECK(f.det.state() == FloorState::Obstacle);
    for (int k = 0; k < 70; ++k) f.push(2400);  // ~4.6 s of normal floor
    go(2750, FloorState::Drop);
    CHECK_EQ(f.beeps, 2);
}

TEST(recalibrate_resets_baseline) {
    Feed f;
    f.calibrate(2400);
    f.det.start_calibration(f.t);
    CHECK(f.det.calibrating());
    CHECK(f.det.state() == FloorState::Unknown);
    f.calibrate(2600);  // user is now taller / sensor angle changed
    CHECK_EQ(*f.det.baseline(), 2600);
    for (int k = 0; k < 10; ++k) f.push(2600);
    CHECK(f.det.state() == FloorState::Ok);
}

TEST_MAIN()
