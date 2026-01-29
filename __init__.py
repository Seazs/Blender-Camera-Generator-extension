# ------------------------------------------------------------------------
#    This file initializes the add-on
# ------------------------------------------------------------------------

bl_info = {
    "name" : "Camera_Generator_v2",
    "author" : "Tim Michels",
    "description" : "Generates realistic conventional or plenoptic cameras.",
    "blender" : (4, 0, 1),
    "version" : (1, 0, 0),
    "location" : "View3D",
    "warning" : "",
    "category" : "Generic"
}

import bpy

from bpy.utils import ( register_class, unregister_class )
from bpy.props import PointerProperty

from .operators import CAMGEN2_OT_CreateCam, CAMGEN2_OT_ApplySensorProfile, CAMGEN2_OT_CreateCalibrationPattern, CAMGEN2_OT_SelectCalibrationTexture, CAMGEN2_OT_ExportConfig, CAMGEN2_OT_ImportConfig, CAMGEN2_OT_Configure, CAMGEN2_OT_SpectralRender, CAMGEN2_OT_ApplySpectralProfile, CAMGEN2_OT_AnalyzeLens, CAMGEN2_OT_EstimateApproximationError ,CAMGEN2_OT_MeasureFocusProperties, CAMGEN2_OT_MeasureMTF, CAMGEN2_OT_GenerateLensList, CAMGEN2_OT_CreateRayBundles, CAMGEN2_OT_RecalculateLensProperties

from .panel import CAMGEN2_PT_Main, CAMGEN2_PT_MainLens, CAMGEN2_PT_Sensor, CAMGEN2_PT_Zoom, CAMGEN2_PT_Aperture, CAMGEN2_PT_MLA, CAMGEN2_PT_Focus, CAMGEN2_PT_AdvancedOptics, CAMGEN2_PT_CalibrationPattern, CAMGEN2_PT_LensInfo, CAMGEN2_PT_LensAnalysis, CAMGEN2_PT_IO
from .data import aperture, cam_props, focus_config, helper, lens_surface, main_lens, mla, pattern, resources, sensor


classes = (CAMGEN2_OT_CreateCam, CAMGEN2_OT_ApplySensorProfile, CAMGEN2_OT_CreateCalibrationPattern, CAMGEN2_OT_SelectCalibrationTexture, CAMGEN2_OT_ExportConfig, CAMGEN2_OT_ImportConfig, CAMGEN2_OT_Configure, CAMGEN2_OT_SpectralRender, CAMGEN2_OT_ApplySpectralProfile, CAMGEN2_OT_RecalculateLensProperties,
CAMGEN2_PT_Main, CAMGEN2_PT_MainLens, CAMGEN2_PT_Sensor, CAMGEN2_PT_Zoom, CAMGEN2_PT_Aperture, CAMGEN2_PT_MLA, CAMGEN2_PT_Focus, CAMGEN2_PT_AdvancedOptics, CAMGEN2_PT_CalibrationPattern, CAMGEN2_PT_LensInfo, CAMGEN2_PT_IO)

data_classes = (helper.float_item, helper.list_float, helper.virtual_properties, helper.component_modifiable,
                aperture.aperture,
                cam_props.camera_properties, 
                lens_surface.lens_surface,
                main_lens.description, main_lens.properties, main_lens.parameters, main_lens.main_lens,
                mla.properties, mla.parameters, mla.mla,
                pattern.pattern,
                resources.resources,
                sensor.sensor,
                focus_config.focus_config)

# Check if matplotlib is available for lens analysis operations (this is an additional dependency not installed in blender's bundled python)
matplotlib_available = True
try:
    import matplotlib.pyplot
except ModuleNotFoundError as e:
    matplotlib_available = False
# If available, add the panel and operator as classes to be registered
if matplotlib_available:
    classes = classes + (CAMGEN2_OT_AnalyzeLens, CAMGEN2_OT_EstimateApproximationError, CAMGEN2_OT_MeasureMTF, CAMGEN2_OT_MeasureFocusProperties, CAMGEN2_PT_LensAnalysis, CAMGEN2_OT_GenerateLensList, CAMGEN2_OT_CreateRayBundles)


def register():
    # Init data
    resources.init()

    # Register classes
    for cls in classes:
        register_class(cls)
    for cls in data_classes:
        register_class(cls)

    # Create properties
    bpy.types.Scene.cg_resources = PointerProperty(type = resources.resources)
    bpy.types.Scene.cg_aperture = PointerProperty(type = aperture.aperture)
    bpy.types.Scene.cg_main_lens = PointerProperty(type = main_lens.main_lens)
    bpy.types.Scene.cg_mla = PointerProperty(type = mla.mla)
    bpy.types.Scene.cg_sensor = PointerProperty(type = sensor.sensor)
    bpy.types.Scene.cg_cam_props = PointerProperty(type = cam_props.camera_properties)
    bpy.types.Scene.cg_focus_config = PointerProperty(type = focus_config.focus_config)
    bpy.types.Scene.cg_pattern = PointerProperty(type = pattern.pattern)
    bpy.types.Scene.cg_virt_props = PointerProperty(type = helper.virtual_properties)
    bpy.types.Scene.cg_modifiable = PointerProperty(type = helper.component_modifiable)

def unregister():

    # Unregister classes
    for cls in reversed(classes):
        unregister_class(cls)
    for cls in reversed(data_classes):
        unregister_class(cls)

    del bpy.types.Scene.cg_resources
    del bpy.types.Scene.cg_aperture
    del bpy.types.Scene.cg_main_lens
    del bpy.types.Scene.cg_mla
    del bpy.types.Scene.cg_sensor
    del bpy.types.Scene.cg_cam_props
    del bpy.types.Scene.cg_focus_config
    del bpy.types.Scene.cg_pattern
    del bpy.types.Scene.cg_virt_props
    del bpy.types.Scene.cg_modifiable