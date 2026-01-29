# ------------------------------------------------------------------------
#    This file describes the parameters and functions for refocusing,
#    which includes assisted camera configurations
# ------------------------------------------------------------------------

import bpy
from bpy.props import FloatProperty,EnumProperty
from bpy.types import PropertyGroup
from dataclasses import dataclass 
import math

from ..helper import check_and_load_cam_data
from .. import lens_math

# ------------------------------------------------------------------------
#    Focus updates
# ------------------------------------------------------------------------

def focus_reference(self, context):
    focus_distance_main_lens(self, context)

def focus_method(self, context):
    return

def focus_distance_main_lens(self, context):
    check_and_load_cam_data(self, context)

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_pattern = bpy.data.scenes[0].cg_pattern
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if cg_focus_config.focus_method == 'Static':
        if cg_virt_props.focus_update_coupled:
            cg_virt_props.focus_update_coupled = False
            focus_distance = 1000 * cg_focus_config.focus_distance_main_lens
            if cg_focus_config.focus_reference == 'Aperture':
                focus_distance -= cg_main_lens.properties.H_scene
            cg_focus_config.dist_main_sensor = 1/(1/cg_main_lens.properties.current_focal_length - 1/focus_distance) + cg_main_lens.properties.H_cam

    else:
        focus_distance = 1000 * cg_focus_config.focus_distance_main_lens
        if cg_focus_config.focus_reference == 'PP':
            focus_distance += cg_main_lens.properties.H_scene

        cg_main_lens.calculateFocusAlpha(False, focus_distance)
        lens_math.calc_lens_positions(cg_main_lens.properties.focus_alpha)
        for surface in cg_main_lens.parameters.surfaces:
            if surface.type != 0:
                bpy.data.objects[surface.name].location[0] = 0.001 * surface.position
        lens_math.calc_principal_planes()
        lens_math.calc_pupils()
        cg_virt_props.focus_update_coupled = False
        cg_focus_config.dist_main_sensor = cg_main_lens.properties.dist_main_lens_to_sensor

    if cg_mla.parameters.type != 'None':
        auto_MLA_config(self, context)
        
    # Update calibration pattern position
    if cg_pattern.at_focus:
        focus_distance = 100 * cg_focus_config.focus_distance_main_lens
        if cg_focus_config.focus_reference == 'PP':
            focus_distance += 0.1 * cg_main_lens.properties.H_scene
        cg_pattern.cam_dist = focus_distance

    # Update effective aperture
    f = cg_main_lens.properties.current_focal_length
    d = 1000.0 * cg_focus_config.focus_distance_main_lens
    if cg_focus_config.focus_reference == 'Aperture':
        d -= cg_main_lens.properties.H_scene
    m = f/(d-f)
    cg_main_lens.properties.working_f_number = (1 + m/cg_main_lens.properties.pupil_magnification) * cg_aperture.f_number

    return

def distance_main_lens_to_sensor(self, context):

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    # Move sensor
    if 'cg.Sensor' in bpy.data.objects:
        bpy.data.objects['cg.Sensor'].location[0] = - cg_focus_config.dist_main_sensor / 1000.0
    # Move MLA
    distance_MLA_to_sensor(self, context)

    if cg_focus_config.focus_method == 'Static' and cg_virt_props.focus_update_coupled:
        cg_virt_props.focus_update_coupled = False

        focus_distance = 0.001 / (1/cg_main_lens.properties.current_focal_length  - 1/(cg_focus_config.dist_main_sensor - cg_main_lens.properties.H_cam)) 
        if cg_focus_config.focus_reference == 'Aperture':
            focus_distance += 0.001 * cg_main_lens.properties.H_scene
        cg_focus_config.focus_distance_main_lens = focus_distance

    cg_virt_props.focus_update_coupled = True

    # Calculate new DoF
    lens_math.calc_DoF()
        
    return

def MLA_position_type(self, context):
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    modifiable_components(self, context)

    if cg_focus_config.MLA_position_type != 'Manual': # Not manual
        cg_virt_props.update_dof = False
        focus_distance_main_lens(self, context)
        cg_virt_props.update_dof = True

    return

def distance_MLA_to_sensor(self, context):
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    if 'cg.MLA' in bpy.data.objects:
        bpy.data.objects['cg.MLA'].location[0] = - cg_focus_config.dist_main_sensor / 1000.0 + cg_focus_config.dist_MLA_sensor / 1000.0

    # Update MLA principal plane to sensor distance instead
    if cg_virt_props.mla_H_update_coupled:
        cg_virt_props.mla_H_update_coupled = False
        cg_focus_config.dist_MLA_H_sensor = cg_focus_config.dist_MLA_sensor - cg_mla.properties.H_back
    cg_virt_props.mla_H_update_coupled = True

    # Calculate new DoF
    lens_math.calc_DoF()

    return

def distance_MLA_H_to_sensor(self, context):
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    # Update MLA to sensor distance instead
    if cg_virt_props.mla_H_update_coupled:
        cg_virt_props.mla_H_update_coupled = False
        cg_focus_config.dist_MLA_sensor = cg_focus_config.dist_MLA_H_sensor + cg_mla.properties.H_back
    cg_virt_props.mla_H_update_coupled = True

def modifiable_components(self, context):

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_modifiable = bpy.data.scenes[0].cg_modifiable

    if cg_mla.parameters.type == 'None':
        cg_modifiable.sensor = True
        cg_modifiable.aperture = True
        cg_modifiable.mla = True
        cg_modifiable.num_mlis = True
        cg_modifiable.disparity = True

    else:

        if cg_focus_config.MLA_position_type == 'Unfocused':
            if cg_focus_config.modifiable_components_SPC == 'MLA':
                cg_modifiable.sensor = False
                cg_modifiable.aperture = False
                cg_modifiable.mla = True
                cg_modifiable.num_mlis = False
                cg_modifiable.disparity = False
            elif cg_focus_config.modifiable_components_SPC == 'Number of MLIs + Aperture':
                cg_modifiable.sensor = False
                cg_modifiable.aperture = True
                cg_modifiable.mla = False
                cg_modifiable.num_mlis = True
                cg_modifiable.disparity = False
                
        elif cg_focus_config.MLA_position_type == 'Manual':
                cg_modifiable.sensor = True
                cg_modifiable.aperture = True
                cg_modifiable.mla = True
                cg_modifiable.num_mlis = True
                cg_modifiable.disparity = True
        else:
            if cg_focus_config.modifiable_components_FPC == 'MLA + Disparity':
                cg_modifiable.sensor = False
                cg_modifiable.aperture = False
                cg_modifiable.mla = True
                cg_modifiable.num_mlis = False
                cg_modifiable.disparity = True
            elif cg_focus_config.modifiable_components_FPC == 'Disparity + Aperture':
                cg_modifiable.sensor = False
                cg_modifiable.aperture = True
                cg_modifiable.mla = False
                cg_modifiable.num_mlis = True
                cg_modifiable.disparity = True
            elif cg_focus_config.modifiable_components_FPC == 'MLA + Aperture':
                cg_modifiable.sensor = False
                cg_modifiable.aperture = True
                cg_modifiable.mla = True
                cg_modifiable.num_mlis = False
                cg_modifiable.disparity = False

def desired_disp(self, context):
    cg_modifiable = bpy.data.scenes[0].cg_modifiable
    if cg_modifiable.disparity:
        MLA_position_type(self, context)

def allowed_overlap(self, context):
    MLA_position_type(self, context)

def auto_MLA_config(self, context):

    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_aperture = bpy.data.scenes[0].cg_aperture
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_sensor = bpy.data.scenes[0].cg_sensor
    cg_virt_props = bpy.data.scenes[0].cg_virt_props

    cg_virt_props.update_dof = False
    cg_virt_props.focus_update_coupled = False

    if cg_focus_config.MLA_position_type == 'Unfocused':

        if cg_focus_config.modifiable_components_SPC == 'MLA':
            # Fixed ML pitch
            pitch = cg_mla.parameters.ML_pitch  / 1000
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Distance between MLA back plane and sensor
            b = cg_mla.parameters.f_1
            # Object distance
            o = 1000.0 * cg_focus_config.focus_distance_main_lens
            if cg_focus_config.focus_reference == 'Aperture':
                o -= cg_main_lens.properties.H_scene

            # Set MLA to sensor dist
            cg_focus_config.dist_MLA_H_sensor = b
            # Move sensor to have distance b from MLA back plane
            cg_focus_config.dist_main_sensor += b + cg_mla.parameters.thickness - cg_mla.properties.H_back
            # Recalculate number of MLI
            cg_mla.parameters.num_MLIs = cg_sensor.width / (pitch * iX / (iX + b))
            
            # Calculate main lens aperture by matching the working f-numbers, i.e.
            # N_M = (1+f_M/(M_P(o-f_M))) * f_M/h_EN = f_m/h_en = N_m
            # Note: Since ML are focused at infinity, working f-number and f-number are equal
            cg_aperture.size = cg_main_lens.properties.aperture_entrance_ratio * cg_main_lens.properties.current_focal_length / cg_mla.parameters.f_1 * cg_mla.parameters.ML_diameter / 1000 * (1 + cg_main_lens.properties.current_focal_length / (cg_main_lens.properties.pupil_magnification * (o - cg_main_lens.properties.current_focal_length)))

        elif cg_focus_config.modifiable_components_SPC == 'Number of MLIs + Aperture':
            # Metric microlens image size based on sensor width
            MLI = cg_sensor.width / cg_mla.parameters.num_MLIs
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Exit pupil height
            hx = 2 * cg_main_lens.properties.exit_pupil_radius
            # Pupil magnification
            MP = cg_main_lens.properties.pupil_magnification
            # Main lens focal length
            fM = cg_main_lens.properties.current_focal_length
            # Diameter of entrance pupil
            hEN = 2 * cg_main_lens.properties.entrance_pupil_radius
            # Object distance
            o = 1000.0 * cg_focus_config.focus_distance_main_lens
            if cg_focus_config.focus_reference == 'Aperture':
                o -= cg_main_lens.properties.H_scene

            ## 1. variant: Approximate f-number matching via exit pupil hx/iX

            # Calculate microlens pitch based on the constraints:
            # pitch / iX = MLI / (iX + b)   % MIC formation
            # hx / iX = pitch / b           % f-number matching

            # pitch = (math.sqrt(hx*(4*MLI + hx)) - hx) / 2 # ML pitch
            # b = iX*pitch/hx # distance between MLA back plane and sensor


            ## 2. variant: Working f-number matching

            # Calculate microlens pitch based on the constraints:
            # pitch / iX = MLI / (iX + b)               % MIC formation
            # (1+fM/(MP*(o-fM)))*fM/hEN = b / pitch     % working f-number matching

            pitch = 0.5*(math.sqrt(MP*hEN*iX*(o-fM)*(4*MLI*fM*(fM + MP*(o-fM)) + MP*hEN*iX*(o-fM))) - MP*hEN*iX*(o-fM))/(fM*(fM + MP*(o-fM)))

            b = pitch * (1+fM/(MP*(o-fM)))*fM/hEN

            # ML focal length equals b for SPC
            cg_mla.parameters.f_1 = b

            if cg_mla.parameters.type == 'Rect_multi':
                cg_mla.parameters.f_2 = b
                cg_mla.parameters.f_3 = b
                cg_mla.parameters.f_4 = b
            elif cg_mla.parameters.type == 'Hex_multi':
                cg_mla.parameters.f_2 = b
                cg_mla.parameters.f_3 = b

            # For simplicity assume full ML aperture
            cg_mla.parameters.ML_pitch = pitch * 1000
            cg_mla.parameters.ML_diameter = pitch * 1000
            # Set MLA to sensor dist
            cg_focus_config.dist_MLA_H_sensor = b
            # Move sensor to have distance b from MLA back plane
            cg_focus_config.dist_main_sensor += b + cg_mla.parameters.thickness - cg_mla.properties.H_back

    elif cg_focus_config.MLA_position_type == 'Galilean':
        if cg_focus_config.modifiable_components_FPC == 'MLA + Aperture':
            # Fixed ML pitch
            pitch = cg_mla.parameters.ML_pitch / 1000
            # ML focal length
            fm = cg_mla.parameters.f_1
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Exit pupil height
            hx = 2 * cg_main_lens.properties.exit_pupil_radius   

            ### Variant 1

            # # Calculate config based on the constraints:
            # # -1/a + 1/b = 1/fm                         % Thin lens equation -> keep things in focus
            # # hx / (iX-a) = pitch/b                     % f-number matching -> don't waste sensor area

            # a = iX - (fm*hx + fm*pitch + iX*pitch - math.sqrt(fm*fm*(hx+pitch)*(hx+pitch) + iX*pitch*(iX*pitch+2*fm*pitch-2*fm*hx)))/(2*pitch)
            # b = 1/(1/fm+1/a)

            ### Variant 2: Via implicit MLI size calculation based on exit pupil projection

            # # Calculate config based on the constraints:
            # # -1/a + 1/b = 1/fm                                                         % Thin lens equation -> keep things in focus
            # # pitch*(iX-a+b)/(iX-a) == pitch*(1-b*(iX-a-fm)/(fm*(iX-a)))+hx*b/(iX-a)    % MLI size based on exit pupil projection

            # a = (pitch*iX - fm*hx)/pitch
            # #iX - 0.5*(-math.sqrt(fm**2*hx**2 - 2*fm*hx*iX*pitch + 4*fm*iX*pitch**2 + iX**2*pitch**2) + fm*hx + iX*pitch)/pitch
            # b = 1/(1/fm + 1/a) # C1

            ### Variant 3: Via explicit MLI size calculation based on exit pupil projection + overlap

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                                              % Thin lens equation -> keep things in focus
            # MLI = pitch * (iX+a+b) / (iX+a)                               % MIC formation
            # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)                       % Disparity constraint for focus object
            # (1+o)*MLI = pitch*(1 - b*(iX+a-fm)/(fm*(iX+a)))+hx*b/(iX+a)   % MLI size based on exit pupil projection with overlap
            
            ol = cg_focus_config.focus_allowed_overlap

            # First solution of system with a>0: 
            # a = -0.5*iX + (fm*hx + math.sqrt((fm*hx-iX*pitch*(1+ol))**2 + 4*fm*iX*ol*pitch**2*(1+ol)))/(2*pitch*(1+ol))

            a = -0.5*iX + (fm*hx - math.sqrt((fm*hx-iX*pitch*(1+ol))**2 + 4*fm*iX*ol*pitch**2*(1+ol)))/(2*pitch*(1+ol))
            b = 1/(1/fm - 1/a) # C1

            # Set data
            cg_focus_config.dist_MLA_H_sensor = b
            cg_focus_config.dist_main_sensor += a + b + cg_mla.parameters.thickness - cg_mla.properties.H_back

            # Recalculate MLA number and disparity
            cg_mla.parameters.num_MLIs = cg_sensor.width / (pitch * (iX + a + b) / (iX + a)) # based on MIC formation
            cg_focus_config.focus_desired_disp = 1 - (1/a) * (iX-a) * (a+b) / (iX-a+b) # C3

        elif cg_focus_config.modifiable_components_FPC == 'Disparity + Aperture':
            # Metric microlens image size based on sensor width
            MLI = cg_sensor.width / cg_mla.parameters.num_MLIs
            # Target disparity in MLI diameters
            delta = cg_focus_config.focus_desired_disp
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Exit pupil height
            hx = 2 * cg_main_lens.properties.exit_pupil_radius

            ### Variant 1: f-number approximation via exit pupil

            # # Calculate config based on the constraints:
            # # -1/a + 1/b = 1/fm                         % Thin lens equation -> keep things in focus
            # # 1/a = (1-delta)/(a-b) * (iX-a+b)/(iX-a)   % Disparity constraint for focus object
            # # hx / (iX-a) = pitch/b                     % f-number matching -> don't waste sensor area
            # # MLI = pitch * (iX-a+b) / (iX-a)           % MLI size / MIC formation

            # pitch = (math.sqrt(hx*(4*MLI + hx)) - hx) / 2
            # a = iX * (MLI - pitch)/(MLI*delta)
            # b = pitch * (iX - a) / hx   # C3
            # fm = 1/(1/b - 1/a)          # C1

            ### Variant 2: Via explicit MLI size calculation based on exit pupil projection

            # # Calculate config based on the constraints:
            # # -1/a + 1/b = 1/fm                                         % Thin lens equation -> keep things in focus
            # # 1/a = (1-delta)/(a-b) * (iX-a+b)/(iX-a)                   % Disparity constraint for focus object
            # # MLI = pitch*(1 - b*(iX-a-fm)/(fm*(iX-a)))+hx*b/(iX-a)     % MLI size based on exit pupil projection
            # # MLI = pitch * (iX-a+b) / (iX-a)                           % MIC formation

            # pitch = (MLI*hx)/(MLI + hx - MLI*delta)
            # a = pitch*iX*(1 - delta)/(delta*hx)
            # b = -pitch*iX*(MLI*(1 - delta**3) - 3*MLI*delta*(1 - delta) - hx*delta*(1 - delta))/(delta*hx*hx)
            # fm = 1/(1/b - 1/a)  # C1

            ### Variant 3: Via explicit MLI size calculation based on exit pupil projection + overlap

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                                              % Thin lens equation -> keep things in focus
            # MLI = pitch * (iX+a+b) / (iX+a)                               % MIC formation
            # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)                       % Disparity constraint for focus object
            # (1+o)*MLI = pitch*(1 - b*(iX+a-fm)/(fm*(iX+a)))+hx*b/(iX+a)   % MLI size based on exit pupil projection with overlap
            
            ol = cg_focus_config.focus_allowed_overlap
            delta *= -1

            denom = (MLI + hx + MLI*delta + MLI*ol)
            if denom == 0:
                return

            pitch = (MLI*hx)/denom
            a = pitch*iX*(1 + delta + ol)/(delta*hx) # Invert later since a<0
            b = MLI*(iX+a)/pitch - iX - a # C2
            fm = 1/(1/a + 1/b)  # C1

            # Calculate focal lengths for multi-focus MLA
            if cg_mla.parameters.type == 'Hex_multi' or cg_mla.parameters.type == 'Rect_multi':
                
                CoC = math.sqrt(2)*cg_sensor.width / cg_sensor.resolution_x
            
                # Calculate b_m+ and b_m- and resulting a_m+ and a_M- for microlens type 1
                b_m_pos = b * pitch / (CoC + pitch)
                b_m_neg = b * pitch / (pitch - CoC)
                a_m_pos = 1/(1/fm - 1/b_m_pos)
                a_m_neg = 1/(1/fm - 1/b_m_neg)

                # Set ML type 2 to have a_m_neg at type 1's a_m_pos
                cg_mla.parameters.f_2 = 1/(1/a_m_pos + 1/b_m_neg)

                # Set ML type 3 to have a_m_pos at type 1's a_m_neg
                cg_mla.parameters.f_3 = 1/(1/a_m_neg + 1/b_m_pos)
            
            # Set properties
            cg_mla.parameters.f_1 = fm
            cg_mla.parameters.f_4 = fm
            cg_mla.parameters.ML_pitch = pitch * 1000
            cg_mla.parameters.ML_diameter = pitch * 1000
            cg_focus_config.dist_MLA_H_sensor = b
            cg_focus_config.dist_main_sensor += a + b + cg_mla.parameters.thickness - cg_mla.properties.H_back

        elif cg_focus_config.modifiable_components_FPC == 'MLA + Disparity':
            # Fixed ML pitch
            pitch = cg_mla.parameters.ML_pitch / 1000
            # ML focal length
            fm = cg_mla.parameters.f_1
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Target disparity in MLI diameters
            delta = cg_focus_config.focus_desired_disp

            ### Variant 1: f-number approximation via exit pupil

            # # Calculate config based on the constraints:
            # # -1/a + 1/b = 1/fm                          % Thin lens equation -> keep things in focus
            # # 1/a = (1-delta)/(a-b) * (iX-a+b)/(iX-a)   % Disparity constraint for focus object
            # # hx / (iX-a) = pitch/b                     % f-number matching -> don't waste sensor area

            # # Note: There is an untested 2nd solution given by switching the sign of the sqrt in the following term
            # a = (iX - math.sqrt(iX*(4*fm*(delta-1)/delta + iX)))/2
            # b = 1/(1/fm + 1/a)          # C1
            # hx = (iX-a) * pitch / b     # C3

            ### Variant 2: Via explicit MLI size calculation based on exit pupil projection

            # # Calculate config based on the constraints:
            # # -1/a + 1/b = 1/fm                                                             % Thin lens equation -> keep things in focus
            # # 1/a = (1-delta)/(a-b) * (iX-a+b)/(iX-a)                                       % Disparity constraint for focus object
            # # pitch * (iX-a+b) / (iX-a) = pitch*(1 - b*(iX-a-fm)/(fm*(iX-a)))+hx*b/(iX-a)   % MLI size based on exit pupil projection

            # a = iX - 0.5*(math.sqrt(delta*iX*(4*delta*fm - 4*fm + delta*iX)) + delta*iX)/delta
            # b = -fm*(delta*(iX - a) - iX)/(iX + delta*fm)
            # hx = pitch*(iX - a)/fm

            ### Variant 3: Via explicit MLI size calculation based on exit pupil projection + overlap

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                                              % Thin lens equation -> keep things in focus
            # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)                       % Disparity constraint for focus object
            # (1+o)*pitch * (iX+a+b) / (iX+a) = pitch*(1 - b*(iX+a-fm)/(fm*(iX+a)))+hx*b/(iX+a)   % MLI size based on exit pupil projection with overlap

            ol = cg_focus_config.focus_allowed_overlap
            delta *= -1

            check = iX*(4*fm + 4*delta*fm + delta*iX)
            if check > 0:
                return

            a =  -0.5*iX + 0.5*math.sqrt(check/delta)

            b = 1/(1/fm-1/a) # C1
            hx = pitch*((1+ol)*(iX+a+b)/b - (iX+a)/b + (iX+a-fm)/fm) # C24

            # Calculate aperture scaling from hx - TODO: implement bounds
            aperture_scaling = hx / (2 * cg_main_lens.properties.exit_pupil_radius)

            # Set parameters
            cg_aperture.size = aperture_scaling * cg_aperture.size
            cg_focus_config.dist_MLA_H_sensor = b
            cg_focus_config.dist_main_sensor += a + b + cg_mla.parameters.thickness - cg_mla.properties.H_back

            # Recalculate ML number
            cg_mla.parameters.num_MLIs = cg_sensor.width / (pitch * (iX + a + b) / (iX + a))
        
    elif cg_focus_config.MLA_position_type == 'Keplerian':
        if cg_focus_config.modifiable_components_FPC == 'MLA + Aperture':
            # Fixed ML pitch
            pitch = cg_mla.parameters.ML_pitch / 1000
            # ML focal length
            fm = cg_mla.parameters.f_1
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Exit pupil height
            hx = 2 * cg_main_lens.properties.exit_pupil_radius   

            ### Variant 1: f-number approximation via exit pupil

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                         % Thin lens equation -> keep things in focus
            # hx / (iX+a) = pitch/b                     % f-number matching -> don't waste sensor area

            # Note: There is an untested 2nd solution given by switching the sign of the sqrt in the following term
            #a = (fm*hx + fm*pitch + iX*pitch + math.sqrt(fm*fm*(hx+pitch)*(hx+pitch) + iX*pitch*(iX*pitch+2*fm*pitch-2*fm*hx)))/(2*pitch) - iX

            ### Variant 2: Via working f-number matching

            # # Pupil magnification
            # MP = cg_main_lens.properties.pupil_magnification
            # # Main lens focal length
            # fM = cg_main_lens.properties.current_focal_length
            # # Diameter of entrance pupil
            # hEN = 2 * cg_main_lens.properties.entrance_pupil_radius
            # # Object distance
            # o = 1000.0 * cg_focus_config.focus_distance_main_lens
            # if cg_focus_config.focus_reference == 'Aperture':
            #     o -= cg_main_lens.properties.H_scene

            # # Calculate config based on the constraints:
            # # 1/a + 1/b = 1/fm                                  % Thin lens equation -> keep things in focus
            # # (1+fM/(MP*(o-fM)))*fM/hEN == (1+fm/(a-fm))*fm/p   % Working f-number matching -> don't waste sensor area

            # a = pitch*fM*fm*(fM + MP*(o-fM))/(fM*fM*pitch + MP*(o-fM)*(fM*pitch - fm*hEN))
            # b = 1/(1/fm - 1/a) # Thin lens equation


            ### Variant 3: Via implicit MLI size calculation based on exit pupil

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                                                              % Thin lens equation -> keep things in focus
            # pitch * (iX+a+b) / (iX+a) = pitch*(b*(iX+a-fm)/(fm*(iX+a)) - 1)+hx*b/(iX+a)   % MLI size based on exit pupil projection

            # a = 0.5*(fm*hx + math.sqrt(fm**2*hx**2 - 2*fm*hx*iX*pitch + 8*fm*iX*pitch**2 + iX**2*pitch**2) + 3*iX*pitch)/pitch - 2*iX
            # b = 1/(1/fm - 1/a) # C1

            # with overlap (1+ol)* on left side of C2
            ol = cg_focus_config.focus_allowed_overlap

            a = -0.5*iX + (fm*hx + math.sqrt((fm*hx-iX*pitch*(1+ol))**2 + 4*fm*iX*pitch**2*(1+ol)*(2+ol)))/(2*pitch*(1+ol))
            b = 1/(1/fm - 1/a) # C1

            # Set data
            cg_focus_config.dist_MLA_H_sensor = b
            cg_focus_config.dist_main_sensor += a + b + cg_mla.parameters.thickness - cg_mla.properties.H_back

            # Recalculate MLA number and disparity
            cg_mla.parameters.num_MLIs = cg_sensor.width / (pitch * (iX + a + b) / (iX + b))
            cg_focus_config.focus_desired_disp = (1/a) * (iX+a) * (a+b) / (iX+a+b) - 1

        elif cg_focus_config.modifiable_components_FPC == 'Disparity + Aperture':
            # Metric microlens image size based on sensor width
            MLI = cg_sensor.width / cg_mla.parameters.num_MLIs
            # Target disparity in MLI diameters
            delta = cg_focus_config.focus_desired_disp
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Exit pupil height
            hx = 2 * cg_main_lens.properties.exit_pupil_radius

            ### Variant 1: f-number approximation via exit pupil

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                          % Thin lens equation -> keep things in focus
            # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)   % Disparity constraint for focus object
            # hx / (iX+a) = pitch/b                     % f-number matching -> don't waste sensor area
            # MLI = pitch * (iX+a+b) / (iX+a)           % MLI size / MIC formation

            #pitch = (math.sqrt(hx*(4*MLI + hx)) - hx) / 2
            #a = iX * (MLI - pitch) / (MLI * delta)
            #b = pitch * (iX + a) / hx   # C3
            #fm = 1/(1/a + 1/b)          # C1

            ### Variant 2: Via working f-number matching

            # # Pupil magnification
            # MP = cg_main_lens.properties.pupil_magnification
            # # Main lens focal length
            # fM = cg_main_lens.properties.current_focal_length
            # # Diameter of entrance pupil
            # hEN = 2 * cg_main_lens.properties.entrance_pupil_radius
            # # Object distance
            # o = 1000.0 * cg_focus_config.focus_distance_main_lens
            # if cg_focus_config.focus_reference == 'Aperture':
            #     o -= cg_main_lens.properties.H_scene

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                                  % Thin lens equation -> keep things in focus
            # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)           % Disparity constraint for focus object
            # (1+fM/(MP*(o-fM)))*fM/hEN == (1+fm/(a-fm))*fm/p   % Working f-number matching -> don't waste sensor area
            # MLI = pitch * (iX+a+b) / (iX+a)                   % MLI size / MIC formation

            # m = MP*(o-fM)
            # pitch = 0.5*(MLI*math.sqrt(delta*hEN*iX*m*(4*MLI*fM*(1+delta)*(fM + m) + delta*hEN*iX*m)) - MLI*hEN*iX*(2+delta)*m)/(MLI*delta*fM*(fM + m) - hEN*iX*m)

            # a = iX * (MLI - pitch)/(MLI * delta)
            # b = MLI*(iX+a)/pitch-iX-a   # C4
            # fm = 1/(1/a + 1/b)          # C1


            ### Variant 3: Via explicit MLI size calculation based on exit pupil

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                                          % Thin lens equation -> keep things in focus
            # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)                   % Disparity constraint for focus object
            # MLI = pitch*(b*(iX+a-fm)/(fm*(iX+a)) - 1)+hx*b/(iX+a)     % MLI size based on exit pupil projection
            # MLI = pitch * (iX+a+b) / (iX+a)                           % MIC formation

            # pitch = (MLI*hx)/(MLI + hx - MLI*delta)
            # a = pitch*iX*(1-delta)/(delta*hx)
            # b = a*(- MLI*delta**2 + MLI + hx*delta)/hx
            # fm = 1/(1/a + 1/b)  # C1

            # with overlap (1+ol)* on left side of C3
            ol = cg_focus_config.focus_allowed_overlap

            denom = (MLI + hx - MLI*delta + MLI*ol)
            if denom == 0:
                return

            pitch = (MLI*hx)/denom
            a = pitch*iX*(1 - delta + ol)/(delta*hx)
            b = MLI*(iX+a)/pitch - iX - a # C4
            fm = 1/(1/a + 1/b)  # C1

            ### Variant 4: Working f-number at adjusted object distance o2 = fM*dMm/*(dMm-fM)

            # pitch = (0.5*(MLI*(MP^2*delta^2*fM^2*hen^2 + 2*MP^2*delta^2*fM*hEN*hen*iX + MP^2*delta^2*hEN^2*iX^2 + 4*MP^2*delta*fM*hEN*hen*iX + 2*MP*X*delta^2*fM*hen^2 + 2*MP*X*delta^2*hEN*hen*iX + 4*MP*X*delta*hEN*hen*iX - 2*MP*delta^2*fM^2*hen^2 - 2*MP*delta^2*fM*hEN*hen*iX + 2*MP*delta^2*fM*hen^2*iX + 2*MP*delta^2*hEN*hen*iX^2 - 4*MP*delta*fM*hEN*hen*iX + 2*MP*delta*fM*hen^2*iX + 2*MP*delta*hEN*hen*iX^2 + X^2*delta^2*hen^2 - 2*X*delta^2*fM*hen^2 + 2*X*delta^2*hen^2*iX + 2*X*delta*hen^2*iX + delta^2*fM^2*hen^2 - 2*delta^2*fM*hen^2*iX + delta^2*hen^2*iX^2 - 2*delta*fM*hen^2*iX + 2*delta*hen^2*iX^2 + hen^2*iX^2)^(1/2) + MLI*hen*iX + 2*MLI*MP*hEN*iX + MLI*X*delta*hen - MLI*delta*fM*hen + MLI*delta*hen*iX + MLI*MP*delta*fM*hen + MLI*MP*delta*hEN*iX))/(hen*iX + MP*hEN*iX)

            # a = (MLI*iX - (0.5*iX*(MLI*(MP^2*delta^2*fM^2*hen^2 + 2*MP^2*delta^2*fM*hEN*hen*iX + MP^2*delta^2*hEN^2*iX^2 + 4*MP^2*delta*fM*hEN*hen*iX + 2*MP*X*delta^2*fM*hen^2 + 2*MP*X*delta^2*hEN*hen*iX + 4*MP*X*delta*hEN*hen*iX - 2*MP*delta^2*fM^2*hen^2 - 2*MP*delta^2*fM*hEN*hen*iX + 2*MP*delta^2*fM*hen^2*iX + 2*MP*delta^2*hEN*hen*iX^2 - 4*MP*delta*fM*hEN*hen*iX + 2*MP*delta*fM*hen^2*iX + 2*MP*delta*hEN*hen*iX^2 + X^2*delta^2*hen^2 - 2*X*delta^2*fM*hen^2 + 2*X*delta^2*hen^2*iX + 2*X*delta*hen^2*iX + delta^2*fM^2*hen^2 - 2*delta^2*fM*hen^2*iX + delta^2*hen^2*iX^2 - 2*delta*fM*hen^2*iX + 2*delta*hen^2*iX^2 + hen^2*iX^2)^(1/2) + MLI*hen*iX + 2*MLI*MP*hEN*iX + MLI*X*delta*hen - MLI*delta*fM*hen + MLI*delta*hen*iX + MLI*MP*delta*fM*hen + MLI*MP*delta*hEN*iX))/(hen*iX + MP*hEN*iX))/(MLI*delta)

            # b = MLI*(iX+a)/pitch - iX - a # C4
            # fm = 1/(1/a + 1/b)  # C1



            # Calculate focal lengths for multi-focus MLA
            if cg_mla.parameters.type == 'Hex_multi' or cg_mla.parameters.type == 'Rect_multi':

                CoC = math.sqrt(2)*cg_sensor.width / cg_sensor.resolution_x
            
                # Calculate b_m+ and b_m- and resulting a_m+ and a_M- for microlens type 1
                b_m_pos = b * pitch / (CoC + pitch)
                b_m_neg = b * pitch / (pitch - CoC)
                a_m_pos = 1/(1/fm - 1/b_m_pos)
                a_m_neg = 1/(1/fm - 1/b_m_neg)

                # Set ML type 2 to have a_m_neg at type 1's a_m_pos
                cg_mla.parameters.f_2 = 1/(1/a_m_pos + 1/b_m_neg)

                # Set ML type 3 to have a_m_pos at type 1's a_m_neg
                cg_mla.parameters.f_3 = 1/(1/a_m_neg + 1/b_m_pos)

            # Set parameters
            cg_mla.parameters.f_1 = fm
            cg_mla.parameters.f_4 = fm
            cg_mla.parameters.ML_pitch = pitch * 1000
            cg_mla.parameters.ML_diameter = pitch * 1000
            cg_focus_config.dist_MLA_H_sensor = b
            cg_focus_config.dist_main_sensor += a + b + cg_mla.parameters.thickness - cg_mla.properties.H_back

        elif cg_focus_config.modifiable_components_FPC == 'MLA + Disparity':

            # Fixed ML pitch
            pitch = cg_mla.parameters.ML_pitch / 1000
            # ML focal length
            fm = cg_mla.parameters.f_1
            # Distance between focus plane and exit pupil
            iX = cg_focus_config.dist_main_sensor - cg_main_lens.properties.exit_pupil
            # Target disparity in MLI diameters
            delta = cg_focus_config.focus_desired_disp

            ### Variant 1

            # # Calculate config based on the constraints:
            # # 1/a + 1/b = 1/fm                          % Thin lens equation -> keep things in focus
            # # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)   % Disparity constraint for focus object
            # # hx / (iX+a) = pitch/b                     % f-number matching -> don't waste sensor area

            # # Note: There is an untested 2nd solution given by switching the sign of the sqrt in the following term
            # a = (- iX + math.sqrt(iX*(4*fm*(1+delta)/delta + iX)))/2
            # b = 1/(1/fm - 1/a)          # C1
            # hx = (iX+a) * pitch / b     # C3

            ### Variant 2: Via implicit MLI size calculation based on exit pupil

            # Calculate config based on the constraints:
            # 1/a + 1/b = 1/fm                                                              % Thin lens equation -> keep things in focus
            # 1/a = (1+delta)/(a+b) * (iX+a+b)/(iX+a)                                       % Disparity constraint for focus object
            # pitch * (iX+a+b) / (iX+a) = pitch*(b*(iX+a-fm)/(fm*(iX+a)) - 1)+hx*b/(iX+a)   % MLI size based on exit pupil projection

            # a = - iX + 0.5*(iX + math.sqrt(iX*(4*fm + 4*delta*fm + delta*iX)/delta))
            # b = 1/(1/fm - 1/a)  # C1
            # hx = 0.5*pitch*(1-delta)*(iX + (2*(a+iX)-iX))/(fm*(delta + 1)) # C3

            # with overlap (1+ol)* on left side of C3
            ol = cg_focus_config.focus_allowed_overlap

            check = iX*(4*fm + 4*delta*fm + delta*iX)
            if check < 0:
                return

            a =  - iX + 0.5*(iX + math.sqrt(check/delta))
            b = 1/(1/fm - 1/a)  # C1
            hx = (1+ol)*pitch*(iX+a+b)/b - pitch*((iX+a-fm)/fm - (iX+a)/b) # C3

            # Calculate aperture scaling from hx - TODO: implement bounds
            aperture_scaling = hx / (2 * cg_main_lens.properties.exit_pupil_radius)

            # Set parameters
            cg_aperture.size = aperture_scaling * cg_aperture.size
            cg_focus_config.dist_MLA_H_sensor = b
            cg_focus_config.dist_main_sensor += a + b + cg_mla.parameters.thickness - cg_mla.properties.H_back

            # Recalculate ML number
            cg_mla.parameters.num_MLIs = cg_sensor.width / (pitch * (iX + a + b) / (iX + b))

    
    cg_virt_props.update_dof = True
    lens_math.calc_DoF()

# ------------------------------------------------------------------------
#    Focus properties
# ------------------------------------------------------------------------

class focus_config(PropertyGroup):

    focus_reference: EnumProperty(
        name = "",
        description = "Reference plane for focus distance. This also affects the calibration pattern position.",
        items = [ ('Aperture', "Main Lens Aperture", "Distances are measured from aperture plane."),
                ('PP', "Principal Plane", "Distances are measured from scene-side principal plane."),
               ],
        update = focus_reference
    )

    focus_method: EnumProperty(
        name = "",
        description = "Determines whether focus should be achieved by changing the distance between main lens and sensor or by moving the lens groups according to the patents.",
        items = [ ('Static', "Static Main Lens", "Focus is achieved by adjusting the distance between lens and sensor."),
                ('Dynamic', "Dynamic Main Lens", "Focus is achieved by adjusting the lens group positioning if the patent data contains the necessary information."),
               ],
        update = focus_method
    )

    focus_distance_main_lens: FloatProperty(
        name = "",
        description = "Focus distance of the main lens in m.",
        default = 1,
        min = 0.01,
        max = 100000.0,
        update = focus_distance_main_lens
    )

    dist_main_sensor: FloatProperty(
        name = "",
        description = "Distance between the main lens aperture and the sensor in mm.",
        default = 1,
        min = 0.1,
        max = 1000.0,
        update = distance_main_lens_to_sensor
    )

    MLA_position_type: EnumProperty(
        name = "",
        description = "General placement of MLA with respect to main lens focal point.",
        items = [ ('Manual', "Manual", "The user is required to set the MLA positioning.") ,
                ('Unfocused', "Unfocused", "MLA is positioned at the main lens image distance for the currently set focus distance.") ,
                ('Galilean', "Galilean Setup", "MLA is positioned between main lens image distance for the currently set focus distance and the main lens."),
                ('Keplerian', "Keplerian Setup", "MLA is positioned behind main lens image distance for the currently set focus distance."),
               ],
        update = MLA_position_type
    )

    dist_MLA_sensor: FloatProperty(
        name = "",
        description = "Distance between the MLA and the sensor in mm.",
        default = 1,
        min = 0.01,
        max = 10000.0,
        update = distance_MLA_to_sensor
    )

    dist_MLA_H_sensor: FloatProperty(
        name = "",
        description = "Distance between the MLA back principal plane and the sensor in mm.",
        default = 1,
        min = 0.01,
        max = 10000.0,
        update = distance_MLA_H_to_sensor
    )


    modifiable_components_FPC: EnumProperty(
        name = "",
        description = "Set the parameters to base the FPC parameter optimization on",
        items = [ ('MLA + Disparity', "MLA + Disparity", "MLA is fixed, positioning and aperture are optimized to hit target disparity."),
                ('MLA + Aperture', "MLA + Aperture", "MLA and aperture are fixed, positioning and disparity are calculated"),
                ('Disparity + Aperture', "Disparity + Aperture", "Aperture is fixed. MLA parameters and positioning are optimized to match target disparity.")
               ],
        update = modifiable_components
    )

    modifiable_components_SPC: EnumProperty(
        name = "",
        description = "Set the parameters to base the SPC parameter optimization on",
        items = [ ('MLA', "MLA", "MLA is fixed, positioning and aperture are optimized to hit target disparity."),
                ('Number of MLIs + Aperture', "Number of MLIs + Aperture", "Aperture is fixed. MLA parameters and positioning are optimized to match target number of microlens images.")
               ],
        update = modifiable_components
    )

    focus_desired_disp:  FloatProperty(
        name = "",
        description = "Desired disparity in MLIs for the plane in focus",
        default = 0.2,
        min = 0.001,
        max = 0.5,
        update = desired_disp
    )

    focus_allowed_overlap:  FloatProperty(
        name = "",
        description = "Relative overlap of neighboring microlens images",
        default = 0.0,
        min = -1.0,
        max = 1.0,
        update = allowed_overlap
    )