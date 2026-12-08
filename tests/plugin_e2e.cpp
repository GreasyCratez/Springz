// End-to-end check of the REAL Springz library, driven through the VST2 interface the way the MPC drives it.
// Adapted from MoodRing's tests/plugin_e2e.cpp.
//
//   * identity through the ABI: uid, 50 parameters, 46 programs, effGetTailSize is finite and real
//   * the plugin never calls the host except audioMasterGetTime (no audioMasterAutomate, no MIDI out) and starts
//     no threads of its own (thread count: /proc/self/task on Linux, the Mach task on macOS, skipped elsewhere)
//   * state chunk round trip, program switching, all programs finite
//   * stress: audio on one thread (block sizes 32..512 at random) while another thread suspends / resumes, changes
//     the sample rate and the block size, writes random parameters (also NaN and inf), switches programs and saves /
//     loads state: the overlaps the MPC host contract allows. Output must stay finite and bounded.
//   * optional: with the Spring Tank 1.1.0 library as a second argument, the 18 old programs must come out bit for
//     bit the same from Springz (Bend off): the stock spring sound is unchanged.
//
// Build (macOS, Apple clang, from the plugin folder; see docs/DESIGN.md for the sanitizer runs):
//   clang++ -std=c++17 -O1 -g -I<sdk>/framework tests/plugin_e2e.cpp -o build/plugin_e2e
//   build/plugin_e2e build/native/springz.dylib ["../Spring Tank/build/native/spring-tank.dylib"]
// Linux: add -ldl -lpthread.
#include "mpc_vst2_abi.h"
#include <dlfcn.h>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include <thread>
#include <vector>
#if defined(__APPLE__)
#include <mach/mach.h>
#elif defined(__linux__)
#include <dirent.h>
#endif

static const int kNumParams = 50, kOldParams = 42, kNumPrograms = 46;
enum { kOutput = 0, kMix = 1, kDecay = 2, kTank = 6, kBright = 8, kHold = 15, kSoftClip = 13,
       kBKick = 42, kBRattle, kBFinger, kBPull, kBHowl, kBScrape, kBPulse, kBBend };

static std::atomic<int> hostAutomate{ 0 }, hostMidiOut{ 0 }, hostOther{ 0 }, hostTime{ 0 };
static VstTimeInfo gTime;
static VstIntPtr host(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{
    if (op == audioMasterAutomate) ++hostAutomate;
    else if (op == audioMasterProcessEvents) ++hostMidiOut;
    else if (op == audioMasterGetTime) { ++hostTime; return (VstIntPtr)&gTime; }
    else if (op == audioMasterVersion) return 2400;
    else ++hostOther;
    return 0;
}

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

// Number of threads in this process, or -1 where we cannot tell.
static int threadCount()
{
#if defined(__APPLE__)
    thread_act_array_t list = nullptr;
    mach_msg_type_number_t n = 0;
    if (task_threads(mach_task_self(), &list, &n) != KERN_SUCCESS) return -1;
    for (mach_msg_type_number_t i = 0; i < n; ++i) mach_port_deallocate(mach_task_self(), list[i]);
    vm_deallocate(mach_task_self(), (vm_address_t)list, sizeof(thread_t) * n);
    return (int)n;
#elif defined(__linux__)
    int n = 0;
    if (DIR* d = opendir("/proc/self/task")) { while (dirent* e = readdir(d)) if (e->d_name[0] != '.') ++n; closedir(d); }
    return n;
#else
    return -1;
#endif
}

struct Inst
{
    AEffect* e = nullptr;
    std::vector<float> L = std::vector<float>(512), R = std::vector<float>(512);
    long long t = 0;
    explicit Inst(void* h, float rate = 44100.0f, int blockSize = 128)
    {
        e = ((AEffect * (*)(audioMasterCallback)) dlsym(h, "VSTPluginMain"))(host);
        e->dispatcher(e, effOpen, 0, 0, nullptr, 0);
        e->dispatcher(e, effSetSampleRate, 0, 0, nullptr, rate);
        e->dispatcher(e, effSetBlockSize, 0, blockSize, nullptr, 0);
        e->dispatcher(e, effMainsChanged, 0, 1, nullptr, 0);
        e->dispatcher(e, effStartProcess, 0, 0, nullptr, 0);
    }
    ~Inst()
    {
        e->dispatcher(e, effStopProcess, 0, 0, nullptr, 0);
        e->dispatcher(e, effMainsChanged, 0, 0, nullptr, 0);
        e->dispatcher(e, effClose, 0, 0, nullptr, 0);
    }
    // one block of a plucked test signal; returns false on a non-finite or absurd sample
    bool block(int n = 128, std::vector<float>* capture = nullptr)
    {
        for (int i = 0; i < n; ++i, ++t)
        {
            const float env = std::exp(-(float)(t % 22050) * 0.0004f);
            L[(size_t)i] = 0.3f * env * std::sin(0.031f * (float)t);
            R[(size_t)i] = 0.3f * env * std::sin(0.029f * (float)t);
        }
        float* io[2] = { L.data(), R.data() };
        e->processReplacing(e, io, io, n);
        bool ok = true;
        for (int i = 0; i < n; ++i) ok = ok && std::isfinite(L[(size_t)i]) && std::isfinite(R[(size_t)i]) && std::fabs(L[(size_t)i]) <= 64.0f && std::fabs(R[(size_t)i]) <= 64.0f;
        if (capture) { capture->insert(capture->end(), L.begin(), L.begin() + n); capture->insert(capture->end(), R.begin(), R.begin() + n); }
        return ok;
    }
    bool blocks(int count) { bool ok = true; for (int b = 0; b < count; ++b) ok = block() && ok; return ok; }
    void set(int i, float norm) { e->setParameter(e, i, norm); }
    float get(int i) { return e->getParameter(e, i); }
    void program(int p) { e->dispatcher(e, effSetProgram, 0, p, nullptr, 0); }
    std::string programName()
    {
        char buf[256] = {};
        e->dispatcher(e, effGetProgramName, 0, 0, buf, 0);
        return buf;
    }
    std::vector<char> chunk()
    {
        void* data = nullptr;
        const VstIntPtr n = e->dispatcher(e, effGetChunk, 0, 0, &data, 0);
        return n > 0 && data ? std::vector<char>((char*)data, (char*)data + n) : std::vector<char>();
    }
    bool load(std::vector<char>& c) { return !c.empty() && e->dispatcher(e, effSetChunk, 0, (VstIntPtr)c.size(), c.data(), 0) == 1; }
};

int main(int argc, char** argv)
{
    if (argc < 2) { std::printf("usage: plugin_e2e <springz.dylib|.so> [spring-tank 1.1.0 library]\n"); return 2; }
    void* h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!h) { std::printf("dlopen: %s\n", dlerror()); return 2; }
    std::memset(&gTime, 0, sizeof gTime);
    gTime.sampleRate = 44100.0; gTime.tempo = 120.0; gTime.flags = kVstTempoValid;

    const int threadsBefore = threadCount();
    {
        Inst a(h);
        CHECK(a.e->uniqueID == (('G' << 24) | ('c' << 16) | ('S' << 8) | 't'), "uid %08x", (unsigned)a.e->uniqueID);
        CHECK(a.e->numParams == kNumParams, "numParams %d", a.e->numParams);
        CHECK(a.e->numPrograms == kNumPrograms, "numPrograms %d", a.e->numPrograms);
        const VstIntPtr tail = a.e->dispatcher(a.e, effGetTailSize, 0, 0, nullptr, 0);
        CHECK(tail > 44100 && tail < 44100 * 60, "tail size %ld", (long)tail);
        const int threadsNow = threadCount();
        CHECK(threadsBefore < 0 || threadsNow == threadsBefore, "the plugin started %d thread(s)", threadsNow - threadsBefore);
        CHECK(a.e->dispatcher(a.e, effCanDo, 0, 0, (void*)"receiveVstMidiEvent", 0) != 1, "asks for MIDI");
        CHECK(a.blocks(40), "non-finite output");

        // every program, Bend on and off: finite, bounded
        bool finite = true;
        for (int p = 0; p < kNumPrograms; ++p) { a.program(p); finite = a.blocks(60) && finite; }
        CHECK(finite, "non-finite output across the programs");

        // state round trip: a fresh instance restores every parameter
        a.program(38); a.set(kMix, 0.77f); a.set(kBHowl, 0.33f); a.blocks(4);
        std::vector<char> saved = a.chunk();
        {
            Inst b(h);
            CHECK(b.load(saved), "chunk not accepted");
            b.blocks(4);
            bool same = true;
            for (int i = 0; i < kNumParams; ++i) same = same && std::fabs(a.get(i) - b.get(i)) < 1e-6f;
            CHECK(same, "state round trip lost a parameter");
        }
        // an old 1.1.0 chunk (42 parameters) loads: the appended ones keep their defaults (Bend off)
        {
            std::vector<char> c = a.chunk();
            // rebuild the chunk with the first 42 entries only
            size_t pos = 12;
            for (int i = 0; i < kOldParams; ++i) { pos += 1 + (unsigned char)c[pos]; pos += 8; }
            size_t end = pos;
            for (int i = kOldParams; i < kNumParams; ++i) { end += 1 + (unsigned char)c[end]; end += 8; }
            std::vector<char> old(c.begin(), c.begin() + (long)pos);
            const uint32_t n42 = kOldParams; std::memcpy(old.data() + 8, &n42, 4);
            old.insert(old.end(), c.begin() + (long)end, c.end());
            // the MPC loads a project into a fresh instance: the appended parameters keep their defaults (Bend off)
            Inst f(h);
            CHECK(f.load(old), "1.1.0-style chunk not accepted");
            CHECK(f.blocks(4), "non-finite after loading a 1.1.0-style chunk");
            CHECK(std::fabs(f.get(kMix) - a.get(kMix)) < 1e-6f, "old chunk: Mix not restored");
            CHECK(f.get(kBBend) < 0.5f && f.get(kBKick) == 0.0f, "old chunk: Bend %.2f Kick %.2f", f.get(kBBend), f.get(kBKick));
        }
    }

    // --- stress: the overlaps the MPC allows (UI thread vs audio thread) ---
    {
        Inst a(h);
        a.program(43);   // Bent: Junkyard: every bend path is live
        std::atomic<bool> stop{ false }, bad{ false };
        std::atomic<long> audioBlocks{ 0 };
        std::thread audio([&] {
            std::mt19937 r(3);
            while (!stop.load()) { if (!a.block(32 + (int)(r() % 481))) bad.store(true); ++audioBlocks; }
        });
        std::mt19937 rng(7);
        std::vector<char> c = a.chunk();
        auto t0 = std::chrono::steady_clock::now();
        int ops = 0;
        const float rates[] = { 44100.0f, 48000.0f, 96000.0f, 32000.0f };
        while (std::chrono::steady_clock::now() - t0 < std::chrono::seconds(6))
        {
            const int op = (int)(rng() % 9);
            if (op == 0) { a.e->dispatcher(a.e, effMainsChanged, 0, 0, nullptr, 0); a.e->dispatcher(a.e, effMainsChanged, 0, 1, nullptr, 0); }
            else if (op == 1) a.e->dispatcher(a.e, effSetSampleRate, 0, 0, nullptr, rates[rng() % 4]);
            else if (op == 2) a.e->dispatcher(a.e, effSetBlockSize, 0, 32 + (int)(rng() % 481), nullptr, 0);
            else if (op == 3) c = a.chunk();
            else if (op == 4) a.load(c);
            else if (op == 5) a.program((int)(rng() % kNumPrograms));
            else if (op == 6) a.set((int)(rng() % kNumParams), (rng() % 50) ? (float)(rng() % 1000) / 999.0f : std::nanf(""));
            else if (op == 7) a.set(kBBend, (float)(rng() % 2));
            else { char buf[64]; a.e->dispatcher(a.e, effGetParamDisplay, (int)(rng() % kNumParams), 0, buf, 0); }
            ++ops;
            if (ops % 64 == 0) std::this_thread::sleep_for(std::chrono::microseconds(200));
        }
        stop.store(true);
        audio.join();
        CHECK(!bad.load(), "non-finite or absurd output under the stress test");
        CHECK(audioBlocks.load() > 1000, "audio thread ran only %ld blocks", audioBlocks.load());
        std::printf("  stress: %d UI-thread operations against %ld audio blocks (32..512 frames), output finite and bounded\n",
                    ops, audioBlocks.load());
    }

    // --- optional: the old programs sound exactly as in Spring Tank 1.1.0 ---
    if (argc >= 3)
    {
        void* ho = dlopen(argv[2], RTLD_NOW | RTLD_LOCAL);
        if (!ho) { std::printf("  legacy: cannot open %s (%s), skipped\n", argv[2], dlerror()); }
        else
        {
            int identical = 0;
            for (int p = 0; p < 18; ++p)
            {
                Inst o(ho), n(h);
                o.program(p); n.program(p);
                std::vector<float> co, cn;
                for (int b = 0; b < 400; ++b) { o.block(128, &co); n.block(128, &cn); }   // 1.16 s
                const bool same = co.size() == cn.size() && std::memcmp(co.data(), cn.data(), co.size() * sizeof(float)) == 0;
                double d = 0; for (size_t i = 0; i < co.size() && i < cn.size(); ++i) d = std::fmax(d, std::fabs((double)co[i] - cn[i]));
                CHECK(same, "program %d (%s): differs from Spring Tank 1.1.0 (max diff %.3g)", p, n.programName().c_str(), d);
                if (same) ++identical;
            }
            std::printf("  legacy: %d of 18 Spring Tank programs bit-identical to 1.1.0 (Bend off)\n", identical);
        }
    }

    CHECK(hostAutomate.load() == 0, "the plugin called audioMasterAutomate %d times", hostAutomate.load());
    CHECK(hostMidiOut.load() == 0, "the plugin sent MIDI %d times", hostMidiOut.load());
    CHECK(hostOther.load() == 0, "the plugin made %d other host calls", hostOther.load());
    std::printf("  host calls: audioMasterGetTime %d (the framework's transport read), anything else %d\n",
                hostTime.load(), hostAutomate.load() + hostMidiOut.load() + hostOther.load());
    if (fails) { std::printf("plugin_e2e: %d FAILED\n", fails); return 1; }
    std::printf("plugin_e2e: all passed (identity, no host calls but GetTime, no threads, state, programs, stress)\n");
    return 0;
}
