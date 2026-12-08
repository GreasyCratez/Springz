#!/usr/bin/env python3
"""Springz: the crash-hardening checks under sanitizers (macOS with Apple clang, or Linux with clang / g++).

    python tools/check_sanitizers.py            ASan+UBSan run, then TSan run
    python tools/check_sanitizers.py asan       ASan+UBSan only
    python tools/check_sanitizers.py tsan       TSan only

Each run builds a sanitizer copy of the plugin library from src/Springz.cpp (plus the SDK framework it includes) and
tests/plugin_e2e.cpp with the same sanitizer, then runs the end-to-end and threaded stress test against it. The ASan
run also builds and runs tests/dsp_test.cpp with the sanitizers. Output goes to build/san/.

TSan: the SDK framework's own prepare / sample-rate / block-size bookkeeping (prepared_, sampleRate_, blockSize_,
numMidiIn_ in framework/mpc_plugin.h) is plain data written by the host's UI thread and read by the audio thread. Those
races belong to the SDK, not to Springz: a report counts as "framework" when the top frame of BOTH racing accesses is
in mpc_plugin.h. Any other report fails the run. The TSan run's whole output (its reports included) is written straight
to build/san/tsan-report.txt; nothing is ever merged from a glob.

Safety: every sanitizer-built program runs with a file-size cap (RLIMIT_FSIZE, LOG_CAP_BYTES) so a runaway report
stream cannot fill the disk, and no *_OPTIONS variable holds a path (the SDK may sit under a folder with spaces).
The script is for macOS and Linux; tools/build_all.py does not call it, so it never affects a Windows build.
"""
import os
import re
import shutil
import subprocess
import sys

try:
    import resource                     # POSIX only
except ImportError:                     # pragma: no cover (Windows)
    resource = None

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
SDK = os.path.abspath(os.environ.get("MPC_SDK") or os.path.join(PROJ, "..", ".."))
OUT = os.path.join(PROJ, "build", "san")
OLD = os.path.join(PROJ, "..", "Spring Tank", "build", "native", "spring-tank.dylib")
LOG_CAP_BYTES = 64 * 1024 * 1024        # the most any sanitizer run may write to one file


def capped():
    """preexec_fn for test runs: cap the size of any file the child writes (stdout redirected to a file included)."""
    resource.setrlimit(resource.RLIMIT_FSIZE, (LOG_CAP_BYTES, LOG_CAP_BYTES))


def cxx():
    for c in (os.environ.get("CXX"), "clang++", "g++"):
        if c and shutil.which(c):
            return c
    sys.exit("no clang++ or g++ found")


def run(cmd, env=None, log=None, cap=False):
    """Runs cmd. cap=True: with the file-size cap. log: the output goes straight to that file (also capped), and
    (returncode, text) comes back."""
    print("  $ " + " ".join(('"%s"' % a) if " " in a else a for a in cmd), flush=True)
    pre = capped if (cap or log) and resource is not None else None
    if log is None:
        return subprocess.call(cmd, env=env, preexec_fn=pre)
    with open(log, "w") as f:
        code = subprocess.call(cmd, env=env, stdout=f, stderr=subprocess.STDOUT, preexec_fn=pre)
    with open(log, errors="replace") as f:
        text = f.read(LOG_CAP_BYTES)
    return code, text


def build(kind):
    os.makedirs(OUT, exist_ok=True)
    san = ["-fsanitize=address,undefined", "-fno-sanitize-recover=undefined"] if kind == "asan" else ["-fsanitize=thread"]
    common = [cxx(), "-std=c++17", "-O1", "-g", "-fno-omit-frame-pointer", "-I" + os.path.join(SDK, "framework"),
              "-I" + os.path.join(PROJ, "src")] + san
    ext = ".dylib" if sys.platform == "darwin" else ".so"
    lib = os.path.join(OUT, "springz_%s%s" % (kind, ext))
    exe = os.path.join(OUT, "plugin_e2e_%s" % kind)
    extra = [] if sys.platform == "darwin" else ["-ldl", "-lpthread"]
    if run(common + ["-shared", "-fPIC", os.path.join(PROJ, "src", "Springz.cpp"), "-o", lib]) != 0:
        sys.exit("FAILED: %s library" % kind)
    if run(common + [os.path.join(PROJ, "tests", "plugin_e2e.cpp"), "-o", exe] + extra) != 0:
        sys.exit("FAILED: %s e2e" % kind)
    return lib, exe, common


def asan():
    print("== ASan + UBSan: end-to-end + threaded stress, DSP tests", flush=True)
    lib, exe, common = build("asan")
    env = dict(os.environ, ASAN_OPTIONS="abort_on_error=1:detect_stack_use_after_return=1",
               UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1")
    args = [exe, lib] + ([OLD] if os.path.isfile(OLD) else [])
    if run(args, env=env, cap=True) != 0:
        sys.exit("FAILED: plugin_e2e under ASan/UBSan")
    dsp = os.path.join(OUT, "dsp_test_asan")
    if run(common + [os.path.join(PROJ, "tests", "dsp_test.cpp"), "-o", dsp]) != 0:
        sys.exit("FAILED: dsp_test ASan build")
    if run([dsp], env=env, cap=True) != 0:
        sys.exit("FAILED: dsp_test under ASan/UBSan")


def tsan():
    print("== TSan: end-to-end + threaded stress", flush=True)
    lib, exe, _ = build("tsan")
    log = os.path.join(OUT, "tsan-report.txt")
    stale = os.path.join(OUT, "tsan.log")          # the name earlier runs used
    if os.path.isfile(stale):
        os.remove(stale)
    env = dict(os.environ, TSAN_OPTIONS="halt_on_error=0:report_signal_unsafe=0:second_deadlock_stack=1")
    code, text = run([exe, lib], env=env, log=log)
    reports = [r for r in text.split("==================") if "WARNING: ThreadSanitizer" in r]
    ours, framework, sites = [], [], set()
    for r in reports:
        # the top frame (#0) of each of the two racing accesses: the race is the SDK's when both are in mpc_plugin.h
        lines = re.findall(r"(?:[Ww]rite|[Rr]ead|[Aa]tomic \w+) of size \d+ at 0x[0-9a-f]+ by [^\n]*:\n\s+#0 ([^\n]+)", r)
        tops = []
        for line in lines:
            # drop every trailing " (...)" group: macOS ends a frame with " (lib:arch+offset)", Linux with
            # " (lib+offset) (BuildId: ...)"; the function's own "(args)" has no space before it, so it stays
            body = re.sub(r"(?:\s+\([^()]*\))+\s*$", "", line)
            func, _, where = body.rpartition(" ")               # "func(args) file:line"
            tops.append((func, where))
        if len(tops) >= 2 and all("mpc_plugin.h" in where for _, where in tops):
            framework.append(r)
            for func, where in tops:
                sites.add("%s (%s)" % (func.split("(")[0], os.path.basename(where)))
        else:
            ours.append(r)
    summary = [l for l in text.splitlines() if l.startswith("  stress") or l.startswith("plugin_e2e") or l.startswith("FAIL")]
    for l in summary:
        print("  " + l)
    print("  TSan reports: %d inside the SDK framework (known, not fixed here), %d involving Springz code" % (len(framework), len(ours)))
    for f in sorted(sites):
        print("    framework access: " + f)
    if ours:
        print(ours[0])
        sys.exit("FAILED: TSan found a race in Springz (full log: %s)" % log)
    if "plugin_e2e: all passed" not in text:
        sys.exit("FAILED: plugin_e2e under TSan (log: %s)" % log)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("all", "asan"):
        asan()
    if what in ("all", "tsan"):
        tsan()
    print("sanitizers: all passed")


if __name__ == "__main__":
    main()
