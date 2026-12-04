// =============================================================================
// audio_sink.h - where samples go: ALSA (the Pi's headphone jack) or a fallback
//
// WHAT: AudioSink is the interface the audio thread writes to.
//       make_alsa_sink(): real playback through ALSA (audio_alsa.cpp, HAVE_ALSA)
//       make_null_sink(): no sound card needed; plays "silently" in real time,
//                         optionally recording everything into a WAV file so we
//                         can listen to / inspect what WOULD have played.
// WHY:  the device is opened ONCE at startup and kept open. Starting `aplay` per
//       alert cost 138 ms (measured, HANDOFF.md) - more than our whole 100 ms
//       latency budget. With the device already open and prepared, a beep only
//       costs one snd_pcm_writei() call.
// CONTRACT:
//   open()    configure for interleaved stereo S16 at ~rate (actual rate()).
//   write()   blocks until `frames` frames are queued in the device buffer.
//   abort()   throw away everything still queued (used on interruption) so the
//             new, more urgent sound starts immediately.
//   finish()  let the queued samples play out, then get ready for the next item.
// =============================================================================
#pragma once

#include <cstdint>
#include <memory>
#include <string>

namespace sw {

class AudioSink {
public:
    virtual ~AudioSink() = default;
    virtual bool open(int rate, std::string* error) = 0;
    virtual int rate() const = 0;
    virtual int period_frames() const = 0;
    virtual bool write(const int16_t* stereo, int frames) = 0;
    virtual void abort() = 0;
    virtual void finish() = 0;
    virtual std::string describe() const = 0;
};

// Returns nullptr when sw-reflex was built without ALSA.
std::unique_ptr<AudioSink> make_alsa_sink(const std::string& device, int period_us, int buffer_periods);

// wav_path empty = discard samples; otherwise everything played is saved there on exit.
std::unique_ptr<AudioSink> make_null_sink(const std::string& wav_path, int period_us);

bool alsa_available();

}  // namespace sw
