// =============================================================================
// tof_policy.h - when should a side ToF sensor make the user hear a beep?
//
// WHAT: TofBeepPolicy takes every raw reading of ONE VL53L0X (left or right) and
//       answers "beep now?". One instance per sensor.
// WHY:  the two ToFs at the hinges guard head height to the side (open doors,
//       walls, poles). The rule must not spam: one noisy reading must not beep,
//       and a user standing next to a wall must not get a beep every 33 ms.
//       Same behaviour as the old Python monitor (modules/sensors/distance.py),
//       plus a median filter.
// RULE (defaults from reflex.ini [tof]):
//   1. median of the last 3 readings ("none" counts as far away, 8190 mm);
//   2. "close" = median < 500 mm;
//   3. beep when close for 2 consecutive readings AND at least 5 s have passed
//      since this sensor's last beep (cooldown);
//   4. after a beep the consecutive counter restarts, so if the user is STILL
//      close when the cooldown ends, the policy beeps again (repeat reminder).
// Pure logic: time is passed in (now_ms), so tests can fake the clock.
// =============================================================================
#pragma once

#include <cstdint>

#include "median.h"

namespace sw {

struct TofParams {
    int close_mm = 500;         // closer than this = hazard
    int confirm = 2;            // consecutive close medians needed
    int cooldown_ms = 5000;     // min time between two beeps of the same sensor
    int median_window = 3;      // readings in the median
    int out_of_range_mm = 8000; // VL53L0X reports ~8190 when it sees nothing
};

class TofBeepPolicy {
public:
    struct Result {
        bool beep = false;
        int median_mm = -1;  // filtered distance, -1 = nothing in range
    };

    explicit TofBeepPolicy(const TofParams& p) : p_(p), median_(static_cast<std::size_t>(p.median_window)) {}

    // mm < 0 means "no reading" (timeout / out of range).
    Result update(int mm, int64_t now_ms);

private:
    TofParams p_;
    MedianFilter<int> median_;
    int close_run_ = 0;
    bool has_beeped_ = false;
    int64_t last_beep_ms_ = 0;
};

}  // namespace sw
