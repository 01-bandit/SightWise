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

    bool confirmed = close_run_ >= p_.confirm;
    bool cooled = !has_beeped_ || (now_ms - last_beep_ms_) >= p_.cooldown_ms;
    if (confirmed && cooled) {
        r.beep = true;
        has_beeped_ = true;
        last_beep_ms_ = now_ms;
        close_run_ = 0;  // need fresh confirmation for the next (repeat) beep
    }
    return r;
}

}  // namespace sw
