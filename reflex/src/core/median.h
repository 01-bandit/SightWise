// =============================================================================
// median.h - sliding-window median filter
//
// WHAT: keeps the last N values and returns their median.
// WHY:  range sensors produce occasional wild single readings (a ToF catching a
//       hand, an ultrasonic echo off a far wall). A mean would be dragged by one
//       outlier; a median ignores it as long as outliers are fewer than half of
//       the window. With N = 5, up to 2 bad readings in a row cannot move the
//       output at all - that is why a 2-reading head-nod spike is ignored by the
//       floor detector. With N = 3 (the ToFs), 1 bad reading is ignored.
// HOW:  a deque holds the window (push to the back, pop the oldest from the
//       front). median() copies the window, sorts the copy (N is 3 or 5, so the
//       sort is a handful of comparisons) and takes the middle element. For an
//       even count it averages the two middle elements.
// =============================================================================
#pragma once

#include <algorithm>
#include <cstddef>
#include <deque>
#include <vector>

namespace sw {

template <typename T = int>
class MedianFilter {
public:
    explicit MedianFilter(std::size_t window) : window_(window == 0 ? 1 : window) {}

    void push(T value) {
        buf_.push_back(value);
        if (buf_.size() > window_) buf_.pop_front();  // forget the oldest value
    }

    bool empty() const { return buf_.empty(); }
    std::size_t size() const { return buf_.size(); }
    bool full() const { return buf_.size() == window_; }
    void clear() { buf_.clear(); }

    // Precondition: !empty().
    T median() const {
        std::vector<T> sorted(buf_.begin(), buf_.end());
        std::sort(sorted.begin(), sorted.end());
        std::size_t n = sorted.size();
        if (n % 2 == 1) return sorted[n / 2];
        return (sorted[n / 2 - 1] + sorted[n / 2]) / 2;
    }

private:
    std::size_t window_;
    std::deque<T> buf_;
};

}  // namespace sw
