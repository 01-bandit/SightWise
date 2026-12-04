// =============================================================================
// pcm.h - audio buffers: synthesised beeps and loaded WAV clips
//
// WHAT: Pcm = a block of 16-bit stereo samples at the output sample rate.
//       make_beep_pattern() synthesises tone patterns in memory;
//       load_wav() reads a WAV file and converts it to the output format.
// WHY:  the audio thread should do nothing but copy samples to ALSA. All the
//       expensive work (synthesis, file reading, resampling) is done once,
//       before an item is queued: beeps are synthesised at startup and clips are
//       cached in RAM after their first use, so a hazard alert never waits for
//       the SD card.
// FORMAT: interleaved stereo S16 = L0 R0 L1 R1 ...; one "frame" = one L+R pair.
//       The headphone jack is stereo (D46), so a LEFT ToF beep is written only
//       into the left samples (right = 0) and the user hears which side it is.
// =============================================================================
#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace sw {

struct Pcm {
    int rate = 48000;               // frames per second
    std::vector<int16_t> samples;   // interleaved stereo: size = 2 * frames
    std::size_t frames() const { return samples.size() / 2; }
    double seconds() const { return rate > 0 ? static_cast<double>(frames()) / rate : 0.0; }
};
using PcmPtr = std::shared_ptr<const Pcm>;

enum class Channel { Left, Right, Both };

struct Tone {
    double freq_hz;
    int dur_ms;
    int gap_ms;  // silence after the tone
};

// Sine tones with a short raised-cosine fade in/out on each tone.
// Why the fade: starting a sine at full amplitude is a step in the waveform,
// which the ear hears as a click. Ramping the gain with 0.5*(1-cos(pi*i/N))
// over N = 5 ms makes the start smooth.
PcmPtr make_beep_pattern(const std::vector<Tone>& tones, Channel ch, double volume, int rate);

// The three P0 patterns used by sw-reflex (frequencies chosen to be easy to tell
// apart: side beeps mid-pitch, drop = two LOW long tones ("going down"),
// obstacle = four fast HIGH tones ("something right there")). In front mode (D51)
// the obstacle pattern, in both ears, is the "something ahead at head height" beep.
PcmPtr make_side_beep(Channel ch, double volume, int rate);
PcmPtr make_drop_beep(double volume, int rate);
PcmPtr make_obstacle_beep(double volume, int rate);

// Loads a PCM WAV (8/16/24/32-bit integer or 32-bit float, mono or stereo, any
// rate) and converts to stereo S16 at out_rate. Returns nullptr + error on failure.
PcmPtr load_wav(const std::string& path, int out_rate, std::string* error);

// Converts mono or stereo S16 at in_rate to stereo S16 at out_rate using linear
// interpolation (good enough for speech; exposed for unit tests).
PcmPtr convert_s16(const int16_t* data, std::size_t frames, int channels, int in_rate, int out_rate);

// Writes a stereo S16 WAV file (used by the "file:" audio sink for checking output).
bool save_wav(const std::string& path, const std::vector<int16_t>& stereo, int rate);

}  // namespace sw
