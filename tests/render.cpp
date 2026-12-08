// render.cpp - offline driver for Springz (not part of the plugin binary).
//
// SPDX-License-Identifier: MIT
//
// Compiles the plugin source directly and runs it outside any host, so the impulse responses
// and demo renders come from exactly the code that ships on the MPC.
//
//   render ir   <out.wav> <program> [seconds] [param=value ...]   impulse response (wet only, mono in)
//   render file <in.wav> <out.wav> <program> [param=value ...]    process a 44.1 kHz WAV
//   render shake <out.wav> <program>                              a dry pluck, then the Shake knob flicked
//   render cpu  <program> [seconds]                               time the DSP (this computer)
//   render programs                                               list program numbers and names
//
// param=value uses the parameter's screen name with spaces removed (e.g. Decay=70 Tank Type=2 -> TankType=2),
// plain values as shown in the code (%, dB, Hz, choice index).
//
// Build (from the SDK root):
//   c++ -std=c++17 -O2 -I framework -I "plugins/Springz/src" "plugins/Springz/tests/render.cpp" -o render

#include "../src/Springz.cpp"
#include "dsp/wav.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

void writeWav(const std::string& path, const std::vector<std::vector<float>>& ch, int rate, bool float32)
{
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); std::exit(1); }
    const uint32_t nch = (uint32_t)ch.size(), frames = (uint32_t)ch[0].size();
    const uint32_t bps = float32 ? 4 : 3;
    const uint32_t dataBytes = frames * nch * bps;
    auto u32 = [&](uint32_t v) { std::fwrite(&v, 4, 1, f); };
    auto u16 = [&](uint16_t v) { std::fwrite(&v, 2, 1, f); };
    std::fwrite("RIFF", 1, 4, f); u32(36 + dataBytes); std::fwrite("WAVE", 1, 4, f);
    std::fwrite("fmt ", 1, 4, f); u32(16); u16(float32 ? 3 : 1); u16((uint16_t)nch); u32((uint32_t)rate);
    u32((uint32_t)rate * nch * bps); u16((uint16_t)(nch * bps)); u16((uint16_t)(bps * 8));
    std::fwrite("data", 1, 4, f); u32(dataBytes);
    for (uint32_t i = 0; i < frames; ++i)
        for (uint32_t c = 0; c < nch; ++c)
        {
            float x = ch[c][i];
            if (float32) { std::fwrite(&x, 4, 1, f); continue; }
            if (x > 1.0f) x = 1.0f; if (x < -1.0f) x = -1.0f;
            int32_t v = (int32_t)std::lround(x * 8388607.0f);
            uint8_t b[3] = { (uint8_t)(v & 255), (uint8_t)((v >> 8) & 255), (uint8_t)((v >> 16) & 255) };
            std::fwrite(b, 1, 3, f);
        }
    std::fclose(f);
}

std::string squash(const std::string& s) { std::string o; for (char c : s) if (c != ' ') o += c; return o; }

void applyOverrides(Springz& p, int argc, char** argv, int first)
{
    for (int a = first; a < argc; ++a)
    {
        std::string kv = argv[a];
        const size_t eq = kv.find('=');
        if (eq == std::string::npos) continue;
        const std::string key = kv.substr(0, eq);
        const float val = (float)std::atof(kv.c_str() + eq + 1);
        bool found = false;
        for (int i = 0; i < p.numParams(); ++i)
            if (squash(p.param(i).name) == key || p.param(i).id == key) { p.set(i, val); found = true; break; }
        if (!found) { std::fprintf(stderr, "unknown parameter %s\n", key.c_str()); std::exit(1); }
    }
}

// Run the plugin over stereo buffers in blocks of `block` (in place, like the MPC).
void run(Springz& p, std::vector<float>& L, std::vector<float>& R, int block = 128)
{
    const int n = (int)L.size();
    for (int pos = 0; pos < n; pos += block)
    {
        const int len = std::min(block, n - pos);
        float* in[2] = { L.data() + pos, R.data() + pos };
        p.internalProcess(in, in, len);
    }
}

void setup(Springz& p, int /*program: already selected, overrides applied*/)
{
    p.internalSetSampleRate(44100.0);
    p.internalSetBlockSize(512);
    p.internalResume();
}

} // namespace

int main(int argc, char** argv)
{
    if (argc < 2) { std::fprintf(stderr, "usage: render ir|file|shake|cpu|programs ...\n"); return 1; }
    const std::string cmd = argv[1];

    if (cmd == "programs")
    {
        Springz p;
        for (int i = 0; i < p.numPrograms(); ++i) std::printf("%d %s\n", i, p.programName(i));
        return 0;
    }
    if (cmd == "ir" && argc >= 4)
    {
        Springz p;
        p.setProgram(std::atoi(argv[3]));
        const float secs = argc >= 5 && std::strchr(argv[4], '=') == nullptr ? (float)std::atof(argv[4]) : 5.0f;
        // IR capture: fully wet, no output clipper, drive kept small so the stage stays linear.
        p.set(kMix, 100.0f); p.set(kSoftClip, 0.0f); p.set(kOutput, 0.0f); p.set(kDuck, 0.0f);
        applyOverrides(p, argc, argv, 4);
        setup(p, p.currentProgram());
        const int n = (int)(secs * 44100.0f);
        std::vector<float> L((size_t)n, 0.0f), R((size_t)n, 0.0f);
        const float amp = 0.02f;   // small impulse: drive stage is linear here, rescaled below
        L[0] = R[0] = amp;
        run(p, L, R);
        for (int i = 0; i < n; ++i) { L[(size_t)i] /= amp; R[(size_t)i] /= amp; }
        writeWav(argv[2], {L, R}, 44100, true);
        return 0;
    }
    if (cmd == "file" && argc >= 5)
    {
        dsp::WavData w;
        if (!dsp::loadWav(argv[2], w)) { std::fprintf(stderr, "cannot read %s\n", argv[2]); return 1; }
        Springz p;
        p.setProgram(std::atoi(argv[4]));
        applyOverrides(p, argc, argv, 5);
        setup(p, p.currentProgram());
        std::vector<float> L = w.channels[0];
        std::vector<float> R = w.numChannels() > 1 ? w.channels[1] : w.channels[0];
        const size_t tail = 44100 * 3;
        L.resize(L.size() + tail, 0.0f); R.resize(R.size() + tail, 0.0f);
        run(p, L, R);
        writeWav(argv[3], {L, R}, 44100, false);
        return 0;
    }
    if (cmd == "shake" && argc >= 4)
    {
        // A short pluck, then the Shake knob is flicked 0 -> 100 % -> 0 like a hand on a Q-Link.
        Springz p;
        p.setProgram(std::atoi(argv[3]));
        applyOverrides(p, argc, argv, 4);
        setup(p, p.currentProgram());
        const int n = 44100 * 6;
        std::vector<float> L((size_t)n, 0.0f), R((size_t)n, 0.0f);
        for (int i = 0; i < 2000; ++i) { float e = std::exp(-i / 300.0f); L[(size_t)i] = R[(size_t)i] = 0.5f * e * std::sin(i * 0.06f); }
        const int block = 128;
        for (int pos = 0; pos < n; pos += block)
        {
            const float t = pos / 44100.0f;
            float s = 0.0f;
            if (t > 2.0f && t < 2.15f) s = (t - 2.0f) / 0.15f;        // flick up
            else if (t >= 2.15f && t < 2.3f) s = 1.0f - (t - 2.15f) / 0.15f;
            else if (t > 4.0f && t < 4.6f) s = 0.5f + 0.5f * std::sin((t - 4.0f) * 30.0f);   // rattle
            p.set(kShake, s * 100.0f);
            const int len = std::min(block, n - pos);
            float* in[2] = { L.data() + pos, R.data() + pos };
            p.internalProcess(in, in, len);
        }
        writeWav(argv[2], {L, R}, 44100, false);
        return 0;
    }
    if (cmd == "stress")
    {
        // 60 s of noise bursts with every parameter jumping at random every 50 ms (tank type and
        // Bright included), then 60 s of Hold on a full tank: output must stay finite and bounded,
        // and the frozen tank must not grow.
        Springz p;
        p.setProgram(0);
        setup(p, 0);
        springz::Rng r; r.seed(12345);
        const int block = 64;
        std::vector<float> L(block), R(block);
        float peak = 0.0f; bool finite = true;
        double holdStartRms = 0.0, holdEndRms = 0.0;
        for (int b = 0; b < (int)(120.0 * 44100 / block); ++b)
        {
            const float t = b * block / 44100.0f;
            if (t < 60.0f && (b % 34) == 0)
                for (int i = 0; i < p.numParams(); ++i) if (i != kHold) p.setNormalised(i, r.uni());
            if (t >= 60.0f && t < 60.01f)
            {
                p.setProgram(10); p.set(kSoftClip, 0.0f); p.set(kHold, 0.0f);
            }
            if (t >= 62.0f) p.set(kHold, 1.0f);
            const bool burst = t < 62.0f && std::fmod(t, 0.5f) < 0.05f;
            for (int i = 0; i < block; ++i) { L[(size_t)i] = burst ? 0.3f * r.bip() : 0.0f; R[(size_t)i] = burst ? 0.3f * r.bip() : 0.0f; }
            float* io[2] = { L.data(), R.data() };
            p.internalProcess(io, io, block);
            double e = 0.0;
            for (int i = 0; i < block; ++i)
            {
                if (!std::isfinite(L[(size_t)i]) || !std::isfinite(R[(size_t)i])) finite = false;
                peak = std::max(peak, std::max(std::fabs(L[(size_t)i]), std::fabs(R[(size_t)i])));
                e += L[(size_t)i] * L[(size_t)i] + R[(size_t)i] * R[(size_t)i];
            }
            if (t >= 63.0f && t < 64.0f) holdStartRms += e;
            if (t >= 119.0f) holdEndRms += e;
        }
        std::printf("finite=%s peak=%.3f hold: level after 1 s %.1f dB, after 57 s %.1f dB (change %+.2f dB)\n",
                    finite ? "yes" : "NO", peak, 10 * std::log10(holdStartRms + 1e-30), 10 * std::log10(holdEndRms + 1e-30),
                    10 * std::log10((holdEndRms + 1e-30) / (holdStartRms + 1e-30)));
        return finite ? 0 : 2;
    }
    if (cmd == "cpu" && argc >= 3)
    {
        Springz p;
        p.setProgram(std::atoi(argv[2]));
        applyOverrides(p, argc, argv, 4);
        setup(p, p.currentProgram());
        const float secs = argc >= 4 && std::strchr(argv[3], '=') == nullptr ? (float)std::atof(argv[3]) : 20.0f;
        const int n = (int)(secs * 44100.0f);
        std::vector<float> L((size_t)n), R((size_t)n);
        springz::Rng r;
        for (int i = 0; i < n; ++i) { L[(size_t)i] = 0.1f * r.bip(); R[(size_t)i] = 0.1f * r.bip(); }
        const auto t0 = std::chrono::steady_clock::now();
        run(p, L, R, 128);
        const double el = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("%.1f s of audio in %.3f s: %.2f %% of one core on this computer\n", secs, el, 100.0 * el / secs);
        return 0;
    }
    std::fprintf(stderr, "bad arguments\n");
    return 1;
}
