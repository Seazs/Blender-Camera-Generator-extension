# ------------------------------------------------------------------------
#    MLA definition and properties
# ------------------------------------------------------------------------

import bpy
from dataclasses import dataclass
import math

from .focus_config import MLA_position_type, modifiable_components
from ..helper import set_visibility
from .. import lens_math

# ------------------------------------------------------------------------
#    Update functions
# ------------------------------------------------------------------------

def update_type(self, context):
    cg_mla = bpy.data.scenes[0].cg_mla

    # set MLA visibility
    hidden = (cg_mla.parameters.type == 'None')
    set_visibility('cg.MLA', hidden)

    if not hidden:
        # Set MLA material
        if cg_mla.parameters.type == 'Rect_single' or cg_mla.parameters.type == 'Rect_multi':
            if 'cg.Two_Plane_Model' in bpy.data.objects and 'cg.MLA_Rect_Material' in bpy.data.materials:
                bpy.data.objects['cg.Two_Plane_Model'].data.materials[0] = bpy.data.materials['cg.MLA_Rect_Material']
        else:
            if 'cg.Two_Plane_Model' in bpy.data.objects and 'cg.MLA_Hex_Material' in bpy.data.materials:
                bpy.data.objects['cg.Two_Plane_Model'].data.materials[0] = bpy.data.materials['cg.MLA_Hex_Material']
        update_f(self, context)

        # Apply scaling factors that might be based on previously done sensor setup
        temp_object = bpy.context.active_object
        if temp_object != None:
            temp_object.select_set(False)
        bpy.data.objects['cg.Two_Plane_Model'].select_set(True)
        bpy.ops.object.transform_apply(location = False, scale = True, rotation = False)
        bpy.data.objects['cg.Two_Plane_Model'].select_set(False)
        if temp_object != None:
            temp_object.select_set(True)
    else:
        # Reset fixed components
        modifiable_components(self, context)

    return

def update_rotation(self,context):
    cg_mla = bpy.data.scenes[0].cg_mla

    if 'cg.MLA_Hex_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Hex_Material'].node_tree.nodes['Rotation in radians'].outputs['Value'].default_value = cg_mla.parameters.rotation / 180 * math.pi
    if 'cg.MLA_Rect_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Rect_Material'].node_tree.nodes['Rotation in radians'].outputs['Value'].default_value = cg_mla.parameters.rotation / 180 * math.pi
    return

def update_thickness(self, context):
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_modifiable = bpy.data.scenes[0].cg_modifiable
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_virt_props = bpy.data.scenes[0].cg_virt_props
    
    if 'cg.Two_Plane_Model' in bpy.data.objects:
        for i in range(4,8):
            bpy.data.objects['cg.Two_Plane_Model'].data.vertices[i].co[0] = cg_mla.parameters.thickness / 1000 # mm to m
    cg_mla.properties.calcPrincipalPlanes(0, cg_mla.parameters.f_1 * (cg_mla.parameters.IOR - 1), 0, cg_mla.parameters.f_1, cg_mla.parameters.IOR, cg_mla.parameters.thickness)
    cg_virt_props.mla_H_update_coupled = False
    cg_focus_config.dist_MLA_H_sensor = cg_focus_config.dist_MLA_sensor / 1000.0 - cg_mla.properties.H_back

    # Calculate new DoF
    lens_math.calc_DoF()

    if cg_modifiable.mla:
        MLA_position_type(self, context)

    return

def update_IOR(self,context):
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_modifiable = bpy.data.scenes[0].cg_modifiable
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if 'cg.MLA_Hex_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Hex_Material'].node_tree.nodes['IOR'].outputs['Value'].default_value = cg_mla.parameters.IOR
    if 'cg.MLA_Rect_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Rect_Material'].node_tree.nodes['IOR'].outputs['Value'].default_value = cg_mla.parameters.IOR
    cg_mla.properties.calcPrincipalPlanes(0, cg_mla.parameters.f_1 * (cg_mla.parameters.IOR - 1), 0, cg_mla.parameters.f_1, cg_mla.parameters.IOR, cg_mla.parameters.thickness)
    cg_virt_props.mla_H_update_coupled = False
    cg_focus_config.dist_MLA_H_sensor = cg_focus_config.dist_MLA_sensor / 1000.0 - cg_mla.properties.H_back
    
    # Calculate new DoF
    lens_math.calc_DoF()

    if cg_modifiable.mla:
        MLA_position_type(self, context)

    return

def update_ML_diameter(self, context):
    cg_modifiable = bpy.data.scenes[0].cg_modifiable

    radius = bpy.data.scenes[0].cg_mla.parameters.ML_diameter / 2000000 # um to m and diameter to radius
    if 'cg.MLA_Hex_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Hex_Material'].node_tree.nodes['d_ML/2 in m'].outputs['Value'].default_value = radius
    if 'cg.MLA_Rect_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Rect_Material'].node_tree.nodes['d_ML/2 in m'].outputs['Value'].default_value = radius

    if cg_modifiable.mla:
        MLA_position_type(self, context)

    return

def update_ML_pitch(self, context):
    cg_modifiable = bpy.data.scenes[0].cg_modifiable

    pitch = bpy.data.scenes[0].cg_mla.parameters.ML_pitch / 1000 # mm to m
    if 'cg.MLA_Hex_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Hex_Material'].node_tree.nodes['Microlens Pitch in mm'].outputs['Value'].default_value = pitch
    if 'cg.MLA_Rect_Material' in bpy.data.materials:
        bpy.data.materials['cg.MLA_Rect_Material'].node_tree.nodes['Microlens Pitch in mm'].outputs['Value'].default_value = pitch
    # Calculate new DoF
    lens_math.calc_DoF()

    if cg_modifiable.mla:
        MLA_position_type(self, context)

    return

def update_f(self, context):

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_modifiable = bpy.data.scenes[0].cg_modifiable
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if 'cg.Two_Plane_Model' in bpy.data.objects:
        material = bpy.data.materials[bpy.data.objects['cg.Two_Plane_Model'].material_slots[0].name]
        if  material.name == 'cg.MLA_Hex_Material':
            material.node_tree.nodes['f_1 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_1
            if cg_mla.parameters.type == 'Hex_multi':
                material.node_tree.nodes['f_2 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_2
                material.node_tree.nodes['f_3 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_3
            else:
                material.node_tree.nodes['f_2 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_1
                material.node_tree.nodes['f_3 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_1
        else:
            material.node_tree.nodes['f_1 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_1
            if cg_mla.parameters.type == 'Rect_multi':
                material.node_tree.nodes['f_2 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_2
                material.node_tree.nodes['f_3 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_3
                material.node_tree.nodes['f_4 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_4
            else:
                material.node_tree.nodes['f_2 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_1
                material.node_tree.nodes['f_3 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_1
                material.node_tree.nodes['f_4 in mm'].outputs['Value'].default_value = cg_mla.parameters.f_1
    cg_mla.properties.calcPrincipalPlanes(0, cg_mla.parameters.f_1 * (cg_mla.parameters.IOR - 1), 0, cg_mla.parameters.f_1, cg_mla.parameters.IOR, cg_mla.parameters.thickness)
    cg_virt_props.mla_H_update_coupled = False
    cg_focus_config.dist_MLA_H_sensor = cg_focus_config.dist_MLA_sensor / 1000.0 - cg_mla.properties.H_back

    # Calculate new DoF
    lens_math.calc_DoF()

    if cg_modifiable.mla:
        MLA_position_type(self, context)

    return

def update_num_MLIs(self, context):

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_modifiable = bpy.data.scenes[0].cg_modifiable
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_sensor = bpy.data.scenes[0].cg_sensor

    if not cg_modifiable.num_mlis:
        return

    if not cg_mla.parameters.type == 'Manual':
        # Keep the SPC or Kepler/Galileo FPC constraints
        MLA_position_type(self, context)
    else:
        # Calculate ML pitch based on exit pupil, sensor and MLA position in case of a manual plenoptic camera config
        dist_main_MLA = cg_focus_config.dist_main_sensor - cg_mla.parameters.thickness - cg_focus_config.dist_MLA_sensor
        dist_exit_MLA = dist_main_MLA - cg_main_lens.properties.exit_pupil
        f_num = cg_aperture.f_number
        d_f = dist_exit_MLA/f_num
        sen = cg_sensor.width
        cg_mla.parameters.ML_pitch  = 1000.0 * (-0.5 * d_f + math.sqrt(d_f*sen/cg_mla.parameters.num_MLIs + 0.25 * d_f*d_f))
        cg_mla.parameters.ML_diameter = cg_mla.parameters.ML_pitch
        cg_mla.parameters.f_1 = 0.001 * cg_mla.parameters.ML_pitch * f_num

# ------------------------------------------------------------------------
#    Data classes containing the parameters and properties
# ------------------------------------------------------------------------

class parameters(bpy.types.PropertyGroup):
    type: bpy.props.EnumProperty(
        name = "",
        description = "Type of microlens array.",
        items = [ ('None', "None", "Deactivate MLA."),
                ('Rect_single', "Rect, single focus", "Rectangular lens grid with one lens type."),
                ('Rect_multi', "Rect, multi focus", "Rectangular lens grid with four lens types."),
                ('Hex_single', "Hex, single focus", "Hexagonal lens grid with one lens type."),
                ('Hex_multi', "Hex, multi focus", "Hexagonal lens grid with three lens types."),
               ],
        update = update_type
    )

    rotation: bpy.props.FloatProperty(
        name = "",
        description = "MLA rotation angle in degrees.",
        default = 0.0,
        min = -90.0,
        max = 90.0,
        update = update_rotation
    )

    thickness: bpy.props.FloatProperty(
        name = "",
        description = "MLA thickness in mm.",
        default = 0.05,
        min = 0.05,
        max = 999.0,
        update = update_thickness
    )

    IOR: bpy.props.FloatProperty(
        name = "",
        description = "MLA material IOR",
        default = 10.0,
        min = 0.0001,
        max = 9999.0,
        update = update_IOR
    )

    ML_diameter: bpy.props.FloatProperty(
        name = "",
        description = "Microlens diameter in µm.",
        default = 300.0,
        min = 0.01,
        max = 100000.0,
        update = update_ML_diameter
    )

    ML_pitch: bpy.props.FloatProperty(
        name = "",
        description = "Microlens center distance in µm.",
        default = 300.0,
        min = 0.01,
        max = 100000.0,
        update = update_ML_pitch
    )

    f_1: bpy.props.FloatProperty(
        name = "",
        description = "Focal length of first microlens type in mm",
        default = 1.5,
        min = 0.0001,
        max = 1000.0,
        update = update_f
    )

    f_2: bpy.props.FloatProperty(
        name = "",
        description = "Focal length of second microlens type in mm",
        default = 1.5,
        min = 0.0001,
        max = 1000.0,
        update = update_f
    )

    f_3: bpy.props.FloatProperty(
        name = "",
        description = "Focal length of third microlens type in mm",
        default = 1.5,
        min = 0.0001,
        max = 1000.0,
        update = update_f
    )

    f_4: bpy.props.FloatProperty(
        name = "",
        description = "Focal length of fourth microlens type in mm",
        default = 1.5,
        min = 0.0001,
        max = 1000.0,
        update = update_f
    )

    num_MLIs: bpy.props.FloatProperty(
        name = "",
        description = "Number of microlens images visible on the sensor",
        default = 100.0,
        min = 0.0001,
        max = 100000.0,
        update = update_num_MLIs
    )

class properties(bpy.types.PropertyGroup):
    # principal plane positions relative to front and back plane
    H_front: bpy.props.FloatProperty(name="H_front", default = 0)
    H_back: bpy.props.FloatProperty(name="H_back", default = 0)

    def calcPrincipalPlanes(self, type: int, radius_front: float, radius_back:float, focal_length: float, IOR: float, thickness: float):
        """Calculates the principal planes of a microlens

        Args:
            type (int): _description_
            radius_front (float): _description_
            radius_back (float): _description_
            focal_length (float): _description_
            IOR (float): _description_
            thickness (float): _description_
        """

        if radius_back != 0:
            self.H_front = - focal_length * (IOR - 1) * thickness / (radius_back * IOR)
        else: # flat surface - infinite radius
            self.H_front = 0

        if radius_front != 0:
            self.H_back = - focal_length * (IOR - 1) * thickness / (radius_front * IOR)
        else: # flat surface - infinite radius
            self.H_back = 0

class mla(bpy.types.PropertyGroup):
    parameters: bpy.props.PointerProperty(type=parameters)
    properties: bpy.props.PointerProperty(type=properties)

