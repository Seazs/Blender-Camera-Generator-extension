"""Background export check (headless):
    blender -b --factory-startup --python tests/blender_check_background_export.py -- <out_dir>
Builds a tiny scene, launches the background-process export (what the Export button does)
and polls it like the panel timer, then checks the files and a cancel."""
import pathlib, sys, time
import addon_utils, bpy

out = pathlib.Path(sys.argv[sys.argv.index("--") + 1])
addon_utils.enable("CamGen_v2", default_set=True)
from CamGen_v2.plenoptic_gs import background

scene = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.ops.mesh.primitive_cube_add(size=0.3)
bpy.ops.object.light_add(type='SUN')
p = scene.cg_plenogs
p.width, p.height, p.auto_mla_center, p.mla_diameter, p.pix_um = 160, 120, True, 13.0, 20.0
p.F, p.M, p.s, p.samples = 25.0, 0.7, 0.6, 4
bpy.ops.camgen2.plenogs_create_camera()
p.radius, p.n_views = 1.0, 4
bpy.ops.camgen2.plenogs_generate_views()
p.output_dir = str(out) + "/"
p.n_points = 500

j = background.start(bpy.context)
t0 = time.time()
last = None
while background.poll():
    if j.status != last:
        print(f"  {100 * j.progress:5.1f}% {j.status}"); last = j.status
    time.sleep(0.2)
    assert time.time() - t0 < 300, "timeout"
print("result:", j.result, "error:", j.error)
assert j.error is None and j.result, j.error
for rel in ("images/0004.png", "sparse/0/images.txt", "disparity/0004.npy", "export_log.txt"):
    assert (out / rel).exists(), rel
assert not j.tmp_dir.exists(), "temporary copy not removed"

# cancel
j = background.start(bpy.context)
time.sleep(0.5)
assert j.running
background.cancel()
while background.poll():
    time.sleep(0.2)
assert j.cancelled and j.error is None, (j.cancelled, j.error)
print("BACKGROUND EXPORT OK")
