# ------------------------------------------------------------------------
#    This file contains functions to measure the aberrations and 
#    distortions of the created lens by rendering positional images
# ------------------------------------------------------------------------

import bpy
from dataclasses import dataclass, field
import math
#import multiprocessing as mp
import numpy as np
from os.path import join
from os import remove

from .data import resources
from . import helper
from . import delete
from . import ray_tracing as rt

# Check if matplotlib is available for lens analysis operations
matplotlib_available = True
try:
    import matplotlib.pyplot as plt
    from matplotlib.ticker import LogLocator
except ImportError as e:
    matplotlib_available = False

@dataclass
class backup_data:
    res_x: int = 0
    res_y: int = 0
    hide_diffusor: bool = False
    ortho_cam: bool = False
    border_x_min: float = 0
    border_x_max: float = 1
    render_border: bool = False
    crop_to_border: bool = True
    file_format: str = 'OPEN_EXR'
    color_mode: str = 'RGB'
    color_depth: str = '32'
    samples: int = 0
    blades: int = 12
    filepath: str = ''
    camera_object: bpy.types.Camera = None
    background_color: list[float] = field(default_factory=list)
    wavelength: float = 587.56
    pattern_type: str = '0'
    pattern_lpmm: float = 10
    pattern_angle: float = 0

def measureAberrations():
    """
    """

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_sensor = bpy.data.scenes[0].cg_sensor

    # ------------------------   Initial checks    ---------------------------

    # check, if camera is loaded
    if not 'cg.Surface_01' in bpy.data.objects:
        return


    # -------------------   Backup of current values    ----------------------

    backup = createBackup()


    # ---------------------   Create analysis setup    -----------------------

    createAnalysisSetup()


    # -----------------   Create wavelengths to analyze    -------------------

    if cg_main_lens.properties.glass_materials_known:
        wavelengths = [435.83, 486.13, 587.56, 656.27]
        spectral_line_names = ['g','F','d','C']
    else:
        wavelengths = [cg_main_lens.parameters.spectral_wavelength]
        spectral_line_names = ['d']


    # ----------------------   Measure aberrations    ------------------------

    measureSphericalAberration(100, wavelengths, spectral_line_names)
    measureAstigmatismAndDistortion(51, 29)

    # ------------------   Clean-up and restore backup    --------------------

    bpy.data.objects.remove(bpy.data.objects['cg.Analysis_Cam'])
    bpy.data.objects.remove(bpy.data.objects['cg.Emitter_Plane'])
    delete.orphan_cameras()
    delete.orphan_images()
    restoreBackup(backup)

def createBackup() -> backup_data:
    """_summary_

    Returns:
        backup_data: _description_
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_pattern = bpy.data.scenes[0].cg_pattern
    cg_sensor = bpy.data.scenes[0].cg_sensor

    data = backup_data()

    data.res_x = cg_sensor.resolution_x
    data.res_y = cg_sensor.resolution_y
    data.hide_diffusor = bpy.data.objects["cg.Diffusor_Plane"].hide_render
    data.ortho_cam = bpy.data.objects["cg.Orthographic_Camera"].hide_render
    data.border_x_min = bpy.data.scenes[0].render.border_min_x
    data.border_x_max = bpy.data.scenes[0].render.border_max_x
    data.render_border = bpy.data.scenes[0].render.use_border
    data.crop_to_border = bpy.data.scenes[0].render.use_crop_to_border
    data.file_format = bpy.context.scene.render.image_settings.file_format
    data.color_mode = bpy.context.scene.render.image_settings.color_mode
    data.color_depth = bpy.context.scene.render.image_settings.color_depth
    data.samples = bpy.context.scene.cycles.samples
    data.blades = cg_aperture.blades
    data.filepath = bpy.context.scene.render.filepath
    data.camera_object = bpy.data.scenes[0].camera
    data.background_color = bpy.data.worlds["World"].node_tree.nodes["Background"].inputs[0].default_value
    data.wavelength = cg_main_lens.parameters.spectral_wavelength
    data.pattern_type = cg_pattern.type
    data.pattern_lpmm = cg_pattern.lines_lpmm
    data.pattern_angle = cg_pattern.lines_angle

    return data

def restoreBackup(old_data: backup_data):
    """_summary_

    Args:
        data (backup_data): _description_
    """

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_pattern = bpy.data.scenes[0].cg_pattern
    cg_sensor = bpy.data.scenes[0].cg_sensor

    cg_sensor.resolution_x = old_data.res_x
    cg_sensor.resolution_y = old_data.res_y
    bpy.data.objects["cg.Diffusor_Plane"].hide_render = old_data.hide_diffusor
    bpy.data.objects["cg.Orthographic_Camera"].hide_render = old_data.ortho_cam
    bpy.data.scenes[0].render.border_min_x = old_data.border_x_min
    bpy.data.scenes[0].render.border_max_x = old_data.border_x_max
    bpy.data.scenes[0].render.use_border = old_data.render_border
    bpy.data.scenes[0].render.use_crop_to_border = old_data.crop_to_border
    bpy.context.scene.render.image_settings.file_format = old_data.file_format
    bpy.context.scene.render.image_settings.color_mode = old_data.color_mode
    bpy.context.scene.render.image_settings.color_depth = old_data.color_depth
    bpy.context.scene.cycles.samples = old_data.samples
    cg_aperture.blades = old_data.blades
    bpy.context.scene.render.filepath = old_data.filepath
    bpy.data.scenes[0].camera = old_data.camera_object
    bpy.data.worlds["World"].node_tree.nodes["Background"].inputs[0].default_value = old_data.background_color
    if cg_main_lens.properties.glass_materials_known:
        cg_main_lens.parameters.spectral_wavelength = old_data.wavelength
    cg_pattern.type = old_data.pattern_type
    cg_pattern.lines_lpmm = old_data.pattern_lpmm
    cg_pattern.lines_angle = old_data.pattern_angle

    # rotate camera model back
    bpy.data.objects["cg.Camera"].rotation_euler[0] = 0

def createAnalysisSetup():
    """_summary_
    """

    cg_aperture = bpy.data.scenes[0].cg_aperture

    # deactivate sensor, MLA and calibration pattern
    bpy.data.objects["cg.Diffusor_Plane"].hide_render = True
    bpy.data.objects["cg.Orthographic_Camera"].hide_render = True

    # create new line camera
    camera_data = bpy.data.cameras.new(name='cg.Analysis_Cam')
    camera_object = bpy.data.objects.new('cg.Analysis_Cam', camera_data)
    bpy.context.scene.collection.objects.link(camera_object)
    bpy.data.cameras['cg.Analysis_Cam'].type = 'ORTHO'
    bpy.data.cameras["cg.Analysis_Cam"].clip_start = 0.0001

    # set render camera and resolution
    bpy.data.scenes[0].camera = camera_object
    bpy.data.scenes[0].render.use_crop_to_border = True

    # create emitter plane
    bpy.ops.mesh.primitive_plane_add(rotation=(0,math.pi/2,0))
    plane = bpy.context.selected_objects[0]
    plane.name = 'cg.Emitter_Plane'
    plane.data.name = 'cg.Emitter_Plane_Mesh'

    # use emitter material
    emitter_material = bpy.data.materials["cg.Positional_Emitter_Material"]
    plane.data.materials.append(emitter_material)

    # set black environment
    bpy.data.worlds["World"].node_tree.nodes["Background"].inputs[0].default_value = [0,0,0,1]

    # set output image file paramters and number of samples
    bpy.context.scene.render.image_settings.file_format='OPEN_EXR'
    bpy.context.scene.render.image_settings.color_mode='RGB'
    bpy.context.scene.render.image_settings.color_depth='32'
    bpy.context.scene.cycles.samples = 256

    # rotate camera model to prevent problems with rays exactly hitting vertices
    bpy.data.objects["cg.Camera"].rotation_euler[0] = math.pi/180

    # set aperture blades to prevent reducing the FoV during measurements
    cg_aperture.blades = 100

def createOffAxisChiefRays(num_samples: int, position: float, wavelength: float) -> list[list[float]]:
    """_summary_

    Args:
        num_samples (int): _description_
        position (float): _description_
        wavelength (float): _description_

    Returns:
        list[list[float]]: _description_
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # position perspective camera at aperture center facing the scene
    bpy.data.cameras['cg.Analysis_Cam'].type = 'PERSP'
    bpy.data.objects['cg.Analysis_Cam'].location = [0,0,0]
    bpy.data.objects['cg.Analysis_Cam'].rotation_euler=[math.pi/2, 0, -math.pi/2]
    bpy.data.cameras['cg.Analysis_Cam'].angle = math.pi * 150 / 180  # 150 deg FoV
    bpy.data.scenes[0].render.resolution_x = num_samples
    bpy.data.scenes[0].render.resolution_y = num_samples

    # set render border
    bpy.data.scenes[0].render.border_min_x = (num_samples - 1) / (2 * num_samples)
    bpy.data.scenes[0].render.border_max_x = (num_samples + 1) / (2 * num_samples)
    bpy.data.scenes[0].render.border_min_y = 0
    bpy.data.scenes[0].render.border_max_y = 1

    # Position emitter plane at planned orthographic camera position
    bpy.data.objects['cg.Emitter_Plane'].location = [position, 0, 0]

    # Render image
    if cg_main_lens.properties.glass_materials_known:
        cg_main_lens.parameters.spectral_wavelength = wavelength
    bpy.context.scene.render.filepath = join(resources.temp_render_directory, 'chief_rays.exr')
    bpy.ops.render.render(write_still = True)

    # Load rendered image to array
    image_chief_rays = bpy.data.images.load(bpy.context.scene.render.filepath)
    data_array = np.asarray(image_chief_rays.pixels)

    # Remove image
    remove(bpy.context.scene.render.filepath)

    # Extract the relevant values, the tangential distance and the tan of chief ray angle
    CR = data_array[len(data_array) - 4 :: -4]
    tan_U = data_array[len(data_array) - 2 :: -4]
    tan_U_non_zero = np.nonzero(tan_U)
    first_non_zero = np.min(tan_U_non_zero) + 1
    last_non_zero = np.max(tan_U_non_zero) - 1

    return [CR[first_non_zero:last_non_zero], tan_U[first_non_zero:last_non_zero]]

def measureSphericalAberration(num_samples: int, wavelengths: list[float], spectral_line_names: list[str]):
    """Traces rays parallel to the optical axis into the camera to an 
        positional emitter image plane and calculates the resulting spherical 
        aberrations
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # ------------------------   Prepare camera    ---------------------------

    # set resolution of analysis camera
    bpy.data.scenes[0].render.resolution_x = num_samples
    bpy.data.scenes[0].render.resolution_y = num_samples

    # set the orthographic camera's rotation
    bpy.data.objects['cg.Analysis_Cam'].rotation_euler[0] = math.pi / 2
    bpy.data.objects['cg.Analysis_Cam'].rotation_euler[2] = math.pi / 2

    # calculate and set camera position based on the first lens' bounding box
    max_x = max(bpy.data.objects["cg.Surface_01"].bound_box[0][0], bpy.data.objects["cg.Surface_01"].bound_box[7][0]) + cg_main_lens.parameters.surfaces[0].position * 0.001
    bpy.data.objects['cg.Analysis_Cam'].location[0] = 2 * max_x

    # calculate orthographic scale to prevent tracing too many rays outside the camera
    bpy.data.cameras['cg.Analysis_Cam'].type = 'ORTHO'
    bpy.data.cameras['cg.Analysis_Cam'].ortho_scale = 0.02 * cg_main_lens.properties.entrance_pupil_radius

    # set render border
    bpy.data.scenes[0].render.use_border = True
    bpy.data.scenes[0].render.border_min_x = (num_samples + -1) / (2 * num_samples)
    bpy.data.scenes[0].render.border_max_x = (num_samples + 1) / (2 * num_samples)
    bpy.data.scenes[0].render.border_max_y = (num_samples + 1) / (2 * num_samples)

    # place emitter plane at image plane position
    bpy.data.objects['cg.Emitter_Plane'].location[0] = -0.001 * (cg_main_lens.properties.current_focal_length + cg_main_lens.properties.H_cam)

    # ----------------------   Render line images    -------------------------

    TA_list = []
    tan_U_list = []
    LA_list = []
    ray_h_list = []

    for wavelength in wavelengths:
        if cg_main_lens.properties.glass_materials_known:
            cg_main_lens.parameters.spectral_wavelength = wavelength
        bpy.context.scene.render.filepath = join(resources.temp_render_directory, 'TA_spherical.exr')
        bpy.ops.render.render(write_still = True)

        # load rendered image to array
        image_TA_spherical = bpy.data.images.load(bpy.context.scene.render.filepath)
        data_array = np.asarray(image_TA_spherical.pixels)

        # remove image
        remove(bpy.context.scene.render.filepath)

        # extract the relevant values, the tangential distance and the tan of chief ray angle
        TA = 1000 * data_array[len(data_array) - 4 :: -4]
        TA = TA[1:]
        TA_list.append(TA)

        tan_U = data_array[len(data_array) - 2 :: -4]
        tan_U = tan_U[1:]
        tan_U_list.append(tan_U)

        LA = TA / tan_U
        LA_list.append(LA)

        ray_delta = 0.5 * bpy.data.cameras['cg.Analysis_Cam'].ortho_scale / ((num_samples-1)/2 - 1)
        ray_h = np.linspace(0, ray_delta * (len(LA)-1), len(LA))
        ray_h_list.append(ray_h)

    # ------------------------   Visualize data    ---------------------------

    # TODO: analyze strange threading behaviour - plot does not open
    if matplotlib_available:
        showSphericalAberrationFig(tan_U_list, TA_list, LA_list, ray_h_list, wavelengths, spectral_line_names)
        #proc = mp.Process(target = showSphericalAberrationFig, args=(tan_U, TA, LA, ray_h))
        #proc.start()

    
def measureAstigmatismAndDistortion(num_samples: int, max_field_angle: float):
    """_summary_

    Args:
        num_samples (int): _description_
        max_field_angle (float): _description_
    """

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # calulcate chief rays via ray tracing from the aperture center into the scene
    emitter_position = -0.001 * (cg_main_lens.properties.current_focal_length + cg_main_lens.properties.H_cam)
    cam_position = 2* (max(bpy.data.objects["cg.Surface_01"].bound_box[0][0], bpy.data.objects["cg.Surface_01"].bound_box[7][0]) + cg_main_lens.parameters.surfaces[0].position * 0.001)
    chief_rays = createOffAxisChiefRays(5001, cam_position, 587.56)

    # set resolution of analysis camera
    bpy.data.scenes[0].render.resolution_x = num_samples
    bpy.data.scenes[0].render.resolution_y = num_samples

    # set camera type to orthographic camera
    bpy.data.cameras['cg.Analysis_Cam'].type = 'ORTHO'


    # get the positional emitter material node tree for switching between saggital and tangential renderings
    material_node_tree = bpy.data.materials['cg.Positional_Emitter_Material'].node_tree

    # place emitter plane at image plane position
    bpy.data.objects['cg.Emitter_Plane'].location[0] = emitter_position


    # desired rotation angle (specified in patent)
    omega_max = max_field_angle /180 * math.pi

    # reset wavelength if necessary
    if cg_main_lens.properties.glass_materials_known:
        cg_main_lens.parameters.spectral_wavelength = 587.56

    Distortion_list = []
    TF_list = []
    SF_list = []
    omega_list = []
    
    for angle_idx in range(1, 51):

        omega = angle_idx/50 * omega_max
        # find best match for omega in chief rays
        idx = np.argmin(abs(chief_rays[1] - math.tan(omega)))

        omega = math.atan(chief_rays[1][idx])
        cam_vert_position = chief_rays[0][idx]

        # save omega to list
        omega_list.append(omega / math.pi * 180.0)

        # rotate camera by omega
        bpy.data.objects['cg.Analysis_Cam'].rotation_euler[0] = math.pi / 2 - omega
        bpy.data.objects['cg.Analysis_Cam'].rotation_euler[2] = math.pi / 2
        # set new position
        bpy.data.objects['cg.Analysis_Cam'].location = [cam_position, 0, cam_vert_position]


        ###### Tangential/meridional ######

        # change emitter material
        material_node_tree.links.new(material_node_tree.nodes['Separate XYZ'].outputs['Z'],material_node_tree.nodes['tan U'].inputs[0])

        # set render border
        bpy.data.scenes[0].render.border_min_x = (num_samples - 1) / (2 * num_samples)
        bpy.data.scenes[0].render.border_max_x = (num_samples + 1) / (2 * num_samples)
        bpy.data.scenes[0].render.border_min_y = 0
        bpy.data.scenes[0].render.border_max_y = 1

        # render image for tangential/meridional astigmatism
        bpy.context.scene.render.filepath = join(resources.temp_render_directory, 'TA_astigmatism.exr')
        bpy.ops.render.render(write_still = True)

        # load rendered image to array and remove image
        image_TA_astigmatism = bpy.data.images.load(bpy.context.scene.render.filepath)
        data_array = np.asarray(image_TA_astigmatism.pixels)
        remove(bpy.context.scene.render.filepath)

        # prepare data for plotting
        chief_idx = int((num_samples-1)/2)
        TA = 1000 * data_array[len(data_array) - 4 :: -4]

        ### calculate distortion based on the chief ray ###
        image_plane_position = - (cg_main_lens.properties.current_focal_length + cg_main_lens.properties.H_cam)
        chief_ray_sensor_hit_traced = TA[chief_idx]
        chief_ray_sensor_hit_paraxial = (image_plane_position - cg_main_lens.properties.exit_pupil) * math.tan(omega)
        if chief_ray_sensor_hit_paraxial == 0:
            Distortion_list.append(0)
        else:
            if len(Distortion_list) > 0:
                Distortion_list.append((chief_ray_sensor_hit_traced / chief_ray_sensor_hit_paraxial - 1) * 100 - Distortion_list[0])
            else:
                Distortion_list.append((chief_ray_sensor_hit_traced / chief_ray_sensor_hit_paraxial - 1) * 100)

        ### continue with astigmatism ###
        tan_U = data_array[len(data_array) - 2 :: -4]
        tan_U_non_zero = np.nonzero(tan_U)

        if len(tan_U_non_zero[0]) != 0:

            first_non_zero = np.min(tan_U_non_zero) + 1
            last_non_zero = np.max(tan_U_non_zero) - 1

            idx = round((last_non_zero + first_non_zero) /2)
            idx_1 = idx-1
            idx_2 = idx+1
            TF_list.append((TA[idx_1] - TA[idx_2])/(tan_U[idx_1] - tan_U[idx_2]))

        else:
            TF_list.append(0)

        ###### Sagittal ######

        # change emitter material for horizontal tan
        material_node_tree.links.new(material_node_tree.nodes['Separate XYZ'].outputs['Y'],material_node_tree.nodes['tan U'].inputs[0])

        # Set render border for sagittal rendering
        bpy.data.scenes[0].render.border_min_y = (num_samples - 1) / (2 * num_samples)
        bpy.data.scenes[0].render.border_max_y = (num_samples + 1) / (2 * num_samples)
        bpy.data.scenes[0].render.border_min_x = 0
        bpy.data.scenes[0].render.border_max_x = 1

        # Render image for tangential/meridional astigmatism
        bpy.context.scene.render.filepath = join(resources.temp_render_directory, 'SA_astigmatism.exr')
        bpy.ops.render.render(write_still = True)

        # Load rendered image to array and remove image
        image_SA_astigmatism = bpy.data.images.load(bpy.context.scene.render.filepath)
        data_array = np.asarray(image_SA_astigmatism.pixels)
        remove(bpy.context.scene.render.filepath)

        # Prepare data for plotting
        SA = 1000 * data_array[1 :: 4]
        #SA -= SA[chief_idx]
        tan_V = data_array[2 :: 4]
        tan_V_non_zero  = np.nonzero(tan_V)

        if len(tan_V_non_zero[0]) != 0:
            first_non_zero = np.min(tan_V_non_zero) + 1
            last_non_zero = np.max(tan_V_non_zero) - 1

            idx_1 = chief_idx+1 #int((chief_idx + first_non_zero) /2)
            SF_list.append((SA[idx_1] - SA[chief_idx])/(tan_V[idx_1] - tan_V[chief_idx]))
        else:
            SF_list.append(0)
            
    Distortion_list[0] = 0

    # Visualize data - TODO: analyze strange threading behaviour - plot does not open
    if matplotlib_available:
        showDistortionFig(Distortion_list, omega_list)
        showAstigmatismFig(TF_list, SF_list, omega_list)

def measureMTF(sample_dist_on_sensor: float, lpmm_list: list[int]):
    """_summary_

    Args:
        sample_dist_on_sensor (float): _description_
        num_lines (list[int]): _description_
    """

    cg_sensor = bpy.data.scenes[0].cg_sensor
    cg_pattern = bpy.data.scenes[0].cg_pattern

    # Backup camera settings
    backup = createBackup()

    # Prepare scene for measurements
    bpy.context.scene.render.use_border = True
    bpy.context.scene.render.use_crop_to_border = True
    bpy.context.scene.render.image_settings.file_format='OPEN_EXR'
    bpy.context.scene.render.image_settings.color_mode='RGB'
    bpy.context.scene.render.image_settings.color_depth='32'
    bpy.context.scene.cycles.samples = 4096

    # Get current sensor size
    width = cg_sensor.width

    # Calculate minimum size of cropped image
    min_crop_edge_x = 5.1 / cg_sensor.resolution_x
    min_crop_edge_y = 5.1 / cg_sensor.resolution_y


    # Create arrays to save MTF values and associated sensor positions
    sensor_position = - sample_dist_on_sensor
    sensor_positions = []
    tan_MTF_values = []
    sag_MTF_values = []
    white_values = []

    # Initial sample position at the sensor center
    sample_pos_x = 0.5

    while sample_pos_x + min_crop_edge_x/2 < 1.0:

        current_tan_MTF_values = []
        current_sag_MTF_values = []

        ##### Calculate white value for normalization #####

        cg_pattern.type = 'White'
        # Set render border
        vert_size = max( sample_dist_on_sensor/(8 * width), min_crop_edge_y/2)
        bpy.context.scene.render.border_min_x = sample_pos_x - min_crop_edge_x/2
        bpy.context.scene.render.border_max_x = sample_pos_x + min_crop_edge_x/2
        bpy.context.scene.render.border_min_y = 0.5 - min_crop_edge_y/2
        bpy.context.scene.render.border_max_y = 0.5 + min_crop_edge_y/2
        # Render image
        bpy.context.scene.render.filepath = join(resources.temp_render_directory, str(sample_pos_x)+'_white.exr')
        bpy.ops.render.render(write_still = True)

        # Load image to array
        rendering = bpy.data.images.load(bpy.context.scene.render.filepath)
        data_array = np.asarray(rendering.pixels)

        # Remove image
        remove(bpy.context.scene.render.filepath)

        # Get largest white value
        white_data = data_array[0 :: 4]
        white_value = np.average(white_data)
        white_values.append(white_value)


        ##### Calculate MTF values #####

        cg_pattern.type = 'Lines'
        for lpmm in lpmm_list:
            cg_pattern.lines_lpmm = lpmm

            ##### Tangential #####

            # Set render border
            bpy.context.scene.render.border_min_x = sample_pos_x - min_crop_edge_x/2
            bpy.context.scene.render.border_max_x = sample_pos_x + min_crop_edge_x/2
            bpy.context.scene.render.border_min_y = 0.5 - vert_size
            bpy.context.scene.render.border_max_y = 0.5 + vert_size

            # Set calibration target
            cg_pattern.lines_angle = 0.0

            # Render image
            bpy.context.scene.render.filepath = join(resources.temp_render_directory, str(sample_pos_x)+'_'+str(lpmm)+'_MTF_tangential.exr')
            bpy.ops.render.render(write_still = True)

            # Load image to array
            rendering = bpy.data.images.load(bpy.context.scene.render.filepath)
            data_array = np.asarray(rendering.pixels)

            # Remove image
            remove(bpy.context.scene.render.filepath)

            # Calculate contrast/MTF value
            data_gray = data_array[0 :: 4]
            gray_avg = np.average(data_gray.reshape(-1, 5), axis=1)
            gray_max = max(gray_avg)
            gray_min = min(gray_avg)

            current_tan_MTF_values.append( (gray_max - gray_min) / white_value )

            ##### Sagittal #####

            # Set render border
            bpy.context.scene.render.border_min_x = sample_pos_x - vert_size
            bpy.context.scene.render.border_max_x = sample_pos_x + vert_size
            bpy.context.scene.render.border_min_y = 0.5 - min_crop_edge_y/2
            bpy.context.scene.render.border_max_y = 0.5 + min_crop_edge_y/2

            # Set calibration target
            cg_pattern.lines_angle = 90.0

            # Render image
            bpy.context.scene.render.filepath = join(resources.temp_render_directory, str(sample_pos_x)+'_'+str(lpmm)+'_MTF_saggital.exr')
            bpy.ops.render.render(write_still = True)

            # Load image to array
            rendering = bpy.data.images.load(bpy.context.scene.render.filepath)
            data_array = np.asarray(rendering.pixels)

            # Remove image
            remove(bpy.context.scene.render.filepath)

            # Calculate contrast/MTF value
            data_gray = data_array[0 :: 4]
            gray_avg = np.average(data_gray.reshape(5, -1), axis=0)
            gray_max = max(gray_avg)
            gray_min = min(gray_avg)

            current_sag_MTF_values.append( (gray_max - gray_min) / white_value )



        
        tan_MTF_values.append(current_tan_MTF_values)
        sag_MTF_values.append(current_sag_MTF_values)
        sensor_position += sample_dist_on_sensor
        sensor_positions.append(sensor_position)
        sample_pos_x += sample_dist_on_sensor/width

    tan_MTF_values_by_lpmm = []
    sag_MTF_values_by_lpmm = []
    for i in range(0,len(sensor_positions)):
        for j in range(0,len(lpmm_list)):
            if i == 0:
                tan_MTF_values_by_lpmm.append([tan_MTF_values[i][j]])
                sag_MTF_values_by_lpmm.append([sag_MTF_values[i][j]])
            else:
                tan_MTF_values_by_lpmm[j].append(tan_MTF_values[i][j])
                sag_MTF_values_by_lpmm[j].append(sag_MTF_values[i][j])


    showMTFFig(lpmm_list, sensor_positions, tan_MTF_values_by_lpmm, sag_MTF_values_by_lpmm)

    restoreBackup(backup)

def measureMTFSiemensStar():
    """ Renders a Siemens star pattern centered at the optical axis and calculates contrast values along different concentric circles
    """

    cg = bpy.data.scenes[0].camera_generator

    # Backup camera settings
    backup = createBackup()

    # Prepare scene for measurements
    
    bpy.context.scene.render.image_settings.file_format='OPEN_EXR'
    bpy.context.scene.render.image_settings.color_mode='RGB'
    bpy.context.scene.render.image_settings.color_depth='32'
    bpy.context.scene.cycles.samples = 4096


    #showMTFFig(lpmm_list, sensor_positions, tan_MTF_values_by_lpmm, sag_MTF_values_by_lpmm)

    restoreBackup(backup)



def showSphericalAberrationFig(tan_U: list[np.ndarray], TA: list[np.ndarray], LA: list[np.ndarray], ray_h: list[np.ndarray], wavelengths: list[float], spectral_line_names: list[str]):
    """_summary_

    Args:
        tan_U (list[np.ndarray]): _description_
        TA (list[np.ndarray]): _description_
        LA (list[np.ndarray]): _description_
        ray_h (list[np.ndarray]): _description_
        wavelengths (list[float]): _description_
        spectral_line_names (list[str]): _description_
    """

    fig, (sub_1) = plt.subplots(1, 1)

    #sub_2.set(xlabel='tan U', ylabel='TA in mm')
    #sub_2.axhline(y=0, color='k')
    #sub_2.axvline(x=0, color='k')

    sub_1.set(xlabel='LA in mm', ylabel='Ray height in mm')
    sub_1.axhline(y=0, color='k')
    sub_1.axvline(x=0, color='k')

    for i in range(0,len(wavelengths)):
        rgb_color = helper.wavelengthToRGB(wavelengths[i])
        sub_1.plot(LA[i], ray_h[i], color=rgb_color, label = spectral_line_names[i])  
        #sub_2.plot(tan_U[i], TA[i], color=rgb_color, label = spectral_line_names[i])  
    sub_1.legend(loc='lower right', borderaxespad=0.) 
    plt.show()

def showAstigmatismFig(TA: np.ndarray, SA: np.ndarray, omega: np.ndarray):
    """_summary_

    Args:
        TA (np.ndarray): _description_
        SA (np.ndarray): _description_
        omega (np.ndarray): _description_
    """
    fig, sub_1 = plt.subplots(1, 1)

    sub_1.set(xlabel='Astigmatism in mm', ylabel='Chief ray angle in degrees')
    sub_1.axhline(y=0, color='k')
    sub_1.axvline(x=0, color='k')
    sub_1.plot(TA, omega, color='r', label = 'Meridional') 
    sub_1.plot(SA, omega, color='b', label = 'Sagittal')  
    sub_1.legend(loc='lower right', borderaxespad=0.) 
    plt.show()

def showDistortionFig(Dist: np.ndarray, omega: np.ndarray):
    """_summary_

    Args:
        Dist (np.ndarray): _description_
        omega (np.ndarray): _description_
    """
    fig, sub_1 = plt.subplots(1, 1)

    sub_1.set(xlabel='Distortion in %', ylabel='Chief ray angle in degrees')
    sub_1.axhline(y=0, color='k')
    sub_1.axvline(x=0, color='k')
    sub_1.plot(Dist, omega, color='r', label = 'd') 
    sub_1.legend(loc='lower right', borderaxespad=0.) 
    plt.show()

def showMTFFig(lpmm_list: list[int], sensor_positions: list[float], tan_MTF_values: list[list[float]], Sag_MTF_values: list[list[float]]):
    """_summary_

    Args:
        lpmm_list (list[int]): _description_
        sensor_positions (list[float]): _description_
        tan_MTF_values (list[list[float]]): _description_
        Sag_MTF_values (list[list[float]]): _description_
    """

    fig, sub_1 = plt.subplots(1, 1)

    sub_1.set(xlabel='Image Height (mm)', ylabel='MTF (Rel 1.0)')
    sub_1.axhline(y=0, color='k')
    sub_1.axvline(x=0, color='k')

    colors = ['r', 'gold', 'limegreen', 'deepskyblue', 'mediumslateblue']
    counter = 0
    for lpmm in lpmm_list:
        sub_1.plot(sensor_positions, tan_MTF_values[counter], color=colors[counter], marker = 'o', label = 'Tan '+str(lpmm)+' lp/mm')
        sub_1.plot(sensor_positions, Sag_MTF_values[counter], color=colors[counter], linestyle = '--', marker = 'o', label = 'Sag '+str(lpmm)+' lp/mm')

        counter += 1

    sub_1.legend(loc='lower left', borderaxespad=0.) 
    plt.show()

def measure_focus_properties() -> bool:
    """Measures focus properties

    Returns:
        bool: _description_
    """
    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # Get principal planes
    f_main = cg_main_lens.properties.current_focal_length
    H_cam = cg_main_lens.properties.H_cam
    H_scene = cg_main_lens.properties.H_scene
    entrance_pupil = cg_main_lens.properties.entrance_pupil
    entrance_pupil_radius = cg_main_lens.properties.entrance_pupil_radius

    # Create object distances to measure the focal length for
    obj_dist_min = 1.3*max(f_main,cg_main_lens.properties.dist_first_vertex-H_scene)
    obj_dist_max = 10000
    obj_dist_step = 10
    obj_dists = []
    for i in range(0,500):
        new_dist = obj_dist_min + obj_dist_step*math.pow(1.025,i)
        if new_dist < obj_dist_max:
            obj_dists.append(new_dist)
        else:
            break
    obj_dists = np.array(obj_dists)

    # Calculate image distances according to blur spot
    dists_success = []
    img_thin = []
    img_parax = []
    img_blur = []
    img_best_visual = []
    corrected_f = []
    corrected_f_ratio = []
    corrected_f_diff = []
    num_rays = 50
    for d in obj_dists:
        current_dist = d + H_scene

        # Trace paraxial ray
        dir = [entrance_pupil-current_dist, 0.01]
        norm = math.sqrt(dir[0]*dir[0] + dir[1]*dir[1])
        input_ray = rt.ray([current_dist, 0],[dir[0]/norm,dir[1]/norm])
        success, output_ray_parax = rt.trace_ray_through_main_lens(input_ray)
        if not success:
            continue

        output_rays = []
        # Trace ray bundle
        for ray_idx in range(1, num_rays):
            dir = [entrance_pupil-current_dist, ray_idx / num_rays * entrance_pupil_radius *1.1]
            norm = math.sqrt(dir[0]*dir[0] + dir[1]*dir[1])
            input_ray = rt.ray([current_dist,0], [dir[0]/norm,dir[1]/norm])

            success, output_ray = rt.trace_ray_through_main_lens(input_ray)
            if success:
                output_rays.append(output_ray)
            else:
                break

        if len(output_rays) > 0:
            # Calculate minimum blur spot position
            pos_thin = 1 / (1/f_main - 1/d)

            img_thin.append(pos_thin)
            img_parax.append(-(output_ray_parax.p[0] + output_ray_parax.v[0] * (-output_ray_parax.p[1] / output_ray_parax.v[1])) - H_cam)
            dists_success.append(d)

            best_blur = 999999
            pos_step=-10
            best_pos = -(pos_thin + H_cam) - pos_step
            flipped = False
            current_pos = best_pos
            while abs(pos_step) > 0.001:
                current_pos += pos_step
                current_blur = 0
                for ray in output_rays:
                    new_blur = abs(ray.p[1] + ray.v[1] * (current_pos-ray.p[0]) / ray.v[0])
                    current_blur = max(current_blur, new_blur)
                if current_blur < best_blur:
                    best_blur = current_blur
                    best_pos = current_pos
                    flipped = False
                else:
                    current_pos -= pos_step

                    if not flipped:
                        pos_step *= -1
                        flipped = True
                    else:
                        pos_step /= 10
                        flipped = False
            img_blur.append(-(best_pos+H_cam))


            img_best_visual.append(img_parax[-1] + 0.531/1.5 * (img_blur[-1]-img_parax[-1]))

            corrected_f.append(1/(1/d+1/img_best_visual[-1]))
            corrected_f_ratio.append(100*(corrected_f[-1]/f_main-1))
            corrected_f_diff.append(f_main-corrected_f[-1])

    formatted_arrds = ['{:.2f}'.format(num) for num in dists_success]
    #print(formatted_arrds)
    formatted_arrdpar = ['{:.2f}'.format(num) for num in img_parax]
    #print(formatted_arrdpar)
    focus_diff = [a - b for a, b in zip(img_blur, img_parax)]
    formatted_arrd = ['{:.2f}'.format(num) for num in focus_diff]
    #print(formatted_arrd)
    formatted_arrf = ['{:.2f}'.format(num) for num in corrected_f]
    #print(formatted_arrf)
    formatted_arr = ['{:.2f}'.format(num) for num in corrected_f_ratio]
    #print(formatted_arr)


    # Visualization

    major_locator = LogLocator(base=10.0, numticks=10)
    minor_locator = LogLocator(base=10.0, subs=np.arange(1, 10)*0.1, numticks=100)

    fig, (sub_1, sub_2, sub_3) = plt.subplots(3, 1)
    fig.suptitle(cg_main_lens.description.name, fontsize=16)

    sub_1.set(ylabel='Focal plane dist (mm)')
    sub_1.set_xscale('log')
    
    sub_1.axhline(y=0, color='k')
    sub_1.axvline(x=0, color='k')
    sub_1.axvline(x=f_main, color='b', linestyle='--')
    sub_1.plot(obj_dists, img_parax, color='r', label = 'Paraxial')
    sub_1.plot(obj_dists, img_blur, color='g', label = 'Blur')
    sub_1.xaxis.set_major_locator(major_locator)
    sub_1.xaxis.set_minor_locator(minor_locator)
    sub_1.grid(which='both', linestyle='--', linewidth=0.5, alpha=0.5)
    sub_1.legend(loc='lower right', borderaxespad=0.)

    sub_2.set(ylabel='Focal plane diff (mm)')
    sub_2.set_xscale('log')
    sub_2.axhline(y=0, color='k')
    sub_2.axvline(x=0, color='k')
    sub_2.axvline(x=f_main, color='b', linestyle='--')
    sub_2.plot(obj_dists, focus_diff, color='r', label = 'd')
    sub_2.xaxis.set_major_locator(major_locator)
    sub_2.xaxis.set_minor_locator(minor_locator)
    sub_2.grid(which='both', linestyle='--', linewidth=0.5, alpha=0.5)
    #sub_2.legend(loc='lower right', borderaxespad=0.) 

    sub_3.set(xlabel='Object Distance (mm)', ylabel='(f_blur-f_parax) (mm)')
    sub_3.set_xscale('log')
    sub_3.axhline(y=0, color='k')
    sub_3.axvline(x=0, color='k')
    sub_3.axvline(x=f_main, color='b', linestyle='--')
    sub_3.text(f_main, sub_3.get_ylim()[0], 'f', ha='center', va='top', fontsize=12, color='b')
    sub_3.plot(obj_dists, corrected_f_diff, color='r', label = 'd')
    sub_3.xaxis.set_major_locator(major_locator)
    sub_3.xaxis.set_minor_locator(minor_locator)
    sub_3.grid(which='both', linestyle='--', linewidth=0.5, alpha=0.5)
    #sub_3.legend(loc='lower right', borderaxespad=0.) 
    plt.show()

    return True
