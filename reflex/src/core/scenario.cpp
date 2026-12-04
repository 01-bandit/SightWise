// =============================================================================
// scenario.cpp - keyframe parsing and lookup for fake sensors (see scenario.h)
// =============================================================================
#include "scenario.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <sstream>

namespace sw {

const char* Scenario::builtin_text() {
    // Times in seconds. Sonar in FRONT mode (D51): "none" = open space (nothing within 4 m).
    return R"(# built-in --fake timeline, sonar in front mode (loops every 14 s)
loop 14
# --- HC-SR04 front guard (7 deg down, head/chest height) ---
0.0   sonar none      # open corridor: nothing within 4 m
1.5   sonar 3500      # a closed door 3.5 m ahead ...
4.0   sonar 500 ramp  # ... approached at 1.2 m/s: beep once the median is under 1500 mm (~t=2.7 s)
4.2   sonar none      # user turns away
5.0   sonar 900       # ONE-reading glitch (66 ms): must be IGNORED
5.07  sonar none
8.0   sonar 1200      # a person steps in front, stays 4 s: beep, then a repeat after the 3 s cooldown
12.0  sonar none
# --- left ToF: a wall approaching, stays close long enough to repeat after 5 s ---
0.0   tof_left none
1.0   tof_left 1500
3.0   tof_left 350 ramp
9.0   tof_left none
# --- right ToF: brief close object ---
0.0   tof_right none
5.5   tof_right 420
6.5   tof_right none
)";
}

const char* Scenario::builtin_floor_text() {
    // Times in seconds. The sonar's flat floor is ~2400 mm (1.6 m / sin 42 deg).
    return R"(# built-in --fake timeline, sonar in floor mode (loops every 14 s; all in the first 11 s)
loop 14
# --- HC-SR04 floor monitor ---
0.0   sonar 2400      # flat floor: the first 2 s are the baseline calibration
2.6   sonar 2780      # head nod: only ~2 readings long, must be IGNORED
2.73  sonar 2400
3.5   sonar 2750      # step down ahead (+350 mm) -> drop
4.8   sonar 2400
8.0   sonar 2150      # low obstacle (-250 mm) -> obstacle (> 4 s after the drop beep)
9.2   sonar 2400
9.6   sonar none      # no-echo burst (shiny floor) -> unknown, never drop
10.6  sonar 2400
# --- left ToF: a wall approaching, stays close long enough to repeat after 5 s ---
0.0   tof_left none
1.0   tof_left 1500
3.0   tof_left 350 ramp
9.0   tof_left none
# --- right ToF: brief close object ---
0.0   tof_right none
5.5   tof_right 420
6.5   tof_right none
)";
}

bool Scenario::parse(const std::string& text, std::string* error) {
    tracks_.clear();
    loop_s_ = 0.0;
    std::istringstream in(text);
    std::string line;
    int lineno = 0;
    double last_t = 0.0;
    while (std::getline(in, line)) {
        ++lineno;
        std::size_t c = line.find('#');
        if (c != std::string::npos) line = line.substr(0, c);
        std::istringstream ls(line);
        std::string a, sensor, val, flag;
        if (!(ls >> a)) continue;  // blank line
        auto bad = [&](const std::string& why) {
            if (error) *error = "scenario line " + std::to_string(lineno) + ": " + why;
            return false;
        };
        if (a == "loop") {
            if (!(ls >> loop_s_) || loop_s_ <= 0) return bad("loop needs a positive number");
            continue;
        }
        double t = 0;
        try { t = std::stod(a); } catch (...) { return bad("time must be a number"); }
        if (!(ls >> sensor >> val)) return bad("expected <time> <sensor> <mm|none>");
        if (sensor != "tof_left" && sensor != "tof_right" && sensor != "sonar")
            return bad("unknown sensor '" + sensor + "'");
        int mm = -1;
        if (val != "none") {
            try { mm = std::stoi(val); } catch (...) { return bad("mm must be an integer or none"); }
        }
        bool ramp = false;
        if (ls >> flag) {
            if (flag != "ramp") return bad("unknown flag '" + flag + "'");
            ramp = true;
        }
        tracks_[sensor].push_back({t, mm, ramp});
        last_t = std::max(last_t, t);
    }
    for (auto& kv : tracks_)
        std::stable_sort(kv.second.begin(), kv.second.end(),
                         [](const Keyframe& x, const Keyframe& y) { return x.t_s < y.t_s; });
    if (loop_s_ <= 0) loop_s_ = last_t + 2.0;  // no "loop" line: loop after the last keyframe
    return true;
}

bool Scenario::load_file(const std::string& path, std::string* error) {
    std::ifstream f(path);
    if (!f) {
        if (error) *error = "cannot open scenario " + path;
        return false;
    }
    std::stringstream ss;
    ss << f.rdbuf();
    return parse(ss.str(), error);
}

int Scenario::value_at(const std::string& sensor, double t_s) const {
    auto it = tracks_.find(sensor);
    if (it == tracks_.end() || it->second.empty()) return -1;
    const auto& k = it->second;
    if (loop_s_ > 0) t_s = std::fmod(t_s, loop_s_);
    // Find the last keyframe at or before t.
    std::size_t i = 0;
    while (i + 1 < k.size() && k[i + 1].t_s <= t_s) ++i;
    if (t_s < k[0].t_s) return k[0].mm;
    // Ramp towards the next keyframe if it asks for it and both ends are numbers.
    if (i + 1 < k.size() && k[i + 1].ramp && k[i].mm >= 0 && k[i + 1].mm >= 0) {
        double t0 = k[i].t_s, t1 = k[i + 1].t_s;
        double f = (t1 > t0) ? (t_s - t0) / (t1 - t0) : 1.0;
        return static_cast<int>(std::lround(k[i].mm + (k[i + 1].mm - k[i].mm) * f));
    }
    return k[i].mm;
}

}  // namespace sw
