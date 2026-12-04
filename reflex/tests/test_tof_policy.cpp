// =============================================================================
// test_tof_policy.cpp - unit tests for the side ToF beep rule (core/tof_policy)
// Readings arrive every 33 ms (~30 Hz) on a fake clock.
// =============================================================================
#include "check.h"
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

TEST_MAIN()
