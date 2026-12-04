// =============================================================================
// scenario.h - scripted fake-sensor timelines for --fake mode
//
// WHAT: a Scenario is a list of keyframes per sensor ("at 4.5 s the sonar reads
//       2750 mm"). value_at(sensor, t) returns what that sensor should read at
//       time t seconds into the scenario. The timeline loops.
// WHY:  the hardware is at the shop until Dec 7, but the arbiter, audio, floor
//       detector and Python IPC all need realistic input to be tested now. A
//       script makes every run identical, so a log can be compared run to run.
// FORMAT (one keyframe per line, '#' comments):
//       <time_s> <sensor> <mm|none> [ramp]
//       loop <seconds>
//   sensor = tof_left | tof_right | sonar. By default a value HOLDS until the
//   next keyframe (a step). If the NEXT keyframe says "ramp", the value slides
//   linearly from this keyframe to that one (e.g. a wall getting closer):
//       v(t) = v0 + (v1 - v0) * (t - t0) / (t1 - t0)
// =============================================================================
#pragma once

#include <map>
#include <string>
#include <vector>

namespace sw {

struct Keyframe {
    double t_s;
    int mm;       // -1 = none (no echo / out of range)
    bool ramp;    // interpolate from the previous keyframe up to this one
};

class Scenario {
public:
    bool parse(const std::string& text, std::string* error);
    bool load_file(const std::string& path, std::string* error);

    // Built-in demo timelines for --fake. builtin_text(): sonar in front mode (D51):
    // open space, a door/wall approaching at walking speed, a 1-reading glitch, a
    // person passing. builtin_floor_text(): sonar in floor mode (D47): 2-reading head
    // nod, step down, low obstacle, no-echo burst. Both: wall approaching on the left,
    // brief object on the right.
    static const char* builtin_text();
    static const char* builtin_floor_text();

    int value_at(const std::string& sensor, double t_s) const;  // -1 = none
    double loop_s() const { return loop_s_; }

private:
    std::map<std::string, std::vector<Keyframe>> tracks_;
    double loop_s_ = 0.0;
};

}  // namespace sw
