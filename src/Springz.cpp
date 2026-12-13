// Springz - a physically modelled spring reverb for Akai MPC, by GreasyCratez (formerly "Spring Tank").
//
// SPDX-License-Identifier: MIT
//
// Signal flow (the dry path stays untouched):
//
//   in ─┬────────────────────────────────────────────────────────────────────────────────── dry ──┐
//       └─ INPUT gain ─ DWELL stage 1 ─ TONE (tilt) ─ DWELL stage 2 ─ [FILTER if PRE]                   │
//            ─ [AMP MOD if Input] ─ ↓ to tank rate ─ SPRING TANK (+ BENT bends) ─ ↑ to host rate          │
//            ─ [FILTER if POST] ─ WIDTH ─ [AMP MOD if Output] ─ DUCK ─ wet ───────────────── MIX ──┴─ OUTPUT
//            ─ [SOFT CLIP] ─ out
//
//   The tank (src/spring_engine.h) runs at host/4 (about 11 kHz) like the classic hardware, or host/2 with BRIGHT.
//   Modulation (LFO, envelope, 3 matrix slots, amp mod), the BENT pulse clock and all coefficient maths run every
//   32 samples (a "control block") and are ramped per sample.
//
// BENT page (parameters 42-49, appended in 1.2.0): Kick (solenoid strikes on the MPC's tempo), Rattle (loose spring),
//   Finger (damping finger), Pull (stretched springs), Howl (re-amped feedback), Scrape (a pick dragged along the
//   coils on the off-beats; replaced 1.2.0's Trem in 1.4.0), Pulse (the step for kicks and scrapes) and Bend (the
//   master switch). With Bend off none of that code runs, so the plugin is bit for bit the plain spring reverb
//   (tests/dsp_test.cpp proves it).
//
// Threads and safety (1.2.0, see docs/DESIGN.md "Crash hardening"):
//   * prepare() and reset() can be called on the MPC's UI thread while process() runs. They only store a sample rate
//     and raise a flag; the audio thread applies both at the start of its next block.
//   * The only allocation is in the constructor (tank memory for up to 96 kHz). Clearing that memory after a reset, a
//     tank switch or a sample-rate change happens in 16 KB slices while the wet is muted.
//   * Parameters are read through NaN-safe accessors; input is sanitised; non-finite internal state is detected once
//     per control block and healed (small state reset, delay memory cleared in slices); the output is guarded.
//   * process() makes no host calls of its own (except the short report after a preset pick, gc_preset_report.h), starts no threads, does no I/O and does not log.
//
// Parameter order is permanent (projects and the MPC Sample knob mapping refer to it by index):
// append new parameters at the end only.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "dsp/math.h"
#include "dsp/onepole.h"
#include "dsp/svf.h"
#include "dsp/tempo.h"

#include "spring_engine.h"

#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace {

using mpc::dsp::fastTanh;   // output soft clip

enum ParamIndex
{
    // --- TANK -------------------------------------------------------------------------------
    kOutput = 0,   // dB, final level (parameter 0: harmless, the MPC nudges it on load)
    kMix,          // %, dry/wet with a gentle S-curve (fine control at both ends)
    kDecay,        // %, spring damping -> reverb time (shown as T60 seconds)
    kTension,      // %, -100 sloppy/long .. +100 super tight; -33 = classic 33/37/41 ms tanks
    kDensity,      // %, "Drip": dispersion (chirp) depth, echo smear, joint reflections
    kShake,        // %, the tank's position: MOVE it to twang the springs
    kTank,         // Classic / Dense / Open / Duo / Micro / Single / Echo / Tower (append only; the first three were Type 4 / 8 / 9)
    kCoupling,     // %, springs exchange energy through the mount (0 = echoic, 100 = wash)
    kBright,       // doubles the tank rate: more sparkle above 5 kHz, ~2x tank CPU
    kInput,        // dB, level into the dwell stage (the "circuit" is level sensitive)
    kDrive,        // %, "Dwell": dual-stage soft clipper driving the springs (wet path only)
    kTone,         // tilt between the two dwell stages: - = bassy/dark, + = thin/bright
    kWidth,        // %, 0 mono .. 100 springs fully spread .. 150 extra M/S widening
    kSoftClip,     // soft clipper on the final output
    kDuck,         // %, wet level ducks under the input (keeps beats clear)
    kHold,         // freeze the springs: lossless loop, input muted
    // --- CIRCUIT: filter + amp mod ----------------------------------------------------------
    kFltRoute,     // filter before (Pre) or after (Post) the tank
    kFltBlend,     // -100 LP .. 0 Notch/BP .. +100 HP, smooth in between
    kFltMid,       // what the middle of Blend is: Notch or BP
    kFltCut,       // Hz
    kFltRes,       // %
    kFltStereo,    // semitones between the left and right cutoff
    kAmSrc,        // amp modulation source: Off / LFO / Env
    kAmTgt,        // amp modulation acts on the tank Input or Output
    kAmDepth,      // %, bipolar
    // --- MOD sources ------------------------------------------------------------------------
    kLfoTime,      // time base: 0.1 s / 1 s / 10 s or a tempo division
    kLfoRate,      // speed relative to the time base, x0.25 .. x4
    kLfoWave,      // 8 shapes
    kEnvSrc,       // envelope listens to the plugin Input or its Output
    kEnvMode,      // EF follower / AD / AR / CYC
    kEnvThr,       // dB trigger level (AD, AR, CYC)
    kEnvAtk,       // ms
    kEnvRel,       // ms (decay / release)
    // --- MOD matrix -------------------------------------------------------------------------
    kM1Src, kM1Tgt, kM1Amt,
    kM2Src, kM2Tgt, kM2Amt,
    kM3Src, kM3Tgt, kM3Amt,
    // --- BENT (1.2.0) -----------------------------------------------------------------------
    kBKick,        // %, solenoid strikes on every Pulse step (dub "crash" machine); harder = bounce strike too
    kBRattle,      // %, a loose spring slapping the chassis: clank and buzz above a level threshold
    kBFinger,      // %, a finger on the springs: choked, darker, detuned and warbling
    kBPull,        // %, hands stretching the springs: random tugs bend the tail's pitch, let go = boing
    kBHowl,        // %, the tank's output re-amped into its input: feedback roar, held back by an AGC
    kBScrape,      // %, a pick dragged along the coils halfway through every Pulse step: the spring "zap" (1.4.0, was Trem)
    kBPulse,       // 1/4, 1/8, 1/16: the step for Kick and Scrape (locked to the MPC's tempo and song position)
    kBBend,        // master switch: Off = the plain reverb, bit for bit
    kNumParams
};

enum { kSrcOff = 0, kSrcLfo, kSrcEnv };
enum { kEnvEF = 0, kEnvAD, kEnvAR, kEnvCYC };

// Modulation targets (choice index -> parameter).
static const int kTargets[] = { kInput, kDrive, kTone, kFltCut, kFltRes, kFltBlend, kFltStereo, kShake,
                                kDecay, kTension, kDensity, kCoupling, kWidth, kMix, kLfoRate, kAmDepth };
static const char* const kTargetNames[] = { "Input", "Dwell", "Tone", "Cutoff", "Resonance", "Blend", "Stereo", "Shake",
                                            "Decay", "Tension", "Drip", "Coupling", "Width", "Mix", "LFO Rate", "AM Depth" };
constexpr int kNumTargets = (int)(sizeof(kTargets) / sizeof(kTargets[0]));

// LFO time bases: free periods, then tempo divisions (beats = quarter notes). 16 entries max so
// the MPC tools see it as a discrete list.
static const char* const kLfoTimeNames[] = { "0.1 s", "1 s", "10 s", "1/32", "1/16T", "1/16", "1/8T", "1/8",
                                             "1/4T", "1/8D", "1/4", "1/4D", "1/2", "1/1", "2/1", "4/1" };
static const float kLfoTimeValue[] = { 0.1f, 1.0f, 10.0f, 0.125f, 0.16667f, 0.25f, 0.33333f, 0.5f,
                                       0.66667f, 0.75f, 1.0f, 1.5f, 2.0f, 4.0f, 8.0f, 16.0f };
constexpr int kNumLfoTimes = 16, kFirstSyncedTime = 3;

static const float kPulseBeats[3] = { 1.0f, 0.5f, 0.25f };   // 1/4, 1/8, 1/16

constexpr int kCtrl = 32;            // samples per control block
constexpr int kClearSlice = 4096;    // floats of tank memory cleared per control block (16 KB)
constexpr float kInLimit = 1000.0f;  // anything outside +-60 dBFS (or not a number) at the input is treated as silence
constexpr float kOutLimit = 64.0f;   // output guard

std::vector<std::string> names(const char* const* list, int n)
{
    std::vector<std::string> v;
    for (int i = 0; i < n; ++i) v.push_back(list[i]);
    return v;
}

// Per-sample linear ramp toward a value set once per control block.
struct Ramp
{
    float v = 0.0f, step = 0.0f;
    void snap(float x) { v = x; step = 0.0f; }
    void set(float target, int n) { step = (target - v) / (float)n; }
    inline float next() { v += step; return v; }
};

inline float smoothstep(float x) { x = springz::clampf(x, 0.0f, 1.0f); return x * x * (3.0f - 2.0f * x); }

inline float outputSoftClip(float x)
{
    const float ax = std::fabs(x);
    if (ax <= 0.7f) return x;
    const float y = 0.7f + 0.3f * fastTanh((ax - 0.7f) * (1.0f / 0.3f));
    return x < 0.0f ? -y : y;
}

// Finite values inside +-lim pass unchanged (bit for bit); NaN becomes 0, the rest is clamped.
inline float guard(float x, float lim)
{
    return x > -lim ? (x < lim ? x : lim) : (x <= -lim ? -lim : 0.0f);
}

} // namespace

class Springz : public mpc::Plugin
{
public:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Springz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('G', 'c', 'S', 't');   // == "uid" in plugin.json (kept from Spring Tank)
        i.version = 14010;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.tailSamples = 44100 * 22;                    // Decay 100 % (nominal T60 17.5 s) is > 60 dB down by then
        return i;
    }

    Springz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        const std::vector<std::string> srcs = {"Off", "LFO", "Env"};
        // TANK
        addParam(floatParam("output",   "Output",     -24.0f, 12.0f, 0.0f, "dB", 1));
        addParam(floatParam("mix",      "Mix",          0.0f, 100.0f, 35.0f, "%", 0));
        addParam(floatParam("decay",    "Decay",        0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("tension",  "Tension",   -100.0f, 100.0f, -33.0f, "%", 0));
        addParam(floatParam("density",  "Drip",         0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("shake",    "Shake",        0.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("tank",    "Tank Type", {"Classic", "Dense", "Open", "Duo", "Micro", "Single", "Echo", "Tower"}, 0));
        addParam(floatParam("coupling", "Coupling",     0.0f, 100.0f, 50.0f, "%", 0));
        addParam(boolParam ("bright",   "Bright", false));
        addParam(floatParam("input",    "Input",      -24.0f, 24.0f, 0.0f, "dB", 1));
        addParam(floatParam("drive",    "Dwell",        0.0f, 100.0f, 15.0f, "%", 0));
        addParam(floatParam("tone",     "Tone",      -100.0f, 100.0f, 20.0f, "", 0));
        addParam(floatParam("width",    "Width",        0.0f, 150.0f, 100.0f, "%", 0));
        addParam(boolParam ("softclip", "Soft Clip", true));
        addParam(floatParam("duck",     "Duck",         0.0f, 100.0f, 0.0f, "%", 0));
        addParam(boolParam ("hold",     "Hold", false));
        // FILTER + AMP MOD
        addParam(choiceParam("fltroute", "Flt Route", {"Pre", "Post"}, 1));
        addParam(floatParam("fltblend",  "Flt Blend", -100.0f, 100.0f, -100.0f, "", 0));
        addParam(choiceParam("fltmid",   "Flt Mid",   {"Notch", "BP"}, 0));
        addParam(logParam  ("fltcut",    "Cutoff",     30.0f, 20000.0f, 20000.0f, "Hz", 0));
        addParam(floatParam("fltres",    "Resonance",   0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("fltstereo", "Flt Stereo", -24.0f, 24.0f, 0.0f, "st", 1));
        addParam(choiceParam("amsrc",    "AM Source", srcs, 0));
        addParam(choiceParam("amtgt",    "AM Target", {"Input", "Output"}, 1));
        addParam(floatParam("amdepth",   "AM Depth", -100.0f, 100.0f, 0.0f, "%", 0));
        // MOD SOURCES
        addParam(choiceParam("lfotime",  "LFO Time", names(kLfoTimeNames, kNumLfoTimes), 1));
        addParam(floatParam("lforate",   "LFO Rate", -100.0f, 100.0f, 0.0f, "", 0));
        addParam(choiceParam("lfowave",  "LFO Wave", {"Sine", "Triangle", "Saw Up", "Saw Down", "Sqr Hi-Lo",
                                                      "Sqr Lo-Hi", "Rand Hold", "Rand Glide"}, 0));
        addParam(choiceParam("envsrc",   "Env Source", {"In", "Out"}, 0));
        addParam(choiceParam("envmode",  "Env Mode", {"EF", "AD", "AR", "CYC"}, 0));
        addParam(floatParam("envthr",    "Threshold", -60.0f, 0.0f, -24.0f, "dB", 0));
        addParam(logParam  ("envatk",    "Attack",      0.5f, 2000.0f, 5.0f, "ms", 1));
        addParam(logParam  ("envrel",    "Release",     5.0f, 5000.0f, 250.0f, "ms", 0));
        // MATRIX
        const std::vector<std::string> tg = names(kTargetNames, kNumTargets);
        addParam(choiceParam("m1src", "M1 Source", srcs, 0));
        addParam(choiceParam("m1tgt", "M1 Target", tg, 7));    // Shake
        addParam(floatParam ("m1amt", "M1 Depth", -100.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("m2src", "M2 Source", srcs, 0));
        addParam(choiceParam("m2tgt", "M2 Target", tg, 3));    // Cutoff
        addParam(floatParam ("m2amt", "M2 Depth", -100.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("m3src", "M3 Source", srcs, 0));
        addParam(choiceParam("m3tgt", "M3 Target", tg, 9));    // Tension
        addParam(floatParam ("m3amt", "M3 Depth", -100.0f, 100.0f, 0.0f, "%", 0));
        // BENT (1.2.0, appended)
        addParam(floatParam("b_kick",   "Kick",   0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_rattle", "Rattle", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_finger", "Finger", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_pull",   "Pull",   0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_howl",   "Howl",   0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_scrape", "Scrape", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("b_pulse", "Pulse",  {"1/4", "1/8", "1/16"}, 1));
        addParam(boolParam ("b_bend",   "Bend", false));
        if (numParams() != kNumParams) mpc::log("Springz: parameter count mismatch");

        addPresets();

        // The one allocation: tank memory for host rates up to 96 kHz. Everything else is fixed-size.
        tank_.allocate();
        applyRate(44100.0);   // also asks for the first audioReset(), done by the first process() call
    }

    // ------------------------------------------------------------------------------------------
    // Host thread (may run while process() runs on the audio thread): flags only.
    // ------------------------------------------------------------------------------------------
    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 && sampleRate < 1.0e6 ? sampleRate : 44100.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    // Number of times non-finite state was found and healed (tests read it after processing).
    int healCount() const { return healCount_.load(std::memory_order_relaxed); }
    // Number of Kick strikes so far (tests read it after processing; audio thread only otherwise).
    int strikes() const { return strikes_; }
#ifdef SPRINGZ_TESTING
    void debugPoison() { tank_.debugPoison(); }
    int scrapes() const { return scrapes_; }
#endif

    // ------------------------------------------------------------------------------------------
    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) applyRate(newFs);
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();

        if (ctx.numFrames <= 0 || ctx.inputs == nullptr || ctx.outputs == nullptr || ctx.inputs[0] == nullptr || ctx.outputs[0] == nullptr) return;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 && ctx.inputs[1] != nullptr ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 && ctx.outputs[1] != nullptr ? ctx.outputs[1] : ctx.outputs[0];

        for (int i = 0; i < ctx.numFrames; ++i)
        {
            if (ctrlLeft_ == 0) { controlTick(ctx, i); ctrlLeft_ = kCtrl; }
            --ctrlLeft_;
            const int fac = tank_.factor();   // can change at a control tick (Bright)

            const float xl = inL[i], xr = inR[i];
            const float dryL = xl > -kInLimit && xl < kInLimit ? xl : 0.0f;   // NaN, inf and absurd levels: silence
            const float dryR = xr > -kInLimit && xr < kInLimit ? xr : 0.0f;
            const float lev = std::fmax(std::fabs(dryL), std::fabs(dryR));
            if (lev > peakIn_) peakIn_ = lev;

            // ---- send: input gain, two dwell stages around the tilt tone network -----------
            // Soft clippers are cubic (no divisions): everything above ~4 kHz they add is removed
            // by the resampler right after, as in a real tank's band-limited input.
            const float g1 = preGain_.next(), g2 = drive2_.next();
            const float bias = driveBias_.next(), gLo = toneLoG_.next(), gHi = toneHiG_.next();
            const float bOff = mpc::dsp::softClip(bias);
            float s[2] = { dryL, dryR };
            for (int c = 0; c < 2; ++c)
            {
                float x = mpc::dsp::softClip(s[c] * g1 + bias) - bOff;      // stage 1 (asymmetric)
                toneLo_[c] += toneLoC_ * (x - toneLo_[c]);
                toneHi_[c] += toneHiC_ * (x - toneHi_[c]);
                x += (gLo - 1.0f) * toneLo_[c] + (gHi - 1.0f) * (x - toneHi_[c]);
                x = mpc::dsp::softClip(x * g2);                              // stage 2
                s[c] = sendHp_[c].process(x);                                // input transducer / DC
            }
            if (filterOn_ && preFilter_) filterStereo(s[0], s[1]);
            const float amIn = amInGain_.next();
            s[0] *= amIn; s[1] *= amIn;

            // ---- down to the tank rate, through the springs, back up ------------------------
            // One vector filter cascade: lanes 0/1 decimate the send, lanes 2/3 interpolate the
            // return (zero-stuffed; the tank's newest output enters one host sample later).
            const springz::v4f rs = rs_.process(springz::v4f{s[0], s[1], upL_, upR_});
            upL_ = upR_ = 0.0f;
            if (phase_ == 0)
            {
                if (!clearing_) tank_.process(rs[0], rs[1], tankOutL_, tankOutR_);
                else tankOutL_ = tankOutR_ = 0.0f;   // memory is being cleared: the tank is silent
                upL_ = tankOutL_ * (float)fac;
                upR_ = tankOutR_ * (float)fac;
            }
            float wL = rs[2], wR = rs[3];
            if (++phase_ >= fac) phase_ = 0;

            // ---- wet processing --------------------------------------------------------------
            if (filterOn_ && !preFilter_) filterStereo(wL, wR);
            lastWet_ = wL + wR;   // checked once per control block (self-heal)
            // Wet level = mix x output x amp mod x duck x dwell compensation x tank-switch fade,
            // folded into one ramp; width as mid / side gains.
            const float wet = wetGain_.next();
            const float mid = 0.5f * (wL + wR) * midGain_.next() * wet, side = 0.5f * (wL - wR) * width_.next() * wet;
            const float dry = dryGain_.next();
            float oL = dryL * dry + mid + side;
            float oR = dryR * dry + mid - side;
            if (softClip_) { oL = outputSoftClip(oL); oR = outputSoftClip(oR); }
            oL = guard(oL, kOutLimit);
            oR = guard(oR, kOutLimit);
            const float lo = std::fmax(std::fabs(oL), std::fabs(oR));
            if (lo > peakOut_) peakOut_ = lo;
            outL[i] = oL;
            outR[i] = oR;
        }
    }

    // ------------------------------------------------------------------------------------------
    bool formatValue(int index, float v, std::string& out) override
    {
        char b[32];
        switch (index)
        {
            case kOutput: case kInput: std::snprintf(b, sizeof b, "%+.1f dB", (double)v); break;
            case kDecay:
            {
                const float t = springz::decayToT60(v * 0.01f);
                std::snprintf(b, sizeof b, t < 10.0f ? "%.1f s" : "%.0f s", (double)t); break;
            }
            case kTension: case kAmDepth: case kM1Amt: case kM2Amt: case kM3Amt:
                if (std::fabs(v) < 0.5f) std::snprintf(b, sizeof b, "0 %%");
                else std::snprintf(b, sizeof b, "%+.0f %%", (double)v);
                break;
            case kTone:
                if (std::fabs(v) < 0.5f) std::snprintf(b, sizeof b, "0");
                else std::snprintf(b, sizeof b, "%+.0f", (double)v);
                break;
            case kFltBlend:
                if (v <= -99.5f) std::snprintf(b, sizeof b, "LP");
                else if (v >= 99.5f) std::snprintf(b, sizeof b, "HP");
                else if (std::fabs(v) < 0.5f) std::snprintf(b, sizeof b, "Mid");
                else std::snprintf(b, sizeof b, v < 0 ? "LP %.0f%%" : "HP %.0f%%", (double)std::fabs(v));
                break;
            case kFltCut:
                if (v < 1000.0f) std::snprintf(b, sizeof b, "%.0f Hz", (double)v);
                else std::snprintf(b, sizeof b, v < 10000.0f ? "%.2f kHz" : "%.1f kHz", (double)(v * 0.001f));
                break;
            case kFltStereo:
                if (std::fabs(v) < 0.05f) std::snprintf(b, sizeof b, "0 st");
                else std::snprintf(b, sizeof b, "%+.1f st", (double)v);
                break;
            case kLfoRate: std::snprintf(b, sizeof b, "x%.2f", (double)std::pow(2.0f, v * 0.02f)); break;
            case kEnvThr: std::snprintf(b, sizeof b, "%.0f dB", (double)v); break;
            case kEnvAtk: case kEnvRel:
                if (v < 10.0f) std::snprintf(b, sizeof b, "%.1f ms", (double)v);
                else if (v < 1000.0f) std::snprintf(b, sizeof b, "%.0f ms", (double)v);
                else std::snprintf(b, sizeof b, "%.2f s", (double)(v * 0.001f));
                break;
            case kMix: case kDensity: case kShake: case kCoupling: case kDrive: case kWidth: case kDuck: case kFltRes:
            case kBKick: case kBRattle: case kBFinger: case kBPull: case kBHowl: case kBScrape:
                std::snprintf(b, sizeof b, "%.0f %%", (double)v); break;
            default: return false;
        }
        out = b;
        return true;
    }

private:
    // ------------------------------------------------------------------------------------------
    // NaN-safe parameter access (a host can store any float; nothing here may turn it into an index or a NaN).
    // ------------------------------------------------------------------------------------------
    float normOf(int p) const { const float n = getNormalised(p); return n > 0.0f ? (n < 1.0f ? n : 1.0f) : 0.0f; }
    float plainOf(int p) const { return param(p).toPlain(normOf(p)); }
    int intOf(int p) const { return (int)std::lround(plainOf(p)); }
    bool boolOf(int p) const { return plainOf(p) >= 0.5f; }

    // ------------------------------------------------------------------------------------------
    // Audio thread only: the work prepare() and reset() asked for.
    // ------------------------------------------------------------------------------------------
    void applyRate(double sampleRate)
    {
        fs_ = (float)sampleRate;
        tank_.setHostRate(sampleRate);                  // ring sizes inside the constructor's memory
        fltL_.setSampleRate(sampleRate); fltR_.setSampleRate(sampleRate);
        toneLoC_ = 1.0f - std::exp(-2.0f * springz::kPi * 150.0f / fs_);
        toneHiC_ = 1.0f - std::exp(-2.0f * springz::kPi * 2500.0f / fs_);
        sendHp_[0].setCutoff(60.0f, sampleRate); sendHp_[1].setCutoff(60.0f, sampleRate);
        resetPending_.store(true, std::memory_order_release);
    }

    void audioReset()
    {
        tank_.configure(intOf(kTank), boolOf(kBright));
        rs_.setFactor(tank_.factor());
        upL_ = upR_ = 0.0f;
        for (int c = 0; c < 2; ++c) { sendHp_[c].reset(); toneLo_[c] = toneHi_[c] = 0.0f; }
        fltL_.reset(); fltR_.reset();
        phase_ = 0; tankOutL_ = tankOutR_ = 0.0f;
        ctrlLeft_ = 0; firstTick_ = true;
        clearing_ = !tank_.clean();                     // used memory is cleared in slices while the wet is muted
        fade_ = clearing_ ? 0.0f : 1.0f; fadeDir_ = clearing_ ? 1 : 0;
        lfoPhase_ = 0.0f; lfoPrevRand_ = 0.0f; lfoNextRand_ = rng_.bip(); lfoValue_ = 0.0f;
        env_ = 0.0f; envStage_ = 0; envGate_ = false; peakIn_ = peakOut_ = 0.0f; duckEnv_ = 0.0f;
        lastLfoRateN_ = normOf(kLfoRate);
        lastWet_ = 0.0f;
        // BENT
        pulsePhase_ = 0.0f; pulseSynced_ = false; pulseIdx_ = 0; bounceLeft_ = 0; bounceForce_ = 0.0f;
        scrapeArmed_ = false; scrapeUp_ = true;
    }

    // Non-finite state found: reset the small state now, clear the delay memory in slices, fade back in.
    void heal()
    {
        healCount_.fetch_add(1, std::memory_order_relaxed);
        tank_.markDirty();
        audioReset();
    }

    // ------------------------------------------------------------------------------------------
    // Control block: modulation sources, matrix, parameter mapping, tank update.
    // ------------------------------------------------------------------------------------------
    void controlTick(const mpc::ProcessContext& ctx, int offset)
    {
        // ---- self-heal: one check covers the tank, the resampler, the filters and the envelopes -----
        const float probe = lastWet_ + tankOutL_ + tankOutR_ + toneLo_[0] + toneLo_[1] + toneHi_[0] + toneHi_[1]
                          + env_ + lfoValue_ + duckEnv_ + preGain_.v + wetGain_.v + dryGain_.v;
        if (!(std::fabs(probe) < 1.0e6f)) heal();
        if (clearing_)
        {
            if (tank_.clearStep(kClearSlice)) clearing_ = false;
        }

        const float dt = (float)kCtrl / fs_;

        // ---- envelope ---------------------------------------------------------------------
        const float srcLevel = intOf(kEnvSrc) == 0 ? peakIn_ : peakOut_;
        duckEnv_ += (peakIn_ > duckEnv_ ? 0.6f : 0.005f) * (peakIn_ - duckEnv_);   // fast attack, ~75 ms release
        peakIn_ = peakOut_ = 0.0f;
        runEnvelope(srcLevel, dt);

        // ---- LFO (rate uses last block's modulation, so there is no loop) -------------------
        runLfo(ctx, offset, dt);

        // ---- matrix -------------------------------------------------------------------------
        float mod[kNumParams];
        for (int i = 0; i < kNumParams; ++i) mod[i] = 0.0f;
        const int slots[3][3] = { {kM1Src, kM1Tgt, kM1Amt}, {kM2Src, kM2Tgt, kM2Amt}, {kM3Src, kM3Tgt, kM3Amt} };
        for (const auto& sl : slots)
        {
            const int src = intOf(sl[0]);
            if (src == kSrcOff) continue;
            const float depth = plainOf(sl[2]) * 0.01f;
            const int tgt = mpc::clamp(intOf(sl[1]), 0, kNumTargets - 1);
            mod[kTargets[tgt]] += depth * (src == kSrcLfo ? lfoValue_ : env_);
        }
        auto eff = [&](int p) { return param(p).toPlain(springz::clampIdx(normOf(p) + mod[p], 0.0f, 1.0f)); };
        lastLfoRateN_ = springz::clampIdx(normOf(kLfoRate) + mod[kLfoRate], 0.0f, 1.0f);

        // ---- tank switching: fade the wet out, reconfigure, clear in slices, fade back in ----
        const int wantType = intOf(kTank);
        const bool wantBright = boolOf(kBright);
        const bool change = wantType != tank_.type() || wantBright != tank_.bright();
        if (firstTick_ && change) { reconfigure(wantType, wantBright); }
        else if (change && fadeDir_ >= 0) fadeDir_ = -1;
        const float fadeStep = (float)kCtrl / (0.02f * fs_);
        float fadeTarget = fade_;
        if (fadeDir_ < 0)
        {
            fadeTarget = fade_ - fadeStep;
            if (fadeTarget <= 0.0f && fade_ <= 0.0f) { reconfigure(wantType, wantBright); fadeDir_ = 1; fadeTarget = 0.0f; }
            if (fadeTarget < 0.0f) fadeTarget = 0.0f;
        }
        else if (fadeDir_ > 0 && !clearing_)
        {
            fadeTarget = fade_ + fadeStep;
            if (fadeTarget >= 1.0f) { fadeTarget = 1.0f; fadeDir_ = 0; }
        }
        fade_ = fadeTarget;

        // ---- BENT: the pulse clock (strikes, scrapes) ------------------------------------------
        const bool bend = boolOf(kBBend);
        springz::BendControls bc;
        if (bend) bc = bendTick(ctx, offset, dt);

        // ---- tank ---------------------------------------------------------------------------
        springz::TankControls tc;
        tc.decay = eff(kDecay) * 0.01f;
        tc.tension = eff(kTension) * 0.01f;
        tc.density = eff(kDensity) * 0.01f;
        tc.coupling = eff(kCoupling) * 0.01f;
        tc.shake = eff(kShake) * 0.01f;
        tc.hold = boolOf(kHold);
        tank_.update(tc, bc, kCtrl / tank_.factor());

        // ---- send ---------------------------------------------------------------------------
        const float drv = eff(kDrive) * 0.01f;
        const float tone = eff(kTone) * 0.01f;
        const float inG = mpc::dsp::dbToGain(eff(kInput));

        // ---- filter -------------------------------------------------------------------------
        const float cut = eff(kFltCut), res = eff(kFltRes) * 0.01f, blend = eff(kFltBlend) * 0.01f;
        const float st = eff(kFltStereo);
        filterOn_ = !(blend <= -0.995f && cut >= 19000.0f);
        preFilter_ = intOf(kFltRoute) == 0;
        if (filterOn_)
        {
            const float r = res * 0.92f;
            const float spread = std::pow(2.0f, st * (1.0f / 24.0f));
            fltL_.set(cut / spread, r);
            fltR_.set(cut * spread, r);
            fltK_ = 2.0f - 1.98f * r;
            const float ab = std::fabs(blend);
            const bool notch = intOf(kFltMid) == 0;
            // out = cLp*lp + cBp*(k*bp) + cHp*hp ; notch = lp + hp
            if (blend <= 0.0f) { cLp_ = notch ? 1.0f : ab; cBp_ = notch ? 0.0f : 1.0f - ab; cHp_ = notch ? 1.0f - ab : 0.0f; }
            else               { cHp_ = notch ? 1.0f : ab; cBp_ = notch ? 0.0f : 1.0f - ab; cLp_ = notch ? 1.0f - ab : 0.0f; }
        }

        // ---- amp mod ------------------------------------------------------------------------
        const int amSrc = intOf(kAmSrc);
        float amGain = 1.0f;
        if (amSrc != kSrcOff)
        {
            const float d = eff(kAmDepth) * 0.01f;
            const float u = amSrc == kSrcLfo ? 0.5f + 0.5f * lfoValue_ : env_;
            amGain = d >= 0.0f ? 1.0f - d * (1.0f - u) : 1.0f + d * u;
        }
        const bool amOnInput = intOf(kAmTgt) == 0;

        // ---- output -------------------------------------------------------------------------
        const float mix = smoothstep(eff(kMix) * 0.01f);
        const float wv = eff(kWidth) * 0.01f;
        const float duck = plainOf(kDuck) * 0.01f;
        softClip_ = boolOf(kSoftClip);

        // ---- ramps --------------------------------------------------------------------------
        const float outG = mpc::dsp::dbToGain(plainOf(kOutput));
        const float driveGain = (1.0f + 11.0f * drv * drv) * (1.0f + 2.0f * drv);
        const float driveComp = std::pow(driveGain, -0.75f);           // driven sends are denser: keep the wet level steady
        const float duckG = 1.0f / (1.0f + 40.0f * duck * duck * duckEnv_);
        const float targets[] = {
            inG * (1.0f + 11.0f * drv * drv),               // into stage 1: up to ~+21 dB of dwell
            1.0f + 2.0f * drv,                              // into stage 2
            0.22f * drv,                                    // asymmetry grows with dwell
            std::pow(10.0f, -0.45f * tone),                 // low shelf gain (tone -1 -> +9 dB)
            std::pow(10.0f, 0.45f * tone),                  // high shelf gain
            amOnInput ? amGain : 1.0f,
            std::sin(mix * 0.5f * springz::kPi) * outG * (amOnInput ? 1.0f : amGain) * duckG * driveComp * fade_,
            std::cos(mix * 0.5f * springz::kPi) * outG,     // dry
            wv,                                             // side gain
            wv > 1.0f ? 1.0f - 0.6f * (wv - 1.0f) : 1.0f,   // mid gain (M/S widening above 100 %)
        };
        Ramp* ramps[] = { &preGain_, &drive2_, &driveBias_, &toneLoG_, &toneHiG_, &amInGain_,
                          &wetGain_, &dryGain_, &width_, &midGain_ };
        const int nr = (int)(sizeof(targets) / sizeof(targets[0]));
        for (int k = 0; k < nr; ++k)
        {
            if (firstTick_) ramps[k]->snap(targets[k]);
            ramps[k]->set(targets[k], kCtrl);
        }

        firstTick_ = false;
    }

    // BENT, once per control block while Bend is on: the pulse clock, the solenoid strikes and the knob values.
    springz::BendControls bendTick(const mpc::ProcessContext& ctx, int offset, float dt)
    {
        springz::BendControls bc;
        bc.on = true;
        bc.rattle = plainOf(kBRattle) * 0.01f;
        bc.finger = plainOf(kBFinger) * 0.01f;
        bc.pull = plainOf(kBPull) * 0.01f;
        bc.howl = plainOf(kBHowl) * 0.01f;

        // Pulse clock: locked to the song position while the MPC plays, free-running at its tempo otherwise.
        const float beats = kPulseBeats[mpc::clamp(intOf(kBPulse), 0, 2)];
        const mpc::Transport& t = ctx.transport;
        bool stepped = false;
        if (t.playing && t.ppqValid && std::fabs(t.ppqPos) < 1.0e7)
        {
            const double bpm = mpc::dsp::safeBpm(t.bpm);
            const double pos = (t.ppqPos + (double)offset / (double)fs_ * bpm / 60.0) / (double)beats;
            const double fl = std::floor(pos);
            const long long idx = (long long)fl;
            pulsePhase_ = (float)(pos - fl);
            stepped = pulseSynced_ ? idx != pulseIdx_ : pulsePhase_ < 0.05f;   // pressing play mid-step: wait for the next
            pulseIdx_ = idx;
            pulseSynced_ = true;
        }
        else
        {
            pulseSynced_ = false;
            pulsePhase_ += dt / mpc::dsp::beatsToSeconds(beats, t.bpm);
            if (!(pulsePhase_ < 1.0f)) { pulsePhase_ = pulsePhase_ < 2.0f ? pulsePhase_ - 1.0f : 0.0f; stepped = true; }
        }

        // Kick: a strike on every step; hard settings make the solenoid bounce back for a second, weaker hit.
        const float kick = plainOf(kBKick) * 0.01f;
        if (stepped && kick > 0.005f)
        {
            bc.strike = (0.2f + kick) * (0.88f + 0.24f * bendRng_.uni());
            ++strikes_;
            if (kick > 0.55f) { bounceLeft_ = (int)(0.042f * fs_); bounceForce_ = bc.strike * (kick - 0.45f); }
        }
        if (bounceLeft_ > 0)
        {
            bounceLeft_ -= kCtrl;
            if (bounceLeft_ <= 0 && bounceForce_ > bc.strike) bc.strike = bounceForce_;
        }

        // Scrape: a stroke along the coils halfway through every step (the off-beat between the kicks). Harder =
        // more pressure and a longer stroke; up and down strokes take turns.
        if (stepped) scrapeArmed_ = true;
        if (scrapeArmed_ && pulsePhase_ >= 0.5f)
        {
            scrapeArmed_ = false;
            const float scrape = plainOf(kBScrape) * 0.01f;
            if (scrape > 0.005f)
            {
                const float stepSec = mpc::dsp::beatsToSeconds(beats, t.bpm);
                bc.scrape = (0.2f + 0.8f * scrape) * (0.85f + 0.3f * bendRng_.uni());
                bc.scrapeLen = springz::clampf(stepSec * (0.25f + 0.5f * scrape), 0.02f, 0.9f);
                bc.scrapeUp = scrapeUp_;
                scrapeUp_ = !scrapeUp_;
                ++scrapes_;
            }
        }
        return bc;
    }

    void reconfigure(int type, bool bright)
    {
        tank_.configure(type, bright);
        rs_.setFactor(tank_.factor());
        phase_ = 0; tankOutL_ = tankOutR_ = 0.0f; upL_ = upR_ = 0.0f;
        clearing_ = !tank_.clean();
    }

    inline void filterStereo(float& l, float& r)
    {
        float lp, bp, hp;
        fltL_.processAll(l, lp, bp, hp);
        l = cLp_ * lp + cBp_ * fltK_ * bp + cHp_ * hp;
        fltR_.processAll(r, lp, bp, hp);
        r = cLp_ * lp + cBp_ * fltK_ * bp + cHp_ * hp;
    }

    void runEnvelope(float level, float dt)
    {
        const int mode = intOf(kEnvMode);
        const float atk = plainOf(kEnvAtk) * 0.001f, rel = plainOf(kEnvRel) * 0.001f;
        const float db = 20.0f * std::log10(level + 1e-9f);
        if (mode == kEnvEF)
        {
            const float target = springz::clampf((db + 60.0f) / 60.0f, 0.0f, 1.0f);
            const float t = target > env_ ? atk : rel;
            env_ += (1.0f - std::exp(-dt / (t > 1e-4f ? t : 1e-4f))) * (target - env_);
            return;
        }
        const float thr = plainOf(kEnvThr);
        const bool gate = envGate_ ? db > thr - 3.0f : db > thr;
        const bool rising = gate && !envGate_;
        envGate_ = gate;
        const float up = dt / (atk > 1e-4f ? atk : 1e-4f), down = dt / (rel > 1e-4f ? rel : 1e-4f);
        enum { kIdle = 0, kAttack, kDecaying, kSustain };
        if (mode == kEnvAD || mode == kEnvCYC) { if (rising) envStage_ = kAttack; }
        if (mode == kEnvAR) envStage_ = gate ? (envStage_ == kSustain ? kSustain : kAttack) : kDecaying;
        switch (envStage_)
        {
            case kAttack:
                env_ += up;
                if (env_ >= 1.0f) { env_ = 1.0f; envStage_ = mode == kEnvAR ? kSustain : kDecaying; }
                break;
            case kDecaying:
                env_ -= down;
                if (env_ <= 0.0f) { env_ = 0.0f; envStage_ = (mode == kEnvCYC && gate) ? kAttack : kIdle; }
                break;
            case kSustain: env_ = 1.0f; break;
            default: break;
        }
    }

    void runLfo(const mpc::ProcessContext& ctx, int offset, float dt)
    {
        const int tb = mpc::clamp(intOf(kLfoTime), 0, kNumLfoTimes - 1);
        const float rate = param(kLfoRate).toPlain(lastLfoRateN_) * 0.01f;    // -1..1
        const float speed = std::pow(2.0f, 2.0f * rate);
        const float prev = lfoPhase_;
        if (tb < kFirstSyncedTime)
        {
            lfoPhase_ += dt * speed / kLfoTimeValue[tb];
        }
        else
        {
            const float beats = kLfoTimeValue[tb] / speed;
            const mpc::Transport& t = ctx.transport;
            if (t.playing && t.ppqValid)
            {
                const double bpm = mpc::dsp::safeBpm(t.bpm);
                const double ppq = t.ppqPos + (double)offset / (double)fs_ * bpm / 60.0;
                lfoPhase_ = mpc::dsp::ppqPhase(ppq, beats);
            }
            else lfoPhase_ += dt / mpc::dsp::beatsToSeconds(beats, ctx.transport.bpm);
        }
        bool wrapped = false;
        if (lfoPhase_ >= 1.0f) { lfoPhase_ -= std::floor(lfoPhase_); wrapped = true; }
        if (!(lfoPhase_ >= 0.0f && lfoPhase_ < 1.0f)) { lfoPhase_ = 0.0f; wrapped = true; }   // NaN-proof
        if (lfoPhase_ < prev - 0.5f) wrapped = true;   // synced phase jumped back
        if (wrapped) { lfoPrevRand_ = lfoNextRand_; lfoNextRand_ = rng_.bip(); }
        const float p = lfoPhase_;
        switch (intOf(kLfoWave))
        {
            case 0: lfoValue_ = std::sin(2.0f * springz::kPi * p); break;
            case 1: lfoValue_ = p < 0.25f ? 4.0f * p : (p < 0.75f ? 2.0f - 4.0f * p : 4.0f * p - 4.0f); break;
            case 2: lfoValue_ = 2.0f * p - 1.0f; break;
            case 3: lfoValue_ = 1.0f - 2.0f * p; break;
            case 4: lfoValue_ = p < 0.5f ? 1.0f : -1.0f; break;
            case 5: lfoValue_ = p < 0.5f ? -1.0f : 1.0f; break;
            case 6: lfoValue_ = lfoPrevRand_; break;
            default: lfoValue_ = lfoPrevRand_ + (lfoNextRand_ - lfoPrevRand_) * smoothstep(p); break;
        }
    }

    // ------------------------------------------------------------------------------------------
    // Factory programs. Values are plain (dB, %, Hz, choice index), unlisted parameters default.
    // Program numbers are saved in projects: never reorder, append only.
    // ------------------------------------------------------------------------------------------
    void preset(const char* name, std::initializer_list<std::pair<int, float>> overrides)
    {
        std::vector<float> v((size_t)kNumParams);
        for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = param(i).def;
        for (const auto& o : overrides) v[(size_t)o.first] = o.second;
        addProgram(name, v);
    }

    void addPresets()
    {
        enum { T4 = 0, T8, T9, Duo, Micro, Single, Echo, Tower };   // T4/T8/T9 = Classic / Dense / Open
        enum { kTgtInput = 0, kTgtDwell, kTgtTone, kTgtCutoff, kTgtRes, kTgtBlend, kTgtStereo, kTgtShake,
               kTgtDecay, kTgtTension, kTgtDrip, kTgtCoupling, kTgtWidth, kTgtMix, kTgtLfoRate, kTgtAmDepth };
        enum { kQuarter = 0, kEighth, kSixteenth };
        // LFO time indices
        enum { kT01s = 0, kT1s, kT10s, kT32, kT16T, kT16, kT8T, kT8, kT4T, kT8D, kT4, kT4D, kT2, kT1, kT2b, kT4b };
        enum { kSine = 0, kTri, kSawUp, kSawDown, kSqrHiLo, kSqrLoHi, kRandHold, kRandGlide };

        // 0-17: the Spring Tank programs, same sounds and numbers (two renamed).
        preset("Init Tank", {});
        preset("Combo Classic", { {kMix, 30}, {kDecay, 55}, {kDensity, 55}, {kCoupling, 60}, {kDrive, 25}, {kTone, 30} });
        preset("Surf Drip", { {kMix, 50}, {kDecay, 66}, {kTension, -40}, {kDensity, 82}, {kCoupling, 35},
                              {kDrive, 45}, {kTone, 45}, {kBright, 1}, {kOutput, -2} });
        preset("Dub Splash", { {kMix, 55}, {kDecay, 86}, {kTension, -55}, {kDensity, 72}, {kCoupling, 70},
                               {kDrive, 55}, {kTone, -10}, {kWidth, 120},
                               {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 180} });
        preset("Short Box", { {kTank, T8}, {kMix, 28}, {kDecay, 40}, {kTension, -20}, {kDensity, 40},
                              {kCoupling, 60}, {kDrive, 30}, {kTone, 10} });
        preset("Long Nine", { {kTank, T9}, {kMix, 35}, {kDecay, 64}, {kCoupling, 55}, {kBright, 1}, {kWidth, 110} });
        preset("Duo Wash", { {kTank, Duo}, {kMix, 40}, {kDecay, 74}, {kDensity, 60}, {kCoupling, 85},
                             {kWidth, 130}, {kTone, 10}, {kOutput, -2} });
        preset("Sloppy Wobble", { {kMix, 45}, {kDecay, 60}, {kTension, -90}, {kDensity, 85},
                                  {kLfoTime, kT1s}, {kLfoRate, -30}, {kM1Src, kSrcLfo}, {kM1Tgt, kTgtTension}, {kM1Amt, 6} });
        preset("Tight Metal", { {kTank, T9}, {kMix, 35}, {kDecay, 60}, {kTension, 70}, {kDensity, 30},
                                {kCoupling, 20}, {kBright, 1} });
        preset("Transient Twang", { {kMix, 40}, {kDecay, 60}, {kEnvMode, kEnvAD}, {kEnvThr, -18},
                                    {kEnvAtk, 1}, {kEnvRel, 120}, {kM1Src, kSrcEnv}, {kM1Tgt, kTgtShake}, {kM1Amt, 35} });
        preset("Endless Coil", { {kTank, T9}, {kMix, 50}, {kDecay, 100}, {kDensity, 65}, {kCoupling, 90} });
        preset("Wah Sweep", { {kMix, 45}, {kFltRoute, 0}, {kFltBlend, 0}, {kFltMid, 1}, {kFltCut, 900}, {kFltRes, 55},
                              {kLfoTime, kT2}, {kLfoWave, kTri}, {kM2Src, kSrcLfo}, {kM2Amt, 45} });
        preset("Ducked Beat", { {kTank, T9}, {kMix, 45}, {kDecay, 55}, {kDuck, 60}, {kWidth, 120},
                                {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 150} });
        preset("Stutter Shake", { {kTank, T8}, {kMix, 45}, {kDecay, 58}, {kLfoTime, kT8}, {kLfoWave, kSqrHiLo},
                                  {kM1Src, kSrcLfo}, {kM1Tgt, kTgtShake}, {kM1Amt, 25} });
        preset("Micro Combo", { {kTank, Micro}, {kMix, 30}, {kDecay, 38}, {kDensity, 60}, {kDrive, 30}, {kTone, 25} });
        preset("Cartoon Boing", { {kTank, Single}, {kMix, 45}, {kDecay, 55}, {kTension, -50}, {kDensity, 90},
                                  {kDrive, 20}, {kWidth, 0} });
        preset("Tape Echo Spring", { {kTank, Echo}, {kMix, 40}, {kDecay, 58}, {kDensity, 60}, {kDrive, 50},
                                     {kTone, -15}, {kCoupling, 40} });
        preset("Studio Tower", { {kTank, Tower}, {kMix, 32}, {kDecay, 66}, {kDensity, 35}, {kCoupling, 75},
                                 {kTone, 10}, {kBright, 1}, {kWidth, 115} });

        // 18-27 (1.2.0): simple, musical starting points.
        preset("Amp Reverb 3", { {kMix, 22}, {kDecay, 46}, {kDensity, 58}, {kCoupling, 55}, {kDrive, 20}, {kTone, 15} });
        preset("Drum Room Spring", { {kTank, T8}, {kMix, 24}, {kDecay, 30}, {kTension, -5}, {kDensity, 35},
                                     {kCoupling, 70}, {kDuck, 35}, {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 220} });
        preset("Snare Splash", { {kMix, 42}, {kDecay, 62}, {kTension, -40}, {kDensity, 75}, {kCoupling, 45},
                                 {kDrive, 35}, {kTone, 10}, {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 260} });
        preset("Vocal Spring", { {kTank, T9}, {kMix, 20}, {kDecay, 50}, {kDensity, 40}, {kCoupling, 65},
                                 {kTone, 5}, {kDuck, 30}, {kWidth, 115}, {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 180} });
        preset("Keys Halo", { {kTank, T9}, {kMix, 30}, {kDecay, 64}, {kDensity, 45}, {kCoupling, 75}, {kBright, 1},
                              {kTone, 10}, {kWidth, 125} });
        preset("Bass Safe", { {kTank, T8}, {kMix, 25}, {kDecay, 42}, {kDensity, 45}, {kCoupling, 60},
                              {kFltRoute, 0}, {kFltBlend, 100}, {kFltCut, 300} });
        preset("Full Dwell Surf", { {kMix, 60}, {kDecay, 72}, {kTension, -45}, {kDensity, 92}, {kCoupling, 30},
                                    {kDrive, 85}, {kTone, 40}, {kBright, 1}, {kOutput, -3} });
        preset("Lo-Fi Radio", { {kTank, Echo}, {kMix, 45}, {kDecay, 52}, {kDrive, 60}, {kTone, -20}, {kWidth, 0},
                                {kFltRoute, 1}, {kFltBlend, 0}, {kFltMid, 1}, {kFltCut, 1300}, {kFltRes, 35} });
        preset("Sample Glue", { {kTank, Tower}, {kMix, 15}, {kDecay, 40}, {kDensity, 30}, {kCoupling, 85}, {kWidth, 110} });
        preset("Tight Slap", { {kTank, Micro}, {kMix, 30}, {kDecay, 24}, {kTension, 35}, {kDensity, 50}, {kCoupling, 30},
                               {kDrive, 25} });

        // 28-36 (1.2.0): wild spring stuff, no bends needed.
        preset("Crash Every Beat", { {kMix, 55}, {kDecay, 70}, {kTension, -45}, {kDensity, 80}, {kLfoTime, kT4},
                                     {kLfoWave, kSqrHiLo}, {kM1Src, kSrcLfo}, {kM1Tgt, kTgtShake}, {kM1Amt, 70},
                                     {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 140}, {kOutput, -2} });
        preset("Infinite Freeze", { {kTank, Tower}, {kMix, 70}, {kDecay, 100}, {kDensity, 60}, {kCoupling, 90},
                                    {kWidth, 140}, {kHold, 1}, {kOutput, -3} });
        preset("Chirp Machine", { {kTank, Single}, {kMix, 55}, {kDecay, 70}, {kTension, -100}, {kDensity, 100},
                                  {kCoupling, 0}, {kWidth, 60}, {kEnvMode, kEnvAD}, {kEnvThr, -24}, {kEnvAtk, 1},
                                  {kEnvRel, 300}, {kM1Src, kSrcEnv}, {kM1Tgt, kTgtTension}, {kM1Amt, 40} });
        preset("Rubber Room", { {kTank, Duo}, {kMix, 50}, {kDecay, 72}, {kDensity, 85}, {kCoupling, 60},
                                {kLfoTime, kT1s}, {kLfoRate, 20}, {kLfoWave, kRandGlide},
                                {kM1Src, kSrcLfo}, {kM1Tgt, kTgtTension}, {kM1Amt, 30},
                                {kM2Src, kSrcLfo}, {kM2Tgt, kTgtDrip}, {kM2Amt, -25}, {kOutput, -2} });
        preset("Gated Drip", { {kTank, T4}, {kMix, 60}, {kDecay, 75}, {kDensity, 80}, {kDrive, 40},
                               {kAmSrc, kSrcEnv}, {kAmTgt, 1}, {kAmDepth, 100},
                               {kEnvMode, kEnvAR}, {kEnvThr, -30}, {kEnvAtk, 1}, {kEnvRel, 90} });
        preset("Backwards Bloom", { {kTank, T9}, {kMix, 65}, {kDecay, 80}, {kDensity, 55}, {kCoupling, 80}, {kWidth, 130},
                                    {kAmSrc, kSrcEnv}, {kAmTgt, 1}, {kAmDepth, -100},
                                    {kEnvMode, kEnvEF}, {kEnvAtk, 20}, {kEnvRel, 900} });
        preset("Spring Siren", { {kTank, Micro}, {kMix, 55}, {kDecay, 85}, {kDensity, 75}, {kCoupling, 50},
                                 {kFltRoute, 1}, {kFltBlend, 0}, {kFltMid, 1}, {kFltCut, 1200}, {kFltRes, 70},
                                 {kLfoTime, kT1}, {kLfoWave, kTri},
                                 {kM1Src, kSrcLfo}, {kM1Tgt, kTgtTension}, {kM1Amt, 45},
                                 {kM2Src, kSrcLfo}, {kM2Tgt, kTgtCutoff}, {kM2Amt, 35} });
        preset("Smear Cloud", { {kTank, Duo}, {kMix, 60}, {kDecay, 88}, {kDensity, 100}, {kCoupling, 100},
                                {kTone, -15}, {kWidth, 140}, {kLfoTime, kT10s}, {kLfoWave, kRandGlide},
                                {kM1Src, kSrcLfo}, {kM1Tgt, kTgtDrip}, {kM1Amt, -30}, {kOutput, -4} });
        preset("Step Tension", { {kTank, T4}, {kMix, 50}, {kDecay, 66}, {kDensity, 85}, {kCoupling, 40},
                                 {kLfoTime, kT16}, {kLfoWave, kRandHold},
                                 {kM1Src, kSrcLfo}, {kM1Tgt, kTgtTension}, {kM1Amt, 35} });

        // 37-44 (1.2.0): BENT showcases (Bend on).
        preset("Bent: Dub Kicker", { {kMix, 50}, {kDecay, 74}, {kTension, -45}, {kDensity, 78}, {kDrive, 40},
                                     {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 160},
                                     {kBBend, 1}, {kBKick, 60}, {kBRattle, 25}, {kBPulse, kQuarter} });
        preset("Bent: Loose Can", { {kTank, Echo}, {kMix, 50}, {kDecay, 66}, {kDensity, 65}, {kDrive, 50},
                                    {kBBend, 1}, {kBRattle, 85} });
        preset("Bent: Finger Choke", { {kTank, T9}, {kMix, 50}, {kDecay, 82}, {kDensity, 70}, {kCoupling, 60},
                                       {kBBend, 1}, {kBFinger, 70} });
        preset("Bent: Seasick Pull", { {kTank, Tower}, {kMix, 50}, {kDecay, 78}, {kDensity, 70}, {kCoupling, 70},
                                       {kWidth, 125}, {kBBend, 1}, {kBPull, 80}, {kOutput, -2} });
        preset("Bent: Howl Round", { {kMix, 50}, {kDecay, 60}, {kDensity, 70}, {kCoupling, 50}, {kOutput, -3},
                                     {kBBend, 1}, {kBHowl, 65} });
        // 42 and 44 used Trem until 1.4.0: the throb is now the AMP mod (an LFO on the wet), Scrape adds the zaps.
        preset("Bent: Surf Zap", { {kMix, 55}, {kDecay, 66}, {kTension, -40}, {kDensity, 85}, {kDrive, 60},
                                   {kTone, 35}, {kBright, 1}, {kLfoTime, kT8}, {kLfoWave, kSine},
                                   {kAmSrc, kSrcLfo}, {kAmTgt, 1}, {kAmDepth, 60},
                                   {kBBend, 1}, {kBScrape, 45}, {kBPulse, kEighth} });
        preset("Bent: Junkyard", { {kTank, T8}, {kMix, 55}, {kDecay, 70}, {kDensity, 75}, {kDrive, 45}, {kOutput, -2},
                                   {kBBend, 1}, {kBKick, 45}, {kBRattle, 70}, {kBPull, 45}, {kBHowl, 25}, {kBFinger, 20},
                                   {kBPulse, kEighth} });
        preset("Bent: Haunted Amp", { {kTank, T4}, {kMix, 55}, {kDecay, 70}, {kDensity, 70}, {kTone, -20},
                                      {kLfoTime, kT4}, {kLfoWave, kSine}, {kAmSrc, kSrcLfo}, {kAmTgt, 1}, {kAmDepth, 55},
                                      {kBBend, 1}, {kBHowl, 50}, {kBFinger, 35}, {kBPulse, kQuarter} });
        // 45 (1.4.0): the new bend on its own.
        preset("Bent: Dub Zapper", { {kTank, Echo}, {kMix, 55}, {kDecay, 76}, {kTension, -30}, {kDensity, 80},
                                     {kDrive, 40}, {kFltRoute, 1}, {kFltBlend, 100}, {kFltCut, 220},
                                     {kBBend, 1}, {kBKick, 35}, {kBScrape, 70}, {kBPulse, kQuarter}, {kOutput, -3} });
    }

    // ------------------------------------------------------------------------------------------
    springz::Tank tank_;
    springz::ResampleBank rs_;
    mpc::dsp::SVF fltL_, fltR_;
    mpc::dsp::OnePoleHP sendHp_[2];
    springz::Rng rng_;                       // LFO random waves (same sequence as Spring Tank)
    springz::Rng bendRng_{};                 // BENT only, so the plain reverb's random numbers never change

    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ false };
    std::atomic<int> healCount_{ 0 };

    float fs_ = 44100.0f;
    int phase_ = 0, ctrlLeft_ = 0;
    bool firstTick_ = true, filterOn_ = false, preFilter_ = false, softClip_ = true, clearing_ = false;
    float tankOutL_ = 0.0f, tankOutR_ = 0.0f, upL_ = 0.0f, upR_ = 0.0f, lastWet_ = 0.0f;
    float toneLoC_ = 0.02f, toneHiC_ = 0.3f, toneLo_[2] = {0, 0}, toneHi_[2] = {0, 0};
    float fltK_ = 2.0f, cLp_ = 1.0f, cBp_ = 0.0f, cHp_ = 0.0f;
    float fade_ = 1.0f; int fadeDir_ = 0;
    float lfoPhase_ = 0.0f, lfoValue_ = 0.0f, lfoPrevRand_ = 0.0f, lfoNextRand_ = 0.0f, lastLfoRateN_ = 0.5f;
    float env_ = 0.0f; int envStage_ = 0; bool envGate_ = false;
    float peakIn_ = 0.0f, peakOut_ = 0.0f, duckEnv_ = 0.0f;
    Ramp preGain_, drive2_, driveBias_, toneLoG_, toneHiG_, amInGain_;
    Ramp wetGain_, dryGain_, width_, midGain_;
    // BENT
    float pulsePhase_ = 0.0f; bool pulseSynced_ = false; long long pulseIdx_ = 0;
    int bounceLeft_ = 0, strikes_ = 0; float bounceForce_ = 0.0f;
    bool scrapeArmed_ = false, scrapeUp_ = true; int scrapes_ = 0;
};

GC_PLUGIN_ENTRY(Springz)
