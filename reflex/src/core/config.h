// =============================================================================
// config.h - settings for sw-reflex: reflex.ini file + command-line overrides
//
// WHAT: Config is a tiny INI reader ("[section]" headers, "key = value" lines,
//       '#' or ';' comments) that stores everything as "section.key" -> string.
//       Settings is the typed result with every default in ONE place.
// WHY:  thresholds such as the 500 mm ToF distance or the +200 mm floor drop
//       will be tuned on the demo floor on Dec 7. Changing a text file (or
//       passing --set floor.drop_mm=250) is faster and safer than recompiling.
// HOW:  load order = built-in defaults -> reflex.ini -> --set overrides, each
//       later source wins. Unknown keys are reported (catches typos like
//       "drop_m=200" that would otherwise be silently ignored).
// =============================================================================
#pragma once

#include <map>
#include <string>
#include <vector>

#include "floor_detector.h"
#include "sensor_log.h"
#include "tof_policy.h"

namespace sw {

class Config {
public:
    bool load_file(const std::string& path, std::string* error);
    bool load_string(const std::string& text, std::string* error);
    // "section.key=value"
    bool set(const std::string& assignment, std::string* error);

    bool has(const std::string& key) const { return kv_.count(key) != 0; }
    std::string get_str(const std::string& key, const std::string& def) const;
    int get_int(const std::string& key, int def) const;      // accepts 0x.. hex
    double get_double(const std::string& key, double def) const;
    bool get_bool(const std::string& key, bool def) const;   // true/false/yes/no/1/0/on/off
    const std::map<std::string, std::string>& all() const { return kv_; }

private:
    std::map<std::string, std::string> kv_;
};

struct TofHwParams {
    std::string i2c_bus = "/dev/i2c-1";
    std::string gpiochip = "/dev/gpiochip0";
    int left_xshut = 21, left_int = 26, left_addr = 0x30;   // D49, #1 LEFT moved to 0x30
    int right_xshut = 16, right_int = 6, right_addr = 0x29; // #2 RIGHT keeps 0x29
    int timing_budget_us = 33000;
    double rate_hz = 30.0;
    bool use_int_pin = true;
    bool left_enabled = true, right_enabled = true;
};

struct SonarHwParams {
    // What the HC-SR04 is used for (D51):
    //   "front" (default) - aimed forward, 7 deg down, at head/chest height: beep when something
    //                       is closer than front.close_mm ahead (same rule as the side ToFs).
    //   "floor"           - aimed 42 deg down at the floor: step-down / low-obstacle monitor (D47).
    std::string mode = "front";
    std::string gpiochip = "/dev/gpiochip0";
    int trig = 23, echo = 24;
    int ping_interval_ms = 66;   // ~15 Hz, and >= 60 ms so old echoes die out
    int echo_timeout_ms = 30;    // 30 ms round trip = 5.1 m, beyond our range
    int min_mm = 20, max_mm = 4500;
    bool enabled = true;
};

struct AudioParams {
    std::string device = "auto";   // auto = plughw:Headphones on a Pi, default elsewhere
    int rate = 48000;
    int period_us = 10000;         // 10 ms ALSA period
    int buffer_periods = 4;        // 4 periods = 40 ms ALSA buffer
    std::string clips_dir = "data/clips";
    double beep_volume = 0.6;
    int beep_ttl_ms = 1000;
};

struct IpcParams {
    bool enabled = true;
    std::string cmd_endpoint = "ipc:///tmp/sw-reflex-cmd";
    std::string evt_endpoint = "ipc:///tmp/sw-reflex-evt";
    double range_hz = 10.0;        // max range events per second per sensor
    int default_ttl_ms = 1500;
};

// Forward head-level guard (sonar.mode = front). Same rule as a side ToF, other numbers:
//   close 1500 mm: at walking speed (~1.2 m/s) that is ~1.2 s of warning before contact;
//   confirm 2 readings: at 15 Hz the beep comes ~0.13 s after the obstacle crosses 1.5 m;
//   cooldown 3 s, then repeat while it is still close;
//   out_of_range 4000 mm: the HC-SR04 is rated to 4 m, and at 7 deg down the lower edge of its
//   +-15 deg cone (22 deg down) meets the floor only ~3.96 m ahead, so a reading under 4 m is a
//   real object, not the floor.
inline TofParams default_front_params() {
    TofParams p;
    p.close_mm = 1500;
    p.confirm = 2;
    p.cooldown_ms = 3000;
    p.median_window = 3;
    p.out_of_range_mm = 4000;
    return p;
}

struct Settings {
    TofParams tof;
    TofParams front = default_front_params();
    FloorParams floor;
    TofHwParams tof_hw;
    SonarHwParams sonar_hw;
    AudioParams audio;
    IpcParams ipc;
    LogParams log;
};

// Builds typed settings; unknown keys are appended to *unknown (if given).
Settings settings_from(const Config& c, std::vector<std::string>* unknown = nullptr);

}  // namespace sw
