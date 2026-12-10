# ------------------------------------------------------------------------
#    GUI of the PlenoGS camera (Properties editor > Scene)
# ------------------------------------------------------------------------
import math

import bpy

from . import background, camera, model
from .properties import to_params


class _Base:
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "scene"


class CAMGEN2_PT_PlenoGS(_Base, bpy.types.Panel):
    bl_idname = "CAMGEN2_PT_PlenoGS"
    bl_label = "PlenoGS Plenoptic Camera"
    bl_order = 999998

    def draw(self, context):
        layout = self.layout
        cam = camera.get_camera(context.scene)
        row = layout.row(align=True)
        row.operator("camgen2.plenogs_create_camera",
                     text="Rebuild Camera" if cam else "Create Camera", icon='CAMERA_DATA')
        row.operator("camgen2.plenogs_import_cameras_txt", text="Load cameras.txt",
                     icon='FILE_TEXT')
        if cam is None:
            layout.label(text="Thin main lens + MLA, renders with Cycles (CPU / OptiX)",
                         icon='INFO')
        _device_warning(layout, context)


def _device_warning(layout, context):
    problem = camera.device_problem(context)
    if problem:
        box = layout.box()
        box.alert = True
        box.label(text=problem, icon='ERROR')
        row = box.row(align=True)
        row.operator("camgen2.plenogs_use_optix", icon='GPU')
        row.prop(context.scene.cycles, "device", text="")


class CAMGEN2_PT_PlenoGSIntrinsics(_Base, bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_PlenoGS"
    bl_label = "Intrinsics (cameras.txt)"

    def draw(self, context):
        p = context.scene.cg_plenogs
        col = self.layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(p, "width")
        col.prop(p, "height")
        col.prop(p, "pix_um", text="Pixel size (µm)")
        col.separator()
        col.prop(p, "grid_orientation")
        col.prop(p, "mla_diameter", text="Microlens pitch D (px)")
        col.prop(p, "auto_mla_center")
        sub = col.column(align=True)
        sub.enabled = not p.auto_mla_center
        sub.prop(p, "mla_center_x", text="MLA centre x (px)")
        sub.prop(p, "mla_center_y", text="MLA centre y (px)")
        col.separator()
        col.prop(p, "F", text="F (mm)")
        col.prop(p, "M", text="M (mm)")
        col.prop(p, "s", text="s (mm)")
        col.prop(p, "ox", text="ml centre x (mm)")
        col.prop(p, "oy", text="ml centre y (mm)")


class CAMGEN2_PT_PlenoGSModel(_Base, bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_PlenoGS"
    bl_label = "Optical Model"

    def draw(self, context):
        p = context.scene.cg_plenogs
        layout = self.layout
        layout.prop(p, "mode", expand=True)
        col = layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        if p.mode == 'IDEAL':
            col.prop(p, "pitch")
            col.prop(p, "mask")
            col.prop(p, "use_aperture_ideal")
            sub = col.row(align=True)
            sub.enabled = p.use_aperture_ideal
            sub.prop(p, "f_number")
            sub.operator("camgen2.plenogs_match_fnumber", text="", icon='AUTO')
        else:
            row = col.row(align=True)
            row.prop(p, "f_number")
            row.operator("camgen2.plenogs_match_fnumber", text="", icon='AUTO')
            col.prop(p, "ml_types")
            col.prop(p, "f_ml1", text="f type 0 (mm)" if p.ml_types == '3' else "f (mm)")
            if p.ml_types == '3':
                col.prop(p, "f_ml2", text="f type 1 (mm)")
                col.prop(p, "f_ml3", text="f type 2 (mm)")
            col.operator("camgen2.plenogs_focals_from_vd", icon='DRIVER_DISTANCE')

        # ---- derived information
        c = to_params(p)
        box = layout.box()
        box.label(text="Derived", icon='INFO')
        g = box.column(align=True)
        g.label(text=f"Pitch factor (F+M+s)/(F+M): {c.pitch_factor:.5f}")
        g.label(text=f"Gate / micro-image diameter: {c.gate_diameter:.3f} px")
        fd = c.focus_distance
        g.label(text="MLA-conjugate plane: " + (f"Z = {fd:.1f} mm" if math.isfinite(fd) else "infinity")
                + ("  (virtual)" if fd < 0 else ""))
        g.label(text=f"Matched f-number: {model.matched_f_number(c):.3f}")
        if p.mode == 'REALISTIC':
            for k in range(c.ml_types):
                z2, vd, Z = model.in_focus_depth(c, c.f_ml[k])
                zs = f"{Z:.1f} mm" if math.isfinite(Z) and Z > 0 else "not reachable"
                g.label(text=f"Type {k}: sharp at v = {vd:.2f} (disp {c.mla_diameter / vd if vd else 0:.2f} px), Z = {zs}")


class CAMGEN2_PT_PlenoGSRender(_Base, bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_PlenoGS"
    bl_label = "Render"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        p = context.scene.cg_plenogs
        col = self.layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(p, "samples")
        col.prop(p, "filter_width")
        col.prop(p, "exposure")
        col.prop(context.scene.cycles, "device")
        _device_warning(self.layout, context)
        self.layout.operator("camgen2.plenogs_apply_render", icon='CHECKMARK')


class CAMGEN2_PT_PlenoGSViews(_Base, bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_PlenoGS"
    bl_label = "Views"

    def draw(self, context):
        p = context.scene.cg_plenogs
        layout = self.layout
        col = layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(p, "view_method")
        col.prop(p, "target")
        m = p.view_method
        if m != 'GRID':
            col.prop(p, "n_views")
        if m == 'ORBIT':
            col.prop(p, "radius")
            col.prop(p, "elevation")
            col.prop(p, "azimuth_start")
            col.prop(p, "azimuth_range")
        elif m in ('SPHERE', 'RANDOM'):
            col.prop(p, "radius", text="Radius" if m == 'SPHERE' else "Radius min")
            if m == 'RANDOM':
                col.prop(p, "radius_max")
            col.prop(p, "elevation_min")
            col.prop(p, "elevation_max")
            col.prop(p, "azimuth_start")
            if m == 'RANDOM':
                col.prop(p, "azimuth_range")
        elif m == 'GRID':
            col.prop(p, "grid_nx")
            col.prop(p, "grid_ny")
            col.prop(p, "spacing_x")
            col.prop(p, "spacing_y")
            col.prop(p, "look_at_target")
        elif m == 'LINE':
            col.prop(p, "line_length")
            col.prop(p, "look_at_target")
        elif m == 'CURVE':
            col.prop(p, "curve")
            col.prop(p, "look_at_target")
        col.prop(p, "roll_jitter")
        if m == 'RANDOM' or p.roll_jitter > 0:
            col.prop(p, "seed")
        col.prop(p, "replace_views")
        if m in ('GRID', 'LINE'):
            layout.label(text="Centred on the current camera pose", icon='INFO')
        row = layout.row(align=True)
        row.operator("camgen2.plenogs_generate_views", icon='OUTLINER_OB_CAMERA')
        row.operator("camgen2.plenogs_add_view", text="", icon='ADD')
        row.operator("camgen2.plenogs_clear_views", text="", icon='TRASH')
        layout.label(text=f"Frames {context.scene.frame_start} - {context.scene.frame_end} "
                          f"({context.scene.frame_end - context.scene.frame_start + 1} views)")


class CAMGEN2_PT_PlenoGSExport(_Base, bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_PlenoGS"
    bl_label = "Export Dataset"

    def draw(self, context):
        p = context.scene.cg_plenogs
        layout = self.layout
        col = layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(p, "output_dir")
        col.prop(p, "image_format")
        col.prop(p, "render_images")
        col.prop(p, "export_disparity")
        sub = col.column(align=True)
        sub.enabled = p.export_disparity
        sub.prop(p, "disparity_max_auto")
        if p.disparity_max_auto:
            sub.label(text=f"disparity_max = D = {p.mla_diameter:.4g} px  (v >= 1)")
        else:
            sub.prop(p, "disparity_max")
        col.prop(p, "export_depth")
        col.prop(p, "n_points")
        col.prop(p, "export_pinhole")
        j = background.job()
        if j.running:
            box = layout.box()
            box.progress(factor=j.progress, type='BAR',
                         text=f"{100 * j.progress:.0f} %  {j.status}")
            box.operator("camgen2.plenogs_cancel_export", icon='CANCEL')
        else:
            layout.operator("camgen2.plenogs_export", icon='RENDER_ANIMATION')
            if j.error:
                layout.label(text=f"Last export failed: {j.error}", icon='ERROR')
            elif j.result:
                layout.label(text=f"Last export: {j.result.get('out')}", icon='CHECKMARK')
        row = layout.row(align=True)
        row.operator("camgen2.plenogs_write_sparse", icon='FILE_TICK')
        row.operator("camgen2.plenogs_export_blocking", text="", icon='LOCKED')


classes = (CAMGEN2_PT_PlenoGS, CAMGEN2_PT_PlenoGSIntrinsics, CAMGEN2_PT_PlenoGSModel,
           CAMGEN2_PT_PlenoGSRender, CAMGEN2_PT_PlenoGSViews, CAMGEN2_PT_PlenoGSExport)
