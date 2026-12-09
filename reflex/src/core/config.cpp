// =============================================================================
// config.cpp - INI parsing and typed settings (see config.h)
// =============================================================================
#include "config.h"

#include <cstdlib>
#include <fstream>
#include <set>
#include <sstream>

namespace sw {

namespace {

std::string trim(const std::string& s) {
    std::size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    std::size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

}  // namespace

bool Config::load_file(const std::string& path, std::string* error) {
    std::ifstream f(path);
    if (!f) {
        if (error) *error = "cannot open config file " + path;
        return false;
    }
    std::stringstream ss;
    ss << f.rdbuf();
    return load_string(ss.str(), error);
}

bool Config::load_string(const std::string& text, std::string* error) {
    std::istringstream in(text);
    std::string line, section;
    int lineno = 0;
    while (std::getline(in, line)) {
        ++lineno;
        // strip comments: everything after '#' or ';'
        std::size_t c = line.find_first_of("#;");
        if (c != std::string::npos) line = line.substr(0, c);
        line = trim(line);
        if (line.empty()) continue;
        if (line.front() == '[') {
            if (line.back() != ']') {
                if (error) *error = "line " + std::to_string(lineno) + ": bad section header";
                return false;
            }
            section = trim(line.substr(1, line.size() - 2));
            continue;
        }
        std::size_t eq = line.find('=');
        if (eq == std::string::npos) {
            if (error) *error = "line " + std::to_string(lineno) + ": expected key = value";
            return false;
        }
        std::string key = trim(line.substr(0, eq));
        std::string val = trim(line.substr(eq + 1));
        kv_[section.empty() ? key : section + "." + key] = val;
    }
    return true;
}

bool Config::set(const std::string& assignment, std::string* error) {
    std::size_t eq = assignment.find('=');
    std::size_t dot = assignment.find('.');
    if (eq == std::string::npos || dot == std::string::npos || dot > eq) {
        if (error) *error = "expected section.key=value, got '" + assignment + "'";
        return false;
    }
    kv_[trim(assignment.substr(0, eq))] = trim(assignment.substr(eq + 1));
    return true;
}

std::string Config::get_str(const std::string& key, const std::string& def) const {
    auto it = kv_.find(key);
    return it == kv_.end() ? def : it->second;
}

int Config::get_int(const std::string& key, int def) const {
    auto it = kv_.find(key);
    if (it == kv_.end()) return def;
    char* end = nullptr;
    long v = std::strtol(it->second.c_str(), &end, 0);  // base 0: "0x30" works too
    return (end && *end == '\0') ? static_cast<int>(v) : def;
}

double Config::get_double(const std::string& key, double def) const {
    auto it = kv_.find(key);
    if (it == kv_.end()) return def;
    char* end = nullptr;
    double v = std::strtod(it->second.c_str(), &end);
    return (end && *end == '\0') ? v : def;
}

bool Config::get_bool(const std::string& key, bool def) const {
    auto it = kv_.find(key);
    if (it == kv_.end()) return def;
    const std::string& v = it->second;
    if (v == "1" || v == "true" || v == "yes" || v == "on") return true;
    if (v == "0" || v == "false" || v == "no" || v == "off") return false;
    return def;
}

Settings settings_from(const Config& c, std::vector<std::string>* unknown) {
    Settings s;
    std::set<std::string> known;
    // Helpers that read a key AND remember it as known.
    auto I = [&](const char* k, int& v) { known.insert(k); v = c.get_int(k, v); };
    auto D = [&](const char* k, double& v) { known.insert(k); v = c.get_double(k, v); };
    auto B = [&](const char* k, bool& v) { known.insert(k); v = c.get_bool(k, v); };
    auto S = [&](const char* k, std::string& v) { known.insert(k); v = c.get_str(k, v); };

    I("tof.close_mm", s.tof.close_mm);
    I("tof.confirm", s.tof.confirm);
    I("tof.cooldown_ms", s.tof.cooldown_ms);
    I("tof.median_window", s.tof.median_window);
    I("tof.out_of_range_mm", s.tof.out_of_range_mm);
    I("tof.rebeep_closer_mm", s.tof.rebeep_closer_mm);
    I("tof.release_mm", s.tof.release_mm);
    S("tof.i2c_bus", s.tof_hw.i2c_bus);
    S("tof.gpiochip", s.tof_hw.gpiochip);
    I("tof.left_xshut", s.tof_hw.left_xshut);
    I("tof.left_int", s.tof_hw.left_int);
    I("tof.left_addr", s.tof_hw.left_addr);
    I("tof.right_xshut", s.tof_hw.right_xshut);
    I("tof.right_int", s.tof_hw.right_int);
    I("tof.right_addr", s.tof_hw.right_addr);
    I("tof.timing_budget_us", s.tof_hw.timing_budget_us);
    D("tof.rate_hz", s.tof_hw.rate_hz);
    B("tof.use_int_pin", s.tof_hw.use_int_pin);
    B("tof.left_enabled", s.tof_hw.left_enabled);
    B("tof.right_enabled", s.tof_hw.right_enabled);

    I("floor.calib_ms", s.floor.calib_ms);
    D("floor.calib_min_valid", s.floor.calib_min_valid);
    I("floor.drop_mm", s.floor.drop_mm);
    I("floor.obstacle_mm", s.floor.obstacle_mm);
    I("floor.confirm", s.floor.confirm);
    I("floor.median_window", s.floor.median_window);
    I("floor.cooldown_ms", s.floor.cooldown_ms);
    I("floor.unknown_after", s.floor.unknown_after);
    S("sonar.mode", s.sonar_hw.mode);
    if (s.sonar_hw.mode != "front" && s.sonar_hw.mode != "floor") s.sonar_hw.mode = "front";  // typo -> safe default
    I("front.close_mm", s.front.close_mm);
    I("front.confirm", s.front.confirm);
    I("front.cooldown_ms", s.front.cooldown_ms);
    I("front.median_window", s.front.median_window);
    I("front.out_of_range_mm", s.front.out_of_range_mm);
    I("front.rebeep_closer_mm", s.front.rebeep_closer_mm);
    I("front.release_mm", s.front.release_mm);
    S("sonar.gpiochip", s.sonar_hw.gpiochip);
    I("sonar.trig", s.sonar_hw.trig);
    I("sonar.echo", s.sonar_hw.echo);
    I("sonar.ping_interval_ms", s.sonar_hw.ping_interval_ms);
    I("sonar.echo_timeout_ms", s.sonar_hw.echo_timeout_ms);
    I("sonar.min_mm", s.sonar_hw.min_mm);
    I("sonar.max_mm", s.sonar_hw.max_mm);
    B("sonar.enabled", s.sonar_hw.enabled);

    S("audio.device", s.audio.device);
    I("audio.rate", s.audio.rate);
    I("audio.period_us", s.audio.period_us);
    I("audio.buffer_periods", s.audio.buffer_periods);
    S("audio.clips_dir", s.audio.clips_dir);
    D("audio.beep_volume", s.audio.beep_volume);
    I("audio.beep_ttl_ms", s.audio.beep_ttl_ms);

    B("ipc.enabled", s.ipc.enabled);
    S("ipc.cmd_endpoint", s.ipc.cmd_endpoint);
    S("ipc.evt_endpoint", s.ipc.evt_endpoint);
    D("ipc.range_hz", s.ipc.range_hz);
    I("ipc.default_ttl_ms", s.ipc.default_ttl_ms);

    B("log.enabled", s.log.enabled);
    S("log.dir", s.log.dir);
    I("log.keep_runs", s.log.keep_runs);
    I("log.min_free_mb", s.log.min_free_mb);

    if (s.sonar_hw.ping_interval_ms < 60) s.sonar_hw.ping_interval_ms = 60;  // spec: >= 60 ms
    if (unknown)
        for (const auto& kv : c.all())
            if (!known.count(kv.first)) unknown->push_back(kv.first);
    return s;
}

}  // namespace sw
