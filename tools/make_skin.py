#!/usr/bin/env python3
"""Springz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

1.5.0: the pedal as a 3D object on a butcher-block desk (handbook pedal-3d-process.md and desk-and-margins.md).
tools/chassis/pedal.png is a path-traced plate (tools/render_pedal.py, Blender; the print is tools/face_paint.py): the
1.3.0 face on an ivory metal-flake enclosure with nine aluminium-and-cream knobs, two chrome footswitches, lamp
bezels, a chrome spring window with a real little spring and side jacks. tools/chassis/desk.png is the desk under the
same lights. The plates and anchors.json are checked in, so this script needs only Pillow.
The 1.2.0 amp-panel skin is kept in tools/legacy/ (renders in docs/legacy-skin-1.2.0/).

Four tabs (function keys):
  PEDAL   the pedal on the left (live: the nine knob pointers, the two footswitches and their lamps) and the dark
          chocolate deck beside it, which carries the four Q-Link columns:
            column A  DWELL, TONE, SHAKE, BRIGHT     column B  MIX, DECAY, TANK (+ SOFT CLIP, touch only)
            column C  TENSION, DRIP, COUPLING, HOLD  column D  INPUT, DUCK, WIDTH, OUTPUT
          and, touch only, a window that draws the chosen tank's springs, with short notes.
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

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
sys.path.insert(0, HERE)
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face_geom as G  # noqa: E402  the pedal's geometry, shared with the painter and the 3D bake
import gc_mark     # noqa: E402,F401  the Greasy.wtf mark: on the pedal's print (face_paint.py) and the BENT legend

CHASSIS = os.path.join(HERE, "chassis")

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
# Geometry. The PEDAL page: the plate (pedal.png) on the desk, the deck to its right.
# ------------------------------------------------------------------------------------------------------------------
MARGIN, GAP = 26, 22                  # wood round the deck; between the pedal and the deck (desk-and-margins.md)
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCHORS = json.load(_f)
with Image.open(os.path.join(CHASSIS, "pedal.png")) as _p:
    PEDAL_RIGHT = _p.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()[2]

PX, PY = PEDAL_RIGHT + GAP, MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
COL_W, COL_GAP = 124, 6
COL_X = [PX + 10 + (COL_W + COL_GAP) * c for c in range(4)]      # the four cards
COL_CX = [x + COL_W // 2 for x in COL_X]
ROW_TOP = [PY + 50 + 128 * r for r in range(4)]
DKNOB_PEDAL = 70                      # the deck's knobs on PEDAL
CELL_W = 112
SIDE_X = COL_X[3] + COL_W + 10        # the tank window and notes (touch only)
SIDE_W = PX + PW - 10 - SIDE_X
TW_X, TW_Y, TW_W, TW_H = SIDE_X, PY + 46, SIDE_W, 150
NAME_DY, PILL_DY = 12, 24             # printed name centre / value pill top, below the knob's bottom edge
VAL_H = 22
QPAD = 10
PEDAL_QPAD = 6                        # the deck's cards sit 6 px apart
TOG, LEG_W, LEG_H = 62, 48, 58        # LEG_W is the touch width; the printed pill inside it stays LEG_INK wide
LEG_INK = 20
DKNOB = 76                            # knobs on the HIDDEN and MATRIX pages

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


# ------------------------------------------------------------------------------------------------------------------
# The live parts over the pedal plate: knob pointers, lamps (the knobs, switches and bezels themselves are rendered)
# ------------------------------------------------------------------------------------------------------------------
def face_anchor(name):
    """(integer centre, the two cap axes on screen, the centre's sub-pixel rest) of a pedal knob."""
    a = ANCHORS["knobs"][name]
    c = a["c"]
    centre = (int(round(c[0])), int(round(c[1])))
    return (centre, (a["ex"][0] - c[0], a["ex"][1] - c[1]), (a["ey"][0] - c[0], a["ey"][1] - c[1]),
            (c[0] - centre[0], c[1] - centre[1]))


def ptr_size(name):
    ex = face_anchor(name)[1]
    return 2 * int(math.ceil(math.hypot(*ex))) + 8


def pointer_strip(name, frames=127, sweep=300.0):
    """The chocolate pointer line lying on the rendered cream cap, in the cap's own perspective: clockwise angle a from
    12 o'clock is sin(a) along the cap's x axis plus cos(a) along its far (y) axis. A pale lip below it reads as cut in."""
    _, ex, ey, off = face_anchor(name)
    size = ptr_size(name)
    big = size * SS
    c = (big / 2 + off[0] * SS, big / 2 + off[1] * SS)
    width = max(3.6, math.hypot(*ex) * 0.19) * SS
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        ux, uy = math.sin(ang) * ex[0] + math.cos(ang) * ey[0], math.sin(ang) * ex[1] + math.cos(ang) * ey[1]
        p0 = (c[0] + ux * 0.14 * SS, c[1] + uy * 0.14 * SS)
        p1 = (c[0] + ux * 0.90 * SS, c[1] + uy * 0.90 * SS)
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for dy, col in ((SS * 1.2, (255, 252, 240, 210)), (0, rgba(INK))):
            d.line([(p0[0], p0[1] + dy), (p1[0], p1[1] + dy)], fill=col, width=int(width))
            for p in (p0, p1):
                d.ellipse([p[0] - width / 2, p[1] + dy - width / 2, p[0] + width / 2, p[1] + dy + width / 2], fill=col)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


LAMP = 40


def lamp_img(size, r, on):
    """The domed red lens inside a rendered bezel; lit, it glows onto the enamel."""
    big = size * SS
    c = big / 2
    r *= SS
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (255, 40, 24, 0))
        ImageDraw.Draw(glow).ellipse([c - r * 1.9, c - r * 1.9, c + r * 1.9, c + r * 1.9], fill=(255, 40, 24, 190))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(r * 0.55)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - r * 0.86, c - r * 0.86, c + r * 0.86, c + r * 0.86], fill=(255, 62, 40, 255) if on else (104, 30, 22, 255),
              outline=(60, 14, 10, 255), width=SS)
    if on:
        d.ellipse([c - r * 0.46, c - r * 0.46, c + r * 0.46, c + r * 0.46], fill=(255, 190, 150, 255))
    d.ellipse([c - r * 0.52, c - r * 0.60, c - r * 0.06, c - r * 0.24], fill=(255, 255, 255, 190 if on else 130))
    return downsample(im, size, size)


def lamp_strip(name):
    r = ANCHORS["leds"][name]["r"]
    strip = Image.new("RGBA", (LAMP, LAMP * 2), (0, 0, 0, 0))
    strip.paste(lamp_img(LAMP, r, False), (0, 0))
    strip.paste(lamp_img(LAMP, r, True), (0, LAMP))
    return strip


def key_tile(title, sub, on, w, h):
    """A deck key standing for a footswitch (or SOFT CLIP): a raised chocolate tile with a lamp; on = amber."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    sh = Image.new("RGBA", big.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([2 * SS, 5 * SS, (w - 1) * SS, (h - 1) * SS], radius=14 * SS, fill=(0, 0, 0, 170))
    big = Image.alpha_composite(big, sh.filter(ImageFilter.GaussianBlur(2.5 * SS)))
    body = linear(w * SS, h * SS, (246, 186, 100) if on else (86, 60, 42), (214, 138, 54) if on else (48, 32, 22), 90)
    m = Image.new("L", big.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([SS, SS, (w - 2) * SS, (h - 5) * SS], radius=13 * SS, fill=255)
    big.paste(body, (0, 0), m)
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, (w - 2) * SS, (h - 5) * SS], radius=13 * SS,
                        outline=(255, 232, 190, 255) if on else (140, 108, 80, 255), width=SS)
    cx, ly, r = (w - 1) * SS / 2, 22 * SS, 8 * SS
    if on:
        glow = Image.new("RGBA", big.size, (255, 50, 30, 0))
        ImageDraw.Draw(glow).ellipse([cx - r * 1.8, ly - r * 1.8, cx + r * 1.8, ly + r * 1.8], fill=(255, 50, 30, 190))
        big = Image.alpha_composite(big, glow.filter(ImageFilter.GaussianBlur(r * 0.5)))
        d = ImageDraw.Draw(big)
    d.ellipse([cx - r, ly - r, cx + r, ly + r], fill=(255, 70, 44, 255) if on else (92, 30, 22, 255), outline=(30, 16, 10, 255),
              width=int(SS * 2))
    d.ellipse([cx - r * 0.45, ly - r * 0.55, cx, ly - r * 0.12], fill=(255, 255, 255, 190 if on else 110))
    ink = rgba(CHOC_BOT) if on else rgba(CREAM)
    tracked(d, (cx, 53 * SS), title, geo((18 if len(title) <= 6 else 14) * SS, 700), ink, track=SS * 1.0)
    tracked(d, (cx, 79 * SS), sub, font(FONT_MED, 16 * SS), rgba(CHOC_BOT) if on else rgba(AMBER), track=SS * 0.6)
    return downsample(big, w, h)


def legend_button(text, on, w, h, size=12):
    """A toggle legend on a dark page, printed rotated (reads bottom to top); selected = an amber pill."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    if on:
        x0 = (w - LEG_INK) * SS // 2
        ImageDraw.Draw(big).rounded_rectangle([x0 + SS, SS, x0 + LEG_INK * SS - SS, h * SS - SS], radius=(LEG_INK * SS) // 2 - SS,
                                              fill=rgba(AMBER, 245))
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


# --- the tank window (deck): the chosen tank's springs, one image per tank type -------------------------------------
TANKS = [  # name, spring lanes (groups), split, pan width, two caption lines
    ("CLASSIC", [2], True, 1.00, "2 SPLIT SPRINGS", "33 / 41 ms"),
    ("DENSE", [3], False, 0.80, "3 SPRINGS", "33 / 37 / 41 ms"),
    ("OPEN", [3], True, 1.00, "3 SPLIT SPRINGS", "35.5 / 40 / 44.5 ms"),
    ("DUO", [2, 2], True, 1.00, "2 × CLASSIC", "TRUE STEREO"),
    ("MICRO", [2], False, 0.62, "2 SPRINGS", "21 / 25.5 ms"),
    ("SINGLE", [1], False, 1.00, "1 LONG SPRING", "48 ms  ·  MONO"),
    ("ECHO", [2], True, 0.76, "2 SPLIT SPRINGS", "26 / 30.5 ms"),
    ("TOWER", [2, 2], True, 1.00, "4 LONG SPRINGS", "52-71 ms  ·  STEREO"),
]


def tank_window(k):
    name, groups, split, wfac, cap1, cap2 = TANKS[k]
    w, h = TW_W, TW_H
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=10 * SS, fill=(18, 11, 7, 255), outline=rgba(CHOC_LINE), width=SS)
    # the pan
    pan_h = 84
    pw = int((w - 16) * wfac)
    px0 = (w - pw) // 2
    py0 = 8
    pan = linear(pw * SS, pan_h * SS, (190, 186, 178), (120, 116, 110), 90).convert("RGBA")
    pm = Image.new("L", pan.size, 0)
    ImageDraw.Draw(pm).rounded_rectangle([0, 0, pan.width - 1, pan.height - 1], radius=6 * SS, fill=255)
    big.paste(pan, (px0 * SS, py0 * SS), pm)
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([px0 * SS, py0 * SS, (px0 + pw) * SS, (py0 + pan_h) * SS], radius=6 * SS, outline=(70, 66, 62, 255), width=SS)
    d.rounded_rectangle([(px0 + 4) * SS, (py0 + 4) * SS, (px0 + pw - 4) * SS, (py0 + pan_h - 4) * SS], radius=4 * SS,
                        fill=(58, 54, 50, 255))
    # transducers at both ends
    tw_ = 14
    for tx in (px0 + 5, px0 + pw - 5 - tw_):
        d.rounded_rectangle([tx * SS, (py0 + 8) * SS, (tx + tw_) * SS, (py0 + pan_h - 8) * SS], radius=3 * SS, fill=(28, 24, 22, 255))
        for yy in range(py0 + 14, py0 + pan_h - 12, 4):
            d.line([((tx + 3) * SS, yy * SS), ((tx + tw_ - 3) * SS, yy * SS)], fill=(184, 112, 52, 255), width=int(1.4 * SS))
    # springs
    lanes = sum(groups) + (len(groups) - 1)
    xa, xb = px0 + 5 + tw_, px0 + pw - 5 - tw_
    inner_top, inner_h = py0 + 11, pan_h - 22
    lane = 0
    for n in groups:
        for _ in range(n):
            yy = inner_top + inner_h * (lane + 0.5) / lanes
            r = min(6.0, inner_h / lanes * 0.42)
            turns = (xb - xa) / (r * 1.25)
            if split:
                mid = (xa + xb) / 2
                for a0, a1 in ((xa, mid - 3), (mid + 3, xb)):
                    coil(d, a0 * SS, yy * SS, a1 * SS, yy * SS, r * SS, turns / 2, (232, 230, 226, 255), int(1.2 * SS), (128, 124, 120, 255))
                d.ellipse([(mid - 3) * SS, (yy - 3) * SS, (mid + 3) * SS, (yy + 3) * SS], fill=(214, 168, 84, 255))
            else:
                coil(d, xa * SS, yy * SS, xb * SS, yy * SS, r * SS, turns, (232, 230, 226, 255), int(1.2 * SS), (128, 124, 120, 255))
            lane += 1
        lane += 1
    # caption
    tracked(d, (w * SS / 2, (h - 45) * SS), name, geo(16 * SS, 700), rgba(AMBER), track=2.4 * SS)
    f = font(FONT_SEMI, 15 * SS)
    tracked(d, (w * SS / 2, (h - 27) * SS), cap1, f, rgba(CREAM, 230), track=0.8 * SS)
    tracked(d, (w * SS / 2, (h - 11) * SS), cap2, f, rgba(CREAM, 230), track=0.8 * SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Layout tables
# ------------------------------------------------------------------------------------------------------------------
def knob(p, cx, cy, size, strip, col, frames=127, w=150, label=None):
    return dict(kind="knob", param=p, cx=cx, cy=cy, size=size, strip=strip, frames=frames, col=col, w=w,
                label=label or p.upper())


DECK_TITLES = ("DWELL", "REVERB", "SPRINGS", "OUTBOARD")
KEYS = {"Bright": ("BRIGHT", "tank 2x"), "Hold": ("HOLD", "freeze"), "Soft Clip": ("SOFT CLIP", "output")}


def key_widget(p, c, col):
    return dict(kind="key", param=p, x=COL_CX[c] - 54, y=ROW_TOP[3] + 8, w=108, h=108,
                img="key_" + p.lower().replace(" ", ""), col=col)


def face_widgets():
    """PEDAL tab: the live parts over the pedal plate (no Q-Link column of their own), then the deck."""
    wg = []
    for name in G.KNOBS:
        cx, cy = face_anchor(name)[0]
        tank = name == "Tank Type"
        r = G.KNOBS[name][2]
        wg.append(dict(kind="ptr", param=name, cx=cx, cy=cy, size=2 * r - (4 if r == G.R_BIG else 0),
                       strip="ptr_%s.png" % name.lower().replace(" ", ""), frames=8 if tank else 127, col=None))
    for name in ("Bright", "Hold"):
        x0, y0, x1, y1 = ANCHORS["footswitch"][name]
        wg.append(dict(kind="foot", param=name, x=int(x0), y=int(y0), w=int(round(x1 - x0)), h=int(round(y1 - y0)), col=None))
        lx, ly = ANCHORS["leds"][name]["c"]
        wg.append(dict(kind="lamp", param=name, x=int(round(lx)) - LAMP // 2, y=int(round(ly)) - LAMP // 2,
                       img="lamp_%s.png" % name.lower(), col=None))
    for c, params in enumerate(PEDAL_COLS):
        for r, p in enumerate(params):
            if p in KEYS:
                wg.append(key_widget(p, c, c))
                continue
            tank = p == "Tank Type"
            wg.append(knob(p, COL_CX[c], ROW_TOP[r] + 4 + DKNOB_PEDAL // 2, DKNOB_PEDAL,
                           "knob_tank.png" if tank else "knob_70.png", c, frames=8 if tank else 127, w=CELL_W,
                           label="TANK" if tank else None))
    wg.append(key_widget("Soft Clip", 1, None))
    for k in range(8):
        wg.append(dict(kind="image", img="tank_%d.png" % k, x=TW_X, y=TW_Y, when=[("Tank Type", k, 8)], col=None))
    return wg


# HIDDEN: three panels; knobs in the left part of each (the Q-Link column), keys on the right (touch only)
HID_X = [22, 438, 854]
HID_W = 404
HID_ROWS = [102, 238, 374, 510]


def hidden_widgets():
    wg = []
    cols = (["Cutoff", "Resonance", "Flt Blend", "Flt Stereo"], ["LFO Time", "LFO Rate", "LFO Wave"],
            ["Attack", "Release", "Threshold"])
    labels = {"Flt Blend": "BLEND", "Flt Stereo": "STEREO", "LFO Time": "TIME", "LFO Rate": "RATE", "LFO Wave": "WAVE"}
    for c, ps in enumerate(cols):
        cx = HID_X[c] + 96
        for p, cy in zip(ps, HID_ROWS):
            wg.append(knob(p, cx, cy, DKNOB, "knob_76.png", c, label=labels.get(p)))
    kx = [HID_X[c] + 198 for c in range(3)]

    def keys(p, names, x, y, w, h, gap, per_row, glyphs=False):
        for k, t in enumerate(names):
            r, cc = divmod(k, per_row)
            wg.append(dict(kind="pill", param=p, idx=k, n=len(names), x=x + cc * (w + gap), y=y + r * (h + 10), w=w, h=h,
                           img="pill_%s_%d" % (p.lower().replace(" ", ""), k), text=t, col=None,
                           glyph=k if glyphs else None))
    keys("Flt Route", ["PRE", "POST"], kx[0], 96, 88, 48, 10, 2)
    keys("Flt Mid", ["NOTCH", "BP"], kx[0], 234, 88, 48, 10, 2)
    keys("LFO Wave", [""] * 8, kx[1], 96, 88, 48, 10, 2, glyphs=True)
    keys("Env Mode", ["EF", "AD", "AR", "CYC"], kx[2], 96, 88, 48, 10, 2)
    keys("Env Source", ["IN", "OUT"], kx[2], 234 + 22, 88, 48, 10, 2)
    return wg


HIDDEN_COLS = [["Cutoff", "Resonance", "Flt Blend", "Flt Stereo"], ["LFO Time", "LFO Rate", "LFO Wave"],
               ["Attack", "Release", "Threshold"]]

# MATRIX: four panels, one Q-Link column each: source lever, depth, target
MTX_X = [22 + 312 * c for c in range(4)]
MTX_W = 300
LEVER_Y, MLEG_Y = 112, 146
DEPTH_Y, TARGET_Y = 290, 456


def matrix_widgets():
    wg = []
    for c, slot in enumerate(("M1", "M2", "M3", "AM")):
        cx = MTX_X[c] + MTX_W // 2
        wg.append(dict(kind="lever", param=slot + " Source", cx=cx, cy=LEVER_Y, size=TOG, strip="tog3.png", frames=3, col=c))
        for k, t in enumerate(("OFF", "LFO", "ENV")):
            wg.append(dict(kind="legend", param=slot + " Source", idx=k, n=3, x=cx - 3 * LEG_W // 2 + k * LEG_W, y=MLEG_Y, w=LEG_W, h=LEG_H,
                           img="lg_%ssrc_%d" % (slot.lower(), k), text=t, col=c))
        wg.append(knob(slot + " Depth", cx, DEPTH_Y, DKNOB, "knob_76.png", c, label="DEPTH"))
        if slot == "AM":
            ty = TARGET_Y - 24
            wg.append(dict(kind="lever", param="AM Target", cx=cx, cy=ty, size=TOG, strip="tog2.png", frames=2, col=c))
            for k, t in enumerate(("INPUT", "OUTPUT")):
                wg.append(dict(kind="legend", param="AM Target", idx=k, n=2, x=cx - LEG_W + k * LEG_W, y=ty + 34, w=LEG_W, h=70,
                               img="lg_amtgt_%d" % k, text=t, col=c))
        else:
            wg.append(knob(slot + " Target", cx, TARGET_Y, DKNOB, "knob_76.png", c, label="TARGET"))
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
    if k in ("lever", "ptr"):
        s = wd["size"]
        return (wd["cx"] - s // 2, wd["cy"] - s // 2, wd["cx"] + s // 2, wd["cy"] + s // 2)
    if k in ("legend", "pill", "key", "foot"):
        return (wd["x"], wd["y"], wd["x"] + wd["w"], wd["y"] + wd["h"])
    return None


def qrects(widgets, ncols):
    """One frame per Q-Link column, fitted around everything in that column with the same padding on every side."""
    pad = PEDAL_QPAD if any(wd["kind"] == "ptr" for wd in widgets) else QPAD
    out = []
    for c in range(ncols):
        bs = [box(wd) for wd in widgets if wd.get("col") == c and box(wd)]
        x0, y0 = min(b[0] for b in bs) - pad, min(b[1] for b in bs) - pad
        x1, y1 = max(b[2] for b in bs) + pad, max(b[3] for b in bs) + pad
        out.append("%d %d %d %d" % (x0, y0, x1 - x0, y1 - y0))
    return out


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds: the desk (chassis/desk.png), dark chocolate sheets lying on it, the pedal plate
# ------------------------------------------------------------------------------------------------------------------
def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (render_pedal.py --desk)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def choc_panel(im, x0, y0, w, h, radius=18):
    """A dark chocolate anodised sheet lying on the desk: a tight contact shadow and a wider soft one thrown right and
    down like the pedal's, a light top-left edge and a shaded lip on the right and bottom."""
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 125)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((16, 8, 3, alpha), (x0 + dx, y0 + dy), m)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    sheet = linear(w, h, CHOC_TOP, CHOC_BOT, 90).convert("RGBA")
    rnd = random.Random(x0)                                             # a fine anodised grain, the same every build
    grain = Image.frombytes("L", (w, h), bytes(125 + rnd.randrange(7) for _ in range(w * h)))
    rgb = ImageChops.add(sheet.convert("RGB"), Image.merge("RGB", (grain, grain, grain)), 1.0, -128)
    sheet = rgb.convert("RGBA")
    d = ImageDraw.Draw(sheet)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=(196, 160, 126, 255), width=2)
    lip = Image.new("L", (w, h), 0)
    ImageDraw.Draw(lip).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=255, width=3)
    side = Image.new("L", (w, h), 0)
    ImageDraw.Draw(side).polygon([(w, 0), (w, h), (0, h), (radius, h - 8), (w - 8, h - 8), (w - 8, radius)], fill=255)
    sheet.paste((8, 4, 2, 255), (0, 0), ImageChops.multiply(lip, side.filter(ImageFilter.GaussianBlur(3))))
    sheet.putalpha(m)
    im.alpha_composite(sheet, (x0, y0))


def pill(im, cx, top, fill, w=96):
    p = Image.new("RGBA", (w * SS, VAL_H * SS), (0, 0, 0, 0))
    ImageDraw.Draw(p).rounded_rectangle([0, 0, w * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=fill)
    im.alpha_composite(downsample(p, w, VAL_H), (int(cx - w / 2), int(top)))


def heading(d, xy, text, anchor="lm", col=AMBER, size=13):
    tracked(d, xy, text, geo(size, 620), rgba(col), track=2.4, anchor=anchor)


def note_lines(d, x, y, lines, step=18, col=CREAM, a=205):
    f = font(FONT_MED, 15)
    for i, t in enumerate(lines):
        d.text((x, y + i * step), t, font=f, fill=rgba(col, a))


def print_dark_knob(im, wd, ticks=True):
    d = ImageDraw.Draw(im, "RGBA")
    cx, cy, s = wd["cx"], wd["cy"], wd["size"]
    r = s / 2
    if ticks:
        for k in range(11):                         # a fine tick ring
            a = math.radians(-150 + 300 * k / 10)
            major = k in (0, 5, 10)
            p0 = (cx + math.sin(a) * (r + 4), cy - math.cos(a) * (r + 4))
            p1 = (cx + math.sin(a) * (r + (10 if major else 8)), cy - math.cos(a) * (r + (10 if major else 8)))
            d.line([p0, p1], fill=rgba(CREAM, 200 if major else 110), width=2 if major else 1)
    tracked(d, (cx, cy + r + NAME_DY + 1), wd["label"], geo(15 if ticks else 16, 640), rgba(CREAM), track=1.2)
    pill(im, cx, cy - r + s + PILL_DY, rgba(PILL_BG, 235), w=104)


def draw_pedal_tab(widgets):
    im = desk()
    choc_panel(im, PX, PY, PW, PH)
    d = ImageDraw.Draw(im, "RGBA")
    for c, t in enumerate(DECK_TITLES):
        d.rounded_rectangle([COL_X[c], PY + 10, COL_X[c] + COL_W - 1, PY + PH - 10], radius=12, outline=rgba(CHOC_LINE, 210),
                            width=1)
        heading(d, (COL_CX[c], PY + 30), t, anchor="mm", size=15)
    for wd in widgets:
        if wd["kind"] == "knob":
            print_dark_knob(im, wd, ticks=False)
    d = ImageDraw.Draw(im, "RGBA")
    heading(d, (SIDE_X + SIDE_W // 2, PY + 30), "THE TANK", anchor="mm", col=CREAM, size=15)
    note_lines(d, SIDE_X + 6, TW_Y + TW_H + 14,
               ["SOFT CLIP rounds off the", "peaks after the mix.", "",
                "BRIGHT runs the tank at", "twice the rate: more", "sparkle above 5 kHz,", "twice the CPU.", "",
                "HOLD freezes the springs,", "input muted.", "",
                "SHAKE: moving it rattles", "the tank; where it rests", "does nothing.", "",
                "HIDDEN: filter, LFO, env", "MATRIX: mod slots, amp", "BENT: the tank, abused"])
    # the pedal last: its shadow lies on the desk and across the deck's near edge
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im.alpha_composite(plate)
    return im


def draw_hidden_tab(widgets):
    im = desk()
    titles = ("FILTER", "LFO", "ENVELOPE")
    for c in range(3):
        choc_panel(im, HID_X[c], 22, HID_W, HT - 44)
    d = ImageDraw.Draw(im, "RGBA")
    for c in range(3):
        heading(d, (HID_X[c] + 96, 39), titles[c], anchor="mm", size=15)
    for wd in widgets:
        if wd["kind"] == "knob":
            print_dark_knob(im, wd)
    d = ImageDraw.Draw(im, "RGBA")
    x = [HID_X[c] + 198 for c in range(3)]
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
    im = desk()
    for c in range(4):
        choc_panel(im, MTX_X[c], 22, MTX_W, HT - 44)
    d = ImageDraw.Draw(im, "RGBA")
    for c, t in enumerate(("SLOT 1", "SLOT 2", "SLOT 3", "AMP")):
        heading(d, (MTX_X[c] + MTX_W // 2, 41), t, anchor="mm", size=15)
        heading(d, (MTX_X[c] + MTX_W // 2, 62), "SOURCE", anchor="mm", col=CREAM, size=11)
    for wd in widgets:
        if wd["kind"] == "knob":
            print_dark_knob(im, wd)
    d = ImageDraw.Draw(im, "RGBA")
    heading(d, (MTX_X[3] + MTX_W // 2, TARGET_Y - 66), "APPLIES TO", anchor="mm", col=CREAM, size=11)
    f = font(FONT_MED, 15)
    for c, t in enumerate(("source  ·  depth  ·  target", "16 targets per slot", "double-tap a knob for the list",
                          "level of the input or output")):
        d.text((MTX_X[c] + MTX_W // 2, 582), t, font=f, fill=rgba(CREAM, 180), anchor="mm")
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
    """(name, width, height, definition, origin) of a knob cell: a deck knob with its value, or a pedal pointer."""
    s = wd["size"]
    stem = wd["strip"].split(".")[0]
    if wd["kind"] == "ptr":
        n = ptr_size(wd["param"])
        w = max(s, n)
        kids = [focus_child(w, w, INK),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "%d %d %d %d" % ((w - n) // 2, (w - n) // 2, n, n),
                      "No", "Show", "Always")]
        return "cell_%s" % stem, w, w, component_definition(acts(), kids, "00000000"), (wd["cx"] - w // 2, wd["cy"] - w // 2)
    w, h = wd["w"], s + PILL_DY + VAL_H
    pw = 104
    kids = [focus_child(w, h, AMBER),
            entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "%d 0 %d %d" % ((w - s) // 2, s, s),
                  "No", "Show", "Always"),
            entry("value", "Label", label("Value", argb(CREAM), 22.0), "%d %d %d %d" % ((w - pw) // 2, s + PILL_DY - 1, pw, VAL_H + 2),
                  "No", "Show", "Always")]
    name = "cell_%d_%d_%s" % (s, w, stem)
    return name, w, h, component_definition(acts(), kids, "00000000"), (wd["cx"] - w // 2, wd["cy"] - s // 2)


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
        if k in ("knob", "ptr"):
            name, w, h, cd, (x, y) = knob_cell(wd)
            defs[name] = cd
            ch.append(entry(p + (" pedal" if k == "ptr" else ""), name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
        elif k == "lever":
            s = wd["size"]
            name = "lever_%s" % wd["strip"].split(".")[0]
            defs[name] = lever_def(wd["strip"], s, wd["frames"])
            ch.append(entry(p + " lever", name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "Yes", "Hide", "Always", remap=remap))
        elif k in ("legend", "pill", "key"):
            bid, n = (wd["idx"], wd["n"]) if wd.get("n", 1) > 1 else (1, 1)
            ch.append(entry("%s %s" % (p, wd.get("idx", "key")), "Button",
                            button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "foot":
            img = "foot_%s.png" % p.lower()
            ch.append(entry(p + " footswitch", "Button", button_data(img, img, 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "lamp":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["img"]),
                        ("numFrames", 2), ("handleName", "Data"))
            ch.append(entry(p + " lamp", "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], LAMP, LAMP),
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


SEG_PAD = 4                                   # BENT's 40 px Pulse keys get a 48 px touch area (clear margin, same look)


def pad_bent_keys(children):
    for child in children:
        c = dict(child)
        if dict(c["componentData"])["name"].startswith("Pulse "):
            bounds = c["bounds"]
            i = next(i for i, (k, _) in enumerate(bounds) if k == "bounds")
            x, y, w, h = map(int, bounds[i][1].split())
            bounds[i] = ("bounds", "%d %d %d %d" % (x, y - SEG_PAD, w, h + 2 * SEG_PAD))


def build_tui(assets):
    defs = {}
    tabs = []
    for fk, (name, bg, wf, nc) in enumerate(PAGES):
        wg = wf()
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(wg, defs, assets), BG_ARGB, bg_image=bg)),
                        ("qlinkBoundsData", qrects(wg, nc))))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    pad_bent_keys(bchildren)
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
    vf = font(FONT_SEMI, 19)
    for wd in widgets:
        k, p = wd["kind"], wd.get("param")
        if k == "knob":
            s, n = wd["size"], wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], idx_of(params, p, n), n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], wd["cy"] - s // 2 + s + PILL_DY + VAL_H / 2), params[p]["display"], vf, rgba(CREAM), track=0.4)
        elif k == "ptr":
            s, n = ptr_size(p), wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], idx_of(params, p, n), n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "lever":
            s, n = wd["size"], wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], idx_of(params, p, n), n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k in ("legend", "pill", "key"):
            on = idx_of(params, p, wd["n"]) == wd["idx"] if wd.get("n", 1) > 1 else params[p]["default"] >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "lamp":
            im.alpha_composite(frame(assets[wd["img"]], int(params[p]["default"] >= 0.5), 2), (wd["x"], wd["y"]))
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
                if b[0] < ob[2] and ob[0] < b[2] and b[1] < ob[3] and ob[1] < b[3]:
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
                hits = [wd for wd in wg if wd.get("param") == p and wd.get("col") is not None and wd["kind"] in ("knob", "lever", "key")]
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

    save("knob_tank.png", knob_strip(DKNOB_PEDAL, frames=8, sweep=270.0))
    save("knob_70.png", knob_strip(DKNOB_PEDAL))
    save("knob_76.png", knob_strip(DKNOB))
    save("tog3.png", toggle_strip(TOG, [-1, 0, 1]))
    save("tog2.png", toggle_strip(TOG, [-1, 1]))
    for wd in face_widgets():
        if wd["kind"] == "ptr":
            save(wd["strip"], pointer_strip(wd["param"], wd["frames"], G.TANK_SWEEP if wd["frames"] == 8 else 300.0))
        elif wd["kind"] == "foot":                              # a clear button over the rendered footswitch
            save("foot_%s.png" % wd["param"].lower(), Image.new("RGBA", (wd["w"], wd["h"]), (0, 0, 0, 0)))
        elif wd["kind"] == "lamp":
            save(wd["img"], lamp_strip(wd["param"]))
        elif wd["kind"] == "key":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), key_tile(*KEYS[wd["param"]], on, wd["w"], wd["h"]))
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
        if n.startswith("bend_seg_"):                       # on disk only: the preview draws at the printed size
            tall = Image.new("RGBA", (im.width, im.height + 2 * SEG_PAD), (0, 0, 0, 0))
            tall.paste(im, (0, SEG_PAD))
            tall.save(os.path.join(a.out, n), optimize=True)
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
