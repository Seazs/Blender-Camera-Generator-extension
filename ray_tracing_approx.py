# ------------------------------------------------------------------------
#    Simple 2D ray tracing for approximative geometry
# ------------------------------------------------------------------------

import bpy
import math
import random

from .data.common_types import ray as Ray
from .data.lens_surface import lens_surface
from . import ray_tracing as rt

def calculate_new_position(ray: Ray, surface: lens_surface, patch_size : float) -> tuple[bool, Ray]:
    """calculates the intersection of a ray and a lens surface proxy geometry

    Args:
        ray (data.ray): Input ray
        surface (data.lens_surface): Lens element surface

    Returns:
        tuple[bool, data.ray]: Output ray contains the old direction, but the new ray-surface-intersection position
    """
    
    # Get lens surface data
    center = surface.position
    radius = surface.radius
    semi_height = surface.height/2

    # Ray hitting a spherical surface
    if surface.type == 1 or (surface.type == 5 and abs(radius) > 0):
        # Calculate intersection of surface and ray
        p = ray.p
        v = ray.v

        p_c = [p[0] - center, p[1]]
        pc = rt.dot(p_c,p_c)
        pcv = rt.dot(p_c,v)

        squared = radius * radius - pc + pcv * pcv

        if squared < 0:
            return False, ray

        sign_root = (2*(rt.dot([-1,0],v) > 0)-1) * (2*(radius < 0)-1)

        lambd = - pcv + sign_root * math.sqrt(squared)

        intersection = [p[0] + lambd * v[0], p[1] + lambd * v[1]]
        
        if lambd < 0 or math.fabs(intersection[1]) > semi_height:
            return False, ray
        
        ### Sample proxy geometry
        cap_height = -abs(radius) + math.sqrt(radius*radius - patch_size*patch_size/4)
        scaling = abs(radius)/(abs(radius)-cap_height)

        angle_sample = math.asin(patch_size/(2*radius)) * (random.random()*2-1)
        cos_a = math.cos(angle_sample)
        sin_a = math.sin(angle_sample)

        mesh_point = [scaling*(cos_a * (intersection[0]-center) - sin_a * intersection[1]), scaling*(sin_a * (intersection[0]-center) + cos_a * intersection[1])]

        # Intersect proxy geometry defined by mesh_point via <p+lambda*v-mesh_point,mesh_point>=0
        v_m = v[0]*mesh_point[0] + v[1]*mesh_point[1]
        mp_m = (mesh_point[0]-(intersection[0]-center))*mesh_point[0] + (mesh_point[1]-intersection[1])*mesh_point[1]
        if v_m == 0:
            return False, ray
        
        return True, Ray([intersection[0] + mp_m/v_m * v[0], intersection[1] + mp_m/v_m * v[1]], v)
    
    # Ray hitting an aspheric surface
    elif surface.type == 2:
        # Calculate bracket start
        t = [0,0]
        if not rt.calc_bracket_start(ray, surface, t):
            return False, ray

        # Calculate intersection with aspheric surface by root finding algorithm
        max_num_iter = 20
        threshold = 0.0001
        for _ in range(0,max_num_iter):
            dist_near = rt.calc_distance_to_aspheric(ray.at_time(t[0]), surface)
            dist_far = rt.calc_distance_to_aspheric(ray.at_time(t[1]), surface)

            if rt.sign(dist_near) == rt.sign(dist_far):
                return False, ray

            # regular falsi bracketing
            t_mid = (t[0] * dist_far - t[1] * dist_near) / (dist_far - dist_near);
            dist_mid = rt.calc_distance_to_aspheric(ray.at_time(t_mid), surface)
            if abs(dist_mid) < threshold:
                # Calculate ray hit
                ray.apply(t_mid)
                # Check intersection point against spherical aperture
                if math.fabs(ray.p[1]) > semi_height:
                    return False, ray
                break

            if rt.sign(dist_mid) == rt.sign(dist_near):
                t[0] = t_mid
            else:
                t[1] = t_mid

        ### Create proxy geometry

        # Calculate normal
        normal_direction = rt.calc_aspheric_normal_2D(ray.p[1], surface)

        offset = patch_size * random.random()
        mesh_point_h_low = ray.p[1] - abs(normal_direction[1]) * offset
        mesh_point_h_high = ray.p[1] + abs(normal_direction[1]) * (patch_size - offset)
        mesh_point_low = [surface.position + surface.radius - rt.calc_aspheric_Z(mesh_point_h_low*mesh_point_h_low, surface),mesh_point_h_low]
        mesh_point_high = [surface.position + surface.radius - rt.calc_aspheric_Z(mesh_point_h_high*mesh_point_h_high, surface),mesh_point_h_high]

        # Intersect proxy geometry defined by mesh_points
        v_m = [mesh_point_high[0]-mesh_point_low[0], mesh_point_high[1]-mesh_point_low[1]]
        lambd = ray.v[0]*v_m[1] - v_m[0]*ray.v[1]
        if lambd == 0:
            return False, ray
        lambd = (v_m[1]*(mesh_point_low[0] - ray.p[0]) - v_m[0]*(mesh_point_low[1] - ray.p[1])) / lambd
        
        return True, Ray([ray.p[0] + lambd * ray.v[0], ray.p[1] + lambd * ray.v[1]], ray.v)
    
# ------------------------------------------------------------------------
#    Tracing through the whole main lens
# ------------------------------------------------------------------------

def trace_ray_through_main_lens(ray: Ray, current_setup: bool = True, patch_size : float = 2, start_idx: int = -1, end_idx: int = -1, trace: list[Ray] = None) -> tuple[bool, Ray]:
    """Traces a ray through all lens surfaces
    
    Args:
        ray (data.ray): Input ray
        current_setup (bool) : If true, the stops are set to the currently specified sizes instead of the default sizes
        start_idx (int): Can be specified to start tracing at a specific lens element, e.g. for tracing rays from the aperture
        end_idx (int): Can be specified to end tracing at a specific lens element, e.g. for tracing rays to the aperture
        trace (list[data.ray]): List of traced ray sections which can be used for visualizations

    Returns:
        tuple[bool, data.ray]: Success indicator and last successful ray
    """

    main_lens = bpy.data.scenes[0].cg_main_lens
    last_surface_idx = end_idx

    if (rt.dot(ray.v, [-1, 0]) < 0): # Backward tracing
        last_surface_idx = max(-1, last_surface_idx-1)
        if start_idx == -1:
            surface_range = range(len(main_lens.surfaces)-1, last_surface_idx, -1)
        else:
            surface_range = range(start_idx, last_surface_idx, -1)
    else: # Reverse order for forward tracing
        if end_idx == -1:
            last_surface_idx = len(main_lens.surfaces)
        else:
            last_surface_idx = end_idx+1
        if start_idx == -1:
            surface_range = range(0, last_surface_idx)
        else:
            surface_range = range(start_idx, last_surface_idx)

    if trace != None:
        trace.append(ray)
    for surface_idx in surface_range:

        surface = main_lens.surfaces[surface_idx]

        if surface.type == 0: # Aperture check
            success, ray = rt.check_aperture(ray, current_setup)
        elif surface.type == 4: # Field stop check
            success, ray = rt.check_field_stop(ray, surface)
        else: # Glass element ray recalculation
            success, ray = calculate_new_position(ray, surface, patch_size)
            if not success:
                return False, ray
            success, ray = rt.calculate_new_direction(ray,surface,[])
            if not success:
                ray.v = [0,0]
        
        if trace != None:
            trace.append(ray)
        if not success:
                return False, ray
    
    return True, ray