"""bent_spec.py - Springz's BENT page: what goes on the lavender board (drawn by tools/bent_board.py).

The board is the reverb unit's guts: the spring pan with its drive and pickup transducers, and the things people do
to springs when nobody is looking. The bends:
  KICK    a solenoid that hits the pan on every PULSE step     -> the dub "crash", on the MPC's tempo
  RATTLE  a loose spring hanging off the pan                     -> clank and buzz when the springs swing wide
  FINGER  two brass contacts on the springs                      -> a finger choking and detuning the springs
  PULL    a tension screw on the spring hook                     -> the springs stretched and let go: pitch bends, boing
  HOWL    a bodge lead from the pickup back to the drive coil    -> re-amped feedback, held to a roar
  SCRAPE  a screwdriver dragged along a spring on the off-beats   -> the spring "zap", up and down strokes in turn
  PULSE   the step for KICK and SCRAPE (1/4, 1/8, 1/16)
  BEND    the toggle that switches all of it in (down = the stock reverb, bit for bit)

tools/bent_board.py is an unmodified copy of the family's master file. Two things it does not have yet are added here
at import time (and could later be folded into the master copy): the "lavender" mask (Spring Tank's own colour, 2026-12-05) and the coiled
snake mascot.

1.4.0 (2026-12-08): SCRAPE replaced 1.2.0's TREM (a lamp and a photocell, an amp tremolo the MATRIX page's AMP mod
already does). The lamp and the cell left the board; the screwdriver lies across the second spring.
"""

import math

from PIL import Image, ImageChops, ImageDraw

import bent_board as bb

# ---- the lavender mask (sub, pour, hi, hi2, hatch, panel, line, dim, edge, bevel) ----------------------
bb.MASKS["lavender"] = dict(sub=(36, 28, 54), pour=(98, 82, 140), hi=(116, 98, 160), hi2=(146, 128, 192),
                           hatch=(140, 122, 186), panel=(22, 17, 34), line=(228, 220, 244),
                           dim=(212, 202, 236), edge=(22, 15, 36), bevel=(128, 108, 176))

# ---- the coiled snake mascot: a snake that is also a spring --------------------------------------------------------
_master_mascot = bb.mascot_mask


def _mascot(kind, x, y, s=1.0):
    if kind != "snake":
        return _master_mascot(kind, x, y, s)
    size = (bb.W * bb.K, bb.H * bb.K)
    state = dict(m=Image.new("L", size, 0))

    def lay(fill, rim):
        # rim and not fill -> 0 (a dark gap where this stretch passes over earlier ones), fill -> 255; plain PIL, so the
        # tool runs where there is no numpy
        state["m"] = ImageChops.lighter(ImageChops.subtract(state["m"], rim), fill)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def stamp(samples, cut=True, skip=0):
        """Lays one stretch of body over what is there: a dark rim first (so loops read as separate), then the fill."""
        fill = Image.new("L", size, 0)
        rim = Image.new("L", size, 0)
        df, dr = ImageDraw.Draw(fill), ImageDraw.Draw(rim)
        for k, (px, py, r) in enumerate(samples):
            ax, ay = T(px, py)
            bb._ell(df, ax, ay, r * s, r * s, 255)
            if cut and k >= skip:
                bb._ell(dr, ax, ay, (r + 2.2) * s, (r + 2.2) * s, 255)
        lay(fill, rim)

    # a rattlesnake coiled like a spring: loops stacked from a wide base up to a narrow top, the tail (with its
    # rattle) at the base, the neck rising out of the top loop and the head looking left with its tongue out
    cx, turns, n = 100, 2.25, 900
    a0 = 180.0
    body = []
    for i in range(n + 1):
        u = i / n
        ang = math.radians(a0 + u * 360 * turns)
        R = 74 - 40 * u
        cyy = 152 - 62 * u
        px, py = cx + math.cos(ang) * R, cyy + math.sin(ang) * R * 0.42
        r = 2.2 + 8.8 * min(1.0, u / 0.16) + 1.6 * u
        body.append((px, py, r))
    # the rattle on the tail tip: beads rising up and out
    tx, ty, _ = body[0]
    for k in range(4):
        bead = Image.new("L", size, 0)
        db = ImageDraw.Draw(bead)
        bx, by = T(tx - 3 - k * 3.0, ty - 6 - k * 7.5)
        rx, ry = (6.4 - k * 0.9) * s, (4.6 - k * 0.5) * s
        rim = Image.new("L", size, 0)
        ImageDraw.Draw(rim).ellipse([bb.P(bx - rx - 1.6 * s), bb.P(by - ry - 1.6 * s), bb.P(bx + rx + 1.6 * s), bb.P(by + ry + 1.6 * s)], fill=255)
        db.ellipse([bb.P(bx - rx), bb.P(by - ry), bb.P(bx + rx), bb.P(by + ry)], fill=255)
        lay(bead, rim)
    # the body in half-turn stretches, each laid over the ones before it (the first few samples of each stretch do not
    # cut, so the joins stay seamless)
    step = n // int(turns * 4)
    for k0 in range(0, n + 1, step):
        stamp(body[k0:k0 + step + 1], cut=k0 > 0, skip=30)
    # the neck: out of the back of the top loop, up in an S, into the head
    ex, ey, er = body[-1]
    hx, hy = ex - 10, ey - 74
    neck = bb.bezier((ex, ey), (ex + 22, ey - 22), (hx + 30, hy + 34), (hx + 12, hy + 2), 80)
    stamp([(px, py, er - 1.2 * k / 80) for k, (px, py) in enumerate(neck)], cut=True, skip=24)
    head = Image.new("L", size, 0)
    hp = [T(hx + 18, hy - 12), T(hx - 2, hy - 15), T(hx - 20, hy - 10), T(hx - 30, hy - 1), T(hx - 22, hy + 8),
          T(hx - 2, hy + 12), T(hx + 16, hy + 12), T(hx + 24, hy)]
    ImageDraw.Draw(head).polygon(bb.pts(hp), fill=255)
    mi = ImageChops.lighter(state["m"], head)
    d = ImageDraw.Draw(mi)
    bb._ell(d, *T(hx - 8, hy - 5), 4.0 * s, 4.0 * s, 0)            # eye
    bb._ell(d, *T(hx - 7, hy - 6), 1.5 * s, 1.5 * s, 255)          # glint
    d.line(bb.pts([T(hx - 26, hy + 4), T(hx + 4, hy + 6)]), fill=0, width=bb.PW(1.6 * s))   # the mouth line
    # diamonds down the back as gold dots, on the front of each loop; the forked tongue as gold lines
    for i in range(70, n - 20, 34):
        px, py, _ = body[i]
        ang = math.radians(a0 + i / n * 360 * turns)
        if math.sin(ang) > 0.25:
            dots.append((*T(px, py), 2.3 * s))
    extras.append(([T(hx - 30, hy + 2), T(hx - 46, hy + 4)], 2.0))
    extras.append(([T(hx - 46, hy + 4), T(hx - 56, hy - 3)], 1.7))
    extras.append(([T(hx - 46, hy + 4), T(hx - 55, hy + 12)], 1.7))
    return mi, extras, dots


bb.mascot_mask = _mascot

# ---- the parts ------------------------------------------------------------------------------------------------------
P, PW = bb.P, bb.PW
PAN = (300, 214, 880, 336)       # the spring pan (x0, y0, x1, y1)
SPRING_Y = (250, 300)


def spring_pan(d):
    x0, y0, x1, y1 = PAN
    # pan: zinc plate with a folded lip
    d.rounded_rectangle([P(x0), P(y0), P(x1), P(y1)], radius=P(6), fill=(150, 152, 150), outline=(84, 86, 84), width=PW(1.4))
    d.rounded_rectangle([P(x0 + 6), P(y0 + 6), P(x1 - 6), P(y1 - 6)], radius=P(4), fill=(128, 130, 128))
    d.line(bb.pts([(x0 + 10, y0 + 8), (x1 - 10, y0 + 8)]), fill=(196, 198, 196), width=PW(2))
    for hx in (x0 + 18, x1 - 18):                          # mounting holes
        for hy in (y0 + 18, y1 - 18):
            d.ellipse([P(hx - 5), P(hy - 5), P(hx + 5), P(hy + 5)], fill=(60, 62, 60), outline=(196, 198, 196), width=PW(1))
    # transducers: drive coil (IN) and pickup (OUT), each with its copper winding
    for tx, lab in ((x0 + 34, "IN"), (x1 - 34, "OUT")):
        d.rounded_rectangle([P(tx - 22), P(y0 + 22), P(tx + 22), P(y1 - 22)], radius=P(3), fill=(34, 34, 36), outline=(90, 92, 96), width=PW(1))
        for k in range(9):
            yy = y0 + 32 + k * (y1 - y0 - 64) / 8
            d.line(bb.pts([(tx - 14, yy), (tx + 14, yy)]), fill=(196, 110, 46), width=PW(2.4))
        bb.silk_text(d, (tx, y1 + 12), lab, 13, anchor="mm")
    # the springs: two long coils between the transducers, each hooked at both ends
    for sy in SPRING_Y:
        xs, xe = x0 + 58, x1 - 58
        d.line(bb.pts([(x0 + 44, sy), (xs, sy)]), fill=(214, 216, 220), width=PW(1.6))
        d.line(bb.pts([(xe, sy), (x1 - 44, sy)]), fill=(214, 216, 220), width=PW(1.6))
        x = xs
        while x < xe:
            d.ellipse([P(x - 2.6), P(sy - 8), P(x + 2.6), P(sy + 8)], outline=(232, 234, 238), width=PW(1.1))
            x += 3.4
        d.line(bb.pts([(xs, sy + 9), (xe, sy + 9)]), fill=(70, 72, 74), width=PW(1))   # shadow of the coil


def solenoid(d, x, y):
    """A pull solenoid lying on its side, plunger toward the pan."""
    d.rounded_rectangle([P(x - 46), P(y - 22), P(x + 34), P(y + 22)], radius=P(4), fill=(70, 72, 76), outline=(30, 30, 32), width=PW(1))
    for k in range(14):
        xx = x - 38 + k * 5
        d.line(bb.pts([(xx, y - 18), (xx, y + 18)]), fill=(204, 116, 50) if k % 2 else (168, 90, 36), width=PW(3))
    d.rectangle([P(x + 34), P(y - 6), P(x + 70), P(y + 6)], fill=(206, 208, 212), outline=(96, 98, 104), width=PW(1))
    d.ellipse([P(x + 64), P(y - 9), P(x + 78), P(y + 9)], fill=(226, 228, 232), outline=(96, 98, 104), width=PW(1))
    bb.silk_text(d, (x - 6, y + 36), "SOL1 12V", 13, anchor="mm")


def parts(d, lyr):
    _ = lyr
    spring_pan(d)
    bb.silk_text(d, (PAN[0] + 290, PAN[3] + 6), "T1  2-SPRING PAN  33/41 ms", 13)
    solenoid(d, 196, 276)
    # finger contacts on spring 1, the tension screw on the far hook bracket
    bb.body_contact(d, 540, SPRING_Y[0])
    bb.body_contact(d, 604, SPRING_Y[0])
    d.rounded_rectangle([P(818), P(186), P(866), P(214)], radius=P(3), fill=(170, 172, 170), outline=(84, 86, 84), width=PW(1))
    bb.trimpot(d, 842, 198, 22, 30)
    bb.silk_text(d, (842, 176), "RV2", 12, anchor="mm")
    # the dwell driver
    bb.dip(d, 262, 410, 8, 74, 40, ["DWELL", "DRV"], print_size=11)
    bb.silk_text(d, (262, 452), "U1", 13, anchor="mm")


def screwdriver(d, tip, end, handle_len=74):
    """A flat screwdriver lying on the board, its blade on a spring (SCRAPE)."""
    (tx, ty), (ex, ey) = tip, end
    L = math.hypot(ex - tx, ey - ty)
    ux, uy = (ex - tx) / L, (ey - ty) / L
    nx, ny = -uy, ux

    def quad(a, b, wa, wb):
        return bb.pts([(a[0] + nx * wa, a[1] + ny * wa), (b[0] + nx * wb, b[1] + ny * wb),
                       (b[0] - nx * wb, b[1] - ny * wb), (a[0] - nx * wa, a[1] - ny * wa)])
    hs = (ex - ux * handle_len, ey - uy * handle_len)          # where the handle starts
    blade = (tx + ux * 10, ty + uy * 10)
    d.polygon(quad((tx, ty), blade, 4.2, 2.4), fill=(214, 218, 224), outline=(96, 100, 108))          # flat blade
    d.polygon(quad(blade, hs, 2.6, 2.6), fill=(196, 200, 206), outline=(96, 100, 108))               # shaft
    d.line(bb.pts([(blade[0] + nx * 1.0, blade[1] + ny * 1.0), (hs[0] + nx * 1.0, hs[1] + ny * 1.0)]),
           fill=(244, 246, 250), width=PW(1))                                                             # shine
    ferrule = (hs[0] + ux * 8, hs[1] + uy * 8)
    d.polygon(quad(hs, ferrule, 7, 8), fill=(170, 150, 90), outline=(90, 74, 40))
    d.polygon(quad(ferrule, (ex, ey), 10, 11), fill=(232, 150, 30), outline=(120, 70, 10))           # amber handle
    for k in range(1, 6):                                                                             # grip flutes
        a = (ferrule[0] + ux * (k * (handle_len - 8) / 6), ferrule[1] + uy * (k * (handle_len - 8) / 6))
        d.line(bb.pts([(a[0] + nx * 8, a[1] + ny * 8), (a[0] - nx * 8, a[1] - ny * 8)]), fill=(180, 100, 14), width=PW(1.4))
    d.line(bb.pts([(ferrule[0] + nx * 5 + ux * 4, ferrule[1] + ny * 5 + uy * 4),
                   (ex + nx * 6 - ux * 6, ey + ny * 6 - uy * 6)]), fill=(255, 214, 140), width=PW(1.6))   # handle shine
    # scratch marks on the coil where the blade has been dragged along it
    sy = SPRING_Y[1]
    for k in range(6):
        x = tx - 44 + k * 7
        d.line(bb.pts([(x, sy - 9), (x + 3, sy + 9)]), fill=(250, 250, 255), width=PW(0.8))


def on_tape(d, lyr):
    _ = lyr
    screwdriver(d, (492, SPRING_Y[1] + 2), (572, 448))
    # the loose spring: a short coil dangling off the pan's lip
    x0, y0 = 392, 204
    for k in range(15):
        d.ellipse([P(x0 + k * 3.4 - 2.4), P(y0 - 7), P(x0 + k * 3.4 + 2.4), P(y0 + 7)], outline=(236, 238, 240), width=PW(1.1))
    bb.leads(d, (x0 - 16, y0 + 4), (x0, y0), 1.6)


PRODUCT = "Springz"
TABS = ["TANK", "CIRCUIT", "MOD", "BENT"]
ACTIVE = 3
DEMO = {"Kick": (0.6, "60 %"), "Rattle": (0.35, "35 %"), "Finger": (0.0, "0 %"), "Pull": (0.45, "45 %"),
        "Howl": (0.25, "25 %"), "Scrape": (0.7, "70 %"), "Pulse": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="lavender",
    title="SPRINGZ",
    rev="REV GC-28",
    mascot=("snake", 950, 232, 0.86),
    seed=19,
    top=[
        dict(kind="knob", param="Kick", name="Kick", to=(196, 254)),
        dict(kind="knob", param="Rattle", name="Rattle", to=(446, 196)),
        dict(kind="knob", param="Finger", name="Finger", to=(668, 196)),
        dict(kind="knob", param="Pull", name="Pull", to=(842, 172), pad_dx=40),
    ],
    bottom=[
        dict(kind="knob", param="Howl", name="Howl", to=(334, 346)),
        dict(kind="knob", param="Scrape", name="Scrape", to=(578, 450)),
        dict(kind="seg", param="Pulse", name="Pulse", options=["1/4", "1/8", "1/16"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(PAN[0] + 34, PAN[3] - 4), (PAN[0] + 34, 372), (300, 410)],          # drive coil <- U1
        [(PAN[2] - 34, PAN[3] - 4), (PAN[2] - 34, 372), (850, 388), (760, 388)],   # pickup -> out (via to the jack)
    ],
    vias=[(760, 388, 4.2)],
    parts=parts,
    tape=[(420, 206, 92, 24, -3, 17)],
    on_tape=on_tape,
    wires=[
        ((PAN[2] - 34, 226), (820, 150), (360, 150), (PAN[0] + 34, 226), (230, 60, 40)),     # HOWL: pickup -> drive
        ((668, 200), (660, 226), (640, 236), (612, 246), (236, 236, 236)),                   # finger contacts
    ],
    leads=[((376, 208), (300, 186), 200, 120, (40, 40, 40), 46)],
    glue=[(214, 300, 22, 12)],
    sticker=(1196, 206),
    notes=[
        (60, 176, "kick the pan", 19, -4),
        (470, 166, "loose one", 18, 3),
        (690, 210, "finger", 18, -3),
        (880, 160, "stretch it", 19, 4),
        (40, 330, "out -> in", 20, -3),
        (40, 354, "= HOWL", 20, -3),
        (612, 430, "scrape it", 19, 3),
        (1060, 452, "flip it", 20, -5),
    ],
    arrows=[[(108, 206), (140, 236), (160, 258)]],
    skulls=[(930, 300, 9)],
    stars=[(128, 166), (1244, 452)],
    tag=(1150, 430),
    legend=(660, 404),
)
