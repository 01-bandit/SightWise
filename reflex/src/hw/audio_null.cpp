// =============================================================================
// audio_null.cpp - the no-sound-card audio sink (see audio_sink.h)
//
// WHAT: accepts samples and sleeps for exactly as long as they would take to
//       play, so the arbiter sees realistic timing (a 2 s clip really "plays"
//       for 2 s and can be interrupted part-way). With a path, it also appends
//       every sample to a buffer that is saved as a WAV file on exit.
// WHY:  the laptop build may have no ALSA headers, and CI-style runs should not
//       make noise. The recorded WAV proves stereo routing (left ToF beep only
//       in the left channel) without listening.
// HOW:  real-time pacing with an absolute schedule (sleep_until(next)) instead
//       of sleep_for(duration): small oversleeps do not accumulate into drift.
// =============================================================================
#include <chrono>
#include <thread>
#include <vector>

#include "../core/log.h"
#include "../core/pcm.h"
#include "audio_sink.h"

namespace sw {

namespace {

class NullSink : public AudioSink {
public:
    NullSink(std::string path, int period_us) : path_(std::move(path)), period_us_(period_us) {}
    ~NullSink() override {
        if (!path_.empty()) {
            if (save_wav(path_, recorded_, rate_))
                logf("audio", "recorded %.2f s of output to %s", recorded_.size() / 2.0 / rate_, path_.c_str());
            else
                logf("audio", "could not write %s", path_.c_str());
        }
    }

    bool open(int rate, std::string*) override {
        rate_ = rate;
        period_ = rate * period_us_ / 1000000;
        if (period_ < 1) period_ = 1;
        return true;
    }
    int rate() const override { return rate_; }
    int period_frames() const override { return period_; }

    bool write(const int16_t* stereo, int frames) override {
        auto now = std::chrono::steady_clock::now();
        if (!active_ || next_ < now) next_ = now;  // device was idle: start "playing" now
        active_ = true;
        next_ += std::chrono::microseconds(static_cast<int64_t>(frames) * 1000000 / rate_);
        if (!path_.empty()) recorded_.insert(recorded_.end(), stereo, stereo + frames * 2);
        // Like ALSA with a small buffer: return once the device has room again,
        // i.e. roughly when the PREVIOUS period has been played.
        auto wake = next_ - std::chrono::microseconds(period_us_);
        std::this_thread::sleep_until(wake);
        return true;
    }
    void abort() override { active_ = false; }
    void finish() override {
        std::this_thread::sleep_until(next_);
        active_ = false;
    }
    std::string describe() const override {
        return path_.empty() ? "null (no sound card)" : "file:" + path_;
    }

private:
    std::string path_;
    int period_us_;
    int rate_ = 48000;
    int period_ = 480;
    bool active_ = false;
    std::chrono::steady_clock::time_point next_{};
    std::vector<int16_t> recorded_;
};

}  // namespace

std::unique_ptr<AudioSink> make_null_sink(const std::string& wav_path, int period_us) {
    return std::make_unique<NullSink>(wav_path, period_us);
}

}  // namespace sw
