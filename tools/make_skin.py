#!/usr/bin/env python3
"""Springz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

1.3.0: the pedal look of the family's pedal-style effects (MoodRing, Netherworld, Twinz, Vinylz): an upright
pedal face on the left, an outboard panel on the right, every Q-Link bank one vertical column read top to bottom.
The 1.2.0 amp-panel skin is kept in tools/legacy/ (renders in docs/legacy-skin-1.2.0/).

Four tabs (function keys):
  PEDAL   the face: an ivory sparkle enclosure with chocolate print, cream-capped knurled knobs, the name band with the
          spring window, BRIGHT and HOLD footswitches with their LEDs.
            column A  DWELL, TONE, SHAKE, BRIGHT footswitch   (the dwell stage, tied by a chocolate line)
            column B  MIX, DECAY, TANK (an 8-way clock knob with the tank names printed round it)
            column C  TENSION, DRIP, COUPLING, HOLD footswitch (the springs, tied by a red coil)
          The OUTBOARD panel (what is not on the pedal): column D = INPUT, DUCK, WIDTH, OUTPUT; touch only: a window
          that draws the chosen tank's springs, SOFT CLIP, and short notes.
  HIDDEN  FILTER (Cutoff, Resonance, Blend, Stereo + PRE/POST, NOTCH/BP), LFO (Time, Rate, Wave + a wave picker),
          ENVELOPE (Attack, Release, Threshold + mode and follow keys): three Q-Link columns.
  MATRIX  SLOT 1-3 and AMP, one Q-Link column each: the source toggle (OFF / LFO / ENV), Depth, Target.
  BENT    the circuit-bent board (tools/bent_board.py, family master, driven by tools/bent_spec.py). Still in rows.

One layout table per page drives TUI.json, the Q-Link frames and the previews (preview text is approximate: the MPC
draws live values in Titillium Web). Choice lists are levers, keys or knobs with a readout, never the native menu
overlay (it is blank on the MPC). Plain Pillow, no numpy.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--screenshot <png>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_GEO = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
PRODUCT = "Springz"

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/Springz.cpp (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Output", "Mix", "Decay", "Tension", "Drip", "Shake", "Tank Type", "Coupling", "Bright", "Input", "Dwell",
          "Tone", "Width", "Soft Clip", "Duck", "Hold", "Flt Route", "Flt Blend", "Flt Mid", "Cutoff", "Resonance",
          "Flt Stereo", "AM Source", "AM Target", "AM Depth", "LFO Time", "LFO Rate", "LFO Wave", "Env Source",
          "Env Mode", "Threshold", "Attack", "Release", "M1 Source", "M1 Target", "M1 Depth", "M2 Source", "M2 Target",
          "M2 Depth", "M3 Source", "M3 Target", "M3 Depth",
          "Kick", "Rattle", "Finger", "Pull", "Howl", "Scrape", "Pulse", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
TARGETS = ["Input", "Dwell", "Tone", "Cutoff", "Resonance", "Blend", "Stereo", "Shake", "Decay", "Tension", "Drip",
           "Coupling", "Width", "Mix", "LFO Rate", "AM Depth"]
SOURCES = ["Off", "LFO", "Env"]
TANK_NAMES = ["Classic", "Dense", "Open", "Duo", "Micro", "Single", "Echo", "Tower"]
CHOICES = {"Tank Type": TANK_NAMES,
           "Flt Route": ["Pre", "Post"], "Flt Mid": ["Notch", "BP"], "AM Source": SOURCES, "AM Target": ["Input", "Output"],
           "LFO Time": ["0.1 s", "1 s", "10 s", "1/32", "1/16T", "1/16", "1/8T", "1/8", "1/4T", "1/8D", "1/4", "1/4D",
                        "1/2", "1/1", "2/1", "4/1"],
           "LFO Wave": ["Sine", "Triangle", "Saw Up", "Saw Down", "Sqr Hi-Lo", "Sqr Lo-Hi", "Rand Hold", "Rand Glide"],
           "Env Source": ["In", "Out"], "Env Mode": ["EF", "AD", "AR", "CYC"],
           "M1 Source": SOURCES, "M1 Target": TARGETS, "M2 Source": SOURCES, "M2 Target": TARGETS,
           "M3 Source": SOURCES, "M3 Target": TARGETS, "Pulse": ["1/4", "1/8", "1/16"]}
BOOLS = ["Bright", "Soft Clip", "Hold", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: ivory sparkle enclosure, chocolate print, one red (the jewel / coil / LEDs); the outboard and the other
# pages are dark chocolate anodising with cream print and amber headings (Springz's 1.2.0 colours, in pedal form)
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (244, 237, 220)
BODY = (233, 224, 202)
BODY_LO = (218, 206, 180)
INK = (64, 38, 22)            # chocolate print
INK_SOFT = (128, 100, 76)
RED = (196, 48, 34)           # the coil, the band stripe
RED_DEEP = (150, 30, 20)
RED_LED = (255, 64, 44)
CHOC_TOP, CHOC_BOT = (54, 36, 25), (30, 20, 13)
CHOC_LINE = (112, 84, 62)
CREAM = (240, 228, 202)
AMBER = (236, 168, 86)
PILL_BG = (20, 12, 8)
BACK_TOP, BACK_BOT = (30, 22, 17), (12, 9, 7)
BG_ARGB = "ff140e0a"
W, HT = 1280, 628
SS = 4

# ------------------------------------------------------------------------------------------------------------------
# Geometry
# ------------------------------------------------------------------------------------------------------------------
FACE_X, FACE_Y, FACE_W, FACE_H = 10, 6, 624, 616
STRIP = 208
KNOB, KSMALL = 84, 66
K1Y, K2Y, K3Y = 70, 204, 346          # knob centres, top to bottom
NAME_DY, PILL_DY = 12, 24             # printed name centre / value pill top, below the knob's bottom edge
VAL_H = 22
ARC_R = 54
BAND_Y, BAND_H, STRIPE_H = 440, 30, 9
BAND_X0, BAND_X1 = FACE_X + 66, FACE_X + 548
DCR_Y = 500
LED_Y, LED = 530, 26
FS_Y, FS = 584, 60
OUT_X, OUT_W = 652, 618
COLA_CX, COLA_KNOB = 702, 70
ROW_CY = [88, 234, 380, 526]          # outboard column D: knob centres
COLB_X = 892                          # outboard touch-only column
TW_X, TW_Y, TW_W, TW_H = COLB_X, 48, 356, 156
QPAD = 10
TOG, LEG_W, LEG_H = 62, 20, 58
DKNOB = 76                            # knobs on the HIDDEN and MATRIX pages


def cx_of(col):
    return FACE_X + STRIP // 2 + STRIP * col


# ------------------------------------------------------------------------------------------------------------------
# Drawing helpers
# ------------------------------------------------------------------------------------------------------------------
def font(path, size):
    return ImageFont.truetype(path, size)


def geo(size, weight=500):
    f = ImageFont.truetype(FONT_GEO, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def crate_mark(im, x, y, s, col, a=255):
    """Our mark's record crate, filled: two sleeves standing in a slatted crate with a hand hole. Top left at x, y; it
    is 32 x 30 units of s pixels. Drawn at 4 x into a mask and laid on im (RGB or RGBA) in col."""
    k = 4
    u = s * k
    w, h = int(32 * u) + k, int(30 * u) + k
    m = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(m)
    md.rectangle([6 * u, 0, 26 * u, 6 * u], fill=255)                                     # the sleeves
    md.rectangle([2 * u, 4 * u, 30 * u, 10 * u], fill=255)
    md.rectangle([0, 9 * u, 32 * u, 30 * u], fill=255)                                     # the crate
    for j in range(3):
        md.rectangle([3 * u, (13 + j * 6) * u, 29 * u, (14.5 + j * 6) * u], fill=0)         # slats
    md.rounded_rectangle([11 * u, 11 * u, 21 * u, 14 * u], radius=u, fill=0)              # hand hole
    m = m.resize((max(1, w // k), max(1, h // k)), Image.LANCZOS)
    m = m.point(lambda v: v * a // 255)
    pos = (int(round(x)), int(round(y)))
    if im.mode == "RGBA":
        lay = Image.new("RGBA", m.size, tuple(col[:3]) + (0,))
        lay.putalpha(m)
        im.alpha_composite(lay, pos)
    else:
        im.paste(tuple(col[:3]), pos + (pos[0] + m.width, pos[1] + m.height), m)


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left edge, 'rm' = right edge."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_img(text, fnt, fill, track=1.2, pad=3):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    asc, desc = fnt.getmetrics()
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = pad
    for ch, w_ in zip(text, widths):
        d.text((x, pad), ch, font=fnt, fill=fill)
        x += w_ + track
    return im


def rotated_text(text, fnt, fill, track=1.2, ccw=True):
    return text_img(text, fnt, fill, track).rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    im = Image.new("RGB", (size, size))
    px = im.load()
    cx, cy = centre[0] * size, centre[1] * size
    r = size / 2
    for y in range(size):
        for x in range(size):
            t = min(1.0, math.hypot(x - cx, y - cy) / r) ** power
            px[x, y] = mix(inner, outer, t)
    return im


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    proj = [x * dx + y * dy for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    lo, hi = min(proj), max(proj)
    im = Image.new("RGB", (w, h))
    if abs(dx) < 1e-6:
        d = ImageDraw.Draw(im)
        for y in range(h):
            d.line([(0, y), (w, y)], fill=mix(c1, c2, (y * dy - lo) / (hi - lo)))
        return im
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = mix(c1, c2, (x * dx + y * dy - lo) / (hi - lo))
    return im


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def sparkle(w, h, top, bot, seed=7, density=0.12):
    """Metal-flake paint: a vertical gradient with fine bright and dark flakes (kept subtle)."""
    base = linear(w, h, top, bot, 90).convert("RGBA")
    fl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = fl.load()
    rnd = random.Random(seed)
    for _ in range(int(w * h * density)):
        x, y = rnd.randrange(w), rnd.randrange(h)
        if rnd.random() < 0.55:
            px[x, y] = (255, 255, 250, rnd.randrange(16, 50))
        else:
            px[x, y] = (90, 64, 40, rnd.randrange(8, 24))
    return Image.alpha_composite(base, fl)


def chrome(big, r, cx, cy, light=(245, 245, 248), dark=(120, 118, 124)):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer.paste(linear(big, big, light, dark, 60), (0, 0), circle_mask(big, r, cx, cy))
    return layer


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def coil(d, x0, y0, x1, y1, r, turns, col, width, back=None):
    """A spring seen from the side, from (x0, y0) to (x1, y1): loops of radius r; the back half of every turn is
    drawn first in the darker colour (back), so it reads as a helix."""
    n = max(60, int(turns * 24))
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    nx, ny = -uy, ux
    pts = []
    for i in range(n + 1):
        t = i / n
        th = 2 * math.pi * turns * t
        a = t * L + r * 0.55 * math.cos(th)
        b = r * math.sin(th)
        pts.append((x0 + ux * a + nx * b, y0 + uy * a + ny * b, math.cos(th)))
    for front in (False, True):
        c = col if front else (back or col)
        for (xa, ya, ca), (xb, yb, _) in zip(pts, pts[1:]):
            if (ca >= 0) == front:
                d.line([(xa, ya), (xb, yb)], fill=c, width=width)


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0):
    """The family's pedal knob from above: knurled aluminium skirt, a cream domed cap, a chocolate pointer line."""
    big = size * SS
    c, cy = big / 2, big * 0.48
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.06, big * 0.10, big * 0.96, big * 1.0], fill=(24, 14, 8, 130))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    rim_r = big * 0.46
    base.paste(linear(big, big, (238, 236, 232), (118, 114, 110), 55), (0, 0), circle_mask(big, rim_r, c, cy))
    d = ImageDraw.Draw(base)
    for k in range(72):
        a = 2 * math.pi * k / 72
        r0, r1 = rim_r * 0.80, rim_r * 0.985
        lit = math.cos(a + 2.4)
        col = (255, 255, 255, int(70 + 60 * max(0, lit))) if k % 2 else (64, 58, 52, int(60 + 50 * max(0, -lit)))
        d.line([(c + math.cos(a) * r0, cy + math.sin(a) * r0), (c + math.cos(a) * r1, cy + math.sin(a) * r1)], fill=col, width=SS)
    d.ellipse([c - rim_r, cy - rim_r, c + rim_r, cy + rim_r], outline=(100, 94, 88, 230), width=int(SS * 1.2))
    top_r = big * 0.355
    base.paste(radial(big, (253, 249, 238), (214, 200, 172), centre=(0.40, 0.36), power=0.9), (0, 0), circle_mask(big, top_r, c, cy))
    d = ImageDraw.Draw(base)
    d.ellipse([c - top_r, cy - top_r, c + top_r, cy + top_r], outline=(160, 142, 112, 210), width=int(SS * 1.0))
    d.arc([c - top_r - SS * 2, cy - top_r - SS * 2, c + top_r + SS * 2, cy + top_r + SS * 2], 200, 340, fill=(255, 255, 255, 120), width=SS * 2)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        p0 = (c + math.cos(ang) * top_r * 0.10, cy + math.sin(ang) * top_r * 0.10)
        p1 = (c + math.cos(ang) * top_r * 0.96, cy + math.sin(ang) * top_r * 0.96)
        w_ = int(big * 0.062)
        dd.line([p0, p1], fill=rgba(INK), width=w_)
        for p in (p0, p1):
            dd.ellipse([p[0] - w_ / 2, p[1] - w_ / 2, p[0] + w_ / 2, p[1] + w_ / 2], fill=rgba(INK))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def toggle_strip(size, positions):
    """Mini toggle from above: chrome hex nut and collar, the bat lever with a black tip.
    positions: lever direction per frame: -1 left, 0 centre, 1 right."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(hex_points(c + SS * 2, c + SS * 4, big * 0.34, 30), fill=(0, 0, 0, 130))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hex_points(c, c, big * 0.34, 30), fill=255)
    base.paste(linear(big, big, (236, 236, 240), (122, 120, 128), 50), (0, 0), m)
    d = ImageDraw.Draw(base)
    d.polygon(hex_points(c, c, big * 0.34, 30), outline=(90, 88, 96, 255), width=SS)
    base = Image.alpha_composite(base, chrome(big, big * 0.21, c, c, (214, 214, 220), (90, 88, 96)))
    d = ImageDraw.Draw(base)
    d.ellipse([c - big * 0.13, c - big * 0.13, c + big * 0.13, c + big * 0.13], fill=(40, 36, 44, 255))
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        dd = ImageDraw.Draw(im)
        tip = (c + pos * big * 0.30, c)
        if pos:
            for k in range(14, 0, -1):
                t = k / 14
                w_ = big * (0.07 + 0.035 * (1 - t))
                px_ = c + (tip[0] - c) * t
                dd.ellipse([px_ - w_, c - w_, px_ + w_, c + w_], fill=rgba(mix((248, 248, 250), (130, 128, 136), 0.25 + 0.5 * (1 - t))))
            rr = big * 0.105
            dd.ellipse([tip[0] - rr, tip[1] - rr, tip[0] + rr, tip[1] + rr], fill=(26, 26, 28, 255), outline=(8, 8, 10, 255), width=SS)
            dd.ellipse([tip[0] - big * 0.06, tip[1] - big * 0.07, tip[0], tip[1] - big * 0.02], fill=(120, 120, 126, 200))
        else:
            rr = big * 0.12
            dd.ellipse([c - rr, c - rr, c + rr, c + rr], fill=(26, 26, 28, 255), outline=(8, 8, 10, 255), width=SS)
            dd.ellipse([c - big * 0.06, c - big * 0.08, c + big * 0.01, c - big * 0.02], fill=(130, 130, 136, 210))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """3PDT footswitch from above: dark square bezel, chrome ring and domed cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([big * 0.06, big * 0.10, big * 0.98, big * 1.0], radius=big * 0.16, fill=(20, 10, 4, 140))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([big * 0.04, big * 0.04, big * 0.96, big * 0.96], radius=big * 0.16, fill=(36, 26, 20, 255))
    im = Image.alpha_composite(im, chrome(big, big * 0.40, c, c, (238, 238, 242), (96, 94, 102)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.40, c - big * 0.40, c + big * 0.40, c + big * 0.40], outline=(70, 68, 76, 255), width=SS)
    capr = big * (0.29 if not pressed else 0.275)
    im = Image.alpha_composite(im, chrome(big, capr, c, c + (SS * 2 if pressed else 0), (252, 252, 254), (140, 138, 146)))
    d = ImageDraw.Draw(im)
    for k, a in enumerate((0.24, 0.17)):
        d.ellipse([c - big * a, c - big * a, c + big * a, c + big * a], outline=(150, 148, 156, 160 - 40 * k), width=SS)
    d.ellipse([c - big * 0.15, c - big * 0.20, c - big * 0.02, c - big * 0.10], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def led_img(size, col):
    """LED in a black bezel; col None = dark."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if col:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([0, 0, big, big], fill=rgba(col, 160))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.30, c - big * 0.30, c + big * 0.30, c + big * 0.30], fill=(30, 24, 20, 255), outline=(130, 120, 110, 255), width=SS)
    d.ellipse([c - big * 0.19, c - big * 0.19, c + big * 0.19, c + big * 0.19], fill=rgba(col if col else (70, 32, 26)))
    if col:
        d.ellipse([c - big * 0.10, c - big * 0.10, c + big * 0.10, c + big * 0.10], fill=rgba(mix(col, (255, 255, 255), 0.6)))
    d.ellipse([c - big * 0.11, c - big * 0.14, c - big * 0.02, c - big * 0.07], fill=(255, 255, 255, 140))
    return downsample(im, size, size)


def led_strip(size):
    strip = Image.new("RGBA", (size, size * 2), (0, 0, 0, 0))
    strip.paste(led_img(size, None), (0, 0))
    strip.paste(led_img(size, RED_LED), (0, size))
    return strip


def legend_button(text, on, w, h, size=12):
    """A toggle legend on a dark page, printed rotated (reads bottom to top); selected = an amber pill."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    if on:
        ImageDraw.Draw(big).rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=(w * SS) // 2 - SS, fill=rgba(AMBER, 245))
    t = rotated_text(text, geo(size * SS, 600 if on else 500), rgba(CHOC_BOT) if on else rgba(CREAM, 200), track=SS * 0.8)
    big.alpha_composite(t, ((w * SS - t.width) // 2, (h * SS - t.height) // 2))
    return downsample(big, w, h)


def pill_button(text, on, w, h, glyph=None):
    """A touch key on a dark panel: amber outline; selected = filled amber with chocolate print."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS,
                        fill=rgba(AMBER) if on else (255, 240, 220, 16), outline=rgba(AMBER if on else mix(AMBER, CHOC_BOT, 0.35)),
                        width=int(SS * 2))
    ink = rgba(CHOC_BOT) if on else rgba(AMBER)
    if glyph is not None:
        wave_glyph(d, glyph, w * SS / 2, h * SS / 2, 30 * SS, 14 * SS, ink, 2.2 * SS)
    else:
        tracked(d, (w * SS / 2, h * SS / 2), text, geo(int(h * SS * 0.36), 620), ink, track=SS * 1.2)
    return downsample(big, w, h)


def wave_glyph(d, kind, cx, cy, w, h, col, width):
    """The LFO's eight shapes: sine, triangle, saw up, saw down, square hi-lo, square lo-hi, random hold, random glide."""
    def X(u):
        return cx - w / 2 + u * w

    def Y(v):
        return cy + h / 2 - v * h

    if kind == 0:
        pts = [(X(i / 40), Y(0.5 + 0.5 * math.sin(2 * math.pi * i / 40))) for i in range(41)]
    elif kind == 1:
        pts = [(X(0), Y(0.5)), (X(0.25), Y(1)), (X(0.75), Y(0)), (X(1), Y(0.5))]
    elif kind == 2:
        pts = [(X(0), Y(0)), (X(0.5), Y(1)), (X(0.5), Y(0)), (X(1), Y(1)), (X(1), Y(0))]
    elif kind == 3:
        pts = [(X(0), Y(1)), (X(0.5), Y(0)), (X(0.5), Y(1)), (X(1), Y(0)), (X(1), Y(1))]
    elif kind == 4:
        pts = [(X(0), Y(1)), (X(0.5), Y(1)), (X(0.5), Y(0)), (X(1), Y(0))]
    elif kind == 5:
        pts = [(X(0), Y(0)), (X(0.5), Y(0)), (X(0.5), Y(1)), (X(1), Y(1))]
    elif kind == 6:
        pts = []
        for i, v in enumerate([0.35, 0.95, 0.1, 0.7]):
            pts += [(X(i / 4), Y(v)), (X((i + 1) / 4), Y(v))]
    else:
        lv = [0.4, 0.9, 0.15, 0.75, 0.35]
        pts = []
        for i in range(41):
            u = i / 40 * 4
            j = min(3, int(u))
            t = u - j
            t = t * t * (3 - 2 * t)
            pts.append((X(i / 40), Y(lv[j] + (lv[j + 1] - lv[j]) * t)))
    d.line(pts, fill=col, width=int(width), joint="curve")


# --- the tank window (outboard): the chosen tank's springs, one image per tank type ---------------------------------
TANKS = [  # name, spring lanes (groups), split, pan width, caption
    ("CLASSIC", [2], True, 1.00, "2 SPLIT SPRINGS  ·  33 / 41 ms"),
    ("DENSE", [3], False, 0.80, "3 SPRINGS  ·  33 / 37 / 41 ms"),
    ("OPEN", [3], True, 1.00, "3 SPLIT SPRINGS  ·  35.5 / 40 / 44.5 ms"),
    ("DUO", [2, 2], True, 1.00, "2 × CLASSIC  ·  TRUE STEREO"),
    ("MICRO", [2], False, 0.58, "2 SPRINGS  ·  21 / 25.5 ms"),
    ("SINGLE", [1], False, 1.00, "1 LONG SPRING  ·  48 ms  ·  MONO"),
    ("ECHO", [2], True, 0.72, "2 SPLIT SPRINGS  ·  26 / 30.5 ms"),
    ("TOWER", [2, 2], True, 1.00, "4 LONG SPRINGS  ·  52-71 ms  ·  STEREO"),
]


def tank_window(k):
    name, groups, split, wfac, caption = TANKS[k]
    w, h = TW_W, TW_H
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=12 * SS, fill=(18, 11, 7, 255), outline=rgba(CHOC_LINE), width=SS)
    # the pan
    pan_h = 92
    pw = int((w - 36) * wfac)
    px0 = (w - pw) // 2
    py0 = 12
    pan = linear(pw * SS, pan_h * SS, (190, 186, 178), (120, 116, 110), 90).convert("RGBA")
    pm = Image.new("L", pan.size, 0)
    ImageDraw.Draw(pm).rounded_rectangle([0, 0, pan.width - 1, pan.height - 1], radius=6 * SS, fill=255)
    big.paste(pan, (px0 * SS, py0 * SS), pm)
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([px0 * SS, py0 * SS, (px0 + pw) * SS, (py0 + pan_h) * SS], radius=6 * SS, outline=(70, 66, 62, 255), width=SS)
    d.rounded_rectangle([(px0 + 4) * SS, (py0 + 4) * SS, (px0 + pw - 4) * SS, (py0 + pan_h - 4) * SS], radius=4 * SS,
                        fill=(58, 54, 50, 255))
    # transducers at both ends
    tw_ = 22
    for tx in (px0 + 6, px0 + pw - 6 - tw_):
        d.rounded_rectangle([tx * SS, (py0 + 8) * SS, (tx + tw_) * SS, (py0 + pan_h - 8) * SS], radius=3 * SS, fill=(28, 24, 22, 255))
        for yy in range(py0 + 14, py0 + pan_h - 12, 4):
            d.line([((tx + 4) * SS, yy * SS), ((tx + tw_ - 4) * SS, yy * SS)], fill=(184, 112, 52, 255), width=int(1.4 * SS))
    # springs
    lanes = sum(groups) + (len(groups) - 1)
    xa, xb = px0 + 6 + tw_, px0 + pw - 6 - tw_
    inner_top, inner_h = py0 + 12, pan_h - 24
    lane = 0
    for g, n in enumerate(groups):
        for i in range(n):
            yy = inner_top + inner_h * (lane + 0.5) / lanes
            r = min(7.0, inner_h / lanes * 0.42)
            turns = (xb - xa) / (r * 1.25)
            if split:
                mid = (xa + xb) / 2
                for a0, a1 in ((xa, mid - 4), (mid + 4, xb)):
                    coil(d, a0 * SS, yy * SS, a1 * SS, yy * SS, r * SS, turns / 2, (232, 230, 226, 255), int(1.3 * SS), (128, 124, 120, 255))
                d.ellipse([(mid - 4) * SS, (yy - 3) * SS, (mid + 4) * SS, (yy + 3) * SS], fill=(214, 168, 84, 255))
            else:
                coil(d, xa * SS, yy * SS, xb * SS, yy * SS, r * SS, turns, (232, 230, 226, 255), int(1.3 * SS), (128, 124, 120, 255))
            lane += 1
        lane += 1
    # caption
    f = geo(12 * SS, 600)
    tracked(d, (w * SS / 2, (h - 36) * SS), name, geo(15 * SS, 700), rgba(AMBER), track=2.4 * SS)
    tracked(d, (w * SS / 2, (h - 15) * SS), caption, f, rgba(CREAM, 220), track=1.0 * SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Layout tables
# ------------------------------------------------------------------------------------------------------------------
def knob(p, cx, cy, size, strip, col, theme="face", frames=127, w=150, label=None):
    return dict(kind="knob", param=p, cx=cx, cy=cy, size=size, strip=strip, frames=frames, col=col, theme=theme, w=w,
                label=label or p.upper())


def face_widgets():
    """PEDAL tab: the face (Q-Link columns 0-2), the outboard Q-Link column (3), touch-only outboard extras (None)."""
    wg = []
    for col, ps in enumerate((("Dwell", "Tone", "Shake"), ("Mix", "Decay", "Tank Type"), ("Tension", "Drip", "Coupling"))):
        cx = cx_of(col)
        wg.append(knob(ps[0], cx, K1Y, KNOB, "knob_84.png", col))
        wg.append(knob(ps[1], cx, K2Y, KNOB, "knob_84.png", col))
        if ps[2] == "Tank Type":
            wg.append(knob(ps[2], cx, K3Y, KSMALL, "knob_tank.png", col, frames=8, w=180, label="TANK"))
        else:
            wg.append(knob(ps[2], cx, K3Y, KSMALL, "knob_66.png", col))
    for col, p in ((0, "Bright"), (2, "Hold")):
        wg.append(dict(kind="led", param=p, cx=cx_of(col), cy=LED_Y, size=LED, col=col))
        wg.append(dict(kind="stomp", param=p, cx=cx_of(col), cy=FS_Y, size=FS, col=col))
    for cy, p in zip(ROW_CY, ("Input", "Duck", "Width", "Output")):
        wg.append(dict(kind="sknob", param=p, cx=COLA_CX, cy=cy, size=COLA_KNOB, strip="knob_70.png", col=3))
    for k in range(8):
        wg.append(dict(kind="image", img="tank_%d.png" % k, x=TW_X, y=TW_Y, when=[("Tank Type", k, 8)], col=None))
    wg.append(dict(kind="pill", param="Soft Clip", idx=1, n=1, x=COLB_X, y=262, w=150, h=44, img="pill_softclip",
                   text="SOFT CLIP", col=None))
    return wg


# HIDDEN: three panels; knobs in the left part of each (the Q-Link column), keys on the right (touch only)
HID_X = [10, 434, 858]
HID_W = 412
HID_ROWS = [104, 242, 380, 518]


def hidden_widgets():
    wg = []
    cols = (["Cutoff", "Resonance", "Flt Blend", "Flt Stereo"], ["LFO Time", "LFO Rate", "LFO Wave"],
            ["Attack", "Release", "Threshold"])
    labels = {"Flt Blend": "BLEND", "Flt Stereo": "STEREO", "LFO Time": "TIME", "LFO Rate": "RATE", "LFO Wave": "WAVE"}
    for c, ps in enumerate(cols):
        cx = HID_X[c] + 100
        for p, cy in zip(ps, HID_ROWS):
            wg.append(knob(p, cx, cy, DKNOB, "knob_76.png", c, theme="dark", label=labels.get(p)))
    kx = [HID_X[c] + 206 for c in range(3)]

    def keys(p, names, x, y, w, h, gap, per_row, glyphs=False):
        for k, t in enumerate(names):
            r, cc = divmod(k, per_row)
            wg.append(dict(kind="pill", param=p, idx=k, n=len(names), x=x + cc * (w + gap), y=y + r * (h + 10), w=w, h=h,
                           img="pill_%s_%d" % (p.lower().replace(" ", ""), k), text=t, col=None,
                           glyph=k if glyphs else None))
    keys("Flt Route", ["PRE", "POST"], kx[0], 96, 88, 40, 10, 2)
    keys("Flt Mid", ["NOTCH", "BP"], kx[0], 234, 88, 40, 10, 2)
    keys("LFO Wave", [""] * 8, kx[1], 96, 88, 40, 10, 2, glyphs=True)
    keys("Env Mode", ["EF", "AD", "AR", "CYC"], kx[2], 96, 88, 40, 10, 2)
    keys("Env Source", ["IN", "OUT"], kx[2], 234 + 22, 88, 40, 10, 2)
    return wg


HIDDEN_COLS = [["Cutoff", "Resonance", "Flt Blend", "Flt Stereo"], ["LFO Time", "LFO Rate", "LFO Wave"],
               ["Attack", "Release", "Threshold"]]

# MATRIX: four panels, one Q-Link column each: source lever, depth, target
MTX_X = [10 + 316 * c for c in range(4)]
MTX_W = 304
LEVER_Y, MLEG_Y = 112, 146
DEPTH_Y, TARGET_Y = 290, 456


def matrix_widgets():
    wg = []
    for c, slot in enumerate(("M1", "M2", "M3", "AM")):
        cx = MTX_X[c] + MTX_W // 2
        wg.append(dict(kind="lever", param=slot + " Source", cx=cx, cy=LEVER_Y, size=TOG, strip="tog3.png", frames=3, col=c))
        for k, t in enumerate(("OFF", "LFO", "ENV")):
            wg.append(dict(kind="legend", param=slot + " Source", idx=k, n=3, x=cx - 30 + k * LEG_W, y=MLEG_Y, w=LEG_W, h=LEG_H,
                           img="lg_%ssrc_%d" % (slot.lower(), k), text=t, col=c))
        wg.append(knob(slot + " Depth", cx, DEPTH_Y, DKNOB, "knob_76.png", c, theme="dark", label="DEPTH"))
        if slot == "AM":
            ty = TARGET_Y - 24
            wg.append(dict(kind="lever", param="AM Target", cx=cx, cy=ty, size=TOG, strip="tog2.png", frames=2, col=c))
            for k, t in enumerate(("INPUT", "OUTPUT")):
                wg.append(dict(kind="legend", param="AM Target", idx=k, n=2, x=cx - 20 + k * LEG_W, y=ty + 34, w=LEG_W, h=70,
                               img="lg_amtgt_%d" % k, text=t, col=c))
        else:
            wg.append(knob(slot + " Target", cx, TARGET_Y, DKNOB, "knob_76.png", c, theme="dark", label="TARGET"))
    return wg


MATRIX_COLS = [["M1 Source", "M1 Depth", "M1 Target"], ["M2 Source", "M2 Depth", "M2 Target"],
               ["M3 Source", "M3 Depth", "M3 Target"], ["AM Source", "AM Depth", "AM Target"]]
PEDAL_COLS = [["Dwell", "Tone", "Shake", "Bright"], ["Mix", "Decay", "Tank Type"], ["Tension", "Drip", "Coupling", "Hold"],
              ["Input", "Duck", "Width", "Output"]]


def box(wd):
    """A widget's touch rectangle (x0, y0, x1, y1), or None for art-only entries."""
    k = wd["kind"]
    if k == "knob":
        s = wd["size"]
        return (wd["cx"] - wd["w"] // 2, wd["cy"] - s // 2, wd["cx"] + wd["w"] // 2, wd["cy"] - s // 2 + s + PILL_DY + VAL_H)
    if k == "sknob":
        s = wd["size"]
        return (wd["cx"] - s // 2, wd["cy"] - s // 2, wd["cx"] - s // 2 + 194, wd["cy"] + s // 2)
    if k in ("lever", "stomp", "led"):
        s = wd["size"]
        return (wd["cx"] - s // 2, wd["cy"] - s // 2, wd["cx"] + s // 2, wd["cy"] + s // 2)
    if k in ("legend", "pill"):
        return (wd["x"], wd["y"], wd["x"] + wd["w"], wd["y"] + wd["h"])
    return None


def qrects(widgets, ncols):
    """One frame per Q-Link column, fitted around everything in that column with the same QPAD on every side."""
    out = []
    for c in range(ncols):
        bs = [box(wd) for wd in widgets if wd.get("col") == c and box(wd)]
        x0, y0 = min(b[0] for b in bs) - QPAD, min(b[1] for b in bs) - QPAD
        x1, y1 = max(b[2] for b in bs) + QPAD, max(b[3] for b in bs) + QPAD
        out.append("%d %d %d %d" % (x0, y0, x1 - x0, y1 - y0))
    return out


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def backdrop():
    return linear(W, HT, BACK_TOP, BACK_BOT, 90).convert("RGBA")


def body_shadow(im, x0, y0, w, h, radius):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6], radius=radius, fill=(0, 0, 0, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))


def paste_rounded(im, layer, x0, y0, radius, outline, hl=40):
    w, h = layer.size
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(layer, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=rgba(outline, 220), width=2)
    d.rounded_rectangle([x0 + 3, y0 + 3, x0 + w - 4, y0 + h - 4], radius=radius - 3, outline=(255, 255, 255, hl), width=1)


def choc_panel(im, x0, y0, w, h, radius=22):
    body_shadow(im, x0, y0, w, h, radius)
    paste_rounded(im, linear(w, h, CHOC_TOP, CHOC_BOT, 90).convert("RGBA"), x0, y0, radius, CHOC_LINE, hl=22)


def jack_stub(d, x, y, side):
    x0, x1 = (x - 12, x + 2) if side < 0 else (x - 2, x + 12)
    for k in range(6):
        d.rectangle([x0, y - 20 + k * 7, x1, y - 14 + k * 7], fill=rgba(mix((228, 230, 234), (110, 112, 118), abs(k / 5 - 0.35))))
    d.rectangle([x0, y - 20, x1, y + 22], outline=(70, 72, 78, 255), width=1)


def spring_window(r):
    """The round window at the end of the name band: a short spring on cream, behind a chocolate rim."""
    big = r * 2 * SS
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, big - 1, big - 1], fill=rgba(INK))
    inner = big * 0.42
    c = big / 2
    lay = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    lay.paste(radial(big, (250, 244, 228), (214, 200, 170), (0.42, 0.38)), (0, 0), circle_mask(big, inner, c, c))
    im.alpha_composite(lay)
    d = ImageDraw.Draw(im)
    coil(d, c - inner * 1.05, c, c + inner * 1.05, c, big * 0.13, 5.5, rgba(RED), int(SS * 2.2), rgba(mix(RED, BODY, 0.55)))
    m = circle_mask(big, inner, c, c)
    clip = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    clip.paste(im, (0, 0), m)
    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(out).ellipse([0, 0, big - 1, big - 1], fill=rgba(INK))
    out.alpha_composite(clip)
    ImageDraw.Draw(out).ellipse([c - inner, c - inner, c + inner, c + inner], outline=rgba(mix(INK, (0, 0, 0), 0.3)), width=SS * 2)
    return downsample(out, r * 2, r * 2)


def print_tank_ring(d, cx, cy, s):
    """The tank names round the 8-way TANK knob (sweep 270, like the pedal's clock knob)."""
    f = geo(11, 560)
    r = s / 2 + 12
    for k, name in enumerate(TANK_NAMES):
        a = math.radians(-135 + 270 * k / 7)
        x, y = cx + math.sin(a) * r, cy - math.cos(a) * r
        d.line([(cx + math.sin(a) * (s / 2 + 2), cy - math.cos(a) * (s / 2 + 2)),
                (cx + math.sin(a) * (s / 2 + 7), cy - math.cos(a) * (s / 2 + 7))], fill=rgba(INK), width=2)
        sa = math.sin(a)
        anchor = "lm" if sa > 0.2 else ("rm" if sa < -0.2 else "mm")
        tracked(d, (x + (3 if anchor == "lm" else -3 if anchor == "rm" else 0), y - (4 if anchor == "mm" else 0)),
                name.upper(), f, rgba(INK), track=0.6, anchor=anchor)


def draw_face(im, widgets):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    d = ImageDraw.Draw(im, "RGBA")
    for y in (K3Y,):
        jack_stub(d, x0, y, -1)
        jack_stub(d, x0 + w, y, 1)
    body_shadow(im, x0, y0, w, h, 28)
    paste_rounded(im, sparkle(w, h, BODY_HI, BODY_LO), x0, y0, 28, (150, 128, 100))
    d = ImageDraw.Draw(im, "RGBA")
    # column A: the dwell stage, tied by a chocolate line and arcs on the right of its knobs
    cx = cx_of(0)
    for ky, r in ((K1Y, ARC_R), (K2Y, ARC_R), (K3Y, ARC_R - 9)):
        d.arc([cx - r, ky - r, cx + r, ky + r], -42, 42, fill=rgba(INK), width=2)
    lx = cx + ARC_R
    d.line([(lx, K1Y), (lx, K3Y)], fill=rgba(INK), width=2)
    d.line([(cx + ARC_R - 9, K3Y), (lx, K3Y)], fill=rgba(INK), width=2)
    # column C: the springs, tied by a red coil on the left of its knobs
    cx = cx_of(2)
    for ky, r in ((K1Y, ARC_R), (K2Y, ARC_R), (K3Y, ARC_R - 9)):
        d.arc([cx - r, ky - r, cx + r, ky + r], 138, 222, fill=rgba(RED), width=2)
    lx = cx - ARC_R
    big = Image.new("RGBA", (40 * SS, (K3Y - K1Y + 20) * SS), (0, 0, 0, 0))
    coil(ImageDraw.Draw(big), 20 * SS, 10 * SS, 20 * SS, (K3Y - K1Y + 10) * SS, 5.2 * SS, 17, rgba(RED), int(1.8 * SS),
         rgba(mix(RED, BODY, 0.5)))
    im.alpha_composite(downsample(big, 40, K3Y - K1Y + 20), (lx - 20, K1Y - 10))
    d = ImageDraw.Draw(im, "RGBA")
    d.line([(lx, K3Y), (cx - ARC_R + 9, K3Y)], fill=rgba(RED), width=2)
    # printed names under the knobs, the tank ring
    lab, lab_s = geo(17, 540), geo(15, 540)
    for wd in widgets:
        if wd["kind"] == "knob":
            s = wd["size"]
            tracked(d, (wd["cx"], wd["cy"] + s // 2 + NAME_DY), wd["label"], lab if s == KNOB else lab_s, rgba(INK), track=1.2)
            if wd["param"] == "Tank Type":
                print_tank_ring(d, wd["cx"], wd["cy"], s)
    # jack names along the edges
    jf = geo(13, 540)
    for text, side in (("OUT", -1), ("IN", 1)):
        t = rotated_text(text, jf, rgba(INK), track=1.2, ccw=side < 0)
        xx = x0 + 18 if side < 0 else x0 + w - 18 - t.width
        im.alpha_composite(t, (int(xx), int(K3Y - t.height / 2)))
    d = ImageDraw.Draw(im, "RGBA")
    # the name band: SPRINGZ knocked out of chocolate, a red stripe, the spring window
    d.rectangle([BAND_X0, BAND_Y, BAND_X1, BAND_Y + BAND_H - 1], fill=rgba(INK))
    d.rectangle([BAND_X0, BAND_Y + BAND_H + 3, BAND_X1, BAND_Y + BAND_H + 3 + STRIPE_H - 1], fill=rgba(RED))
    tracked(d, (BAND_X0 + 22, BAND_Y + BAND_H / 2 + 1), "SPRINGZ", geo(30, 700), rgba(BODY_HI), track=5.0, anchor="lm")
    cr = 31
    ccx, ccy = BAND_X1 - 52, BAND_Y + BAND_H // 2 + 4
    d.ellipse([ccx - cr - 4, ccy - cr - 4, ccx + cr + 4, ccy + cr + 4], fill=rgba(BODY))
    im.alpha_composite(spring_window(cr), (ccx - cr, ccy - cr))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (cx_of(1) - 26, DCR_Y), "SPRING  REVERB  TANK", geo(12, 540), rgba(INK_SOFT), track=3.6)
    # footswitch names by their LEDs, the line between the footswitches, our mark (crate and GREASYCRATEZ) in the middle
    lf = geo(14, 600)
    tracked(d, (cx_of(0) - 22, LED_Y), "BRIGHT", lf, rgba(INK), track=1.4, anchor="rm")
    tracked(d, (cx_of(2) + 22, LED_Y), "HOLD", lf, rgba(INK), track=1.4, anchor="lm")
    mf, mtr, cs = geo(14, 650), 1.6, 0.6
    mw = sum(d.textlength(ch, font=mf) for ch in "GREASYCRATEZ") + mtr * 11
    cw = 32 * cs
    mx0 = cx_of(1) - (cw + 8 + mw) / 2
    half = (cw + 8 + mw) / 2 + 12
    for xa, xb in ((cx_of(0) + FS // 2 + 10, cx_of(1) - half), (cx_of(1) + half, cx_of(2) - FS // 2 - 10)):
        d.line([(xa, FS_Y), (xb, FS_Y)], fill=rgba(INK_SOFT), width=1)
        for xx in (xa, xb):
            d.ellipse([xx - 2, FS_Y - 2, xx + 2, FS_Y + 2], fill=rgba(INK_SOFT))
    crate_mark(im, mx0, FS_Y - 15 * cs - 1, cs, INK)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (mx0 + cw + 8, FS_Y), "GREASYCRATEZ", mf, rgba(INK), track=mtr, anchor="lm")
    # value pills (the MPC draws the value text on them)
    for wd in widgets:
        if wd["kind"] == "knob":
            pill(im, wd["cx"], wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY, (66, 40, 24, 30))


def pill(im, cx, top, fill, w=96):
    p = Image.new("RGBA", (w * SS, VAL_H * SS), (0, 0, 0, 0))
    ImageDraw.Draw(p).rounded_rectangle([0, 0, w * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=fill)
    im.alpha_composite(downsample(p, w, VAL_H), (int(cx - w / 2), int(top)))


def heading(d, xy, text, anchor="lm", col=AMBER, size=13):
    tracked(d, xy, text, geo(size, 620), rgba(col), track=2.4, anchor=anchor)


def note_lines(d, x, y, lines, step=18, col=CREAM, a=190):
    f = font(FONT_MED, 15)
    for i, t in enumerate(lines):
        d.text((x, y + i * step), t, font=f, fill=rgba(col, a))


def draw_outboard(im):
    choc_panel(im, OUT_X, FACE_Y, OUT_W, FACE_H)
    d = ImageDraw.Draw(im, "RGBA")
    nf = geo(14, 600)
    for cy, name in zip(ROW_CY, ("INPUT", "DUCK", "WIDTH", "OUTPUT")):
        tracked(d, (COLA_CX + COLA_KNOB // 2 + 12, cy - 15), name, nf, rgba(AMBER), track=1.4, anchor="lm")
    for yy in range(26, HT - 20, 7):
        d.ellipse([COLB_X - 12, yy, COLB_X - 10, yy + 2], fill=rgba(CHOC_LINE, 150))
    heading(d, (COLB_X + 2, 30), "THE TANK", col=CREAM)
    heading(d, (COLB_X + 2, 244), "OUTPUT STAGE", col=CREAM)
    note_lines(d, COLB_X + 166, 266, ["Rounds off the peaks", "after the mix."])
    heading(d, (COLB_X + 2, 346), "UNDER YOUR FEET", col=CREAM)
    note_lines(d, COLB_X + 2, 366, ["BRIGHT runs the tank at twice the rate:", "more sparkle above 5 kHz, twice the CPU.",
                                    "HOLD freezes the springs, input muted.", "SHAKE: moving it rattles the tank;",
                                    "where it rests does nothing."], step=19)
    heading(d, (COLB_X + 2, 496), "MORE", col=CREAM)
    note_lines(d, COLB_X + 2, 516, ["HIDDEN   filter, LFO, envelope", "MATRIX   three mod slots and the amp",
                                    "BENT       the tank, abused"], step=19)


def draw_pedal_tab(widgets):
    im = backdrop()
    draw_face(im, widgets)
    draw_outboard(im)
    return im


def print_dark_knob(im, wd):
    d = ImageDraw.Draw(im, "RGBA")
    cx, cy, s = wd["cx"], wd["cy"], wd["size"]
    r = s / 2
    for k in range(11):                         # a fine tick ring
        a = math.radians(-150 + 300 * k / 10)
        major = k in (0, 5, 10)
        p0 = (cx + math.sin(a) * (r + 4), cy - math.cos(a) * (r + 4))
        p1 = (cx + math.sin(a) * (r + (10 if major else 8)), cy - math.cos(a) * (r + (10 if major else 8)))
        d.line([p0, p1], fill=rgba(CREAM, 200 if major else 110), width=2 if major else 1)
    tracked(d, (cx, cy + r + NAME_DY + 1), wd["label"], geo(15, 600), rgba(CREAM), track=1.4)
    pill(im, cx, cy - r + s + PILL_DY, rgba(PILL_BG, 235), w=104)


def draw_hidden_tab(widgets):
    im = backdrop()
    titles = ("FILTER", "LFO", "ENVELOPE")
    for c in range(3):
        choc_panel(im, HID_X[c], FACE_Y, HID_W, FACE_H)
    d = ImageDraw.Draw(im, "RGBA")
    for c in range(3):
        heading(d, (HID_X[c] + 100, 30), titles[c], anchor="mm", size=15)
    for wd in widgets:
        if wd["kind"] == "knob":
            print_dark_knob(im, wd)
    d = ImageDraw.Draw(im, "RGBA")
    x = [HID_X[c] + 206 for c in range(3)]
    heading(d, (x[0], 82), "ROUTE", col=CREAM, size=12)
    heading(d, (x[0], 220), "MIDDLE", col=CREAM, size=12)
    note_lines(d, x[0], 330, ["PRE filters what goes into the", "springs, POST filters the wet.", "",
                              "BLEND sweeps low-pass through", "the middle to high-pass.", "",
                              "STEREO offsets the right", "channel's cutoff (semitones)."])
    heading(d, (x[1], 82), "WAVE", col=CREAM, size=12)
    note_lines(d, x[1], 330, ["TIME: 0.1 s, 1 s and 10 s run", "free; 1/32 to 4/1 follow the", "MPC's tempo.", "",
                              "RATE scales the time from", "x0.25 to x4."])
    heading(d, (x[2], 82), "MODE", col=CREAM, size=12)
    heading(d, (x[2], 242), "FOLLOWS", col=CREAM, size=12)
    note_lines(d, x[2], 352, ["EF follows the level.", "AD and AR fire on hits", "over THRESHOLD; CYC loops.", "",
                              "IN listens to the input,", "OUT to the plugin's output."])
    return im


def draw_matrix_tab(widgets):
    im = backdrop()
    for c in range(4):
        choc_panel(im, MTX_X[c], FACE_Y, MTX_W, FACE_H)
    d = ImageDraw.Draw(im, "RGBA")
    for c, t in enumerate(("SLOT 1", "SLOT 2", "SLOT 3", "AMP")):
        heading(d, (MTX_X[c] + MTX_W // 2, 34), t, anchor="mm", size=15)
        heading(d, (MTX_X[c] + MTX_W // 2, 62), "SOURCE", anchor="mm", col=CREAM, size=11)
    for wd in widgets:
        if wd["kind"] == "knob":
            print_dark_knob(im, wd)
    d = ImageDraw.Draw(im, "RGBA")
    heading(d, (MTX_X[3] + MTX_W // 2, TARGET_Y - 66), "APPLIES TO", anchor="mm", col=CREAM, size=11)
    f = font(FONT_MED, 15)
    for c, t in enumerate(("source  ·  depth  ·  target", "16 targets per slot", "double-tap a knob for the list",
                           "level of the input or output")):
        d.text((MTX_X[c] + MTX_W // 2, 588), t, font=f, fill=rgba(CREAM, 170), anchor="mm")
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", handle="Data"):
    return Obj([("version", 1),
                ("textStyle", obj(("version", 1),
                                  ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                                  ("colour", colour), ("justification", just), ("case", "Original"))),
                ("type", kind), ("handleName", handle)])


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay="knob overlay"):
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", overlay),
            action("Enter Pressed", "Show Overlay", "Data", overlay)]


def knob_cell(wd):
    """(name, width, height, definition, origin) of a knob cell."""
    s = wd["size"]
    if wd["kind"] == "knob":
        w, h = wd["w"], s + PILL_DY + VAL_H
        pw = 96 if wd["theme"] == "face" else 104
        col = INK if wd["theme"] == "face" else CREAM
        kids = [focus_child(w, h, INK if wd["theme"] == "face" else AMBER),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "%d 0 %d %d" % ((w - s) // 2, s, s),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(col), 20.0), "%d %d %d %d" % ((w - pw) // 2, s + PILL_DY, pw, VAL_H),
                      "No", "Show", "Always")]
        name = "cell_%s_%d_%d_%s" % (wd["theme"], s, w, wd["strip"].split(".")[0])
        return name, w, h, component_definition(acts(), kids, "00000000"), (wd["cx"] - w // 2, wd["cy"] - s // 2)
    w, h = 194, s
    kids = [focus_child(w, h, AMBER),
            entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "0 0 %d %d" % (s, s), "No", "Show", "Always"),
            entry("value", "Label", label("Value", argb(CREAM), 20.0, just="left verticallyCentred"),
                  "%d %d %d %d" % (s + 12, s // 2 + 2, w - s - 12, VAL_H), "No", "Show", "Always")]
    return "cell_side", w, h, component_definition(acts(), kids, "00000000"), (wd["cx"] - s // 2, wd["cy"] - s // 2)


def lever_def(strip, size, frames):
    kids = [focus_child(size, size, AMBER),
            entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (size, size),
                  "No", "Show", "Always")]
    return component_definition([action("Mouse Down", "Q-Link", "Data", "")], kids, "00000000")


def when_handles(when):
    return ["IndexedEnabling/%d/%d/%s" % (i, n, H(p)) for p, i, n in when]


def children_for(widgets, defs, assets):
    ch = []
    for wd in widgets:
        k = wd["kind"]
        p = wd.get("param")
        remap = [("Data", H(p))] if p else []
        if k in ("knob", "sknob"):
            name, w, h, cd, (x, y) = knob_cell(wd)
            defs[name] = cd
            ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=remap))
        elif k == "lever":
            s = wd["size"]
            name = "lever_%s" % wd["strip"].split(".")[0]
            defs[name] = lever_def(wd["strip"], s, wd["frames"])
            ch.append(entry(p + " lever", name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "Yes", "Hide", "Always", remap=remap))
        elif k in ("legend", "pill"):
            bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "stomp":
            s = wd["size"]
            ch.append(entry(p + " stomp", "Button", button_data("stomp_on.png", "stomp_off.png", 1, 1),
                            "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always", remap=remap))
        elif k == "led":
            s = wd["size"]
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "led_strip.png"),
                        ("numFrames", 2), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s),
                            "No", "Hide", "Always", remap=remap))
        elif k == "image":
            img = obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", wd["img"]))
            a = assets[wd["img"]]
            inv = when_handles(wd["when"])
            ch.append(entry(wd["img"].split(".")[0], "Image", img, "%d %d %d %d" % (wd["x"], wd["y"], a.width, a.height), "No",
                            "Hide" if inv else "Show", "Always", invalidating=inv or None))
    return ch


PAGES = [("PEDAL", "bg_pedal.png", face_widgets, 4), ("HIDDEN", "bg_hidden.png", hidden_widgets, 3),
         ("MATRIX", "bg_matrix.png", matrix_widgets, 4)]
QCOLS = {"PEDAL": PEDAL_COLS, "HIDDEN": HIDDEN_COLS, "MATRIX": MATRIX_COLS}


def build_tui(assets):
    defs = {}
    tabs = []
    for fk, (name, bg, wf, nc) in enumerate(PAGES):
        wg = wf()
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(wg, defs, assets), BG_ARGB, bg_image=bg)),
                        ("qlinkBoundsData", qrects(wg, nc))))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", len(PAGES)), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, BG_ARGB, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    all_defs = list(defs.items()) + list(bdefs.items())
    all_defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), BG_ARGB)))
    replacements = [obj(("key", H(n)), ("value", list(ch))) for n, ch in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in all_defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def qmap_cols(cols):
    """Column banks (Bank Direction "Column"): column c, read top to bottom, is Q-Links 13+c, 9+c, 5+c, 1+c."""
    m = {}
    for c, params in enumerate(cols):
        for r, p in enumerate(params):
            m[13 + c - 4 * r] = P[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


def qmap_rows(rows):
    m = {}
    for r, params in enumerate(rows):
        for c, p in enumerate(params):
            m[13 + c - 4 * r] = P[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


def build_qlinks():
    entries = [obj(("Tab", k + 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(QCOLS[name])))
               for k, (name, _, _, _) in enumerate(PAGES)]
    entries.append(obj(("Tab", len(PAGES) + 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                       ("Q-Links", qmap_rows(bent_board.qlink_rows(bent_spec.SPEC)))))
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", qmap_cols(PEDAL_COLS)))


# ------------------------------------------------------------------------------------------------------------------
# Previews: every parameter at its default (the plugin's own display text from build/params.json)
# ------------------------------------------------------------------------------------------------------------------
def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def idx_of(params, p, n):
    return int(round(params[p]["default"] * (n - 1)))


def render_preview(bg, widgets, assets, params, rects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        k, p = wd["kind"], wd.get("param")
        if k in ("knob", "sknob"):
            s, n = wd["size"], wd.get("frames", 127)
            im.alpha_composite(frame(assets[wd["strip"]], idx_of(params, p, n), n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            txt = params[p]["display"]
            if k == "knob":
                col = INK if wd["theme"] == "face" else CREAM
                tracked(d, (wd["cx"], wd["cy"] - s // 2 + s + PILL_DY + VAL_H / 2), txt, vf, rgba(col), track=0.4)
            else:
                d.text((wd["cx"] + s // 2 + 12, wd["cy"] + 2), txt, font=vf, fill=rgba(CREAM))
        elif k == "lever":
            s, n = wd["size"], wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], idx_of(params, p, n), n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k in ("legend", "pill"):
            on = idx_of(params, p, wd["n"]) == wd["idx"] if wd["n"] > 1 else params[p]["default"] >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "stomp":
            s = wd["size"]
            im.alpha_composite(assets["stomp_on.png" if params[p]["default"] >= 0.5 else "stomp_off.png"],
                               (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets["led_strip.png"], int(params[p]["default"] >= 0.5), 2), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "image":
            if all(idx_of(params, q, n) == i for q, i, n in wd["when"]):
                im.alpha_composite(assets[wd["img"]], (wd["x"], wd["y"]))
    for q in rects:
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))
    return {p["name"]: p for p in params}


def check_layout():
    """Fails on overlapping touch areas, controls off the page, a control cut by a Q-Link frame, a Q-Link control
    outside its own column's frame, or a Q-Link map that does not match the widgets' columns."""
    problems = []
    for name, _, wf, nc in PAGES:
        wg = wf()
        rects = [tuple(map(int, q.split())) for q in qrects(wg, nc)]
        boxes = []
        for wd in wg:
            b = box(wd)
            if b is None:
                continue
            if b[0] < 0 or b[1] < 0 or b[2] > W or b[3] > HT:
                problems.append("%s: %s %s runs off the page %s" % (name, wd["kind"], wd.get("param"), b))
            for ob, op in boxes:
                if b[0] < ob[2] and ob[0] < b[2] and b[1] < ob[3] and ob[1] < b[3] and wd["kind"] != "led":
                    problems.append("%s: %s %s overlaps %s" % (name, wd["kind"], wd.get("param"), op))
            boxes.append((b, wd.get("param")))
            for (x, y, w, h) in rects:
                inside = b[0] >= x and b[2] <= x + w and b[1] >= y and b[3] <= y + h
                apart = b[2] <= x or b[0] >= x + w or b[3] <= y or b[1] >= y + h
                if not inside and not apart:
                    problems.append("%s: %s %s is cut by the Q-Link frame %s" % (name, wd["kind"], wd.get("param"), (x, y, w, h)))
        for c, params in enumerate(QCOLS[name]):
            if len(params) > 4:
                problems.append("%s: Q-Link column %d has more than four controls" % (name, c + 1))
            for p in params:
                hits = [wd for wd in wg if wd.get("param") == p and wd["kind"] in ("knob", "sknob", "lever", "stomp")]
                if not hits:
                    problems.append("%s: %s is on the Q-Links but not on the page" % (name, p))
                for wd in hits:
                    if wd["col"] != c:
                        problems.append("%s: %s is drawn in column %s, mapped to column %d" % (name, p, wd["col"], c + 1))
        for (x, y, w, h), (x2, y2, w2, h2) in zip(rects, rects[1:]):
            if x + w > x2 and y < y2 + h2 and y2 < y + h:
                problems.append("%s: Q-Link frames overlap" % name)
    if problems:
        sys.exit("make_skin: layout problems:\n  " + "\n  ".join(problems))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--screenshot")
    a = ap.parse_args()
    params = check_params(a.params)
    check_layout()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_84.png", knob_strip(KNOB))
    save("knob_66.png", knob_strip(KSMALL))
    save("knob_tank.png", knob_strip(KSMALL, frames=8, sweep=270.0))
    save("knob_76.png", knob_strip(DKNOB))
    save("knob_70.png", knob_strip(COLA_KNOB))
    save("tog3.png", toggle_strip(TOG, [-1, 0, 1]))
    save("tog2.png", toggle_strip(TOG, [-1, 1]))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_strip.png", led_strip(LED))
    for k in range(8):
        save("tank_%d.png" % k, tank_window(k))
    for _, _, wf, _ in PAGES:
        for wd in wf():
            if wd["kind"] == "legend" and wd["img"] + "_on.png" not in assets:
                for on in (0, 1):
                    save(wd["img"] + ("_on.png" if on else "_off.png"), legend_button(wd["text"], on, wd["w"], wd["h"]))
            elif wd["kind"] == "pill" and wd["img"] + "_on.png" not in assets:
                for on in (0, 1):
                    save(wd["img"] + ("_on.png" if on else "_off.png"), pill_button(wd["text"], on, wd["w"], wd["h"], wd.get("glyph")))
    bgs = {"PEDAL": draw_pedal_tab(face_widgets()), "HIDDEN": draw_hidden_tab(hidden_widgets()),
           "MATRIX": draw_matrix_tab(matrix_widgets())}
    for name, bg, _, _ in PAGES:
        bgs[name].convert("RGB").save(os.path.join(a.out, bg), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui(assets)) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for n in os.listdir(a.preview):
            if n.endswith(".png"):
                os.remove(os.path.join(a.preview, n))
        for name, _, wf, nc in PAGES:
            wg = wf()
            render_preview(bgs[name], wg, assets, params, qrects(wg, nc)).convert("RGB").save(
                os.path.join(a.preview, "%s - %s.png" % (PRODUCT, name)))
            clean = render_preview(bgs[name], wg, assets, params).convert("RGB")
            clean.save(os.path.join(a.preview, "%s - %s (clean).png" % (PRODUCT, name)))
            if name == "PEDAL" and a.screenshot:
                os.makedirs(os.path.dirname(os.path.abspath(a.screenshot)), exist_ok=True)
                clean.save(a.screenshot)
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "%s - BENT.png" % PRODUCT))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
