# ------------------------------------------------------------------------
#    This file contains the operators called when clicking a GUI button
# ------------------------------------------------------------------------

import bpy
from bpy_extras.io_utils import ExportHelper, ImportHelper
import csv
import json
import numpy as np
from os import listdir, remove
from os.path import isfile, join
from pathlib import Path
import re


from .data import aperture
from .data import main_lens
from .data import mla
from .data import pattern
from .data import resources
from .data import sensor

from . import create
from . import delete
from . import camgen_io
from . import lens_math
from . import lens_measurement


from . import meta_analysis

# ------------------------------------------------------------------------
#    Camera creation operator
# ------------------------------------------------------------------------

class CAMGEN2_OT_CreateCam(bpy.types.Operator):
    """Operator to create the camera based on the GUI settings

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.createcam"
    bl_label = "Generate Camera"
    bl_description = "Generate a camera model with the specified parameters"

    def execute(self, context):

        # Set Cycles settings
        scene = bpy.data.scenes[0]
        # Set Cycles as render engine
        scene.render.engine = 'CYCLES'
        for setting in resources.cycles_settings:
            setattr(scene.cycles, setting, resources.cycles_settings[setting])

        # Set render output
        for setting in resources.render_settings:
            setattr(scene.render, setting, resources.render_settings[setting])
        for setting in resources.output_image_settings:
            setattr(scene.render.image_settings, setting, resources.output_image_settings[setting])


        cg_focus_config = scene.cg_focus_config
        cg_aperture = scene.cg_aperture
        cg_main_lens = scene.cg_main_lens
        cg_resources = scene.cg_resources
        cg_virt_props = scene.cg_virt_props

        # Delete current camera
        delete.old_camera()

        # Read main lens parameters
        cg_main_lens.reset()

        camgen_io.read_lens_file(resources.main_lens_directory 
        / cg_resources.main_lens_manufacturer_list
        / Path(cg_resources.main_lens_list + '.txt'))
        
        if cg_focus_config.focus_method != 'Static':
            cg_focus_config.focus_method = 'Static'

        # Calculate lens positions, IOR ratios and further lens data
        lens_math.process_lens_data()
        cg_virt_props.main_lens_materials_known = cg_main_lens.properties.glass_materials_known

        # Create models and apply materials
        create.create_camera()

        # Set GUI settings
        sensor.update_sensor(self, context)
        if cg_main_lens.properties.is_zoom:
            cg_main_lens.parameters.zoom = cg_main_lens.properties.zoom_focal_lengths[0].value
        main_lens.update_zoom(self, context)
        aperture.update_type(self,context)

        cg_aperture.size = cg_main_lens.parameters.surfaces[cg_main_lens.properties.aperture_idx].height
        cg_focus_config.focus_distance_main_lens = 1

        mla.update_type(self, context)
        mla.update_rotation(self, context)
        mla.update_thickness(self, context)
        mla.update_IOR(self, context)
        mla.update_ML_diameter(self, context)
        mla.update_ML_pitch(self, context)
        sensor.update_incident_angle_response(self, context)

        # Set orthographic camera as render camera
        scene.camera = bpy.data.objects['cg.Orthographic_Camera']

        # Set first 3D view as preview
        window=bpy.context.window_manager.windows[0]
        screen=window.screen
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                # override = {
                #     'window': bpy.context.window,
                #     'screen': bpy.context.screen,
                #     'area': area
                #     }
                camera_set = False
                for region in area.regions:
                    if region.type == 'WINDOW':
                        with bpy.context.temp_override(window=window, area=area, region=area.regions[7]):
                            # Set orthographic camera as view camera
                            bpy.ops.view3d.view_camera()
                            camera_set = True
                            break
                if camera_set:
                    break

        return {'FINISHED'}

# ------------------------------------------------------------------------
#    Sensor profile operator
# ------------------------------------------------------------------------

class CAMGEN2_OT_ApplySensorProfile(bpy.types.Operator):
    """Operator to apply incident angle response profile for biased sensor direction sampling

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.applysensorprofile"
    bl_label = "Apply Sensor Pforile"
    bl_description = "Apply incident angle response profile for biased directional sampling"

    def execute(self, context):
        sensor.update_incident_angle_cdf(self, context)
        return {'FINISHED'}

# ------------------------------------------------------------------------
#    Calibration pattern operators
# ------------------------------------------------------------------------

class CAMGEN2_OT_CreateCalibrationPattern(bpy.types.Operator):
    """Operator to create a calibration pattern with configurable checkerboard/siemens star texture

    Args:
        bpy (_type_): 

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.createcalibrationpattern"
    bl_label = "Generate Calibration Pattern"
    bl_description = "Generate a calibration pattern approximately located at the focus plane."

    def execute(self, context):

        # delete old pattern
        delete.old_calibration_pattern()

        # create new pattern
        create.create_calibration_pattern()

        # set position
        pattern.update_at_focus(self, context)
        pattern.update_cam_dist(self, context)

        # set pattern material properties
        pattern.update_type(self, context)
        pattern.update_parameters(self, context)

        return {'FINISHED'}

class CAMGEN2_OT_SelectCalibrationTexture(bpy.types.Operator, ImportHelper):
    """Operator used to open a file selection dialog for the user to select an image file for calibration pattern texture

    Args:
        bpy (_type_): 

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.selectcalibrationtexture"
    bl_label = "Select Calibration Pattern Texture"
    bl_description = "Select an image which is used as texture for the calibration pattern."
    filename_ext = ".jpg, .jpeg, .png, .bmp, .gif"

    def execute(self, context):
        material = bpy.data.materials.get("cg.Calibration_Pattern_Material")
        if material:
            image_node = material.node_tree.nodes['Image'].node_tree.nodes['Image Texture']
            image = bpy.data.images.load(self.filepath)
            image_node.image = image
            
            if 'cg.Calibration_Pattern' in bpy.data.objects:
                pattern_object = bpy.data.objects['cg.Calibration_Pattern']
                pattern_object.scale[2] = pattern_object.scale[1] * image.size[1]/image.size[0]
                
        return {'FINISHED'}

# ------------------------------------------------------------------------
#    Camera config save and load operations
# ------------------------------------------------------------------------

class CAMGEN2_OT_ExportConfig(bpy.types.Operator, ExportHelper):
    """Opens file dialog to chose export file and writes the camera setup to that file

    Args:
        bpy (_type_):
        ExportHelper (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.exportconfig"
    bl_label = "Save Config"
    bl_description = "Save the camera configuration."
    filename_ext = ".json"

    def execute(self, context):

        cg_focus_config = bpy.data.scenes[0].cg_focus_config
        cg_aperture = bpy.data.scenes[0].cg_aperture
        cg_main_lens = bpy.data.scenes[0].cg_main_lens
        cg_mla = bpy.data.scenes[0].cg_mla
        cg_resources = bpy.data.scenes[0].cg_resources
        cg_sensor = bpy.data.scenes[0].cg_sensor
        props = cg_main_lens.properties

        # Create dictionary of current camera settings and properties to write to json file
        camera_settings = {
            "Main Lens":{
                "Manufacturer" : cg_main_lens.description.manufacturer,
                "Model" : cg_main_lens.description.name,
                "Patch Size (mm)" : cg_main_lens.patch_size,

            },
            "Sensor" : {
                "Name" : cg_resources.sensor_preset_list,
                "Size Type" : cg_resources.sensor_sizes_list,
                "Width (mm)" : cg_sensor.width,
                "Height (mm)" : cg_sensor.height,
                "Resolution x" : cg_sensor.resolution_x,
                "Resolution y" : cg_sensor.resolution_y,
                "Exposure" : cg_sensor.exposure,
                "Flip" : cg_sensor.flip
            },
            "Main Lens Aperture" :{
                "Blade Type" : cg_aperture.type,
                "Number of Blades" : cg_aperture.blades,
                "Diameter (mm)" : cg_aperture.size,
                "f-number" : cg_aperture.f_number,
                "Rotation (degrees)" : cg_aperture.rotation
            },
            "Zoom" :{
                "Focal length (mm)" : cg_main_lens.parameters.zoom,
                "Refocus on Zoom" : cg_main_lens.parameters.zoom_refocus
            },
            "MLA" : {
                "Type" : cg_mla.parameters.type,
                "Rotation (degrees)" : cg_mla.parameters.rotation,
                "Thickness (mm)" : cg_mla.parameters.thickness,
                "IOR" : cg_mla.parameters.IOR,
                "ML Diameter (um)" : cg_mla.parameters.ML_diameter,
                "ML Pitch (um)" : cg_mla.parameters.ML_pitch,
                "Focal Length 1 (mm)" : cg_mla.parameters.f_1,
                "Focal Length 2 (mm)" : cg_mla.parameters.f_2,
                "Focal Length 3 (mm)" : cg_mla.parameters.f_3,
                "Focal Length 4 (mm)" : cg_mla.parameters.f_4,
                "Number of MLIs" : cg_mla.parameters.num_MLIs
            },
            "Spectral Tracing" : {
                "Wavelength (nm)" : cg_main_lens.parameters.spectral_wavelength
            },
            "Focus Properties" : {
                "Method" : cg_focus_config.focus_method,
                "Focus Distance (m)" : cg_focus_config.focus_distance_main_lens,
                "Distance Aperture to Sensor (mm)" : cg_focus_config.dist_main_sensor,
                "MLA Positioning Type" : cg_focus_config.MLA_position_type,
                "Distance Sensor to MLA (mm)" : cg_focus_config.dist_MLA_sensor,
                "Distance Sensor to MLA PP (mm)" : cg_focus_config.dist_MLA_H_sensor,
                "Desired Disparity (MLI ratio)" : cg_focus_config.focus_desired_disp
            },
            "Measured Properties" :{
                "Main Lens Focal Length (mm)" : props.current_focal_length,
                "H_scene (mm)" : props.H_scene,
                "H_cam (mm)" : props.H_cam,
                "Entrance Pupil (mm)" : props.entrance_pupil,
                "Entrance Pupil Radius (mm)" : props.entrance_pupil_radius,
                "Exit Pupil (mm)" : props.exit_pupil,
                "Exit Pupil Height (mm)" : props.exit_pupil_radius,
                "Pupil Magnification Paraxial" : props.pupil_magnification_paraxial,
                "Pupil Magnification" : props.pupil_magnification,
                "Working f-number" : props.working_f_number
            },
            "Variable Lens Surface Distances (mm)" : {
            }
        }

        # Add lens surface distances to dictionary
        for surface in cg_main_lens.parameters.surfaces:
            if len(surface.thickness) > 1:
                camera_settings["Variable Lens Surface Distances (mm)"][surface.name] = surface.current_thickness

        # Save data to json file
        with open(self.filepath, 'w', encoding='utf-8') as f:
            json.dump(camera_settings, f, ensure_ascii=False, indent=4)

        return {'FINISHED'}

class CAMGEN2_OT_ImportConfig(bpy.types.Operator, ImportHelper):
    """Opens file dialog to chose config file from, loads the camera config from chosen file and creates the camera

    Args:
        bpy (_type_):
        ImportHelper (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.importconfig"
    bl_label = "Load Config"
    bl_description = "Load the camera configuration."
    filename_ext = ".csv"

    def execute(self, context):

        with open(self.filepath, 'r', encoding='utf-8') as f:
            camera_settings = json.load(f)
        
        cg_focus_config = bpy.data.scenes[0].cg_focus_config
        cg_aperture = bpy.data.scenes[0].cg_aperture
        cg_main_lens = bpy.data.scenes[0].cg_main_lens
        cg_mla = bpy.data.scenes[0].cg_mla
        cg_resources = bpy.data.scenes[0].cg_resources
        cg_sensor = bpy.data.scenes[0].cg_sensor

        main_lens_manufacturer = camera_settings["Main Lens"]["Manufacturer"]
        # Search for manufacturer in list
        for manufacturer in resources.main_lens_manufacturer_list:
            if manufacturer[2] == main_lens_manufacturer:
                cg_resources.main_lens_manufacturer_list = manufacturer[0]
                resources.get_main_lenses(self, context)
                break
    
        main_lens_model = camera_settings["Main Lens"]["Model"]
        # Search for main lens model in list
        for model in resources.main_lens_list:
            if model[1] == main_lens_model:
                cg_resources.main_lens_list = model[0]
                break

        cg_main_lens.patch_size = camera_settings["Main Lens"]["Patch Size (mm)"]


        # Create camera
        bpy.ops.camgen2.createcam()

        # Set sensor
        sensor_name = camera_settings["Sensor"]["Name"]
        cg_resources.sensor_preset_list = sensor_name

        sensor_size_type = camera_settings["Sensor"]["Size Type"]
        cg_resources.sensor_sizes_list = sensor_size_type

        cg_sensor.width = camera_settings["Sensor"]["Width (mm)"]
        cg_sensor.height = camera_settings["Sensor"]["Height (mm)"]
        cg_sensor.resolution_x = camera_settings["Sensor"]["Resolution x"]
        cg_sensor.resolution_y = camera_settings["Sensor"]["Resolution y"]
        cg_sensor.exposure = camera_settings["Sensor"]["Exposure"]
        cg_sensor.flip = camera_settings["Sensor"]["Flip"]

        # Set aperture
        cg_aperture.blades = camera_settings["Main Lens Aperture"]["Number of Blades"]
        cg_aperture.size = camera_settings["Main Lens Aperture"]["Diameter (mm)"]
        cg_aperture.f_number = camera_settings["Main Lens Aperture"]["f-number"]
        cg_aperture.rotation = camera_settings["Main Lens Aperture"]["Rotation (degrees)"]

        # Set zoom
        cg_main_lens.parameters.zoom = camera_settings["Zoom"]["Focal length (mm)"]
        cg_main_lens.parameters.zoom_refocus = camera_settings["Zoom"]["Refocus on Zoom"]

        # Set MLA
        cg_mla.parameters.type = camera_settings["MLA"]["Type"]
        cg_mla.parameters.rotation = camera_settings["MLA"]["Rotation (degrees)"]
        cg_mla.parameters.thickness = camera_settings["MLA"]["Thickness (mm)"]
        cg_mla.parameters.ML_diameter = camera_settings["MLA"]["ML Diameter (um)"]
        cg_mla.parameters.ML_pitch = camera_settings["MLA"]["ML Pitch (um)"]
        cg_mla.parameters.f_1 = camera_settings["MLA"]["Focal Length 1 (mm)"]
        cg_mla.parameters.f_2 = camera_settings["MLA"]["Focal Length 2 (mm)"]
        cg_mla.parameters.f_3 = camera_settings["MLA"]["Focal Length 3 (mm)"]
        cg_mla.parameters.f_4 = camera_settings["MLA"]["Focal Length 4 (mm)"]
        cg_mla.parameters.num_MLIs = camera_settings["MLA"]["Number of MLIs"]
        
        # Set Focus
        cg_focus_config.focus_method  = camera_settings["Focus Properties"]["Method"]
        cg_focus_config.focus_distance_main_lens  = camera_settings["Focus Properties"]["Focus Distance (m)"]
        cg_focus_config.dist_main_sensor = camera_settings["Focus Properties"]["Distance Aperture to Sensor (mm)"]
        cg_focus_config.MLA_position_type = camera_settings["Focus Properties"]["MLA Positioning Type"]
        cg_focus_config.dist_MLA_sensor = camera_settings["Focus Properties"]["Distance Sensor to MLA (mm)"]

        return {'FINISHED'}

# ------------------------------------------------------------------------
#    Focus operator
# ------------------------------------------------------------------------

class CAMGEN2_OT_Configure(bpy.types.Operator):
    """Operator that starts the calculation for repositioning MLA and sensor to focus the camera onto a user-specified distance

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.configure"
    bl_label = "Configure"
    bl_description = "Reposition MLA and sensor to configure the plenoptic camera."

    def execute(self, context):
        cg_focus_config = bpy.data.scenes[0].cg_focus_config

        if cg_focus_config.MLA_position_type != 'Manual':
            focus_config.focus_distance_main_lens(self, context)

        return {'FINISHED'}

# ------------------------------------------------------------------------
#    Spectral rendering operator
# ------------------------------------------------------------------------
    
class CAMGEN2_OT_SpectralRender(bpy.types.Operator):
    """Operator that starts the calculation for repositioning MLA and sensor to focus the camera onto a user-specified distance

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.spectralrender"
    bl_label = "Spectral Rendering"
    bl_description = "Render scene with uniformly sampled wavelengths and combine the results"

    def execute(self, context):
        cg_main_lens = bpy.data.scenes[0].cg_main_lens

        # Set range of wavelengths to render
        wavelengths = range(400,801,10)

        # Set number of samples per wavelength
        samples_backup = bpy.data.scenes[0].cycles.samples
        samples = int(samples_backup / len(wavelengths))
        bpy.data.scenes[0].cycles.samples = samples

        # Backup of image output data
        format_backup = bpy.data.scenes["Scene"].render.image_settings.file_format
        bpy.data.scenes["Scene"].render.image_settings.file_format = 'OPEN_EXR'

        # Check output dir for existing images and remove these
        image_list = [f for f in listdir(resources.temp_render_directory) if (isfile(join(resources.temp_render_directory, f)) and f.endswith('.exr'))]
        for image_file in image_list:
            remove(join(resources.temp_render_directory, image_file))

        # Rendering loop
        wavelength_backup = cg_main_lens.parameters.spectral_wavelength
        for wavelength in wavelengths:
            # Set current wavelength
            cg_main_lens.parameters.spectral_wavelength = wavelength
            # Set output image name
            bpy.context.scene.render.filepath = join(resources.temp_render_directory, str(wavelength)+'.exr')
            bpy.ops.render.render(write_still = True)

        # Reset wavelength and sample number
        cg_main_lens.parameters.spectral_wavelength = wavelength_backup
        bpy.data.scenes[0].cycles.samples = samples_backup
        bpy.data.scenes["Scene"].render.image_settings.file_format = format_backup

        # Apply sensor and light profile
        bpy.ops.camgen2.applyspectralprofile('INVOKE_DEFAULT')

        return {'FINISHED'}
    
    
class CAMGEN2_OT_ApplySpectralProfile(bpy.types.Operator):
    """Operator that starts the calculation for repositioning MLA and sensor to focus the camera onto a user-specified distance

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.applyspectralprofile"
    bl_label = "Apply spectral profiles"
    bl_description = "Apply the selected light and sensor profile to create a weighted sum of the single wavelength renderings"

    def calcSpectralFactor(self, spectrum: list[tuple[float]], w_min: float, w_max: float) -> float:
        """_summary_

        Args:
            spectrum (_type_): _description_
            w_min (float): _description_
            w_max (float): _description_

        Returns:
            float: _description_
        """
        # Find position of wavelengths within discretely sampled spectrum
        i_min = -1
        i_max = -1
        for i in range(len(spectrum)):
            if w_min > spectrum[i][0]:
                i_min = i
        
        for i in range(max(0,i_min), len(spectrum)):
            if w_max > spectrum[i][0]:
                i_max = i+1

        if i_min == -1 or i_max == -1:
            return 0
        
        # Calculate integral of piecewise linear spectrum between w_min and w_max

        w_min_lower = spectrum[i_min][0]
        w_min_upper = spectrum[i_min+1][0]
        w_min_intensity = spectrum[i_min][1] + (w_min-w_min_lower)/(w_min_upper-w_min_lower) * (spectrum[i_min+1][1]-spectrum[i_min][1])
        
        w_max_lower = spectrum[i_max-1][0]
        w_max_upper = spectrum[i_max][0]
        w_max_intensity = spectrum[i_max-1][1] + (w_max-w_max_lower)/(w_max_upper-w_max_lower) * (spectrum[i_max][1]-spectrum[i_max-1][1])

        if i_min == i_max-1: # Both wavelengths in same bin
            return 0.5 * (w_min_intensity + w_max_intensity) * (w_max-w_min)
        
        w_min_integral = 0.5 * (w_min_intensity + spectrum[i_min+1][1]) * (w_min_upper-w_min)
        w_max_integral = 0.5 * (w_max_intensity + spectrum[i_max][1]) * (w_max-w_max_lower)

        result = w_min_integral + w_max_integral
        for i in range(i_min+1, i_max-1):
            result += 0.5 * (spectrum[i][1] + spectrum[i+1][1]) * (spectrum[i+1][0] - spectrum[i][0])

        return result

    def execute(self, context):

        cg_resources = bpy.data.scenes[0].cg_resources

        # Read sensor profile
        sensor_profile_path = resources.spectral_sensor_directory / resources.spectral_sensor_profile_file_list[cg_resources.spectral_sensor_list]

        # Create empty lists for R, G, and B response values
        r_response = []
        g_response = []
        b_response = []

        # Open the CSV file
        with open(sensor_profile_path, 'r') as file:
            # Create a CSV reader
            reader = csv.reader(file, delimiter=';')
            # Process each line in the CSV file
            for components in reader:
                if len(components) < 2:
                    components = re.split(',', components[0])
                try:
                    # Extract the wavelength and RGB values
                    wavelength = float(components[0])
                    r_response.append((wavelength, float(components[1])))
                    g_response.append((wavelength, float(components[2])))
                    b_response.append((wavelength, float(components[3])))
                except:
                    continue

        # Read light profile
        light_profile_path = resources.spectral_light_directory / resources.spectral_light_profile_file_list[cg_resources.spectral_light_list]
        light_spectrum = []
        # Open the CSV file
        with open(light_profile_path, 'r') as file:
            # Create a CSV reader and read every line
            reader = csv.reader(file, delimiter=';')
            for components in reader:
                if len(components) < 2:
                    components = re.split(',', components[0])
                try:
                    light_spectrum.append((float(components[0]),float(components[1])))
                except:
                    continue

        # Scan temp directory for single wavelength renderings and extract the wavelengths
        image_list = [f for f in listdir(resources.temp_render_directory) if (isfile(join(resources.temp_render_directory, f)) and f.endswith('.exr'))]
        
        if len(image_list) > 0:
            image_list.sort()

            # Extract wavelength values
            wavelengths = []
            for file in image_list:
                try:
                    wavelengths.append(float(file[:file.find('.exr')]))
                except:
                    image_list.remove(file)
                    if len(image_list) > 0:
                        continue
                    else:
                        return {'FINISHED'}

            # Load first image to create result image
            image = bpy.data.images.load(join(resources.temp_render_directory, image_list[0]))
            width, height = image.size
            result = np.zeros(np.asarray(image.pixels).shape, dtype=np.float32).reshape((-1, 4))

            light_factor_norm = 0
            r_factor_norm = 0
            g_factor_norm = 0
            b_factor_norm = 0
            
            for i in range(len(image_list)):
                
                # Load rendered image to array
                image = bpy.data.images.load(join(resources.temp_render_directory, image_list[i]))
                image_data = np.asarray(image.pixels).reshape((-1, 4))
                
                # Get wavelength range
                w = wavelengths[i]

                if i == 0:
                    w_next = wavelengths[i+1]
                    w_min = w - (w_next-w)/2
                    w_max = w + (w_next-w)/2

                elif i == len(image_list)-1:
                    w_prev = wavelengths[i-1]
                    w_min = w - (w-w_prev)/2
                    w_max = w + (w-w_prev)/2

                else:
                    w_next = wavelengths[i+1]
                    w_prev = wavelengths[i-1]
                    w_min = w - (w-w_prev)/2
                    w_max = w + (w_next-w)/2

                # Get light profile value
                light_factor = self.calcSpectralFactor(light_spectrum, w_min, w_max)
                light_factor_norm = max(light_factor_norm, light_factor)

                # Get sensor profile values
                sensor_r_factor = self.calcSpectralFactor(r_response, w_min, w_max)
                sensor_g_factor = self.calcSpectralFactor(g_response, w_min, w_max)
                sensor_b_factor = self.calcSpectralFactor(b_response, w_min, w_max)
                r_factor_norm = max(r_factor_norm, sensor_r_factor)
                g_factor_norm = max(g_factor_norm, sensor_g_factor)
                b_factor_norm = max(b_factor_norm, sensor_b_factor)

                # Add weighted image to result
                image
                result[:,0] += light_factor * sensor_r_factor * image_data[:,0]
                result[:,1] += light_factor * sensor_g_factor * image_data[:,1]
                result[:,2] += light_factor * sensor_b_factor * image_data[:,2]

            result[:,0] /= light_factor_norm * r_factor_norm
            result[:,1] /= light_factor_norm * g_factor_norm
            result[:,2] /= light_factor_norm * b_factor_norm
            result[:,3] = 1

            # Create a new image for the result
            result_image = bpy.data.images.new("Result Image", width=width, height=height, float_buffer=True)
            result_image.pixels = result.flatten().tolist()

            # Show result in existing image editor
            for area in bpy.context.screen.areas:
                if area.type == 'IMAGE_EDITOR':
                    # Found an Image Editor, setting the image to display
                    for space in area.spaces:
                        if space.type == 'IMAGE_EDITOR':
                            space.image = result_image

        return {'FINISHED'}
# ------------------------------------------------------------------------
#    Lens analysis operator
# ------------------------------------------------------------------------

class CAMGEN2_OT_AnalyzeLens(bpy.types.Operator):
    """Operator that starts the calculation of lens aberration and distortion data

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.analyzelens"
    bl_label = "Analyze lens"
    bl_description = "Start ray tracing based measurements of the lens aberrations."

    def execute(self, context):
        lens_measurement.measureAberrations()
        return {'FINISHED'}
    
class CAMGEN2_OT_EstimateApproximationError(bpy.types.Operator):
    """Operator that starts the comparative exact and approximate ray tracing to calculate the ray errors in terms of direction and positional offset

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.estimateapproximationerror"
    bl_label = "Estimate Approximation Error"
    bl_description = "Estimate error introduced by approximate lens geometry."

    def execute(self, context):
        meta_analysis.analyze_main_lens_error([0.1, 0.2, 0.3, 0.4, 0.5, 1, 2, 3, 4, 5])
        return {'FINISHED'}

class CAMGEN2_OT_MeasureMTF(bpy.types.Operator):
    """Operator that starts the MTF calculation

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.measuremtf"
    bl_label = "Measure MTF"
    bl_description = "Start ray tracing based MTF measurements."

    def execute(self, context):
        lens_measurement.measureMTF(2, [10,20,30,40,50])
        return {'FINISHED'}
    
class CAMGEN2_OT_MeasureFocusProperties(bpy.types.Operator):
    """Operator that starts focal length calculation

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.measurefocusproperties"
    bl_label = "Measure Focus Props"
    bl_description = "Start ray tracing based focus measurements."

    def execute(self, context):
        lens_measurement.measure_focus_properties()
        return {'FINISHED'}
    
class CAMGEN2_OT_GenerateLensList(bpy.types.Operator, ExportHelper):
    """Operator that loads all lenses, calculates their properties and stores them to a json file

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.generatelenslist"
    bl_label = "Generate Lens List"
    bl_description = "Generate a list of currently available main lenses and their properties."
    filename_ext = ".json"

    def execute(self, context):

        cg_focus_config = bpy.data.scenes[0].cg_focus_config
        cg_main_lens = bpy.data.scenes[0].cg_main_lens

        lens_data_collection = {}

        manu_list = resources.get_main_lens_manufacturers(self, context)
        counter = 0
        for manufacturer in manu_list:
            cg_focus_config.main_lens_manufacturer_list = manufacturer
            counter += 1

            lens_list = resources.get_main_lenses(self, context)
            lens_counter = 0
            for lens in lens_list:
                cg_focus_config.main_lens_list = lens
                lens_counter += 1
            
                try:
                    # Read main lens parameters
                    cg_main_lens.reset()
                    # Read main lens parameters
                    camgen_io.read_lens_file(resources.main_lens_directory 
                    / cg_focus_config.main_lens_manufacturer_list
                    / Path(cg_focus_config.main_lens_list + '.txt'))
                    cg_main_lens.description.name = cg_focus_config.main_lens_list
                    cg_main_lens.description.manufacturer = cg_focus_config.main_lens_manufacturer_list

                    print(cg_main_lens.description.name)

                    if not lens_math.process_lens_data():
                        continue
                
                except Exception as e:
                    print("Exception encountered")
                    continue
                
                print('Success')
                props = cg_main_lens.properties

                # Create dictionary of current camera settings and properties to write to json file
                lens_data = {
                    "Main Lens":{
                        "Manufacturer" : cg_main_lens.description.manufacturer,
                        "Model" : cg_main_lens.description.name
                    },
                    "Measured Properties" :{
                        "Main Lens Focal Length (mm)" : props.current_focal_length,
                        "H_scene (mm)" : props.H_scene,
                        "H_cam (mm)" : props.H_cam,
                        "Entrance Pupil (mm)" : props.entrance_pupil,
                        "Entrance Pupil Height (mm)" : props.entrance_pupil_radius,
                        "Exit Pupil (mm)" : props.exit_pupil,
                        "Exit Pupil Height (mm)" : props.exit_pupil_radius
                    }
                }
                lens_data_collection[len(lens_data_collection)] = lens_data

        # Store all properties to a json file
        with open(self.filepath, 'w', encoding='utf-8') as f:
            json.dump(lens_data_collection, f, ensure_ascii=False, indent=4)

        return {'FINISHED'}
    
class CAMGEN2_OT_CreateRayBundles(bpy.types.Operator, ExportHelper):
    """Operator that loads all lenses, calculates their properties and stores them to a json file

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.createraybundles"
    bl_label = "Create Ray Bundles"
    bl_description = "Perform different 2d ray tracing operations and store the resulting ray traces."
    filename_ext = ".csv"

    def execute(self, context):

        lens_math.calc_MICs(self.filepath)

        return {'FINISHED'}
    
    

class CAMGEN2_OT_RecalculateLensProperties(bpy.types.Operator):
    """Operator that recalculates lens properties based on current visible surfaces

    Args:
        bpy (_type_):

    Returns:
        _type_: Finished signal
    """
    bl_idname = "camgen2.recalculatelensproperties"
    bl_label = "Recalculate Lens Properties"
    bl_description = "Recalculate lens properties based on currently visible/active lens surfaces."

    def execute(self, context):
        # Recalculate principal planes (respect_visibility=True to only consider visible surfaces)
        if not lens_math.calc_principal_planes(respect_visibility=True):
            self.report({'WARNING'}, "Failed to calculate principal planes")
            return {'CANCELLED'}
        
        # Recalculate pupils (respect_visibility=True to only consider visible surfaces)
        if not lens_math.calc_pupils(respect_visibility=True):
            self.report({'WARNING'}, "Failed to calculate pupils")
            return {'CANCELLED'}
        
        # Recalculate depth of field
        lens_math.calc_DoF()
        
        self.report({'INFO'}, "Lens properties recalculated successfully")
        return {'FINISHED'}