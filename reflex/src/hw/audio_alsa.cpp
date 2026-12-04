// =============================================================================
// audio_alsa.cpp - ALSA playback sink (compiled when HAVE_ALSA is defined)
//
// ALSA BUFFER MODEL (why period = 10 ms, buffer = 4 periods = 40 ms):
//   The sound card reads samples from a ring buffer in kernel memory. The
//   buffer is split into "periods"; the card raises an interrupt each time it
//   finishes one period, which wakes our writer to refill.
//   * Latency: a sample we write now is heard after everything already queued
//     ahead of it, at most one full buffer = 40 ms. Smaller = faster beeps.
//   * Safety: if our thread is late by more than the buffer, the card runs out
//     (an "underrun", audible click). 40 ms is far more than the scheduling
//     delay of an idle-ish Pi 4 thread (< 1-2 ms typical).
//   * Interruption: we write one period (10 ms) at a time and check for a more
//     urgent item between periods; on interruption snd_pcm_drop() discards the
//     queued audio, so the switch happens within ~10 ms.
//   start_threshold = 1 period: playback starts as soon as the first 10 ms are
//   queued, not when the whole buffer is full (which would add 30 ms).
//
// Between items we call snd_pcm_drain() (play out what is queued) and then
// snd_pcm_prepare() so the device sits in the PREPARED state, ready to start on
// the very next write. The PCM handle itself stays open for the whole run.
// =============================================================================
#include "audio_sink.h"

#ifdef HAVE_ALSA
#include <alsa/asoundlib.h>
#endif

#include "../core/log.h"

namespace sw {

#ifdef HAVE_ALSA

bool alsa_available() { return true; }

namespace {

class AlsaSink : public AudioSink {
public:
    AlsaSink(std::string device, int period_us, int buffer_periods)
        : device_(std::move(device)), period_us_(period_us), buffer_periods_(buffer_periods) {}
    ~AlsaSink() override {
        if (pcm_) {
            snd_pcm_drain(pcm_);
            snd_pcm_close(pcm_);
        }
    }

    bool open(int rate, std::string* error) override {
        auto fail = [&](const char* what, int err) {
            if (error) *error = std::string(what) + ": " + snd_strerror(err) + " (device " + device_ + ")";
            return false;
        };
        int err = snd_pcm_open(&pcm_, device_.c_str(), SND_PCM_STREAM_PLAYBACK, 0);
        if (err < 0) { pcm_ = nullptr; return fail("snd_pcm_open", err); }

        // --- hardware parameters: format, channels, rate, period, buffer ---
        snd_pcm_hw_params_t* hw;
        snd_pcm_hw_params_alloca(&hw);
        snd_pcm_hw_params_any(pcm_, hw);
        if ((err = snd_pcm_hw_params_set_access(pcm_, hw, SND_PCM_ACCESS_RW_INTERLEAVED)) < 0) return fail("access", err);
        if ((err = snd_pcm_hw_params_set_format(pcm_, hw, SND_PCM_FORMAT_S16_LE)) < 0) return fail("format S16_LE", err);
        if ((err = snd_pcm_hw_params_set_channels(pcm_, hw, 2)) < 0) return fail("2 channels", err);
        unsigned int r = static_cast<unsigned int>(rate);
        if ((err = snd_pcm_hw_params_set_rate_near(pcm_, hw, &r, nullptr)) < 0) return fail("rate", err);
        // period in frames = rate * period_us / 1e6, e.g. 48000 * 0.010 = 480 frames
        snd_pcm_uframes_t period = static_cast<snd_pcm_uframes_t>(static_cast<long long>(r) * period_us_ / 1000000);
        if ((err = snd_pcm_hw_params_set_period_size_near(pcm_, hw, &period, nullptr)) < 0) return fail("period", err);
        snd_pcm_uframes_t buffer = period * static_cast<snd_pcm_uframes_t>(buffer_periods_);
        if ((err = snd_pcm_hw_params_set_buffer_size_near(pcm_, hw, &buffer)) < 0) return fail("buffer", err);
        if ((err = snd_pcm_hw_params(pcm_, hw)) < 0) return fail("hw_params", err);
        // The card may round our requests; read back what we really got.
        snd_pcm_hw_params_get_period_size(hw, &period, nullptr);
        snd_pcm_hw_params_get_buffer_size(hw, &buffer);

        // --- software parameters: when to start, when to wake us ---
        snd_pcm_sw_params_t* sw;
        snd_pcm_sw_params_alloca(&sw);
        snd_pcm_sw_params_current(pcm_, sw);
        snd_pcm_sw_params_set_start_threshold(pcm_, sw, period);  // start after 1 period
        snd_pcm_sw_params_set_avail_min(pcm_, sw, period);        // wake when 1 period is free
        if ((err = snd_pcm_sw_params(pcm_, sw)) < 0) return fail("sw_params", err);
        if ((err = snd_pcm_prepare(pcm_)) < 0) return fail("prepare", err);

        rate_ = static_cast<int>(r);
        period_ = static_cast<int>(period);
        buffer_ = static_cast<int>(buffer);
        logf("audio", "ALSA %s open: %d Hz stereo S16, period %d frames (%.1f ms), buffer %d frames (%.1f ms)",
             device_.c_str(), rate_, period_, 1000.0 * period_ / rate_, buffer_, 1000.0 * buffer_ / rate_);
        return true;
    }

    int rate() const override { return rate_; }
    int period_frames() const override { return period_; }

    bool write(const int16_t* stereo, int frames) override {
        while (frames > 0) {
            snd_pcm_sframes_t n = snd_pcm_writei(pcm_, stereo, static_cast<snd_pcm_uframes_t>(frames));
            if (n < 0) {
                // -EPIPE = underrun (we were late), -ESTRPIPE = suspended.
                // snd_pcm_recover() re-prepares the device; then we retry.
                n = snd_pcm_recover(pcm_, static_cast<int>(n), 1);
                if (n < 0) {
                    logf("audio", "ALSA write failed: %s", snd_strerror(static_cast<int>(n)));
                    return false;
                }
                continue;
            }
            stereo += n * 2;
            frames -= static_cast<int>(n);
        }
        return true;
    }

    void abort() override {
        snd_pcm_drop(pcm_);     // stop now, discard queued samples
        snd_pcm_prepare(pcm_);  // ready for the next item
    }

    void finish() override {
        snd_pcm_drain(pcm_);    // block until queued samples have played
        snd_pcm_prepare(pcm_);
    }

    std::string describe() const override { return "alsa:" + device_; }

private:
    std::string device_;
    int period_us_, buffer_periods_;
    snd_pcm_t* pcm_ = nullptr;
    int rate_ = 48000, period_ = 480, buffer_ = 1920;
};

}  // namespace

std::unique_ptr<AudioSink> make_alsa_sink(const std::string& device, int period_us, int buffer_periods) {
    return std::make_unique<AlsaSink>(device, period_us, buffer_periods);
}

#else

bool alsa_available() { return false; }
std::unique_ptr<AudioSink> make_alsa_sink(const std::string&, int, int) { return nullptr; }

#endif

}  // namespace sw
