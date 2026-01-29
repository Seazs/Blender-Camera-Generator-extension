# ------------------------------------------------------------------------
#    This file specifies the add-on's GUI
# ------------------------------------------------------------------------
import bpy

# ------------------------------------------------------------------------
#    Main panel containing the subpanels
# ------------------------------------------------------------------------
class CAMGEN2_PT_Main(bpy.types.Panel):
    bl_idname = "CAMGEN2_PT_Main"
    bl_label = "Camera Generator"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "scene"
    bl_order = 999999  #Used by Blender for sorting the panels (large number means lower position)
    
    def draw(self, context):
        layout = self.layout

# ------------------------------------------------------------------------
#    Main lens panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_MainLens(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Main Lens"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    
    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.label(text="Manufacturer")
        row.prop(context.scene.cg_resources, "main_lens_manufacturer_list")
        row = layout.row()
        row.label(text="Lens")
        row.prop(context.scene.cg_resources, "main_lens_list")
        row = layout.row()
        row.label(text="Lens patch size (mm)")       
        row.prop(context.scene.cg_main_lens.parameters, "patch_size")
        row = layout.row()
        row.operator('camgen2.createcam', text="Create Camera Model")

# ------------------------------------------------------------------------
#    Sensor panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_Sensor(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Sensor"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    
    def draw(self, context):
        cg_resources = bpy.data.scenes[0].cg_resources
        cg_sensor = bpy.data.scenes[0].cg_sensor

        layout = self.layout
        row = layout.row()
        row.label(text="Preset by model")
        row.prop(context.scene.cg_resources, "sensor_preset_list")
        if cg_resources.sensor_preset_list == 'custom':
            row = layout.row()
            row.label(text="Preset sensor size")
            row.prop(context.scene.cg_resources, "sensor_sizes_list")

        row = layout.row()
        row.label(text="Sensor width (mm)")
        row.prop(context.scene.cg_sensor, "width")
        row = layout.row()
        row.label(text="Sensor height (mm)")
        row.prop(context.scene.cg_sensor, "height")
        row = layout.row()
        row.label(text="Resolution x")
        row.prop(context.scene.cg_sensor, "resolution_x")
        row = layout.row()
        row.label(text="Resolution y")
        row.prop(context.scene.cg_sensor, "resolution_y")
        row = layout.row()
        row.label(text="Exposure")
        row.prop(context.scene.cg_sensor, "exposure")
        row = layout.row()
        row.label(text="Readout Flip")
        row.prop(context.scene.cg_sensor, "flip")
        row = layout.row()
        row.label(text="Sampling Type")
        row.prop(context.scene.cg_sensor, "incident_angle_response")
        if cg_sensor.incident_angle_response == 'Biased':
            row = layout.row()
            row.operator('camgen2.applysensorprofile', text="Apply Sensor Profile")

# ------------------------------------------------------------------------
#    Zoom panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_Zoom(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Zoom"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    
    @classmethod
    def poll(self, context):
        return bpy.data.scenes[0].cg_main_lens.properties.is_zoom

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.label(text="Zoom Focal Length")
        row.prop(context.scene.cg_main_lens.parameters, "zoom")
        row = layout.row()
        row.label(text="Refocus After Zoom")
        row.prop(context.scene.cg_main_lens.parameters, "zoom_refocus")

# ------------------------------------------------------------------------
#    Aperture panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_Aperture(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Aperture"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    
    def draw(self, context):

        cg_modifiable = bpy.data.scenes[0].cg_modifiable

        layout = self.layout
        row = layout.row(align=True)
        row.label(text="Blade Type")
        row.prop(context.scene.cg_aperture, "type")
        row = layout.row(align=True)
        row.label(text="# Blades")
        row.prop(context.scene.cg_aperture, "blades")
        row = layout.row(align=True)
        row.enabled = cg_modifiable.aperture
        row.label(text="f-stop  f/")
        row.prop(context.scene.cg_aperture, "f_number")
        row = layout.row(align=True)
        row.enabled = cg_modifiable.aperture
        row.label(text="Size (mm)")
        row.prop(context.scene.cg_aperture, "size")
        row = layout.row(align=True)
        row.label(text="Rotation (°)")
        row.prop(context.scene.cg_aperture, "rotation")

# ------------------------------------------------------------------------
#    Microlens array panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_MLA(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Microlens Array"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        cg_modifiable = bpy.data.scenes[0].cg_modifiable
        cg_mla = bpy.data.scenes[0].cg_mla

        layout = self.layout
        row = layout.row()
        row.label(text="Type")
        row.prop(context.scene.cg_mla.parameters, "type")
        if cg_mla.parameters.type != 'None': # deactivate MLA
            row = layout.row()
            row.enabled = cg_modifiable.mla
            row.label(text="MLA rotation (radians)")
            row.prop(context.scene.cg_mla.parameters, "rotation")
            row = layout.row()
            row.enabled = cg_modifiable.mla
            row.label(text="MLA thickness (mm)")
            row.prop(context.scene.cg_mla.parameters, "thickness")
            row = layout.row()
            row.enabled = cg_modifiable.mla
            row.label(text="MLA IOR")
            row.prop(context.scene.cg_mla.parameters, "IOR")
            row = layout.row()
            row.enabled = cg_modifiable.mla
            row.label(text="ML diameter (µm)")
            row.prop(context.scene.cg_mla.parameters, "ML_diameter")
            row = layout.row()
            row.enabled = cg_modifiable.mla
            row.label(text="ML pitch (µm)")
            row.prop(context.scene.cg_mla.parameters, "ML_pitch")
            if cg_mla.parameters.type == 'Rect_single' or cg_mla.parameters.type == 'Hex_single':
                row = layout.row()
                row.enabled = cg_modifiable.mla
                row.label(text="ML focal length (mm)")
                row.prop(context.scene.cg_mla.parameters, "f_1")
            else:
                row = layout.row()
                row.enabled = cg_modifiable.mla
                row.label(text="ML type 1 focal length (mm)")
                row.prop(context.scene.cg_mla.parameters, "f_1")
                row = layout.row()
                row.enabled = cg_modifiable.mla
                row.label(text="ML type 2 focal length (mm)")
                row.prop(context.scene.cg_mla.parameters, "f_2")
                row = layout.row()
                row.enabled = cg_modifiable.mla
                row.label(text="ML type 3 focal length (mm)")
                row.prop(context.scene.cg_mla.parameters, "f_3")
                if cg_mla.parameters.type == 'Rect_multi':
                    row = layout.row()
                    row.label(text="ML type 4 focal length (mm)")
                    row.prop(context.scene.cg_mla.parameters, "f_4")
            row = layout.row()
            row.enabled = cg_modifiable.num_mlis
            row.label(text="Number of MLIs")
            row.prop(context.scene.cg_mla.parameters, "num_MLIs")

# ------------------------------------------------------------------------
#    Focus panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_Focus(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Focus"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    
    def draw(self, context):
        cg_focus_config = bpy.data.scenes[0].cg_focus_config
        cg_modifiable = bpy.data.scenes[0].cg_modifiable
        cg_main_lens = bpy.data.scenes[0].cg_main_lens
        cg_mla = bpy.data.scenes[0].cg_mla

        layout = self.layout

        row = layout.row()
        row.label(text="Focus Distance Reference")
        row.prop(context.scene.cg_focus_config, "focus_reference")
        if cg_main_lens.properties.is_dynamic_focus:
            row = layout.row()
            row.label(text="Focus Method")
            row.prop(context.scene.cg_focus_config, "focus_method")
        row = layout.row()
        row.label(text="Main lens focus distance (m)")
        row.prop(context.scene.cg_focus_config, "focus_distance_main_lens")
        row = layout.row()
        row.label(text="Main lens to sensor distance (mm)")
        row.prop(context.scene.cg_focus_config, "dist_main_sensor")
        if cg_mla.parameters.type != 'None': # MLA is active
            row = layout.row()
            row.label(text="MLA to sensor distance (mm)")
            row.prop(context.scene.cg_focus_config, "dist_MLA_sensor")
            row = layout.row()
            row.label(text="MLA back principal plane to sensor distance (mm)")
            row.prop(context.scene.cg_focus_config, "dist_MLA_H_sensor")
            if cg_focus_config.MLA_position_type == 'Unfocused':
                row = layout.row()
                row.label(text="Config components")
                row.prop(context.scene.cg_focus_config, "modifiable_components_SPC")
            elif cg_focus_config.MLA_position_type == 'Keplerian' or cg_focus_config.MLA_position_type == 'Galilean':
                row = layout.row()
                row.label(text="Config components")
                row.prop(context.scene.cg_focus_config, "modifiable_components_FPC")
            row = layout.row()
            row.label(text="Focus MLA in")
            row.prop(context.scene.cg_focus_config, "MLA_position_type")
            if cg_focus_config.MLA_position_type == 'Galilean' or cg_focus_config.MLA_position_type == 'Keplerian': #FPC
                row = layout.row()
                row.enabled = cg_modifiable.disparity
                row.label(text="Target Disparity")
                row.prop(context.scene.cg_focus_config, "focus_desired_disp")
                row = layout.row()
                row.label(text="Microimage Overlap")
                row.prop(context.scene.cg_focus_config, "focus_allowed_overlap")

# ------------------------------------------------------------------------
#    Spectral rendering panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_AdvancedOptics(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Advanced Optics"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_options = {'DEFAULT_CLOSED'}
    
    @classmethod
    def poll(self, context):
        return bpy.data.scenes[0].cg_main_lens.properties.glass_materials_known

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.label(text="Wavelength (nm)")
        row.prop(context.scene.cg_main_lens.parameters, "spectral_wavelength")
        row = layout.row()
        row.label(text="Glass Reflections")
        row.prop(context.scene.cg_main_lens.parameters, "fresnel_activated")
        row = layout.row()
        row.operator('camgen2.spectralrender', text="Start Spectral Rendering")
        row = layout.row()
        row.label(text="Light Preset")
        row.prop(context.scene.cg_resources, "spectral_light_list")
        row = layout.row()
        row.label(text="Sensor Preset")
        row.prop(context.scene.cg_resources, "spectral_sensor_list")
        row = layout.row()
        row.operator('camgen2.applyspectralprofile', text="Apply Profiles")

# ------------------------------------------------------------------------
#    Calibration pattern panel
# ------------------------------------------------------------------------
class CAMGEN2_PT_CalibrationPattern(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Calibration Pattern"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        cg_pattern = bpy.data.scenes[0].cg_pattern

        layout = self.layout
        row = layout.row()
        row.label(text="Pattern Type")
        row.prop(context.scene.cg_pattern, "type")
        row = layout.row()
        row.label(text="Pattern Size (cm x cm)")
        row.prop(context.scene.cg_pattern, "width")
        row.prop(context.scene.cg_pattern, "height")
        row = layout.row()
        row.label(text="Place at focus distance")
        row.prop(context.scene.cg_pattern, "at_focus")
        if not cg_pattern.at_focus:
            row = layout.row()
            row.label(text="Distance reference")
            row.prop(context.scene.cg_pattern, "cam_dist_reference")
            row = layout.row()
            row.label(text="Distance to camera (cm)")
            row.prop(context.scene.cg_pattern, "cam_dist")
        if not cg_pattern.type == 'White':
            row = layout.row()
        row.label(text="Pattern configuration")
        match cg_pattern.type:
            case 'Checkerboard':
                row = layout.row()
                row.label(text="Checker Edge Size in mm")
                row.prop(context.scene.cg_pattern, "checker_size")
            case 'Siemens Star':
                row = layout.row()
                row.label(text="Number of stripes")
                row.prop(context.scene.cg_pattern, "star_numstripes")
            case 'Lines':
                row = layout.row()
                row.label(text="Lines per mm")
                row.prop(context.scene.cg_pattern, "lines_lpmm")
                row = layout.row()
                row.label(text="Line rotation in degree")
                row.prop(context.scene.cg_pattern, "lines_angle")
            case 'Dots':
                row = layout.row()
                row.label(text="Dot Radius in mm")
                row.prop(context.scene.cg_pattern, "dots_size")
                row = layout.row()
                row.label(text="Dot Distance in mm")
                row.prop(context.scene.cg_pattern, "dots_dist")
                row = layout.row()
                row.label(text="Invert Color")
                row.prop(context.scene.cg_pattern, "dots_color")
            case 'Position':
                row = layout.row()
                row.label(text="XY Scale")
                row.prop(context.scene.cg_pattern, "positional_scale_xy")
                row = layout.row()
                row.label(text="Norm Channel Scale")
                row.prop(context.scene.cg_pattern, "positional_scale_norm")
                row = layout.row()
                row.label(text="Type")
                row.prop(context.scene.cg_pattern, "positional_type")
            case 'Image':
                row = layout.row()
                row.label(text="Available Textures")
                row.prop(context.scene.cg_pattern, "image_list")
                row = layout.row()
                row.operator('camgen2.selectcalibrationtexture', text="Select Custom Image")
        row = layout.row()
        row.operator('camgen2.createcalibrationpattern', text="Create Calibration Pattern")

# ------------------------------------------------------------------------
#    Lens info
# ------------------------------------------------------------------------
class CAMGEN2_PT_LensInfo(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Lens Info"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        cg_main_lens = bpy.data.scenes[0].cg_main_lens
        cg_cam_props = bpy.data.scenes[0].cg_cam_props
        

        layout = self.layout
        
        # Add recalculate button at the top
        row = layout.row()
        row.operator('camgen2.recalculatelensproperties', text="Recalculate Properties")
        layout.separator()
        
        row = layout.row()
        row.label(text=f"Focal Length:")
        row.label(text=f"{cg_main_lens.properties.current_focal_length:.2f} mm")
        row = layout.row()
        row.label(text=f"Working f#:")
        row.label(text=f"{cg_main_lens.properties.working_f_number:.2f}")
        row = layout.row()
        row.label(text=f"Scene-side PP:")
        row.label(text=f"{cg_main_lens.properties.H_scene:.2f} mm")
        row = layout.row()
        row.label(text=f"Cam-side PP:")
        row.label(text=f"{cg_main_lens.properties.H_cam:.2f} mm")
        row = layout.row()
        row.label(text=f"Entrance Pupil:")
        row.label(text=f"{cg_main_lens.properties.entrance_pupil:.2f} mm")
        row = layout.row()
        row.label(text=f"Entrance Pupil Radius:")
        row.label(text=f"{cg_main_lens.properties.entrance_pupil_radius:.2f} mm")
        row = layout.row()
        row.label(text=f"Exit Pupil:")
        row.label(text=f"{cg_main_lens.properties.exit_pupil:.2f} mm")
        row = layout.row()
        row.label(text=f"Exit Pupil Radius:")
        row.label(text=f"{cg_main_lens.properties.exit_pupil_radius:.2f} mm")
        row = layout.row()
        row.label(text=f"Paraxial Pupil Magnification:")
        row.label(text=f"{cg_main_lens.properties.pupil_magnification_paraxial:.2f}")
        row = layout.row()
        row.label(text=f"Pupil Magnification (Diam Ratio):")
        row.label(text=f"{cg_main_lens.properties.pupil_magnification:.2f}")
        if len(cg_cam_props.DoF_min) > 0:
            row = layout.row()
            row.label(text=f"DoF Minimum:")
            row.label(text=f"{cg_cam_props.DoF_min[0].value:.2f} mm")
        if len(cg_cam_props.DoF_max) > 0:
            row = layout.row()
            row.label(text=f"DoF Maximum:")
            row.label(text=f"{cg_cam_props.DoF_max[0].value:.2f} mm")

# ------------------------------------------------------------------------
#    Configuration IO
# ------------------------------------------------------------------------
class CAMGEN2_PT_IO(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "IO"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.operator('camgen2.importconfig', text="Load Camera")  
        row.operator('camgen2.exportconfig', text="Save Camera")  

# ------------------------------------------------------------------------
#    Lens analysis pattern panel - only shown if matplotlib is available
# ------------------------------------------------------------------------
class CAMGEN2_PT_LensAnalysis(bpy.types.Panel):
    bl_parent_id = "CAMGEN2_PT_Main"
    bl_label = "Lens Analysis"
    bl_category = "Camera Generator Addon"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.operator('camgen2.analyzelens', text="Analyze Lens")  
        row = layout.row()
        row.operator('camgen2.estimateapproximationerror', text="Estimate Approx Error")
        row = layout.row()
        row.operator('camgen2.measuremtf', text="Measure MTF")
        row = layout.row()
        row.operator('camgen2.measurefocusproperties', text="Measure Focus Properties")  
        row = layout.row()
        row.operator('camgen2.generatelenslist', text="Generate Lens List")
        row = layout.row()
        row.operator('camgen2.createraybundles', text="Create Ray Bundles")