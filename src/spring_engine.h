// spring_engine.h - the physical spring-tank model used by Springz (and the physical bends of its BENT page).
//
// SPDX-License-Identifier: MIT
//
// What is modelled (all of it runs at a reduced "tank rate", like real tanks that rarely carry
// anything above 5 kHz: host / 4 normally, host / 2 with BRIGHT):
//
//   * Each spring is a bidirectional waveguide: a FORWARD path (input transducer -> output
//     transducer) and a BACKWARD path (reflection travelling back). Energy bounces between the
//     two ends; every round trip loses a little (DECAY) and its top end first.
//   * Dispersion: in a helical spring low frequencies travel faster than high ones, so every
//     echo arrives as an upward "chirp" and each new round trip smears it further. Each path
//     is a cascade of first-order allpass filters (Abel/Berners, Valimaki/Parker/Abel style
//     "spectral delay filter") followed by a fractional delay. DRIP (the "density" parameter) sets how much delay
//     the high frequencies gain relative to the lows (the chirp depth and echo smear).
//   * Split springs (Classic, Open, Duo): two half-springs hooked together. The joint is a
//     lossless scattering junction, so part of each wavefront reflects early and the echo
//     pattern fills in faster. Joints are deliberately off-centre, like real ones.
//   * COUPLING: at both ends the springs share the mounting plate. A fraction of every wave
//     arriving at an end is handed to the other springs of the same tank (an orthogonal
//     mixing matrix, so it never adds energy). 0 = independent springs, echoic; 1 = a wash.
//   * TENSION changes the transit time of every spring (and the dispersion with it).
//   * SHAKE: moving the tank (the parameter's motion, not its position) thumps the springs and,
//     when moved hard, makes them collide: sparse random impulses that the springs turn into
//     the familiar crash. A slow random drift keeps the springs from sounding static.
//
// BENT (BendControls, all ignored while `on` is false, so the stock tank runs bit for bit as before):
//   * STRIKE  a solenoid hitting the pan: a thump into every spring plus a burst of collisions (the dub "crash").
//   * RATTLE  a loose spring slapping the chassis: above a level threshold the wave is stopped short (non-linear)
//             and the hit rings a small metal resonator bank that feeds back into the springs (clank, buzz).
//   * FINGER  a finger resting on the springs: extra loss (choked, muffled), added mass (longer, detuned) and a
//             pressure that never stays still (warble).
//   * PULL    a hand stretching the springs: elastic random tugs on the tension; the tail bends in pitch and
//             boings when it is let go.
//   * HOWL    the tank's output re-amped into its own input through a band-pass and a soft clipper, with an
//             automatic gain that keeps the howl a steady roar instead of a runaway.
//   * SCRAPE  a pick (or a screwdriver) dragged along a coil: every turn of wire it crosses is a small click that the
//             dispersive springs turn into a chirp, and the clicks speed up or slow down as the stroke goes on, so a
//             stroke is the spring "zap" (up and down strokes take turns). The plugin says when a stroke starts.
//
// The engine is self-contained (no framework dependency) so the offline renderer in tests/render.cpp and the DSP
// tests use exactly the same code as the plugin.
//
// Realtime: all memory is allocated once (allocate(), called from the plugin's constructor) for the highest host
// rate supported (96 kHz). setHostRate() / configure() only pick sizes and coefficients inside that memory; clearing
// the delay memory is done in slices (clearStep) so no single block pays for a big memset.

#ifndef SPRINGZ_ENGINE_H
#define SPRINGZ_ENGINE_H

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace springz {

constexpr float kPi = 3.14159265358979f;
constexpr double kMaxHostRate = 96000.0;   // memory is sized for this; higher rates still run (delays are clamped)

inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
// Same as clampf for every finite value, but a NaN comes back as `lo` (used wherever a value becomes an index).
inline float clampIdx(float v, float lo, float hi) { return v > lo ? (v < hi ? v : hi) : lo; }

// ---------------------------------------------------------------------------------------------
// Tiny helpers
// ---------------------------------------------------------------------------------------------

struct Rng
{
    uint32_t s = 0x2545F491u;
    void seed(uint32_t v) { s = v ? v : 0x2545F491u; }
    uint32_t next() { uint32_t x = s; x ^= x << 13; x ^= x >> 17; x ^= x << 5; s = x; return x; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }            // [0,1)
    float bip() { return (float)(next() >> 8) * (2.0f / 16777216.0f) - 1.0f; }     // [-1,1)
};

struct Biquad   // transposed direct form II
{
    float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
    void setCoeffs(float nb0, float nb1, float nb2, float na1, float na2) { b0 = nb0; b1 = nb1; b2 = nb2; a1 = na1; a2 = na2; }
    void reset() { z1 = z2 = 0.0f; }
    inline float process(float x)
    {
        const float y = b0 * x + z1;
        z1 = b1 * x - a1 * y + z2;
        z2 = b2 * x - a2 * y;
        return y;
    }
    // RBJ cookbook designs (called from configure / control ticks, not per sample).
    void lowpass(float fc, float q, float fs)
    {
        const float w = 2.0f * kPi * clampf(fc, 10.0f, 0.45f * fs) / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q);
        const float a0 = 1.0f + al;
        setCoeffs((1.0f - c) * 0.5f / a0, (1.0f - c) / a0, (1.0f - c) * 0.5f / a0, -2.0f * c / a0, (1.0f - al) / a0);
    }
    void highpass(float fc, float q, float fs)
    {
        const float w = 2.0f * kPi * clampf(fc, 10.0f, 0.45f * fs) / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q);
        const float a0 = 1.0f + al;
        setCoeffs((1.0f + c) * 0.5f / a0, -(1.0f + c) / a0, (1.0f + c) * 0.5f / a0, -2.0f * c / a0, (1.0f - al) / a0);
    }
    void bandpass(float fc, float q, float fs)   // constant 0 dB peak gain
    {
        const float w = 2.0f * kPi * clampf(fc, 10.0f, 0.45f * fs) / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q);
        const float a0 = 1.0f + al;
        setCoeffs(al / a0, 0.0f, -al / a0, -2.0f * c / a0, (1.0f - al) / a0);
    }
};

// ---------------------------------------------------------------------------------------------
// 4-wide float vectors (GCC/Clang vector extension): NEON on the MPC (arm32 and arm64), SSE on a
// computer. Lanes are independent springs or channels, so one instruction serves all of them.
// ---------------------------------------------------------------------------------------------

typedef float v4f __attribute__((vector_size(16)));
inline v4f splat(float x) { return v4f{x, x, x, x}; }

// ---------------------------------------------------------------------------------------------
// Resampling between the host rate and the tank rate.
// Elliptic low-pass filters, designed offline in normalised frequency (so they work at any host
// rate): x4 = pass 0.095 fs / stop 0.150 fs / 75 dB, x2 = pass 0.19 fs / stop 0.30 fs / 75 dB.
// Content that would alias lands above the band the springs carry anyway.
// All four filters (decimate L/R, interpolate L/R) share coefficients, so they run as one
// vector cascade: lanes 0/1 = send L/R going down, lanes 2/3 = return L/R coming up.
// ---------------------------------------------------------------------------------------------

struct ResampleBank
{
    v4f b0[4], b1[4], b2[4], a1[4], a2[4], z1[4], z2[4];
    int n = 0;
    void setFactor(int factor)
    {
        static const float x4[4][5] = {
            {8.805240738538e-04f, -1.150132498108e-05f, 8.805240738538e-04f, -7.628195333384e-01f, 0.0f},
            {1.0f, 1.0f, 0.0f, -1.525469314905e+00f, 6.502617195987e-01f},
            {1.0f, -9.860443456864e-01f, 1.0f, -1.535026856875e+00f, 7.935208924920e-01f},
            {1.0f, -1.232121550488e+00f, 1.0f, -1.577503038160e+00f, 9.335845348968e-01f}};
        static const float x2[3][5] = {
            {1.034365513978e-02f, 1.896086542693e-02f, 1.034365513978e-02f, -9.696322278559e-01f, 2.941507323473e-01f},
            {1.0f, 1.066472142119e+00f, 1.0f, -7.491358819675e-01f, 5.399774752553e-01f},
            {1.0f, 6.088592331831e-01f, 1.0f, -5.914129018996e-01f, 8.416256156733e-01f}};
        const float (*c)[5] = factor == 4 ? x4 : x2;
        n = factor == 4 ? 4 : 3;
        for (int i = 0; i < n; ++i)
        {
            b0[i] = splat(c[i][0]); b1[i] = splat(c[i][1]); b2[i] = splat(c[i][2]);
            a1[i] = splat(c[i][3]); a2[i] = splat(c[i][4]);
        }
        reset();
    }
    void reset() { for (int i = 0; i < 4; ++i) { z1[i] = splat(0.0f); z2[i] = splat(0.0f); } }
    inline v4f process(v4f x)
    {
        for (int i = 0; i < n; ++i)
        {
            const v4f y = b0[i] * x + z1[i];
            z1[i] = b1[i] * x - a1[i] * y + z2[i];
            z2[i] = b2[i] * x - a2[i] * y;
            x = y;
        }
        return x;
    }
};

// ---------------------------------------------------------------------------------------------
// A delay line with a cubic (Catmull-Rom) fractional read. Read BEFORE write each sample.
// read(d) returns the sample written d samples ago (d >= 2; the engine keeps d >= 3).
// ---------------------------------------------------------------------------------------------

struct FracDelay
{
    float* buf = nullptr;
    int mask = 0, w = 0;
    void attach(float* memory, int sizePow2) { buf = memory; mask = sizePow2 - 1; w = 0; }
    inline void write(float x) { buf[w] = x; w = (w + 1) & mask; }
    inline float read(float d) const
    {
        float rp = (float)w - d;
        if (rp < 0.0f) rp += (float)(mask + 1);
        const int i = (int)rp;
        const float f = rp - (float)i;
        const float xm1 = buf[(i - 1) & mask], x0 = buf[i & mask], x1 = buf[(i + 1) & mask], x2 = buf[(i + 2) & mask];
        const float c1 = 0.5f * (x1 - xm1);
        const float c2 = xm1 - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
        const float c3 = 0.5f * (x2 - xm1) + 1.5f * (x0 - x1);
        return ((c3 * f + c2) * f + c1) * f + x0;
    }
};

// ---------------------------------------------------------------------------------------------
// Dispersion: M first-order allpass sections  H(z) = (a + z^-K) / (1 + a z^-K),  K = 1 or 2.
// K = 2 is run as two interleaved K = 1 chains (even / odd samples).
// Group delay per section rises from K(1-a)/(1+a) at DC to K(1+a)/(1-a) at fs/(2K): highs late.
// One bank holds the forward and the backward path of up to four springs: lane i = spring i,
// each lane with its own coefficient. Two vectors in flight keep the CPU's pipeline busy.
// ---------------------------------------------------------------------------------------------

constexpr int kMaxStages = 64;   // per path segment

struct DispersionBank
{
    v4f zf[2][kMaxStages + 1];
    v4f zb[2][kMaxStages + 1];
    int M = 0, K = 1, ph = 0;
    void clear() { std::memset(zf, 0, sizeof(zf)); std::memset(zb, 0, sizeof(zb)); ph = 0; }
    inline void process(v4f& xf, v4f& xb, const v4f a)
    {
        v4f* F = zf[ph];
        v4f* B = zb[ph];
        if (K == 2) ph ^= 1;
        v4f x = xf, y = xb;
        for (int i = 0; i < M; ++i)
        {
            const v4f of = a * (x - F[i + 1]) + F[i];
            const v4f ob = a * (y - B[i + 1]) + B[i];
            F[i] = x; B[i] = y;
            x = of; y = ob;
        }
        F[M] = x; B[M] = y;
        xf = x; xb = y;
    }
};

// Schroeder allpass used as in-spring diffusion ("smear"). Lossless for |g| < 1.
struct SmearAllpass
{
    float* buf = nullptr;
    int mask = 0, w = 0, d = 1;
    void attach(float* memory, int sizePow2) { buf = memory; mask = sizePow2 - 1; w = 0; }
    inline float process(float x, float g)
    {
        const float del = buf[(w - d) & mask];
        const float v = x + g * del;
        buf[w] = v; w = (w + 1) & mask;
        return del - g * v;
    }
};

// ---------------------------------------------------------------------------------------------
// Tank definitions
// ---------------------------------------------------------------------------------------------

// Order is permanent (saved in projects as the Tank Type index): append new types at the end.
enum TankType { kType4 = 0, kType8, kType9, kDuo4, kMicro, kSingle, kEcho, kTower, kNumTankTypes };

struct SpringDef
{
    float ms;      // one-way transit time at Tension -33 % (the classic 33 / 37 / 41 ms pattern)
    float joint;   // position of the joint along the spring (0 = not split)
    float pan;     // output (and input) position, -1 left .. +1 right
    int   group;   // springs in the same group share a mount (coupling); Duo has two tanks
};

struct TankDef
{
    int n;
    SpringDef s[4];
    float dispScale;              // how strongly this tank chirps
    float jointMin, jointMax;     // joint reflection range (scaled by Drip)
    float hpHz, lpHz;             // output transducer band
    float sparkle;                // BRIGHT: level of the band above the transducer low-pass (real tanks: ~-20 dB)
    float smear;                  // in-spring diffusion (coil irregularities): echo smear, scaled by Drip
    float makeup;                 // output level trim so the types sit at similar loudness
    bool  stereoTanks;            // Duo / Tower: group 0 hears the left input, group 1 the right
};

inline const TankDef& tankDef(int type)
{
    static const TankDef defs[kNumTankTypes] = {
        // Classic (was "Type 4"): large dual tank (organ / big amp). Two split springs, splashy, audible echoes.
        { 2, { {33.0f, 0.47f, -1.0f, 0}, {41.0f, 0.54f, 1.0f, 0}, {0, 0, 0, 0}, {0, 0, 0, 0} },
          1.00f, 0.10f, 0.45f, 110.0f, 4600.0f, 0.12f, 0.30f, 1.60f, false },
        // Dense (was "Type 8"): shorter three-spring tank, springs not split. Dense, mid-centric, less boing.
        { 3, { {33.0f, 0.0f, -1.0f, 0}, {37.0f, 0.0f, 0.0f, 0}, {41.0f, 0.0f, 1.0f, 0}, {0, 0, 0, 0} },
          0.55f, 0.0f, 0.0f, 230.0f, 3700.0f, 0.08f, 1.00f, 1.60f, false },
        // Open (was "Type 9"): long three-spring tank with split springs. Open, more echoes, better behaved.
        { 3, { {35.5f, 0.45f, -1.0f, 0}, {40.0f, 0.53f, 0.0f, 0}, {44.5f, 0.58f, 1.0f, 0}, {0, 0, 0, 0} },
          0.85f, 0.06f, 0.36f, 90.0f, 4900.0f, 0.14f, 0.50f, 1.60f, false },
        // Duo: two Classic tanks side by side, true stereo in and out.
        { 4, { {33.0f, 0.47f, -1.0f, 0}, {41.0f, 0.54f, -0.45f, 0}, {35.0f, 0.51f, 0.45f, 1}, {39.0f, 0.56f, 1.0f, 1} },
          1.00f, 0.10f, 0.45f, 110.0f, 4600.0f, 0.12f, 0.35f, 1.60f, true },
        // Micro: the tiny two-spring tank of small combos and pedals. Short, bouncy, bright.
        { 2, { {21.0f, 0.0f, -0.8f, 0}, {25.5f, 0.0f, 0.8f, 0}, {0, 0, 0, 0}, {0, 0, 0, 0} },
          1.20f, 0.0f, 0.0f, 150.0f, 5000.0f, 0.14f, 0.25f, 1.35f, false },
        // Single: one long spring on its own. The purest "boing" and drip, sparse echoes, mono.
        { 1, { {48.0f, 0.0f, 0.0f, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0} },
          1.40f, 0.0f, 0.0f, 120.0f, 4300.0f, 0.10f, 0.08f, 1.60f, false },
        // Echo: the short split springs inside tape-echo units. Narrow band, gritty, great for dub.
        { 2, { {26.0f, 0.44f, -0.6f, 0}, {30.5f, 0.57f, 0.6f, 0}, {0, 0, 0, 0}, {0, 0, 0, 0} },
          0.85f, 0.12f, 0.50f, 220.0f, 3100.0f, 0.05f, 0.55f, 1.60f, false },
        // Tower: studio tower unit, two pairs of very long springs, one pair per side. Lush, smooth, wide.
        { 4, { {52.0f, 0.43f, -1.0f, 0}, {58.0f, 0.52f, -0.45f, 0}, {63.5f, 0.47f, 0.45f, 1}, {71.0f, 0.56f, 1.0f, 1} },
          0.45f, 0.06f, 0.30f, 70.0f, 5000.0f, 0.20f, 1.00f, 1.60f, true },
    };
    return defs[(type < 0 || type >= kNumTankTypes) ? 0 : type];
}

// ---------------------------------------------------------------------------------------------
// Live controls, set once per control block (normalised 0..1 unless stated).
// ---------------------------------------------------------------------------------------------

struct TankControls
{
    float decay = 0.5f;      // 0..1  -> T60 0.35 s .. 17.5 s
    float tension = -0.33f;  // -1..1 -> transit time x2.09 .. x0.24 (relative to the -33 % pattern)
    float density = 0.5f;    // 0..1  -> chirp depth / echo smear / joint reflection (the DRIP knob)
    float coupling = 0.5f;   // 0..1
    float shake = 0.0f;      // 0..1  position of the tank (motion excites it)
    bool  hold = false;      // freeze: lossless loop, input muted
};

// The BENT page's physical bends (the pulse clock that times kicks and scrapes lives in the plugin). Ignored while
// `on` is false.
struct BendControls
{
    bool  on = false;
    float rattle = 0.0f;     // 0..1
    float finger = 0.0f;     // 0..1
    float pull = 0.0f;       // 0..1
    float howl = 0.0f;       // 0..1
    float strike = 0.0f;     // > 0 on the control block where a solenoid strike lands (its force, 0..1.2)
    float scrape = 0.0f;     // > 0 on the control block where a scrape stroke starts (its pressure, 0..1)
    float scrapeLen = 0.0f;  // that stroke's length in seconds
    bool  scrapeUp = true;   // stroke direction: the clicks speed up (up) or slow down (down)
};

inline float decayToT60(float d) { return 0.35f * std::pow(50.0f, clampf(d, 0.0f, 1.0f)); }

// ---------------------------------------------------------------------------------------------
// The tank
// ---------------------------------------------------------------------------------------------

class Tank
{
public:
    static constexpr int kMaxSprings = 4;
    static constexpr int kStagesPerTransit = 64;   // allpass sections along one spring, one way

    // The one allocation, for the highest host rate supported (the largest tank rate is host / 2). Constructor only.
    void allocate(double maxHostRate = kMaxHostRate)
    {
        segCap_ = ringFor(maxHostRate, 0.160);
        smearCap_ = ringFor(maxHostRate, 0.010, 4);
        memory_.assign((size_t)segCap_ * kMaxSprings * 4 + (size_t)smearCap_ * kMaxSprings * 3, 0.0f);
        dirty_ = 0;
        setHostRate(44100.0);
        configure(type_, bright_);
    }

    // Choose the ring sizes for a host rate (no allocation). The delay memory must be clean (see clearStep) before
    // the tank runs again if it was used at another size.
    void setHostRate(double hostRate)
    {
        hostRate_ = hostRate > 1000.0 ? hostRate : 44100.0;
        clearSpring_ = 0; clearPos_ = 0;                // sizes change: any clearing restarts at the new size
        size_ = ringFor(hostRate_, 0.160);
        if (size_ > segCap_) size_ = segCap_;
        smearSize_ = ringFor(hostRate_, 0.010, 4);
        if (smearSize_ > smearCap_) smearSize_ = smearCap_;
    }

    // Choose tank type and rate: coefficients and memory layout only (no clearing; the plugin fades the wet out,
    // clears in slices, then fades back in).
    void configure(int type, bool bright)
    {
        type_ = (type < 0 || type >= kNumTankTypes) ? 0 : type;
        bright_ = bright;
        factor_ = bright ? 2 : 4;
        tankRate_ = (float)(hostRate_ / factor_);
        const int K = bright ? 2 : 1;     // keeps the chirp region below ~5.5 kHz at both rates
        const TankDef& def = tankDef(type_);
        for (int i = 0; i < kMaxSprings; ++i)
        {
            Spring& sp = springs_[i];
            sp.active = i < def.n;
            sp.def = def.s[i];
            sp.split = sp.def.joint > 0.0f;
            for (int s = 0; s < 4; ++s)
                sp.seg[s].attach(memory_.data() + (size_t)segCap_ * (size_t)(i * 4 + s), size_);
            float* smearMem = memory_.data() + (size_t)segCap_ * kMaxSprings * 4;
            for (int s = 0; s < 3; ++s)
            {
                sp.smear[s].attach(smearMem + (size_t)smearCap_ * (size_t)(i * 3 + s), smearSize_);
                const float ms = s == 0 ? 1.9f + 0.63f * (float)i : (s == 1 ? 3.7f + 1.13f * (float)i : 2.9f + 0.81f * (float)i);
                sp.smear[s].d = (int)clampIdx(ms * 0.001f * tankRate_, 1.0f, (float)(smearSize_ - 1));
            }
            sp.gL = std::sqrt(0.5f * (1.0f - sp.def.pan));
            sp.gR = std::sqrt(0.5f * (1.0f + sp.def.pan));
            if (def.stereoTanks) { sp.wL = sp.def.group == 0 ? 1.0f : 0.0f; sp.wR = 1.0f - sp.wL; }
            else                 { sp.wL = 0.5f * (1.0f - sp.def.pan); sp.wR = 0.5f * (1.0f + sp.def.pan); }
            sp.rng.seed(0x9E3779B9u * (uint32_t)(i + 1) + (uint32_t)type_ * 7919u);
        }
        split_ = def.s[0].joint > 0.0f;   // a tank's springs are either all split or none
        near_.M = split_ ? kStagesPerTransit / 2 : kStagesPerTransit; near_.K = K;
        far_.M = split_ ? kStagesPerTransit - near_.M : 0;           far_.K = K;
        hpL_.highpass(def.hpHz, 0.6f, tankRate_); hpR_ = hpL_;
        lpL_.lowpass(def.lpHz, 0.65f, tankRate_); lpR_ = lpL_;
        sparkle_ = bright ? def.sparkle : 0.0f;
        outGain_ = def.makeup / std::sqrt((float)def.n);
        // the rattle's chassis: a few inharmonic plate modes below the transducer roll-off
        static const float plateHz[kPlateModes] = { 1180.0f, 1730.0f, 2650.0f, 3870.0f };
        for (int k = 0; k < kPlateModes; ++k) plate_[k].bandpass(plateHz[k], 28.0f, tankRate_);
        resetState();
    }

    // Small state only (filters, dispersion, shake): cheap enough for any block.
    void resetState()
    {
        for (Spring& sp : springs_)
        {
            sp.lossZ = 0.0f;
            sp.drift = sp.driftTarget = 0.0f;
        }
        near_.clear(); far_.clear();
        hpL_.reset(); hpR_.reset(); lpL_.reset(); lpR_.reset();
        levelComp_ = levelTarget_; levelStep_ = 0.0f;
        shakePos_ = shakePrev_ = shakeVel_ = 0.0f; rattle_ = 0.0f; thump_ = 0.0f;
        first_ = true;
        resetBends();
    }

    // Clears the delay memory of every spring that has been used, at most `maxFloats` floats per call.
    // Returns true when all of it is clean. Call while the tank is not running (the plugin mutes the wet).
    bool clearStep(int maxFloats)
    {
        while (maxFloats > 0)
        {
            if (clearSpring_ >= kMaxSprings) { clearSpring_ = 0; clearPos_ = 0; dirty_ = 0; return true; }
            if (!(dirty_ & (1u << clearSpring_))) { ++clearSpring_; clearPos_ = 0; continue; }
            // one spring = 4 segments of size_ + 3 smear rings of smearSize_
            const int total = 4 * size_ + 3 * smearSize_;
            const int n = total - clearPos_ < maxFloats ? total - clearPos_ : maxFloats;
            for (int k = 0; k < n; )
            {
                const int pos = clearPos_ + k;
                float* base; int len, off;
                if (pos < 4 * size_) { const int s = pos / size_; off = pos - s * size_; len = size_ - off;
                                       base = memory_.data() + (size_t)segCap_ * (size_t)(clearSpring_ * 4 + s); }
                else { const int p2 = pos - 4 * size_, s = p2 / smearSize_; off = p2 - s * smearSize_; len = smearSize_ - off;
                       base = memory_.data() + (size_t)segCap_ * kMaxSprings * 4 + (size_t)smearCap_ * (size_t)(clearSpring_ * 3 + s); }
                if (len > n - k) len = n - k;
                std::memset(base + off, 0, sizeof(float) * (size_t)len);
                k += len;
            }
            clearPos_ += n;
            maxFloats -= n;
            if (clearPos_ >= total) { ++clearSpring_; clearPos_ = 0; }
        }
        return false;
    }
    bool clean() const { return dirty_ == 0; }
    void markDirty() { dirty_ = 0xF; clearSpring_ = 0; clearPos_ = 0; }   // e.g. after a non-finite value
#ifdef SPRINGZ_TESTING
    // Tests only: poison the delay memory to prove that the plugin heals itself.
    void debugPoison() { for (size_t i = 0; i < memory_.size(); i += 61) memory_[i] = std::nanf(""); dirty_ = 0xF; }
#endif

    int factor() const { return factor_; }
    float tankRate() const { return tankRate_; }
    int type() const { return type_; }
    bool bright() const { return bright_; }

    // One-way transit time (ms) of spring i for a tension value: handy for display.
    static float transitMs(int type, int i, float tension)
    {
        return tankDef(type).s[i].ms * std::pow(3.0f, -(clampf(tension, -1.0f, 1.0f) + 0.33f));
    }

    // Update everything that depends on the controls. Call once per control block with the
    // number of tank samples the block will run (the delays glide across it).
    void update(const TankControls& c, const BendControls& b, int tankSamples)
    {
        const TankDef& def = tankDef(type_);
        const float t60 = decayToT60(c.decay);
        const float t60hf = t60 * (0.10f + 0.30f * clampf(c.decay, 0.0f, 1.0f));
        float tensionFactor = std::pow(3.0f, -(clampf(c.tension, -1.0f, 1.0f) + 0.33f));
        const float dens = clampf(c.density, 0.0f, 1.0f);
        const float spreadFrac = def.dispScale * (0.10f + 1.9f * std::pow(dens, 1.3f));
        smearG_ = clampf(def.smear * (0.15f + 0.6f * dens), 0.0f, 0.72f);
        const float jointR = def.jointMin + (def.jointMax - def.jointMin) * c.density;
        const float wHf = 2.0f * kPi * 3500.0f / tankRate_;   // where the HF decay is specified
        const float cosW = std::cos(wHf);
        const int K = bright_ ? 2 : 1;
        const float theta = clampf(c.coupling, 0.0f, 1.0f) * 0.25f * kPi;
        coupC_ = std::cos(theta); coupS_ = std::sin(theta);
        inputMute_ = c.hold;

        const int ns = tankSamples > 0 ? tankSamples : 1;
        const float dtTick = (float)ns / tankRate_;          // seconds covered by this update

        // Shake: the parameter is the tank's position; its motion excites the springs.
        // Velocity drives the collisions (rattle), acceleration gives the body thump.
        const float pos = clampf(c.shake, 0.0f, 1.0f);
        if (first_) { shakePos_ = shakePrev_ = pos; shakeVel_ = 0.0f; }
        shakePos_ += clampf(dtTick / 0.006f, 0.0f, 1.0f) * (pos - shakePos_);   // suspension softens jumps
        const float vel = (shakePos_ - shakePrev_) / dtTick;                    // tank widths per second
        shakePrev_ = shakePos_;
        const float acc = vel - shakeVel_;
        shakeVel_ = vel;
        thump_ = acc * kThumpGain / (float)ns;
        rattle_ = rattle_ * std::exp(-dtTick / 0.12f) + std::fabs(vel) * dtTick * kRattleGain;
        if (rattle_ > 3.0f) rattle_ = 3.0f;
        const float driftNew = dtTick / 0.7f, driftGlide = clampf(dtTick / 0.3f, 0.0f, 1.0f);

        // ---- BENT: what the bender's hands do to the springs (nothing here runs while the bend is off) ----
        float fingerP = 0.0f, fingerLossT = 0.0f;
        if (b.on) bendTick(b, dtTick, tensionFactor, fingerP, fingerLossT);
        else { bendOn_ = false; scrapeLeft_ = 0; }   // a stroke cut short by Bend off does not resume later

        const float inv = 1.0f / (float)ns;
        // Short (tight) springs pack more echoes into each second: keep the level steady.
        levelTarget_ = tensionFactor < 1.0f ? std::pow(tensionFactor, 0.45f) : 1.0f;
        if (first_) levelComp_ = levelTarget_;
        levelStep_ = (levelTarget_ - levelComp_) * inv;
        for (int i = 0; i < def.n; ++i)
        {
            Spring& sp = springs_[i];
            float T = sp.def.ms * 0.001f * tensionFactor * tankRate_;             // transit, tank samples
            if (bendOn_ && fingerP > 0.0f)
            {
                // the finger rests mostly on the first spring: added mass slows it, the pressure wobbles
                const float wgt = i == 0 ? 1.0f : 0.4f;
                T *= 1.0f + fingerP * wgt * (0.09f + 0.014f * fingerWob_);
            }
            // Allpass coefficient that gives the wanted chirp spread S over M stages:
            //   spread per section = K * 4a / (1 - a^2)  ->  a = (-2 + sqrt(4 + u^2)) / u, u = S / (M K)
            const float S = spreadFrac * T;
            const float u = S / (float)(kStagesPerTransit * K);
            float a = u > 1e-4f ? (-2.0f + std::sqrt(4.0f + u * u)) / u : 0.0f;
            a = clampf(a, 0.0f, 0.88f);
            sp.a = a;
            aLanes_[i] = a;
            const float dcPerStage = (float)K * (1.0f - a) / (1.0f + a);

            // Slow random drift of each spring's length (plus jitter while rattling).
            if (sp.rng.uni() < driftNew) sp.driftTarget = sp.rng.bip();
            sp.drift += driftGlide * (sp.driftTarget - sp.drift);
            const float wobble = (sp.drift * (0.3f + 4.0f * rattle_) + sp.rng.bip() * rattle_ * 0.8f) * (float)K;

            const float p = sp.split ? sp.def.joint : 1.0f;
            float dNear = p * T - (float)near_.M * dcPerStage + wobble;
            float dFar  = (1.0f - p) * T - (float)far_.M * dcPerStage - wobble * 0.5f;
            const float maxD = (float)(size_ - 8);
            dNear = clampIdx(dNear, 3.0f, maxD);
            dFar = sp.split ? clampIdx(dFar, 3.0f, maxD) : 0.0f;
            if (first_) { sp.dNear = dNear; sp.dFar = dFar; }
            sp.dNearStep = (dNear - sp.dNear) * inv;
            sp.dFarStep = (dFar - sp.dFar) * inv;

            // Joint scattering (lossless): r reflects, t transmits, r^2 + t^2 = 1.
            sp.r = sp.split ? jointR : 0.0f;
            sp.t = std::sqrt(1.0f - sp.r * sp.r);

            // Loss per round trip: broadband gain plus a one-pole low-pass sized so that
            // 3.5 kHz decays with t60hf instead of t60.
            const float roundTrip = 2.0f * T / tankRate_;   // seconds
            if (c.hold)
            {
                sp.g = 0.99997f; sp.lossQ = 0.0f;
            }
            else
            {
                sp.g = std::pow(10.0f, -3.0f * roundTrip / t60);
                const float G = std::pow(10.0f, -3.0f * roundTrip * (1.0f / t60hf - 1.0f / t60));
                const float G2 = G * G;
                if (G2 >= 0.99999f) sp.lossQ = 0.0f;
                else
                {
                    const float B = (1.0f - G2 * cosW) / (1.0f - G2);
                    sp.lossQ = clampf(B - std::sqrt(B * B - 1.0f), 0.0f, 0.95f);
                }
            }
            if (bendOn_ && fingerP > 0.0f)
            {
                // a finger soaks up energy (even with Hold on) and the top end goes first
                sp.g *= std::pow(10.0f, -3.0f * roundTrip / fingerLossT);
                const float q = 0.30f + 0.62f * fingerP;
                if (sp.lossQ < q) sp.lossQ = q;
            }
        }
        first_ = false;
    }

    // Run one tank sample. inL/inR are the (decimated) send; outputs are the stereo return.
    inline void process(float inL, float inR, float& outL, float& outR)
    {
        const TankDef& def = tankDef(type_);
        const int n = def.n;
        float arriveOut[kMaxSprings], arriveIn[kMaxSprings];
        float jf[kMaxSprings], jb[kMaxSprings];
        if (inputMute_) { inL = 0.0f; inR = 0.0f; }
        dirty_ |= (1u << n) - 1u;

        // 1. Read what arrives at each end (and at the joints) from the past.
        float yl = 0.0f, yr = 0.0f;
        for (int i = 0; i < n; ++i)
        {
            Spring& sp = springs_[i];
            sp.dNear += sp.dNearStep;
            sp.dFar += sp.dFarStep;
            if (sp.split)
            {
                jf[i] = sp.seg[kF1].read(sp.dNear);    // forward wave reaching the joint
                arriveOut[i] = sp.seg[kF2].read(sp.dFar);
                jb[i] = sp.seg[kB2].read(sp.dFar);     // backward wave reaching the joint
                arriveIn[i] = sp.seg[kB1].read(sp.dNear);
            }
            else
            {
                arriveOut[i] = sp.seg[kF1].read(sp.dNear);
                arriveIn[i] = sp.seg[kB1].read(sp.dNear);
            }
            yl += arriveOut[i] * sp.gL;
            yr += arriveOut[i] * sp.gR;
        }

        // BENT: the bender's extra excitation for this sample (strike, chassis clank, re-amped howl)
        float bentIn = 0.0f, bentOut = 0.0f;
        if (bendOn_) bendSample(arriveOut, n, bentIn, bentOut);

        // 2. Ends: coupling through the shared mount, then losses at the output end.
        float reflOut[kMaxSprings], reflIn[kMaxSprings];
        couple(arriveOut, reflOut, n, 1.0f);
        couple(arriveIn, reflIn, n, -1.0f);

        // Shake: collisions are sparse random knocks while the tank is rattling.
        float knock = 0.0f; int knockSpring = -1;
        if (rattle_ > 1e-4f && rng_.uni() < clampf(rattle_ * 0.12f, 0.0f, 0.35f))
        {
            knock = rng_.bip() * rattle_ * 1.2f;
            knockSpring = (int)(rng_.uni() * (float)n);
        }

        // 3. Work out what enters every path this sample (scalar), then disperse all springs at
        //    once (vector) and write the results into the delay lines.
        v4f nf = splat(0.0f), nb = splat(0.0f), ff = splat(0.0f), fb = splat(0.0f);
        for (int i = 0; i < n; ++i)
        {
            Spring& sp = springs_[i];
            sp.lossZ += (1.0f - sp.lossQ) * (reflOut[i] - sp.lossZ);
            // safety net: a loop can never run away, and a NaN never survives a round trip
            float back = sp.g * sp.lossZ;
            back = back > -6.0f ? (back < 6.0f ? back : 6.0f) : (back <= -6.0f ? -6.0f : 0.0f);
            if (smearG_ > 0.0f) back = sp.smear[1].process(sp.smear[0].process(back, smearG_), -smearG_);
            const float sgn = (i & 1) ? -1.0f : 1.0f;
            float fwd = reflIn[i] + inL * sp.wL + inR * sp.wR + thump_ * sgn;
            back -= thump_ * sgn * 0.7f;
            if (i == knockSpring) { fwd += knock; back -= knock * 0.5f; }
            if (bendOn_) { fwd += bentIn * sgn; back -= bentIn * sgn * 0.5f; }
            if (smearG_ > 0.0f) fwd = sp.smear[2].process(fwd, smearG_ * 0.8f);

            if (split_)
            {
                // Joint scattering (lossless) for the waves that met there this sample.
                nf[i] = fwd;                               // F1: input end -> joint
                nb[i] = -sp.r * jf[i] + sp.t * jb[i];      // B1: joint -> input end
                ff[i] = sp.t * jf[i] + sp.r * jb[i];       // F2: joint -> output end
                fb[i] = back;                              // B2: output end -> joint
            }
            else
            {
                nf[i] = fwd;                               // F: input -> output
                nb[i] = back;                              // B: output -> input
            }
        }
        near_.process(nf, nb, aLanes_);
        if (split_) far_.process(ff, fb, aLanes_);
        for (int i = 0; i < n; ++i)
        {
            Spring& sp = springs_[i];
            sp.seg[kF1].write(nf[i]); sp.seg[kB1].write(nb[i]);
            if (split_) { sp.seg[kF2].write(ff[i]); sp.seg[kB2].write(fb[i]); }
        }

        // 4. Output transducers.
        levelComp_ += levelStep_;
        const float og = outGain_ * levelComp_;
        yl *= og; yr *= og;
        if (bendOn_) { yl += bentOut; yr += bentOut * plateSide_; }
        const float hl = hpL_.process(yl), hr = hpR_.process(yr);
        const float ll = lpL_.process(hl), lr = lpR_.process(hr);
        outL = ll + sparkle_ * (hl - ll);   // BRIGHT keeps a faint band above the transducer roll-off
        outR = lr + sparkle_ * (hr - lr);
        if (bendOn_) { howlPrev_ = 0.5f * (outL + outR); }
    }

private:
    enum { kF1 = 0, kF2 = 1, kB2 = 2, kB1 = 3 };
    static constexpr int kPlateModes = 4;

    static int ringFor(double hostRate, double seconds, int extra = 16)
    {
        const double maxTankRate = hostRate / 2.0;
        const int need = (int)(seconds * maxTankRate) + extra;
        int s = 1; while (s < need) s <<= 1;
        return s;
    }

    struct Spring
    {
        bool active = false, split = false;
        SpringDef def{};
        FracDelay seg[4];
        SmearAllpass smear[3];
        float a = 0.5f, r = 0.0f, t = 1.0f, g = 0.9f, lossQ = 0.0f, lossZ = 0.0f;
        float dNear = 100.0f, dFar = 0.0f, dNearStep = 0.0f, dFarStep = 0.0f;
        float gL = 0.7f, gR = 0.7f, wL = 0.5f, wR = 0.5f;
        float drift = 0.0f, driftTarget = 0.0f;
        Rng rng;
    };

    // Exchange energy between springs that share a mount: a ring of 2x2 rotations between
    // neighbouring springs of the same group. Rotations are orthogonal, so coupling moves energy
    // around without adding or losing any (decay stays what DECAY says). angle 0 = independent,
    // pi/4 = each end hands half its energy on.
    inline void couple(const float* w, float* out, int n, float sgn) const
    {
        const TankDef& def = tankDef(type_);
        for (int i = 0; i < n; ++i) out[i] = w[i];
        if (coupS_ == 0.0f) return;
        const float c = coupC_, s = coupS_ * sgn;
        for (int g = 0; g < 2; ++g)
        {
            int idx[kMaxSprings], cnt = 0;
            for (int i = 0; i < n; ++i) if (def.s[i].group == g) idx[cnt++] = i;
            if (cnt < 2) continue;
            const int pairs = cnt == 2 ? 1 : cnt;
            for (int k = 0; k < pairs; ++k)
            {
                float& x = out[idx[k]];
                float& y = out[idx[(k + 1) % cnt]];
                const float nx = c * x - s * y, ny = s * x + c * y;
                x = nx; y = ny;
            }
        }
    }

    // ---- BENT ------------------------------------------------------------------------------------------------
    void resetBends()
    {
        bendOn_ = false;
        kickEnv_ = kickLp_ = 0.0f;
        scrapeLeft_ = 0; scrapeTotal_ = 1; scrapeClick_ = scrapePh_ = scrapeForce_ = 0.0f; scrapeRate_ = 45.0f; scrapeMul_ = 1.0f;
        for (auto& p : plate_) p.reset();
        for (float& c : contact_) c = 0.0f;
        plateIn_ = 0.0f;
        howlBp_.reset(); howlEnv_ = 0.0f; howlPrev_ = 0.0f; howlG_ = 0.0f; howlDrift_ = howlDriftT_ = 0.0f;
        pullX_ = pullV_ = pullTarget_ = 0.0f; pullTimer_ = 0.0f;
        fingerWob_ = fingerWobT_ = 0.0f;
        rattleThr_ = 1e9f; rattleGain_ = 0.0f;
    }

    // Control rate: turn the bend knobs into this block's coefficients.
    void bendTick(const BendControls& b, float dt, float& tensionFactor, float& fingerP, float& fingerLossT)
    {
        bendOn_ = true;
        // STRIKE: the solenoid hits the pan. A short thump (shaped noise) into every spring, and the springs
        // clatter against each other for a moment (the shake's collision model).
        if (b.strike > 0.0f)
        {
            kickEnv_ = b.strike;
            rattle_ += 1.1f * b.strike;
            if (rattle_ > 3.0f) rattle_ = 3.0f;
        }
        kickDecay_ = std::exp(-1.0f / (0.0045f * tankRate_));

        // SCRAPE: a new stroke. The click rate glides exponentially between 45 Hz and ~1.3 kHz over the stroke
        // (one multiply per sample), up or down.
        if (b.scrape > 0.0f && b.scrapeLen > 0.0f)
        {
            const float lo = 45.0f, hi = std::min(1300.0f, 0.12f * tankRate_);
            scrapeTotal_ = std::max(16, (int)(clampf(b.scrapeLen, 0.0f, 2.0f) * tankRate_));
            scrapeLeft_ = scrapeTotal_;
            scrapeForce_ = clampf(b.scrape, 0.0f, 1.0f);
            scrapeRate_ = b.scrapeUp ? lo : hi;
            scrapeMul_ = std::exp((b.scrapeUp ? 1.0f : -1.0f) * std::log(hi / lo) / (float)scrapeTotal_);
            scrapePh_ = 0.0f;
        }

        // RATTLE: threshold falls as the knob rises; above it the spring slaps the chassis.
        const float r = clampf(b.rattle, 0.0f, 1.0f);
        rattleThr_ = r > 0.001f ? 0.015f + 0.42f * (1.0f - r) * (1.0f - r) : 1e9f;
        rattleGain_ = 1.0f + 3.0f * r;

        // FINGER: pressure with a restless wobble (a few Hz), loss time from 12 s down to 0.2 s.
        const float f = clampf(b.finger, 0.0f, 1.0f);
        if (bendRng_.uni() < dt * 5.0f) fingerWobT_ = bendRng_.bip();
        fingerWob_ += clampf(dt * 22.0f, 0.0f, 1.0f) * (fingerWobT_ - fingerWob_);
        fingerP = f * (0.85f + 0.15f * fingerWob_);
        fingerLossT = 0.2f * std::pow(60.0f, 1.0f - fingerP);

        // PULL: random tugs (mostly stretches, sometimes letting go) through a hand-and-spring that overshoots.
        const float pl = clampf(b.pull, 0.0f, 1.0f);
        if (pl > 0.001f)
        {
            pullTimer_ -= dt;
            if (pullTimer_ <= 0.0f)
            {
                pullTarget_ = bendRng_.uni() < 0.3f ? 0.0f : 0.3f + 0.7f * bendRng_.uni();
                pullTimer_ = (0.3f + 1.2f * bendRng_.uni()) * (1.25f - 0.7f * pl);
            }
        }
        else pullTarget_ = 0.0f;
        const float w0 = 2.0f * kPi * 1.7f, zeta = 0.2f;
        const float accP = w0 * w0 * (pullTarget_ - pullX_) - 2.0f * zeta * w0 * pullV_;
        pullV_ += accP * dt;
        pullX_ += pullV_ * dt;
        tensionFactor *= std::exp2(-1.1f * pl * pullX_);
        thump_ += accP * pl * 0.0006f;          // letting go of a stretched spring: a boing

        // HOWL: band-pass rising with the knob, loop gain past 1 from about half way, held back by an AGC. The
        // "speaker" drifts a little (like a hand-held mic or a cab being moved), so the howl wanders between modes.
        const float h = clampf(b.howl, 0.0f, 1.0f);
        howlG_ = h > 0.001f ? 2.6f * h * h : 0.0f;
        howlKnee_ = 0.004f + 0.045f * h * h;     // where the AGC holds the roar: a whistle low down, a roar up top
        if (h > 0.001f)
        {
            if (bendRng_.uni() < dt * 0.8f) howlDriftT_ = bendRng_.bip();
            howlDrift_ += clampf(dt * 1.5f, 0.0f, 1.0f) * (howlDriftT_ - howlDrift_);
            howlBp_.bandpass(480.0f * (1.0f + 2.4f * h) * (1.0f + 0.22f * howlDrift_), 1.6f, tankRate_);
        }
        plateSide_ = 0.8f;
    }

    // Tank rate: the bends' extra excitation. in = into the springs, out = straight to the output transducer.
    inline void bendSample(float* arriveOut, int n, float& in, float& out)
    {
        // strike: decaying low-passed noise burst with a push at the start
        if (kickEnv_ > 1e-4f)
        {
            kickLp_ += 0.45f * (bendRng_.bip() - kickLp_);
            in += kickEnv_ * (0.55f + 1.6f * kickLp_);
            kickEnv_ *= kickDecay_;
        }
        else kickEnv_ = 0.0f;
        // scrape: the pick crossing the coil turns, unevenly (stick-slip), pressing hardest mid-stroke; each crossing
        // is a short click, with a little friction hiss between them
        if (scrapeLeft_ > 0)
        {
            const float u = 1.0f - (float)scrapeLeft_ / (float)scrapeTotal_;
            const float press = 4.0f * u * (1.0f - u);
            scrapeRate_ *= scrapeMul_;
            scrapePh_ += scrapeRate_ * (0.9f + 0.2f * bendRng_.uni()) / tankRate_;
            if (scrapePh_ >= 1.0f)
            {
                scrapePh_ -= 1.0f;
                scrapeClick_ += scrapeForce_ * press * (0.35f + 0.3f * bendRng_.uni());
            }
            in += scrapeClick_ + scrapeForce_ * press * 0.015f * bendRng_.bip();
            out += 0.08f * scrapeClick_;   // the pick on the coil right by the pickup: a little of it heard direct
            scrapeClick_ *= 0.72f;         // a soft, slightly dull click: the buzz's pitch glide stays audible
            --scrapeLeft_;
        }
        else scrapeClick_ = 0.0f;
        // rattle: waves above the threshold are stopped short (the coil hits the chassis), and each new contact
        // (the excess growing) knocks the chassis plate, which rings and shakes the springs a little more
        float hit = 0.0f;
        for (int i = 0; i < n; ++i)
        {
            const float x = arriveOut[i];
            const float ax = x < 0.0f ? -x : x;
            float ex = 0.0f;
            if (ax > rattleThr_)
            {
                ex = ax - rattleThr_;
                arriveOut[i] = x < 0.0f ? -(rattleThr_ + 0.5f * ex) : rattleThr_ + 0.5f * ex;
            }
            const float d = ex - contact_[i];
            contact_[i] = ex;
            if (d > 0.0f) hit += x < 0.0f ? -d : d;
        }
        plateIn_ = hit * rattleGain_;
        float pl = 0.0f;
        for (int k = 0; k < kPlateModes; ++k) pl += plate_[k].process(plateIn_) * (k & 1 ? -0.8f : 1.0f);
        in += 0.12f * pl;
        out += 0.35f * pl;
        // howl: the return, band-passed, soft clipped, fed back into the drive coil
        if (howlG_ > 0.0f)
        {
            const float v = howlBp_.process(howlPrev_);
            const float av = v < 0.0f ? -v : v;
            howlEnv_ += (av > howlEnv_ ? 0.02f : 0.0015f) * (av - howlEnv_);
            const float over = howlEnv_ - howlKnee_;   // AGC: the roar settles where the loop gain comes back to 1
            float x = v * howlG_ / (1.0f + (over > 0.0f ? 40.0f * over / howlKnee_ * 0.05f : 0.0f));
            x = x > 1.0f ? 1.0f : (x < -1.0f ? -1.0f : x);
            in += 1.5f * x - 0.5f * x * x * x;
        }
        if (!(in > -8.0f && in < 8.0f)) in = 0.0f;
        if (!(out > -8.0f && out < 8.0f)) out = 0.0f;
    }

    double hostRate_ = 44100.0;
    float tankRate_ = 11025.0f;
    DispersionBank near_, far_;
    v4f aLanes_ = {0.5f, 0.5f, 0.5f, 0.5f};
    bool split_ = true;
    float levelComp_ = 1.0f, levelTarget_ = 1.0f, levelStep_ = 0.0f;
    int factor_ = 4, type_ = 0, size_ = 4096, smearSize_ = 256, segCap_ = 4096, smearCap_ = 256;
    unsigned dirty_ = 0;
    int clearSpring_ = 0, clearPos_ = 0;
    float sparkle_ = 0.0f, smearG_ = 0.0f;
    bool bright_ = false, first_ = true, inputMute_ = false;
    std::vector<float> memory_;
    Spring springs_[kMaxSprings];
    Biquad hpL_, hpR_, lpL_, lpR_;
    static constexpr float kThumpGain = 0.08f;    // tuned with tests/render.cpp
    static constexpr float kRattleGain = 1.6f;
    float outGain_ = 0.7f, coupC_ = 1.0f, coupS_ = 0.0f;
    float shakePos_ = 0.0f, shakePrev_ = 0.0f, shakeVel_ = 0.0f, rattle_ = 0.0f, thump_ = 0.0f;
    Rng rng_;
    // BENT state (own RNG, so the stock tank's random numbers never change)
    Rng bendRng_;
    bool bendOn_ = false;
    float kickEnv_ = 0.0f, kickLp_ = 0.0f, kickDecay_ = 0.99f;
    int scrapeLeft_ = 0, scrapeTotal_ = 1;
    float scrapeForce_ = 0.0f, scrapeRate_ = 45.0f, scrapeMul_ = 1.0f, scrapePh_ = 0.0f, scrapeClick_ = 0.0f;
    Biquad plate_[kPlateModes];
    float plateIn_ = 0.0f, plateSide_ = 0.8f, rattleThr_ = 1e9f, rattleGain_ = 0.0f, contact_[kMaxSprings] = {0, 0, 0, 0};
    Biquad howlBp_;
    float howlEnv_ = 0.0f, howlPrev_ = 0.0f, howlG_ = 0.0f, howlDrift_ = 0.0f, howlDriftT_ = 0.0f, howlKnee_ = 0.05f;
    float pullX_ = 0.0f, pullV_ = 0.0f, pullTarget_ = 0.0f, pullTimer_ = 0.0f;
    float fingerWob_ = 0.0f, fingerWobT_ = 0.0f;
};

} // namespace springz

#endif // SPRINGZ_ENGINE_H
