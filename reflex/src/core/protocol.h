// =============================================================================
// protocol.h - the sw-reflex <-> Python message protocol (JSON over ZeroMQ)
//
// WHAT: parse_command() validates one command from Python; *_event() build the
//       JSON events reflex publishes. This file is the C++ half of the contract;
//       the Python half is ipc/protocol.py. Both must change together.
// WHY:  keeping the protocol in a pure module (no ZeroMQ, no threads) means it is
//       unit-tested on any machine, and the IPC transport stays a dumb pipe.
//
// Commands (Python PUSH -> reflex PULL, ipc:///tmp/sw-reflex-cmd):
//   {"type":"alert","priority":1|2,"clip":"<phrase_id>","ttl_ms":1500,"t":<time.time()>}
//   {"type":"alert","priority":1|2,"wav":"/abs/path.wav","ttl_ms":1500,"t":...}
//   {"type":"mute","on":true|false}        mutes P1/P2 only, never P0 beeps
//   {"type":"beeps","on":true|false}       range-sensor beeps on/off ("safety off" voice command);
//                                          sensors keep measuring and logging. On when sw-reflex starts;
//                                          sw-main may switch it off at start-up (config.SAFETY_AT_START).
//   {"type":"recalibrate"}                 redo the floor baseline
//   {"type":"ping","id":<int>}             reflex answers with a pong event
// Events (reflex PUB -> Python SUB, ipc:///tmp/sw-reflex-evt):
//   {"type":"range","sensor":"tof_left"|"tof_right"|"sonar","mm":<int|null>,"t":...}
//   {"type":"floor","state":"ok"|"drop"|"obstacle"|"unknown",
//    "baseline_mm":<int|null>,"delta_mm":<int|null>,"t":...}
//   {"type":"beep","sensor":...,"mm":...,"t":...}
//   {"type":"pong","id":<int>,"t":...}
// =============================================================================
#pragma once

#include <cstdint>
#include <optional>
#include <string>

namespace sw {

enum class CmdType { Invalid, Alert, Mute, Beeps, Recalibrate, Ping };

struct Command {
    CmdType type = CmdType::Invalid;
    // alert
    int priority = 0;        // 1 = hazard, 2 = info (0 is reserved for internal beeps)
    std::string clip;        // phrase id -> <clips_dir>/<clip>.wav
    std::string wav;         // absolute path to a WAV file
    int ttl_ms = 1500;       // drop the alert if it could not start within this time
    double t = 0.0;          // Python time.time() when sent; 0 = not given
    // mute
    bool mute_on = false;
    // beeps
    bool beeps_on = true;
    // ping
    int64_t id = 0;
    // set when type == Invalid
    std::string error;
};

// Parse + validate. Never throws; on any problem returns type Invalid with error.
Command parse_command(const std::string& text, int default_ttl_ms = 1500);

// A clip id must be a relative name made of [A-Za-z0-9_-./] with no "..",
// so a command can never make reflex open a file outside the clips folder.
bool is_safe_clip_id(const std::string& id);

std::string range_event(const std::string& sensor, std::optional<int> mm, double t);
std::string floor_event(const std::string& state, std::optional<int> baseline_mm,
                        std::optional<int> delta_mm, double t);
std::string beep_event(const std::string& sensor, std::optional<int> mm, double t);
std::string pong_event(int64_t id, double t);

}  // namespace sw
