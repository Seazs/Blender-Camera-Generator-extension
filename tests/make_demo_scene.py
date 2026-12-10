"""Build a demo scene for the PlenoGS camera and render one view in both models.

    blender -b --factory-startup --python tests/make_demo_scene.py -- <out_dir> [samples]

Writes <out_dir>/plenogs_demo.blend, <out_dir>/demo_ideal.png, <out_dir>/demo_realistic.png.
Camera = the real Raytrix 'rabbit' calibration (3840x2160, D 34.978 px, F 25 mm, ...),
8 orbit views at 0.6 m around a small still life.
"""
import pathlib, sys

import addon_utils
import bpy

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = pathlib.Path(args[0] if args else ".").resolve()
samples = int(args[1]) if len(args) > 1 else 32
out.mkdir(parents=True, exist_ok=True)
addon_utils.enable("CamGen_v2", default_set=True)

scene = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)


def mat(name, color, rough=0.5):
    m = bpy.data.materials.new(name)
    bsdf = m.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = rough
    return m


def checker_mat():
    m = bpy.data.materials.new("checker")
    nt = m.node_tree
    tex = nt.nodes.new('ShaderNodeTexChecker')
    tex.inputs['Scale'].default_value = 40.0
    tex.inputs['Color1'].default_value = (0.8, 0.8, 0.8, 1)
    tex.inputs['Color2'].default_value = (0.15, 0.15, 0.2, 1)
    nt.links.new(tex.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
    return m


bpy.ops.mesh.primitive_plane_add(size=1.2, location=(0, 0, 0))
bpy.context.object.data.materials.append(checker_mat())
bpy.ops.mesh.primitive_monkey_add(size=0.12, location=(0, 0, 0.07), rotation=(0, 0, 0.5))
m = bpy.context.object
m.modifiers.new("s", 'SUBSURF').levels = 2
bpy.ops.object.shade_smooth()
m.data.materials.append(mat("monkey", (0.8, 0.35, 0.1), 0.35))
bpy.ops.mesh.primitive_cube_add(size=0.06, location=(-0.09, 0.07, 0.03), rotation=(0, 0, 0.4))
bpy.context.object.data.materials.append(mat("cube", (0.1, 0.3, 0.8)))
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.035, location=(0.09, -0.06, 0.035))
bpy.ops.object.shade_smooth()
bpy.context.object.data.materials.append(mat("sphere", (0.2, 0.7, 0.25), 0.2))
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0.04))
target = bpy.context.object
target.name = "PlenoGS_Target"
bpy.ops.object.light_add(type='AREA', location=(0.4, -0.4, 0.8))
bpy.context.object.data.energy = 25
bpy.context.object.data.size = 0.5
bpy.context.object.rotation_euler = (0.6, 0.0, 0.8)
scene.world = bpy.data.worlds.new("world")
scene.world.color = (0.03, 0.035, 0.04)

p = scene.cg_plenogs          # defaults = rabbit Raytrix calibration
p.samples = samples
bpy.ops.camgen2.plenogs_create_camera()
p.target = target
p.view_method = 'ORBIT'
p.n_views = 8
p.radius = 0.6
p.elevation = 0.45
bpy.ops.camgen2.plenogs_generate_views()
p.output_dir = "//plenoptic_dataset/"
scene.frame_set(1)

for mode in ('IDEAL', 'REALISTIC'):
    p.mode = mode
    if mode == 'REALISTIC':
        bpy.ops.camgen2.plenogs_match_fnumber()
    bpy.ops.camgen2.plenogs_apply_render()
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = str(out / f"demo_{mode.lower()}.png")
    bpy.ops.render.render(write_still=True)
    print(f"rendered {mode}")

p.mode = 'IDEAL'
bpy.ops.wm.save_as_mainfile(filepath=str(out / "plenogs_demo.blend"))
print("DEMO OK", out)
