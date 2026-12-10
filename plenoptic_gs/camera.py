# ------------------------------------------------------------------------
#    Creation / synchronisation of the PlenoGS camera object (OSL custom camera)
# ------------------------------------------------------------------------
import pathlib

import bpy
from mathutils import Matrix

from . import model
from .properties import to_params

CAMERA_NAME = "PlenoGS_Camera"
TEXT_NAME = "plenoptic_camera.osl"
SHADER_PATH = pathlib.Path(__file__).with_name("plenoptic_camera.osl")

# Blender camera local axes (x right, y up, -z forward) -> COLMAP (x right, y down, z forward)
BLENDER_TO_COLMAP = Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))


def _report(level, msg):
    print(f"[PlenoGS] {level}: {msg}")


def mm_to_scene_units(scene) -> float:
    """Scene units per millimetre."""
    return 0.001 / scene.unit_settings.scale_length


def get_camera(scene):
    obj = bpy.data.objects.get(CAMERA_NAME)
    if obj is not None and obj.type == 'CAMERA' and obj.data.type == 'CUSTOM':
        return obj
    return None


def _shader_text():
    """Text datablock holding the shader, always refreshed from the addon file."""
    txt = bpy.data.texts.get(TEXT_NAME)
    if txt is None:
        txt = bpy.data.texts.new(TEXT_NAME)
    source = SHADER_PATH.read_text()
    if txt.as_string() != source:
        txt.clear()
        txt.write(source)
    return txt


def compile_shader(cam_data) -> bool:
    cam_data.type = 'CUSTOM'
    cam_data.custom_mode = 'INTERNAL'
    cam_data.custom_shader = _shader_text()
    try:
        from cycles import osl
    except ImportError:
        _report('ERROR', "Cycles add-on not available")
        return False
    return bool(osl.update_custom_camera_shader(cam_data, _report))


def create_camera(context):
    """Create (or rebuild) the PlenoGS camera and make it the scene camera."""
    scene = context.scene
    obj = bpy.data.objects.get(CAMERA_NAME)
    if obj is None:
        cam_data = bpy.data.cameras.new(CAMERA_NAME)
        obj = bpy.data.objects.new(CAMERA_NAME, cam_data)
        scene.collection.objects.link(obj)
        obj.location = (0.0, -1.0, 0.0)
        obj.rotation_euler = (1.5707963, 0.0, 0.0)  # looking along +y
    elif obj.type != 'CAMERA':
        raise RuntimeError(f"An object named {CAMERA_NAME} exists and is not a camera")
    cam_data = obj.data
    cam_data.clip_start = 1e-6
    cam_data.clip_end = 1e6
    cam_data.display_size = 0.05
    if not compile_shader(cam_data):
        raise RuntimeError("OSL compilation of the plenoptic camera failed (see console)")
    scene.camera = obj
    scene.render.engine = 'CYCLES'
    sync_camera(scene)
    return obj


def shader_values(scene, params: model.PlenoParams, mode: str, mask: bool) -> dict:
    return dict(
        mode=0 if mode == 'IDEAL' else 1,
        width=params.width, height=params.height,
        mla_center_x=params.mla_center_x, mla_center_y=params.mla_center_y,
        mla_diameter=params.mla_diameter, pix=params.pix,
        F=params.F, M=params.M, s=params.s, ox=params.ox, oy=params.oy,
        grid_orientation=params.grid_orientation, pitch=int(params.pitch),
        mask=int(mask), f_number=params.f_number, ml_types=params.ml_types,
        f_ml1=params.f_ml[0], f_ml2=params.f_ml[1], f_ml3=params.f_ml[2],
        unit_scale=mm_to_scene_units(scene),
    )


def apply_shader_values(cam_obj, values: dict):
    props = cam_obj.data.cycles_custom
    if any(k not in props for k in values):
        compile_shader(cam_obj.data)
    for k, v in values.items():
        props[k] = v
    cam_obj.data.update_tag()


def sync_camera(scene):
    """Push the scene settings to the camera shader and the render resolution."""
    obj = get_camera(scene)
    p = scene.cg_plenogs
    scene.render.resolution_x = p.width
    scene.render.resolution_y = p.height
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    if obj is None:
        return
    apply_shader_values(obj, shader_values(scene, to_params(p), p.mode, p.mask))


def apply_render_settings(scene):
    p = scene.cg_plenogs
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = p.samples
    scene.cycles.filter_width = p.filter_width
    scene.view_settings.exposure = p.exposure


def gpu_backend(context) -> str:
    addon = context.preferences.addons.get('cycles')
    return addon.preferences.compute_device_type if addon else 'NONE'


def device_problem(context):
    """Message if the scene would render the OSL camera black, else None.

    Cycles runs OSL custom cameras on CPU and OptiX only: with CUDA / HIP / oneAPI /
    Metal the camera produces no rays (black image).
    """
    if context.scene.cycles.device != 'GPU':
        return None
    backend = gpu_backend(context)
    if backend == 'OPTIX':
        return None
    return (f"GPU backend {backend}: OSL cameras render black. "
            "Use OptiX (NVIDIA RTX) or CPU")


def enable_optix(context) -> bool:
    """Switch Cycles to OptiX and enable its devices. False if no OptiX device."""
    addon = context.preferences.addons.get('cycles')
    if addon is None:
        return False
    prefs = addon.preferences
    try:
        prefs.compute_device_type = 'OPTIX'
    except TypeError:
        return False
    prefs.refresh_devices()
    optix = [d for d in prefs.devices if d.type == 'OPTIX']
    if not optix:
        return False
    for d in prefs.devices:
        d.use = d.type == 'OPTIX'
    context.scene.cycles.device = 'GPU'
    return True


# ------------------------------------------------------------------ poses
def colmap_world_to_camera(cam_obj, mm_per_unit: float):
    """COLMAP (R, t) world->camera of a Blender camera object; t in mm (x mm_per_unit).

    The camera object origin is the main-lens optical centre (thin-lens model).
    """
    mw = cam_obj.matrix_world
    loc, rot, _ = mw.decompose()
    R_c2w = rot.to_matrix() @ BLENDER_TO_COLMAP
    R_w2c = R_c2w.transposed()
    C = loc * mm_per_unit
    t = -(R_w2c @ C)
    return R_w2c, t
