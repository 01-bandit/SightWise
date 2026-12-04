// =============================================================================
// log.h - timestamped logging to stdout
//
// WHAT: one function, sw::logf(tag, printf-format, ...), that prints a line like
//       "2026-12-04 18:00:00.123 [floor] state ok -> drop (delta +262 mm)".
// WHY:  sw-reflex runs as a systemd service on the Pi. Anything written to stdout
//       ends up in the journal (`journalctl -u sw-reflex`), so plain stdout lines
//       with a wall-clock timestamp are all the logging we need.
// HOW:  several threads log at once (sensors, audio, IPC), so a mutex makes each
//       line atomic (no half-lines mixed together) and we flush after every line
//       so the journal sees it immediately even when stdout is a pipe.
// =============================================================================
#pragma once

#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <ctime>
#include <mutex>

namespace sw {

inline std::mutex& log_mutex() {
    static std::mutex m;  // one mutex shared by every thread in the program
    return m;
}

// printf-style logger. The attribute lets the compiler check the format string.
inline void logf(const char* tag, const char* fmt, ...) __attribute__((format(printf, 2, 3)));

inline void logf(const char* tag, const char* fmt, ...) {
    using namespace std::chrono;
    auto now = system_clock::now();
    std::time_t secs = system_clock::to_time_t(now);
    int ms = static_cast<int>(duration_cast<milliseconds>(now.time_since_epoch()).count() % 1000);
    std::tm local{};
    localtime_r(&secs, &local);  // thread-safe version of localtime()
    char stamp[32];
    std::strftime(stamp, sizeof stamp, "%Y-%m-%d %H:%M:%S", &local);

    std::lock_guard<std::mutex> lock(log_mutex());
    std::fprintf(stdout, "%s.%03d [%s] ", stamp, ms, tag);
    va_list args;
    va_start(args, fmt);
    std::vfprintf(stdout, fmt, args);
    va_end(args);
    std::fputc('\n', stdout);
    std::fflush(stdout);
}

}  // namespace sw
