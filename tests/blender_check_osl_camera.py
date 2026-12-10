"""End-to-end check of plenoptic_camera.osl against the PlenoGS projection.

Run (headless, a few seconds):
    blender -b --factory-startup --python tests/blender_check_osl_camera.py

Renders a tiny emissive sphere with the ideal OSL camera (pixel-centre rays) and checks,
for every micro-image, that the centroid of the lit pixels matches plenoptic_proj of the
sphere centre through that microlens. Also checks the realistic mode renders.
"""
import bpy, bmesh, importlib.util, math, pathlib, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pgs_model", ROOT / "plenoptic_gs" / "model.py")
m = importlib.util.module_from_spec(spec); sys.modules["pgs_model"] = m; spec.loader.exec_module(m)


def build_scene(c, point_cam, radius_mm):
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.pixel_filter_type = 'BOX'
    scene.cycles.filter_width = 0.01          # pixel-centre rays
    scene.render.resolution_x, scene.render.resolution_y = c.width, c.height
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'Standard'
    scene.world = None

    txt = bpy.data.texts.new("plenoptic_camera.osl")
    txt.write((ROOT / "plenoptic_gs" / "plenoptic_camera.osl").read_text())
    cd = bpy.data.cameras.new("pleno"); cd.type = 'CUSTOM'
    cd.custom_mode = 'INTERNAL'; cd.custom_shader = txt
    cd.clip_start = 1e-6
    from cycles import osl
    assert osl.update_custom_camera_shader(cd, lambda t, msg: print(t, msg))
    cam = bpy.data.objects.new("pleno", cd); scene.collection.objects.link(cam)
    scene.camera = cam

    # sphere: COLMAP camera frame (x right, y down, z fwd) -> Blender (x, -y, -z), mm -> m
    X, Y, Z = point_cam
    me = bpy.data.meshes.new("s"); bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=radius_mm * 1e-3)
    bm.to_mesh(me); bm.free()
    sph = bpy.data.objects.new("s", me); sph.location = (X * 1e-3, -Y * 1e-3, -Z * 1e-3)
    scene.collection.objects.link(sph)
    mat = bpy.data.materials.new("e"); nt = mat.node_tree
    nt.nodes.clear()
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs[1].default_value = 1.0
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(e.outputs[0], out.inputs[0])
    me.materials.append(mat)
    return cd


def set_params(cd, c, mode, mask=1):
    p = cd.cycles_custom
    vals = dict(mode=mode, width=c.width, height=c.height, mla_center_x=c.mla_center_x,
                mla_center_y=c.mla_center_y, mla_diameter=c.mla_diameter, pix=c.pix, F=c.F,
                M=c.M, s=c.s, ox=c.ox, oy=c.oy, grid_orientation=c.grid_orientation,
                pitch=int(c.pitch), mask=mask, f_number=c.f_number, ml_types=c.ml_types,
                f_ml1=c.f_ml[0], f_ml2=c.f_ml[1], f_ml3=c.f_ml[2], unit_scale=0.001)
    for k, v in vals.items():
        p[k] = v
    cd.update_tag()


def render(path):
    scene = bpy.context.scene
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = 'OPEN_EXR'
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(path))
    W, H = img.size
    import numpy as np
    a = np.empty(W * H * 4, dtype=np.float32); img.pixels.foreach_get(a)
    return a.reshape(H, W, 4)[::-1, :, 0]   # top row first, red channel


def check(c, point_cam, tmp, tag):
    import numpy as np
    cd = build_scene(c, point_cam, radius_mm=1.2)
    set_params(cd, c, mode=0)
    im = render(tmp / f"{tag}.exr")
    lit = im > 0.5
    assert lit.sum() > 0, "nothing rendered"
    # group lit pixels by micro-image
    groups = {}
    for i, j in zip(*np.nonzero(lit)):
        q, r, *_ = m.pixel_lens(c, j + 0.5, i + 0.5)
        groups.setdefault((q, r), []).append((j + 0.5, i + 0.5))
    worst, n = 0.0, 0
    for (q, r), pts in groups.items():
        if len(pts) < 4:
            continue
        lx, ly = m.lens_center(c, q, r)
        pu, pv = m.project(c, *point_cam, lx, ly)
        _, _, gx, gy, gr = m.pixel_lens(c, pu, pv)
        if (pu - gx) ** 2 + (pv - gy) ** 2 > (gr - 5) ** 2:   # blob cut by the gate
            continue
        cu = sum(p[0] for p in pts) / len(pts); cv = sum(p[1] for p in pts) / len(pts)
        worst = max(worst, math.hypot(cu - pu, cv - pv)); n += 1
    print(f"[{tag}] micro-images checked: {n}, worst centroid error: {worst:.3f} px")
    assert n >= 3 and worst < 0.5, (n, worst)

    # realistic mode just has to render something sensible
    set_params(cd, c.replace(f_number=m.matched_f_number(c), ml_types=3), mode=1)
    im2 = render(tmp / f"{tag}_real.exr")
    assert im2.max() > 0.05, "realistic mode rendered nothing"
    print(f"[{tag}] realistic mode ok (max {im2.max():.3f})")


if __name__ == "__main__":
    tmp = pathlib.Path(tempfile.mkdtemp())
    base = m.PlenoParams(width=320, height=240, mla_center_x=160.3, mla_center_y=119.6,
                         mla_diameter=17.0, pix=0.01, F=25.0, M=1.0, s=0.6, ox=0.07, oy=-0.04)
    for orient in (0, 1):
        for pitch in (False, True):
            c = base.replace(grid_orientation=orient, pitch=pitch)
            check(c, (3.0, -2.0, 150.0), tmp, f"o{orient}_p{int(pitch)}")
    print("ALL OK")
