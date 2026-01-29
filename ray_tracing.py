# ------------------------------------------------------------------------
#    Simple 2D ray tracing for main lens property calculations
# ------------------------------------------------------------------------

import bpy

import math

from .data.common_types import ray as Ray
from .data.lens_surface import lens_surface

# ------------------------------------------------------------------------
#    Helper
# ------------------------------------------------------------------------

def sign(x: float) -> float:
    """sign function
    Args:
        x (float): _description_

    Returns:
        float: _description_
    """
    return math.copysign(1, x)

def dot(v: list[float], w: list[float]) -> float:
    """Dot product for 2d vectors

    Args:
        v (list[float]): First 2D vector
        w (list[float]): Second 2D vector

    Returns:
        float: v*w
    """
    return v[0]*w[0]+v[1]*w[1]

def distance(p: list[float], q: list[float]) -> float:
    """ Euclidean distance for 2d points

    Args:
        p (list[float]): First 2d point
        q (list[float]): Second 2d point

    Returns:
        float: ||p-q||
    """
    return math.sqrt((p[0]-q[0])*(p[0]-q[0]) + (p[1]-q[1])*(p[1]-q[1]))

def angle(v: list[float], w: list[float]) -> float:
    """Calculates signed angle between two 2d vectors

    Args:
        v (list[float]): First 2D vector
        w (list[float]): Second 2D vector

    Returns:
        float: Signed angle between v and w in radians
    """
    signed_angle = math.atan2(w[1], w[0]) - math.atan2(v[1], v[0])
    if signed_angle > math.pi:
        signed_angle = signed_angle - 2.0 * math.pi
    if signed_angle < -math.pi:
        signed_angle = signed_angle + 2.0 * math.pi
    return signed_angle

def ray_circle_intersection(o: list[float], v: list[float], r: float, t: list[float]) -> bool:
    """_summary_

    Args:
        o (list[float]): _description_
        v (list[float]): _description_
        r (float): _description_
        t (list[float]): _description_

    Returns:
        bool: _description_
    """

    if r != 0: # Finite radius

        oo = o[0]*o[0] + o[1]*o[1]
        vo = v[0]*o[0] + v[1]*o[1]

        discr = r*r - oo + vo*vo

        if discr < 0:
            return False

        t[0] = -vo - math.sqrt(discr)
        t[1] = -vo + math.sqrt(discr)

    else: # Infinite radius -> ray-plane-intersection

        if v[0] == 0:
            return False

        t[0] = -o[0]/v[0]
        t[1] = t[0]

    return True

# ------------------------------------------------------------------------
#    Single surface calculations
# ------------------------------------------------------------------------

def calc_aspheric_Z(height_squared: float, surface: lens_surface):
    """calculates the z value of the aspheric lens

    Args:
        height_squared (float): distance to optical axis in mm
        surface (data.lens_surface): lens element surface

    Returns:
        _type_: z value at specified distance
    """
    if surface.a2:
        height_pow = 1
    else:
        height_pow = height_squared

    # Conic part
    result = 0
    if surface.radius != 0:
        result = height_squared / (surface.radius * (1 + math.sqrt(1 - (1 + surface.conic_constant) * height_squared / surface.radius_squared)))

    # Polynomial part
    for coeff in surface.coefficients:
        height_pow *= height_squared
        result += coeff.value * height_pow
    return result

def calc_distance_to_aspheric(p: list[float], surface: lens_surface) -> float:
    """calculates the distance of a point to its parallel projection onto the aspheric surface

    Args:
        p (list[float]): 2d point to calculate the distance for
        surface (data.lens_surface): lens element surface

    Returns:
        float: distance in mm
    """
    return (surface.radius - calc_aspheric_Z(p[1]*p[1], surface)) - (p[0] - surface.position)

def calc_aspheric_normal_2D(height: float, surface: lens_surface) -> list[float]:
    """calculates the aspheric normal of a 2d lens analytically

    Args:
        height (float): distance from optical axis in mm
        surface (data.lens_surface): lens element surface

    Returns:
        list[float]: 2d normal
    """
    # Calculate the derivative first
    height_abs = abs(height)
    height_squared = height_abs * height_abs

    height_pow = height_abs
    if surface.a2:
        factor = 0
    else:
        factor = 2
        height_pow *= height_squared

    # Conic part
    deriv = 0
    if surface.radius != 0:
        c = math.sqrt(1 - (1 + surface.conic_constant) * height_squared / surface.radius_squared)
        deriv = 2 * height_abs / (surface.radius * (1 + c)) + height_squared * height_abs * (1 + surface.conic_constant) / (surface.radius_squared * surface.radius * c * (1 + c) * (1 + c))
    # Polynomial part
    for coeff in surface.coefficients:
        factor += 2
        deriv += factor * coeff.value * height_pow
        height_pow *= height_squared

    norm = math.sqrt(1+deriv*deriv)

    if height < 0:
       deriv *= -1

    return [1/norm, deriv/norm]

def calc_tube_intersection(ray: Ray, t: list[float], check_cam_side: bool, surface: lens_surface) -> bool:
    """_summary_

    Args:
        ray (data.ray): _description_
        t (list[float]): _description_
        check_cam_side (bool): _description_
        surface (data.lens_surface): _description_

    Returns:
        bool: _description_
    """

    # intersect ray with tube
    t = [0,0]
    if not ray_circle_intersection(ray.p, ray.v, surface.radius, t):
        return False

    z_0 = ray.p[0] + t[0] * ray.v[0]
    z_1 = ray.p[0] + t[1] * ray.v[0]

    if check_cam_side : 
        if surface.proxy_z_max >= z_0 and z_0 >= surface.proxy_z_mid :
            t = [t[0]]
            return True
        elif surface.proxy_z_max >= z_1 and z_1 >= surface.proxy_z_mid :
            t = [t[1]]
            return True
        else:
            return False
    else:
        if surface.proxy_z_mid >= z_0 and z_0 >= surface.proxy_z_min:
            t = [t[0]]
            return True
        
        elif surface.proxy_z_mid >= z_1 and z_1 >= surface.proxy_z_min:
            t = [t[1]]
            return True
        else:
            return False

def calc_bracket_start(ray: Ray, surface: lens_surface, t: list[float]) -> bool:
    # Check general ray direction
    into_scene = (ray.v[0] > 0)

    # Check intersection with closest proxy sphere
    o = [ray.p[0] - surface.position, ray.p[1]]
    if into_scene:
        o[0] -= surface.proxy_center_cam
    else:
        o[0] -= surface.proxy_center_scene

    t_near = [0,0]
    if not ray_circle_intersection(o, ray.v, surface.radius, t_near):
        # No sphere intersection: check tube on camera side
        if not calc_tube_intersection(ray, [t[0]], into_scene, surface):
            # No tube intersection -> no intersection with cam-side proxy
            return False

    else:
        t[0] = 0
        if surface.radius > 0:
            if into_scene:
                t[0] = max(t_near)
            else:
                t[0] = min(t_near)
        else:
            if into_scene:
                t[0] = min(t_near)
            else:
                t[0] = max(t_near)

        hit = ray.at_time(t[0])
        if hit[1] * hit[1] > 0.25 * surface.height_squared:
            # Intersection outside tube - use tube intersection instead
            if not calc_tube_intersection(ray, [t[0]], into_scene, surface):
                # No tube intersection -> no intersection with cam-side proxy
                return False

    # Note: t[0] can be negative since the proxy could intersect with the previous surface

    # Check intersection with far proxy sphere
    o = [ray.p[0] - surface.position, ray.p[1]]
    if into_scene:
        o[0] -= surface.proxy_center_scene
    else:
        o[0] -= surface.proxy_center_cam

    t_far = [0,0]
    if not ray_circle_intersection(o, ray.v, surface.radius, t_far):
        # No sphere intersection: check tube on camera side
        if not calc_tube_intersection(ray, [t[1]], not into_scene, surface):
            # No tube intersection -> no intersection with cam-side proxy
            return False
    else:
        t[1] = 0
        if surface.radius > 0:
            if into_scene:
                t[1] = max(t_far)
            else:
                t[1] = min(t_far)
        else:
            if into_scene:
                t[1] = min(t_far)
            else:
                t[1] = max(t_far)
        hit = ray.at_time(t[1])
        if hit[1] * hit[1] > 0.25 * surface.height_squared:
            # Intersection outside tube - use tube intersection instead
            if not calc_tube_intersection(ray, [t[1]], not into_scene, surface):
                # No tube intersection -> no intersection with cam-side proxy
                return False

    return True

def calculate_new_position(ray: Ray, surface: lens_surface) -> tuple[bool, Ray]:
    """calculates the intersection of a ray and a lens surface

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
        pc = dot(p_c,p_c)
        pcv = dot(p_c,v)

        squared = radius * radius - pc + pcv * pcv

        if squared < 0:
            return False, ray

        sign_root = (2*(dot([-1,0],v) > 0)-1) * (2*(radius < 0)-1)

        lambd = - pcv + sign_root * math.sqrt(squared)

        intersection = [p[0] + lambd * v[0], p[1] + lambd * v[1]]
        
        if lambd < 0 or math.fabs(intersection[1]) > semi_height:
            return False, ray
        
        return True, Ray([intersection[0], intersection[1]], v)
    
    # Ray hitting an aspheric surface
    elif surface.type == 2:
        # Calculate bracket start
        t = [0,0]
        if not calc_bracket_start(ray, surface, t):
            return False, ray

        # Calculate intersection with aspheric surface by root finding algorithm
        max_num_iter = 20
        threshold = 0.0001
        for i in range(0,max_num_iter):
            dist_near = calc_distance_to_aspheric(ray.at_time(t[0]), surface)
            dist_far = calc_distance_to_aspheric(ray.at_time(t[1]), surface)

            if sign(dist_near) == sign(dist_far):
                return False, ray

            # regular falsi bracketing
            t_mid = (t[0] * dist_far - t[1] * dist_near) / (dist_far - dist_near);
            dist_mid = calc_distance_to_aspheric(ray.at_time(t_mid), surface)
            if abs(dist_mid) < threshold:
                # Calculate ray hit
                ray.apply(t_mid)
                # Check intersection point against spherical aperture
                if math.fabs(ray.p[1]) > semi_height:
                    return False, ray
                break

            if sign(dist_mid) == sign(dist_near):
                t[0] = t_mid
            else:
                t[1] = t_mid
        
        return True, ray

    # Ray hitting a flat surface
    elif surface.type == 3:
        intersection = [center, ray.p[1]+ray.v[1]*(center-ray.p[0])/ray.v[0]]
        # Check intersection point against spherical aperture
        if math.fabs(intersection[1]) > semi_height:
            return False, ray
        return True, Ray(intersection, ray.v)

    # Ray hitting the flat dimension of the cylindrical surface
    elif surface.type == 5 and radius == 0:
        center = center + surface.radius_y
        intersection = [center, ray.p[1]+ray.v[1]*(center-ray.p[0])/ray.v[0]]
        # Check intersection point against spherical aperture
        if math.fabs(intersection[1]) > semi_height:
            return False, ray
        return True, Ray(intersection, ray.v)

def calculate_new_direction(ray: Ray, surface: lens_surface, normal: list[float]) -> tuple[bool, Ray]:
    """Calculate new ray direction based on Snell's law

    Args:
        ray (data.ray): Input ray
        surface (data.lens_surface): Lens element surface

    Returns:
        tuple[bool, data.ray]: Output ray contains the new position and direction and can be used for further tracing
    """
    # Get lens surface data
    ior = surface.ior_ratio
    p = ray.p
    v = ray.v
    forward = (dot(v, [-1, 0]) > 0)
    if not forward:
        ior = 1/ior

    if surface.type == 1 or (surface.type == 5 and abs(surface.radius) > 0):
        normal_direction = [surface.position - p[0], -p[1]]
    elif surface.type == 2:
        # Calculate normal for aspheric case
        normal_direction = calc_aspheric_normal_2D(p[1], surface)
    
    if surface.type == 3 or (surface.type == 5 and abs(surface.radius) == 0):    # Flat surface
        normal_direction = [1, 0]
    if dot(v, normal_direction) < 0:
        normal_direction = [-normal_direction[0], -normal_direction[1]]

    incident_angle = angle(normal_direction, v)
    
    # Apply Snell's law
    sin_of_angle = ior * math.sin(math.fabs(incident_angle))
    if math.fabs(sin_of_angle) > 1: #Reflection instead of transmission
        return False, ray

    out_angle = math.copysign(math.asin(sin_of_angle), incident_angle) + angle([1.0, 0.0], normal_direction)

    return True, Ray(ray.p, [math.cos(out_angle), math.sin(out_angle)])

def check_field_stop(ray: Ray, surface: lens_surface) -> tuple[bool, Ray]:
    """Checks if ray passes through field stop

    Args:
        ray (data.ray): Ray to check

    Returns:
        tuple[bool, data.ray]: _description_
    """
    # Calculate intersection of ray and aperture plane
    intersection_height = ray.p[1] + (surface.position - ray.p[0])*ray.v[1]/ray.v[0]
    # Rays close to the aperture are ignored to take into account the non-circle aperture shape 
    return (math.fabs(intersection_height) < surface.height/2), Ray([surface.position, intersection_height], ray.v) 

def check_aperture(ray: Ray, current_size: bool = True) -> tuple[bool, Ray]:
    """Checks if ray passes through aperture

    Args:
        ray (data.ray): Ray to check

    Returns:
        tuple[bool, data.ray]: _description_
    """
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_aperture = bpy.data.scenes[0].cg_aperture

    # Calculate intersection of ray and aperture plane
    intersection_height = ray.p[1] - ray.p[0]*ray.v[1]/ray.v[0]
    apt_radius = cg_main_lens.parameters.surfaces[cg_main_lens.properties.aperture_idx].height/2
    if current_size:
        apt_radius = cg_aperture.size/2
    return (math.fabs(intersection_height) < apt_radius), Ray([0, intersection_height],ray.v)

# ------------------------------------------------------------------------
#    Helper to check if a surface's Blender object is visible for rendering
# ------------------------------------------------------------------------

def is_surface_visible(surface) -> bool:
    """Check if a lens surface's Blender object exists and is visible for rendering
    
    Args:
        surface: The lens surface to check
        
    Returns:
        bool: True if the surface should be included in ray tracing
    """
    # Apertures (type 0) use a different object name
    if surface.type == 0:
        obj_name = 'cg.Iris'
    else:
        obj_name = surface.name
    
    # Check if object exists
    if obj_name not in bpy.data.objects:
        return False
    
    obj = bpy.data.objects[obj_name]
    
    # Check if hidden from render
    if obj.hide_render:
        return False
    
    # Check if hidden in viewport (optional - uncomment if you want to skip viewport-hidden surfaces too)
    # if obj.hide_viewport:
    #     return False
    
    return True

# ------------------------------------------------------------------------
#    Tracing through the whole main lens
# ------------------------------------------------------------------------

def trace_ray_through_main_lens(ray: Ray, current_setup: bool = True, start_idx: int = -1, end_idx: int = -1, trace: list[Ray] = None, respect_visibility: bool = False) -> tuple[bool, Ray]:
    """Traces a ray through all lens surfaces
    
    Args:
        ray (data.ray): Input ray
        current_setup (bool) : If true, the stops are set to the currently specified sizes instead of the default sizes
        start_idx (int): Can be specified to start tracing at a specific lens element, e.g. for tracing rays from the aperture
        end_idx (int): Can be specified to end tracing at a specific lens element, e.g. for tracing rays to the aperture
        trace (list[data.ray]): List of traced ray sections which can be used for visualizations
        respect_visibility (bool): If True, skip surfaces whose Blender objects are hidden from render

    Returns:
        tuple[bool, data.ray]: Success indicator and last successful ray
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    last_surface_idx = end_idx

    if (dot(ray.v, [-1, 0]) < 0): # Backward tracing
        last_surface_idx = max(-1, last_surface_idx-1)
        if start_idx == -1:
            surface_range = range(len(cg_main_lens.parameters.surfaces)-1, last_surface_idx, -1)
        else:
            surface_range = range(start_idx, last_surface_idx, -1)
    else: # Reverse order for forward tracing
        if end_idx == -1:
            last_surface_idx = len(cg_main_lens.parameters.surfaces)
        else:
            last_surface_idx = end_idx+1
        if start_idx == -1:
            surface_range = range(0, last_surface_idx)
        else:
            surface_range = range(start_idx, last_surface_idx)

    if trace != None:
        trace.append(ray)
    for surface_idx in surface_range:

        surface = cg_main_lens.parameters.surfaces[surface_idx]

        # Skip surfaces that are hidden from render if respect_visibility is enabled
        if respect_visibility and not is_surface_visible(surface):
            continue

        if surface.type == 0: # Aperture check
            success, ray = check_aperture(ray, current_setup)
        elif surface.type == 4: # Field stop check
            success, ray = check_field_stop(ray, surface)
        else: # Glass element ray recalculation
            success, ray = calculate_new_position(ray, surface)
            if not success:
                return False, ray
            success, ray = calculate_new_direction(ray,surface,[])
            if not success:
                ray.v = [0,0]
        
        if trace != None:
            trace.append(ray)
        if not success:
                return False, ray
    
    return True, ray


# ------------------------------------------------------------------------
#    Tracing through the MLA and onto the sensor
# ------------------------------------------------------------------------

def trace_ray_through_MLA(ray: Ray, trace: list[Ray] = None) -> tuple[bool, Ray]:
    """Traces a ray through MLA
    
    Args:
        ray (data.ray): Input ray
        trace (list[data.ray]): List of traced ray sections which can be used for visualizations

    Returns:
        tuple[bool, data.ray]: Success indicator and last successful ray
    """

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_mla = bpy.data.scenes[0].cg_mla

    back_pos = -cg_focus_config.dist_main_sensor + cg_focus_config.dist_MLA_sensor
    front_pos = back_pos + cg_mla.thickness
    pitch = cg_mla.ML_pitch / 1000
    IOR = cg_mla.IOR
    f = cg_mla.f_1
    radius = (IOR - 1) * f

    into_cam = (dot(ray.v, [-1, 0]) > 0)
    if into_cam:
        # First intersect with MLA front plane
        t = (front_pos - ray.p[0])/ray.v[0]
        if t <= 0:
            return False, ray
        result = ray.at_time(t)

        # Calculate corresponding ML center
        ml_center = [front_pos - radius,round(result[1] / pitch) * pitch]

        # Calculate normal and incident angle
        normal = [ml_center[0] - result[0],ml_center[1] - result[1]]
        incident_angle = angle(normal, ray.v)

        # Apply Snell's law
        sin_of_angle = 1/IOR * math.sin(math.fabs(incident_angle))
        if math.fabs(sin_of_angle) > 1: #reflection instead of transmission
            if trace != None:
                trace.append(ray[result, [0,0]])
            return False, ray[result, [0,0]]

        out_angle = math.copysign(math.asin(sin_of_angle), incident_angle) + angle([1.0, 0.0], normal)

        ray_in_mla = Ray(result, [math.cos(out_angle), math.sin(out_angle)])
        if trace != None:
            trace.append(ray_in_mla)

        # Calculate back plane intersection
        t = (back_pos - ray_in_mla.p[0])/ray_in_mla.v[0]
        if t <= 0:
            return False, ray_in_mla
        result_back = ray_in_mla.at_time(t)

        # Refract at back plane with normal (-1,0)
        normal = [-1, 0]
        incident_angle = angle(normal, ray_in_mla.v)

        # Apply Snell's law
        sin_of_angle = IOR * math.sin(math.fabs(incident_angle))
        if math.fabs(sin_of_angle) > 1: #reflection instead of transmission
            if trace != None:
                trace.append(Ray(result_back, [0,0]))
            return False, Ray(result_back, [0,0])

        out_angle = math.copysign(math.asin(sin_of_angle), incident_angle) + angle([1.0, 0.0], normal)

        ray_result = Ray(result_back, [math.cos(out_angle), math.sin(out_angle)])
        if trace != None:
            trace.append(ray_result)

    else:
        # Calculate back plane intersection
        t = (back_pos - ray.p[0])/ray.v[0]
        if t <= 0:
            return False, ray
        result = ray.at_time(t)

        # Refract at back plane with normal (1,0)
        normal = [1, 0]
        incident_angle = angle(normal, ray.v)

        # Apply Snell's law
        sin_of_angle = 1/IOR * math.sin(math.fabs(incident_angle))
        if math.fabs(sin_of_angle) > 1: #reflection instead of transmission
            if trace != None:
                trace.append(ray[result, [0,0]])
            return False, ray[result, [0,0]]

        out_angle = math.copysign(math.asin(sin_of_angle), incident_angle) + angle([1.0, 0.0], normal)

        ray_in_mla = Ray(result, [math.cos(out_angle), math.sin(out_angle)])
        if trace != None:
            trace.append(ray_in_mla)

        # Intersect with MLA front plane
        t = (front_pos - ray_in_mla.p[0])/ray_in_mla.v[0]
        if t <= 0:
            return False, ray_in_mla
        result_front = ray_in_mla.at_time(t)

        # Calculate corresponding ML center
        ml_center = [front_pos - radius,round(result_front[1] / pitch) * pitch]

        # Calculate normal and incident angle
        normal = [result_front[0] - ml_center[0] ,result_front[1] - ml_center[1]]
        incident_angle = angle(normal, ray_in_mla.v)

        # Apply Snell's law
        sin_of_angle = IOR * math.sin(math.fabs(incident_angle))
        if math.fabs(sin_of_angle) > 1: #reflection instead of transmission
            if trace != None:
                trace.append(ray[result_front, [0,0]])
            return False, ray[result_front, [0,0]]

        out_angle = math.copysign(math.asin(sin_of_angle), incident_angle) + angle([1.0, 0.0], normal)

        ray_result = Ray(result_front, [math.cos(out_angle), math.sin(out_angle)])
        if trace != None:
            trace.append(ray_result)

    return True, ray_result


def trace_ray_onto_sensor(ray: Ray, trace: list[Ray] = None) -> tuple[bool, Ray]:
    """Traces a ray to the sensor
    
    Args:
        ray (data.ray): Input ray
        trace (list[data.ray]): List of traced ray sections which can be used for visualizations

    Returns:
        tuple[bool, data.ray]: Success indicator and last successful ray
    """

    cg_focus_config = bpy.data.scenes[0].cg_focus_config

    sensor_pos = -cg_focus_config.dist_main_sensor
    sensor_width = cg_focus_config.sensor_width
    sensor_height = cg_focus_config.sensor_height
    sensor_semi_diam = sensor_height /2 #math.sqrt(sensor_width*sensor_width + sensor_height*sensor_height) / 2

    # Calculate intersection
    t = (sensor_pos - ray.p[0])/ray.v[0]
    if t <= 0:
        return False, ray
    result = ray.at_time(t)
    if abs(result[1]) > sensor_semi_diam:
        return False, ray
    ray_result = Ray(result, [0,0])
    if trace != None:
        trace.append(ray_result)
    
    return True, ray_result