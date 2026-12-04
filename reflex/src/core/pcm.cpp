// =============================================================================
// pcm.cpp - beep synthesis, WAV reading/writing and sample-rate conversion
// =============================================================================
#include "pcm.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <cstdio>
#include <cstring>
#include <fstream>

namespace sw {

PcmPtr make_beep_pattern(const std::vector<Tone>& tones, Channel ch, double volume, int rate) {
    auto pcm = std::make_shared<Pcm>();
    pcm->rate = rate;
    const double amp = 32767.0 * std::max(0.0, std::min(1.0, volume));
    const int fade = rate * 5 / 1000;  // 5 ms fade length in frames
    for (const Tone& t : tones) {
        int n = rate * t.dur_ms / 1000;
        for (int i = 0; i < n; ++i) {
            // gain ramps 0 -> 1 over the first `fade` frames and 1 -> 0 over the last.
            double g = 1.0;
            if (i < fade) g = 0.5 * (1.0 - std::cos(M_PI * i / fade));
            else if (i > n - fade) g = 0.5 * (1.0 - std::cos(M_PI * (n - i) / fade));
            // sample i of a sine at f Hz: sin(2*pi*f*i/rate)
            auto s = static_cast<int16_t>(amp * g * std::sin(2.0 * M_PI * t.freq_hz * i / rate));
            pcm->samples.push_back(ch == Channel::Right ? 0 : s);  // left sample
            pcm->samples.push_back(ch == Channel::Left ? 0 : s);   // right sample
        }
        int gap = rate * t.gap_ms / 1000;
        pcm->samples.insert(pcm->samples.end(), static_cast<std::size_t>(gap) * 2, 0);
    }
    return pcm;
}

PcmPtr make_side_beep(Channel ch, double volume, int rate) {
    return make_beep_pattern({{1000, 110, 50}, {1000, 110, 0}}, ch, volume, rate);
}

PcmPtr make_drop_beep(double volume, int rate) {
    return make_beep_pattern({{400, 220, 90}, {300, 260, 0}}, Channel::Both, volume, rate);
}

PcmPtr make_obstacle_beep(double volume, int rate) {
    return make_beep_pattern({{1600, 60, 40}, {1600, 60, 40}, {1600, 60, 40}, {1600, 60, 0}},
                             Channel::Both, volume, rate);
}

PcmPtr convert_s16(const int16_t* data, std::size_t frames, int channels, int in_rate, int out_rate) {
    auto pcm = std::make_shared<Pcm>();
    pcm->rate = out_rate;
    if (frames == 0 || in_rate <= 0 || out_rate <= 0 || channels < 1) return pcm;
    // Output frame j sits at input position x = j * in_rate / out_rate.
    // We blend the two neighbouring input frames: s = s[i] * (1 - f) + s[i+1] * f
    // with i = floor(x), f = x - i (linear interpolation).
    std::size_t out_frames = static_cast<std::size_t>(
        static_cast<double>(frames) * out_rate / in_rate);
    pcm->samples.resize(out_frames * 2);
    const double step = static_cast<double>(in_rate) / out_rate;
    for (std::size_t j = 0; j < out_frames; ++j) {
        double x = j * step;
        std::size_t i = static_cast<std::size_t>(x);
        double f = x - static_cast<double>(i);
        std::size_t i2 = (i + 1 < frames) ? i + 1 : i;
        for (int c = 0; c < 2; ++c) {
            int src_c = (channels == 1) ? 0 : c;  // mono: copy to both ears (upmix)
            double a = data[i * channels + src_c];
            double b = data[i2 * channels + src_c];
            pcm->samples[j * 2 + c] = static_cast<int16_t>(std::lround(a + (b - a) * f));
        }
    }
    return pcm;
}

namespace {

uint32_t le32(const unsigned char* p) { return p[0] | (p[1] << 8) | (p[2] << 16) | (static_cast<uint32_t>(p[3]) << 24); }
uint16_t le16(const unsigned char* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }

}  // namespace

// WAV = "RIFF" header, then chunks of (4-byte id, 4-byte size, data).
// We need the "fmt " chunk (format, channels, rate, bits) and the "data" chunk.
PcmPtr load_wav(const std::string& path, int out_rate, std::string* error) {
    auto err = [&](const std::string& m) -> PcmPtr {
        if (error) *error = m;
        return nullptr;
    };
    std::ifstream f(path, std::ios::binary);
    if (!f) return err("cannot open " + path);
    std::vector<unsigned char> buf((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (buf.size() < 12 || std::memcmp(buf.data(), "RIFF", 4) != 0 || std::memcmp(buf.data() + 8, "WAVE", 4) != 0)
        return err("not a RIFF/WAVE file: " + path);

    int format = 0, channels = 0, rate = 0, bits = 0;
    const unsigned char* data = nullptr;
    std::size_t data_len = 0;
    std::size_t pos = 12;
    while (pos + 8 <= buf.size()) {
        const unsigned char* id = &buf[pos];
        std::size_t len = le32(&buf[pos + 4]);
        std::size_t body = pos + 8;
        if (body + len > buf.size()) len = buf.size() - body;  // tolerate truncated files
        if (std::memcmp(id, "fmt ", 4) == 0 && len >= 16) {
            format = le16(&buf[body]);
            channels = le16(&buf[body + 2]);
            rate = static_cast<int>(le32(&buf[body + 4]));
            bits = le16(&buf[body + 14]);
            if (format == 0xFFFE && len >= 26) format = le16(&buf[body + 24]);  // WAVE_FORMAT_EXTENSIBLE
        } else if (std::memcmp(id, "data", 4) == 0) {
            data = &buf[body];
            data_len = len;
        }
        pos = body + len + (len & 1);  // chunks are padded to an even size
    }
    if (!data || channels < 1 || channels > 2 || rate <= 0) return err("unsupported WAV layout: " + path);
    int bytes = bits / 8;
    if (!((format == 1 && (bits == 8 || bits == 16 || bits == 24 || bits == 32)) || (format == 3 && bits == 32)))
        return err("unsupported WAV sample format: " + path);

    std::size_t frames = data_len / (static_cast<std::size_t>(bytes) * channels);
    std::vector<int16_t> s16(frames * channels);
    for (std::size_t k = 0; k < s16.size(); ++k) {
        const unsigned char* p = data + k * bytes;
        int v = 0;
        if (format == 3) {
            float fl;
            std::memcpy(&fl, p, 4);
            v = static_cast<int>(std::lround(std::max(-1.0f, std::min(1.0f, fl)) * 32767.0f));
        } else if (bits == 8) {
            v = (static_cast<int>(p[0]) - 128) << 8;          // 8-bit WAV is unsigned
        } else if (bits == 16) {
            v = static_cast<int16_t>(le16(p));
        } else if (bits == 24) {
            v = static_cast<int16_t>(le16(p + 1));            // keep the top 16 bits
        } else {
            v = static_cast<int16_t>(le16(p + 2));
        }
        s16[k] = static_cast<int16_t>(v);
    }
    return convert_s16(s16.data(), frames, channels, rate, out_rate);
}

bool save_wav(const std::string& path, const std::vector<int16_t>& stereo, int rate) {
    std::ofstream f(path, std::ios::binary);
    if (!f) return false;
    auto put32 = [&](uint32_t v) { char b[4] = {char(v), char(v >> 8), char(v >> 16), char(v >> 24)}; f.write(b, 4); };
    auto put16 = [&](uint16_t v) { char b[2] = {char(v), char(v >> 8)}; f.write(b, 2); };
    uint32_t data_bytes = static_cast<uint32_t>(stereo.size() * 2);
    f.write("RIFF", 4); put32(36 + data_bytes); f.write("WAVE", 4);
    f.write("fmt ", 4); put32(16); put16(1); put16(2); put32(static_cast<uint32_t>(rate));
    put32(static_cast<uint32_t>(rate) * 4); put16(4); put16(16);
    f.write("data", 4); put32(data_bytes);
    for (int16_t s : stereo) put16(static_cast<uint16_t>(s));
    return static_cast<bool>(f);
}

}  // namespace sw
