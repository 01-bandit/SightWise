// =============================================================================
// sonar_math.h - HC-SR04 echo pulse width -> distance
//
// WHAT: converts the measured ECHO pulse width into millimetres, or -1 = none.
// WHY:  the HC-SR04 raises ECHO when it sends its 40 kHz burst and lowers it
//       when the echo returns, so the pulse width is the sound's round-trip time.
//       Speed of sound at ~20 C is 343 m/s = 0.343 mm/us. The sound goes there
//       AND back, so distance = width_us * 0.343 / 2 = width_us * 0.1715 mm.
//       Example: flat floor at 2400 mm -> 2400 / 0.1715 = 13,994 us = 14 ms.
//       30 ms without the echo ending means ~5.1 m - beyond anything we care
//       about (and many HC-SR04 boards hold ECHO high ~38 ms when nothing
//       answers) - so it counts as "no echo".
// Kept separate from the GPIO code so the conversion can be unit-tested.
// =============================================================================
#pragma once

#include <cmath>
#include <cstdint>

namespace sw {

constexpr double kMmPerUs = 0.1715;  // 343 m/s / 2, in mm per microsecond

// width_ns <= 0 means "no complete pulse seen".
inline int sonar_reading_mm(int64_t width_ns, int min_mm, int max_mm, int timeout_ms) {
    if (width_ns <= 0 || width_ns > static_cast<int64_t>(timeout_ms) * 1000000LL) return -1;
    int mm = static_cast<int>(std::lround(static_cast<double>(width_ns) / 1000.0 * kMmPerUs));
    if (mm < min_mm || mm > max_mm) return -1;  // closer than the blind zone / implausibly far
    return mm;
}

}  // namespace sw
