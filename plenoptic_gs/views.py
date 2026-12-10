# ------------------------------------------------------------------------
#    Dataset view placement: one keyframed camera pose per frame
# ------------------------------------------------------------------------
import math
import random

import bpy
from mathutils import Euler, Matrix, Vector

from . import camera


def _target_point(p) -> Vector:
    return p.target.matrix_world.translation.copy() if p.target else Vector((0.0, 0.0, 0.0))


def _look_at(position: Vector, target: Vector, roll: float = 0.0) -> Matrix:
    direction = target - position
    if direction.length < 1e-12:
        direction = Vector((0.0, 1.0, 0.0))
    up_axis = 'Y'
    # avoid a degenerate track when looking straight up/down
    if abs(direction.normalized().z) > 0.9999:
        quat = direction.to_track_quat('-Z', 'X')
    else:
        quat = direction.to_track_quat('-Z', up_axis)
    rot = quat.to_matrix().to_4x4()
    if roll:
        rot = rot @ Matrix.Rotation(roll, 4, 'Z')
    return Matrix.Translation(position) @ rot


def _spherical(center: Vector, radius: float, azimuth: float, elevation: float) -> Vector:
    return center + radius * Vector((math.cos(elevation) * math.cos(azimuth),
                                     math.cos(elevation) * math.sin(azimuth),
                                     math.sin(elevation)))


def generate_poses(scene, cam_obj):
    """List of 4x4 world matrices for the current view settings."""
    p = scene.cg_plenogs
    n = p.n_views
    rng = random.Random(p.seed)
    target = _target_point(p)
    roll = (lambda: rng.uniform(-p.roll_jitter, p.roll_jitter)) if p.roll_jitter > 0 else (lambda: 0.0)
    poses = []

    if p.view_method == 'ORBIT':
        full = p.azimuth_range >= 2 * math.pi - 1e-4
        for i in range(n):
            frac = i / n if full else (i / (n - 1) if n > 1 else 0.0)
            az = p.azimuth_start + frac * p.azimuth_range
            pos = _spherical(target, p.radius, az, p.elevation)
            poses.append(_look_at(pos, target, roll()))

    elif p.view_method == 'SPHERE':
        # Fibonacci lattice restricted to the elevation band (uniform in area)
        z0, z1 = math.sin(p.elevation_min), math.sin(p.elevation_max)
        golden = math.pi * (3.0 - math.sqrt(5.0))
        for i in range(n):
            z = z0 + (z1 - z0) * (i + 0.5) / n
            az = p.azimuth_start + golden * i
            pos = _spherical(target, p.radius, az, math.asin(max(-1.0, min(1.0, z))))
            poses.append(_look_at(pos, target, roll()))

    elif p.view_method == 'RANDOM':
        z0, z1 = math.sin(p.elevation_min), math.sin(p.elevation_max)
        r0, r1 = sorted((p.radius, p.radius_max))
        for _ in range(n):
            z = rng.uniform(z0, z1)
            az = p.azimuth_start + rng.uniform(0.0, p.azimuth_range)
            # uniform in volume of the shell
            r = (rng.uniform(r0 ** 3, r1 ** 3)) ** (1.0 / 3.0)
            pos = _spherical(target, r, az, math.asin(z))
            poses.append(_look_at(pos, target, roll()))

    elif p.view_method in ('GRID', 'LINE'):
        base = cam_obj.matrix_world.copy()
        loc, rot, _ = base.decompose()
        x_axis = rot @ Vector((1.0, 0.0, 0.0))
        y_axis = rot @ Vector((0.0, 1.0, 0.0))
        offsets = []
        if p.view_method == 'GRID':
            for j in range(p.grid_ny):
                for i in range(p.grid_nx):
                    dx = (i - (p.grid_nx - 1) / 2.0) * p.spacing_x
                    dy = ((p.grid_ny - 1) / 2.0 - j) * p.spacing_y
                    offsets.append(dx * x_axis + dy * y_axis)
        else:
            for i in range(n):
                frac = (i / (n - 1) - 0.5) if n > 1 else 0.0
                offsets.append(frac * p.line_length * x_axis)
        for off in offsets:
            pos = loc + off
            if p.look_at_target:
                poses.append(_look_at(pos, target, roll()))
            else:
                m = Matrix.Translation(pos) @ rot.to_matrix().to_4x4()
                if p.roll_jitter > 0:
                    m = m @ Matrix.Rotation(roll(), 4, 'Z')
                poses.append(m)

    elif p.view_method == 'CURVE':
        if p.curve is None:
            raise RuntimeError("Pick a curve object")
        pts = _sample_curve(p.curve, n)
        base_rot = cam_obj.matrix_world.decompose()[1].to_matrix().to_4x4()
        for pos in pts:
            if p.look_at_target:
                poses.append(_look_at(pos, target, roll()))
            else:
                poses.append(Matrix.Translation(pos) @ base_rot)
    return poses


def _sample_curve(curve_obj, n):
    """n points evenly spaced (by arc length) on the evaluated curve."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    ev = curve_obj.evaluated_get(depsgraph)
    mesh = ev.to_mesh()
    try:
        verts = [curve_obj.matrix_world @ v.co for v in mesh.vertices]
        # order along edges
        if len(mesh.edges):
            adj = {}
            for e in mesh.edges:
                a, b = e.vertices
                adj.setdefault(a, []).append(b)
                adj.setdefault(b, []).append(a)
            start = next((k for k, v in adj.items() if len(v) == 1), 0)
            order, prev, cur = [start], None, start
            while True:
                nxt = [k for k in adj.get(cur, []) if k != prev and k not in order]
                if not nxt:
                    break
                prev, cur = cur, nxt[0]
                order.append(cur)
            verts = [verts[i] for i in order]
    finally:
        ev.to_mesh_clear()
    if len(verts) < 2:
        return verts * n
    seg = [(verts[i + 1] - verts[i]).length for i in range(len(verts) - 1)]
    total = sum(seg)
    out = []
    for k in range(n):
        d = total * (k / (n - 1) if n > 1 else 0.0)
        i = 0
        while i < len(seg) - 1 and d > seg[i]:
            d -= seg[i]
            i += 1
        t = d / seg[i] if seg[i] > 0 else 0.0
        out.append(verts[i].lerp(verts[i + 1], min(1.0, t)))
    return out


def clear_views(scene, cam_obj):
    if cam_obj.animation_data:
        cam_obj.animation_data_clear()


def keyframe_poses(scene, cam_obj, poses, start_frame=None):
    cam_obj.rotation_mode = 'XYZ'
    if start_frame is None:
        start_frame = scene.frame_start
    prev = None
    for k, m in enumerate(poses):
        f = start_frame + k
        cam_obj.matrix_world = m
        # keep euler angles continuous between keys
        if prev is not None:
            cam_obj.rotation_euler = m.to_euler('XYZ', prev)
        prev = cam_obj.rotation_euler.copy()
        cam_obj.keyframe_insert("location", frame=f)
        cam_obj.keyframe_insert("rotation_euler", frame=f)
    if cam_obj.animation_data and cam_obj.animation_data.action:
        _set_constant_interpolation(cam_obj.animation_data.action)
    scene.frame_start = start_frame
    scene.frame_end = start_frame + len(poses) - 1
    scene.frame_set(start_frame)


def _set_constant_interpolation(action):
    def fcurves(act):
        if hasattr(act, "fcurves"):
            try:
                return list(act.fcurves)
            except Exception:
                pass
        out = []  # layered actions (Blender >= 4.4)
        for layer in getattr(act, "layers", []):
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    out.extend(bag.fcurves)
        return out
    for fc in fcurves(action):
        for kp in fc.keyframe_points:
            kp.interpolation = 'CONSTANT'


# ------------------------------------------------------------------ operators
def _require_camera(op, context):
    cam = camera.get_camera(context.scene)
    if cam is None:
        op.report({'ERROR'}, "Create the PlenoGS camera first")
    return cam


class CAMGEN2_OT_PlenoGSGenerateViews(bpy.types.Operator):
    """Place the dataset views (one keyframe per frame) with the selected method"""
    bl_idname = "camgen2.plenogs_generate_views"
    bl_label = "Generate Views"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        cam = _require_camera(self, context)
        if cam is None:
            return {'CANCELLED'}
        try:
            poses = generate_poses(scene, cam)
        except RuntimeError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        p = scene.cg_plenogs
        start = scene.frame_start
        if p.replace_views:
            clear_views(scene, cam)
        elif cam.animation_data and cam.animation_data.action:
            start = scene.frame_end + 1
        keyframe_poses(scene, cam, poses, start)
        self.report({'INFO'}, f"{len(poses)} views, frames {scene.frame_start}-{scene.frame_end}")
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSAddCurrentView(bpy.types.Operator):
    """Keyframe the current camera pose as the next view"""
    bl_idname = "camgen2.plenogs_add_view"
    bl_label = "Add Current View"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        cam = _require_camera(self, context)
        if cam is None:
            return {'CANCELLED'}
        has_keys = bool(cam.animation_data and cam.animation_data.action)
        m = cam.matrix_world.copy()
        first = scene.frame_start
        frame = scene.frame_end + 1 if has_keys else first
        keyframe_poses(scene, cam, [m], frame)
        scene.frame_start = first
        scene.frame_set(frame)
        self.report({'INFO'}, f"View added at frame {frame}")
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSClearViews(bpy.types.Operator):
    """Remove all view keyframes of the PlenoGS camera"""
    bl_idname = "camgen2.plenogs_clear_views"
    bl_label = "Clear Views"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        cam = _require_camera(self, context)
        if cam is None:
            return {'CANCELLED'}
        clear_views(context.scene, cam)
        return {'FINISHED'}


classes = (CAMGEN2_OT_PlenoGSGenerateViews, CAMGEN2_OT_PlenoGSAddCurrentView,
           CAMGEN2_OT_PlenoGSClearViews)
