// =============================================================================
// test_tof_policy.cpp - unit tests for the side ToF beep rule (core/tof_policy)
// Readings arrive every 33 ms (~30 Hz) on a fake clock.
// =============================================================================
#include <string>
#include <vector>

#include "check.h"
#include "config.h"
#include "tof_policy.h"

using namespace sw;

namespace {
struct Feed {
    TofBeepPolicy pol{TofParams{}};
    int64_t t = 0;
    int beeps = 0;
    bool push(int mm) {
        bool b = pol.update(mm, t).beep;
        t += 33;
        if (b) ++beeps;
        return b;
    }
};
}  // namespace

TEST(far_or_none_never_beeps) {
    Feed f;
    for (int k = 0; k < 100; ++k) f.push(k % 2 ? -1 : 1200);
    for (int k = 0; k < 10; ++k) f.push(8190);  // chip's out-of-range value
    CHECK_EQ(f.beeps, 0);
}

TEST(two_consecutive_close_medians_beep) {
    Feed f;
    f.push(-1);
    f.push(-1);
    CHECK(!f.push(400));  // median(none, none, 400) = far
    CHECK(!f.push(400));  // median(none, 400, 400) = 400 -> close #1
    CHECK(f.push(400));   // close #2 -> beep
}

TEST(single_close_reading_is_ignored) {
    Feed f;
    for (int k = 0; k < 5; ++k) f.push(1500);
    f.push(300);  // one glitch
    for (int k = 0; k < 5; ++k) f.push(1500);
    CHECK_EQ(f.beeps, 0);
}

TEST(cooldown_five_seconds_then_repeat) {
    Feed f;
    int64_t first = -1, second = -1;
    for (int k = 0; k < 400; ++k) {  // stay close for ~13 s
        int64_t t = f.t;
        if (f.push(350)) {
            if (first < 0) first = t;
            else if (second < 0) second = t;
        }
    }
    CHECK(first >= 0);
    CHECK(second >= 0);
    CHECK(second - first >= 5000);
    CHECK(second - first < 5100);  // repeats promptly once the cooldown ends
    CHECK_EQ(f.beeps, 3);          // t ~0.07, ~5.1, ~10.1 s
}

TEST(moving_away_resets_confirmation) {
    Feed f;
    for (int k = 0; k < 5; ++k) f.push(350);
    CHECK_EQ(f.beeps, 1);
    for (int k = 0; k < 200; ++k) f.push(2000);  // away for 6.6 s
    f.push(350);
    f.push(350);
    CHECK_EQ(f.beeps, 1);  // median still catching up
    f.push(350);
    CHECK_EQ(f.beeps, 2);
}

// ----- HC-SR04 front guard (D51): same rule, front thresholds, sonar at ~15 Hz -----
namespace {
struct FrontFeed {
    TofBeepPolicy pol{default_front_params()};
    int64_t t = 0;
    std::vector<int64_t> beep_t;
    std::vector<int> beep_mm;
    void push(int mm) {
        auto r = pol.update(mm, t);
        if (r.beep) { beep_t.push_back(t); beep_mm.push_back(r.median_mm); }
        t += 66;
    }
};
}  // namespace

TEST(front_open_space_never_beeps) {
    FrontFeed f;
    for (int k = 0; k < 200; ++k) f.push(k % 3 ? -1 : 4300);  // no echo / beyond 4 m
    for (int k = 0; k < 50; ++k) f.push(2500);                // a wall 2.5 m away: noted, not alarming
    CHECK_EQ(f.beep_t.size(), 0u);
}

TEST(front_wall_approached_at_walking_speed_beeps_near_1500) {
    FrontFeed f;
    // 3.5 m -> 0.5 m at 1.2 m/s, one reading every 66 ms (~79 mm per reading)
    for (double d = 3500; d > 500; d -= 1200 * 0.066) f.push(static_cast<int>(d));
    CHECK_EQ(f.beep_t.size(), 1u);  // walked the whole way in ~2.5 s: the 3 s cooldown allows one beep
    CHECK(f.beep_mm[0] < 1500 && f.beep_mm[0] > 1250);  // within ~3 readings of the threshold
}

TEST(front_single_reading_glitch_ignored) {
    FrontFeed f;
    for (int k = 0; k < 20; ++k) f.push(-1);
    f.push(900);  // one spurious echo
    for (int k = 0; k < 20; ++k) f.push(-1);
    CHECK_EQ(f.beep_t.size(), 0u);
}

TEST(front_person_standing_close_repeats_after_cooldown) {
    FrontFeed f;
    for (int k = 0; k < 61; ++k) f.push(1200);  // 4 s in front of the user
    CHECK_EQ(f.beep_t.size(), 2u);
    CHECK(f.beep_t[1] - f.beep_t[0] >= 3000);
}

TEST(front_mode_is_default_and_floor_selectable) {
    Config c;
    std::string err;
    CHECK(settings_from(c).sonar_hw.mode == "front");
    CHECK(c.set("sonar.mode=floor", &err));
    CHECK(settings_from(c).sonar_hw.mode == "floor");
    CHECK(c.set("sonar.mode=flor", &err));  // typo falls back to the safe default
    CHECK(settings_from(c).sonar_hw.mode == "front");
    CHECK(c.set("front.close_mm=1800", &err));
    CHECK_EQ(settings_from(c).front.close_mm, 1800);
}

TEST_MAIN()
