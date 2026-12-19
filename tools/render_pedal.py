"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry] [-- --cpu]  (Blender 5.x), after
python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (1280 x 628, RGBA on a
transparent film with the pedal's own shadow; make_skin.py lays it over the desk), desk.png (--desk: the butcher-block
desk alone under the same lights, the background of the pages) and anchors.json (where every live part sits on the
screen). All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Prismz / Slicez / Junkz (handbook pedal-3d-process.md and desk-and-margins.md).
desk_wood.py's two textures are not checked in (about 7 MB); run it before this script.

The pedal: an ivory metal-flake enclosure with the printed face, nine knobs (a knurled aluminium skirt and a domed cream
cap; the chocolate pointer is a live film strip in the skin), two chrome footswitches on dark bezels, two lamp bezels,
a chrome-rimmed spring window holding a real little red spring, and a jack in each side wall.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS          # the desk alone (desk.png)
DRY = "--dry" in ARGS            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 12.0))
DIST = arg("dist", 22.0)
LENS = arg("lens", 70.0)
CAMX = arg("camx", 3.40)
SHX = arg("shx", -0.0115)
SHY = arg("shy", 0.0)
KEY = arg("key", 0.80)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in (() if "--cpu" in ARGS else ("OPTIX", "CUDA", "HIP", "METAL")):   # --cpu: when the GPU is full
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.07
    return m


IVORY = srgb((231, 221, 197))     # face_paint.BODY
chrome = material("Chrome", (0.86, 0.85, 0.83), 1.0, 0.09)
nickel = material("Satin nickel", (0.60, 0.59, 0.56), 1.0, 0.30)
knurl = material("Knurled aluminium", (0.66, 0.65, 0.63), 1.0, 0.27)
cream = material("Cream cap", srgb((240, 230, 204)), 0.0, 0.24, 0.7)
bezel = material("Dark bezel", srgb((46, 32, 24)), 0.0, 0.32, 0.4)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
wire = material("Red spring wire", srgb((196, 40, 26)), 0.35, 0.24, 0.5)
socket = material("Lamp socket", (0.02, 0.012, 0.008), 0.0, 0.4)

# the enamel: the painted face on the top, plain ivory on the walls, a fine flake under a clear coat
enamel = material("Ivory flake enamel", IVORY, 0.0, 0.46, 0.10)
nt = enamel.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Specular IOR Level"].default_value = 0.22      # or the chocolate print turns grey
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rng_ = nt.nodes.new("ShaderNodeMapRange")
rng_.inputs["From Min"].default_value = 0.55
rng_.inputs["From Max"].default_value = 0.90
mixn = nt.nodes.new("ShaderNodeMix")
mixn.data_type = "RGBA"
mixn.inputs["A"].default_value = (*IVORY, 1)
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 120
noise.inputs["Detail"].default_value = 0
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.10
bump.inputs["Distance"].default_value = 0.006
nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(40)
        for f in obj.data.polygons:
            f.use_smooth = True
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def slab(name, cx, cy, w, l, r, z0, z1, mat, bevel, segments=8):
    """A box with round corners in plan (radius r), its mesh in world coordinates so the print projects by x, y."""
    bm = bmesh.new()
    pts = []
    for qx, qy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(13):
            a = math.radians(a0 + 90 * i / 12)
            pts.append((cx + qx * (w / 2 - r) + r * math.cos(a), cy + qy * (l / 2 - r) + r * math.sin(a)))
    low = [bm.verts.new((x, y, z0)) for x, y in pts]
    high = [bm.verts.new((x, y, z1)) for x, y in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((low[i], low[j], high[j], high[i]))
    bm.faces.new(high)
    bm.faces.new(list(reversed(low)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, seg=160):
    """A turned part from a profile [(z, r)], closed with a point on the axis at the top."""
    bm = bmesh.new()
    loops = [[bm.verts.new((r * math.cos(i * math.tau / seg), r * math.sin(i * math.tau / seg), z)) for i in range(seg)]
             for z, r in profile]
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    top = bm.verts.new((0, 0, profile[-1][0] + 0.001))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def ring(name, x, y, z0, r_out, r_in, h, mat):
    """A rounded washer / rim: up the outside, over a half-round top, down the inside."""
    mid, half = (r_out + r_in) / 2, (r_out - r_in) / 2
    prof = [(0.0, r_out)] + [(h * math.sin(math.pi * i / 12), mid + half * math.cos(math.pi * i / 12)) for i in range(13)] + [(0.0, r_in)]
    bm = bmesh.new()
    seg = 128
    loops = [[bm.verts.new((r * math.cos(i * math.tau / seg), r * math.sin(i * math.tau / seg), z)) for i in range(seg)]
             for z, r in prof]
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def fluted(name, x, y, z0, r, h, flutes, depth, mat, bevel=0.010):
    """A knurled skirt: a prism whose rim waves in and out `flutes` times, with a chamfered shoulder."""
    bm = bmesh.new()
    seg = flutes * 4
    levels = [(0.0, 1.0), (h * 0.86, 0.985), (h, 0.90)]
    loops = []
    for z, k in levels:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rr = r * k * (1.0 - depth * (0.5 + 0.5 * math.cos(flutes * a)))
            loop.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    bm.faces.new(list(reversed(loops[0])))
    bm.faces.new(loops[-1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    return finish(o, name, mat, bevel, 2)


# the desk: an oiled butcher-block top (tools/desk_wood.py). Under the pedal it is the shadow catcher, so the plate
# carries the pedal's real shadow and the wood's warm bounce; with --desk it is rendered by itself.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, CAMX
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK

H, U = G.H, G.UNIT
slab("Enclosure", 0, 0, G.PED_W, G.PED_L, G.CORNER * U, 0.035, H, enamel, 0.11, 10)
slab("Base plate", 0, 0, G.PED_W - 0.06, G.PED_L - 0.06, G.CORNER * U, 0.0, 0.05, rubber, 0.01, 2)

# ---- nine knobs: a seat washer, a knurled aluminium skirt, a domed cream cap ----
anchors = {}
for name in G.KNOBS:
    u, v, r = G.knob_uv(name)
    x, y = G.model_xy(u, v)
    R = r * U
    Rc = R * G.CAP
    skirt = 0.20 if r == G.R_BIG else 0.17
    ring("Seat " + name, x, y, H, R * 1.04, R * 0.80, 0.016, nickel)
    fluted("Skirt " + name, x, y, H + 0.012, R, skirt, 56 if r == G.R_BIG else 44, 0.045, knurl)
    zs = H + 0.012 + skirt
    prof = [(0.0, Rc), (0.055, Rc * 0.985), (0.075, Rc * 0.95), (0.088, Rc * 0.86), (0.096, Rc * 0.55), (0.100, Rc * 0.25)]
    lathe("Cap " + name, x, y, zs - 0.004, prof, cream)
    ztop = zs - 0.004 + 0.101
    anchors[name] = dict(c=(x, y, ztop), ex=(x + Rc, y, ztop), ey=(x, y + Rc, ztop))

# ---- the spring window: a chrome rim and a real little spring between two posts ----
wu, wv, wr = G.WINDOW
wx, wy = G.model_xy(wu, wv)
ring("Window rim", wx, wy, H, wr * U * 1.04, wr * U * 0.80, 0.075, chrome)
coil_r, x0, x1 = 0.052, wx - wr * U * 0.64, wx + wr * U * 0.64
crv = bpy.data.curves.new("Spring", "CURVE")
crv.dimensions = "3D"
crv.bevel_depth = 0.0125
crv.bevel_resolution = 6
sp = crv.splines.new("POLY")
TURNS, N = 6, 240
pts = [(x0 - 0.01, wy, H + 0.066)]
for i in range(N + 1):
    t = i / N
    a = t * TURNS * math.tau
    pts.append((x0 + 0.02 + (x1 - x0 - 0.04) * t + coil_r * 0.35 * math.sin(a), wy + coil_r * 1.25 * math.sin(a), H + 0.066 + coil_r * math.cos(a) - coil_r))
pts.append((x1 + 0.01, wy, H + 0.066))
sp.points.add(len(pts) - 1)
for i, p in enumerate(pts):
    sp.points[i].co = (p[0], p[1], p[2] + 0.02, 1)
spring = bpy.data.objects.new("Spring", crv)
scene.collection.objects.link(spring)
crv.materials.append(wire)
for px_ in (x0 - 0.012, x1 + 0.012):
    cyl("Spring post", (px_, wy, H + 0.045), 0.024, 0.09, chrome, bevel=0.008, n=32)

# ---- lamps: a chrome bezel round a dark socket; the skin draws the lens ----
LEDS = {}
for name, (u, v) in G.LEDS.items():
    x, y = G.model_xy(u, v)
    rr = G.LED_R * U
    cyl("Lamp socket " + name, (x, y, H + 0.004), rr * 0.85, 0.008, socket, bevel=0.002, n=48)
    ring("Lamp bezel " + name, x, y, H, rr * 1.30, rr * 0.74, 0.042, chrome)
    LEDS[name] = (x, y, rr, H + 0.03)

# ---- footswitches: a dark square bezel, a chrome washer, a hex collar, a domed chrome cap ----
FSW = {}
for name, (u, v) in G.FOOTSWITCHES.items():
    x, y = G.model_xy(u, v)
    half = G.FS_HALF * U
    slab("Switch plate " + name, x, y, half * 2, half * 2, 0.075, H - 0.01, H + 0.045, bezel, 0.020, 4)
    ring("Switch washer " + name, x, y, H + 0.045, half * 0.88, half * 0.60, 0.040, chrome)
    nut = cyl("Switch nut " + name, (x, y, H + 0.085), half * 0.64, 0.080, nickel, bevel=0.012, n=6)
    nut.rotation_euler = (0, 0, math.radians(20))
    cyl("Switch bushing " + name, (x, y, H + 0.15), half * 0.50, 0.07, chrome, bevel=0.012)
    R = half * 0.46
    lathe("Switch cap " + name, x, y, H + 0.17,
          [(0.0, R), (0.09, R), (0.125, R * 0.96), (0.150, R * 0.84), (0.168, R * 0.58), (0.176, R * 0.28)], chrome)
    FSW[name] = (x, y, half)

# ---- jacks in the side walls ----
jy = G.model_xy(0, G.JACK_V)[1]
for side in (-1, 1):
    jx = side * G.PED_W / 2
    rot = (0, side * math.pi / 2, 0)
    cyl("Jack washer", (jx + side * 0.008, jy, 0.48), 0.215, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (jx + side * 0.040, jy, 0.48), 0.19, 0.055, chrome, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (jx + side * 0.095, jy, 0.48), 0.13, 0.065, nickel, rot, bevel=0.012)
    cyl("Jack bore", (jx + side * 0.130, jy, 0.48), 0.085, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 4.0, 12), 1500 * KEY, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 420 * KEY, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (9, 1, 5.5), 420 * KEY, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 380 * KEY, (1.0, 0.92, 0.82), 10, 1.2)

# camera: in front of and above the desk, the pedal framed on the left of the screen
target = Vector((CAMX, 0.0, H * 0.55))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors.items()}}
layout["leds"] = {n: dict(c=pixel((x, y, z)), r=round(pixel((x + rr, y, z))[0] - pixel((x, y, z))[0], 2))
                  for n, (x, y, rr, z) in LEDS.items()}
layout["footswitch"] = {}
for name, (x, y, half) in FSW.items():
    pts_ = [pixel((x + sx * half, y + sy * half, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (H, H + 0.35)]
    layout["footswitch"][name] = [min(p[0] for p in pts_), min(p[1] for p in pts_), max(p[0] for p in pts_), max(p[1] for p in pts_)]
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
OUTNAME = "desk.png" if DESK else ("pedal_draft.png" if DRAFT else "pedal.png")
if not DESK:
    (OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
if DESK:
    for ob in scene.objects:
        if ob.type in ("MESH", "CURVE") and ob is not catcher:
            ob.hide_render = True
scene.render.filepath = str(OUT / OUTNAME)
bpy.ops.render.render(write_still=True)
