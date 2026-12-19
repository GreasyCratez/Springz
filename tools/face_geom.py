"""Springz face geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and make_skin.py.
No imports on purpose: Blender's Python reads it too.

Face units: 480 wide x 616 tall, origin top left. The layout is the 1.3.0 face (three strips of knobs, the name band with
the spring window, two footswitches with their lamps and our mark between them), a little narrower so the pedal stands
upright with the deck beside it.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 480, 616
PED_W = 3.80                        # inches across
UNIT = PED_W / FW                   # inches per face unit
PED_L = FH * UNIT                   # about 4.88 long
H = 0.90                            # the box's height
CORNER = 30                         # corner radius in plan, face units

COLS = (80, 240, 400)               # the three strips
ROWS = (80, 200, 318)               # knob centres, top to bottom
R_BIG, R_SMALL = 40, 31             # knob skirt radius, face units

# name -> (column, row, radius)
KNOBS = {"Dwell": (0, 0, R_BIG), "Tone": (0, 1, R_BIG), "Shake": (0, 2, R_SMALL),
         "Mix": (1, 0, R_BIG), "Decay": (1, 1, R_BIG), "Tank Type": (1, 2, R_SMALL),
         "Tension": (2, 0, R_BIG), "Drip": (2, 1, R_BIG), "Coupling": (2, 2, R_SMALL)}
CAP = 0.76                          # the cream cap's radius as a share of the skirt's
TANK_SWEEP = 270.0                  # the tank knob is an 8-step clock knob

BAND = (50, 398, 436, 428)          # the name band (u0, v0, u1, v1); the red stripe runs under it
STRIPE = (431, 440)
WINDOW = (420, 418, 31)             # the spring window: centre and outer radius
TAGLINE_V = 463
LED_V = 496
LEDS = {"Bright": (80, LED_V), "Hold": (400, LED_V)}
LED_R = 10.0
FS_V = 557
FOOTSWITCHES = {"Bright": (80, FS_V), "Hold": (400, FS_V)}
FS_HALF = 33                        # half the side of the square bezel
MARK = (240, 557, 114)              # the Greasy.wtf mark: centre and width
JACK_V = 318                        # side jacks: OUT on the left, IN on the right


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT


def knob_uv(name):
    col, row, r = KNOBS[name]
    return COLS[col], ROWS[row], r
