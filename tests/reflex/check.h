// =============================================================================
// check.h - a 40-line unit test framework (no external dependency)
//
// WHAT: TEST(name) { ... } defines a test; CHECK(cond) and CHECK_EQ(a, b) record
//       failures with file:line; TEST_MAIN() runs every registered test and
//       returns non-zero if anything failed, which is what ctest looks at.
// WHY:  the Pi and the laptop both have only g++/cmake; vendoring a big test
//       framework is not needed for a few dozen checks.
// =============================================================================
#pragma once

#include <cstdio>
#include <functional>
#include <string>
#include <vector>

namespace check {

struct Registry {
    std::vector<std::pair<const char*, std::function<void()>>> tests;
    int failures = 0;
    int checks = 0;
    static Registry& get() {
        static Registry r;
        return r;
    }
};

struct Registrar {
    Registrar(const char* name, std::function<void()> fn) { Registry::get().tests.emplace_back(name, fn); }
};

inline int run_all() {
    auto& r = Registry::get();
    for (auto& t : r.tests) {
        int before = r.failures;
        t.second();
        std::printf("[%s] %s\n", r.failures == before ? " OK " : "FAIL", t.first);
    }
    std::printf("%d checks, %d failures\n", r.checks, r.failures);
    return r.failures == 0 ? 0 : 1;
}

}  // namespace check

#define TEST(name)                                                   \
    static void name();                                              \
    static check::Registrar reg_##name(#name, name);                 \
    static void name()

#define CHECK(cond)                                                                   \
    do {                                                                              \
        ++check::Registry::get().checks;                                              \
        if (!(cond)) {                                                                \
            ++check::Registry::get().failures;                                        \
            std::printf("  %s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond);    \
        }                                                                             \
    } while (0)

#define CHECK_EQ(a, b)                                                                          \
    do {                                                                                        \
        ++check::Registry::get().checks;                                                        \
        auto va_ = (a);                                                                         \
        auto vb_ = (b);                                                                         \
        if (!(va_ == vb_)) {                                                                    \
            ++check::Registry::get().failures;                                                  \
            std::printf("  %s:%d: CHECK_EQ failed: %s == %s (%s vs %s)\n", __FILE__, __LINE__, #a, #b, \
                        std::to_string(va_).c_str(), std::to_string(vb_).c_str());              \
        }                                                                                       \
    } while (0)

#define TEST_MAIN() \
    int main() { return check::run_all(); }
