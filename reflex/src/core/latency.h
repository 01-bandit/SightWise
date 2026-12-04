// =============================================================================
// latency.h - collects obstacle-to-sound latencies and prints p50 / p95
//
// WHAT: LatencyLog::add(ms) stores one sample; summary() returns count, p50,
//       p95 and max. percentile() is a plain function so it can be unit-tested.
// WHY:  Phase 4.4 target: obstacle -> beep p95 < 100 ms on the Pi. We measure
//       from the SENSOR timestamp (when the reading that triggered the beep was
//       taken; for the HC-SR04 it is the kernel's edge timestamp) to the moment
//       the first period of the beep was handed to ALSA (snd_pcm_writei returned).
//       The extra time until sound leaves the jack is at most the ALSA buffer
//       (4 x 10 ms) and is reported separately in the README.
// HOW:  percentile p of n sorted samples uses the "nearest rank" method:
//       rank = ceil(p/100 * n), value = sorted[rank - 1]. Example: 20 samples,
//       p95 -> rank ceil(19) = 19 -> the 19th smallest value.
// =============================================================================
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <mutex>
#include <string>
#include <vector>

namespace sw {

inline double percentile(std::vector<double> v, double p) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    std::size_t rank = static_cast<std::size_t>(std::ceil(p / 100.0 * static_cast<double>(v.size())));
    if (rank < 1) rank = 1;
    if (rank > v.size()) rank = v.size();
    return v[rank - 1];
}

class LatencyLog {
public:
    void add(double ms) {
        std::lock_guard<std::mutex> lock(m_);
        samples_.push_back(ms);
    }
    std::vector<double> samples() const {
        std::lock_guard<std::mutex> lock(m_);
        return samples_;
    }
    std::string summary() const {
        auto s = samples();
        if (s.empty()) return "no beeps were triggered, no latency samples";
        char buf[160];
        std::snprintf(buf, sizeof buf, "n=%zu p50=%.2f ms p95=%.2f ms max=%.2f ms",
                      s.size(), percentile(s, 50), percentile(s, 95), *std::max_element(s.begin(), s.end()));
        return buf;
    }

private:
    mutable std::mutex m_;
    std::vector<double> samples_;
};

}  // namespace sw
