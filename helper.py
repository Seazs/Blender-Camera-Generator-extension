# ------------------------------------------------------------------------
#    This file specifies useful helper functions
# ------------------------------------------------------------------------

import bpy
from .camgen_io import read_lens_file
from .lens_math import process_lens_data

def is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        return False

def wavelengthToRGB(wavelength: float) -> tuple[float, float, float]:
    """Converts a wavelength value into a corresponding RGB triple

    Args:
        wavelength (float): Wavelength in nm

    Returns:
        tuple[float, float, float]: RGB triple with values ranging from 0 to 1
    """

    def adjust(color, factor):
        if color < 0.01:
            return 0
        max_intensity = 1.0
        gamma = 0.80
        rv = int(round(max_intensity * (color * factor) ** gamma))
        if rv < 0:
            return 0
        if rv > max_intensity:
            return max_intensity
        return rv

    if wavelength < 380 or wavelength > 780:
        return (0,0,0)

    red = 0.0
    green = 0.0
    blue = 0.0

    # Calculate intensities in the different wavelength bands.
    if wavelength < 440:
        red = -(wavelength - 440.0) / (440.0 - 380.0)
        blue = 1.0
    elif wavelength < 490:
        green = (wavelength - 440.0) / (490.0 - 440.0)
        blue = 1.0
    elif wavelength < 510:
        green = 1.0
        blue = -(wavelength - 510.0) / (510.0 - 490.0)
    elif wavelength < 580:
        red = (wavelength - 510.0) / (580.0 - 510.0)
        green = 1.0
    elif wavelength < 645:
        red = 1.0
        green = -(wavelength - 645.0) / (645.0 - 580.0)
    else:
        red = 1.0

    # Intensity fall off near vision limits.
    if wavelength < 420:
        factor = 0.3 + 0.7 * (wavelength - 380.0) / (420.0 - 380.0)
    elif wavelength < 701:
        factor = 1.0
    else:
        factor = 0.3 + 0.7 * (780.0 - wavelength) / (780.0 - 700.0)
    
    return (adjust(red, factor), adjust(green, factor), adjust(blue, factor))

def recursive_visibility(parent_object, hidden: bool):
    """ Recursively sets the visibility of an object and all of its children

    Args:
        parent_object (_type_): _description_
        hidden (bool): _description_
    """
    children = parent_object.children
    for child in children:
        child.hide_viewport = hidden
        child.hide_render = hidden
        recursive_visibility(child, hidden)

def set_visibility(name: str, hidden: bool):
    """ Set the visibility of an object by name

    Args:
        name (str): _description_
        hidden (bool): _description_
    """
    if name in bpy.data.objects:
        bpy.data.objects[name].hide_viewport = hidden
        bpy.data.objects[name].hide_render = hidden
        recursive_visibility(bpy.data.objects[name], hidden)

def check_and_load_cam_data(self, context):
    """ Loads the lens data and calculates lens properties (used in case a .blend file 
    is loaded containing a cg camera, but not the necessary data for all GUI properties)

    Returns:
        _type_: _description_
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_resources = bpy.data.scenes[0].cg_resources

    # If lens data is already available, don't reload 
    if len(cg_main_lens.parameters.surfaces) > 0:
        return

    # Read main lens parameters
    read_lens_file(resources.main_lens_directory 
    / resources.main_lens_manufacturer_list[int(cg_resources.main_lens_manufacturer_list)][2] 
    / resources.main_lens_list[cg_resources.main_lens_list][2])
    cg_main_lens.description.name = resources.main_lens_list[cg_resources.main_lens_list][2][:-4]
    cg_main_lens.description.manufacturer = cg_resources.main_lens_manufacturer_list

    # Calculate lens positions, IOR ratios and further lens data
    process_lens_data()