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
TofParams legacy_repeat() {  // rebeep_closer_mm = 0: the old "repeat every cooldown" reminder
    TofParams p;
    p.rebeep_closer_mm = 0;
    return p;
}
struct Feed {
    explicit Feed(TofParams p = TofParams{}) : pol(p) {}
    TofBeepPolicy pol;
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

TEST(cooldown_five_seconds_then_repeat_in_legacy_mode) {
    Feed f(legacy_repeat());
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

TEST(object_that_stays_put_beeps_only_once) {
    Feed f;
    for (int k = 0; k < 400; ++k) f.push(350 + (k % 7) * 10);  // ~13 s at 350-410 mm (sensor noise)
    CHECK_EQ(f.beeps, 1);
}

TEST(beeps_again_when_it_comes_250_mm_closer) {
    Feed f;
    for (int k = 0; k < 200; ++k) f.push(450);   // 6.6 s at 450 mm: one beep
    CHECK_EQ(f.beeps, 1);
    for (int k = 0; k < 100; ++k) f.push(300);   // 150 mm closer: not enough
    CHECK_EQ(f.beeps, 1);
    for (int k = 0; k < 100; ++k) f.push(180);   // 270 mm closer than the beep at 450: news
    CHECK_EQ(f.beeps, 2);
}

TEST(hovering_at_the_threshold_does_not_rebeep) {
    Feed f;
    for (int k = 0; k < 30; ++k) f.push(450);                  // arrives: one beep
    for (int k = 0; k < 400; ++k) f.push(k % 3 ? 470 : 560);   // then wobbles 470-560 mm for 13 s
    CHECK_EQ(f.beeps, 1);   // 560 < close + release (600): still the same object
}

TEST(rearm_lets_an_object_that_is_still_close_beep_again) {
    Feed f;
    for (int k = 0; k < 200; ++k) f.push(350);   // one beep, then quiet while it stays
    CHECK_EQ(f.beeps, 1);
    f.pol.rearm();                                // "safety on" after a "safety off"
    for (int k = 0; k < 200; ++k) f.push(350);
    CHECK_EQ(f.beeps, 2);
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

TEST(front_person_standing_close_beeps_once) {
    FrontFeed f;
    for (int k = 0; k < 300; ++k) f.push(1200);  // 20 s in front of the user, nobody moves
    CHECK_EQ(f.beep_t.size(), 1u);
}

TEST(front_new_rebeep_keys_are_read_from_the_ini) {
    Config c;
    std::string err;
    CHECK(c.set("front.rebeep_closer_mm=0", &err));
    CHECK(c.set("tof.release_mm=50", &err));
    CHECK_EQ(settings_from(c).front.rebeep_closer_mm, 0);
    CHECK_EQ(settings_from(c).tof.release_mm, 50);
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
