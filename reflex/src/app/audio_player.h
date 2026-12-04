// =============================================================================
// audio_player.h - the audio thread: arbiter + sink + interruption
//
// WHAT: AudioPlayer owns the AudioSink (ALSA or null) and the Arbiter. Any
//       thread may call submit(); one dedicated thread plays items in arbiter
//       order, one ALSA period (~10 ms) at a time.
// WHY:  only ONE place in the system touches the speaker (D1). Sensor and IPC
//       threads hand over an item and return immediately: submit() takes a mutex
//       for a few microseconds and never waits for audio to play, so a beep
//       request can never block a sensor thread.
// HOW (mutex + condition variable queue):
//   submit():  lock, arbiter.submit(), if the result is Preempt set the atomic
//              flag `preempt_`, unlock, wake the audio thread.
//   thread:    sleep on the condition variable until the arbiter has an item;
//              take it; write it period by period; before each period check
//              `preempt_` - if set, sink.abort() (drop queued audio) and go
//              back to the arbiter, which hands out the more urgent item next.
//   preempt_ is reset under the same lock as arbiter.on_start(), so a flag set
//   for the OLD item can never cut off the NEW one.
// =============================================================================
#pragma once

#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>

#include "../core/arbiter.h"
#include "../hw/audio_sink.h"

namespace sw {

class AudioPlayer {
public:
    // Called from the audio thread right after the FIRST period of an item was
    // accepted by the sink, with the monotonic time of that moment.
    using FirstWriteHook = std::function<void(const AudioItem&, int64_t t_write_ns)>;

    explicit AudioPlayer(std::unique_ptr<AudioSink> sink) : sink_(std::move(sink)) {}
    ~AudioPlayer() { stop(); }

    void set_first_write_hook(FirstWriteHook h) { hook_ = std::move(h); }
    void start();
    void stop();

    SubmitResult submit(AudioItem item);
    void set_muted(bool on);

    int rate() const { return sink_->rate(); }
    std::string describe() const { return sink_->describe(); }
    bool idle() const;
    bool wait_idle(int timeout_ms) const;  // for --selftest
    int played() const { return played_; }
    int interrupted() const { return interrupted_; }

private:
    void run();

    std::unique_ptr<AudioSink> sink_;
    Arbiter arb_;
    mutable std::mutex m_;
    std::condition_variable cv_;
    std::atomic<bool> preempt_{false};
    bool stop_ = false;
    bool busy_ = false;
    std::thread thread_;
    FirstWriteHook hook_;
    std::atomic<int> played_{0}, interrupted_{0};
};

}  // namespace sw
