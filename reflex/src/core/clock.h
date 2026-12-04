// =============================================================================
// clock.h - the two clocks sw-reflex uses, and how to convert between them
//
// WHAT: mono_ns()  = CLOCK_MONOTONIC in nanoseconds (never jumps, starts at boot).
//       wall_s()   = Unix time in seconds as a double, the same number Python's
//                    time.time() returns.
//       mono_to_wall(t) converts a monotonic timestamp into wall time.
// WHY:  * Measuring intervals (cooldowns, pulse widths, latency) must use a clock
//         that cannot jump when NTP or the user changes the date -> monotonic.
//       * libgpiod v2 stamps GPIO edge events with CLOCK_MONOTONIC by default, so
//         using the SAME clock here lets us subtract a kernel edge timestamp from
//         "now" directly (that is how the latency log works).
//       * Messages to/from Python carry "t" = time.time(), so the IPC layer needs
//         wall time. Python and reflex run on the same Pi, so both see one clock.
// HOW:  mono_to_wall(t) = wall_now - (mono_now - t). Example: a reading taken
//       25 ms ago (mono_now - t = 25e6 ns) gets wall time "now minus 0.025 s".
// =============================================================================
#pragma once

#include <cstdint>
#include <ctime>

namespace sw {

inline int64_t mono_ns() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

inline int64_t mono_ms() { return mono_ns() / 1000000LL; }

inline double wall_s() {
    timespec ts{};
    clock_gettime(CLOCK_REALTIME, &ts);
    return static_cast<double>(ts.tv_sec) + static_cast<double>(ts.tv_nsec) * 1e-9;
}

inline double mono_to_wall(int64_t t_mono_ns) {
    int64_t age_ns = mono_ns() - t_mono_ns;
    return wall_s() - static_cast<double>(age_ns) * 1e-9;
}

}  // namespace sw
