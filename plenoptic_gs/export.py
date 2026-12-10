# ------------------------------------------------------------------------
#    Export of a PlenoGS dataset (one view per frame of the scene range)
#
#    <output>/
#      images/0001.png ...            renders of the plenoptic camera
#      sparse/0/cameras.txt           PLENOPTIC camera (lengths in mm)
#      sparse/0/images.txt            COLMAP world->camera poses (t in mm)
#      sparse/0/points3D.txt          points sampled on visible meshes (mm)
#      disparity/0001.npy             PlenoGS-encoded disparity (disp/disparity_max*255)
#      disparity_preview/0001.png     8-bit preview of the above
#      depth/0001.npy                 camera-frame Z [mm] (0 = no surface)
#      pinhole/...                    optional pinhole twin (PINHOLE, metres)
#      dataset_info.json              parameters + recommended trainer settings
#
#    All length units follow the PlenoGS loader (gsplat/plenoptic/utils.py):
#    cameras.txt, images.txt tvec and points3D are in mm for a PLENOPTIC camera.
# ------------------------------------------------------------------------
import json
import math
import pathlib
import time

import bpy
import numpy as np

from . import camera, model, properties
from .properties import to_params

GT_MATERIAL = "PlenoGS_WorldPosition"


# ------------------------------------------------------------------ utils
class _Saved:
    """Save attributes and restore them on exit."""

    def __init__(self):
        self._items = []

    def set(self, obj, attr, value):
        self._items.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, value)

    def restore(self):
        for obj, attr, value in reversed(self._items):
            try:
                setattr(obj, attr, value)
            except Exception as e:  # pragma: no cover
                print(f"[PlenoGS] could not restore {attr}: {e}")
        self._items.clear()


def _quat_wxyz(R):
    q = R.to_quaternion()
    if q.w < 0:
        q.negate()
    return q.w, q.x, q.y, q.z


def _read_image_rgba(path: pathlib.Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = img.size
        a = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
    finally:
        bpy.data.images.remove(img)
    return a.reshape(h, w, 4)[::-1]  # top row first


def _save_gray_png(path: pathlib.Path, values01: np.ndarray):
    h, w = values01.shape
    img = bpy.data.images.new("plenogs_tmp", w, h, alpha=False, float_buffer=False)
    try:
        rgba = np.ones((h, w, 4), dtype=np.float32)
        v = np.clip(values01, 0.0, 1.0)[::-1]
        rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = v
        img.colorspace_settings.name = 'Non-Color'
        img.pixels.foreach_set(rgba.ravel())
        img.filepath_raw = str(path)
        img.file_format = 'PNG'
        img.save()
    finally:
        bpy.data.images.remove(img)


def _gt_material():
    mat = bpy.data.materials.get(GT_MATERIAL)
    if mat is None:
        mat = bpy.data.materials.new(GT_MATERIAL)
        nt = mat.node_tree
        nt.nodes.clear()
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        emi = nt.nodes.new('ShaderNodeEmission')
        emi.inputs['Strength'].default_value = 1.0
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(geo.outputs['Position'], emi.inputs['Color'])
        nt.links.new(emi.outputs[0], out.inputs['Surface'])
    return mat


def _render_to(scene, path_no_ext: pathlib.Path):
    scene.render.filepath = str(path_no_ext)
    scene.render.use_file_extension = True
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------------ sparse
def write_cameras_plenoptic(path, c: model.PlenoParams):
    vals = [c.mla_center_x, c.mla_center_y, c.mla_rotation, c.mla_diameter, c.pix, c.F, c.M,
            c.s, c.ox, c.oy, 0.0, 0.0, 0.0, 0.0, 0.0]
    with open(path, "w", newline="\n") as f:
        f.write("# Camera list with one line of data per camera:\n")
        f.write("# CAMERA_ID, MODEL, WIDTH, HEIGHT, PARAMS[]: mla center x, mla center y, "
                "mla rotation, mla diameter, pix, F, M, s, ml center x, ml center y "
                "(lengths in mm)\n")
        f.write("# Number of cameras: 1\n")
        f.write(f"1 PLENOPTIC {c.width} {c.height} " + " ".join(repr(float(v)) for v in vals) + "\n")


def write_cameras_pinhole(path, c: model.PlenoParams):
    fx = c.F / c.pix
    with open(path, "w", newline="\n") as f:
        f.write("# Camera list with one line of data per camera:\n")
        f.write("# CAMERA_ID, MODEL, WIDTH, HEIGHT, PARAMS[]\n# Number of cameras: 1\n")
        f.write(f"1 PINHOLE {c.width} {c.height} {fx!r} {fx!r} {c.width / 2.0!r} {c.height / 2.0!r}\n")


def write_images_txt(path, entries):
    """entries: list of (name, R_w2c, t)."""
    with open(path, "w", newline="\n") as f:
        f.write("# Image list with two lines of data per image:\n")
        f.write("#   IMAGE_ID, QW, QX, QY, QZ, TX, TY, TZ, CAMERA_ID, NAME\n")
        f.write("#   POINTS2D[] as (X, Y, POINT3D_ID)\n")
        f.write(f"# Number of images: {len(entries)}, mean observations per image: 0\n")
        for i, (name, R, t) in enumerate(entries, start=1):
            q = _quat_wxyz(R)
            f.write(f"{i} " + " ".join(repr(float(v)) for v in (*q, *t)) + f" 1 {name}\n")
            # The PlenoGS txt loader skips empty lines (it would lose the line pairing):
            # write a token-only line, as in the virtual datasets (no 2D observations).
            f.write(f"{i}\n")


def write_points3d_txt(path, xyz: np.ndarray, rgb: np.ndarray):
    with open(path, "w", newline="\n") as f:
        f.write("# 3D point list with one line of data per point:\n")
        f.write("#   POINT3D_ID, X, Y, Z, R, G, B, ERROR, TRACK[] as (IMAGE_ID, POINT2D_IDX)\n")
        f.write(f"# Number of points: {len(xyz)}, mean track length: 0\n")
        for i, (p, c) in enumerate(zip(xyz, rgb), start=1):
            f.write(f"{i} {p[0]:.6f} {p[1]:.6f} {p[2]:.6f} {int(c[0])} {int(c[1])} {int(c[2])} 0\n")


def _material_color(mat):
    if mat is None:
        return (0.5, 0.5, 0.5)
    if mat.node_tree:
        for node in mat.node_tree.nodes:
            if node.type == 'BSDF_PRINCIPLED':
                sock = node.inputs['Base Color']
                if not sock.is_linked:
                    return tuple(sock.default_value[:3])
    return tuple(mat.diffuse_color[:3])


def sample_scene_points(scene, n_points, seed=0, exclude=()):
    """Area-uniform samples on the evaluated visible meshes: (xyz [scene units], rgb 0-255)."""
    if n_points <= 0:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.uint8)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    tris, cols = [], []
    for obj in scene.objects:
        if obj.name in exclude or obj.hide_render or not obj.visible_get():
            continue
        if obj.type not in {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT'}:
            continue
        ev = obj.evaluated_get(depsgraph)
        try:
            mesh = ev.to_mesh()
        except RuntimeError:
            continue
        try:
            mesh.calc_loop_triangles()
            nt = len(mesh.loop_triangles)
            if nt == 0:
                continue
            co = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
            mesh.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            mw = np.array(ev.matrix_world, dtype=np.float64)
            co = co @ mw[:3, :3].T + mw[:3, 3]
            idx = np.empty(nt * 3, dtype=np.int64)
            mesh.loop_triangles.foreach_get("vertices", idx)
            mi = np.empty(nt, dtype=np.int64)
            mesh.loop_triangles.foreach_get("material_index", mi)
            tris.append(co[idx.reshape(-1, 3)])
            mat_cols = [_material_color(s.material) for s in obj.material_slots] or [(0.5, 0.5, 0.5)]
            mat_cols = np.array(mat_cols)
            cols.append(mat_cols[np.clip(mi, 0, len(mat_cols) - 1)])
        finally:
            ev.to_mesh_clear()
    if not tris:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.uint8)
    T = np.concatenate(tris)
    C = np.concatenate(cols)
    area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    if area.sum() <= 0:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.uint8)
    rng = np.random.default_rng(seed)
    k = rng.choice(len(T), size=n_points, p=area / area.sum())
    r1, r2 = rng.random(n_points), rng.random(n_points)
    s1 = np.sqrt(r1)
    w0, w1, w2 = 1 - s1, s1 * (1 - r2), s1 * r2
    pts = T[k, 0] * w0[:, None] + T[k, 1] * w1[:, None] + T[k, 2] * w2[:, None]
    # linear -> sRGB-ish for the initial colours
    rgb = np.clip(C[k], 0, 1) ** (1 / 2.2) * 255.0
    return pts, rgb.astype(np.uint8)


# ------------------------------------------------------------------ GT maps
def gt_maps(world_pos_rgba, R_w2c, t_mm, mm_per_unit, c: model.PlenoParams):
    """(Z [mm], disparity [px], valid) from a world-position render."""
    P = world_pos_rgba[..., :3].astype(np.float64) * mm_per_unit
    R = np.array(R_w2c, dtype=np.float64)
    Xc = P @ R.T + np.array(t_mm, dtype=np.float64)
    Z = Xc[..., 2]
    valid = (world_pos_rgba[..., 3] > 0.5) & (Z > 1e-9) & (np.abs(Z - c.F) > 1e-9)
    Zs = np.where(valid, Z, 2.0 * c.F + 1.0)
    z2 = -(c.F * Zs / (c.F - Zs)) - c.F - c.M
    valid &= np.abs(z2) > 1e-12
    disp = np.where(valid, c.s * c.mla_diameter / np.where(valid, z2, 1.0), 0.0)
    return np.where(valid, Z, 0.0), disp, valid


# ------------------------------------------------------------------ main export
def export_dataset(context, progress=None):
    scene = context.scene
    view_layer = context.view_layer
    p = scene.cg_plenogs
    cam = camera.get_camera(scene)
    if cam is None:
        raise RuntimeError("Create the PlenoGS camera first")
    problem = camera.device_problem(context)
    if problem:
        raise RuntimeError(problem)
    params = to_params(p)
    out = pathlib.Path(bpy.path.abspath(p.output_dir))
    mm_per_unit = 1000.0 * scene.unit_settings.scale_length
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    if not frames:
        raise RuntimeError("Empty frame range")
    ext = "png" if p.image_format == 'PNG' else "jpg"
    names = [f"{i:04d}.{ext}" for i in range(1, len(frames) + 1)]
    stems = [f"{i:04d}" for i in range(1, len(frames) + 1)]

    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "sparse" / "0").mkdir(parents=True, exist_ok=True)
    want_gt = p.export_disparity or p.export_depth
    if p.export_disparity:
        (out / "disparity").mkdir(exist_ok=True)
        (out / "disparity_preview").mkdir(exist_ok=True)
    if p.export_depth:
        (out / "depth").mkdir(exist_ok=True)

    saved = _Saved()
    gt = _Saved()   # settings of the ground-truth pass
    frame_before = scene.frame_current
    stats = {"disparity_max_seen": 0.0, "disparity_min_seen": math.inf}
    t0 = time.time()
    n_steps = len(frames) * (1 + int(want_gt) + int(p.export_pinhole))
    step = 0

    def tick(msg):
        nonlocal step
        step += 1
        print(f"[PlenoGS] {step}/{n_steps} {msg} ({time.time() - t0:.0f}s)", flush=True)
        if progress:
            progress(step / n_steps)

    try:
        saved.set(scene, "camera", cam)
        camera.sync_camera(scene)
        saved.set(scene.render, "engine", 'CYCLES')
        saved.set(scene.render, "use_motion_blur", False)
        saved.set(scene.render, "filepath", scene.render.filepath)

        # ---- poses
        entries = []
        for f, name in zip(frames, names):
            scene.frame_set(f)
            R, t = camera.colmap_world_to_camera(cam, mm_per_unit)
            entries.append((name, R, t))

        # ---- sparse model
        write_cameras_plenoptic(out / "sparse" / "0" / "cameras.txt", params)
        write_images_txt(out / "sparse" / "0" / "images.txt", entries)
        pts, rgb = sample_scene_points(scene, p.n_points, p.seed, exclude={cam.name})
        write_points3d_txt(out / "sparse" / "0" / "points3D.txt", pts * mm_per_unit, rgb)

        # ---- colour renders
        if p.render_images:
            camera.apply_render_settings(scene)
            img = scene.render.image_settings
            saved.set(img, "file_format", p.image_format)
            saved.set(img, "color_mode", 'RGB')
            if p.image_format == 'PNG':
                saved.set(img, "color_depth", '8')
            for f, stem in zip(frames, stems):
                scene.frame_set(f)
                _render_to(scene, out / "images" / stem)
                tick(f"image {stem}")

        # ---- ground-truth pass: world position of the first hit of the pinhole ray
        if want_gt:
            gt_params = params.replace(f_number=0.0)
            values = camera.shader_values(scene, gt_params, 'IDEAL', True)
            camera.apply_shader_values(cam, values)
            cy = scene.cycles
            gt.set(view_layer, "material_override", _gt_material())
            gt.set(cy, "samples", 1)
            gt.set(cy, "use_adaptive_sampling", False)
            gt.set(cy, "use_denoising", False)
            gt.set(cy, "pixel_filter_type", 'BOX')
            gt.set(cy, "filter_width", 0.01)
            gt.set(cy, "max_bounces", 0)
            gt.set(cy, "film_exposure", 1.0)
            gt.set(scene.render, "film_transparent", True)
            gt.set(scene.view_settings, "view_transform", 'Standard')
            gt.set(scene.view_settings, "look", 'None')
            gt.set(scene.view_settings, "exposure", 0.0)
            gt.set(scene.view_settings, "gamma", 1.0)
            img = scene.render.image_settings
            gt.set(img, "file_format", 'OPEN_EXR')
            gt.set(img, "color_mode", 'RGBA')
            gt.set(img, "color_depth", '32')
            gt.set(img, "exr_codec", 'ZIP')
            tmp = out / "_gt_tmp"
            tmp.mkdir(exist_ok=True)
            for f, stem, (_, R, t) in zip(frames, stems, entries):
                scene.frame_set(f)
                _render_to(scene, tmp / stem)
                rgba = _read_image_rgba(tmp / f"{stem}.exr")
                Z, disp, valid = gt_maps(rgba, R, t, mm_per_unit, gt_params)
                if valid.any():
                    stats["disparity_max_seen"] = max(stats["disparity_max_seen"], float(disp[valid].max()))
                    stats["disparity_min_seen"] = min(stats["disparity_min_seen"], float(disp[valid].min()))
                if p.export_depth:
                    np.save(out / "depth" / f"{stem}.npy", Z.astype(np.float32))
                if p.export_disparity:
                    enc = np.where(valid, disp / properties.disparity_max(p) * 255.0, 0.0).astype(np.float32)
                    np.save(out / "disparity" / f"{stem}.npy", enc)
                    _save_gray_png(out / "disparity_preview" / f"{stem}.png", enc / 255.0)
                (tmp / f"{stem}.exr").unlink()
                tick(f"ground truth {stem}")
            try:
                tmp.rmdir()
            except OSError:
                pass
            gt.restore()             # back to the colour settings
            camera.sync_camera(scene)

        # ---- pinhole twin
        if p.export_pinhole:
            _export_pinhole(scene, cam, params, out / "pinhole", frames, names, stems,
                            entries, pts, rgb, mm_per_unit, saved, tick)

        info = dataset_info(scene, params, p, frames, names, stats)
        with open(out / "dataset_info.json", "w") as f:
            json.dump(info, f, indent=2)
    finally:
        gt.restore()
        saved.restore()
        scene.frame_set(frame_before)
        camera.sync_camera(scene)
    return out, stats


def _export_pinhole(scene, cam, params, root, frames, names, stems, entries, pts, rgb,
                    mm_per_unit, saved, tick):
    (root / "images").mkdir(parents=True, exist_ok=True)
    (root / "sparse" / "0").mkdir(parents=True, exist_ok=True)
    m_per_mm = 1e-3
    write_cameras_pinhole(root / "sparse" / "0" / "cameras.txt", params)
    write_images_txt(root / "sparse" / "0" / "images.txt",
                     [(n, R, t * m_per_mm) for n, R, t in entries])
    write_points3d_txt(root / "sparse" / "0" / "points3D.txt", pts * mm_per_unit * m_per_mm, rgb)
    if not scene.cg_plenogs.render_images:
        return
    pin = bpy.data.cameras.new("PlenoGS_PinholeTwin")
    try:
        pin.type = 'PERSP'
        pin.sensor_fit = 'HORIZONTAL'
        pin.sensor_width = params.width * params.pix
        pin.lens = params.F
        pin.clip_start = 1e-4
        pin.clip_end = 1e6
        saved.set(cam, "data", pin)
        camera.apply_render_settings(scene)
        for f, stem in zip(frames, stems):
            scene.frame_set(f)
            _render_to(scene, root / "images" / stem)
            tick(f"pinhole {stem}")
    finally:
        cam.data = bpy.data.cameras.get(camera.CAMERA_NAME) or cam.data
        if pin.users == 0:
            bpy.data.cameras.remove(pin)


def dataset_info(scene, c: model.PlenoParams, p, frames, names, stats):
    types = []
    if p.mode == 'REALISTIC':
        for k in range(c.ml_types):
            z2, vd, Z = model.in_focus_depth(c, c.f_ml[k])
            types.append({"type": k, "f_mm": c.f_ml[k], "in_focus_z2_mm": z2,
                          "in_focus_virtual_depth": vd, "in_focus_object_Z_mm": Z})
    return {
        "generator": "CamGen_v2 / plenoptic_gs",
        "model": p.mode.lower(),
        "units": "lengths in mm (cameras.txt, images.txt t, points3D, depth/*.npy)",
        "camera": {
            "width": c.width, "height": c.height,
            "mla_center_x": c.mla_center_x, "mla_center_y": c.mla_center_y,
            "mla_rotation": c.mla_rotation, "mla_diameter_px": c.mla_diameter,
            "grid_orientation": ["horizontal", "vertical"][c.grid_orientation],
            "pix_mm": c.pix, "F_mm": c.F, "M_mm": c.M, "s_mm": c.s,
            "ml_center_x_mm": c.ox, "ml_center_y_mm": c.oy,
            "pitch_factor": c.pitch_factor, "focus_distance_mm": c.focus_distance,
        },
        "ideal": {"micro_image_mask": bool(p.mask),
                  "main_lens_f_number": c.f_number if c.f_number > 0 else None},
        "realistic": {
            "main_lens_f_number": p.f_number,
            "microlens_types": int(p.ml_types),
            "lens_type_of_q_r": "(q - r) mod 3  (axial coords of plenoptic_nearest_lens)",
            "types": types,
        } if p.mode == 'REALISTIC' else None,
        "frames": frames, "images": names,
        "disparity": {
            "encoding": "disparity/*.npy = disp_px / disparity_max * 255 (0 = invalid); "
                        "disp_px = s * mla_diameter / z2 (PlenoGS disp_to_depth inverse)",
            "disparity_max": properties.disparity_max(p),
            "min_seen_px": stats["disparity_min_seen"] if math.isfinite(stats["disparity_min_seen"]) else None,
            "max_seen_px": stats["disparity_max_seen"],
        },
        "trainer_settings": {
            "camera_model": "plenoptic",
            "data_factor": 1,
            "pitch": bool(c.pitch),
            "disparity_max": properties.disparity_max(p),
            "depth_loss": bool(p.export_disparity),
        },
    }


def disparity_warning(p, stats):
    if p.export_disparity and stats["disparity_max_seen"] > properties.disparity_max(p):
        return (f"max disparity {stats['disparity_max_seen']:.2f} px > disparity_max "
                f"{properties.disparity_max(p):.4g}: encoded values exceed 255. Above D the "
                "virtual depth is < 1 (near the MLA-conjugate plane): those points have no parallax "
                "between microlenses. Move the scene away from that plane")
    return None


class CAMGEN2_OT_PlenoGSExportBlocking(bpy.types.Operator):
    """Export in this Blender session (the interface is blocked until it is done)"""
    bl_idname = "camgen2.plenogs_export_blocking"
    bl_label = "Export Dataset (blocking)"

    def execute(self, context):
        wm = context.window_manager
        wm.progress_begin(0, 1000)
        try:
            out, stats = export_dataset(context, lambda x: wm.progress_update(int(x * 1000)))
        except RuntimeError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        finally:
            wm.progress_end()
        p = context.scene.cg_plenogs
        msg = f"Dataset written to {out}"
        if p.export_disparity and stats["disparity_max_seen"] > properties.disparity_max(p):
            msg += (f" — max disparity {stats['disparity_max_seen']:.2f} px > disparity_max "
                    f"{properties.disparity_max(p):.4g}: encoded values exceed 255. Above D the "
                "virtual depth is < 1 (near the MLA-conjugate plane): those points have no parallax "
                "between microlenses. Move the scene away from that plane")
            self.report({'WARNING'}, msg)
        else:
            self.report({'INFO'}, msg)
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSWriteSparse(bpy.types.Operator):
    """Write only sparse/0 (cameras, poses, points) without rendering"""
    bl_idname = "camgen2.plenogs_write_sparse"
    bl_label = "Write Sparse Model Only"

    def execute(self, context):
        p = context.scene.cg_plenogs
        keep = (p.render_images, p.export_disparity, p.export_depth, p.export_pinhole)
        try:
            p.render_images = p.export_disparity = p.export_depth = p.export_pinhole = False
            out, _ = export_dataset(context)
        except RuntimeError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        finally:
            p.render_images, p.export_disparity, p.export_depth, p.export_pinhole = keep
        self.report({'INFO'}, f"Sparse model written to {out / 'sparse' / '0'}")
        return {'FINISHED'}


classes = (CAMGEN2_OT_PlenoGSExportBlocking, CAMGEN2_OT_PlenoGSWriteSparse)
