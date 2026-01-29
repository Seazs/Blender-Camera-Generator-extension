# ------------------------------------------------------------------------
#   Calibration pattern configuration
# ------------------------------------------------------------------------

import bpy
from dataclasses import dataclass
import mathutils
from os.path import join

from . import resources


# ------------------------------------------------------------------------
#   Update functions
# ------------------------------------------------------------------------

def update_at_focus(self, context):
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_pattern = bpy.data.scenes[0].cg_pattern

    focus_distance = 100 * cg_focus_config.focus_distance_main_lens
    if cg_focus_config.focus_reference == 'PP':
        focus_distance += 0.1 * cg_main_lens.properties.H_scene

    if cg_pattern.at_focus:
        cg_pattern.cam_dist = focus_distance
    else:
        if cg_pattern.cam_dist_reference != 'PP':
            cg_pattern.cam_dist = focus_distance
        else:
            cg_pattern.cam_dist = focus_distance - 0.1 * cg_main_lens.properties.H_scene

def update_cam_dist(self, context):
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_pattern = bpy.data.scenes[0].cg_pattern
    if 'cg.Calibration_Pattern' in bpy.data.objects:
        offset = 0
        if not cg_pattern.at_focus and cg_pattern.cam_dist_reference == 'PP':
            offset = 0.001 * cg_main_lens.properties.H_scene
        translation = mathutils.Vector((cg_pattern.cam_dist / 100 + offset, 0.0, 0.0))
        translation.rotate(bpy.data.objects['cg.Calibration_Pattern'].rotation_euler) 
        bpy.data.objects['cg.Calibration_Pattern'].location = translation

def update_type(self, context):
    cg_pattern = bpy.data.scenes[0].cg_pattern

    if 'cg.Calibration_Pattern_Material' in bpy.data.materials:
        pattern_material: bpy.types.Material = bpy.data.materials['cg.Calibration_Pattern_Material']
        tree = pattern_material.node_tree
        input = tree.nodes['Emission'].inputs['Color']
        output = tree.nodes['Emission'].outputs[0]
        transmission_input = tree.nodes['Transparent'].inputs['Color']
        transmission_output = tree.nodes['Transparent'].outputs[0]
        current_output = tree.nodes['Checkerboard'].outputs[0]
        match cg_pattern.type:
            case 'Checkerboard':
                current_output = tree.nodes['Checkerboard'].outputs[0]
            case 'Siemens Star':
                current_output = tree.nodes['Siemens Star'].outputs[0]
            case 'Lines':
                current_output = tree.nodes['Lines'].outputs[0]
            case 'Dots':
                current_output = tree.nodes['Dot Pattern'].outputs[0]
            case 'White':
                tree.links.remove(tree.nodes['Emission'].inputs[0].links[0])
                return
            case 'Position':
                current_output = tree.nodes['Position+Normalization Channel'].outputs[0]
                tree.links.new(current_output, transmission_input)
                if cg_pattern.positional_type == 'Transmission':
                    output = transmission_output
            case 'Image':
                current_output = tree.nodes['Image'].outputs[0]
        
        tree.links.new(current_output, input)
        tree.links.new(output, tree.nodes['Material Output'].inputs['Surface'])
        update_parameters(self, context)

def update_width(self, context):
    """_summary_

    Args:
        context (_type_): _description_
    """
    cg_pattern = bpy.data.scenes[0].cg_pattern

    if 'cg.Calibration_Pattern' in bpy.data.objects:
        pattern_object = bpy.data.objects['cg.Calibration_Pattern']
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True, properties=False)
        pattern_object.scale[1] = cg_pattern.width / (100 * pattern_object.dimensions[1])
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True, properties=False)

        if cg_pattern.type == 'Image':
            if 'cg.Calibration_Pattern_Material' in bpy.data.materials:
                pattern_material: bpy.types.Material = bpy.data.materials['cg.Calibration_Pattern_Material']
                tree = pattern_material.node_tree
                image = tree.nodes['Image'].node_tree.nodes['Image Texture'].image
                if image:
                    cg_pattern.height = cg_pattern.width * image.size[1]/image.size[0]
                    pattern_object.scale[2] = cg_pattern.height / (100 * pattern_object.dimensions[2])

        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True, properties=False)

def update_height(self, context):
    """_summary_

    Args:
        context (_type_): _description_
    """
    cg_pattern = bpy.data.scenes[0].cg_pattern

    if ('cg.Calibration_Pattern' in bpy.data.objects)  and (cg_pattern.type != 'Image'):
        pattern_object = bpy.data.objects['cg.Calibration_Pattern']
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True, properties=False)
        pattern_object.scale[2] = cg_pattern.height / (100 * pattern_object.dimensions[2])
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True, properties=False)

def update_parameters(self, context):
    cg_pattern = bpy.data.scenes[0].cg_pattern

    if 'cg.Calibration_Pattern_Material' in bpy.data.materials:
        pattern_material: bpy.types.Material = bpy.data.materials['cg.Calibration_Pattern_Material']
        tree = pattern_material.node_tree

        update_width(self, context)
        update_height(self, context)
        
        match cg_pattern.type:
            case 'Checkerboard':
                tree.nodes['Checkerboard'].inputs[0].default_value = cg_pattern.checker_size
            case 'Siemens Star':
                tree.nodes['Siemens Star'].inputs[3].default_value = cg_pattern.star_numstripes
            case 'Lines':
                tree.nodes['Lines'].inputs[1].default_value = cg_pattern.lines_angle
                # Calculate line thickness on target to achieve the desired lpmm value on the sensor
                if 'cg.Calibration_Pattern' in bpy.data.objects:
                    #pattern_to_principal_dist = cg_pattern.cam_dist * 10 - data.main_lens.properties.H_scene
                    #f = data.main_lens.properties.current_focal_length
                    #line_width_on_sensor = 1/cg_pattern.lines_lpmm
                    #tree.nodes['Lines'].inputs[0].default_value = 0.5 * line_width_on_sensor * (pattern_to_principal_dist - f)/f
                    tree.nodes['Lines'].inputs[0].default_value = 1/cg_pattern.lines_lpmm   
            case 'Dots':
                tree.nodes['Dot Pattern'].inputs[0].default_value = cg_pattern.dots_size
                tree.nodes['Dot Pattern'].inputs[1].default_value = cg_pattern.dots_dist
                if cg_pattern.dots_color :
                    bpy.data.node_groups["Dot Pattern"].nodes["Invert"].operation = 'MULTIPLY'
                else:
                    bpy.data.node_groups["Dot Pattern"].nodes["Invert"].operation = 'SUBTRACT'
            case 'Position':
                tree.nodes['Position+Normalization Channel'].inputs[0].default_value = cg_pattern.positional_scale_xy
                tree.nodes['Position+Normalization Channel'].inputs[1].default_value = cg_pattern.positional_scale_norm
                output = tree.nodes['Emission'].outputs[0]
                transmission_output = tree.nodes['Transparent'].outputs[0]
                if cg_pattern.positional_type == 'Transmission':
                    output = transmission_output
                tree.links.new(output, tree.nodes['Material Output'].inputs['Surface'])   

def get_pattern_images(self, context):
    return resources.pattern_image_list

def load_pattern_image(self, context):
    """_summary_

    Args:
        context (_type_): _description_
    """
    cg_pattern = bpy.data.scenes[0].cg_pattern
    if len(resources.pattern_image_list) > 0:
        material = bpy.data.materials.get("cg.Calibration_Pattern_Material")
        if material:
            image_node = material.node_tree.nodes['Image'].node_tree.nodes['Image Texture']
            image = bpy.data.images.load(join(resources.pattern_directory, cg_pattern.image_list))
            image_node.image = image
            
            if 'cg.Calibration_Pattern' in bpy.data.objects:
                pattern_object = bpy.data.objects['cg.Calibration_Pattern']
                pattern_object.scale[2] = pattern_object.scale[1] * image.size[1]/image.size[0]


# ------------------------------------------------------------------------
#    Calibration pattern parameters
# ------------------------------------------------------------------------
class pattern(bpy.types.PropertyGroup):

    at_focus: bpy.props.BoolProperty(
        name = "",
        description = "If enabled, the pattern will automatically be placed at the camera's focus distance",
        default = True,
        update = update_at_focus
    )

    cam_dist: bpy.props.FloatProperty(
        name = "",
        description = "Distance between camera and calibration pattern in cm",
        default = 100,
        min = -100000000.0,
        max = 100000000.0,
        update = update_cam_dist
    )

    cam_dist_reference: bpy.props.EnumProperty(
        name = "",
        description = "Reference plane for pattern distance.",
        items = [ ('Aperture', "Main Lens Aperture", "Distances are measured from aperture plane."),
                ('PP', "Principal Plane", "Distances are measured from scene-side principal plane."),
               ],
        update = update_cam_dist
    )

    type: bpy.props.EnumProperty(
        name = "",
        description = "Type of calibration pattern.",
        items = [ ('Checkerboard', "Checkerboard", "Plain checkerboard pattern."),
                ('Siemens Star', "Siemens Star", "A single Siemens star pattern."),
                ('Lines', "Lines", "Line pattern for MTF measurements."),
                ('Dots', "Dots", "White dots on black background for visual aberration checks."),
                ('White', "White", "Pure white pattern for vignetting image rendering."),
                ('Position', "Position", "Positional Emitter with normalization channel."),
                ('Image', "Image", "User selected image is used as texture.")
               ],
        update = update_type
    )

    width: bpy.props.FloatProperty(
        name = "",
        description = "Width of pattern in cm.",
        default = 100,
        min = 0.001,
        max = 1000000.0,
        update = update_width
    )

    height: bpy.props.FloatProperty(
        name = "",
        description = "Height of pattern in cm.",
        default = 100,
        min = 0.001,
        max = 1000000.0,
        update = update_height
    )

    image_list: bpy.props.EnumProperty(
        name = "",
        description = "Choose a pattern texture.",
        items = get_pattern_images,
        update = load_pattern_image
    )

    checker_size: bpy.props.FloatProperty(
        name = "",
        description = "Size of checkerboard square edge in mm.",
        default = 100,
        min = 0.1,
        max = 1000.0,
        update = update_parameters
    )

    star_numstripes: bpy.props.FloatProperty(
        name = "",
        description = "Number of Siemens star stripes.",
        default = 20,
        min = 2,
        max = 1000,
        update = update_parameters
    )

    lines_lpmm: bpy.props.FloatProperty(
        name = "",
        description = "Number of lines per mm.",
        default = 50.0,
        min = 0.1,
        max = 1000.0,
        update = update_parameters
    )

    lines_angle: bpy.props.FloatProperty(
        name = "",
        description = "Angle of lines in degree.",
        default = 0.0,
        min = -360.0,
        max = 360.0,
        update = update_parameters
    )

    dots_dist: bpy.props.FloatProperty(
        name = "",
        description = "Distance between dot centers in mm.",
        default = 8.0,
        min = 0.1,
        max = 1000.0,
        update = update_parameters
    )

    dots_size: bpy.props.FloatProperty(
        name = "",
        description = "Size of dots in mm.",
        default = 1.5,
        min = 0.01,
        max = 1000.0,
        update = update_parameters
    )

    dots_color: bpy.props.BoolProperty(
        name = "",
        description = "Invert Color.",
        default = False,
        update = update_parameters
    )

    positional_scale_xy: bpy.props.FloatProperty(
        name = "",
        description = "Scaling for xy (default 1 = output in m)",
        default = 1,
        min = -9999999999,
        max = 9999999999,
        update = update_parameters
    )

    positional_scale_norm: bpy.props.FloatProperty(
        name = "",
        description = "Scaling for normalization channel",
        default = 1,
        min = -9999999999,
        max = 9999999999,
        update = update_parameters
    )

    positional_type: bpy.props.EnumProperty(
        name = "",
        description = "Type of positional pattern.",
        items = [ ('Emitter', "Emitter", "Board is used emitting positional information - useful for capturing this data within a scene."),
                ('Transmission', "Transmission", "Transparent board is used for positional information - useful within a camera without previous knowledge about which rays are blocked by the main lens.")
               ],
        update = update_parameters
    )