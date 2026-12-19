#!/usr/bin/env python3
"""Paints the top of the pedal as a flat print -> tools/chassis/face.png (5 px per face unit), which render_pedal.py
lays on the 3D box. The 1.3.0 face, repainted: ivory metal-flake enamel, chocolate print, the chocolate line that ties
the dwell stage, the red coil that ties the springs, the SPRINGZ band, the tank ring and our Greasy.wtf mark.
All art is drawn here, with fixed seeds. Needs Pillow only.

    python tools/face_paint.py
"""
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark         # noqa: E402  the Greasy.wtf mark

S = 5                                   # pixels per face unit
FONT_GEO = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

BODY_HI = (240, 232, 212)
BODY = (231, 221, 197)                  # also the box walls in render_pedal.py
BODY_LO = (220, 208, 180)
INK = (50, 27, 13)
INK_SOFT = (96, 68, 46)
RED = (184, 32, 20)

TANK_NAMES = ["CLASSIC", "DENSE", "OPEN", "DUO", "MICRO", "SINGLE", "ECHO", "TOWER"]


def P(v):
    return v * S


def geo(size, weight=500):
    f = ImageFont.truetype(FONT_GEO, int(round(size * S)))
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def tracked(d, u, v, text, size, fill=INK, weight=560, track=1.2, anchor="m"):
    """Letter-spaced text, centred on v; anchor l/m/r is where u is."""
    f = geo(size, weight)
    widths = [d.textlength(ch, font=f) for ch in text]
    total = sum(widths) + P(track) * (len(text) - 1)
    x = P(u) - {"l": 0, "m": total / 2, "r": total}[anchor]
    asc, desc = f.getmetrics()
    y = P(v) - (asc + desc) / 2 + desc * 0.35
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=f, fill=fill)
        x += w + P(track)
    return total / S


def arc(d, u, v, r, a0, a1, col, w):
    d.arc([P(u - r), P(v - r), P(u + r), P(v + r)], a0, a1, fill=col, width=int(P(w)))


def line(d, pts, col, w):
    pts = [(P(x), P(y)) for x, y in pts]
    d.line(pts, fill=col, width=int(P(w)), joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - P(w) / 2, y - P(w) / 2, x + P(w) / 2, y + P(w) / 2], fill=col)


def coil(d, u0, v0, u1, v1, r, turns, col, width, back):
    """A spring seen from the side: the back half of every turn first, darker or paler, so it reads as a helix."""
    n = int(turns * 40)
    length = math.hypot(u1 - u0, v1 - v0)
    ux, uy = (u1 - u0) / length, (v1 - v0) / length
    pts = []
    for i in range(n + 1):
        t = i / n
        th = 2 * math.pi * turns * t
        a = t * length + r * 0.55 * math.cos(th)
        b = r * math.sin(th)
        pts.append((u0 + ux * a - uy * b, v0 + uy * a + ux * b, math.cos(th)))
    for front in (False, True):
        for (xa, ya, ca), (xb, yb, _) in zip(pts, pts[1:]):
            if (ca >= 0) == front:
                d.line([(P(xa), P(ya)), (P(xb), P(yb))], fill=col if front else back, width=int(P(width)))


def enamel():
    """Metal-flake ivory: a soft top-to-bottom gradient with fine bright and dark flakes."""
    w, h = P(G.FW), P(G.FH)
    grad = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        grad.putpixel((0, y), mix(BODY_HI, BODY, t * 2) if t < 0.5 else mix(BODY, BODY_LO, t * 2 - 1))
    im = grad.resize((w, h), Image.BICUBIC).convert("RGBA")
    fw, fh = w // 3, h // 3
    fl = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    px = fl.load()
    rnd = random.Random(7)
    for _ in range(int(fw * fh * 0.14)):
        x, y = rnd.randrange(fw), rnd.randrange(fh)
        if rnd.random() < 0.55:
            px[x, y] = (255, 255, 250, rnd.randrange(40, 120))
        else:
            px[x, y] = (104, 76, 46, rnd.randrange(16, 52))
    return Image.alpha_composite(im, fl.resize((w, h), Image.BILINEAR))


def paint():
    im = enamel()
    d = ImageDraw.Draw(im)

    # a fine pinstripe just inside the edge
    d.rounded_rectangle([P(9), P(9), P(G.FW - 9), P(G.FH - 9)], radius=P(G.CORNER - 8), outline=INK_SOFT, width=int(P(1.0)))

    # strip A: the dwell stage, tied by a chocolate line and arcs on the right of its knobs
    cx = G.COLS[0]
    reach = G.R_BIG + 14
    for v, r in ((G.ROWS[0], reach), (G.ROWS[1], reach), (G.ROWS[2], G.R_SMALL + 10)):
        arc(d, cx, v, r, -42, 42, INK, 2.2)
    lx = cx + reach - 1
    line(d, [(lx, G.ROWS[0]), (lx, G.ROWS[2])], INK, 2.2)
    line(d, [(cx + G.R_SMALL + 9, G.ROWS[2]), (lx, G.ROWS[2])], INK, 2.2)

    # strip C: the springs, tied by a red coil on the left of its knobs
    cx = G.COLS[2]
    for v, r in ((G.ROWS[0], reach), (G.ROWS[1], reach), (G.ROWS[2], G.R_SMALL + 10)):
        arc(d, cx, v, r, 138, 222, RED, 2.2)
    lx = cx - reach + 1
    coil(d, lx, G.ROWS[0] - 8, lx, G.ROWS[2] + 8, 5.0, 17, RED, 2.0, mix(RED, BODY, 0.5))
    line(d, [(lx, G.ROWS[2]), (cx - G.R_SMALL - 9, G.ROWS[2])], RED, 2.2)

    # the knobs: a faint seat ring, the printed name under each
    for name, (col, row, r) in G.KNOBS.items():
        u, v = G.COLS[col], G.ROWS[row]
        arc(d, u, v, r + 3, 0, 360, mix(INK, BODY, 0.55), 1.0)
        if r == G.R_BIG:
            # a printed scale over the travel, as on the clock knob
            for k in range(11):
                a = math.radians(-150 + 300 * k / 10)
                if abs(math.sin(a)) > 0.62 and math.cos(a) > -0.72:
                    continue                    # the stage's arc passes there
                r0, r1 = r + 6, r + (11 if k in (0, 5, 10) else 9)
                line(d, [(u + math.sin(a) * r0, v - math.cos(a) * r0), (u + math.sin(a) * r1, v - math.cos(a) * r1)], INK, 1.2)
        label = "TANK" if name == "Tank Type" else name.upper()
        tracked(d, u, v + r + (18 if r == G.R_BIG else 21), label, 18.5 if r == G.R_BIG else 17.5, weight=640, track=0.8)

    # the tank names round the 8-way TANK knob
    u, v, r = G.knob_uv("Tank Type")
    for k, name in enumerate(TANK_NAMES):
        a = math.radians(-G.TANK_SWEEP / 2 + G.TANK_SWEEP * k / 7)
        sa, ca = math.sin(a), math.cos(a)
        line(d, [(u + sa * (r + 4), v - ca * (r + 4)), (u + sa * (r + 9), v - ca * (r + 9))], INK, 1.8)
        anchor = "l" if sa > 0.2 else ("r" if sa < -0.2 else "m")
        x = u + sa * (r + 13)
        y = v - ca * (r + 14)
        if k in (3, 4):                                             # DUO and MICRO sit at the top of the ring
            anchor = "r" if k == 3 else "l"
            x = u + (-7 if k == 3 else 7)
            y -= 1
        tracked(d, x, y, name, 13.6, weight=650, track=0.5, anchor=anchor)

    # jack names along the edges
    for text, u, rot in (("OUT", 20, 90), ("IN", G.FW - 20, -90)):
        f = geo(15, 620)
        tw = int(d.textlength(text, font=f) + P(6))
        t = Image.new("RGBA", (tw, int(P(22))), (0, 0, 0, 0))
        ImageDraw.Draw(t).text((tw / 2, P(11)), text, font=f, fill=INK, anchor="mm")
        t = t.rotate(rot, expand=True, resample=Image.BICUBIC)
        im.alpha_composite(t, (int(P(u) - t.width / 2), int(P(G.JACK_V) - t.height / 2)))
    d = ImageDraw.Draw(im)

    # the name band: SPRINGZ knocked out of chocolate, the red stripe, the spring window
    u0, v0, u1, v1 = G.BAND
    d.rectangle([P(u0), P(v0), P(u1), P(v1)], fill=INK)
    d.rectangle([P(u0), P(G.STRIPE[0]), P(u1), P(G.STRIPE[1])], fill=RED)
    tracked(d, u0 + 20, (v0 + v1) / 2 + 0.5, "SPRINGZ", 30, fill=BODY_HI, weight=760, track=7.0, anchor="l")
    wu, wv, wr = G.WINDOW
    for rr, col in ((wr + 4, BODY), (wr, INK), (wr * 0.84, (246, 238, 218))):
        d.ellipse([P(wu - rr), P(wv - rr), P(wu + rr), P(wv + rr)], fill=col)
    # the little spring inside is real wire (render_pedal.py); printed here: the two posts it hangs from
    for s in (-1, 1):
        d.ellipse([P(wu + s * wr * 0.66 - 3), P(wv - 3), P(wu + s * wr * 0.66 + 3), P(wv + 3)], fill=INK)

    tracked(d, G.FW / 2, G.TAGLINE_V, "SPRING  REVERB  TANK", 13.5, fill=INK_SOFT, weight=640, track=3.6)

    # footswitch names beside their lamps (towards the middle), the line between the switches, our mark in the middle
    tracked(d, G.LEDS["Bright"][0] + 20, G.LED_V, "BRIGHT", 17, weight=680, track=1.4, anchor="l")
    tracked(d, G.LEDS["Hold"][0] - 20, G.LED_V, "HOLD", 17, weight=680, track=1.4, anchor="r")
    mu, mv, mw = G.MARK
    for a, b in ((G.FOOTSWITCHES["Bright"][0] + G.FS_HALF + 9, mu - mw / 2 - 12),
                 (mu + mw / 2 + 12, G.FOOTSWITCHES["Hold"][0] - G.FS_HALF - 9)):
        line(d, [(a, G.FS_V), (b, G.FS_V)], INK_SOFT, 1.2)
        for x in (a, b):
            d.ellipse([P(x - 2.4), P(G.FS_V - 2.4), P(x + 2.4), P(G.FS_V + 2.4)], fill=INK_SOFT)
    m = gc_mark.mask(P(mw))
    gc_mark.stamp(im, P(mu) - m.width / 2, P(mv) - m.height / 2, P(mw), INK)
    return im.convert("RGB")


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "chassis"), exist_ok=True)
    out = os.path.join(HERE, "chassis", "face.png")
    paint().save(out, optimize=True)
    print("wrote " + out)
