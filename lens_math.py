# ------------------------------------------------------------------------
#    This file contains functions to process the raw lens data, e.g.
#    to calculate a thick lens approximation and further parameters
# ------------------------------------------------------------------------

import bpy
import csv
import math
import numpy as np
from os import path
from pathlib import Path

from .data.common_types import ray as Ray
from .data.lens_surface import lens_surface
from .data import resources
from . import camgen_io
from . import ray_tracing as rt

# Check if matplotlib is available for lens analysis operations (this is an additional dependency not installed in blender's bundled python)
matplotlib_available = True
try:
    import matplotlib.pyplot as plt
except ModuleNotFoundError as e:
    matplotlib_available = False

# ------------------------------------------------------------------------
#    General lens data processing coordination
# ------------------------------------------------------------------------

def process_lens_data() -> bool:
    """Coordinate further processing of the raw lens data, e.g. surface position calculation

    Returns:
        bool: True, if all calculation were successful
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # Check if material is available in glass material data base
    cg_main_lens.properties.glass_materials_known = find_material_names()

    # Calculate maximum lens height since this value determines the housing size
    for surface in cg_main_lens.parameters.surfaces:
        cg_main_lens.properties.max_lens_height = max(cg_main_lens.properties.max_lens_height, surface.height)

    # Calculate proxy geometries for aspheric lens surfaces
    for surface in cg_main_lens.parameters.surfaces:
        if surface.type == 2:
            calc_aspheric_proxy(1000, surface)

    # Calculate sagitta for every curved surface
    for surface in cg_main_lens.parameters.surfaces:
        if surface.type == 1:
            sagitta = abs(surface.radius) - math.sqrt(surface.radius*surface.radius - surface.height*surface.height/4)
            if surface.radius < 0:
                surface.sagitta = -sagitta
            else:
                surface.sagitta = sagitta
        elif surface.type == 2:
            sagitta = 0
            if surface.radius != 0:
                sagitta = abs(surface.radius) - math.sqrt(surface.radius*surface.radius - surface.height*surface.height/4)

            sagitta += abs(surface.proxy_center_scene - surface.proxy_center_cam)
            if surface.radius < 0:
                surface.sagitta = -sagitta
            else:
                surface.sagitta = sagitta
    
    # Calculate the IOR ratios
    if not calc_IOR_ratios():
        print('Unable to calculate IOR ratios.')
        return False

    # Calculate parameters for lens group movement if available
    if cg_main_lens.properties.is_dynamic_focus:
        for case_idx in range(0,cg_main_lens.properties.focus_max_alpha):
            alphas = []
            focus_distances_inv = []
            for step in range(0,11):
                if not calc_lens_positions(case_idx + step/10):
                    break

                # calculate principal plane positions used for quick refocusing via thin lens equation
                if not calc_principal_planes():
                    break

                focus_distance = cg_main_lens.calculateFocusDistance(True, cg_main_lens.properties.dist_main_lens_to_sensor)
                if case_idx == 0 and step == 0:
                    focus_distances_inv.append(0)
                else:
                    focus_distances_inv.append(1/focus_distance)
                alphas.append(step/10)
            
            coeffs_alpha= np.array(alphas)
            measurements = np.array(focus_distances_inv)

            poly = np.polyfit(coeffs_alpha, measurements, 4)

            new_poly = cg_main_lens.properties.focus_poly.add()
            for p in poly:
                new_poly_val = new_poly.items.add()
                new_poly_val.value = p

            new_f = cg_main_lens.properties.focus_distances.add()
            new_f = focus_distance

    # Calculate parameters for lens group movement if available
    if cg_main_lens.properties.is_zoom:
        for case_idx in range(0,cg_main_lens.properties.zoom_max_amount):
            zoom_amounts = []
            focal_distances = []
            for step in range(0,11):
                if not calc_lens_positions(case_idx + step/10):
                    break

                # calculate principal plane positions used for quick refocusing via thin lens equation
                if not calc_principal_planes():
                    break

                focal_distances.append(cg_main_lens.properties.current_focal_length)
                zoom_amounts.append(step/10)
            
            coeffs_zoom_amounts= np.array(zoom_amounts)
            measurements = np.array(focal_distances)

            poly = np.polyfit(measurements, coeffs_zoom_amounts, 4)

            new_poly = cg_main_lens.properties.zoom_poly.add()
            for p in poly:
                new_poly_val = new_poly.items.add()
                new_poly_val.value = p

    # Calculate surface positions
    if not calc_lens_positions(0):
        print('Unable to calculate lens positions.')
        return False

    # Calculate principal plane positions used for quick refocusing via thin lens equation
    if not calc_principal_planes():
        print('Unable to calculate principal planes.')
        return False

    # Calculate ratio between aperture size and entrance pupil size
    if not calc_pupils():
        print('Unable to calculate pupils.')
        return False

    return True


# ------------------------------------------------------------------------
#    Specific calculation functions for surface positions, IOR ratios etc.
# ------------------------------------------------------------------------

def calc_aspheric_Z(height_squared: float, surface: lens_surface):
    """calculates the z value of the aspheric lens

    Args:
        height_squared (float): distance to optical axis in mm
        surface (data.lens_surface): lens element surface

    Returns:
        _type_: z value at specified distance
    """
    height_pow = height_squared
    if not surface.a2:
        height_pow *= height_squared

    # Conic part
    result = 0
    if surface.radius != 0:
        result = height_squared / (surface.radius * (1 + math.sqrt(1 - (1 + surface.conic_constant) * height_squared / surface.radius_squared)))
    # Polynomial part
    for coeff in surface.coefficients:
        result += coeff.value * height_pow
        height_pow *= height_squared
    return result

def calc_aspheric_proxy(num_samples: int, surface: lens_surface):
    """calculates the proxy geometry for an aspheric surface

    Args:
        num_samples (int): number of sampling points to check spheric proxy for overlap with aspheric surface
        surface (data.lens_surface): lens element surface
    """

    step = 0.6 * surface.height / num_samples
    current_height = 0 # Start at optical axis

    max_offset = 0.001
    min_offset = -0.001

    is_convex = (surface.radius > 0.0)
    is_concave = (surface.radius < 0.0)
    for i in range(0,num_samples):
        # Calculate z position of sphere point
        sphere_z = 0
        if is_convex :
            sphere_z += math.sqrt(surface.radius_squared - current_height * current_height)
        elif is_concave:
            sphere_z -= math.sqrt(surface.radius_squared - current_height * current_height)
        # Calculate distance between asphere and sphere points
        offset = (surface.radius - calc_aspheric_Z(current_height * current_height, surface)) - sphere_z

        max_offset = max(max_offset, offset)
        min_offset = min(min_offset, offset)

        # Increase test height
        current_height += step

    offset = 0 
    if is_convex:
        offset = math.sqrt(surface.radius_squared - 0.25 * surface.height_squared)
    if is_concave:
        offset = -math.sqrt(surface.radius_squared - 0.25 * surface.height_squared)

    # Set proxy data
    surface.proxy_center_cam = min_offset
    surface.proxy_center_scene = max_offset
    surface.proxy_z_min = surface.proxy_center_cam + offset
    surface.proxy_z_mid = surface.proxy_z_min + abs(min_offset)
    surface.proxy_z_max = surface.proxy_center_scene + offset

def calc_lens_positions(movement_amount: float) -> bool:
    """Calculate (sphere center) positions for all surfaces assuming the definition begins on the scene side of the main lens

    Args:
        movement_amount (float): Parameter to interpolate between patent cases. For n cases, this parameter should be in [0,n-1]

    Returns:
        bool: True if calculation was successful 
    """
        
    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    if cg_main_lens.properties.aperture_idx == -1:
        aperture_idx = len(cg_main_lens.parameters.surfaces)-1
    else:
        aperture_idx = cg_main_lens.properties.aperture_idx

    for surface_idx in range(aperture_idx-1, -1, -1):

        num_vals = len(cg_main_lens.parameters.surfaces[surface_idx].thickness)
        if num_vals > 1:
            lower = int(movement_amount)
            interp = movement_amount - lower
            if lower < num_vals-1:
                thickness = (1-interp) * cg_main_lens.parameters.surfaces[surface_idx].thickness[lower].value + interp * cg_main_lens.parameters.surfaces[surface_idx].thickness[lower+1].value
            else:
                thickness = cg_main_lens.parameters.surfaces[surface_idx].thickness[num_vals-1].value
        else:
            thickness = cg_main_lens.parameters.surfaces[surface_idx].thickness[0].value

        cg_main_lens.parameters.surfaces[surface_idx].current_thickness = thickness
        cg_main_lens.parameters.surfaces[surface_idx].position = cg_main_lens.parameters.surfaces[surface_idx+1].position + thickness

    cg_main_lens.properties.dist_main_lens_to_sensor = 0  
    for surface_idx in range(aperture_idx+1, len(cg_main_lens.parameters.surfaces)):

        num_vals = len(cg_main_lens.parameters.surfaces[surface_idx-1].thickness)
        if num_vals > 1:
            lower = int(movement_amount)
            interp = movement_amount - lower
            if lower < num_vals-1:
                thickness = (1-interp) * cg_main_lens.parameters.surfaces[surface_idx-1].thickness[lower].value + interp * cg_main_lens.parameters.surfaces[surface_idx-1].thickness[lower+1].value
            else:
                thickness = cg_main_lens.parameters.surfaces[surface_idx-1].thickness[num_vals-1].value
        else:
            thickness = cg_main_lens.parameters.surfaces[surface_idx-1].thickness[0].value

        cg_main_lens.parameters.surfaces[surface_idx-1].current_thickness = thickness
        cg_main_lens.parameters.surfaces[surface_idx].position = cg_main_lens.parameters.surfaces[surface_idx-1].position - thickness
        cg_main_lens.properties.dist_main_lens_to_sensor += thickness
    
    for surface in cg_main_lens.parameters.surfaces:
        if (surface.type == 1) or (surface.type == 2):
            surface.position -= surface.radius
        if surface.type == 5:
            surface.position -= surface.radius + surface.radius_y

    # Calculate last thickness value (distance last lens to sensor)
    surface_idx = len(cg_main_lens.parameters.surfaces) - 1
    num_vals = len(cg_main_lens.parameters.surfaces[surface_idx].thickness)
    if num_vals > 1:
        lower = int(movement_amount)
        interp = movement_amount - lower
        if lower < num_vals-1:
            thickness = (1-interp) * cg_main_lens.parameters.surfaces[surface_idx].thickness[lower].value + interp * cg_main_lens.parameters.surfaces[surface_idx].thickness[lower+1].value
        else:
            thickness = cg_main_lens.parameters.surfaces[surface_idx].thickness[num_vals-1].value
    else:
        thickness = cg_main_lens.parameters.surfaces[surface_idx].thickness[0].value
    cg_main_lens.parameters.surfaces[surface_idx].current_thickness = thickness
    cg_main_lens.properties.dist_main_lens_to_sensor += thickness

    # Calculate first/last vertex distance to aperture
    cg_main_lens.properties.dist_first_vertex = cg_main_lens.parameters.surfaces[0].position+cg_main_lens.parameters.surfaces[0].radius
    if cg_main_lens.parameters.surfaces[0].radius < 0:
        cg_main_lens.properties.dist_first_vertex += cg_main_lens.parameters.surfaces[0].sagitta
    cg_main_lens.properties.dist_last_vertex = cg_main_lens.parameters.surfaces[-1].position+cg_main_lens.parameters.surfaces[-1].radius
    if cg_main_lens.parameters.surfaces[-1].radius < 0:
        cg_main_lens.properties.dist_last_vertex += cg_main_lens.parameters.surfaces[-1].sagitta

    return True

def calc_IOR_ratios() -> bool:
    """Calculate IOR ratios of neighboring surfaces

    Returns:
        bool: True if calculation was successful
    """
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
            
    for surface_idx in range(0,len(cg_main_lens.parameters.surfaces)):
        if surface_idx == 0:
            cg_main_lens.parameters.surfaces[surface_idx].ior_ratio = 1/cg_main_lens.parameters.surfaces[surface_idx].ior
        else:
            cg_main_lens.parameters.surfaces[surface_idx].ior_ratio = cg_main_lens.parameters.surfaces[surface_idx-1].ior/cg_main_lens.parameters.surfaces[surface_idx].ior
    
    return True

def calc_principal_planes(respect_visibility: bool = False) -> bool:
    """Calculates the principal plane positions

    Args:
        respect_visibility (bool): If True, skip surfaces whose Blender objects are hidden from render

    Returns:
        bool: True if calculation was successful
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # Find the first visible surface for starting the trace
    first_surface = None
    for surface in cg_main_lens.parameters.surfaces:
        if not respect_visibility or rt.is_surface_visible(surface):
            first_surface = surface
            break
    
    if first_surface is None:
        return False

    # Trace ray parallel to optical axis from scene into camera
    maximum_extend = first_surface.position + abs(first_surface.radius)
    input_ray = Ray([maximum_extend + 10, 0.001],[-1,0])
    success, output_ray = rt.trace_ray_through_main_lens(input_ray, False, respect_visibility=respect_visibility)

    if not success:
        return False

    # Calculate intersection of input and output ray for H_cam
    cg_main_lens.properties.H_cam = -(output_ray.p[0] + output_ray.v[0] * (input_ray.p[1]-output_ray.p[1]) / output_ray.v[1])

    # Re-calculate focal length
    cg_main_lens.properties.current_focal_length = abs(output_ray.p[0] - output_ray.v[0] * output_ray.p[1] / output_ray.v[1] + cg_main_lens.properties.H_cam)

    # Find the last visible surface for starting the reverse trace
    last_surface = None
    for surface in reversed(cg_main_lens.parameters.surfaces):
        if not respect_visibility or rt.is_surface_visible(surface):
            last_surface = surface
            break
    
    if last_surface is None:
        return False

    # Trace ray parallel to optical axis from camera into scene
    maximum_extend = last_surface.position - abs(last_surface.radius)
    input_ray = Ray([maximum_extend - 10, 0.001],[1,0])
    success, output_ray = rt.trace_ray_through_main_lens(input_ray, False, respect_visibility=respect_visibility)

    if not success:
        return False

    # Calculate intersection of input and output ray for H_scene
    cg_main_lens.properties.H_scene = (output_ray.p[0] + output_ray.v[0] * (input_ray.p[1]-output_ray.p[1]) / output_ray.v[1])
  
    return True

def calc_pupils(respect_visibility: bool = False) -> bool:
    """Calculates the entrance and exit pupil of the main lens

    Args:
        respect_visibility (bool): If True, skip surfaces whose Blender objects are hidden from render

    Returns:
        bool: True if calculation was successful
    """
    result = True
    result = result and calc_pupil_locations(respect_visibility)
    result = result and calc_pupil_radii(True, respect_visibility)
    return result

def calc_pupil_locations(respect_visibility: bool = False) -> bool:
    """Trace ray from aperture center into scene to find entrance pupil location and into camera to find exit pupil location

    Args:
        respect_visibility (bool): If True, skip surfaces whose Blender objects are hidden from render

    Returns:
        bool: True if calculation was successful
    """
        
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
            
    current_angle = 1/180*math.pi
    success_entr = False
    success_ex = False
    for i in range(0,10):
        current_angle = current_angle / 2
        input_ray_entr = Ray([0,0], [math.cos(current_angle), math.sin(current_angle)])
        success_entr, output_ray_entr = rt.trace_ray_through_main_lens(input_ray_entr, False, cg_main_lens.properties.aperture_idx - 1, respect_visibility=respect_visibility)

        if success_entr:
            cg_main_lens.properties.entrance_pupil = output_ray_entr.p[0] - output_ray_entr.p[1] * output_ray_entr.v[0] / output_ray_entr.v[1]
            
        input_ray_ex = Ray([0,0], [-math.cos(current_angle), math.sin(current_angle)])
        success_ex, output_ray_ex = rt.trace_ray_through_main_lens(input_ray_ex, False, cg_main_lens.properties.aperture_idx + 1, respect_visibility=respect_visibility)

        if success_ex:
            cg_main_lens.properties.exit_pupil = -(output_ray_ex.p[0] - output_ray_ex.p[1] * output_ray_ex.v[0] / output_ray_ex.v[1])

        if (success_entr) and (success_ex):

            # Calculate paraxial pupil magnification factor based on output ray angles
            cg_main_lens.properties.pupil_magnification_paraxial = (output_ray_entr.v[1]/output_ray_entr.v[0]) / (output_ray_ex.v[1]/output_ray_ex.v[0])
            break

    if (not success_entr) or (not success_ex):
        return False
    return True
          
def calc_pupil_radii(init: bool, respect_visibility: bool = False) -> bool:
    """Trace rays parallel to optical axis from scene into camera to calculate pupil sizes, i.e. find the marginal rays

    Args:
        init (bool): If True, calculate additional parameters like aperture ratio
        respect_visibility (bool): If True, skip surfaces whose Blender objects are hidden from render

    Returns:
        bool: True if calculation was successful
    """
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # Find the first visible surface for starting position
    first_surface = None
    for surface in cg_main_lens.parameters.surfaces:
        if not respect_visibility or rt.is_surface_visible(surface):
            first_surface = surface
            break
    
    if first_surface is None:
        return False

    start_x = first_surface.position + abs(first_surface.radius) + 100
    current_y = 0
    y_step = first_surface.height / 2
    direction = [-1,0]

    success = True
    
    last_valid = Ray([0,0], [0,0])
    while y_step > 0.005:
        
        input_ray = Ray([start_x,current_y], direction)
        success, output_ray = rt.trace_ray_through_main_lens(input_ray, not init, respect_visibility=respect_visibility)

        if not success:
            current_y -= y_step
        else:
            last_valid = output_ray

        y_step /= 2
        current_y += y_step

    current_y -= y_step

    if last_valid.v[0] == 0:
        return False
    
    entrance_pupil_radius = abs(current_y)
    cg_main_lens.properties.entrance_pupil_radius = entrance_pupil_radius

    if init:
        aperture_radius = cg_main_lens.parameters.surfaces[cg_main_lens.properties.aperture_idx].height / 2
        cg_main_lens.properties.aperture_entrance_ratio = aperture_radius / entrance_pupil_radius
        cg_aperture.f_number_min = cg_main_lens.properties.aperture_entrance_ratio * cg_main_lens.properties.current_focal_length / (2*aperture_radius)
        cg_aperture.size_max = 2 * aperture_radius

    exit_pupil_radius = abs(last_valid.p[1] + (-cg_main_lens.properties.exit_pupil - last_valid.p[0]) * last_valid.v[1] / last_valid.v[0])
    cg_main_lens.properties.exit_pupil_radius = exit_pupil_radius

    if init:
        cg_main_lens.properties.pupil_magnification = exit_pupil_radius / cg_main_lens.properties.entrance_pupil_radius
    
    return True

def calc_DoF() -> bool:

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_cam_props = bpy.data.scenes[0].cg_cam_props
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_sensor = bpy.data.scenes[0].cg_sensor
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if not cg_virt_props.update_dof:
        return False

    # Current focus distance measured from the scene-side principal plane
    F = cg_focus_config.focus_distance_main_lens * 1000
    if cg_focus_config.focus_reference == 'PP':
        F += cg_main_lens.properties.H_scene

    # TODO: Check if F > hyperfocal distance

    cg_cam_props.DoF_min.clear()
    DoF_min = cg_cam_props.DoF_min.add()
    DoF_min.value = F
    cg_cam_props.DoF_max.clear()
    DoF_max = cg_cam_props.DoF_max.add()
    DoF_max.value = F   

    # Max circle of confusion for point image to be considered sharp - TODO: make configurable
    diag_px = math.sqrt(2)*cg_sensor.width / cg_sensor.resolution_x
    CoC = diag_px#math.sqrt(cg_focus_config.sensor_width*cg_focus_config.sensor_width + cg_focus_config.sensor_height*cg_focus_config.sensor_height) / 1500

    # Get sensor position
    sensor_pos = -cg_focus_config.dist_main_sensor

    if cg_mla.parameters.type == 'None': # Standard camera - no MLA

        f_M = cg_main_lens.properties.current_focal_length
        Hcam = cg_main_lens.properties.H_cam
        X = cg_main_lens.properties.exit_pupil
        dXsensor = cg_focus_config.dist_main_sensor - X
        diamX = cg_main_lens.properties.exit_pupil_radius * 2
        s_px = CoC #cg_focus_config.sensor_width / cg_focus_config.sensor_resolution_x

        # Calculate b_M+- for main lens
        b_M = dXsensor
        b_M_pos = b_M * diamX / (s_px + diamX)
        b_M_neg = b_M * diamX / (diamX - s_px)

        # Calculate virtual DoF
        b_pos = X + b_M_pos - Hcam
        b_neg = X + b_M_neg - Hcam

        # Transfer to scene via thin lens equation
        DoF_max.value = 1/(1/f_M - 1/b_pos)
        DoF_min.value = 1/(1/f_M - 1/b_neg)
        return
    
        # TODO: Find suitable DoF formula for initial estimation to increase convergence speed

        # Trace rays to find blur spot sizes for different distances
        # Find DoF_min
        current_distance = F
        DoF_min.value  = current_distance
        for i in range(0,10):
            blur_spot_size = -1
            for ray_idx in range(1, 11):
                dir = [entrance_pupil-current_distance, ray_idx / 10 * entrance_pupil_radius]
                norm = math.sqrt(dir[0]*dir[0] + dir[1]*dir[1])
                input_ray = Ray([current_distance,0], [dir[0]/norm,dir[1]/norm])

                success, output_ray = rt.trace_ray_through_main_lens(input_ray)

                if success:
                    blur_spot_size = max(blur_spot_size, abs(output_ray.p[1] + (sensor_pos - output_ray.p[0]) * output_ray.v[1] / output_ray.v[0]))
                    if blur_spot_size > CoC:
                        break
                else:
                    break
            
            if blur_spot_size == -1 or blur_spot_size > CoC: # All rays were blocked or blur spot is too large -> increase distance
                if i == 0: # Even the focus point has a blur spot larger than the CoC -> No valid DoF with this CoC setup
                    DoF_min.value = -1
                    DoF_max.value = -1
                    return
                else:
                    current_distance += 0.5**(i+1) * F
                    
            else: # Accept new DoF_min and decrease distance
                DoF_min.value = current_distance
                current_distance -= 0.5**(i+1) * F
        
        # Find DoF_max
        current_distance = F
        step_size = F/2
        DoF_max.value  = current_distance
        # Find upper limit
        for i in range(0,10):
            blur_spot_size = -1
            for ray_idx in range(1, 11):
                dir = [entrance_pupil-current_distance, ray_idx / 10 * entrance_pupil_radius]
                norm = math.sqrt(dir[0]*dir[0] + dir[1]*dir[1])
                input_ray = Ray([current_distance,0], [dir[0]/norm,dir[1]/norm])

                success, output_ray = rt.trace_ray_through_main_lens(input_ray)

                if success:
                    blur_spot_size = max(blur_spot_size, abs(output_ray.p[1] + (sensor_pos - output_ray.p[0]) * output_ray.v[1] / output_ray.v[0]))
                    if blur_spot_size > CoC:
                        break
                else:
                    break
            
            if blur_spot_size == -1 or blur_spot_size > CoC: # All rays were blocked or blur spot is too large 
                break      
            else: # Accept new DoF_max and increase distance
                if i == 9:
                    DoF_max.value = float('inf')
                    return
                
                DoF_max.value = current_distance
                step_size *= 2
                current_distance += step_size

        # Refine 
        step_size /= 2
        current_distance -= step_size

        for i in range(0,10):
            step_size /= 2
            blur_spot_size = -1
            for ray_idx in range(1, 11):
                dir = [entrance_pupil-current_distance, ray_idx / 10 * entrance_pupil_radius]
                norm = math.sqrt(dir[0]*dir[0] + dir[1]*dir[1])
                input_ray = Ray([current_distance,0], [dir[0]/norm,dir[1]/norm])

                success, output_ray = rt.trace_ray_through_main_lens(input_ray)

                if success:
                    blur_spot_size = max(blur_spot_size, abs(output_ray.p[1] + (sensor_pos - output_ray.p[0]) * output_ray.v[1] / output_ray.v[0]))
                    if blur_spot_size > CoC:
                        break
                else:
                    break
            
            if blur_spot_size == -1 or blur_spot_size > CoC: # All rays were blocked or blur spot is too large -> decrease distance
                current_distance -= step_size
                    
            else: # Accept new DoF_max and increase distance
                DoF_max.value = current_distance
                current_distance += step_size

    else:
        if cg_focus_config.MLA_position_type == 'Galilean' or cg_focus_config.MLA_position_type == 'Keplerian': # FPC
            p = cg_mla.parameters.ML_pitch / 1000
            b_m = cg_focus_config.dist_MLA_H_sensor
            f_m = cg_mla.parameters.f_1
            f_M = cg_main_lens.properties.current_focal_length
            Hcam = cg_main_lens.properties.H_cam
            X = cg_main_lens.properties.exit_pupil
            dXMLA = cg_focus_config.dist_main_sensor - cg_focus_config.dist_MLA_sensor - cg_mla.parameters.thickness - X
            diamX = cg_main_lens.properties.exit_pupil_radius * 2
            s_px = CoC #cg_focus_config.sensor_width / cg_focus_config.sensor_resolution_x
            
            # Calculate b_m+ and b_m- and resulting a_m+ and a_M- for microlens
            b_m_pos = b_m * p / (s_px + p)
            b_m_neg = b_m * p / (p - s_px)
            a_m_pos = 1/(1/f_m - 1/b_m_pos)
            a_m_neg = 1/(1/f_m - 1/b_m_neg)

            # Calculate virtual image position and size of sensor pixel
            a_m = 1/(1/f_m - 1/b_m)
            s_px_virt = abs(a_m * s_px / b_m)

            # Calculate b_M+- for main lens
            b_M = dXMLA - a_m
            b_M_pos = b_M * diamX / (s_px_virt + diamX)
            b_M_neg = b_M * diamX / (diamX - s_px_virt)

            # Calculate virtual DoF
            b_pos = X + max(dXMLA - a_m_pos, b_M_pos) - Hcam
            b_neg = X + min(dXMLA - a_m_neg, b_M_neg) - Hcam

            # Transfer to scene via thin lens equation
            DoF_max.value = 1/(1/f_M - 1/b_pos)
            DoF_min.value = 1/(1/f_M - 1/b_neg)

            f_m_ = []
            if cg_mla.parameters.type == 'Hex_multi' or cg_mla.parameters.type == 'Rect_multi':
                f_m_ = [cg_mla.parameters.f_1, cg_mla.parameters.f_2, cg_mla.parameters.f_3]

            for f in f_m_:

                a_m_pos = 1/(1/f - 1/b_m_pos)
                a_m_neg = 1/(1/f - 1/b_m_neg)

                # Calculate virtual image position and size of sensor pixel
                a_m = 1/(1/f - 1/b_m)
                s_px_virt = abs(a_m * s_px / b_m)

                # Calculate b_M+- for main lens
                b_M = dXMLA - a_m
                b_M_pos = b_M * diamX / (s_px_virt + diamX)
                b_M_neg = b_M * diamX / (diamX - s_px_virt)

                # Calculate virtual DoF
                b_pos = X + max(dXMLA - a_m_pos, b_M_pos) - Hcam
                b_neg = X + min(dXMLA - a_m_neg, b_M_neg) - Hcam

                # Transfer to scene via thin lens equation
                DoF_max.value = max(DoF_max.value, 1/(1/f_M - 1/b_pos))
                DoF_min.value = min(DoF_min.value, 1/(1/f_M - 1/b_neg))

    return True

def calc_max_incident_angle() -> tuple[bool, float]:
    """Trace rays from sensor corner through main lens to find maximum light incident angle on sensor (ignoring the MLA)

    Returns:
        bool: _description_
    """
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_sensor = bpy.data.scenes[0].cg_sensor

    sensor_diag_semi = math.sqrt(cg_sensor.width * cg_sensor.width + cg_sensor.height * cg_sensor.height) / 2
    
    angle_step = 8
    angle = 0
    traces = []
    success = False
    while angle_step > 0.9:
        angle = 0
        traces.clear
        while angle < 90:
            
            input_ray = Ray([-cg_focus_config.dist_main_sensor,sensor_diag_semi], [math.cos(angle/180*math.pi), -math.sin(angle/180*math.pi)])
            trace = []
            success, output_ray = rt.trace_ray_through_main_lens(input_ray, True, -1, -1, trace)
            traces.append(trace)
            if not success:
                angle += angle_step
            else:
                break

        if success:
            break
        else:
            angle_step /= 2

    if not success:

        if matplotlib_available:
            fig, (sub_1) = plt.subplots(1, 1)

            sub_1.set(xlabel='Position relative to aperture in mm', ylabel='Ray height in mm')
            #sub_1.axhline(y=0, color='k')
            #sub_1.axvline(x=0, color='k')

            for trace in traces:
                pos = []
                height = []
                for ray in trace:
                    pos.append(ray.p[0])
                    height.append(ray.p[1])
                sub_1.scatter(pos, height, s=2)
                pos.append(trace[-1].p[0]+ 7 * trace[-1].v[0])
                height.append(trace[-1].p[1]+ 7 * trace[-1].v[1])
                sub_1.plot(pos, height)  
            sub_1.invert_xaxis()
            plt.show()


        return False, 0
    
    angle += angle_step

    while angle_step > 0.1:
        input_ray = Ray([-cg_focus_config.dist_main_sensor,sensor_diag_semi], [math.cos(angle/180*math.pi), -math.sin(angle/180*math.pi)])
        success, output_ray = rt.trace_ray_through_main_lens(input_ray)
        
        if not success:
            angle -= angle_step
            angle_step /= 2

        angle += angle_step
    
    return True, angle-angle_step

def calc_MICs(filepath:str = None) -> bool:
    """Trace ray from aperture center into the camera through the MLA onto sensor to find the microlens image center locations

    Returns:
        bool: True if calculation was successful
    """
    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    current_angle = 0   
    angle_step = 0.1/180*math.pi
    sensor_hit = True
    traces = []
    while sensor_hit:

        input_ray = Ray([0,0], [-math.cos(current_angle), math.sin(current_angle)])
        trace = []
        success, ray = rt.trace_ray_through_main_lens(input_ray, False, cg_main_lens.properties.aperture_idx + 1, -1, trace)

        if success:
            mla_success, ray = rt.trace_ray_through_MLA(ray, trace)
        else:
            break

        if mla_success:
            sensor_hit, ray = rt.trace_ray_onto_sensor(ray, trace)
        else:
            break

        if sensor_hit:
            traces.append(trace)

        current_angle += angle_step

    if matplotlib_available:
        fig, (sub_1) = plt.subplots(1, 1)

        sub_1.set(xlabel='Position relative to aperture in mm', ylabel='Ray height in mm')
        #sub_1.axhline(y=0, color='k')
        #sub_1.axvline(x=0, color='k')

        for trace in traces:
            pos = []
            height = []
            for ray in trace:
                pos.append(ray.p[0])
                height.append(ray.p[1])
            sub_1.scatter(pos, height, s=2)
            sub_1.plot(pos, height)  
        sub_1.invert_xaxis()
        plt.show()
    
    if filepath != None:
        folder_path = path.dirname(filepath)
        folder = Path(folder_path)
        # Store traces to csv file
        with open(folder / 'traces.csv', 'w', newline='') as file:
            writer = csv.writer(file)

            num_rays = len(traces[0])

            for ray_idx in range(0,num_rays):
                row = []
                for trace in traces:
                    row.extend([trace[ray_idx].p[0], trace[ray_idx].p[1], trace[ray_idx].v[0], trace[ray_idx].v[1]])
                writer.writerow(row)
        
        # Store camera 
        camgen_io.export_camera_for_latex(folder / 'camera.csv')

    return True

def find_material_names() -> bool:
    
    """Checks if there are materials in the database with the given IOR and Abbe-/V-numbers

    Returns:
        bool: True if all materials could be found
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    all_found = True
    for surface in cg_main_lens.parameters.surfaces:
        if surface.type > 0 and surface.v_number > 0 and surface.ior > 0:
            material_idx_and_offset = resources.glass_material_list.get_lens_material(surface.ior, surface.v_number)
            if material_idx_and_offset[0] == -1:
                all_found = False
            else:
                surface.glass_material_idx = material_idx_and_offset[0]
                surface.glass_material_offset = material_idx_and_offset[1]
    
    return all_found