// =============================================================================
// floor_detector.cpp - implementation of the floor monitor (see floor_detector.h)
// =============================================================================
#include "floor_detector.h"

#include <algorithm>

namespace sw {

const char* to_string(FloorState s) {
    switch (s) {
        case FloorState::Ok: return "ok";
        case FloorState::Drop: return "drop";
        case FloorState::Obstacle: return "obstacle";
        default: return "unknown";
    }
}

FloorDetector::FloorDetector(const FloorParams& p)
    : p_(p), median_(static_cast<std::size_t>(p.median_window)) {}

void FloorDetector::start_calibration(int64_t now_ms) {
    calibrating_ = true;
    calib_started_ = true;
    calib_start_ms_ = now_ms;
    calib_total_ = 0;
    calib_valid_.clear();
    median_.clear();
    last_median_.reset();
    drop_run_ = obstacle_run_ = none_run_ = 0;
    // We keep the old baseline value until a new one is measured, but the state
    // is unknown while calibrating: we cannot judge the floor right now.
    state_ = FloorState::Unknown;
}

FloorUpdate FloorDetector::make_update() const {
    FloorUpdate u;
    u.state = state_;
    u.baseline_mm = calibrating_ ? std::nullopt : baseline_;
    u.median_mm = last_median_;
    if (!calibrating_ && baseline_ && last_median_) u.delta_mm = *last_median_ - *baseline_;
    return u;
}

void FloorDetector::set_state(FloorState s, FloorUpdate& u, int64_t now_ms) {
    if (s == state_) return;
    state_ = s;
    u.state_changed = true;
    bool hazard = (s == FloorState::Drop || s == FloorState::Obstacle);
    bool cooled = !has_beeped_ || (now_ms - last_beep_ms_) >= p_.cooldown_ms;
    if (hazard && cooled) {
        u.beep = true;
        has_beeped_ = true;
        last_beep_ms_ = now_ms;
    }
}

FloorUpdate FloorDetector::update(int mm, int64_t now_ms) {
    if (!calib_started_) start_calibration(now_ms);  // first reading starts calibration
    bool valid = mm >= 0;

    // ---------------- calibration phase ----------------
    if (calibrating_) {
        ++calib_total_;
        if (valid) calib_valid_.push_back(mm);
        FloorUpdate u = make_update();
        if (now_ms - calib_start_ms_ < p_.calib_ms) return u;  // window still open

        double frac = calib_total_ > 0 ? static_cast<double>(calib_valid_.size()) / calib_total_ : 0.0;
        if (!calib_valid_.empty() && frac >= p_.calib_min_valid) {
            // Median of the valid readings: robust to a few bad echoes.
            std::vector<int> v = calib_valid_;
            std::sort(v.begin(), v.end());
            baseline_ = v[v.size() / 2];
            calibrating_ = false;
            // Pre-fill the median window with the baseline so the very first
            // readings after calibration are filtered like all later ones
            // (an empty window would let a single spike become the median).
            median_.clear();
            for (int k = 0; k < p_.median_window; ++k) median_.push(*baseline_);
            u = make_update();
            u.calibrated_now = true;
            u.baseline_mm = baseline_;
            set_state(FloorState::Ok, u, now_ms);
            u.state = state_;
        } else {
            // Too many lost pings: stay unknown and try a fresh 2 s window.
            start_calibration(now_ms);
            u = make_update();
            u.calib_failed = true;
        }
        return u;
    }

    // ---------------- monitoring phase ----------------
    FloorUpdate u;
    if (!valid) {
        // No echo: count it, break the evidence runs, never call it a drop.
        ++none_run_;
        drop_run_ = obstacle_run_ = 0;
        if (none_run_ >= p_.unknown_after) {
            median_.clear();  // old readings are no longer representative
            last_median_.reset();
            u = make_update();
            set_state(FloorState::Unknown, u, now_ms);
            u.state = state_;
            return u;
        }
        return make_update();
    }

    none_run_ = 0;
    median_.push(mm);
    int m = median_.median();
    last_median_ = m;
    int delta = m - *baseline_;

    FloorState next = state_;
    if (delta > p_.drop_mm) {
        ++drop_run_;
        obstacle_run_ = 0;
        if (drop_run_ >= p_.confirm) next = FloorState::Drop;
    } else if (delta < -p_.obstacle_mm) {
        ++obstacle_run_;
        drop_run_ = 0;
        if (obstacle_run_ >= p_.confirm) next = FloorState::Obstacle;
    } else {
        drop_run_ = obstacle_run_ = 0;
        next = FloorState::Ok;  // back inside the band: the floor looks normal
    }

    u = make_update();
    set_state(next, u, now_ms);
    u.state = state_;
    return u;
}

}  // namespace sw
