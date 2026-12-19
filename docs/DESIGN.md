# Springz design notes

Springz 1.2.0 is the rework of Spring Tank 1.1.0 (same uid `GcSt`, same 42 parameters in the same order, same 18
programs with the same numbers). This file covers the research behind it, how the model and the BENT page work, the
skin, the crash hardening, and the decisions made along the way. Numbers in brackets refer to the sources at the end.

## 1. Research summary

### How a spring reverb works

- A spring tank is a steel pan holding two to four long helical springs between two transducers. The input
  transducer is a small coil and magnet that twists the near end of each spring. The twist travels down the spring
  as a torsional wave, a second transducer at the far end turns it back into a voltage, and the rest reflects and
  travels back. Echoes keep arriving until the springs' losses use the energy up [1, 3, 6].
- Helical springs are strongly **dispersive**: low frequencies travel faster than high ones. Every echo therefore
  arrives as an upward "chirp" and is smeared further on every round trip. This is the "drip" of surf guitar, and
  the main thing a model must get right [1, 2, 3, 5].
- Real tanks bring more than the ideal spring. Wire springs are often joined from two halves with a small coupling
  in the middle (an early partial echo). Springs share the end plates, so energy leaks between them. Magnetic beads
  at the ends couple the spring's vibration polarisations. The 2025 physical model reproduces measured tanks across
  the hearing range only once helix angle, damping and bead coupling are included [3, 4, 5].
- The classic transit times are a few tens of milliseconds per spring (around 30 to 45 ms in long tanks). Decay
  times run from about 1.5 to over 3 s. Tank part numbers encode type (spring count and length), input and output
  impedance, decay time, connectors and mounting [8, 9].
- The circuit around the tank matters as much as the tank. The tank is driven with current through a
  low-impedance coil, normally from a hard-pushed driver stage; the output is tiny and needs a recovery amplifier.
  The driver's level control ("dwell") sets how hard the springs are pushed and how much the drive stage distorts.
  A mix control and a simple treble cut ("tone") finish a classic standalone unit [6, 7, 10].
- History, briefly: tanks were invented for electronic organs. Licensed designs went into guitar amps and, in 1961,
  into the first popular standalone tube spring reverb unit, with Dwell, Mix and Tone on a brown panel. That unit's
  layout (cabinet, panel of three knobs, grille cloth, a script logo) is what the Springz skin is modelled on [6, 7].

### What people do to springs (the experimental side)

- **Kicking the tank.** Dub and reggae engineers hit or dropped the tank, or knocked the amp, for a crash of thunder
  on a snare or at the end of a phrase. It became a signature of the style [11, 12, 13].
- **Surf drip.** Full dwell, high mix and a bright pickup make the chirp itself the sound [6, 7, 10].
- **Hands on the springs.** Touching, plucking, stretching and damping the springs of an open tank. Plucks give
  "boings", a finger chokes and detunes them, and stretching bends the pitch of the tail [14, 15].
- **Scraping the springs.** Dragging a pick, a coin or a screwdriver along a coil of an open tank. Every turn of
  wire the tool crosses is a small click, and the dispersive spring turns each click into a chirp, so a stroke is a
  rising or falling "zap" (the laser and ray-gun sound of dub and old science-fiction sound effects). Together with
  kicking the tank it is the classic thing people do to springs by hand [14, 15].
- **Loose parts.** A spring that has come off its hook, or slaps the pan, adds clank and buzz. It turns up in
  experimental and noise music, and in hacked or "prepared" tanks [14, 15].
- **Feedback.** Routing a reverb's output back into its input (as in no-input mixing) gives howls and drones. They
  need a filter and a limiter to stay musical [16].
- **Circuit bending.** Touching circuit points with the body ("body contacts"), adding switches and pots to cheap
  electronics, and treating the result as a new instrument [17].
- **Tremolo with reverb.** Amps with both effects (reverb before an optical tremolo) are a large part of the
  classic sound. In an optical tremolo a lamp blinks in front of a light-dependent resistor. The cell reacts
  quickly to light and slowly to dark, so the throb is choppy and lopsided [18, 19].
- **Infinite reverb.** Holding a reverb's tail (freeze) and very long smeared tails as pads are common modern uses
  [20].

## 2. The model (src/spring_engine.h)

Unchanged in sound from Spring Tank 1.1.0 (the end-to-end test proves the 18 old programs are bit-identical with
Bend off). In outline:

- The tank runs at host/4 (about 11 kHz, like real tanks that carry little above 5 kHz) or at host/2 with BRIGHT.
  Resampling filters sit on either side.
- Each spring is a two-way waveguide (forward and backward paths between the transducers) with frequency-dependent
  losses at the ends. DECAY sets the losses, shown as T60.
- Dispersion: each path is a cascade of 64 first-order allpass sections followed by a fractional delay. This is the
  "spectral delay filter" approach of [1, 2]. DRIP sets how much later the highs arrive.
- Split springs (Type 4, Type 9, Duo) have an off-centre, lossless scattering joint. COUPLING mixes the springs at
  the end plates through an orthogonal matrix, so it never adds energy. TENSION scales the transit times.
- SHAKE responds to the knob's motion, not its position: it thumps the springs and, when moved hard, adds sparse
  collisions (the crash). A slow random drift keeps the springs alive.
- Around the tank: Input gain, a two-stage soft clipper with a tilt "Tone" between the stages (DWELL), a
  12 dB/oct multimode filter (pre or post), amp modulation, an LFO, an envelope, three matrix slots, Width, Duck,
  Hold (a lossless loop), Mix with an S-curve, and an output soft clipper.
- Modulation and all coefficient maths run every 32 samples and are ramped per sample. There are no transcendental
  functions per sample.

## 3. The BENT page (REV GC-28: lavender board, coiled rattlesnake mascot)

Eight parameters were appended (42 to 49). BEND is the master switch. With Bend off, no bend code runs and no bend
state is touched. The bends use their own random generator, so even the stock LFO's random sequence is unchanged.
`tests/dsp_test.cpp` renders all 46 programs with Bend off, with the bend knobs first at their extremes and then
random on every block, and compares them byte for byte with the plain reverb (46 of 46 identical).

**1.4.0 (2026-12-08): Scrape replaced Trem** in slot 47 (id `b_scrape`, was `b_trem`; Springz was not released, so
the slot could change). Trem was an optical amp tremolo: an amp feature rather than something done to springs, and
the MATRIX page's AMP mod (an LFO on the wet) already does a reverb tremolo. Scraping the springs is the classic hand
trick that was missing. The two programs that used Trem keep their throb through AMP mod: "Bent: Surf Trem" became
"Bent: Surf Zap" (AMP mod at 1/8 plus Scrape), "Bent: Haunted Amp" uses AMP mod at 1/4. Program 45 "Bent: Dub
Zapper" is new.

| # | Id | Name | Range | Default | What it does |
|---|---|---|---|---|---|
| 42 | `b_kick` | Kick | 0..100 % | 0 | A solenoid hits the pan on every Pulse step. The strike is a thump into every spring plus a burst of collisions. The strength is randomised a little. Above 55 % the solenoid bounces back 42 ms later for a second, weaker hit. The step is locked to the MPC's song position while it plays, and free-runs at its tempo otherwise. |
| 43 | `b_rattle` | Rattle | 0..100 % | 0 | A loose spring against the chassis. Above a level threshold that falls as Rattle rises, the wave is stopped short (a non-linear contact). Each new contact rings a bank of four metal plate resonances (1.18, 1.73, 2.65, 3.87 kHz). These feed back a little into the springs and mostly go to the output: clank and buzz on loud hits. |
| 44 | `b_finger` | Finger | 0..100 % | 0 | A finger resting on the springs. It adds loss (choked and muffled, the first spring most), adds mass (longer transit, detuned) and wobbles, because a finger never stays still. |
| 45 | `b_pull` | Pull | 0..100 % | 0 | A hand stretching the springs. Random tugs pull the tension through a 1.7 Hz, lightly damped spring-mass system: the tail bends in pitch and boings when it is let go, with a body thump on hard moves. |
| 46 | `b_howl` | Howl | 0..100 % | 0 | The tank's output re-amped into its own input through a band-pass (centre about 0.5 kHz at low settings up to 1.6 kHz at full, drifting slowly by about ±20 %) and a soft clipper, with an automatic gain. It grows from a ring at low settings to a steady, self-sustaining roar, without running away. |
| 47 | `b_scrape` | Scrape | 0..100 % | 0 | A screwdriver dragged along a coil halfway through every Pulse step (the off-beat between the kicks). Each turn of wire it crosses is a soft click into the springs (plus a little friction hiss and a little straight to the pickup); the click rate glides exponentially between 45 Hz and about 1.3 kHz over the stroke, up and down strokes in turn, with ±10 % stick-slip jitter, and the pressure swells and lifts off (4u(1-u)). Higher settings press harder and stroke longer (25 % to 75 % of a step, at most 0.9 s). A stroke cut short by Bend off does not resume. |
| 48 | `b_pulse` | Pulse | 1/4, 1/8, 1/16 | 1/8 | The step for Kick and Scrape. |
| 49 | `b_bend` | Bend | Off / On | Off | Master switch. Down (Off) gives the stock reverb, bit for bit. |

Where the cost goes: the bends' maths (thresholds, the Pull spring, the Howl filter coefficients, the Scrape glide)
runs at the 32-sample control rate. Per sample there are only multiplies, adds, comparisons, one division (Howl's
automatic gain) and a cubic soft clip (Howl); no transcendental functions (Scrape's glide is one multiply per
sample, its exp and log run once per stroke). Measured with `tests/dsp_test.cpp` on this Mac, "Bent: Junkyard" (five bends on) costs
0.56 % of one core against 0.47 % for Init Tank.

Levels measured by the DSP test on the same input (the plain reverb is -17.1 dB): Kick 60 % -15.9 dB, Rattle 80 %
-21.5 dB, Finger 70 % -20.7 dB, Pull 80 % -17.5 dB, Howl 60 % -16.7 dB, Scrape 70 % -15.9 dB (2026-12-08). Peaks stay
at or below 0.77. Howl at 70 % is still -28.7 dB 4 s after the input stops: it sustains itself by design. Kick at 50 % with the
transport playing at 120 BPM gives 16 strikes in 4 s (1/8); Scrape at 100 % gives 8 strokes in 4 s at 1/4 and 32 at
1/16, about -20 dB in silence, peak 0.68.

## 4. Skin (tools/make_skin.py, tools/bent_spec.py)

The skin is drawn from code with Pillow only (no numpy, so it also runs on the Windows PC), from `build/params.json`.
It follows the family's calm look: one accent colour per surface and clean surfaces.

- **1.3.0: the pedal look.** The user asked for the UI to follow the family's pedal-style effects (MoodRing,
  Netherworld, Twinz, Vinylz), 2026-12-06. The parts (knurled knob, toggle, footswitch, LED, rotated legends, the
  outboard panel) come from Netherworld's `make_skin.py`; the colourway keeps Springz's own: an ivory sparkle
  enclosure with chocolate print, red for the coil, the band stripe and the LEDs, and dark chocolate with cream
  print and amber headings for the outboard panel and the other pages. Every Q-Link bank is a vertical column
  (`"Bank Direction": "Column"`, Q-Links 13/9/5/1 = the first column).
  The 1.2.0 amp-panel skin (tolex, cream fluted knobs, ivory push keys, grille cloth) is kept in
  `tools/legacy/make_skin_amp_1.2.0.py` with its renders in `docs/legacy-skin-1.2.0/`.
- **PEDAL**: the pedal upright in three strips. A: DWELL, TONE, SHAKE (the dwell stage, tied by a chocolate line)
  and the BRIGHT footswitch; B: MIX, DECAY and TANK, an 8-step clock knob (270 degrees) with the tank names printed
  round it; C: TENSION, DRIP, COUPLING (the springs, tied by a red coil) and the HOLD footswitch. The name band ends
  in a round window with a spring in it. The OUTBOARD panel holds column D (Input, Duck, Width, Output) and, touch
  only, a window that draws the chosen tank (one image per tank type, shown by IndexedEnabling on Tank Type: the
  number of springs, split springs with their joint, the pan's size, the transit times), SOFT CLIP and notes. The
  pedal has no toggles: Springz has no three-way settings that belong on its face, and Bright and Hold are the two
  things worth stamping on.
- **HIDDEN**: FILTER, LFO and ENVELOPE, one Q-Link column of knobs each, with their keys (route, middle, a picker
  of the eight wave shapes as glyphs, envelope mode and source) to the right of each column, outside its frame.
- **MATRIX**: SLOT 1-3 and AMP, one column each: the source as a three-way toggle with rotated legends (the
  pedals' toggle), Depth, and Target (a knob with the target name in its pill; AMP's target is a two-way toggle).
- **BENT**: `tools/bent_board.py` is an unmodified copy of the family master (MoodRing's). `tools/bent_spec.py`
  adds two things at import time, without editing the master: `bent_board.MASKS["lavender"]` (Spring Tank's own colour; the first brown was ChipCore's umber, and GC-9 was Twinz's) and
  a wrapper around `bent_board.mascot_mask` that draws the "snake" (a coiled rattlesnake). Both could be folded
  into the master copy. On the board: the spring pan with its IN and OUT transducers, the Kick solenoid, the loose
  spring taped to the pan's lip (Rattle), two brass finger contacts (Finger), a tension trimmer on the hook bracket
  (Pull), the red HOWL lead from the pickup back to the drive coil, the dwell driver chip, and (1.4.0) an amber-handled
  screwdriver lying across the second spring with scratch marks on the coil (Scrape), where 1.2.0 had a lamp taped
  to a photocell (Trem).
- Choice lists are keys or knobs with a readout. There are no native menu overlays (they draw blank on the MPC);
  double-tapping a knob opens the knob overlay. Value text is drawn live by the MPC (Titillium Web) on pills that
  are printed into the backgrounds.
- `make_skin.py` stops with an error if a touch area overlaps another, if a control runs off the page, if a
  Q-Link frame cuts a control, or if a Q-Link column's map and the column a control is drawn in disagree. The SDK validator then checks the frames' evenness (0 warnings).

### 3D face (1.5.0, 2026-12-18)

Skin only; BENT unchanged. Route: handbook `pedal-3d-process.md` and `desk-and-margins.md`.

- `tools/face_geom.py` (positions), `face_paint.py` (the flat print: the 1.3.0 face, a little narrower so the pedal
  stands upright), `render_pedal.py` (Blender 5.1: ivory flake enclosure, aluminium-and-cream knobs, chrome
  footswitches, lamp bezels, a chrome window with a real little red spring, side jacks), `desk_wood.py` (copy of the
  house asset). Checked-in results in `tools/chassis/`: `pedal.png`, `desk.png`, `anchors.json`, `face.png`.
- Re-bake: `python tools/face_paint.py`, `python tools/desk_wood.py`, then
  `blender -b -P tools/render_pedal.py` and again with `-- --desk`. The desk textures are not checked in.
- Live on the pedal: the knob pointers (drawn in each cap's own perspective), the two footswitches and lamps. The deck
  carries the four Q-Link columns with values, SOFT CLIP and the tank window; `Q-Links.json` is unchanged.
- The pedal's printed value pills are gone (the deck shows the values). The mark now comes from `gc_mark`.
- Touch areas are all at least 48 px (validator, SDK 1.2): HIDDEN keys 48 px tall, MATRIX source legends 48 px wide,
  and BENT's three Pulse keys get a clear 4 px margin above and below (same look).

## 5. Crash hardening (1.2.0)

The goal: nothing the MPC host may do (calls from two threads, odd sample rates, odd blocks, NaN parameters, state
from older versions) should crash Springz or make it output garbage. What is **proven** here is proven on a Mac, in
the host simulator, in the DSP tests and in an end-to-end test of the real library. **Nothing in this section has
been verified on an MPC.** Whether Spring Tank 1.1 ever crashed on an MPC for one of these reasons is a hypothesis,
not a finding.

1. **prepare() and reset() only set flags.** Both may come from the MPC's UI thread while process() runs. They now
   store the new sample rate and raise a "reset pending" flag (atomics). The audio thread applies both at the start
   of its next block. *Proven*: by reading the code, and by the TSan stress run (a UI thread suspends and resumes
   and changes rate and block size during audio), which reports no race in Springz code.
2. **No allocation after the constructor.** The tank memory is allocated once, sized for 96 kHz hosts (the tank
   then runs at up to 48 kHz with Bright). Sample-rate and tank changes only pick sizes inside it. Higher host rates
   still run, with their delays clamped. Clearing that memory after a reset or a tank switch happens in slices of
   4096 floats per control block while the wet is muted, so no block pays for one big memset. *Proven by reading
   the code* (one `memory_.assign`, called from the constructor). There is no allocation-hook test.
3. **A real, finite tail.** `tailSamples` is 22 s (Decay 100 % is 17.5 s T60). *Proven*: the DSP test measures
   -64.8 dB at 22 s; the end-to-end test reads a finite, non-zero tail through the VST interface.
4. **No threads, host calls, I/O or logging in process().** *Proven* for threads and host calls by the end-to-end
   test: the thread count does not change, and the only host call is `audioMasterGetTime`, made by the SDK
   framework's transport read. I/O and logging: by reading the code (no file or print calls in the audio path).
5. **Indices clamped, non-finite state heals itself.** Parameters are read through NaN-safe accessors (the SDK's
   own parameter clamp lets NaN through), choice and target indices are clamped, input outside ±1000 or non-finite
   becomes 0, and the output is guarded. Once per control block, a probe of the internal state checks for
   non-finite values. If it finds one, the small state is reset and the delay memory is cleared in slices (no big
   clear). *Proven*: the safety test (17 hostile runs: every tank, Bright, 44.1/48/96 kHz, NaN parameters and NaN
   input) stays finite and bounded; the heal test poisons the tank memory, which is found once, the output stays
   finite, and the level comes back to within 0.0 dB.
6. **End-to-end and threaded stress test** (`tests/plugin_e2e.cpp`, run by `tools/check_sanitizers.py`, macOS or
   Linux). The audio thread runs blocks of 32 to 512 frames at random. Meanwhile a UI thread suspends and resumes,
   changes the sample rate (44.1/48/96/32 kHz) and the block size, saves and loads state, switches programs, writes
   random parameters (including NaN), toggles Bend and reads display strings. Results:
   - ASan + UBSan: about 760,000 UI operations against 123,000 audio blocks; finite and bounded. All 18 old
     programs are bit-identical to Spring Tank 1.1.0. `dsp_test` also passes under the sanitizers.
   - TSan: 0 reports involving Springz code. 11 to 12 reports per run are inside the SDK framework
     (`framework/mpc_plugin.h`, not changed here). In those, `internalProcess`, `internalResume`,
     `internalSetSampleRate` and `internalSetBlockSize` touch `prepared_`, `sampleRate_`, `blockSize_` and
     `numMidiIn_` as plain data from both threads. The fix belongs in the SDK: make those fields atomic, or keep
     them on one thread.
   - The script caps every sanitizer run's file size (RLIMIT_FSIZE, 64 MB) and writes the TSan output straight to
     `build/san/tsan-report.txt`; no log is merged from a glob.

Not covered: the MPC's real threading (the host simulator and the stress test only model what the host contract
allows), memory pressure on the device, the arm32 and arm64 builds at run time (they are compiled and validated, not
run), and very long sessions.

## 6. Decisions

- **Name and identity**: the plugin is named Springz, slug `springz`, version 1.2.0. The uid, all 42 old parameter
  ids and their order, the Knob FX mapping and the 18 old program numbers are kept. Two display names changed:
  "Drive" became **Dwell** (id `drive`) and "Density" became **Drip** (id `density`). Two program names changed:
  "Twin Classic" became "Combo Classic" and "Marshall Box" became "Short Box".
- **Tank names**: the first three tanks were "Type 4 / 8 / 9" (generic tank type numbers). In 1.4.0 (2026-12-08,
  the user asked for names like the other five) they became **Classic**, **Dense** and **Open**, after their
  character. Only the display text changed: same choice indices, same sound.
- **Kick in silence**: with the transport stopped, the Pulse clock free-runs at the MPC's tempo, so Kick makes
  sound with no input. Hold, Howl and Kick can all sound forever by design (Hold freezes, Howl sustains itself).
- **IR Pack/ and Demos/ were not carried over.** They were about 96 MB, not used by the plugin, out of date (they
  predate 1.2.0) and some file names carried a brand name. `tests/render.cpp` can render IRs and demos from the
  shipping code at any time. `docs/demo-audio/` has five short new clips instead (see the README).
- **ui.json** is a minimal one-page file that the SDK build needs when `skins/` is absent (build_all removes `skins/`
  before the native parameter dump). The shipped UI is the generated skin.
- **Fonts**: the skin uses only the OFL fonts in `tools/fonts/` (Barlow Semi Condensed, Montserrat, Sedgwick Ave and
  Sedgwick Ave Display). `bent_board.py`, as in the master copy, also draws with system fonts from `C:\Windows\Fonts`
  (bahnschrift, consola, ariblk). It is unmodified, so that is master behaviour; on the Mac a font shim stood in
  for them.
- **Prior art to check**: US patent 8,391,504 B1 [21] (filed 2007, granted 2013) covers artificial reverberation
  with dispersive delays in a waveguide. The engine, unchanged since Spring Tank 1.0, uses dispersive allpass
  chains in a two-way waveguide, as published in [1, 2]. The patent's claims were not read or assessed here; if
  that matters for distribution, someone should look at it.
- **Lineage**: Spring Tank's control set followed the public user guide of a commercial spring reverb plugin. No
  code, artwork, presets or recordings of it were used. Springz adds the BENT page, ten simple and nine wild
  programs, eight Bent programs, and a new skin.

## 7. Sources

1. V. Välimäki, J. Parker, J. S. Abel, "Parametric Spring Reverberation Effect", J. Audio Eng. Soc. 58(7/8), 2010.
2. J. Parker, "Efficient Dispersion Generation Structures for Spring Reverb Emulation", EURASIP Journal on Advances
   in Signal Processing, 2011.
3. S. Bilbao, J. Parker, "A Virtual Model of Spring Reverberation", IEEE Trans. Audio, Speech and Language
   Processing 18(4), 2010. https://www.academia.edu/1370122/A_Virtual_Model_of_Spring_Reverberation
4. J. McQuillan, M. van Walstijn, J. Parker, M. Ortiz, "Physical Modelling of a Spring Reverb Tank Incorporating
   Helix Angle, Damping, and Magnetic Bead Coupling", J. Audio Eng. Soc. 73(6), 2025.
   https://pure.qub.ac.uk/en/publications/physical-modelling-of-a-spring-reverb-tank-incorporating-helix-an/
5. J. S. Abel, D. P. Berners, S. Costello, J. O. Smith, "Spring Reverb Emulation Using Dispersive Allpass Filters
   in a Waveguide Structure", AES Convention 121, 2006. https://www.aes.org/e-lib/browse.cfm?elib=13788
6. T. Miln, "Lords of the Springs", Premier Guitar, 2018. https://www.premierguitar.com/gear/lords-of-the-springs
7. Wikipedia, the 1961 standalone tube reverb unit (article "Fender Reverb Unit").
   https://en.wikipedia.org/wiki/Fender_Reverb_Unit
8. Amplified Parts, "Accutronics Products and Specifications" and the spring reverb tank designation calculator.
   https://www.amplifiedparts.com/tech_corner/accutronics_products_and_specifications
9. Harmony Central, "Unraveling the Mysteries of Amp Reverb".
   https://www.harmonycentral.com/articles/unraveling-the-mysteries-of-amp-reverb
10. R. Elliott, "Spring Reverb Units", Elliott Sound Products. https://sound-au.com/articles/reverb.htm
11. zZounds blog, "Beat Techniques: Dub Production" (2018).
    https://blog.zzounds.com/2018/06/22/beat-techniques-dub-production/
12. MusicRadar, "25 dub tips". https://www.musicradar.com/tuition/tech/25-dub-tips-34138
13. MusicRadar, "The beginner's guide to: dub". https://www.musicradar.com/news/the-beginners-guide-to-dub
14. Music Thing (blog), posts on spring reverb hacks and home-made spring instruments.
15. Create Digital Music (CDM), articles on spring reverb DIY and experimental spring instruments.
16. Synthtopia, articles on no-input mixing (feedback through a mixer and its effects).
17. Q. R. Ghazala, "Circuit-Bending: Build Your Own Alien Instruments", Wiley, 2005 (body contacts, bending
    practice).
18. Premier Guitar, "A Brief History of Tremolo". https://www.premierguitar.com/gear/a-brief-history-of-tremolo
19. Guitar World, "Everything you need to know about tremolo".
    https://www.guitarworld.com/features/everything-you-need-to-know-about-tremolo
20. Paulstretch (extreme time-stretching and frozen textures), and the manual of a commercial spring reverb plugin
    (tank selection and a shake control), as examples of modern spring and freeze practice.
21. J. S. Abel, D. P. Berners, "Method and System for Artificial Reverberation Employing Dispersive Delays",
    US 8,391,504 B1, 2013. https://patentimages.storage.googleapis.com/55/cc/31/0a31c6aa7f27c1/US8391504.pdf

Sources 14 to 17 and 20 were read during the research for this rework. Their exact page addresses were not kept, so
they are given by publication and topic.
