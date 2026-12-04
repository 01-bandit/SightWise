// =============================================================================
// arbiter.h - who gets the headphones? (decision D1: ONE owner of the speaker)
//
// WHAT: Arbiter decides the order in which audio items play. It is pure logic:
//       no threads, no ALSA, time passed in. AudioPlayer (app/audio_player.*)
//       wraps it with a mutex and a playback thread.
// WHY:  three sources want the user's ear: P0 = reflex beeps (a wall 40 cm away),
//       P1 = hazards from the camera pipeline ("car on your left"), P2 = info
//       ("the note is 500 rupees"). If they all played whenever they liked, the
//       urgent one could wait behind a long info sentence. One arbiter with
//       fixed rules makes the behaviour predictable and testable.
// RULES:
//   1. Lower number = more urgent: P0 > P1 > P2.
//   2. A more urgent item INTERRUPTS a less urgent one that is playing
//      (submit() returns Preempt; the player stops the current sound at the next
//      period boundary, ~10 ms, and the interrupted item is dropped - replaying a
//      half-spoken sentence later would be confusing and probably stale).
//   3. Same priority: first in, first out (a queue per priority).
//   4. Stale drop: an item older than its ttl_ms when it would start is thrown
//      away ("now - t > ttl_ms"). A hazard spoken 3 s late describes a scene that
//      no longer exists. Checked on submit and again when dequeued.
//   5. Mute (from Python, e.g. "quiet mode") silences P1/P2 only. P0 beeps are
//      safety reflexes and can never be muted. Muting also clears queued P1/P2
//      and asks the player to stop a playing P1/P2 item.
// =============================================================================
#pragma once

#include <cstdint>
#include <deque>
#include <optional>
#include <string>

#include "pcm.h"

namespace sw {

struct AudioItem {
    int priority = 2;        // 0 = beep (internal), 1 = hazard, 2 = info
    PcmPtr pcm;              // samples to play (already in output format)
    double t_wall = 0.0;     // when the item was created (Unix seconds)
    int ttl_ms = 1500;       // max age at start time; <= 0 = never stale
    int64_t sensor_t_ns = 0; // monotonic time of the triggering reading (latency log), 0 = none
    std::string label;       // for logs, e.g. "beep:tof_left" or "clip:car_left"
};

enum class SubmitResult { Queued, Preempt, DroppedMuted, DroppedStale };
const char* to_string(SubmitResult r);

class Arbiter {
public:
    static constexpr int kLevels = 3;

    SubmitResult submit(AudioItem item, double now_wall);

    // Next item to play (most urgent, oldest first), skipping stale ones.
    // `stale_dropped` (optional) receives how many were thrown away.
    std::optional<AudioItem> next(double now_wall, int* stale_dropped = nullptr);

    // Returns true if the currently playing item must be stopped (it is P1/P2
    // and mute was switched on).
    bool set_muted(bool on);
    bool muted() const { return muted_; }

    void on_start(const AudioItem& item) { playing_ = true; playing_priority_ = item.priority; }
    void on_finish() { playing_ = false; }
    std::optional<int> playing_priority() const {
        return playing_ ? std::optional<int>(playing_priority_) : std::nullopt;
    }
    std::size_t queued(int priority) const { return queues_[priority].size(); }
    bool empty() const;

    static bool is_stale(const AudioItem& item, double now_wall) {
        return item.ttl_ms > 0 && (now_wall - item.t_wall) * 1000.0 > item.ttl_ms;
    }

private:
    std::deque<AudioItem> queues_[kLevels];
    bool muted_ = false;
    bool playing_ = false;
    int playing_priority_ = 0;
};

}  // namespace sw
