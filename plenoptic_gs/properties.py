# ------------------------------------------------------------------------
#    Scene properties of the PlenoGS plenoptic camera (scene.cg_plenogs)
# ------------------------------------------------------------------------
import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)

from . import model


def _update_camera(self, context):
    from . import camera
    camera.sync_camera(context.scene)


def _update_center(self, context):
    if self.auto_mla_center:
        # avoid recursion: assignments below trigger _update_camera only
        self["mla_center_x"] = self.width / 2.0
        self["mla_center_y"] = self.height / 2.0
    _update_camera(self, context)


class PlenoGSSettings(bpy.types.PropertyGroup):
    # ---------------------------------------------------------- intrinsics
    width: IntProperty(name="Width", description="Sensor width [px]", default=3840, min=8,
                       max=100000, update=_update_center)
    height: IntProperty(name="Height", description="Sensor height [px]", default=2160, min=8,
                        max=100000, update=_update_center)
    auto_mla_center: BoolProperty(name="Centre MLA on sensor",
                                  description="MLA grid origin = sensor centre",
                                  default=False, update=_update_center)
    mla_center_x: FloatProperty(name="MLA centre x", description="MLA grid origin x [px]",
                                default=1912.17, precision=3, update=_update_camera)
    mla_center_y: FloatProperty(name="MLA centre y", description="MLA grid origin y [px]",
                                default=1092.96, precision=3, update=_update_camera)
    mla_diameter: FloatProperty(name="Microlens pitch D",
                                description="Microlens centre-to-centre distance [px] "
                                            "(cameras.txt 'mla diameter')",
                                default=34.978, min=1.0, precision=3, update=_update_camera)
    grid_orientation: EnumProperty(
        name="Grid", description="Hexagonal MLA grid orientation",
        items=[('0', "Horizontal (pointy-top)", "mla_rotation = 0"),
               ('1', "Vertical (flat-top)", "mla_rotation = pi/2")],
        default='0', update=_update_camera)
    pix_um: FloatProperty(name="Pixel size", description="Pixel size [µm] (cameras.txt: pix in mm)",
                          default=2.24, min=0.01, precision=4, update=_update_camera)
    F: FloatProperty(name="F", description="Main-lens focal length [mm]", default=25.0,
                     min=0.1, precision=4, update=_update_camera)
    M: FloatProperty(name="M", description="Main-lens focal plane -> MLA distance [mm] "
                                           "(can be negative)",
                     default=-0.0399, precision=5, update=_update_camera)
    s: FloatProperty(name="s", description="MLA -> sensor distance [mm]", default=0.3643,
                     min=1e-4, precision=5, update=_update_camera)
    ox: FloatProperty(name="ml centre x", description="Main-lens optical centre offset x [mm]",
                      default=0.0, precision=5, update=_update_camera)
    oy: FloatProperty(name="ml centre y", description="Main-lens optical centre offset y [mm]",
                      default=0.0, precision=5, update=_update_camera)

    # ---------------------------------------------------------- model
    mode: EnumProperty(
        name="Model",
        items=[('IDEAL', "Ideal (PlenoGS)",
                "Thin main lens + pinhole microlenses: exactly the PlenoGS projection"),
               ('REALISTIC', "Realistic",
                "Thin main lens with aperture + thin microlenses (1 or 3 focal lengths): "
                "defocus blur, vignetting")],
        default='IDEAL', update=_update_camera)
    pitch: BoolProperty(name="Pitch compensation",
                        description="Micro-images centred on the lens centres seen from the "
                                    "main-lens centre (PlenoGS 'pitch' render setting). "
                                    "Always on in the realistic model",
                        default=True, update=_update_camera)
    mask: BoolProperty(name="Micro-image mask",
                       description="Ideal model: black outside the disk of the PlenoGS gate "
                                   "(diameter D, or D*pitch factor)",
                       default=True, update=_update_camera)
    use_aperture_ideal: BoolProperty(name="Main-lens aperture",
                                     description="Ideal model: also clip rays by the main-lens "
                                                 "aperture (f-number below)",
                                     default=False, update=_update_camera)
    f_number: FloatProperty(name="f-number", description="Main-lens f-number", default=4.6,
                            min=0.3, max=128.0, precision=3, update=_update_camera)
    ml_types: EnumProperty(name="Microlens types",
                           items=[('1', "1 type", "All microlenses identical"),
                                  ('3', "3 types", "Raytrix-like: type = (q - r) mod 3")],
                           default='3', update=_update_camera)
    f_ml1: FloatProperty(name="f type 0", description="Microlens focal length, type 0 [mm]",
                         default=0.546, min=1e-4, precision=5, update=_update_camera)
    f_ml2: FloatProperty(name="f type 1", description="Microlens focal length, type 1 [mm]",
                         default=0.455, min=1e-4, precision=5, update=_update_camera)
    f_ml3: FloatProperty(name="f type 2", description="Microlens focal length, type 2 [mm]",
                         default=0.410, min=1e-4, precision=5, update=_update_camera)

    # ---------------------------------------------------------- render
    samples: IntProperty(name="Samples", default=128, min=1, max=100000)
    exposure: FloatProperty(name="Exposure (EV)",
                            description="Colour-management exposure of the renders, in stops",
                            default=0.0, min=-10.0, max=10.0, step=10)
    filter_width: FloatProperty(name="Pixel filter width",
                                description="Cycles pixel filter width [px]. 0.01 = one ray per "
                                            "pixel centre (exactly what PlenoGS evaluates)",
                                default=1.0, min=0.01, max=10.0)

    # ---------------------------------------------------------- views
    target: PointerProperty(name="Target", type=bpy.types.Object,
                            description="Object the views look at (default: world origin)")
    view_method: EnumProperty(
        name="Method",
        items=[('ORBIT', "Orbit", "Ring around the target at a fixed elevation"),
               ('SPHERE', "Sphere / dome", "Evenly spread (Fibonacci) on a sphere band"),
               ('RANDOM', "Random shell", "Random positions in a spherical shell"),
               ('GRID', "Planar grid", "Lateral grid around the current camera pose "
                                       "(small baseline, typical plenoptic capture)"),
               ('LINE', "Lateral line", "Views along the camera's x axis"),
               ('CURVE', "Along curve", "Positions sampled on a curve object")],
        default='ORBIT')
    n_views: IntProperty(name="Views", default=20, min=1, max=10000)
    radius: FloatProperty(name="Radius", default=1.0, min=0.0, subtype='DISTANCE', unit='LENGTH')
    radius_max: FloatProperty(name="Radius max", default=1.5, min=0.0, subtype='DISTANCE',
                              unit='LENGTH')
    elevation: FloatProperty(name="Elevation", default=0.35, subtype='ANGLE', unit='ROTATION',
                             min=-1.5707, max=1.5707)
    elevation_min: FloatProperty(name="Elevation min", default=0.1, subtype='ANGLE',
                                 unit='ROTATION', min=-1.5707, max=1.5707)
    elevation_max: FloatProperty(name="Elevation max", default=1.2, subtype='ANGLE',
                                 unit='ROTATION', min=-1.5707, max=1.5707)
    azimuth_start: FloatProperty(name="Azimuth start", default=0.0, subtype='ANGLE',
                                 unit='ROTATION')
    azimuth_range: FloatProperty(name="Azimuth range", default=6.283185, subtype='ANGLE',
                                 unit='ROTATION', min=0.0, max=6.283185)
    grid_nx: IntProperty(name="Columns", default=5, min=1, max=1000)
    grid_ny: IntProperty(name="Rows", default=4, min=1, max=1000)
    spacing_x: FloatProperty(name="Spacing x", default=0.02, subtype='DISTANCE', unit='LENGTH')
    spacing_y: FloatProperty(name="Spacing y", default=0.02, subtype='DISTANCE', unit='LENGTH')
    line_length: FloatProperty(name="Length", default=0.2, subtype='DISTANCE', unit='LENGTH')
    curve: PointerProperty(name="Curve", type=bpy.types.Object,
                           poll=lambda self, obj: obj.type == 'CURVE')
    look_at_target: BoolProperty(name="Look at target",
                                 description="Orient every view towards the target "
                                             "(grid / line / curve: else keep the current "
                                             "orientation)",
                                 default=True)
    roll_jitter: FloatProperty(name="Roll jitter", default=0.0, subtype='ANGLE', unit='ROTATION',
                               min=0.0, max=3.14159)
    seed: IntProperty(name="Seed", default=0)
    replace_views: BoolProperty(name="Replace existing views", default=True,
                                description="Clear the camera keyframes before adding views")

    # ---------------------------------------------------------- export
    output_dir: StringProperty(name="Output", subtype='DIR_PATH', default="//plenoptic_dataset/")
    image_format: EnumProperty(name="Format",
                               items=[('PNG', "PNG", ""), ('JPEG', "JPEG", "")], default='PNG')
    export_disparity: BoolProperty(name="Disparity maps", default=True,
                                   description="disparity/NNNN.npy, PlenoGS encoding "
                                               "(value = disp / disparity_max * 255)")
    disparity_max_auto: BoolProperty(
        name="Auto (= D)", default=True,
        description="disparity_max = micro-image diameter D [px]. disp = s*D/z2 = D/v, and a point "
                    "seen by at least two microlenses has virtual depth v >= 1, so disp <= D")
    disparity_max: FloatProperty(name="disparity_max",
                                 description="Manual encoding scale. Must equal the trainer's "
                                             "--disparity_max",
                                 default=14.4, min=0.01)
    export_depth: BoolProperty(name="Depth GT", default=True,
                               description="depth/NNNN.npy: camera-frame Z [mm] per pixel "
                                           "(0 = no surface)")
    n_points: IntProperty(name="points3D", default=50000, min=0, max=10000000,
                          description="Points sampled on visible meshes for sparse/0/points3D.txt")
    export_pinhole: BoolProperty(name="Pinhole twin", default=False,
                                 description="Also render the same poses with a pinhole camera "
                                             "(focal F, same sensor) into <output>/pinhole")
    render_images: BoolProperty(name="Render images", default=True,
                                description="Off: only write the sparse model (and GT maps)")


classes = (PlenoGSSettings,)


def to_params(p: PlenoGSSettings) -> model.PlenoParams:
    """Scene settings -> model.PlenoParams (lengths in mm)."""
    realistic = p.mode == 'REALISTIC'
    return model.PlenoParams(
        width=p.width, height=p.height,
        mla_center_x=p.mla_center_x, mla_center_y=p.mla_center_y,
        mla_diameter=p.mla_diameter, pix=p.pix_um * 1e-3, F=p.F, M=p.M, s=p.s,
        ox=p.ox, oy=p.oy, grid_orientation=int(p.grid_orientation),
        pitch=True if realistic else p.pitch,
        f_number=p.f_number if (realistic or p.use_aperture_ideal) else 0.0,
        ml_types=int(p.ml_types), f_ml=(p.f_ml1, p.f_ml2, p.f_ml3))


def disparity_max(p):
    """Encoding scale used for disparity/*.npy (and to pass to the trainer)."""
    return p.mla_diameter if p.disparity_max_auto else p.disparity_max
