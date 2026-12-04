// =============================================================================
// audio_player.cpp - implementation of the audio thread (see audio_player.h)
// =============================================================================
#include "audio_player.h"

#include <algorithm>
#include <chrono>

#include "../core/clock.h"
#include "../core/log.h"

namespace sw {

void AudioPlayer::start() {
    stop_ = false;
    thread_ = std::thread([this] { run(); });
}

void AudioPlayer::stop() {
    {
        std::lock_guard<std::mutex> lock(m_);
        stop_ = true;
        preempt_ = true;  // cut the current item short
    }
    cv_.notify_all();
    if (thread_.joinable()) thread_.join();
}

SubmitResult AudioPlayer::submit(AudioItem item) {
    std::string label = item.label;
    int prio = item.priority;
    SubmitResult r;
    {
        std::lock_guard<std::mutex> lock(m_);
        r = arb_.submit(std::move(item), wall_s());
        if (r == SubmitResult::Preempt) preempt_ = true;
    }
    cv_.notify_all();
    if (r == SubmitResult::DroppedMuted || r == SubmitResult::DroppedStale)
        logf("audio", "P%d %s %s", prio, label.c_str(), to_string(r));
    return r;
}

void AudioPlayer::set_muted(bool on) {
    std::lock_guard<std::mutex> lock(m_);
    if (arb_.set_muted(on)) preempt_ = true;  // a P1/P2 item is playing: stop it
}

bool AudioPlayer::idle() const {
    std::lock_guard<std::mutex> lock(m_);
    return !busy_ && arb_.empty();
}

bool AudioPlayer::wait_idle(int timeout_ms) const {
    auto end = std::chrono::steady_clock::now() + std::chrono::milliseconds(timeout_ms);
    while (std::chrono::steady_clock::now() < end) {
        if (idle()) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    return false;
}

void AudioPlayer::run() {
    while (true) {
        AudioItem item;
        {
            std::unique_lock<std::mutex> lock(m_);
            cv_.wait(lock, [&] { return stop_ || !arb_.empty(); });
            if (stop_) break;
            int stale = 0;
            auto next = arb_.next(wall_s(), &stale);
            if (stale > 0) logf("audio", "dropped %d stale item(s)", stale);
            if (!next) continue;
            item = std::move(*next);
            arb_.on_start(item);
            preempt_ = false;  // reset together with on_start (see header)
            busy_ = true;
        }

        bool interrupted = false;
        if (item.pcm) {
            logf("audio", "play P%d %s (%.2f s)", item.priority, item.label.c_str(), item.pcm->seconds());
            const int16_t* p = item.pcm->samples.data();
            std::size_t frames = item.pcm->frames();
            std::size_t pos = 0;
            const std::size_t chunk = static_cast<std::size_t>(std::max(1, sink_->period_frames()));
            bool first = true;
            while (pos < frames) {
                if (preempt_) { interrupted = true; break; }
                std::size_t n = std::min(chunk, frames - pos);
                if (!sink_->write(p + pos * 2, static_cast<int>(n))) break;
                if (first) {
                    first = false;
                    if (hook_) hook_(item, mono_ns());
                }
                pos += n;
            }
        }

        bool more;
        {
            std::lock_guard<std::mutex> lock(m_);
            more = !arb_.empty();
        }
        if (interrupted) {
            sink_->abort();  // discard what is still queued in the device
            ++interrupted_;
            logf("audio", "interrupted P%d %s", item.priority, item.label.c_str());
        } else {
            // If another item is waiting, keep the device running and write it
            // straight after; otherwise let this one play out.
            if (!more) sink_->finish();
            ++played_;
        }
        {
            std::lock_guard<std::mutex> lock(m_);
            arb_.on_finish();
            busy_ = false;
        }
    }
}

}  // namespace sw
