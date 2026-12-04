// =============================================================================
// mailbox.h - "latest value" mailboxes between sensor threads and the logic thread
//
// WHAT: Reading  = one sensor sample (mm or "none", the monotonic time it was
//                  taken, a sequence number).
//       Mailbox  = holds only the NEWEST Reading of one sensor.
//       Notifier = a doorbell shared by all mailboxes; the logic thread sleeps on
//                  it and wakes the moment any sensor posts a new reading.
// WHY:  each sensor runs in its own thread at its own rate (ToF ~30 Hz, sonar
//       ~15 Hz). The logic thread only ever cares about the newest sample: if it
//       is late it should skip old samples, not work through a backlog. A mailbox
//       is exactly that - a queue of length 1 that overwrites.
//       The sensor thread never waits for the logic thread (the lock is held for
//       a few nanoseconds to copy 24 bytes), so slow audio or IPC can never delay
//       a sensor read.
// HOW:  put() overwrites the value and increments seq, then rings the doorbell.
//       The logic thread remembers the last seq it handled per sensor; a different
//       seq means "new sample". The Notifier uses a counter + condition variable,
//       so a ring that happens just before the logic thread starts waiting is not
//       lost (it sees counter != last and does not sleep).
// =============================================================================
#pragma once

#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>

namespace sw {

struct Reading {
    int mm = -1;          // distance in millimetres, -1 = no valid reading ("none")
    int64_t t_ns = 0;     // CLOCK_MONOTONIC time the sample was taken
    uint64_t seq = 0;     // increments on every put(); 0 = never written
    bool valid() const { return mm >= 0; }
};

class Notifier {
public:
    void notify() {
        {
            std::lock_guard<std::mutex> lock(m_);
            ++counter_;
        }
        cv_.notify_all();
    }

    // Wait until the counter differs from `last_seen` or the timeout passes.
    // Returns the current counter (store it and pass it in next time).
    uint64_t wait(uint64_t last_seen, std::chrono::milliseconds timeout) {
        std::unique_lock<std::mutex> lock(m_);
        cv_.wait_for(lock, timeout, [&] { return counter_ != last_seen; });
        return counter_;
    }

private:
    std::mutex m_;
    std::condition_variable cv_;
    uint64_t counter_ = 0;
};

class Mailbox {
public:
    explicit Mailbox(Notifier* notifier = nullptr) : notifier_(notifier) {}

    void put(int mm, int64_t t_ns) {
        {
            std::lock_guard<std::mutex> lock(m_);
            r_.mm = mm;
            r_.t_ns = t_ns;
            ++r_.seq;
        }
        if (notifier_) notifier_->notify();
    }

    Reading get() const {
        std::lock_guard<std::mutex> lock(m_);
        return r_;
    }

private:
    mutable std::mutex m_;
    Reading r_;
    Notifier* notifier_;
};

}  // namespace sw
