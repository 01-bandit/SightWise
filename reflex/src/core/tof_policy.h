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
//   4. after a beep the object is "announced": while it stays at about the same
//      distance there is NO further beep (2026-12-10: standing still in front of
//      a desk or a person gave a beep every 3-5 s). It beeps again only if
//      a) it came rebeep_closer_mm (250 mm) closer than at the last beep, or
//      b) it went away (median >= close_mm + release_mm, or no echo) and came back.
//      rebeep_closer_mm = 0 restores the old "repeat every cooldown" reminder.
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
    int rebeep_closer_mm = 250; // beep again only if this much closer than at the last beep (0 = old repeat)
    int release_mm = 100;       // "gone" = median at least this far beyond close_mm (hysteresis)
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

    // Forget the "already announced" object. Called while beeps are off ("safety off"), so that
    // after "safety on" something that is already close beeps once instead of staying silent.
    void rearm() { engaged_ = false; }

private:
    TofParams p_;
    MedianFilter<int> median_;
    int close_run_ = 0;
    bool has_beeped_ = false;
    int64_t last_beep_ms_ = 0;
    bool engaged_ = false;   // beeped for an object that is still there
    int beep_mm_ = 0;        // its distance at the last beep
};

}  // namespace sw
