// =============================================================================
// arbiter.cpp - implementation of the priority rules (see arbiter.h)
// =============================================================================
#include "arbiter.h"

#include <algorithm>

namespace sw {

const char* to_string(SubmitResult r) {
    switch (r) {
        case SubmitResult::Queued: return "queued";
        case SubmitResult::Preempt: return "preempt";
        case SubmitResult::DroppedMuted: return "dropped(muted)";
        case SubmitResult::DroppedStale: return "dropped(stale)";
    }
    return "?";
}

SubmitResult Arbiter::submit(AudioItem item, double now_wall) {
    item.priority = std::max(0, std::min(kLevels - 1, item.priority));
    if (muted_ && item.priority > 0) return SubmitResult::DroppedMuted;  // rule 5
    if (is_stale(item, now_wall)) return SubmitResult::DroppedStale;     // rule 4
    int p = item.priority;
    queues_[p].push_back(std::move(item));                                // rule 3
    if (playing_ && p < playing_priority_) return SubmitResult::Preempt; // rule 2
    return SubmitResult::Queued;
}

std::optional<AudioItem> Arbiter::next(double now_wall, int* stale_dropped) {
    int dropped = 0;
    std::optional<AudioItem> out;
    for (int p = 0; p < kLevels && !out; ++p) {    // rule 1: P0 first, then P1, P2
        while (!queues_[p].empty()) {
            AudioItem it = std::move(queues_[p].front());
            queues_[p].pop_front();
            if (is_stale(it, now_wall)) { ++dropped; continue; }  // rule 4 again
            out = std::move(it);
            break;
        }
    }
    if (stale_dropped) *stale_dropped = dropped;
    return out;
}

bool Arbiter::set_muted(bool on) {
    muted_ = on;
    if (!on) return false;
    queues_[1].clear();
    queues_[2].clear();
    return playing_ && playing_priority_ >= 1;
}

bool Arbiter::empty() const {
    for (const auto& q : queues_)
        if (!q.empty()) return false;
    return true;
}

}  // namespace sw
