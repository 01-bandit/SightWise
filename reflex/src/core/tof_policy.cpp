// =============================================================================
// tof_policy.cpp - implementation of the side-ToF beep rule (see tof_policy.h)
// =============================================================================
#include "tof_policy.h"

namespace sw {

TofBeepPolicy::Result TofBeepPolicy::update(int mm, int64_t now_ms) {
    // A missing or out-of-range reading means "nothing close": store it as a
    // far value so it pulls the median AWAY from the alarm, never towards it.
    const int far = 8190;
    bool none = mm < 0 || mm >= p_.out_of_range_mm;
    median_.push(none ? far : mm);

    Result r;
    int med = median_.median();
    r.median_mm = (med >= p_.out_of_range_mm) ? -1 : med;

    bool close = r.median_mm >= 0 && r.median_mm < p_.close_mm;
    close_run_ = close ? close_run_ + 1 : 0;  // any not-close reading breaks the run

    // The object counts as gone once it is clearly beyond the threshold (or out of range):
    // the next approach is new and gets a beep again.
    if (engaged_ && (r.median_mm < 0 || r.median_mm >= p_.close_mm + p_.release_mm)) engaged_ = false;

    bool confirmed = close_run_ >= p_.confirm;
    bool cooled = !has_beeped_ || (now_ms - last_beep_ms_) >= p_.cooldown_ms;
    if (confirmed && cooled) {
        bool news = !engaged_                                              // a new object
                    || p_.rebeep_closer_mm <= 0                            // old behaviour: remind
                    || r.median_mm <= beep_mm_ - p_.rebeep_closer_mm;      // it came closer
        if (news) {
            r.beep = true;
            has_beeped_ = true;
            last_beep_ms_ = now_ms;
            engaged_ = true;
            beep_mm_ = r.median_mm;
            close_run_ = 0;  // need fresh confirmation for the next beep
        }
    }
    return r;
}

}  // namespace sw
