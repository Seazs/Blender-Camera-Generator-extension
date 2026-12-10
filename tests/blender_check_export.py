"""Integration test of the PlenoGS camera add-on module (headless, ~1 min on CPU):
    blender -b --factory-startup --python tests/blender_check_export.py -- <out_dir>

Enables the add-on, builds a small scene, creates the camera, generates orbit views,
exports a dataset and checks:
  * the sparse files parse like the PlenoGS txt loader does;
  * depth/*.npy agrees with an independent scene.ray_cast along the model ray of the
    pixel (validates OSL camera + pose export + GT pass together);
  * disparity encoding is the inverse of PlenoGS disp_to_depth.
"""
import math, pathlib, sys

import addon_utils
import bpy
import numpy as np
from mathutils import Vector

out_dir = pathlib.Path(sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "plenogs_test")
addon_utils.enable("CamGen_v2", default_set=True)
from CamGen_v2.plenoptic_gs import camera, model, properties
from CamGen_v2.plenoptic_gs.properties import to_params

scene = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.ops.mesh.primitive_cube_add(size=0.3, location=(0, 0, 0.15))
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(0.3, 0.1, 0.12))
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
for i, o in enumerate([o for o in scene.objects if o.type == 'MESH']):
    m = bpy.data.materials.new(f"m{i}")
    m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (
        (0.8, 0.2, 0.2, 1), (0.2, 0.7, 0.2, 1), (0.6, 0.6, 0.6, 1))[i]
    o.data.materials.append(m)
bpy.ops.object.light_add(type='SUN', location=(0, 0, 3))
scene.world = bpy.data.worlds.new("w")
scene.world.color = (0.05, 0.05, 0.08)

p = scene.cg_plenogs
p.width, p.height = 320, 240
p.auto_mla_center = True
p.mla_diameter = 17.0
p.pix_um = 10.0
p.F, p.M, p.s = 25.0, 0.7, 0.6
p.ox, p.oy = 0.03, -0.02
p.samples = 8
bpy.ops.camgen2.plenogs_create_camera()
cam = camera.get_camera(scene)
assert cam is not None

p.view_method = 'ORBIT'
p.n_views = 3
p.radius = 1.0
p.elevation = 0.4
bpy.ops.camgen2.plenogs_generate_views()
assert (scene.frame_start, scene.frame_end) == (1, 3), (scene.frame_start, scene.frame_end)

for mode in ('IDEAL', 'REALISTIC'):
    p.mode = mode
    if mode == 'REALISTIC':
        bpy.ops.camgen2.plenogs_match_fnumber()
        p.ml_types = '3'
    p.output_dir = str(out_dir / mode.lower()) + "/"
    p.export_pinhole = mode == 'IDEAL'
    p.n_points = 200000
    res = bpy.ops.camgen2.plenogs_export_blocking()
    assert res == {'FINISHED'}, res
    root = out_dir / mode.lower()
    for rel in ["images/0001.png", "images/0003.png", "sparse/0/cameras.txt",
                "sparse/0/images.txt", "sparse/0/points3D.txt", "disparity/0002.npy",
                "depth/0002.npy", "dataset_info.json"]:
        assert (root / rel).exists(), rel
    if mode == 'IDEAL':
        assert (root / "pinhole/images/0002.png").exists()

    # --- loader-like parsing of images.txt (non-empty second lines)
    lines = [l.strip() for l in open(root / "sparse/0/images.txt") if l and not l.startswith("#")]
    lines = [l for l in lines if l]
    assert len(lines) == 6, lines

    # --- depth vs independent ray cast
    c = to_params(p)
    gt_c = c.replace(f_number=0.0)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mmu = 1000.0 * scene.unit_settings.scale_length
    worst, n = 0.0, 0
    for k, f in enumerate((1, 2, 3), start=1):
        scene.frame_set(f)
        Z = np.load(root / "depth" / f"{k:04d}.npy")
        enc = np.load(root / "disparity" / f"{k:04d}.npy")
        mw = cam.matrix_world.copy()
        R = mw.to_3x3().normalized() @ camera.BLENDER_TO_COLMAP
        rng = np.random.default_rng(k)
        tried = 0
        while n < 60 * k and tried < 5000:
            tried += 1
            i, j = rng.integers(0, c.height), rng.integers(0, c.width)
            if Z[i, j] <= 0:
                continue
            ray = model.pixel_ray_ideal(gt_c, j + 0.5, i + 0.5)
            if ray is None:
                continue
            o, d = ray
            # the GT pass renders the pixel centre; skip pixels near depth edges
            o_w = mw.translation + R @ Vector(o) / mmu
            d_w = (R @ Vector(d)).normalized()
            hit, loc, *_ = scene.ray_cast(depsgraph, o_w, d_w)
            if not hit:
                continue
            Zc = (R.transposed() @ (loc - mw.translation) * mmu).z
            err = abs(Zc - Z[i, j]) / Zc
            worst = max(worst, err); n += 1
            # disparity encoding round trip (PlenoGS disp_to_depth)
            disp = enc[i, j] / 255.0 * properties.disparity_max(p)
            Zd = model.depth_of_disparity(gt_c, disp)
            assert abs(Zd - Z[i, j]) / Z[i, j] < 1e-3, (Zd, Z[i, j])
    print(f"[{mode}] depth vs ray_cast: {n} pixels, worst relative error {worst:.2e}")
    assert n > 50 and worst < 1e-3, (n, worst)

print("EXPORT CHECK OK")
