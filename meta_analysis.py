# ------------------------------------------------------------------------
#    This file provides functions to analyze the effects of using 
#    approximate lens geometry instead of parametric ray tracing
# ------------------------------------------------------------------------

import bpy
import math

# Check if matplotlib is available for lens analysis operations
matplotlib_available = True
try:
    import matplotlib.pyplot as plt
except ImportError as e:
    matplotlib_available = False

from .data.common_types import ray as Ray
from . import ray_tracing as rt
from . import ray_tracing_approx

def ray_error_metric(ray_gt: Ray, ray: Ray) -> tuple[float, float]:
    """ Calculate positional and angular offset between two rays

    Args:
        ray_gt (data.ray): Ground truth ray
        ray (data.ray): Comparison ray

    Returns:
        tuple[float, float]: (Positional error, angular error)
    """
    # Calculate positional error
    error_pos = rt.distance(ray.p, ray_gt.p)
    error_dir = abs(rt.angle(ray.v, ray_gt.v))
    return (error_pos, error_dir)


def calc_ray_error(ray: Ray, current_setup: bool, patch_size: float) -> tuple[bool, float, float]:
    """Traces the input ray through parametric and approximate model to calculate effect of using meshes instead of parametric models

    Args:
        ray (data.ray): Input ray to trace into the scene
        current_setup (bool): Set to true in order to use current aperture setting instead of base setup
        patch_size (float): Approximate geometry edge size

    Returns:
        tuple[float, float]: Positional error and angular error of the approximate model result compared to the parametric ground truth
    """

    success, ray_gt = rt.trace_ray_through_main_lens(ray, current_setup)
    if success:
        success, ray_approx = ray_tracing_approx.trace_ray_through_main_lens(ray, current_setup, patch_size)
    
    if not success:
        return [False, -1, -1]
    else:
        error_pos, error_dir = ray_error_metric(ray_gt, ray_approx)

    return [True, error_pos, error_dir]


def analyze_main_lens_error(patch_sizes: list[float], num_pos: int = 20, num_rays: int = 21) -> bool:
    """Creates a bundle of rays starting at various sensor positions and analyzes the error resulting from tracing these through the approximate and parametric model

    Args:
        num_pos (int): Number of sample positions on the sensor
        num_rays (int): Nuber of rays traced per sample position

    Returns:
        bool: All operations were successful
    """
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_sensor = bpy.data.scenes[0].cg_sensor


    # Get sensor diagonal and position to create sample positions
    sensor_diag_semi = math.sqrt(cg_sensor.width*cg_sensor.width + cg_sensor.height*cg_sensor.height) / 2
    sensor_pos = -cg_focus_config.dist_main_sensor

    # Get exit pupil position and size in order to sample a useful directional range
    X_pos = -cg_main_lens.properties.exit_pupil
    X_radius = cg_main_lens.properties.exit_pupil_radius

    # Trace ray bundles from sample positions through main lens
    errors = [[] for _ in patch_sizes]
    max_pos_errors = []
    max_angle_errors = []

    for pos_idx in range(num_pos):
        # Create starting position
        p = [sensor_pos, pos_idx * sensor_diag_semi / (num_pos - 1)]

        for ray_idx in range(num_rays):
            # Create sample direction
            sample_dir_y = (ray_idx - int((num_rays - 1) / 2)) / int((num_rays - 1) / 2) * X_radius
            v = [X_pos-p[0], sample_dir_y - p[1]]
            v_norm = math.sqrt(rt.dot(v,v))
            v[0] /= v_norm
            v[1] /= v_norm

            # Start tracing
            for patch_idx in range(len(patch_sizes)):
                success, pos_error, angle_error = calc_ray_error(Ray(p,v), True, patch_sizes[patch_idx])
                if success:
                    errors[patch_idx].append([pos_error, angle_error])

    for patch_idx in range(len(patch_sizes)):
        max_pos_errors.append(max(errors[patch_idx], key=lambda item: item[0]))
        max_angle_errors.append(max(errors[patch_idx], key=lambda item: item[1]))

    if matplotlib_available:
        fig = plt.figure()
        ax = plt.gca()
        for idx in range(len(errors)):
            ax.scatter([i[0] for i in errors[idx]],[i[1] for i in errors[idx]],s=10)
        ax.set_yscale('log')
        ax.set_xscale('log')
        plt.show()

    