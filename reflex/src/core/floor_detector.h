// =============================================================================
// floor_detector.h - the HC-SR04 "floor monitor" (decision D47)
//
// WHAT: FloorDetector turns HC-SR04 readings into a floor state:
//       ok / drop (step down ahead) / obstacle (something low ahead) / unknown.
// WHY:  the ultrasonic sensor sits over the nose bridge, ~1.60 m above the
//       floor, tilted 42 deg down. Its beam meets flat floor at a slant range of
//       h / sin(42 deg) = 1.60 / 0.669 = 2.39 m (~2400 mm). If the floor ahead
//       drops away (stairs down) the echo comes from further away -> the reading
//       grows; if something stands on the floor (box, bag, chair) the echo comes
//       back sooner -> the reading shrinks. Instead of hard-coding 2400 mm we
//       MEASURE the flat floor at startup (the user stands still for 2 s), because
//       the real angle and height differ per user and per fitting.
//
// ALGORITHM (defaults from reflex.ini [floor]):
//   Calibration: collect readings for 2 s. If >= 50% of them are valid echoes,
//     baseline = median of the valid ones and state -> ok. Otherwise the floor
//     scatters the ping (shiny tiles) -> state stays unknown and we retry.
//   Monitoring: each valid reading goes into a median-of-5; m = median.
//     m > baseline + 200 mm for 4 consecutive readings -> drop
//       (200 mm slant ~ a 15-17 cm step at this geometry; 4 readings at 15 Hz
//       = ~0.27 s, short compared with walking 1.8 m to the spot)
//     m < baseline - 180 mm for 4 consecutive readings -> obstacle
//     otherwise (inside the band) -> ok
//   No echo: never evidence of a drop (an ultrasonic ping that does not come
//     back says nothing about distance). After 4 no-echo readings in a row
//     state -> unknown. A no-echo reading also breaks the consecutive runs.
//   Head nod: a nod of +-5 deg changes the slant range by +0.27/-0.20 m for a
//     moment. A nod spike of 2 readings never moves a median-of-5 (2 of 5 is a
//     minority), and even if it did it would not last 4 readings.
//   Output: update() reports state changes (-> floor event to Python) and
//     whether to beep (only when ENTERING drop/obstacle, max once per 4 s).
// Pure logic: time is passed in, no hardware, fully unit-tested.
// =============================================================================
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "median.h"

namespace sw {

enum class FloorState { Unknown, Ok, Drop, Obstacle };
const char* to_string(FloorState s);

struct FloorParams {
    int calib_ms = 2000;          // calibration window length
    double calib_min_valid = 0.5; // fraction of valid echoes needed for a baseline
    int drop_mm = 200;            // median above baseline + this -> drop evidence
    int obstacle_mm = 180;        // median below baseline - this -> obstacle evidence
    int confirm = 4;              // consecutive evidence readings needed
    int median_window = 5;
    int cooldown_ms = 4000;       // min time between two floor beeps
    int unknown_after = 4;        // consecutive no-echo readings -> unknown
};

struct FloorUpdate {
    bool state_changed = false;   // publish a floor event
    bool beep = false;            // play the drop/obstacle beep pattern
    bool calibrated_now = false;  // a baseline was just measured
    bool calib_failed = false;    // a calibration window ended without a baseline
    FloorState state = FloorState::Unknown;
    std::optional<int> baseline_mm;
    std::optional<int> delta_mm;  // filtered reading minus baseline
    std::optional<int> median_mm;
};

class FloorDetector {
public:
    explicit FloorDetector(const FloorParams& p);

    // Begin (or redo) the 2 s baseline calibration.
    void start_calibration(int64_t now_ms);

    // mm < 0 = no echo. now_ms = monotonic time of the reading.
    FloorUpdate update(int mm, int64_t now_ms);

    FloorState state() const { return state_; }
    std::optional<int> baseline() const { return baseline_; }
    bool calibrating() const { return calibrating_; }

private:
    FloorUpdate make_update() const;
    void set_state(FloorState s, FloorUpdate& u, int64_t now_ms);

    FloorParams p_;
    bool calibrating_ = true;
    bool calib_started_ = false;
    int64_t calib_start_ms_ = 0;
    int calib_total_ = 0;
    std::vector<int> calib_valid_;

    std::optional<int> baseline_;
    MedianFilter<int> median_;
    std::optional<int> last_median_;
    int drop_run_ = 0;
    int obstacle_run_ = 0;
    int none_run_ = 0;
    FloorState state_ = FloorState::Unknown;
    bool has_beeped_ = false;
    int64_t last_beep_ms_ = 0;
};

}  // namespace sw
