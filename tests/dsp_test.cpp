// DSP tests for Springz. They compile src/Springz.cpp itself (with the SDK framework) and drive the plugin the way
// the framework does, so they test exactly the code that ships. Build and run: tools/run_tests.py.
//
//   identity    uid, the 42 parameter ids of Spring Tank in order, 8 appended BENT parameters, Knob FX indices,
//               old program numbers / names (two renamed), no brand names in program names
//   bend off    Bend Off is bit for bit the plain reverb: every program, bend knobs and Pulse automated at random
//               every block (vs. left at 0), with a playing transport
//   bends       every bend changes the sound by a clear margin; Kick plays on the tempo grid; Howl sustains
//   safety      extremes, NaN parameters, NaN / inf input, all tanks, 44.1 / 48 / 96 kHz, odd block sizes: finite, bounded
//   heal        poisoned tank memory: detected, healed, the reverb comes back
//   switching   tank / Bright switches mid-stream: no gap longer than the fade, the wet comes back
//   tail        the longest decay is below -60 dB at tailSamples
//   cpu         time on this computer (the MPC figure comes from host_sim and the hardware)
#define SPRINGZ_TESTING 1
#include "Springz.cpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <random>
#include <string>
#include <vector>

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

// ---- a fake host that only answers audioMasterGetTime ----------------------------------------
static VstTimeInfo gTime;
static bool gPlaying = false;
static AEffect gDummy;
static VstIntPtr fakeHost(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{
    if (op == audioMasterGetTime) return (VstIntPtr)&gTime;
    return 0;
}

struct Rig
{
    std::unique_ptr<Springz> p{ new Springz() };
    double fs = 44100.0, pos = 0.0, bpm = 120.0;
    std::vector<float> L, R;
    explicit Rig(double rate = 44100.0, int program = 0, bool host = true)
    {
        fs = rate;
        if (host) { p->host_ = fakeHost; p->effect_ = &gDummy; }
        p->setProgram(program);
        p->internalSetSampleRate(rate);
        p->internalSetBlockSize(512);
        p->internalResume();
    }
    // runs n samples of f(t) through the plugin in blocks of `block`, in place (like the MPC)
    template <class F> void run(int n, F f, int block = 128)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        for (int i = 0; i < n; ++i) { L[(size_t)i] = f(i, 0); R[(size_t)i] = f(i, 1); }
        for (int i = 0; i < n; i += block)
        {
            const int m = std::min(block, n - i);
            std::memset(&gTime, 0, sizeof gTime);
            gTime.sampleRate = fs; gTime.samplePos = pos; gTime.tempo = bpm;
            gTime.ppqPos = pos / fs * bpm / 60.0;
            gTime.flags = kVstTempoValid | kVstPpqPosValid | (gPlaying ? kVstTransportPlaying : 0);
            float* io[2] = { L.data() + i, R.data() + i };
            p->internalProcess(io, io, m);
            pos += m;
        }
    }
    double rms(int from, int to) const
    {
        double s = 0; for (int i = from; i < to; ++i) s += (double)L[(size_t)i] * L[(size_t)i] + (double)R[(size_t)i] * R[(size_t)i];
        return std::sqrt(s / std::max(1, 2 * (to - from)));
    }
    bool finite() const { for (size_t i = 0; i < L.size(); ++i) if (!std::isfinite(L[i]) || !std::isfinite(R[i])) return false; return true; }
    float peak() const { float m = 0; for (size_t i = 0; i < L.size(); ++i) m = std::max(m, std::max(std::fabs(L[i]), std::fabs(R[i]))); return m; }
};

static double db(double x) { return 20.0 * std::log10(x + 1e-30); }

// Test material: plucked notes and a snare-like noise hit every 0.75 s, a quiet bass under it (deterministic).
static float material(int t, int ch, double fs = 44100.0)
{
    const double s = (double)t / fs;
    const double beat = std::fmod(s, 0.75);
    const int n = (int)(s / 0.75);
    const double hz = 220.0 * std::pow(2.0, ((n * 5) % 12) / 12.0);
    float x = (float)(0.35 * std::exp(-beat * 9.0) * std::sin(2.0 * 3.14159265358979 * hz * beat));
    uint32_t h = (uint32_t)t * 2654435761u ^ (uint32_t)ch * 0x9E3779B9u; h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12;
    const float noise = (float)(h & 0xFFFF) / 32768.0f - 1.0f;
    const double snare = std::fmod(s + 0.375, 0.75);
    x += (float)(0.25 * std::exp(-snare * 30.0)) * noise;
    x += (float)(0.08 * std::sin(2.0 * 3.14159265358979 * 55.0 * s));
    return x;
}
static float silence(int, int) { return 0.0f; }

// ---------------------------------------------------------------------------------------------
static void testIdentity()
{
    Springz p;
    const char* ids[] = { "output", "mix", "decay", "tension", "density", "shake", "tank", "coupling", "bright", "input",
                          "drive", "tone", "width", "softclip", "duck", "hold", "fltroute", "fltblend", "fltmid", "fltcut",
                          "fltres", "fltstereo", "amsrc", "amtgt", "amdepth", "lfotime", "lforate", "lfowave", "envsrc",
                          "envmode", "envthr", "envatk", "envrel", "m1src", "m1tgt", "m1amt", "m2src", "m2tgt", "m2amt",
                          "m3src", "m3tgt", "m3amt",
                          "b_kick", "b_rattle", "b_finger", "b_pull", "b_howl", "b_scrape", "b_pulse", "b_bend" };
    const int n = (int)(sizeof(ids) / sizeof(ids[0]));
    CHECK(p.numParams() == n && n == kNumParams && n == 50, "parameter count %d", p.numParams());
    for (int i = 0; i < n && i < p.numParams(); ++i) CHECK(p.param(i).id == ids[i], "parameter %d id %s, want %s", i, p.param(i).id.c_str(), ids[i]);
    CHECK(p.info().uniqueId == MPC_FOURCC('G', 'c', 'S', 't'), "uid changed");
    CHECK(p.info().tailSamples > 0 && p.info().tailSamples <= 44100 * 30, "tailSamples %d", p.info().tailSamples);
    // Knob FX mapping in plugin.json: Decay 2, Tension 3, Mix 1 / Dwell 10, Shake 5, Tank 6
    CHECK(p.param(2).id == "decay" && p.param(3).id == "tension" && p.param(1).id == "mix" &&
          p.param(10).id == "drive" && p.param(5).id == "shake" && p.param(6).id == "tank", "Knob FX indices moved");
    // BENT defaults: everything at 0, Pulse 1/8, Bend off
    for (int i = kBKick; i <= kBScrape; ++i) CHECK(p.param(i).def == 0.0f, "bend knob %d default %.1f", i, (double)p.param(i).def);
    CHECK(p.param(kBPulse).def == 1.0f && p.param(kBBend).def == 0.0f, "Pulse / Bend defaults");

    const char* old[] = { "Init Tank", "Combo Classic", "Surf Drip", "Dub Splash", "Short Box", "Long Nine", "Duo Wash",
                          "Sloppy Wobble", "Tight Metal", "Transient Twang", "Endless Coil", "Wah Sweep", "Ducked Beat",
                          "Stutter Shake", "Micro Combo", "Cartoon Boing", "Tape Echo Spring", "Studio Tower" };
    for (int i = 0; i < 18; ++i) CHECK(std::string(p.programName(i)) == old[i], "program %d is %s", i, p.programName(i));
    const char* banned[] = { "fender", "twin", "marshall", "hammond", "accutronics", "belton", "gibbs", "roland", "ampeg",
                             "vox", "peavey", "mesa", "orange", "boss", "strymon", "danelectro", "premier", "dub master",
                             "tubby", "perry", "scratch", "grampian", "okko", "surfy", "space echo", "echoplex" };
    int bent = 0;
    for (int i = 0; i < p.numPrograms(); ++i)
    {
        std::string nm = p.programName(i);
        std::string lo = nm; for (char& c : lo) c = (char)std::tolower((unsigned char)c);
        for (const char* b : banned) CHECK(lo.find(b) == std::string::npos, "program %d '%s' names a brand or artist (%s)", i, nm.c_str(), b);
        CHECK(nm.size() <= 24, "program name too long: %s", nm.c_str());
        if (nm.rfind("Bent: ", 0) == 0) ++bent;
    }
    CHECK(p.numPrograms() >= 40 && bent >= 6, "programs %d, bent %d", p.numPrograms(), bent);
    std::printf("  identity: %d parameters (42 kept + 8 appended), %d programs (%d Bent)\n", p.numParams(), p.numPrograms(), bent);
}

// ---------------------------------------------------------------------------------------------
static void testBendOffBitIdentical()
{
    Springz probe;
    const int np = probe.numPrograms();
    int checked = 0, differing = 0;
    for (int prog = 0; prog < np; ++prog)
    {
        gPlaying = prog % 2 == 0;   // half with a playing transport (the synced clock paths), half free-running
        Rig a(44100.0, prog), b(44100.0, prog);
        for (int k = kBKick; k <= kBPulse; ++k) { a.p->set(k, a.p->param(k).def); }
        a.p->set(kBBend, 0.0f); b.p->set(kBBend, 0.0f);
        b.p->set(kBKick, 100.0f); b.p->set(kBRattle, 100.0f); b.p->set(kBFinger, 100.0f); b.p->set(kBPull, 100.0f);
        b.p->set(kBHowl, 100.0f); b.p->set(kBScrape, 100.0f); b.p->set(kBPulse, 2.0f);
        // first half: knobs at the extremes; second half: knobs automated at random every block
        const int n = 44100 * 2, blk = 128;
        std::vector<float> outA, outB;
        std::mt19937 rng(1234u + (unsigned)prog);
        for (int pass = 0; pass < 2; ++pass)
        {
            for (int i = 0; i < n; i += blk)
            {
                if (pass == 1)
                    for (int k = kBKick; k <= kBPulse; ++k) b.p->setNormalised(k, (float)(rng() % 1001) / 1000.0f);
                const int base = pass * n + i;
                a.run(blk, [&](int t, int c) { return material(base + t, c); }, blk);
                b.run(blk, [&](int t, int c) { return material(base + t, c); }, blk);
                outA.insert(outA.end(), a.L.begin(), a.L.end()); outA.insert(outA.end(), a.R.begin(), a.R.end());
                outB.insert(outB.end(), b.L.begin(), b.L.end()); outB.insert(outB.end(), b.R.begin(), b.R.end());
            }
        }
        const bool same = outA.size() == outB.size() && std::memcmp(outA.data(), outB.data(), outA.size() * sizeof(float)) == 0;
        if (!same) ++differing;
        CHECK(same, "program %d (%s): Bend Off output depends on the bend knobs", prog, probe.programName(prog));
        ++checked;
    }
    gPlaying = false;
    std::printf("  bend off: %d programs x 4 s, bend knobs extreme then random every block: %d bit-identical, %d differ\n",
                checked, checked - differing, differing);
}

// ---------------------------------------------------------------------------------------------
static void testBends()
{
    struct B { int param; const char* name; float value; };
    const B bends[] = { {kBKick, "Kick", 60}, {kBRattle, "Rattle", 80}, {kBFinger, "Finger", 70}, {kBPull, "Pull", 80},
                        {kBHowl, "Howl", 60}, {kBScrape, "Scrape", 70} };
    const int n = 44100 * 4;
    auto setup = [](Rig& r) { r.p->set(kMix, 55.0f); r.p->set(kDecay, 70.0f); r.p->set(kBBend, 1.0f); };
    Rig ref; setup(ref);
    ref.run(n, [](int t, int c) { return material(t, c); });
    const double refRms = ref.rms(0, n);
    // Bend on with every knob at 0 should sound like the plain reverb (tiny float differences allowed)
    {
        Rig plain; plain.p->set(kMix, 55.0f); plain.p->set(kDecay, 70.0f);
        plain.run(n, [](int t, int c) { return material(t, c); });
        double d = 0; for (int i = 0; i < n; ++i) d += std::fabs(plain.L[(size_t)i] - ref.L[(size_t)i]);
        CHECK(d / n < 1e-6, "Bend on with all knobs at 0 changes the sound (mean diff %.3g)", d / n);
    }
    for (const B& b : bends)
    {
        Rig r; setup(r); r.p->set(b.param, b.value);
        r.run(n, [](int t, int c) { return material(t, c); });
        double d = 0; for (int i = 0; i < n; ++i) { const double e = r.L[(size_t)i] - ref.L[(size_t)i], f = r.R[(size_t)i] - ref.R[(size_t)i]; d += e * e + f * f; }
        const double rel = db(std::sqrt(d / (2.0 * n)) / refRms);
        CHECK(rel > -14.0 && r.finite() && r.peak() <= 1.0f, "%s at %.0f %%: difference only %.1f dB re the output (finite %d, peak %.2f)",
              b.name, (double)b.value, rel, r.finite(), (double)r.peak());
        std::printf("  bend %-6s %3.0f %%: difference %+.1f dB re the plain output, level %+.1f dB (plain %+.1f dB), peak %.2f\n",
                    b.name, (double)b.value, rel, db(r.rms(0, n)), db(refRms), (double)r.peak());
    }
    // Kick on the grid: 4 s at 120 BPM, playing, 1/4 -> 8 strikes, 1/16 -> 32 strikes; it also plays in silence
    for (int pulse = 0; pulse < 3; ++pulse)
    {
        gPlaying = true;
        Rig r; r.p->set(kBBend, 1.0f); r.p->set(kBKick, 50.0f); r.p->set(kBPulse, (float)pulse); r.p->set(kMix, 60.0f);
        r.run(n, silence);
        const int want = 8 << (pulse * 1);
        const int want2 = pulse == 2 ? 32 : want;
        CHECK(std::abs(r.p->strikes() - want2) <= 1, "Pulse %d: %d strikes in 4 s, want %d", pulse, r.p->strikes(), want2);
        CHECK(db(r.rms(0, n)) > -40.0 && r.peak() <= 1.0f, "Kick in silence: level %.1f dB, peak %.2f", db(r.rms(0, n)), (double)r.peak());
        if (pulse == 1) std::printf("  kick 50 %%, 1/8, transport playing: %d strikes in 4 s at 120 BPM, level in silence %+.1f dB\n",
                                    r.p->strikes(), db(r.rms(0, n)));
        gPlaying = false;
    }
    // Kick free-running when the transport is stopped
    {
        Rig r; r.p->set(kBBend, 1.0f); r.p->set(kBKick, 50.0f); r.p->set(kBPulse, 0.0f);
        r.run(n, silence);
        CHECK(std::abs(r.p->strikes() - 8) <= 1, "stopped transport: %d strikes in 4 s, want 8", r.p->strikes());
    }
    // Howl sustains by itself after the input stops (re-amp feedback), but stays bounded
    {
        Rig r; r.p->set(kBBend, 1.0f); r.p->set(kBHowl, 70.0f); r.p->set(kMix, 60.0f);
        r.run(44100 * 6, [](int t, int c) { return t < 44100 ? material(t, c) : 0.0f; });
        const double late = db(r.rms(44100 * 5, 44100 * 6));
        CHECK(late > -40.0 && r.peak() <= 1.0f, "Howl 70 %%: level 4 s after the input stopped %.1f dB, peak %.2f", late, (double)r.peak());
        std::printf("  howl 70 %%: still %+.1f dB 4 s after the input stopped (self-sustaining), peak %.2f\n", late, (double)r.peak());
    }
    // Scrape on the off-beats: 4 s at 120 BPM, playing, one stroke per step (8 at 1/4, 32 at 1/16); it plays in
    // silence, stays bounded, and a stroke cut short by Bend off leaves the plain reverb (no stuck excitation)
    for (int pulse = 0; pulse < 3; pulse += 2)
    {
        gPlaying = true;
        Rig r; r.p->set(kBBend, 1.0f); r.p->set(kBScrape, 100.0f); r.p->set(kBPulse, (float)pulse); r.p->set(kMix, 60.0f);
        r.run(n, silence);
        const int want = pulse == 0 ? 8 : 32;
        CHECK(std::abs(r.p->scrapes() - want) <= 1, "Pulse %d: %d scrapes in 4 s, want %d", pulse, r.p->scrapes(), want);
        CHECK(db(r.rms(0, n)) > -40.0 && r.finite() && r.peak() <= 1.0f, "Scrape in silence: level %.1f dB, peak %.2f",
              db(r.rms(0, n)), (double)r.peak());
        std::printf("  scrape 100 %%, %s, transport playing: %d strokes in 4 s at 120 BPM, level in silence %+.1f dB, peak %.2f\n",
                    pulse == 0 ? "1/4" : "1/16", r.p->scrapes(), db(r.rms(0, n)), (double)r.peak());
        gPlaying = false;
    }
    {
        Rig r; r.p->set(kBBend, 1.0f); r.p->set(kBScrape, 100.0f); r.p->set(kBPulse, 0.0f); r.p->set(kMix, 100.0f);
        r.p->set(kDecay, 0.0f);
        r.run(44100 * 3 / 4, silence);          // mid-way through the first stroke (120 BPM: steps at 0.5 s, stroke from 0.75 s)
        r.p->set(kBBend, 0.0f);
        r.run(44100 * 3, silence);
        const double late = db(r.rms(44100 * 5 / 2, 44100 * 3));
        CHECK(late < -90.0 && r.finite(), "Bend off mid-scrape: still %.1f dB 2 s later", late);
    }
}

// ---------------------------------------------------------------------------------------------
static void testSafety()
{
    int runs = 0;
    std::mt19937 rng(99);
    const double rates[] = { 44100.0, 48000.0, 96000.0 };
    const int blocks[] = { 32, 77, 128, 512 };
    for (int t = 0; t < springz::kNumTankTypes; ++t)
        for (int bright = 0; bright < 2; ++bright)
        {
            const double fs = rates[(t + bright) % 3];
            Rig r(fs, 0);
            r.p->set(kTank, (float)t); r.p->set(kBright, (float)bright);
            // the worst case we can think of: everything up, hold, howl, kick, finger, pull, rattle, scrape, no soft clip
            r.p->set(kInput, 24); r.p->set(kDrive, 100); r.p->set(kDecay, 100); r.p->set(kDensity, 100); r.p->set(kShake, 0);
            r.p->set(kCoupling, 100); r.p->set(kOutput, 12); r.p->set(kMix, 100); r.p->set(kWidth, 150); r.p->set(kFltRes, 100);
            r.p->set(kFltBlend, 0); r.p->set(kFltMid, 1); r.p->set(kFltCut, 2000); r.p->set(kSoftClip, 0);
            r.p->set(kM1Src, 1); r.p->set(kM1Tgt, 7); r.p->set(kM1Amt, 100); r.p->set(kLfoTime, 3); r.p->set(kLfoWave, 4);
            r.p->set(kM2Src, 2); r.p->set(kM2Tgt, 9); r.p->set(kM2Amt, -100);
            r.p->set(kBBend, 1); r.p->set(kBKick, 100); r.p->set(kBRattle, 100); r.p->set(kBFinger, 100); r.p->set(kBPull, 100);
            r.p->set(kBHowl, 100); r.p->set(kBScrape, 100); r.p->set(kBPulse, 2);
            r.run((int)fs * 2, [&](int i, int c) { return material(i, c, fs) * 3.0f; }, blocks[(t + bright) % 4]);
            CHECK(r.finite() && r.peak() <= 64.0f, "tank %d bright %d at %.0f Hz: finite %d peak %.1f", t, bright, fs, r.finite(), (double)r.peak());
            r.p->set(kHold, 1);
            r.run((int)fs * 2, [&](int i, int c) { return material(i, c, fs); }, blocks[(t + bright + 1) % 4]);
            CHECK(r.finite() && r.peak() <= 64.0f, "tank %d hold: finite %d peak %.1f", t, r.finite(), (double)r.peak());
            r.p->set(kSoftClip, 1);
            r.run((int)fs, [&](int i, int c) { return material(i, c, fs); }, 128);
            CHECK(r.finite() && r.peak() <= 1.0f, "tank %d soft clip: peak %.3f", t, (double)r.peak());
            ++runs;
        }
    // random parameters (including NaN / inf written straight into the parameter store) and hostile input
    {
        Rig r;
        const float nasty[] = { std::nanf(""), INFINITY, -INFINITY, 1e30f, -1e30f, 2.0f, -1.0f };
        for (int round = 0; round < 60; ++round)
        {
            for (int k = 0; k < kNumParams; ++k)
            {
                const unsigned pick = rng() % 20;
                r.p->setNormalised(k, (float)(rng() % 1001) / 1000.0f);
                if (pick == 0) r.p->setNormalised(k, nasty[rng() % 7]);   // what a host can send (NaN passes the clamp)
            }
            r.run(4096, [&](int i, int c) {
                const unsigned h = (unsigned)(i * 31 + c + round * 7);
                if (h % 1999 == 0) return std::nanf("");
                if (h % 2003 == 0) return (float)INFINITY;
                if (h % 2011 == 0) return 1e20f;
                return material(i, c);
            }, 32 + (int)(rng() % 480));
            CHECK(r.finite() && r.peak() <= 64.0f, "random round %d: finite %d peak %.1f", round, r.finite(), (double)r.peak());
        }
        ++runs;
    }
    std::printf("  safety: %d extreme / hostile runs (all tanks, Bright, 44.1/48/96 kHz, NaN params and input): finite and bounded\n", runs);
}

// ---------------------------------------------------------------------------------------------
static void testHeal()
{
    Rig r; r.p->set(kMix, 60.0f);
    r.run(44100, [](int t, int c) { return material(t, c); });
    r.p->debugPoison();
    r.run(44100, [](int t, int c) { return material(t + 44100, c); });
    CHECK(r.finite(), "non-finite output after poisoning");
    CHECK(r.p->healCount() >= 1, "poison not detected");
    // the wet is back: compare the second half of this second with a clean instance (not identical: different history)
    Rig clean; clean.p->set(kMix, 60.0f);
    clean.run(44100 * 2, [](int t, int c) { return material(t, c); });
    const double a = r.rms(22050, 44100), b = clean.rms(44100 + 22050, 88200);
    CHECK(std::fabs(db(a) - db(b)) < 3.0, "after healing the level is %.1f dB, clean %.1f dB", db(a), db(b));
    std::printf("  heal: poisoned tank memory found %d time(s), output stayed finite, level back within %.1f dB\n",
                r.p->healCount(), std::fabs(db(a) - db(b)));
}

// ---------------------------------------------------------------------------------------------
static void testSwitching()
{
    Rig r; r.p->set(kMix, 100.0f); r.p->set(kDecay, 60.0f);
    int worstGap = 0;
    for (int k = 0; k < 16; ++k)
    {
        r.p->set(kTank, (float)(k % springz::kNumTankTypes)); r.p->set(kBright, (float)((k / 3) % 2));
        r.run(22050, [&](int t, int c) { return 0.3f * std::sin(0.05f * (float)(t + c)) * (t % 2205 < 300 ? 1.0f : 0.0f); });
        CHECK(r.finite(), "switch %d: non-finite", k);
        // the wet must come back: find the first 32-sample window after the start that carries signal
        int first = -1;
        for (int i = 0; i + 32 <= 22050; i += 32) { if (r.rms(i, i + 32) > 1e-4) { first = i; break; } }
        CHECK(first >= 0 && first < 4410, "switch %d: the wet came back after %d samples", k, first);
        worstGap = std::max(worstGap, first);
    }
    std::printf("  switching: 16 tank/Bright switches mid-stream, the wet always back within %.1f ms\n", worstGap / 44.1);
    // sample-rate changes mid-stream (prepare + resume): fine at every rate
    for (double fs : { 48000.0, 96000.0, 44100.0, 32000.0 })
    {
        r.p->internalSetSampleRate(fs); r.p->internalResume(); r.fs = fs;
        r.run((int)fs, [&](int t, int c) { return material(t, c, fs); });
        CHECK(r.finite() && r.rms((int)fs / 2, (int)fs) > 1e-3, "rate %.0f: finite %d level %.1f dB", fs, r.finite(), db(r.rms((int)fs / 2, (int)fs)));
    }
}

// ---------------------------------------------------------------------------------------------
static void testTail()
{
    Rig r; r.p->set(kMix, 100.0f); r.p->set(kDecay, 100.0f); r.p->set(kSoftClip, 0.0f);
    const int tail = r.p->info().tailSamples;
    r.run(tail + 44100, [](int t, int c) { return t < 2205 ? material(t, c) : 0.0f; });
    double peakWin = 0;
    for (int i = 0; i + 4410 <= 44100 * 2; i += 4410) peakWin = std::max(peakWin, r.rms(i, i + 4410));
    const double end = r.rms(tail - 22050, tail);
    CHECK(db(end) - db(peakWin) < -60.0, "Decay 100 %%: %.1f dB at tailSamples", db(end) - db(peakWin));
    std::printf("  tail: Decay 100 %% (T60 17.5 s) is %.1f dB down at tailSamples (%.1f s)\n", db(end) - db(peakWin), tail / 44100.0);
}

// ---------------------------------------------------------------------------------------------
static void testCpu()
{
    const struct { int prog; bool bendAll; } cases[] = { { 0, false }, { 6, false }, { 17, false }, { -1, true } };
    for (const auto& c : cases)
    {
        Springz probe;
        int prog = c.prog;
        if (prog < 0) for (int i = 0; i < probe.numPrograms(); ++i) if (std::string(probe.programName(i)) == "Bent: Junkyard") prog = i;
        Rig r(44100.0, prog < 0 ? 0 : prog);
        const int n = 44100 * 10;
        const auto t0 = std::chrono::steady_clock::now();
        r.run(n, [](int t, int ch) { return material(t, ch); }, 128);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("  cpu: %-18s %5.1fx realtime on this computer (%.2f %% of one core)\n", probe.programName(prog < 0 ? 0 : prog),
                    10.0 / sec, 100.0 * sec / 10.0);
    }
}

int main()
{
    testIdentity();
    testBendOffBitIdentical();
    testBends();
    testSafety();
    testHeal();
    testSwitching();
    testTail();
    testCpu();
    if (fails) { std::printf("dsp_test: %d FAILED\n", fails); return 1; }
    std::printf("dsp_test: all passed\n");
    return 0;
}
