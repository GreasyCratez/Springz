#!/usr/bin/env python3
"""Springz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The look is a classic standalone spring reverb unit and the reverb section of an old amp: a brown tolex cabinet, a
brown control panel with cream print and cream fluted knobs numbered 1 to 10, a red jewel pilot lamp, ivory push keys
for the tank, and a wheat grille cloth with a chrome script logo. Four tabs (function keys):

  TANK     the front panel: REVERB (Dwell, Decay, Tone, Mix) and SPRINGS (Tension, Drip, Coupling, Shake), one Q-Link
           row each; the eight tank keys, BRIGHT and HOLD on the rail below; the grille.
  CIRCUIT  LEVELS (Input, Duck, Width, Output) + SOFT CLIP, and FILTER (Cutoff, Resonance, Blend, Stereo) + the
           PRE/POST and NOTCH/BP keys: one Q-Link row each.
  MOD      LFO (Time, Rate, Wave), ENVELOPE (Attack, Release, Threshold, with its mode and source keys) and the MOD
           MATRIX (three slots and the AMP, each with OFF/LFO/ENV keys, a depth and a target): four Q-Link rows.
  BENT     the circuit-bent guts (tools/bent_board.py, unmodified family master, driven by tools/bent_spec.py).

One layout table per page drives both TUI.json and the previews, so the previews show the geometry the MPC gets (the
MPC draws value text itself in Titillium Web, so the text in the previews is approximate). Value pills are printed
into the backgrounds. Choice lists are keys or knobs with a readout: no native menu overlays (they are blank on the
MPC). Plain Pillow, no numpy, so it runs on any PC with Python 3.9+ and Pillow.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--screenshot <png>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_LOGO = os.path.join(HERE, "fonts", "SedgwickAve-Regular.ttf")
FONT_TAG = os.path.join(HERE, "fonts", "SedgwickAveDisplay-Regular.ttf")
PRODUCT = "Springz"

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/Springz.cpp (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Output", "Mix", "Decay", "Tension", "Drip", "Shake", "Tank Type", "Coupling", "Bright", "Input", "Dwell",
          "Tone", "Width", "Soft Clip", "Duck", "Hold", "Flt Route", "Flt Blend", "Flt Mid", "Cutoff", "Resonance",
          "Flt Stereo", "AM Source", "AM Target", "AM Depth", "LFO Time", "LFO Rate", "LFO Wave", "Env Source",
          "Env Mode", "Threshold", "Attack", "Release", "M1 Source", "M1 Target", "M1 Depth", "M2 Source", "M2 Target",
          "M2 Depth", "M3 Source", "M3 Target", "M3 Depth",
          "Kick", "Rattle", "Finger", "Pull", "Howl", "Trem", "Pulse", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
TARGETS = ["Input", "Dwell", "Tone", "Cutoff", "Resonance", "Blend", "Stereo", "Shake", "Decay", "Tension", "Drip",
           "Coupling", "Width", "Mix", "LFO Rate", "AM Depth"]
SOURCES = ["Off", "LFO", "Env"]
CHOICES = {"Tank Type": ["Type 4", "Type 8", "Type 9", "Duo", "Micro", "Single", "Echo", "Tower"],
           "Flt Route": ["Pre", "Post"], "Flt Mid": ["Notch", "BP"], "AM Source": SOURCES, "AM Target": ["Input", "Output"],
           "LFO Time": ["0.1 s", "1 s", "10 s", "1/32", "1/16T", "1/16", "1/8T", "1/8", "1/4T", "1/8D", "1/4", "1/4D",
                        "1/2", "1/1", "2/1", "4/1"],
           "LFO Wave": ["Sine", "Triangle", "Saw Up", "Saw Down", "Sqr Hi-Lo", "Sqr Lo-Hi", "Rand Hold", "Rand Glide"],
           "Env Source": ["In", "Out"], "Env Mode": ["EF", "AD", "AR", "CYC"],
           "M1 Source": SOURCES, "M1 Target": TARGETS, "M2 Source": SOURCES, "M2 Target": TARGETS,
           "M3 Source": SOURCES, "M3 Target": TARGETS, "Pulse": ["1/4", "1/8", "1/16"]}
BOOLS = ["Bright", "Soft Clip", "Hold", "Bend"]
BIPOLAR = {"Tension", "Tone", "Input", "Flt Blend", "Flt Stereo", "AM Depth", "LFO Rate", "M1 Depth", "M2 Depth",
           "M3 Depth"}


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: brown tolex, a brown painted panel, cream print, cream knobs, wheat grille, chrome, one red (the jewel)
# ------------------------------------------------------------------------------------------------------------------
TOLEX = (70, 45, 30)
TOLEX_HI = (104, 72, 50)
TOLEX_LO = (38, 24, 15)
PANEL = (122, 82, 52)
PANEL_HI = (134, 92, 60)
PANEL_LO = (104, 68, 42)
CREAM = (242, 228, 198)
CREAM_DIM = (222, 202, 166)
PRINT_SHADOW = (70, 44, 26)
CAP = (238, 226, 200)
CAP_HI = (252, 247, 234)
CAP_LO = (196, 178, 146)
POINTER = (62, 36, 20)
PILL_BG = (44, 27, 16)
RAIL = (30, 19, 12)
WHEAT = (200, 176, 126)
PIPING = (232, 214, 168)
JEWEL = (222, 40, 28)
BG_ARGB = "ff261810"

SS = 4
W, HT = 1280, 628


def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left edge at x, 'rm' = right edge at x."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    for ch, w_ in zip(text, widths):
        d.text((x, xy[1]), ch, font=fnt, fill=fill, anchor="l" + anchor[1])
        x += w_ + track
    return total


def text_width(text, fnt, track):
    d = ImageDraw.Draw(Image.new("L", (4, 4)))
    return sum(d.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def gradient(w, h, c1, c2, angle=90):
    """Linear gradient from c1 to c2; angle 90 = top to bottom, 0 = left to right."""
    g = Image.linear_gradient("L").rotate(90 - angle, resample=Image.BICUBIC, expand=False)
    g = g.crop((32, 32, 224, 224)).resize((w, h), Image.BICUBIC)
    return ImageOps.colorize(g, c1, c2)


def radial(size, inner, outer, centre=(0.5, 0.5)):
    g = Image.radial_gradient("L")                      # 0 in the middle, 255 at radius 128
    big = Image.new("L", (512, 512), 255)
    big.paste(g, (int(256 - 128 + (centre[0] - 0.5) * 256), int(256 - 128 + (centre[1] - 0.5) * 256)))
    big = big.crop((128, 128, 384, 384)).resize((size, size), Image.BICUBIC)
    return ImageOps.colorize(big, inner, outer)


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def noise(w, h, seed, cell=1):
    """Deterministic value noise (uniform, then smoothed by the resize), as an L image."""
    rng = random.Random(seed)
    sw, sh = w // cell + 2, h // cell + 2
    im = Image.frombytes("L", (sw, sh), bytes(rng.getrandbits(8) for _ in range(sw * sh)))
    return im.resize((sw * cell, sh * cell), Image.BICUBIC).crop((0, 0, w, h))


def soft_shadow(size, box, radius, blur, alpha, offset=(0, 4)):
    lay = Image.new("RGBA", size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(lay).rounded_rectangle([x0 + offset[0], y0 + offset[1], x1 + offset[0], y1 + offset[1]], radius=radius,
                                          fill=(8, 4, 2, alpha))
    return lay.filter(ImageFilter.GaussianBlur(blur))


# ------------------------------------------------------------------------------------------------------------------
# Surfaces: tolex, the painted panel, the rail, the grille cloth, the logo, the jewel lamp
# ------------------------------------------------------------------------------------------------------------------
def tolex_page(seed=7):
    """The cabinet: brown pebble-grain vinyl (kept fine and quiet), darker towards the edges."""
    n = Image.blend(noise(W, HT, seed, 1), noise(W, HT, seed + 1, 3), 0.55).filter(ImageFilter.GaussianBlur(0.7))
    em = n.filter(ImageFilter.EMBOSS).point(lambda v: max(0, min(255, int(128 + (v - 128) * 0.9))))
    im = ImageOps.colorize(em, TOLEX_LO, TOLEX_HI, mid=TOLEX).convert("RGBA")
    vig = Image.new("L", (W, HT), 0)
    ImageDraw.Draw(vig).rounded_rectangle([40, 30, W - 40, HT - 30], radius=60, fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(60))
    dark = Image.new("RGBA", (W, HT), rgba(TOLEX_LO))
    im = Image.composite(im, Image.blend(im, dark, 0.45), vig)
    return im


def panel(im, box, headings=(), seed=3):
    """The painted control panel: brown, a thin cream pinstripe inset that the section headings break."""
    x0, y0, x1, y1 = box
    im.alpha_composite(soft_shadow(im.size, box, 12, 6, 170, (0, 4)))
    w, h = x1 - x0, y1 - y0
    face = gradient(w, h, PANEL_HI, PANEL_LO, 90).convert("RGBA")
    grain = noise(w, h, seed, 2).filter(ImageFilter.GaussianBlur(1.2))
    face = Image.composite(face, Image.blend(face, Image.new("RGBA", (w, h), rgba(PANEL_LO)), 0.25), grain)
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=12, fill=255)
    im.paste(face, (x0, y0), m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x1, y1], radius=12, outline=(52, 33, 20, 255), width=2)
    d.line([(x0 + 10, y0 + 2), (x1 - 10, y0 + 2)], fill=rgba(mix(PANEL_HI, (255, 255, 255), 0.25)), width=1)
    d.rounded_rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], radius=8, outline=rgba(CREAM_DIM), width=2)
    hf = font(FONT_SEMI, 17)
    for cx, text in headings:
        tw = text_width(text, hf, 4.0)
        col = im.getpixel((int(cx), y0 + 8))[:3]
        col = im.getpixel((int(cx), y0 + 14))[:3] if col == CREAM_DIM else col
        d.rectangle([cx - tw / 2 - 12, y0 + 4, cx + tw / 2 + 12, y0 + 13], fill=rgba(col))
        tracked(d, (cx, y0 + 9), text, hf, rgba(CREAM), track=4.0)


def rail(im, box):
    """The dark recessed strip the keys sit in, with chrome trim along both edges."""
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=rgba(RAIL))
    inner = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(inner).rounded_rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 14], radius=8, fill=(0, 0, 0, 120))
    im.alpha_composite(inner.filter(ImageFilter.GaussianBlur(4)))
    d.rounded_rectangle([x0, y0, x1, y1], radius=10, outline=(176, 170, 160, 255), width=2)
    d.line([(x0 + 12, y0 + 1), (x1 - 12, y0 + 1)], fill=(236, 234, 228, 255), width=1)


def grille(im, box, seed=11):
    """Wheat grille cloth: a fine basket weave with slow variation, gold piping around it, shadowed at the top."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    tile = Image.new("RGB", (8, 8))
    tp = tile.load()
    for y in range(8):
        for x in range(8):
            horiz = ((x // 4) + (y // 4)) % 2 == 0
            t = (y % 4) / 3.0 if horiz else (x % 4) / 3.0
            shade = 1.0 - abs(t - 0.4) * 0.55
            if (x % 4 == 3 and not horiz) or (y % 4 == 3 and horiz):
                shade *= 0.80
            tp[x, y] = mix((96, 76, 44), (232, 210, 160), shade)
    cloth = Image.new("RGB", (w, h))
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            cloth.paste(tile, (tx, ty))
    var = noise(w, h, seed, 24).filter(ImageFilter.GaussianBlur(8)).point(lambda v: v * 0.45)
    flecks = noise(w, h, seed + 5, 1).point(lambda v: 255 if v > 250 else 0).filter(ImageFilter.GaussianBlur(0.4))
    cloth = Image.composite(cloth, ImageChops.multiply(cloth, Image.new("RGB", (w, h), (214, 200, 176))), var)
    cloth = Image.composite(Image.new("RGB", (w, h), (120, 92, 56)), cloth, flecks.point(lambda v: v // 2))
    cloth = Image.blend(cloth, Image.new("RGB", (w, h), WHEAT), 0.35)
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=14, fill=255)
    shade = Image.new("L", (w, h), 0)
    ImageDraw.Draw(shade).rectangle([0, 0, w, 10], fill=170)
    ImageDraw.Draw(shade).rectangle([0, 0, 8, h], fill=90)
    ImageDraw.Draw(shade).rectangle([w - 8, 0, w, h], fill=90)
    shade = shade.filter(ImageFilter.GaussianBlur(9))
    cloth = Image.composite(Image.new("RGB", (w, h), (40, 26, 14)), cloth, shade)
    im.alpha_composite(soft_shadow(im.size, box, 14, 4, 150, (0, 2)))
    im.paste(cloth.convert("RGBA"), (x0, y0), m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], radius=16, outline=(40, 26, 16, 255), width=2)
    d.rounded_rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], radius=15, outline=rgba(PIPING), width=3)
    d.rounded_rectangle([x0 + 2, y0 + 2, x1 - 2, y1 - 2], radius=12, outline=(120, 96, 60, 255), width=1)


def chrome_logo(text, size, tilt=5.0):
    """The script logo: chrome letters with a dark edge and a tail that runs out of the last letter and back under the
    word, tilted up a little, as an RGBA image."""
    f = font(FONT_LOGO, size * SS)
    tmp = ImageDraw.Draw(Image.new("L", (4, 4)))
    l, t, r, b = tmp.textbbox((0, 0), text, font=f)
    asc = f.getmetrics()[0]
    pad = 30 * SS
    w, h = r - l + 2 * pad, b - t + 2 * pad + 26 * SS
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.text((pad - l, pad - t), text, font=f, fill=255)
    base = pad - t + asc                       # the baseline
    bottom = pad + (b - t)                     # under the descenders
    x_end, x_start = pad + (r - l), pad
    pts = bent_board.bezier((x_end - 16 * SS, base - 6 * SS), (x_end - 2 * SS, bottom + 22 * SS),
                            (x_start + (r - l) * 0.40, bottom + 14 * SS), (x_start + 4 * SS, bottom - 4 * SS), 160)
    for k, (px, py) in enumerate(pts):
        rr = (5.2 - 3.6 * k / 160) * SS
        d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=255)
    edge = m.filter(ImageFilter.MaxFilter(4 * SS + 1))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (w, h), (20, 10, 4, 0))
    shadow.putalpha(edge.point(lambda v: v * 0.75))
    shadow = shadow.filter(ImageFilter.GaussianBlur(4 * SS))
    sh2 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh2.paste(shadow, (2 * SS, 5 * SS))
    out.alpha_composite(sh2)
    out.paste(Image.new("RGBA", (w, h), (52, 40, 30, 255)), (0, 0), edge)
    stops = [(0.0, (252, 252, 250)), ((base - (asc * 0.42)) / h, (186, 188, 194)), ((base - asc * 0.30) / h, (98, 100, 108)),
             (1.0, (236, 236, 240))]
    chrome = Image.new("RGB", (1, h))
    for y in range(h):
        u = y / (h - 1)
        for (u0, c0), (u1, c1) in zip(stops, stops[1:]):
            if u0 <= u <= u1:
                chrome.putpixel((0, y), mix(c0, c1, (u - u0) / max(1e-6, u1 - u0)))
                break
    out.paste(chrome.resize((w, h)).convert("RGBA"), (0, 0), m)
    hi = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    inner = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(2 * SS + 1)))
    hi.putalpha(ImageChops.multiply(inner, Image.new("L", (w, h), 120)))
    out.alpha_composite(hi, (-SS, -SS))
    small = downsample(out, w // SS, h // SS)
    return small.rotate(tilt, expand=True, resample=Image.BICUBIC)


def jewel(im, cx, cy, r):
    """The pilot lamp: a faceted red jewel in a chrome bezel, lit."""
    big = int(r * 8) * SS
    c = big / 2
    lay = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([c - r * 1.9 * SS, c - r * 1.9 * SS, c + r * 1.9 * SS, c + r * 1.9 * SS], fill=(255, 60, 30, 110))
    lay.alpha_composite(glow.filter(ImageFilter.GaussianBlur(r * 0.7 * SS)))
    d = ImageDraw.Draw(lay)
    R = r * SS
    lay.alpha_composite(chrome_disc(big, R * 1.32, c, c))
    d.ellipse([c - R * 1.32, c - R * 1.32, c + R * 1.32, c + R * 1.32], outline=(50, 40, 34, 255), width=SS)
    d.ellipse([c - R * 1.04, c - R * 1.04, c + R * 1.04, c + R * 1.04], fill=(70, 8, 4, 255))
    facets = 10
    for k in range(facets):
        a0, a1 = 2 * math.pi * k / facets, 2 * math.pi * (k + 1) / facets
        lit = 0.5 + 0.5 * math.cos((a0 + a1) / 2 + 2.3)
        col = mix((150, 14, 8), (255, 120, 90), lit)
        d.polygon([(c, c), (c + math.cos(a0) * R, c + math.sin(a0) * R), (c + math.cos(a1) * R, c + math.sin(a1) * R)],
                  fill=rgba(col))
    d.ellipse([c - R * 0.5, c - R * 0.5, c + R * 0.5, c + R * 0.5], fill=rgba(JEWEL))
    d.ellipse([c - R * 0.62, c - R * 0.70, c - R * 0.12, c - R * 0.30], fill=(255, 230, 220, 190))
    small = downsample(lay, big // SS, big // SS)
    im.alpha_composite(small, (int(cx - small.width / 2), int(cy - small.height / 2)))


def chrome_disc(big, r, cx, cy):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer.paste(gradient(big, big, (246, 246, 244), (112, 108, 104), 60), (0, 0), circle_mask(big, r, cx, cy))
    return layer


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces: the knob, the push keys
# ------------------------------------------------------------------------------------------------------------------
SWEEP = 300.0


def knob_strip(size, frames=127):
    """The cream fluted amp knob on a chrome skirt, with a dark pointer line. Lighting stays fixed (top left)."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.05, big * 0.09, big * 0.97, big * 1.0], fill=(16, 8, 2, 150))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    # the chrome skirt
    sk = big * 0.475
    base.alpha_composite(chrome_disc(big, sk, c, c))
    d = ImageDraw.Draw(base)
    for k in range(1, 6):                      # machined rings
        rr = sk * (0.80 + k * 0.035)
        d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=(255, 255, 255, 34) if k % 2 else (0, 0, 0, 26), width=SS // 2 + 1)
    d.ellipse([c - sk, c - sk, c + sk, c + sk], outline=(48, 38, 30, 255), width=int(SS * 1.1))
    # the cap: fluted side, then the domed top
    cap = big * 0.385
    cm = circle_mask(big, cap, c, c)
    base.paste(radial(big, CAP, CAP_LO, (0.42, 0.40)), (0, 0), cm)
    d = ImageDraw.Draw(base)
    flutes = 36
    for k in range(flutes):
        a = 2 * math.pi * (k + 0.5) / flutes
        lit = 0.5 + 0.5 * math.cos(a + 2.35)           # light from the top left
        col = mix((170, 148, 112), (255, 250, 236), lit)
        r0, r1 = cap * 0.79, cap * 0.995
        hw = math.pi / flutes * 0.42
        poly = [(c + math.cos(a - hw) * r0, c + math.sin(a - hw) * r0), (c + math.cos(a - hw) * r1, c + math.sin(a - hw) * r1),
                (c + math.cos(a + hw) * r1, c + math.sin(a + hw) * r1), (c + math.cos(a + hw) * r0, c + math.sin(a + hw) * r0)]
        d.polygon(poly, fill=rgba(col, 105))
    d.ellipse([c - cap, c - cap, c + cap, c + cap], outline=(96, 76, 52, 255), width=int(SS * 1.0))
    top = cap * 0.78
    base.paste(radial(big, CAP_HI, mix(CAP, CAP_LO, 0.35), (0.40, 0.36)), (0, 0), circle_mask(big, top, c, c))
    d = ImageDraw.Draw(base)
    d.ellipse([c - top, c - top, c + top, c + top], outline=(170, 150, 118, 200), width=int(SS * 0.8))
    d.arc([c - top + SS, c - top + SS, c + top - SS, c + top - SS], 190, 300, fill=(255, 255, 255, 150), width=SS)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - SWEEP / 2 + SWEEP * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        p0 = (c + math.cos(ang) * cap * 0.10, c + math.sin(ang) * cap * 0.10)
        p1 = (c + math.cos(ang) * cap * 0.97, c + math.sin(ang) * cap * 0.97)
        w_ = int(big * 0.05)
        dd.line([p0, p1], fill=rgba(POINTER), width=w_)
        for p in (p0, p1):
            dd.ellipse([p[0] - w_ / 2, p[1] - w_ / 2, p[0] + w_ / 2, p[1] + w_ / 2], fill=rgba(POINTER))
        # the skirt's index notch
        q0 = (c + math.cos(ang) * sk * 0.86, c + math.sin(ang) * sk * 0.86)
        q1 = (c + math.cos(ang) * sk * 0.99, c + math.sin(ang) * sk * 0.99)
        dd.line([q0, q1], fill=(40, 30, 22, 255), width=int(big * 0.03))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def key(w, h, text, on, style="ivory", text_size=None):
    """A push key, as on old organ and radio preset banks: raised when off, pressed in with a red lamp when on.
    style 'ivory' (cream key, dark print) or 'dark' (chocolate key, cream print)."""
    big_w, big_h = w * SS, h * SS
    im = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if style == "ivory":
        face_hi, face_lo, edge, ink = (250, 243, 226), (222, 206, 172), (150, 128, 96), (56, 34, 18)
    else:
        face_hi, face_lo, edge, ink = (92, 62, 42), (58, 38, 25), (24, 14, 8), CREAM
    rad = 7 * SS
    drop = 0 if on else 5 * SS                    # how much of the key's front edge shows (raised = more)
    top_y0 = (5 * SS if on else 0)
    # the key's front edge (the part you see below a raised key)
    d.rounded_rectangle([SS, top_y0 + SS, big_w - SS, big_h - SS], radius=rad, fill=rgba(edge))
    face_h = big_h - SS - top_y0 - drop - SS
    face = gradient(big_w - 2 * SS, face_h, face_hi if not on else mix(face_hi, face_lo, 0.45), face_lo, 90).convert("RGBA")
    fm = Image.new("L", face.size, 0)
    ImageDraw.Draw(fm).rounded_rectangle([0, 0, face.width - 1, face.height - 1], radius=rad, fill=255)
    im.paste(face, (SS, top_y0 + SS), fm)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([SS, top_y0 + SS, big_w - SS, top_y0 + SS + face_h], radius=rad, outline=rgba(mix(edge, (0, 0, 0), 0.3)),
                        width=SS)
    if not on:
        d.line([(rad, top_y0 + 2 * SS), (big_w - rad, top_y0 + 2 * SS)], fill=(255, 255, 255, 120), width=SS)
    fs = text_size or (17 if h >= 50 else 15)
    fnt = font(FONT_SEMI, fs * SS)
    ty = top_y0 + SS + face_h * (0.60 if h >= 50 else 0.5)
    tracked(d, (big_w / 2, ty), text, fnt, rgba(ink), track=1.2 * SS)
    if h >= 50:                                   # the lamp window above the legend
        lw, lh = min(26, w * 0.3) * SS, 5 * SS
        ly = top_y0 + SS + face_h * 0.24
        d.rounded_rectangle([big_w / 2 - lw / 2, ly - lh / 2, big_w / 2 + lw / 2, ly + lh / 2], radius=lh / 2,
                            fill=rgba(JEWEL) if on else (60, 36, 22, 90 if style == "ivory" else 200))
        if on:
            g = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(g).rounded_rectangle([big_w / 2 - lw / 2 - 4 * SS, ly - lh / 2 - 4 * SS, big_w / 2 + lw / 2 + 4 * SS,
                                                 ly + lh / 2 + 4 * SS], radius=lh, fill=(255, 70, 40, 120))
            im.alpha_composite(g.filter(ImageFilter.GaussianBlur(3 * SS)))
    elif on:                                       # small keys: a red bar along the bottom of the face
        d.rounded_rectangle([big_w * 0.3, top_y0 + face_h - 4 * SS, big_w * 0.7, top_y0 + face_h - SS], radius=SS * 1.5,
                            fill=rgba(JEWEL))
    return downsample(im, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Layout tables
# ------------------------------------------------------------------------------------------------------------------
# Knob families: size, the room for the printed name above the knob, the gap to the value pill, the pill width
KNOB_L = dict(size=84, name_h=54, gap=24, pill=94, strip="knob_84.png")
KNOB_M = dict(size=76, name_h=50, gap=20, pill=104, strip="knob_76.png")
VAL_H = 24
QPAD = 8


def knob(param, cx, cy, fam, cw, scale="num", ends=None, label=None):
    wd = dict(kind="knob", param=param, cx=cx, cy=cy, cw=cw, scale=scale, ends=ends, label=label or param.upper())
    wd.update(fam)
    return wd


def cell_box(wd):
    """The knob's touch cell: from the printed name down to the value pill."""
    x = wd["cx"] - wd["cw"] // 2
    y = wd["cy"] - wd["size"] // 2 - wd["name_h"]
    return x, y, wd["cw"], wd["name_h"] + wd["size"] + wd["gap"] + VAL_H


def qrect(widgets):
    xs = [cell_box(w) for w in widgets]
    x0 = min(b[0] for b in xs) - QPAD
    y0 = min(b[1] for b in xs) - QPAD
    x1 = max(b[0] + b[2] for b in xs) + QPAD
    y1 = max(b[1] + b[3] for b in xs) + QPAD
    return "%d %d %d %d" % (x0, y0, x1 - x0, y1 - y0)


def keys_row(param, names, x, y, w, h, gap, style="ivory", img=None, size=None, values=None):
    out = []
    n = len(names)
    for k, t in enumerate(names):
        idx = values[k] if values else k
        out.append(dict(kind="key", param=param, idx=idx, n=n if n > 1 else 1, x=x + k * (w + gap), y=y, w=w, h=h,
                        img="%s_%d" % (img or "key_" + param.lower().replace(" ", ""), idx), text=t, style=style, size=size))
    return out


# TANK ---------------------------------------------------------------------------------------------------------------
TANK_PANEL = (16, 14, 1264, 272)
TANK_CY = 164
TANK_X = [110, 248, 386, 524, 756, 894, 1032, 1170]
TANK_RAIL = (16, 284, 1264, 364)
TANK_GRILLE = (22, 380, 1258, 610)
TANK_NAMES = ["Type 4", "Type 8", "Type 9", "Duo", "Micro", "Single", "Echo", "Tower"]
TANK_KEYS_TXT = ["TYPE 4", "TYPE 8", "TYPE 9", "DUO", "MICRO", "SINGLE", "ECHO", "TOWER"]


def tank_widgets():
    wg = []
    for cx, p in zip(TANK_X, ["Dwell", "Decay", "Tone", "Mix", "Tension", "Drip", "Coupling", "Shake"]):
        wg.append(knob(p, cx, TANK_CY, KNOB_L, 132, "num"))
    kw, kh, kg = 100, 66, 8
    x0 = (TANK_RAIL[0] + TANK_RAIL[2]) // 2 - (10 * (kw + kg) - kg + 40) // 2
    wg += keys_row("Tank Type", TANK_KEYS_TXT, x0, 291, kw, kh, kg, "ivory", img="key_tank")
    bx = x0 + 8 * (kw + kg) + 40
    wg.append(dict(kind="key", param="Bright", idx=1, n=1, x=bx, y=291, w=kw, h=kh, img="key_bright", text="BRIGHT", style="dark"))
    wg.append(dict(kind="key", param="Hold", idx=1, n=1, x=bx + kw + kg, y=291, w=kw, h=kh, img="key_hold", text="HOLD",
                   style="dark"))
    return wg


def tank_rows():
    return [["Dwell", "Decay", "Tone", "Mix"], ["Tension", "Drip", "Coupling", "Shake"]]


# CIRCUIT ------------------------------------------------------------------------------------------------------------
CIR_PANELS = [(16, 14, 1264, 306), (16, 322, 1264, 614)]
CIR_X = [118, 274, 430, 586]


def circuit_widgets():
    wg = []
    ends = {"Input": ("-24", "+24"), "Duck": ("0", "100"), "Width": ("0", "150"), "Output": ("-24", "+12"),
            "Cutoff": ("30", "20k"), "Resonance": ("0", "100"), "Flt Blend": ("LP", "HP"), "Flt Stereo": ("-24", "+24")}
    labels = {"Flt Blend": "BLEND", "Flt Stereo": "STEREO"}
    for row, (y0, params) in enumerate(((CIR_PANELS[0][1], ["Input", "Duck", "Width", "Output"]),
                                        (CIR_PANELS[1][1], ["Cutoff", "Resonance", "Flt Blend", "Flt Stereo"]))):
        cy = y0 + 150
        for cx, p in zip(CIR_X, params):
            wg.append(knob(p, cx, cy, KNOB_L, 140, "ticks", ends[p], labels.get(p)))
    y = CIR_PANELS[0][1] + 120
    wg.append(dict(kind="key", param="Soft Clip", idx=1, n=1, x=760, y=y, w=118, h=66, img="key_softclip", text="SOFT CLIP",
                   style="dark"))
    y = CIR_PANELS[1][1] + 120
    wg += keys_row("Flt Route", ["PRE", "POST"], 760, y, 84, 66, 8, "ivory")
    wg += keys_row("Flt Mid", ["NOTCH", "BP"], 1000, y, 96, 66, 8, "ivory")
    return wg


def circuit_rows():
    return [["Input", "Duck", "Width", "Output"], ["Cutoff", "Resonance", "Flt Blend", "Flt Stereo"]]


# MOD ----------------------------------------------------------------------------------------------------------------
MOD_LFO = (16, 14, 508, 262)
MOD_ENV = (16, 276, 508, 614)
MOD_MTX = (522, 14, 1264, 614)
MOD_LX = [112, 262, 412]
MOD_MX = [630, 805, 980, 1155]


def mod_widgets():
    wg = []
    cy = MOD_LFO[1] + 136
    wg.append(knob("LFO Time", MOD_LX[0], cy, KNOB_M, 136, ("choice", 16), None, "TIME"))
    wg.append(knob("LFO Rate", MOD_LX[1], cy, KNOB_M, 136, "ticks", ("x0.25", "x4"), "RATE"))
    wg.append(knob("LFO Wave", MOD_LX[2], cy, KNOB_M, 136, ("waves", 8), None, "WAVE"))
    cy = MOD_ENV[1] + 126
    wg.append(knob("Attack", MOD_LX[0], cy, KNOB_M, 136, "ticks", ("0.5 ms", "2 s")))
    wg.append(knob("Release", MOD_LX[1], cy, KNOB_M, 136, "ticks", ("5 ms", "5 s")))
    wg.append(knob("Threshold", MOD_LX[2], cy, KNOB_M, 136, "ticks", ("-60", "0 dB")))
    ky = MOD_ENV[3] - 64
    wg += keys_row("Env Mode", ["EF", "AD", "AR", "CYC"], 40, ky, 58, 42, 6, "ivory")
    wg += keys_row("Env Source", ["IN", "OUT"], 364, ky, 58, 42, 6, "dark")
    # matrix: source keys, depth row, target row
    for k, (cx, slot) in enumerate(zip(MOD_MX, ["M1", "M2", "M3", "AM"])):
        wg += keys_row(slot + " Source", ["OFF", "LFO", "ENV"], cx - 82, 64, 52, 40, 4, "ivory")
        wg.append(knob(slot + " Depth", cx, 230, KNOB_M, 150, "ticks", ("-100", "+100"), "DEPTH"))
        if slot != "AM":
            wg.append(knob(slot + " Target", cx, 448, KNOB_M, 150, ("choice", 16), None, "TARGET"))
    wg += keys_row("AM Target", ["INPUT", "OUTPUT"], MOD_MX[3] - 75, 432, 72, 44, 6, "dark")
    return wg


def mod_rows():
    return [["LFO Time", "LFO Rate", "LFO Wave"], ["Attack", "Release", "Threshold"],
            ["M1 Depth", "M2 Depth", "M3 Depth", "AM Depth"], ["M1 Target", "M2 Target", "M3 Target"]]


def rows_widgets(widgets, rows):
    by = {w["param"]: w for w in widgets if w["kind"] == "knob"}
    return [[by[p] for p in row] for row in rows]


# ------------------------------------------------------------------------------------------------------------------
# Page backgrounds
# ------------------------------------------------------------------------------------------------------------------
def print_knob(im, wd):
    """The printed parts around a knob: its name above, the 1-10 numbers or tick scale, the value pill below."""
    d = ImageDraw.Draw(im)
    cx, cy, s = wd["cx"], wd["cy"], wd["size"]
    r = s / 2
    nf = font(FONT_SEMI, 21 if s >= 84 else 18)
    tracked(d, (cx, cy - r - wd["name_h"] + 13), wd["label"], nf, rgba(CREAM), track=2.0)
    sc = wd["scale"]

    def at(a_deg, rad):
        a = math.radians(a_deg)
        return cx + math.sin(a) * rad, cy - math.cos(a) * rad

    if sc == "num":
        f = font(FONT_SEMI, 14)
        for k in range(10):
            a = -SWEEP / 2 + SWEEP * k / 9
            x, y = at(a, r + 16)
            d.text((x, y), str(k + 1), font=f, fill=rgba(CREAM_DIM), anchor="mm")
    else:
        if sc == "ticks":
            n = 11
        else:
            n = sc[1]
        if sc[0] == "waves":
            for k in range(n):
                x, y = at(-SWEEP / 2 + SWEEP * k / (n - 1), r + 19)
                wave_glyph(im, k, x, y, 18, 11, CREAM_DIM)
        for k in range(n):
            a = -SWEEP / 2 + SWEEP * k / (n - 1)
            major = sc == "ticks" and k in (0, n // 2, n - 1)
            if sc[0] == "waves":
                continue
            p0, p1 = at(a, r + 5), at(a, r + (11 if major else 9))
            d.line([p0, p1], fill=rgba(CREAM_DIM if major else mix(CREAM_DIM, PANEL, 0.25)), width=2 if major else 1)
        if wd["ends"]:
            f = font(FONT_MED, 13)
            lo, hi = wd["ends"]
            ly = min(at(SWEEP / 2, r + 15)[1] + 6, cy + r + wd["gap"] - 9)     # clear of the value pill
            x, _ = at(-SWEEP / 2 - 4, r + 15)
            d.text((x - 3, ly), lo, font=f, fill=rgba(CREAM_DIM), anchor="rm")
            x, _ = at(SWEEP / 2 + 4, r + 15)
            d.text((x + 3, ly), hi, font=f, fill=rgba(CREAM_DIM), anchor="lm")
    # the value pill (the MPC draws the value text on it)
    pw = wd["pill"]
    py = cy - r + s + wd["gap"]
    pill = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=rgba(PILL_BG, 235),
                                           outline=rgba(mix(PANEL_LO, (0, 0, 0), 0.5)), width=SS)
    im.alpha_composite(downsample(pill, pw, VAL_H), (int(cx - pw / 2), int(py)))


def wave_glyph(im, kind, cx, cy, w, h, col):
    """The LFO's eight shapes as small printed glyphs: sine, triangle, saw up, saw down, square hi-lo, square lo-hi,
    random hold, random glide."""
    big = Image.new("RGBA", ((w + 4) * SS, (h + 4) * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)

    def X(u):
        return (2 + u * w) * SS

    def Y(v):                                   # v: 1 = top, 0 = bottom
        return (2 + (1 - v) * h) * SS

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
        lv = [0.35, 0.95, 0.1, 0.7]
        pts = []
        for i, v in enumerate(lv):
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
    d.line(pts, fill=rgba(col), width=int(1.8 * SS), joint="curve")
    sm = downsample(big, w + 4, h + 4)
    im.alpha_composite(sm, (int(cx - sm.width / 2), int(cy - sm.height / 2)))


def print_text(im, xy, text, size=14, col=CREAM_DIM, anchor="lm", track=1.0, fnt=None):
    d = ImageDraw.Draw(im)
    tracked(d, xy, text, fnt or font(FONT_MED, size), rgba(col), track=track, anchor=anchor)


def draw_tank():
    im = tolex_page()
    panel(im, TANK_PANEL, headings=[((TANK_X[0] + TANK_X[3]) / 2, "REVERB"), ((TANK_X[4] + TANK_X[7]) / 2, "SPRINGS")])
    for wd in tank_widgets():
        if wd["kind"] == "knob":
            print_knob(im, wd)
    jewel(im, 640, TANK_CY, 15)
    print_text(im, (640, TANK_CY + 40), "ON", 13, CREAM_DIM, "mm", 2.0)
    rail(im, TANK_RAIL)
    grille(im, TANK_GRILLE)
    logo = chrome_logo(PRODUCT, 112)
    gx0, gy0, gx1, gy1 = TANK_GRILLE
    im.alpha_composite(logo, (int((gx0 + gx1) / 2 - logo.width / 2), int((gy0 + gy1) / 2 - logo.height / 2 + 2)))
    badge(im, gx1 - 26, gy1 - 22)
    return im


def badge(im, x1, y1):
    """The maker's tag on the grille: a small chocolate plate with the signature, bottom right."""
    f = font(FONT_LOGO, 19 * SS)
    tw = text_width("GreasyCratez", f, 0) / SS
    w, h = int(tw + 26), 30
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=6 * SS, fill=(48, 30, 18, 255), outline=(150, 120, 80, 255), width=SS)
    for px in (7 * SS, w * SS - 7 * SS):
        d.ellipse([px - 2 * SS, h * SS / 2 - 2 * SS, px + 2 * SS, h * SS / 2 + 2 * SS], fill=(196, 180, 150, 255))
    d.text((w * SS / 2, h * SS / 2 + SS), "GreasyCratez", font=f, fill=rgba(CREAM), anchor="mm")
    im.alpha_composite(soft_shadow(im.size, (x1 - w, y1 - h, x1, y1), 6, 2, 140, (0, 2)))
    im.alpha_composite(downsample(big, w, h), (x1 - w, y1 - h))


def draw_circuit():
    im = tolex_page()
    for box, title in zip(CIR_PANELS, ("LEVELS", "FILTER")):
        panel(im, box, headings=[((CIR_X[0] + CIR_X[3]) / 2, title)])
    for wd in circuit_widgets():
        if wd["kind"] == "knob":
            print_knob(im, wd)
    d = ImageDraw.Draw(im)
    x = 712
    for box in CIR_PANELS:                     # a divider between the knobs and the switches
        d.line([(x, box[1] + 26), (x, box[3] - 26)], fill=rgba(mix(PANEL_LO, (0, 0, 0), 0.25)), width=2)
        d.line([(x + 2, box[1] + 26), (x + 2, box[3] - 26)], fill=rgba(mix(PANEL_HI, CREAM, 0.15)), width=1)
    hf = font(FONT_SEMI, 16)
    y0 = CIR_PANELS[0][1]
    tracked(d, (760, y0 + 96), "OUTPUT STAGE", hf, rgba(CREAM), track=3.0, anchor="lm")
    notes = ["INPUT drives the springs (pre-tank gain)", "DUCK pulls the wet down while you play",
             "WIDTH spreads the two tank outputs", "SOFT CLIP rounds off peaks after the mix"]
    for k, t in enumerate(notes):
        print_text(im, (900, y0 + 132 + k * 22), t, 14)
    y0 = CIR_PANELS[1][1]
    tracked(d, (760, y0 + 96), "ROUTE", hf, rgba(CREAM), track=3.0, anchor="lm")
    tracked(d, (1000, y0 + 96), "MIDDLE", hf, rgba(CREAM), track=3.0, anchor="lm")
    notes = ["PRE filters what goes into the springs, POST filters the wet",
             "BLEND sweeps low-pass -> notch / band-pass -> high-pass",
             "STEREO offsets the right channel's cutoff in semitones"]
    for k, t in enumerate(notes):
        print_text(im, (760, y0 + 214 + k * 22), t, 14)
    return im


def draw_mod():
    im = tolex_page()
    panel(im, MOD_LFO, headings=[((MOD_LFO[0] + MOD_LFO[2]) / 2, "LFO")])
    panel(im, MOD_ENV, headings=[((MOD_ENV[0] + MOD_ENV[2]) / 2, "ENVELOPE")])
    panel(im, MOD_MTX, headings=[((MOD_MTX[0] + MOD_MTX[2]) / 2, "MOD MATRIX")])
    for wd in mod_widgets():
        if wd["kind"] == "knob":
            print_knob(im, wd)
    d = ImageDraw.Draw(im)
    f = font(FONT_SEMI, 15)
    for cx, t in zip(MOD_MX, ("SLOT 1", "SLOT 2", "SLOT 3", "AMP")):
        tracked(d, (cx, 48), t, f, rgba(CREAM), track=2.5)
    for k in range(1, 4):                      # dotted dividers between the slots
        x = (MOD_MX[k - 1] + MOD_MX[k]) / 2
        for y in range(40, 524, 9):
            d.ellipse([x - 1.2, y - 1.2, x + 1.2, y + 1.2], fill=rgba(mix(CREAM_DIM, PANEL, 0.45)))
    print_text(im, (MOD_MX[3], 412), "APPLIES TO", 13, CREAM_DIM, "mm", 1.5)
    ky = MOD_ENV[3] - 64
    print_text(im, (40, ky - 14), "MODE", 13, CREAM_DIM, "lm", 1.5)
    print_text(im, (364, ky - 14), "FOLLOWS", 13, CREAM_DIM, "lm", 1.5)
    notes = ["Each slot: a source (LFO or envelope), a depth (+/-) and a target.",
             "AMP turns the input or output level up and down with its source."]
    for k, t in enumerate(notes):
        print_text(im, (MOD_MTX[0] + 26, 562 + k * 22), t, 14)
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    return Obj(pairs)


def focus_child(w, h):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(CREAM)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay):
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", overlay),
            action("Enter Pressed", "Show Overlay", "Data", overlay)]


def cell_name(wd):
    return "cell_%d_%d_%d" % (wd["size"], wd["cw"], wd["pill"])


def knob_cell_def(wd):
    _, _, w, h = cell_box(wd)
    s = wd["size"]
    vy = wd["name_h"] + s + wd["gap"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % ((w - s) // 2, wd["name_h"], s, s),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(CREAM), 21.0), "%d %d %d %d" % ((w - wd["pill"]) // 2, vy, wd["pill"], VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def children_for(widgets):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        if wd["kind"] == "knob":
            ch.append(entry(p, cell_name(wd), obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % cell_box(wd),
                            "Yes", "Hide", "Always", remap=remap))
        elif wd["kind"] == "key":
            bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
    return ch


PAGES = [("TANK", "bg_tank.png", tank_widgets, tank_rows), ("CIRCUIT", "bg_circuit.png", circuit_widgets, circuit_rows),
         ("MOD", "bg_mod.png", mod_widgets, mod_rows)]


def build_tui():
    defs = {}
    for _, _, wf, _ in PAGES:
        for wd in wf():
            if wd["kind"] == "knob" and cell_name(wd) not in defs:
                defs[cell_name(wd)] = knob_cell_def(wd)
    defs["knob overlay"] = overlay_component("KnobOverlay", knob_overlay_data(False), BG_ARGB)
    tabs = []
    for fk, (name, bg, wf, rf) in enumerate(PAGES):
        wg = wf()
        rects = [qrect(row) for row in rows_widgets(wg, rf())]
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(wg), BG_ARGB, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.update(bdefs)
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", len(PAGES)), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, BG_ARGB, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = [obj(("key", H(n)), ("value", list(ch))) for n, ch in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs.items()]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def qmap_rows(rows):
    m = {}
    for r, params in enumerate(rows):
        for c, p in enumerate(params):
            m[13 + c - 4 * r] = P[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


def build_qlinks():
    entries = [obj(("Tab", k + 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap_rows(rf())))
               for k, (_, _, _, rf) in enumerate(PAGES)]
    entries.append(obj(("Tab", len(PAGES) + 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                       ("Q-Links", qmap_rows(bent_board.qlink_rows(bent_spec.SPEC)))))
    prog = qmap_rows(tank_rows() + circuit_rows())
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews: every parameter at its default (the plugin's own display text from build/params.json)
# ------------------------------------------------------------------------------------------------------------------
def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, params, rect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im)
    vf = font(FONT_SEMI, 18)
    for wd in widgets:
        p = params[wd["param"]]
        if wd["kind"] == "knob":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(p["default"] * 126)), 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py = wd["cy"] - s // 2 + s + wd["gap"]
            d.text((wd["cx"], py + VAL_H / 2 + 1), p["display"], font=vf, fill=rgba(CREAM), anchor="mm")
        elif wd["kind"] == "key":
            if wd["n"] > 1:
                on = int(round(p["default"] * (wd["n"] - 1))) == wd["idx"]
            else:
                on = p["default"] >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
    if rect:
        x, y, w, h = map(int, rect.split())
        ImageDraw.Draw(im).rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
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
    """Fails on overlapping touch areas and on controls off the page, so a layout slip cannot reach the MPC."""
    for name, _, wf, rf in PAGES:
        boxes = []
        for wd in wf():
            b = cell_box(wd) if wd["kind"] == "knob" else (wd["x"], wd["y"], wd["w"], wd["h"])
            if b[0] < 0 or b[1] < 0 or b[0] + b[2] > W or b[1] + b[3] > HT:
                sys.exit("make_skin: %s: %s runs off the page %s" % (name, wd["param"], b))
            for ob, op in boxes:
                if b[0] < ob[0] + ob[2] and ob[0] < b[0] + b[2] and b[1] < ob[1] + ob[3] and ob[1] < b[1] + b[3]:
                    sys.exit("make_skin: %s: %s overlaps %s" % (name, wd["param"], op))
            boxes.append((b, wd["param"]))
        rects = [tuple(map(int, qrect(row).split())) for row in rows_widgets(wf(), rf())]
        for r in rects:
            for b, p in boxes:
                ix = min(r[0] + r[2], b[0] + b[2]) - max(r[0], b[0])
                iy = min(r[1] + r[3], b[1] + b[3]) - max(r[1], b[1])
                inside = b[0] >= r[0] and b[1] >= r[1] and b[0] + b[2] <= r[0] + r[2] and b[1] + b[3] <= r[1] + r[3]
                if ix > 0 and iy > 0 and not inside:
                    sys.exit("make_skin: %s: a Q-Link frame cuts %s" % (name, p))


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

    save("knob_84.png", knob_strip(84))
    save("knob_76.png", knob_strip(76))
    for _, _, wf, _ in PAGES:
        for wd in wf():
            if wd["kind"] == "key" and wd["img"] + "_on.png" not in assets:
                for on in (True, False):
                    save(wd["img"] + ("_on.png" if on else "_off.png"), key(wd["w"], wd["h"], wd["text"], on, wd["style"], wd.get("size")))
    bgs = {"TANK": draw_tank(), "CIRCUIT": draw_circuit(), "MOD": draw_mod()}
    for name, bg, _, _ in PAGES:
        bgs[name].convert("RGB").save(os.path.join(a.out, bg), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui()) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, _, wf, rf in PAGES:
            first = qrect(rows_widgets(wf(), rf())[0])
            shot = render_preview(bgs[name], wf(), assets, params, first).convert("RGB")
            shot.save(os.path.join(a.preview, "%s - %s.png" % (PRODUCT, name)))
            if name == "TANK" and a.screenshot:
                os.makedirs(os.path.dirname(os.path.abspath(a.screenshot)), exist_ok=True)
                shot.save(a.screenshot)
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "%s - BENT.png" % PRODUCT))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
