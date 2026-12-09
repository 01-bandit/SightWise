// =============================================================================
// protocol.cpp - command validation and event serialisation (see protocol.h)
//
// Validation is strict on purpose: a malformed command is logged and ignored
// instead of half-working (e.g. an alert with BOTH clip and wav is rejected,
// because we could not know which one the sender meant).
// =============================================================================
#include "protocol.h"

#include <cmath>
#include <cstdio>

#include "json.h"

namespace sw {

namespace {

Command invalid(const std::string& why) {
    Command c;
    c.type = CmdType::Invalid;
    c.error = why;
    return c;
}

// True if v is a JSON number with no fractional part (JSON has no int type).
bool is_integer(const json::Value* v) {
    return v && v->is_number() && std::isfinite(v->num) && std::floor(v->num) == v->num;
}

std::string opt_int(std::optional<int> v) {
    return v ? std::to_string(*v) : std::string("null");
}

}  // namespace

bool is_safe_clip_id(const std::string& id) {
    if (id.empty() || id.size() > 200) return false;
    if (id[0] == '/' || id[0] == '.') return false;     // no absolute or hidden paths
    if (id.find("..") != std::string::npos) return false;  // no climbing out of clips_dir
    for (char c : id) {
        bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                  c == '_' || c == '-' || c == '.' || c == '/';
        if (!ok) return false;
    }
    return true;
}

Command parse_command(const std::string& text, int default_ttl_ms) {
    json::Value root;
    std::string err;
    if (!json::parse(text, root, &err)) return invalid("bad JSON: " + err);
    if (!root.is_object()) return invalid("command must be a JSON object");
    const json::Value* type = root.get("type");
    if (!type || !type->is_string()) return invalid("missing string field 'type'");

    Command c;
    const std::string& t = type->str;

    if (t == "alert") {
        c.type = CmdType::Alert;
        const json::Value* pr = root.get("priority");
        if (!is_integer(pr) || (pr->num != 1 && pr->num != 2))
            return invalid("alert.priority must be 1 or 2");
        c.priority = static_cast<int>(pr->num);

        const json::Value* clip = root.get("clip");
        const json::Value* wav = root.get("wav");
        bool has_clip = clip && !clip->is_null();
        bool has_wav = wav && !wav->is_null();
        if (has_clip == has_wav) return invalid("alert needs exactly one of 'clip' or 'wav'");
        if (has_clip) {
            if (!clip->is_string() || !is_safe_clip_id(clip->str))
                return invalid("alert.clip must be a safe relative phrase id");
            c.clip = clip->str;
        } else {
            if (!wav->is_string() || wav->str.empty() || wav->str[0] != '/')
                return invalid("alert.wav must be an absolute path");
            c.wav = wav->str;
        }

        c.ttl_ms = default_ttl_ms;
        if (const json::Value* ttl = root.get("ttl_ms")) {
            if (!ttl->is_number() || ttl->num <= 0 || ttl->num > 600000)
                return invalid("alert.ttl_ms must be a positive number (ms)");
            c.ttl_ms = static_cast<int>(ttl->num);
        }
        if (const json::Value* ts = root.get("t")) {
            if (!ts->is_number() || ts->num < 0) return invalid("alert.t must be a number");
            c.t = ts->num;
        }
        return c;
    }
    if (t == "mute") {
        const json::Value* on = root.get("on");
        if (!on || !on->is_bool()) return invalid("mute.on must be true or false");
        c.type = CmdType::Mute;
        c.mute_on = on->b;
        return c;
    }
    if (t == "beeps") {
        const json::Value* on = root.get("on");
        if (!on || !on->is_bool()) return invalid("beeps.on must be true or false");
        c.type = CmdType::Beeps;
        c.beeps_on = on->b;
        return c;
    }
    if (t == "recalibrate") {
        c.type = CmdType::Recalibrate;
        return c;
    }
    if (t == "ping") {
        const json::Value* id = root.get("id");
        if (!is_integer(id)) return invalid("ping.id must be an integer");
        c.type = CmdType::Ping;
        c.id = static_cast<int64_t>(id->num);
        return c;
    }
    return invalid("unknown command type '" + t + "'");
}

// Events are built with snprintf: they are flat objects with known fields, so
// this is simpler than building a Value tree. "%.6f" gives microsecond precision
// for the Unix timestamp (1.7e9 s has 10 integer digits; a double holds ~16).

std::string range_event(const std::string& sensor, std::optional<int> mm, double t) {
    char buf[256];
    std::snprintf(buf, sizeof buf, "{\"type\":\"range\",\"sensor\":%s,\"mm\":%s,\"t\":%.6f}",
                  json::quote(sensor).c_str(), opt_int(mm).c_str(), t);
    return buf;
}

std::string floor_event(const std::string& state, std::optional<int> baseline_mm,
                        std::optional<int> delta_mm, double t) {
    char buf[256];
    std::snprintf(buf, sizeof buf,
                  "{\"type\":\"floor\",\"state\":%s,\"baseline_mm\":%s,\"delta_mm\":%s,\"t\":%.6f}",
                  json::quote(state).c_str(), opt_int(baseline_mm).c_str(),
                  opt_int(delta_mm).c_str(), t);
    return buf;
}

std::string beep_event(const std::string& sensor, std::optional<int> mm, double t) {
    char buf[256];
    std::snprintf(buf, sizeof buf, "{\"type\":\"beep\",\"sensor\":%s,\"mm\":%s,\"t\":%.6f}",
                  json::quote(sensor).c_str(), opt_int(mm).c_str(), t);
    return buf;
}

std::string pong_event(int64_t id, double t) {
    char buf[128];
    std::snprintf(buf, sizeof buf, "{\"type\":\"pong\",\"id\":%lld,\"t\":%.6f}",
                  static_cast<long long>(id), t);
    return buf;
}

}  // namespace sw
