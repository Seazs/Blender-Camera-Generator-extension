"""Detailed test scene for evaluating PlenoGS accuracy (procedural, no external assets).

    blender -b --python tests/make_detailed_scene.py -- <out_dir> [samples] [n_views]

Writes <out_dir>/plenogs_detailed.blend and <out_dir>/detailed_ideal.png (frame 1).

Content, all within ~0.3 m of the target and ~0.45-0.75 m from the cameras:
  * resolution targets: Siemens star (36 spokes) and bar patterns of increasing
    frequency, plus a fine checker. Aliasing and blur are easy to read on them.
  * embossed text on the objects ("PlenoGS", "ULB", digits, a small line of text)
  * procedural textures: bricks, wood, marble, noise, voronoi cells
  * smooth, sharp-edged, concave and thin shapes (Suzanne, box, cylinder, torus, cone)
Views: Fibonacci dome around the target, so the scene is seen from every side.
"""
import math, pathlib, sys

import addon_utils
import bpy

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = pathlib.Path(args[0] if args else ".").resolve()
samples = int(args[1]) if len(args) > 1 else 64
n_views = int(args[2]) if len(args) > 2 else 40
out.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("CamGen_v2", default_set=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'


# ------------------------------------------------------------------ materials
def new_mat(name):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    return m, nt, bsdf


def flat_mat(name, color, rough=0.5):
    m, nt, bsdf = new_mat(name)
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = rough
    return m


def tex_coord(nt, kind='Object', scale=1.0):
    tc = nt.nodes.new('ShaderNodeTexCoord')
    if scale == 1.0:
        return tc.outputs[kind]
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs[kind], mp.inputs['Vector'])
    return mp.outputs['Vector']


def ramp(nt, fac, c0, c1, interp='LINEAR'):
    r = nt.nodes.new('ShaderNodeValToRGB')
    r.color_ramp.interpolation = interp
    r.color_ramp.elements[0].color = (*c0, 1)
    r.color_ramp.elements[1].color = (*c1, 1)
    nt.links.new(fac, r.inputs['Fac'])
    return r.outputs['Color']


def brick_mat():
    m, nt, bsdf = new_mat("bricks")
    b = nt.nodes.new('ShaderNodeTexBrick')
    nt.links.new(tex_coord(nt, 'Object', 1.0), b.inputs['Vector'])
    b.inputs['Scale'].default_value = 18.0
    b.inputs['Color1'].default_value = (0.55, 0.18, 0.1, 1)
    b.inputs['Color2'].default_value = (0.35, 0.12, 0.07, 1)
    b.inputs['Mortar'].default_value = (0.85, 0.82, 0.75, 1)
    b.inputs['Mortar Size'].default_value = 0.015
    nt.links.new(b.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.8
    return m


def wood_mat():
    m, nt, bsdf = new_mat("wood_floor")
    w = nt.nodes.new('ShaderNodeTexWave')
    w.wave_type = 'RINGS'
    w.inputs['Scale'].default_value = 12.0
    w.inputs['Distortion'].default_value = 6.0
    w.inputs['Detail'].default_value = 4.0
    nt.links.new(tex_coord(nt, 'Object', 1.0), w.inputs['Vector'])
    col = ramp(nt, w.outputs['Fac'], (0.45, 0.27, 0.12), (0.18, 0.09, 0.04))
    # fine checker overlay to give the floor high-frequency texture everywhere
    ch = nt.nodes.new('ShaderNodeTexChecker')
    ch.inputs['Scale'].default_value = 60.0
    ch.inputs['Color1'].default_value = (1, 1, 1, 1)
    ch.inputs['Color2'].default_value = (0.75, 0.75, 0.75, 1)
    nt.links.new(tex_coord(nt, 'Object', 1.0), ch.inputs['Vector'])
    mix = nt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs['Factor'].default_value = 1.0
    nt.links.new(col, mix.inputs['A'])
    nt.links.new(ch.outputs['Color'], mix.inputs['B'])
    nt.links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.6
    return m


def marble_mat():
    m, nt, bsdf = new_mat("marble")
    n = nt.nodes.new('ShaderNodeTexNoise')
    n.inputs['Scale'].default_value = 25.0
    n.inputs['Detail'].default_value = 12.0
    n.inputs['Distortion'].default_value = 2.5
    nt.links.new(tex_coord(nt, 'Object', 1.0), n.inputs['Vector'])
    col = ramp(nt, n.outputs['Fac'], (0.95, 0.93, 0.9), (0.15, 0.2, 0.35))
    nt.links.new(col, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.25
    return m


def voronoi_mat():
    m, nt, bsdf = new_mat("cells")
    v = nt.nodes.new('ShaderNodeTexVoronoi')
    v.inputs['Scale'].default_value = 60.0
    nt.links.new(tex_coord(nt, 'Object', 1.0), v.inputs['Vector'])
    nt.links.new(v.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.5
    return m


def noise_color_mat(name, scale, c0, c1):
    m, nt, bsdf = new_mat(name)
    n = nt.nodes.new('ShaderNodeTexNoise')
    n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = 8.0
    nt.links.new(tex_coord(nt, 'Object', 1.0), n.inputs['Vector'])
    nt.links.new(ramp(nt, n.outputs['Fac'], c0, c1), bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.45
    return m


def stripes_mat(name, scale):
    m, nt, bsdf = new_mat(name)
    w = nt.nodes.new('ShaderNodeTexWave')
    w.wave_type = 'BANDS'
    w.bands_direction = 'Z'
    w.inputs['Scale'].default_value = scale
    nt.links.new(tex_coord(nt, 'Object', 1.0), w.inputs['Vector'])
    nt.links.new(ramp(nt, w.outputs['Fac'], (0.95, 0.85, 0.1), (0.05, 0.05, 0.05), 'CONSTANT'),
                 bsdf.inputs['Base Color'])
    return m


def siemens_star_mat(spokes=36):
    """Black/white spokes from the UV centre + three thin rings (resolution target)."""
    m, nt, bsdf = new_mat("siemens_star")
    uv = tex_coord(nt, 'UV')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(uv, sep.inputs[0])
    def math_node(op, a, b=None, val=None):
        n = nt.nodes.new('ShaderNodeMath'); n.operation = op
        nt.links.new(a, n.inputs[0])
        if b is not None:
            nt.links.new(b, n.inputs[1])
        elif val is not None:
            n.inputs[1].default_value = val
        return n.outputs[0]
    x = math_node('SUBTRACT', sep.outputs['X'], val=0.5)
    y = math_node('SUBTRACT', sep.outputs['Y'], val=0.5)
    ang = math_node('ARCTAN2', y, x)
    s = math_node('SINE', math_node('MULTIPLY', ang, val=spokes / 2.0))
    spokes_bw = math_node('GREATER_THAN', s, val=0.0)
    r = math_node('SQRT', math_node('ADD', math_node('MULTIPLY', x, x), math_node('MULTIPLY', y, y)))
    ring = math_node('GREATER_THAN', math_node('SINE', math_node('MULTIPLY', r, val=2 * math.pi * 8)), val=0.97)
    disk = math_node('LESS_THAN', r, val=0.45)
    star = math_node('MULTIPLY', spokes_bw, disk)
    val = math_node('MAXIMUM', math_node('SUBTRACT', star, ring), val=0.0)
    col = ramp(nt, val, (0.03, 0.03, 0.03), (0.95, 0.95, 0.95), 'CONSTANT')
    nt.links.new(col, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.7
    return m


def bars_mat():
    """Bar groups of increasing frequency along U (resolution target)."""
    m, nt, bsdf = new_mat("bar_target")
    uv = tex_coord(nt, 'UV')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(uv, sep.inputs[0])
    def mn(op, a, b=None, val=None):
        n = nt.nodes.new('ShaderNodeMath'); n.operation = op
        nt.links.new(a, n.inputs[0])
        if b is not None:
            nt.links.new(b, n.inputs[1])
        elif val is not None:
            n.inputs[1].default_value = val
        return n.outputs[0]
    u, v = sep.outputs['X'], sep.outputs['Y']
    # bars along v, frequency growing exponentially with u: f = 10 * 2^(4u) cycles per unit
    two = nt.nodes.new('ShaderNodeValue'); two.outputs[0].default_value = 2.0
    expo = mn('POWER', two.outputs[0], mn('MULTIPLY', u, val=4.0))
    phase = mn('MULTIPLY', mn('MULTIPLY', expo, v), val=2 * math.pi * 10.0)
    bars = mn('GREATER_THAN', mn('SINE', phase), val=0.0)
    col = ramp(nt, bars, (0.03, 0.03, 0.03), (0.95, 0.95, 0.95), 'CONSTANT')
    nt.links.new(col, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.7
    return m


# ------------------------------------------------------------------ objects
def active():
    return bpy.context.view_layer.objects.active


def give(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return obj


def text(body, loc, rot, size, mat, extrude=0.0015, align='CENTER'):
    bpy.ops.object.text_add(location=loc, rotation=rot)
    t = active()
    t.data.body = body
    t.data.size = size
    t.data.extrude = extrude
    t.data.align_x = align
    t.data.align_y = 'CENTER'
    give(t, mat)          # stays a text object: editable in Edit Mode (Tab)
    return t


black = flat_mat("ink_black", (0.02, 0.02, 0.02), 0.6)
white = flat_mat("ink_white", (0.95, 0.95, 0.95), 0.6)
red = flat_mat("ink_red", (0.8, 0.05, 0.05), 0.5)
blue = flat_mat("ink_blue", (0.05, 0.15, 0.7), 0.5)

# floor
bpy.ops.mesh.primitive_plane_add(size=1.6, location=(0, 0, 0))
give(active(), wood_mat())

# central box with bricks + labels on every vertical face
bpy.ops.mesh.primitive_cube_add(size=0.08, location=(0, 0, 0.04))
box = give(active(), brick_mat())
labels = [("PlenoGS", (0, -0.0405, 0.05), (math.pi / 2, 0, 0)),
          ("ULB", (0.0405, 0, 0.05), (math.pi / 2, 0, math.pi / 2)),
          ("LISA", (0, 0.0405, 0.05), (math.pi / 2, 0, math.pi)),
          ("2026", (-0.0405, 0, 0.05), (math.pi / 2, 0, -math.pi / 2))]
for body, loc, rot in labels:
    text(body, loc, rot, 0.016 if len(body) > 4 else 0.022, white)
for i, (loc, rot) in enumerate([((0, -0.0405, 0.022), (math.pi / 2, 0, 0)),
                                ((0.0405, 0, 0.022), (math.pi / 2, 0, math.pi / 2))]):
    text("0123456789 abcdefghij", loc, rot, 0.0055, black, extrude=0.0006)
text("TOP", (0, 0, 0.0805), (0, 0, 0.3), 0.025, red)

# Siemens star on a stand (facing -y), bar target next to it (facing +x)
bpy.ops.mesh.primitive_plane_add(size=0.07, location=(-0.08, -0.08, 0.06),
                                 rotation=(math.pi / 2, 0, math.radians(-30)))
give(active(), siemens_star_mat())
bpy.ops.mesh.primitive_plane_add(size=0.07, location=(0.09, 0.07, 0.05),
                                 rotation=(math.pi / 2, 0, math.radians(120)))
give(active(), siemens_star_mat(24))
bpy.ops.mesh.primitive_plane_add(size=0.06, location=(0.1, -0.06, 0.035),
                                 rotation=(math.pi / 2, 0, math.radians(35)))
give(active(), bars_mat())
bpy.ops.mesh.primitive_plane_add(size=0.06, location=(-0.1, 0.06, 0.035),
                                 rotation=(math.pi / 2, 0, math.radians(215)))
give(active(), bars_mat())

# Suzanne (smooth, concave) with fine noise
bpy.ops.mesh.primitive_monkey_add(size=0.06, location=(0.06, 0.0, 0.035), rotation=(0, 0, 1.2))
mk = active(); mk.modifiers.new("s", 'SUBSURF').levels = 2
bpy.ops.object.shade_smooth()
give(mk, noise_color_mat("monkey_skin", 60.0, (0.85, 0.45, 0.15), (0.35, 0.12, 0.05)))

# marble sphere, voronoi cylinder with text, striped cone, checker torus
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.03, location=(-0.06, 0.02, 0.03), segments=64, ring_count=32)
bpy.ops.object.shade_smooth(); give(active(), marble_mat())
bpy.ops.mesh.primitive_cylinder_add(radius=0.022, depth=0.07, location=(0.0, 0.08, 0.035), vertices=64)
give(active(), voronoi_mat())
text("CAN", (0.0, 0.0575, 0.045), (math.pi / 2, 0, 0), 0.012, blue)
bpy.ops.mesh.primitive_cone_add(radius1=0.02, depth=0.05, location=(0.03, -0.09, 0.025), vertices=64)
give(active(), stripes_mat("cone_stripes", 30.0))
bpy.ops.mesh.primitive_torus_add(major_radius=0.025, minor_radius=0.007, location=(-0.02, -0.06, 0.007))
m, nt, bsdf = new_mat("torus_checker")
ch = nt.nodes.new('ShaderNodeTexChecker'); ch.inputs['Scale'].default_value = 300.0
ch.inputs['Color1'].default_value = (0.9, 0.1, 0.5, 1); ch.inputs['Color2'].default_value = (0.1, 0.9, 0.8, 1)
nt.links.new(tex_coord(nt, 'Object', 1.0), ch.inputs['Vector'])
nt.links.new(ch.outputs['Color'], bsdf.inputs['Base Color'])
give(active(), m)
# thin structures: a few pins
for k in range(5):
    a = 2 * math.pi * k / 5 + 0.3
    bpy.ops.mesh.primitive_cylinder_add(radius=0.0015, depth=0.06, vertices=16,
                                        location=(0.13 * math.cos(a), 0.13 * math.sin(a), 0.03))
    give(active(), flat_mat(f"pin{k}", ((k % 3 == 0) * 0.8 + 0.1, (k % 3 == 1) * 0.8 + 0.1, (k % 3 == 2) * 0.8 + 0.1), 0.3))

# floor writing (readable from above)
text("Gaussian Splatting test scene - plenoptic", (0, -0.15, 0.0003), (0, 0, 0), 0.01, black,
     extrude=0.0002)

# target + lights
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0.03))
target = active(); target.name = "PlenoGS_Target"
bpy.ops.object.light_add(type='AREA', location=(0.35, -0.35, 0.7))
L = active(); L.data.energy = 25; L.data.size = 0.6; L.rotation_euler = (0.5, 0.0, 0.8)
bpy.ops.object.light_add(type='AREA', location=(-0.4, 0.3, 0.5))
L = active(); L.data.energy = 8; L.data.size = 0.8; L.rotation_euler = (-0.6, -0.5, 0.0)
scene.world = bpy.data.worlds.new("world")
scene.world.color = (0.04, 0.045, 0.05)

# ------------------------------------------------------------------ camera + views
p = scene.cg_plenogs          # defaults = rabbit Raytrix calibration
p.samples = samples
bpy.ops.camgen2.plenogs_create_camera()
p.target = target
p.view_method = 'SPHERE'
p.n_views = n_views
p.radius = 0.6
p.elevation_min = math.radians(20)
p.elevation_max = math.radians(65)
bpy.ops.camgen2.plenogs_generate_views()
p.output_dir = "//plenoptic_dataset_detailed/"
p.n_points = 100000

# render frame 1 (OptiX if available, else CPU)
from CamGen_v2.plenoptic_gs import camera as pcam
if not pcam.enable_optix(bpy.context):
    scene.cycles.device = 'CPU'
scene.frame_set(1)
p.mode = 'IDEAL'
bpy.ops.camgen2.plenogs_apply_render()
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = str(out / "detailed_ideal.png")
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out / "plenogs_detailed.blend"))
print("DETAILED OK", out, "device", scene.cycles.device)
