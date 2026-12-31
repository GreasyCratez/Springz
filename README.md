# Springz

A physically modelled spring reverb for Akai MPC standalone hardware, by GreasyCratez. Formerly **Spring Tank**.

Springz simulates real spring tanks instead of playing back recordings of them: dwell, decay, tone and mix like the
classic standalone reverb units and amp reverbs it is modelled on, eight tanks, a shake control that crashes the
springs, a filter, an LFO, an envelope and a mod matrix. On top of that sits a **BENT** page of physical spring
abuse: a solenoid kicking the pan in time with the MPC, a loose spring, a finger on the springs, stretched springs,
re-amped feedback and a screwdriver scraped along the coils.

![The PEDAL page](docs/screenshots/springz.png)

## Install

1. **Remove the old version first.** If your MPC has a `GreasyCratez - VST - Spring Tank` folder in a
   `VST2 Plugins` folder, delete it. Springz is the same plugin under a new name (same id), and the two must not be
   installed side by side. Projects that used Spring Tank open with Springz and sound the same.
2. Copy the folder `GreasyCratez - VST - Springz` (inside the release zip, or `build/` after a build) into a folder
   named exactly `VST2 Plugins` at the top of a USB stick, an SD card or the MPC's internal drive.
3. The MPC needs **MPC OS 3.10.1 or later**.
4. On the MPC: **Preferences → Enhancements (Beta)** → turn on **Enable Enhancements** and **External Plugin
   Support**.
5. Add it as an insert effect on a track, program or the master: **External Plugins → Springz**.

**MPC Sample:** Springz also runs there as a Knob FX (firmware v1.4.0 or later; **MIDI Config → Dev Enhancements
(Beta)**, then **Custom Plug-In Support**). Copy the folder to `VST2 Plugins` on the microSD card in SD Card Access
mode, and delete the old `GreasyCratez - VST - Spring Tank` folder there too. The MPC Sample has no screen for
plugins, so it gets six knobs:

| | Knob 1 | Knob 2 | Knob 3 |
|---|---|---|---|
| normal | Decay | Tension | Mix |
| SHIFT | Dwell | Shake (turn it fast to twang) | Tank |

The BENT page needs a screen, so it is not available on the MPC Sample (Bend stays off, the stock reverb).

## The pages

Four function keys. Since 1.5.0 the PEDAL page is a 3D pedal standing on a butcher-block desk: the 1.3.0 ivory face,
path-traced, with a control deck beside it. **Every Q-Link bank is one vertical column, read top to bottom**, on the
deck's four cards. Touch any control in a card and the Q-Links take that column.

| Key | What is on it | Q-Link columns (top to bottom) |
|---|---|---|
| **PEDAL** | The pedal (nine knobs, BRIGHT and HOLD footswitches with their lamps, all live) and the dark chocolate deck: the same controls with their values, INPUT, DUCK, WIDTH, OUTPUT, SOFT CLIP, a window that draws the chosen tank's springs and short notes. | Dwell · Tone · Shake · Bright / Mix · Decay · Tank / Tension · Drip · Coupling · Hold / Input · Duck · Width · Output |
| **HIDDEN** | FILTER: Cutoff, Resonance, Blend, Stereo, PRE/POST, NOTCH/BP. LFO: Time, Rate, Wave and a wave picker. ENVELOPE: Attack, Release, Threshold, mode EF/AD/AR/CYC, follows IN/OUT. | Cutoff · Resonance · Blend · Stereo / Time · Rate · Wave / Attack · Release · Threshold |
| **MATRIX** | Three mod slots and AMP, one column each: a source toggle (OFF / LFO / ENV), Depth, Target (AMP: an INPUT/OUTPUT toggle). | Source · Depth · Target, four times |
| **BENT** | The circuit-bent board: Kick, Rattle, Finger, Pull, Howl, Scrape, Pulse and the BEND toggle (still in rows, like the older family BENT boards). | Kick · Rattle · Finger · Pull / Howl · Scrape · Pulse · Bend |

In Program mode the Q-Links play the PEDAL columns (15 controls). Double-tap a knob for the MPC's large knob overlay
(the TARGET knobs list all 16 targets there). Keys, toggles and footswitches are touch controls, and every one of
them is a plugin parameter (automatable, MIDI-mappable). The 1.2.0 amp-panel skin is kept in
`tools/legacy/make_skin_amp_1.2.0.py`, with its renders in `docs/legacy-skin-1.2.0/`.

Playing tips:
- **Shake is a performance knob.** Its position does nothing; moving it rattles the tank. Flick it for a twang,
  wiggle it for a crash, or let the envelope or LFO do it (Transient Twang, Crash Every Beat).
- **Coupling** at 0 % gives separate echoes for dub; near 100 % they melt into a wash.
- **Kick and Scrape** share the Pulse: the kick lands on the step, the scrape on the off-beat between, so the two
  together are a dub rhythm on their own. Scrapes go up and down in turn.
- **Hold** freezes whatever is in the springs. **Howl** sustains itself and **Kick** keeps striking while the
  transport is stopped (at the MPC's tempo): turn Bend off to stop them.

Offline renders of every page: `docs/skin-preview/`.

## Parameters

Parameters 0 to 41 are Spring Tank's, in the same order with the same ids. Two were renamed on screen: Drive is
now **Dwell** and Density is now **Drip**. Parameters 42 to 49 are new in 1.2.0.

| # | Name | Range | What it does |
|---|---|---|---|
| 0 | Output | -24..+12 dB | Final level (the MPC nudges parameter 0 on load; harmless here). |
| 1 | Mix | 0..100 % | Dry/wet with a gentle S-curve. |
| 2 | Decay | 0.35..17.5 s | Spring damping, shown as reverb time. Highs die first, as on real tanks. |
| 3 | Tension | -100..+100 % | Slack and long to tight and short. -33 % gives the classic 33 / 37 / 41 ms tanks. |
| 4 | Drip | 0..100 % | Dispersion: the upward chirp of every echo, echo smear and joint reflections. |
| 5 | Shake | 0..100 % | The tank's position: moving it excites the springs. |
| 6 | Tank Type | Classic / Dense / Open / Duo / Micro / Single / Echo / Tower | See below. |
| 7 | Coupling | 0..100 % | The springs exchange energy through the shared mount. |
| 8 | Bright | Off / On | Runs the tank at twice the rate: sparkle above 5 kHz, about twice the tank's CPU. |
| 9 | Input | -24..+24 dB | Level into the dwell stage (the circuit is level-sensitive). |
| 10 | Dwell | 0..100 % | How hard the springs are driven: two soft-clip stages before the tank (wet path only). |
| 11 | Tone | -100..+100 | Tilt between the two dwell stages: negative is dark, positive is thin and bright. |
| 12 | Width | 0..150 % | 0 mono, 100 springs spread across the stereo field, above 100 extra M/S widening. |
| 13 | Soft Clip | Off / On | Rounds off output peaks. |
| 14 | Duck | 0..100 % | The wet drops while the input is loud, so beats stay clear. |
| 15 | Hold | Off / On | Freezes the springs. |
| 16 | Flt Route | Pre / Post | 12 dB/oct multimode filter before or after the tank. |
| 17 | Flt Blend | LP..Mid..HP | Low-pass through notch or band-pass to high-pass. |
| 18 | Flt Mid | Notch / BP | What the middle of Blend is. |
| 19 | Cutoff | 30 Hz..20 kHz | Filter frequency (fully open with LP = filter off). |
| 20 | Resonance | 0..100 % | Filter Q. |
| 21 | Flt Stereo | ±24 st | Offset between the left and right cutoff. |
| 22-24 | AM Source / Target / Depth | Off/LFO/Env, Input/Output, ±100 % | Amplitude modulation of the tank's input or output. |
| 25 | LFO Time | 0.1 s, 1 s, 10 s, 1/32 .. 4/1 | Time base: free, or synced to the MPC's tempo (phase-locked while it plays). |
| 26 | LFO Rate | x0.25..x4 | Speed relative to the time base. |
| 27 | LFO Wave | 8 shapes | Sine, Triangle, Saw Up, Saw Down, Square Hi-Lo, Square Lo-Hi, Rand Hold, Rand Glide. |
| 28 | Env Source | In / Out | The envelope follows the input or the plugin's own output. |
| 29 | Env Mode | EF / AD / AR / CYC | Follower, attack-decay, attack-release, cycling. |
| 30-32 | Threshold / Attack / Release | -60..0 dB, 0.5 ms..2 s, 5 ms..5 s | Envelope settings (Threshold is unused in EF). |
| 33-41 | M1-M3 Source / Target / Depth | Off/LFO/Env, 16 targets, ±100 % | Three modulation slots. Targets: Input, Dwell, Tone, Cutoff, Resonance, Blend, Stereo, Shake, Decay, Tension, Drip, Coupling, Width, Mix, LFO Rate, AM Depth. |
| 42 | Kick | 0..100 % | BENT: a solenoid hits the pan on every Pulse step (a dub crash in time); above 55 % it bounces for a second hit. |
| 43 | Rattle | 0..100 % | BENT: a loose spring slaps the chassis on loud passages: clank and buzz. |
| 44 | Finger | 0..100 % | BENT: a finger on the springs: choked, muffled, detuned, wobbling. |
| 45 | Pull | 0..100 % | BENT: hands stretching the springs: the tail bends in pitch and boings. |
| 46 | Howl | 0..100 % | BENT: the output re-amped into the input: ring, then a steady roar that sustains itself. |
| 47 | Scrape | 0..100 % | BENT: a screwdriver dragged along the coils on the off-beat of every Pulse step: the spring "zap", up and down strokes in turn. Higher = harder and longer strokes. (Trem until 1.4.0.) |
| 48 | Pulse | 1/4, 1/8, 1/16 | BENT: the step for Kick and Scrape, locked to the MPC's song position while it plays. |
| 49 | Bend | Off / On | BENT master switch. Off = the stock reverb, bit for bit. Default Off. |

### Tank types

| Type | Springs | Character |
|---|---|---|
| Classic | 2 split springs (33 / 41 ms) | The big two-spring tank of organs and large amps: splashy, audible echoes, the classic sound. |
| Dense | 3 single springs (33 / 37 / 41 ms) | Short tank: dense, mid-centred, less boing. |
| Open | 3 split springs (35.5 / 40 / 44.5 ms) | Long tank: open, more echoes, well behaved. |
| Duo | 2 × Classic | Two tanks side by side, true stereo. |
| Micro | 2 single springs (21 / 25.5 ms) | The tiny tank of small combos and pedals: short, bouncy, bright. |
| Single | 1 long spring (48 ms) | One spring on its own: sparse echoes, the purest boing and drip. Mono. |
| Echo | 2 split springs (26 / 30.5 ms) | The short springs inside tape-echo units: narrow, gritty, made for dub. |
| Tower | 4 split springs (52-71 ms) | A studio tower unit: two pairs of very long springs, lush and wide, true stereo. |

Classic, Dense and Open were called Type 4, Type 8 and Type 9 until 1.4.0 (the generic tank type numbers). Only
the names changed; projects load the same tank.

## Programs

| # | Name | What it is |
|---|---|---|
| 0 | Init Tank | The defaults: Classic tank, 35 % mix. |
| 1 | Combo Classic | A classic combo-amp reverb (was "Twin Classic"). |
| 2 | Surf Drip | Slack, drippy, bright surf tank. |
| 3 | Dub Splash | Long, splashy, high-passed dub reverb. |
| 4 | Short Box | Short Dense tank (was "Marshall Box"). |
| 5 | Long Nine | Bright, wide Open tank. |
| 6 | Duo Wash | Two tanks, coupled into a wash. |
| 7 | Sloppy Wobble | Very slack springs with an LFO on Tension. |
| 8 | Tight Metal | Tight, metallic Open tank. |
| 9 | Transient Twang | The envelope shakes the tank on every hit. |
| 10 | Endless Coil | Decay at 100 %. |
| 11 | Wah Sweep | An LFO sweeps a resonant band-pass before the tank. |
| 12 | Ducked Beat | The wet ducks under the beat. |
| 13 | Stutter Shake | A 1/8 square LFO shakes the tank. |
| 14 | Micro Combo | The small combo tank. |
| 15 | Cartoon Boing | One slack spring. |
| 16 | Tape Echo Spring | The gritty Echo tank. |
| 17 | Studio Tower | The four-spring tower. |
| 18 | Amp Reverb 3 | Subtle amp reverb ("on 3"): an easy default on anything. |
| 19 | Drum Room Spring | Short Dense tank with duck and a high-pass: room on drums without mud. |
| 20 | Snare Splash | Drippy splash for snares and claps. |
| 21 | Vocal Spring | Open tank, low mix, ducked and high-passed: a vocal reverb that stays out of the way. |
| 22 | Keys Halo | Bright, wide Open tank for keys and pads. |
| 23 | Bass Safe | High-pass before the tank: springs on a bass or a full mix without boom. |
| 24 | Full Dwell Surf | Dwell near the top: the overdriven surf drip. |
| 25 | Lo-Fi Radio | Echo tank through a band-pass, mono. |
| 26 | Sample Glue | A touch of the Tower to glue samples together. |
| 27 | Tight Slap | Short, tight Micro: a slap rather than a tail. |
| 28 | Crash Every Beat | A square LFO at 1/4 shakes the tank: a spring crash on every beat. |
| 29 | Infinite Freeze | Tower with Hold on: whatever is in the springs rings forever. |
| 30 | Chirp Machine | One fully slack spring, Drip 100 %, the envelope tugs the tension: every hit chirps. |
| 31 | Rubber Room | Duo with a gliding random LFO on Tension and Drip. |
| 32 | Gated Drip | The envelope opens the output only while you play: a gated spring. |
| 33 | Backwards Bloom | The envelope pushes the wet down on hits, so it swells up after them. |
| 34 | Spring Siren | Micro through a resonant band-pass, a slow LFO on Tension and Cutoff. |
| 35 | Smear Cloud | Duo, Drip and Coupling at 100 %, a slow random LFO on Drip. |
| 36 | Step Tension | A random-hold LFO steps the tension at 1/16: stepped pitch tails. |
| 37 | Bent: Dub Kicker | Kick 60 % and some Rattle at 1/4: the tank kicked on every beat. |
| 38 | Bent: Loose Can | Echo tank with Rattle 85 %: clank and buzz. |
| 39 | Bent: Finger Choke | Open tank with a finger on the springs. |
| 40 | Bent: Seasick Pull | Tower, springs pulled around: bending tails. |
| 41 | Bent: Howl Round | Howl 65 %: a ringing feedback roar. |
| 42 | Bent: Surf Zap | Surf dwell, the AMP mod throbbing the wet at 1/8, a scrape on every off-beat (was "Bent: Surf Trem"). |
| 43 | Bent: Junkyard | Kick, Rattle, Pull, Howl and Finger together at 1/8. |
| 44 | Bent: Haunted Amp | Howl, an AMP-mod throb at 1/4 and a finger: an amp left on in an empty room. |
| 45 | Bent: Dub Zapper | Echo tank, high-passed: a kick on the beat and a long scrape on the off-beat, at 1/4. |

Demo clips (rendered from the shipping code by `tests/render.cpp`, 16-bit, about 11 s each) are in
`docs/demo-audio/`: Combo Classic, Bent: Surf Trem (1.3, before Trem became Scrape) and Bent: Howl Round on a synthesised guitar phrase, and Bent:
Dub Kicker and Bent: Junkyard on a synthesised drum loop.

## Changes

- 1.5.0 (2026-12-18): look only. The PEDAL page is now a 3D pedal on a wooden desk with its control deck beside it;
  HIDDEN and MATRIX lie on the same desk. Sound, parameters and Q-Links unchanged. Built and tested on the PC;
  tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-19.
- 1.4.1 (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
- 1.4.0 (2026-12-08): the first three tanks have names: **Classic**, **Dense** and **Open** (were Type 4 / 8 / 9;
  same tanks, same indices). BENT: **Scrape** (a screwdriver dragged along the coils on the off-beats, the spring
  "zap") replaces Trem in slot 47; the amp tremolo is still there as the MATRIX page's AMP mod, which the two
  programs that used Trem now use. "Bent: Surf Trem" is now "Bent: Surf Zap"; new program 45 "Bent: Dub Zapper".
  The board's lamp and photocell became a screwdriver on the springs. Built and tested on this PC (DSP tests,
  validator 0/0, host_sim 20/20, level check, Linux sanitizer checks) and on an MPC Key 61. First public release.
- 1.3.1 (2026-12-06): level-matched against bypass (trims only: Output -2 dB on Crash Every Beat, Rubber Room and Bent: Seasick Pull, -4 dB on Smear Cloud). Endless Coil and Infinite Freeze are exempt (self-oscillation, freeze gesture). Not installed.

## Verified and not verified

Verified (1.4.0, 2026-12-08):
- On an **MPC Key 61, MPC OS 3.10.1.12** (a 32-bit MPC): installed, loaded and played, with the release build (the
  files on the device are byte-identical to the release folder).
- On this PC: `tools/build_all.py` passes. DSP tests: Bend off is bit-identical for all 46 programs, every bend
  changes the sound at sane levels, and the safety, self-healing, tank-switching, tail and Scrape timing tests pass.
  The SDK validator reports 0 errors and 0 warnings; the host simulator passes 20 of 20 checks. Every program is
  within the family's level rule against bypass (Endless Coil and Infinite Freeze are exempt).
- On Linux (WSL): the end-to-end test of the real library passes under ASan + UBSan and under TSan. That covers the
  VST interface, a threaded stress run with a UI thread hammering the plugin during audio, state chunks, and all 18
  old programs bit-identical to Spring Tank 1.1.0. TSan finds no race in Springz code; it does report the SDK
  framework's own known races (see `docs/DESIGN.md`). The arm32 build calls no struct-passing libc functions.

Not verified:
- 64-bit MPCs (MPC Live II / One+ / Key 37 and newer) and the **MPC Sample** (Knob FX): built and checked by the
  catalog tools, not run on those devices.
- CPU on the MPC was not measured (see CPU below for the desktop figures).
- The Scrape bend was tuned with measurements and spectrograms on the computer.

## CPU

On this Mac (desktop CPU), from the DSP test: Init Tank 0.47 % of one core, Duo Wash 0.54 %, Studio Tower 0.76 %,
Bent: Junkyard (five bends on) 0.56 %. The host simulator measured 0.33 % per 128-frame block on average, 0.57 % at
worst. An MPC is much slower: expect roughly 10 to 40 times these figures (the SDK's rule of thumb). Single and
Micro are the lightest tanks. Duo and Tower with Bright cost the most.

## Build

From this folder, with a Python that has Pillow:

```
python tools/build_all.py          # DSP tests, native build, skin + previews, native + arm32 + arm64, validate, host_sim, dist/ zip
python tools/build_all.py test     # DSP tests only
python tools/check_sanitizers.py   # macOS / Linux: end-to-end + threaded stress under ASan/UBSan, then TSan
```

The project lives in `<sdk>/plugins/Springz`; set `MPC_SDK` to build it from anywhere else. The offline renderer:

```
c++ -std=c++17 -O2 -I <sdk>/framework -I src tests/render.cpp -o render
./render programs | ir <out.wav> <program> | file <in.wav> <out.wav> <program> | shake <out.wav> <program> | cpu <program>
```

Layout: `src/` (plugin and model), `tests/` (DSP tests, end-to-end test, renderer), `tools/` (build, skin, BENT
board, fonts), `docs/` (design notes, previews, screenshot, demo clips). `build/`, `dist/` and `skins/` are generated.

## Release

`python tools/release.py` checks `catalog/springz.json` and makes the OpenMPC release zips, SHA-256 sums and the catalog pull-request text in `release/springz/`; `tools/check_linux.sh` (Linux or WSL) adds the arm32 libc-import check and the sanitizer runs. The steps from version bump to catalog pull request are in [docs/RELEASING.md](docs/RELEASING.md). Catalog id: `springz`.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence and credits

MIT licence, Copyright (c) 2026 GreasyCratez (see `LICENSE`). All code is original. The model uses published
techniques: dispersive allpass chains in a waveguide (Abel, Berners, Costello and Smith, AES 2006; Välimäki, Parker
and Abel, JAES 2010). The full source list and a note on a related patent are in `docs/DESIGN.md`. The BENT board is
drawn by the GreasyCratez family's shared `bent_board.py`. Fonts: Barlow Semi Condensed, Sedgwick Ave and Sedgwick
Ave Display, all under the SIL Open Font License (`tools/fonts/`). Built with Akai's MPC Plugin SDK.
