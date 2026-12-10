# ------------------------------------------------------------------------
#    Camera operators of the PlenoGS camera
# ------------------------------------------------------------------------
import math

import bpy
from bpy_extras.io_utils import ImportHelper

from . import camera, model
from .properties import to_params


class CAMGEN2_OT_PlenoGSCreateCamera(bpy.types.Operator):
    """Create (or rebuild) the PlenoGS plenoptic camera (Cycles OSL custom camera)"""
    bl_idname = "camgen2.plenogs_create_camera"
    bl_label = "Create PlenoGS Camera"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if bpy.app.version < (5, 0, 0):
            self.report({'ERROR'}, "Custom OSL cameras need Blender 5.0 or newer")
            return {'CANCELLED'}
        try:
            obj = camera.create_camera(context)
        except RuntimeError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        camera.apply_render_settings(context.scene)
        problem = camera.device_problem(context)
        if problem:
            self.report({'WARNING'}, problem)
        self.report({'INFO'}, f"{obj.name} ready (scene camera)")
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSApplyRender(bpy.types.Operator):
    """Apply samples / pixel filter and push the parameters to the camera"""
    bl_idname = "camgen2.plenogs_apply_render"
    bl_label = "Apply Render Settings"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        camera.apply_render_settings(context.scene)
        camera.sync_camera(context.scene)
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSUseOptix(bpy.types.Operator):
    """Render on the GPU with OptiX (OSL cameras render black with CUDA). Changes the
    Cycles device preference (Preferences > System) to OptiX"""
    bl_idname = "camgen2.plenogs_use_optix"
    bl_label = "Use OptiX"

    def execute(self, context):
        if not camera.enable_optix(context):
            self.report({'ERROR'}, "No OptiX device found: render on CPU")
            return {'CANCELLED'}
        context.preferences.is_dirty = True
        self.report({'INFO'}, "Cycles: GPU with OptiX")
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSMatchFNumber(bpy.types.Operator):
    """Set the main-lens f-number so that neighbouring micro-images just touch"""
    bl_idname = "camgen2.plenogs_match_fnumber"
    bl_label = "Match f-number"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        p = context.scene.cg_plenogs
        p.f_number = model.matched_f_number(to_params(p))
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSFocalsFromVirtualDepth(bpy.types.Operator):
    """Set the microlens focal lengths so that each type is sharp at the given virtual depth
    v = z2 / s (Raytrix convention; disparity of a sharp point = D / v)"""
    bl_idname = "camgen2.plenogs_focals_from_vd"
    bl_label = "Focal lengths from virtual depths"
    bl_options = {'REGISTER', 'UNDO'}

    v1: bpy.props.FloatProperty(name="v type 0", default=3.0)
    v2: bpy.props.FloatProperty(name="v type 1", default=5.0)
    v3: bpy.props.FloatProperty(name="v type 2", default=9.0)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        p = context.scene.cg_plenogs
        c = to_params(p)
        try:
            p.f_ml1 = model.ml_focal_for_virtual_depth(c, self.v1)
            p.f_ml2 = model.ml_focal_for_virtual_depth(c, self.v2)
            p.f_ml3 = model.ml_focal_for_virtual_depth(c, self.v3)
        except ZeroDivisionError:
            self.report({'ERROR'}, "Virtual depth 1 is not reachable (infinite focal length)")
            return {'CANCELLED'}
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSImportCamerasTxt(bpy.types.Operator, ImportHelper):
    """Load the intrinsics from a PlenoGS/PlenoSFM cameras.txt (PLENOPTIC camera)"""
    bl_idname = "camgen2.plenogs_import_cameras_txt"
    bl_label = "Load cameras.txt"
    filename_ext = ".txt"
    filter_glob: bpy.props.StringProperty(default="*.txt", options={'HIDDEN'})

    def execute(self, context):
        p = context.scene.cg_plenogs
        with open(self.filepath) as f:
            for line in f:
                e = line.split()
                if not e or e[0].startswith("#") or len(e) < 14:
                    continue
                if e[1] not in ("PLENOPTIC", "6"):
                    continue
                v = list(map(float, e[4:14]))
                p.auto_mla_center = False
                p.width, p.height = int(e[2]), int(e[3])
                p.mla_center_x, p.mla_center_y = v[0], v[1]
                p.grid_orientation = '1' if abs(v[2] - math.pi / 2) < 1e-3 else '0'
                p.mla_diameter = v[3]
                p.pix_um = v[4] * 1000.0
                p.F, p.M, p.s = v[5], v[6], v[7]
                p.ox, p.oy = v[8], v[9]
                self.report({'INFO'}, "Plenoptic intrinsics loaded")
                return {'FINISHED'}
        self.report({'ERROR'}, "No PLENOPTIC camera line found")
        return {'CANCELLED'}


classes = (CAMGEN2_OT_PlenoGSCreateCamera, CAMGEN2_OT_PlenoGSApplyRender, CAMGEN2_OT_PlenoGSUseOptix,
           CAMGEN2_OT_PlenoGSMatchFNumber, CAMGEN2_OT_PlenoGSFocalsFromVirtualDepth,
           CAMGEN2_OT_PlenoGSImportCamerasTxt)
