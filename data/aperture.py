# ------------------------------------------------------------------------
#   Aperture parameters and update functions
# ------------------------------------------------------------------------

import bpy
from dataclasses import dataclass
import math

from .focus_config import MLA_position_type
from ..helper import check_and_load_cam_data
from ..create_meshes import create_aperture
from .. import lens_math

# ------------------------------------------------------------------------
#   Update functions
# ------------------------------------------------------------------------

def update_type(self, context):
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    
    if cg_aperture.type == 'Curved':
        # Enable curved blades and set iris data
        if 'cg.Blade' in bpy.data.objects:
            bpy.data.objects['cg.Blade'].hide_viewport = False
            bpy.data.objects['cg.Blade'].hide_render = False
            bpy.data.objects['cg.Diaphragm_Hull'].hide_viewport = False
            bpy.data.objects['cg.Diaphragm_Hull'].hide_render = False
            bpy.data.objects['cg.Aperture_Plane'].hide_viewport = True
            bpy.data.objects['cg.Aperture_Plane'].hide_render = True

            update_blades(self, context)
            update_size(self, context)

    else:# Enable straight blades and set iris data
        if 'cg.Iris' in bpy.data.objects:
            # Disable curved blades
            bpy.data.objects['cg.Blade'].hide_viewport = True
            bpy.data.objects['cg.Blade'].hide_render = True
            bpy.data.objects['cg.Diaphragm_Hull'].hide_viewport = True
            bpy.data.objects['cg.Diaphragm_Hull'].hide_render = True
            bpy.data.objects['cg.Aperture_Plane'].hide_viewport = False
            bpy.data.objects['cg.Aperture_Plane'].hide_render = False

            cg_main_lens = bpy.data.scenes[0].cg_main_lens
            check_and_load_cam_data(self, context)
            create_aperture(cg_main_lens.parameters.surfaces[cg_main_lens.properties.aperture_idx].height/2)

def update_blades(self, context):
    cg_aperture = bpy.data.scenes[0].cg_aperture

    # Set curved blade aperture
    if cg_aperture.type == 'Curved' and 'cg.Diaphragm_Geo' in bpy.data.node_groups:
        bpy.data.node_groups['cg.Diaphragm_Geo'].nodes['Number of Blades'].outputs[0].default_value = cg_aperture.blades

    # Set straight blade aperture
    if cg_aperture.type == 'Straight' and 'cg.Iris' in bpy.data.objects:
        cg_main_lens = bpy.data.scenes[0].cg_main_lens
        check_and_load_cam_data(self, context)
        create_aperture(cg_main_lens.parameters.surfaces[cg_main_lens.properties.aperture_idx].height/2)

    return

def update_f_number(self, context):
    check_and_load_cam_data(self, context)
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if cg_aperture.f_number < cg_aperture.f_number_min:
        cg_aperture.f_number = cg_aperture.f_number_min
        return

    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    if cg_virt_props.aperture_update_coupled:
        cg_virt_props.aperture_update_coupled = False
        cg_aperture.size = cg_main_lens.properties.aperture_entrance_ratio * cg_main_lens.properties.current_focal_length / cg_aperture.f_number
    cg_virt_props.aperture_update_coupled = True


    f = cg_main_lens.properties.current_focal_length
    o = 1000.0 * cg_focus_config.focus_distance_main_lens
    if cg_focus_config.focus_reference == 'Aperture':
        o -= cg_main_lens.properties.H_scene
    m = f/(o-f)
    cg_main_lens.properties.working_f_number = (1 + m/cg_main_lens.properties.pupil_magnification) * cg_aperture.f_number

    return

def update_size(self, context):
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_modifiable = bpy.data.scenes[0].cg_modifiable
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if cg_aperture.size > cg_aperture.size_max:
        cg_aperture.size = cg_aperture.size_max
        return

    # Set curved blade aperture
    modified = False
    if cg_aperture.type == 'Curved' and 'cg.Diaphragm_Geo' in bpy.data.node_groups:
        bpy.data.node_groups['cg.Diaphragm_Geo'].nodes['Opening per cent'].outputs[0].default_value = 100.0 * cg_aperture.size / cg_main_lens.parameters.surfaces[cg_main_lens.properties.aperture_idx].height
        modified = True

    # Set straight blade aperture
    if cg_aperture.type == 'Straight' and 'cg.Opening' in bpy.data.objects:
        bpy.data.objects['cg.Opening'].scale[1] = cg_aperture.size / 1000.0
        bpy.data.objects['cg.Opening'].scale[2] = cg_aperture.size / 1000.0
        modified = True

    if modified:  
        lens_math.calc_pupil_radii(False)
        lens_math.calc_DoF()

    if cg_virt_props.aperture_update_coupled:
        cg_virt_props.aperture_update_coupled = False
        cg_aperture.f_number = cg_main_lens.properties.aperture_entrance_ratio * cg_main_lens.properties.current_focal_length / cg_aperture.size
    cg_virt_props.aperture_update_coupled = True

    # If aperture is used for SPC/FPC configuration, update config
    if cg_modifiable.aperture:
        MLA_position_type(self, context)
        
    return

def update_rotation(self, context):
    cg_aperture = bpy.data.scenes[0].cg_aperture
    if 'cg.Opening' in bpy.data.objects:
        bpy.data.objects['cg.Opening'].rotation_euler[0] = math.radians(cg_aperture.rotation)
    if 'cg.Blade' in bpy.data.objects:
        bpy.data.objects['cg.Blade'].rotation_euler[0] = math.radians(cg_aperture.rotation)

    return

# ------------------------------------------------------------------------
#   Parameters
# ------------------------------------------------------------------------

class aperture(bpy.types.PropertyGroup):
    type: bpy.props.EnumProperty(
        name = "",
        description = "Type of microlens array.",
        items = [ ('Curved', "Curved Blades", "Curved Blades"),
                ('Straight', "Straight Blades", "Straight Blades")
               ],
        update = update_type
    )

    blades: bpy.props.IntProperty(
        name = "",
        description = "Number of aperture blades.",
        default = 8,
        min = 3,
        max = 100,
        update = update_blades
    )

    f_number: bpy.props.FloatProperty(
        name = "",
        description = "f-number.",
        default = 4,
        min = 1,
        max = 256,
        update = update_f_number
    )

    f_number_min: bpy.props.FloatProperty(
        name = "",
        description = "f-number minimum for current main lens",
        default = 1,
        min = 0,
        max = 256
    )

    size: bpy.props.FloatProperty(
        name = "",
        description = "Aperture size in mm.",
        default = 1,
        min = 0.00001,
        max = 100000,
        update = update_size
    )

    size_max: bpy.props.FloatProperty(
        name = "",
        description = "Aperture size maximum",
        default = 1,
        min = 0,
        max = 1000000
    )

    rotation: bpy.props.FloatProperty(
        name = "",
        description = "Aperture rotation in degrees.",
        default = 0,
        min = -180.0,
        max = 180.0,
        update = update_rotation
    )
    