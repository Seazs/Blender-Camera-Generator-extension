# ------------------------------------------------------------------------
#    This file specifies common data used by different parts of the add-on
# ------------------------------------------------------------------------

import bpy
import csv
from dataclasses import dataclass, field
import glob
from math import sqrt
from os import listdir
from os.path import basename, isdir, isfile, join
from pathlib import Path


# ------------------------------------------------------------------------
#    Paths, render settings and other
# ------------------------------------------------------------------------

# Cycles setup required for accurate tracing with a minimum of approximations
cycles_settings: dict = {
    'preview_samples' : 32,
    'samples' : 4096,
    'use_adaptive_sampling' : False,
    'use_denoising' : False,
    'max_bounces': 128,
    'diffuse_bounces': 64,
    'glossy_bounces': 64,
    'transparent_max_bounces': 64,
    'transmission_bounces': 64,
    'sample_clamp_direct': 0,
    'sample_clamp_indirect': 0,
    'blur_glossy': 0,
    'caustics_refractive' : False,
    'caustics_reflective' : False
}

render_settings: dict = {
    'use_stamp_note' : True,
    'stamp_note_text' : "created with Tim Michels' Blender Camera Generator Add-On",
}

output_image_settings: dict = {
    'file_format' : 'OPEN_EXR',
    'color_depth' : '32'
}

# Set addon dir
addon_directory: Path = Path(bpy.utils.user_resource('SCRIPTS')) / 'addons' / 'CamGen_v2'
# Set main lens directory
main_lens_directory: Path = Path(bpy.utils.user_resource('SCRIPTS')) / 'addons' / 'CamGen_v2' / 'Resources' / 'Lenses'
# Set sensor directory
sensors_directory: Path = Path(bpy.utils.user_resource('SCRIPTS')) / 'addons' / 'CamGen_v2' / 'Resources' / 'Sensors'
# Set calibration pattern directory
pattern_directory: Path = Path(bpy.utils.user_resource('SCRIPTS')) / 'addons' / 'CamGen_v2' / 'Resources' / 'Calibration_Patterns'
# Set spectral profile source directories
spectral_light_directory: Path = Path(bpy.utils.user_resource('SCRIPTS')) / 'addons' / 'CamGen_v2' / 'Resources' / 'Spectral_Profiles' / 'Light_Sources'
spectral_sensor_directory: Path = Path(bpy.utils.user_resource('SCRIPTS')) / 'addons' / 'CamGen_v2' / 'Resources' / 'Spectral_Profiles' / 'Sensors'
# Set dir for temporary renderings
temp_render_directory: Path = Path(bpy.utils.user_resource('SCRIPTS')) / 'addons' / 'CamGen_v2' / 'Temp_Renderings'

# Main lens manufacturer list for drop down lens selector
main_lens_manufacturer_list_data: tuple = ()
main_lens_manufacturer_selected: int = -1
main_lens_list_data: tuple = ()
main_lens_list_created: bool = False

# Sensor preset data
sensor_preset_name_list: tuple = ()
sensor_preset_list_data: dict = {}
sensor_size_name_list: tuple = ()
sensor_size_list_data: dict = {}

# Spectral preset data
spectral_light_profile_list: dict = {}
spectral_light_profile_file_list: dict = {}
spectral_sensor_profile_list: dict = {}
spectral_sensor_profile_file_list: dict = {}

class glass_materials:
    # contains the material parameters index, name, n_d, V-no, type and the dispersion formula parameters
    parameters: list[tuple[int, str, float, float ,int ,list[float]]] = field(default_factory=list)

    def get_lens_material(self, ior: float, v_no:float) -> tuple[int, float]:
        """Tries to find a lens material in the list above based on the ior and v-no

        Args:
            ior (float): IOR of the material
            v_no (float): Abbe-/V-number of material

        Returns:
            tuple[int, float]: Index of material in the list, -1 if not found and offset at Fraunhofer line n_d from the found material
        """
        # get key and V-no value of material with V-no
        filtered_list = [t for t in self.parameters if abs(t[2] - ior) < 0.03 and abs(t[3] - v_no) < 0.5]
        idx = -1
        if len(filtered_list) > 0:
            idx = min(filtered_list, key = lambda t: 10*abs(t[2] - ior) + abs(t[3] - v_no))[0]
        return [idx, self.parameters[idx][2] - ior]

    def calculateIOR(self, wavelength: float, material_idx: int, offset: float) -> float:
        """Recalculates the IOR for the specified wavelength and a given material

        Args:
            wavelength (float): wavelength in µm
            material_idx (int): index of material in the parameters list
            offset (float): to be subtracted to the final IOR in order to minimize te discrepancy between database material n_d and lensfile n_d

        Returns:
            float: IOR
        """

        material = self.parameters[material_idx]
        type = material[4]
        ior = material[2]
        coeffs = material[5]
        lambda_squared = wavelength * wavelength
        match type: # check refractiveindex.info for information on the dispersion formulas
            case 1:
                # Sellmeier
                ior_squared = 1 + coeffs[0]
                for i in range(1, len(coeffs), 2):
                    ior_squared = ior_squared + (lambda_squared * coeffs[i])/(lambda_squared - coeffs[i+1]*coeffs[i+1])
                ior = sqrt(ior_squared)
            case 2:
                # Sellmeier2
                ior_squared = 1 + coeffs[0]
                for i in range(1, len(coeffs), 2):
                    ior_squared = ior_squared + (lambda_squared * coeffs[i])/(lambda_squared - coeffs[i+1])
                ior = sqrt(ior_squared)
            case 3:
                # Polynomial
                ior_squared = coeffs[0]
                for i in range(1, len(coeffs), 2):
                    ior_squared = ior_squared + coeffs[i] * pow(wavelength, coeffs[i+1])
                ior = sqrt(ior_squared)
            case 4: 
                # refractiveindex.info formula
                ior_squared = coeffs[0]
                for i in range(1, 8, 4):
                    ior_squared = ior_squared + coeffs[i] * pow(wavelength, coeffs[i+1]) / (lambda_squared - pow(coeffs[i+2], coeffs[i+3]))
                for i in range(9, len(coeffs), 2):
                    ior_squared = ior_squared + coeffs[i] * pow(wavelength, coeffs[i+1])
                ior = sqrt(ior_squared)
            case 5:
                # Cauchy (shorter polynomial without square)
                ior = coeffs[0]
                for i in range(1, len(coeffs), 2):
                    ior = ior + coeffs[i] * pow(wavelength, coeffs[i+1])
            case 6:
                # Gases
                ior = 1 + coeffs[0]
                for i in range(1, len(coeffs), 2):
                    ior = ior + coeffs[i] / (coeffs[i+1] - 1/lambda_squared)
            case 7:
                # Herzberger
                fac = 1/(lambda_squared - 0.028)
                ior = coeffs[0] + fac * coeffs[1] + fac*fac * coeffs[2] + coeffs[3] * lambda_squared + coeffs[4] * lambda_squared * lambda_squared + coeffs[5] * lambda_squared * lambda_squared * lambda_squared

        return ior - offset

glass_material_list: glass_materials = glass_materials()

pattern_image_list_created: bool = False
pattern_image_list: tuple = ()

# ------------------------------------------------------------------------
#    Initialization
# ------------------------------------------------------------------------

def init():
    """ Initializes all resource lists

    Returns:
        _type_: _description_
    """

    global cycles_settings
    global render_settings
    global output_image_settings

    global addon_directory
    global main_lens_directory
    global sensors_directory
    global pattern_directory
    global spectral_light_directory
    global spectral_sensor_directory
    global temp_render_directory

    global main_lens_manufacturer_list_data
    global main_lens_manufacturer_selected
    global main_lens_list_data
    global main_lens_list_created

    global sensor_preset_name_list
    global sensor_preset_list_data
    global sensor_size_name_list
    global sensor_size_list_data

    global spectral_light_profile_list
    global spectral_light_profile_file_list
    global spectral_sensor_profile_list
    global spectral_sensor_profile_file_list

    global glass_material_list

    global pattern_image_list_created
    global pattern_image_list


    # Read csv files containing the sensor preset data
    sensor_preset_name_list = ()
    with open(sensors_directory / 'camera_bodies.csv', newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        # Save resolution x, resolution y, sensor width and sensor height
        for row in reader:
            sensor_preset_list_data[row['Name']] = (int(row['Resolution x']), int(row['Resolution y']), float(row['Used Sensor Width (mm)']), float(row['Used Sensor Height (mm)']))
            sensor_preset_name_list = sensor_preset_name_list + ((row['Name'], row['Name'], row['Name']),)
        sensor_preset_list_data['custom'] = ()
        sensor_preset_name_list = sensor_preset_name_list + (('custom', 'custom', 'custom'),)

    # Read csv files containing the sensor size data
    sensor_size_name_list = ()
    with open(sensors_directory / 'sensor_sizes.csv', newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        # Save width x, height y and a description containing further information
        for row in reader:
            sensor_size_list_data[row['Type']] = (float(row['Width (mm)']), float(row['Height (mm)']))
            sensor_size_name_list = sensor_size_name_list + ((row['Type'], row['Type'], 'Diagonal: '+row['Diagonal (mm)']+' Aspect Ratio: '+row['AspectRatio']+' Crop Factor: '+row['CropFactor']),)
        sensor_size_list_data['custom'] = ()
        sensor_size_name_list = sensor_size_name_list + (('custom', 'custom', 'custom'),)

    # Get the lists of spectral presets for lights and sensors
    spectral_files = [f for f in listdir(spectral_light_directory) if isfile(join(spectral_light_directory, f))]
    spectral_files.sort()
    spectral_light_profile_file_list = {}
    spectral_light_profile_list = ()
    for file in spectral_files:
        separator = file.find(".csv")
        spectral_light_profile_list = spectral_light_profile_list + ((file[:separator], file[:separator], file),)
        spectral_light_profile_file_list[file[:separator]] = file

    spectral_files = [f for f in listdir(spectral_sensor_directory) if isfile(join(spectral_sensor_directory, f))]
    spectral_files.sort()

    spectral_sensor_profile_file_list = {}
    spectral_sensor_profile_list = ()
    for file in spectral_files:
        separator = file.find(".csv")
        spectral_sensor_profile_list = spectral_sensor_profile_list + ((file[:separator], file[:separator], file),)
        spectral_sensor_profile_file_list[file[:separator]] = file

    # Read csv file containing the glass material data
    glass_material_list.parameters = []
    with open(addon_directory / 'Resources'/'Materials'/'glass_materials.csv', newline='') as csvfile:
        reader = csv.DictReader(csvfile, restkey='parameters')
        for row in reader:
            glass_material_list.parameters.append((len(glass_material_list.parameters), row['Name'], float(row['n_d']), float(row['V-no']), int(row['type']), [float(x) for x in row['parameters']]))


    # Create list of pattern files. First, get all png files
    png_files = [basename(file) for file in glob.glob(join(pattern_directory, '*.png'))]
    pattern_image_list = ()
    for file in png_files:
        pattern_image_list = pattern_image_list + ((file, file, join(pattern_directory,file)),)


    # Get all folders in the lenses dir
    folders = [f for f in listdir(main_lens_directory) if isdir(join(main_lens_directory, f))]
    folders.sort()
    main_lens_manufacturer_list_data = ()
    for folder in folders:
        main_lens_manufacturer_list_data = main_lens_manufacturer_list_data + ((folder, folder, folder),)


    try:
        from pdf2image import convert_from_path
        from PIL import Image

        def convertPDFToTexture(filepath_in: str, filepath_out: str, resolution_dpi: int) -> bool:
            """To reduce the size of the resources, the included calibration patterns are stored as PDFs. With this function 
            they can be converted to PDF in order to make them usable as textures

            Args:
                filepath (str): _description_
            """

            # Convert pdf to png with the new resolution
            images = convert_from_path(filepath_in, dpi=resolution_dpi)
            images[0].save(filepath_out, 'PNG')
            
            return True
        # Check whether there are calibration patterns that have to be converted from pdf to png for texture usage
        for pdf_file in pattern_directory.glob('*.pdf'):
            # Check if a corresponding PNG file exists
            png_file = pattern_directory / (pdf_file.stem + '.png')

            if not png_file.exists():
                dpi_target = 1200
                success = False
                while not success:
                    # Convert PDF to PNG
                    try:
                        convertPDFToTexture(str(pdf_file), png_file, dpi_target)
                        break
                    except Image.DecompressionBombError as e:
                        dpi_target -= 300

    except ImportError as e:
        print('pdf2image package not available, unable to convert PDFs!')

# ------------------------------------------------------------------------
#    Main lenses and manufacturer lists getter and setter
# ------------------------------------------------------------------------

def get_main_lens_manufacturers(self, context):
    """ Getter for the current list of main lens manufacturers

    Args:
        context (_type_): _description_

    Returns:
        _type_: _description_
    """
    global main_lens_manufacturer_list_data
    return main_lens_manufacturer_list_data

def check_main_lens_manufacturer(self, context):
    """ Checks if main lens list for chosen manufacturer has been loaded. Sets a flag otherwise.

    Args:
        context (_type_): _description_
    """
    cg_resources = bpy.data.scenes[0].cg_resources

    global main_lens_manufacturer_selected
    global main_lens_list_created

    if main_lens_manufacturer_selected != cg_resources.main_lens_manufacturer_list:
        main_lens_list_created = False
        main_lens_manufacturer_selected = cg_resources.main_lens_manufacturer_list
        return

def get_main_lenses(self, context):
    """Scans the current lens manufacturer folder for lens configuration files

    Args:
        context (_type_):

    Returns:
        _type_:
    """

    cg_resources = bpy.data.scenes[0].cg_resources
    global main_lens_directory
    global main_lens_list_data
    global main_lens_list_created

    # Check if list was already created
    if (not main_lens_list_created):

        # Get all files in the manufacturer dir
        manufacturer_dir = main_lens_directory / cg_resources.main_lens_manufacturer_list
        files = [f for f in listdir(manufacturer_dir) if isfile(join(manufacturer_dir, f))]
        files.sort()

        file_list = ()
        for file in files:
            separator = file.find(".txt")

            file_list = file_list + ((file[:separator], file[:separator], file),)
        main_lens_list_created = True
        main_lens_list_data = file_list
        
    return main_lens_list_data

# ------------------------------------------------------------------------
#    Sensor presets getter and setter
# ------------------------------------------------------------------------

def get_sensor_presets(self, context):
    """ Getter for list of sensor preset names

    Args:
        context (_type_): _description_

    Returns:
        _type_: _description_
    """
    global sensor_preset_name_list
    return sensor_preset_name_list

def set_sensor_preset(self, context):
    """ Gets the selected sensor preset data and updates the sensor accordingly

    Args:
        context (_type_): _description_
    """
    cg_resources = bpy.data.scenes[0].cg_resources
    cg_sensor = bpy.data.scenes[0].cg_sensor
    cg_virt_props = bpy.data.scenes[0].cg_virt_props
    global sensor_preset_list_data

    # Get the chosen preset data
    preset = sensor_preset_list_data[cg_resources.sensor_preset_list]
    if preset == 'custom' or len(preset) == 0:
        return

    cg_virt_props.update_sensor_lists = False

    # Set the preset data
    cg_sensor.resolution_x = preset[0]
    cg_sensor.resolution_y = preset[1]
    cg_sensor.width = preset[2]
    cg_sensor.height = preset[3]

    cg_virt_props.update_sensor_lists = True
    return

def get_sensor_sizes(self, context):
    """ Getter for the list of sensor sizes

    Args:
        context (_type_): _description_

    Returns:
        _type_: _description_
    """
    global sensor_size_name_list
    return sensor_size_name_list

def set_sensor_size_preset(self, context):
    """ Gets the currently selected sensor size preset and updates the sensor accordingly

    Args:
        context (_type_): _description_
    """
    cg_sensor = bpy.data.scenes[0].cg_sensor
    cg_resources = bpy.data.scenes[0].cg_resources
    cg_virt_props = bpy.data.scenes[0].cg_virt_props
    global sensor_size_list_data

    # Get the chosen sensor size
    sensor_size = sensor_size_list_data[cg_resources.sensor_sizes_list]
    if cg_resources.sensor_sizes_list == 'custom' or len(sensor_size) == 0:
        return

    cg_virt_props.update_sensor_lists = False
        
    # Set the sensor size
    cg_sensor.width = sensor_size[0]
    cg_sensor.height = sensor_size[1]

    # Adjust resolution ratio to fit sensor size
    cg_sensor.resolution_y = int(cg_sensor.resolution_x / sensor_size[0] * sensor_size[1])

    cg_resources.sensor_preset_list = 'custom'

    cg_virt_props.update_sensor_lists = True

    return

# ------------------------------------------------------------------------
#    Spectral rendering getter
# ------------------------------------------------------------------------

def get_spectral_light_list(self,context):
    return spectral_light_profile_list

def get_spectral_sensor_list(self,context):
    return spectral_sensor_profile_list

# ------------------------------------------------------------------------
#    Resource data
# ------------------------------------------------------------------------
class resources(bpy.types.PropertyGroup):

    # ------------------------------------------------------------------------
    #    Main lens resources as properties to use with Blender GUI
    # ------------------------------------------------------------------------

    main_lens_manufacturer_list: bpy.props.EnumProperty(
        name = "",
        description = "Choose a lens manufacturer.",
        items = get_main_lens_manufacturers,
        update = check_main_lens_manufacturer
        )

    main_lens_list: bpy.props.EnumProperty(
        name = "",
        description = "Choose a lens.",
        items = get_main_lenses
        )

    # ------------------------------------------------------------------------
    #    Sensor resources as properties to use with Blender GUI
    # ------------------------------------------------------------------------

    sensor_preset_list: bpy.props.EnumProperty(
        name = "",
        description = "Choose a sensor preset.",
        items = get_sensor_presets,
        update = set_sensor_preset
        )

    sensor_sizes_list: bpy.props.EnumProperty(
        name = "",
        description = "Choose a sensor size.",
        items = get_sensor_sizes,
        update = set_sensor_size_preset
        )
    
    # ------------------------------------------------------------------------
    #    Spectral sources and sensor response profile lists
    # ------------------------------------------------------------------------

    spectral_light_list: bpy.props.EnumProperty(
        name = "",
        description = "Choose a sepctral profile for the primary light source.",
        items = get_spectral_light_list,
    )

    spectral_sensor_list: bpy.props.EnumProperty(
        name = "",
        description = "Choose a sepctral profile for the sensor.",
        items = get_spectral_sensor_list,
    )