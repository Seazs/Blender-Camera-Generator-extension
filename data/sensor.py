# ------------------------------------------------------------------------
#   Sensor parameters
# ------------------------------------------------------------------------

import bpy
from dataclasses import dataclass
import math

from .. import lens_math

# ------------------------------------------------------------------------
#   Update functions
# ------------------------------------------------------------------------

def update_sensor(self, context):
    """_summary_

    Args:
        context (_type_): _description_
    """
    cg_sensor = bpy.data.scenes[0].cg_sensor

    # Rescale diffusor plane
    if 'cg.Diffusor_Plane' in bpy.data.objects:
        bpy.data.objects['cg.Diffusor_Plane'].scale[1] = cg_sensor.width * 0.001
        bpy.data.objects['cg.Diffusor_Plane'].scale[2] = cg_sensor.height * 0.001

    # Adjust render resolution assuming square pixels
    bpy.data.scenes[0].render.resolution_x = cg_sensor.resolution_x
    bpy.data.scenes[0].render.resolution_y = cg_sensor.resolution_y
    
    # Rescale orthographic camera
    if 'cg.Orthographic_Camera' in bpy.data.objects:
        bpy.data.cameras['cg.Orthographic_Camera'].ortho_scale = max(cg_sensor.width, cg_sensor.height) * 0.001
    
    # Rescale MLA to sensor size
    if 'cg.Two_Plane_Model' in bpy.data.objects:
        bpy.data.objects['cg.Two_Plane_Model'].scale[1] = cg_sensor.width / (1000.0 * bpy.data.objects['cg.Two_Plane_Model'].dimensions[1])
        bpy.data.objects['cg.Two_Plane_Model'].scale[2] = cg_sensor.height / (1000.0 * bpy.data.objects['cg.Two_Plane_Model'].dimensions[2])

        temp_object = bpy.context.active_object
        if temp_object != None:
            temp_object.select_set(False)
        bpy.data.objects['cg.Two_Plane_Model'].select_set(True)
        bpy.ops.object.transform_apply(location = False, scale = True, rotation = False)
        bpy.data.objects['cg.Two_Plane_Model'].select_set(False)
        if temp_object != None:
            temp_object.select_set(True)

    return

def update_exposure(self, context):
    cg_sensor = bpy.data.scenes[0].cg_sensor 
    bpy.data.scenes["Scene"].cycles.film_exposure = cg_sensor.exposure

def update_flip(self, context):
    cg_sensor = bpy.data.scenes[0].cg_sensor
    if 'cg.Orthographic_Camera' in bpy.data.objects:
        cam = bpy.data.objects['cg.Orthographic_Camera']

        match cg_sensor.flip:
            case 'Both':
                cam.scale[0] = 1
                cam.scale[1] = 1
            case 'Horizontal':
                cam.scale[0] = -1
                cam.scale[1] = 1
            case 'Vertical':
                cam.scale[0] = 1
                cam.scale[1] = -1
            case 'None':
                cam.scale[0] = -1
                cam.scale[1] = -1

def update_incident_angle_response(self, context):
    cg_sensor = bpy.data.scenes[0].cg_sensor
    if 'cg.Diffusor_Material' in bpy.data.materials:
        # Get material
        mat = bpy.data.materials['cg.Diffusor_Material']
        # Connect the correct refraction BSDF with the material output
        input = mat.node_tree.nodes['Material Output'].inputs['Surface']
        output = mat.node_tree.nodes['Refraction BSDF'].outputs[0]
        if cg_sensor.incident_angle_response == 'Biased':
            update_incident_angle_cdf(self, context)
            output = mat.node_tree.nodes['Refraction BSDF.001'].outputs[0]
        mat.node_tree.links.new(output, input)

def update_incident_angle_cdf(self, context):
    # Check if material available
    if not 'cg.Diffusor_Material' in bpy.data.materials:
        return

    # Get material
    mat = bpy.data.materials['cg.Diffusor_Material']

    angle_max_incident = update_max_incident_angle(self, context)

    # Get IOR
    IOR = min(1.6, 1 / math.sin(angle_max_incident))
    mat.node_tree.nodes["IOR"].outputs[0].default_value = IOR

    # Get incident response curve points
    points =  mat.node_tree.nodes["Incident Response Profile"].mapping.curves[0].points

    # Create equally distributed weights via interpolation
    weights = [points[0].location[1]]
    areas = [1 - math.cos(0.05 / 180 * math.pi)]
    for angle in range(1,901):
        angle /= 10
        p_last = points[0].location
        p_next = points[1].location
        i = 2
        while angle > p_next[0]:
            p_last = p_next
            p_next = points[i].location
            i += 1
        # Interpolate
        weight = p_last[1] + (angle - p_last[0]) * (p_next[1] - p_last[1])/(p_next[0] - p_last[0])
        weights.append(weight)
        areas.append(math.cos((angle-0.05) / 180 * math.pi) - math.cos((angle+0.05) / 180 * math.pi))

    # Calculate weight sum
    A = 0
    for a,w in zip(areas,weights):
        A += a*w

    # Calculate weights representing the CDF
    last_weight = 0
    cum_weights = []
    for a,w in zip(areas,weights):
        w_cum =  last_weight + (a*w)/A
        last_weight = w_cum
        cum_weights.append(w_cum)
        
    # Calculate inverse CDF for selected angles and set point to curve
    curve_refract =  mat.node_tree.nodes["Refract Curve CDF"].mapping.curves[0]

    while (len(curve_refract.points) > 2):
        curve_refract.points.remove(curve_refract.points[1])

    target_angles = []
    for angle in range(0,361):
        angle /= 4
        target_angle = 0
        for w in cum_weights:
            if w >= angle/90:
                break
            target_angle += 0.1
        target_angles.append(target_angle / 180 * math.pi)
        

    point_idx = 0
    for a, t in zip(range(0,361),target_angles): 
        a /= 4
        if IOR >= 1:
            new_angle_refract = math.atan2(IOR * math.sin(t), IOR * math.cos(t) - 1)
        if IOR < 1:
            new_angle_refract = math.pi + math.atan2(-IOR * math.sin(t), IOR * math.cos(t) - 1)
            
        if t < angle_max_incident:
            max_sample_angle = a
        
        if a < 90:
            
            if math.fabs(curve_refract.points[point_idx].location[1] - new_angle_refract) < 0.01:
                continue
            curve_refract.points.new(a / 180 * math.pi, new_angle_refract)
            curve_refract.points[point_idx+1].handle_type = 'VECTOR'
        else:
            point_idx += 1
            curve_refract.points[point_idx].location = (a / 180 * math.pi, new_angle_refract)
            curve_refract.points[point_idx].handle_type = 'VECTOR'
        
        point_idx += 1

    mat.node_tree.nodes["Refract Curve CDF"].inputs[0].default_value = 1.0

    mat.node_tree.nodes["max theta CDF"].inputs[1].default_value = max_sample_angle/180 * math.pi

def update_max_incident_angle(self, context):
    cg_mla = bpy.data.scenes[0].cg_mla

    # Calculate approximation for maximum incident angle
    success, angle_max_exit_ray = lens_math.calc_max_incident_angle()
    if not success:
        return math.pi/3
    
    angle_max_exit_ray *= math.pi/180

    if cg_mla.parameters.type != 'None':
        f_ml_min = min(min(min(cg_mla.parameters.f_1, cg_mla.parameters.f_2), cg_mla.parameters.f_3), cg_mla.parameters.f_4) 
        d_ml_max = cg_mla.parameters.ML_pitch / 1000
        angle_max_exit_ray = math.pi/2  - angle_max_exit_ray
        angle_max_mla_ray = math.atan2((2*math.tan(angle_max_exit_ray)*f_ml_min),(d_ml_max * math.tan(angle_max_exit_ray) + 2*f_ml_min))
        angle_max_incident = math.pi/2 - angle_max_mla_ray
    else:
        angle_max_incident = angle_max_exit_ray

    return angle_max_incident

def update_max_sample_angle(self, context):
    # Calculate new maximum incident angle
    angle_max_incident = update_max_incident_angle(self, context)

    # Check if material available
    if not 'cg.Diffusor_Material' in bpy.data.materials:
        return

    # Get material
    mat = bpy.data.materials['cg.Diffusor_Material']

    # Get IOR
    IOR = min(1.6, 1 / math.sin(angle_max_incident))
    mat.node_tree.nodes["IOR"].outputs[0].default_value = IOR

    if IOR > 1:
        angle_max_incident_cdf = math.atan2(IOR * math.sin(angle_max_incident), IOR * math.cos(angle_max_incident) - 1)
    if IOR < 1:
        angle_max_incident_cdf = math.pi + math.atan2(-IOR * math.sin(angle_max_incident), IOR * math.cos(angle_max_incident) - 1)

    # Compare angle_max_incident_cdf to set values in CDF curve and get corresponding sample angle
    curve_refract =  mat.node_tree.nodes["Refract Curve CDF"].mapping.curves[0]
    max_sample_angle = math.pi/2
    for p in curve_refract.points:
        if p.location[1] < angle_max_incident_cdf:
            max_sample_angle = p.location[0]
        else:
            break
    mat.node_tree.nodes["max theta CDF"].inputs[1].default_value = max_sample_angle

def update_sensor_size(self, context):
    cg_resources = bpy.data.scenes[0].cg_resources
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if cg_virt_props.update_sensor_lists:
        cg_resources.sensor_preset_list = 'custom'
        cg_resources.sensor_sizes_list = 'custom'

    update_sensor(self, context)

class sensor(bpy.types.PropertyGroup):

    width: bpy.props.FloatProperty(
        name = "",
        description = "Sensor Width in mm.",
        default = 36.0,
        min = 0.001,
        max = 10000.0,
        update = update_sensor_size
    )
    
    height: bpy.props.FloatProperty(
        name = "",
        description = "Sensor Height in mm.",
        default = 24.0,
        min = 0.001,
        max = 10000.0,
        update = update_sensor_size
    )

    resolution_x: bpy.props.IntProperty(
        name = "",
        description = "Sensor Resolution x.",
        default = 1800,
        min = 1,
        max = 100000,
        update = update_sensor
    )
    
    resolution_y: bpy.props.IntProperty(
        name = "",
        description = "Sensor Resolution y.",
        default = 1200,
        min = 1,
        max = 100000,
        update = update_sensor
    )

    exposure: bpy.props.FloatProperty(
        name = "",
        description = "Sensor Exposure",
        default = 1.0,
        min = 0.0,
        max = 10.0,
        update = update_exposure
    )

    flip: bpy.props.EnumProperty(
        name = "",
        description = "Sensor reading.",
        items = [ ('Both', "Both flipped", "The sensor pixels are read in reverse, presenting a natural image."),
                ('Horizontal', "Horizontal flip", "The sensor image is flipped horizontally."),
                ('Vertical', "Vertical flip", "The sensor image is flipped vertically."),
                ('None', "No flip", "Raw output without flips"),
               ],
        update = update_flip
    )

    incident_angle_response: bpy.props.EnumProperty(
        name = "",
        description = "Type of angular sampling.",
        items = [ ('Approximation', "Approximation", "The sensors incident angle response profile is approximated by a GGX microfacet refraction diffusor"),
                ('Biased', "Biased sampling", "A specific response profile can be set in the Incident Response Profile node in the Diffusor Material. After modifying that profile, please apply it via the button below this selector.")
               ],
        update = update_incident_angle_response
    )