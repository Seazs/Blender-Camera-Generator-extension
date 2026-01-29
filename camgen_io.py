# ------------------------------------------------------------------------
#    This file contains functions for reading/writing files
# ------------------------------------------------------------------------

import bpy
import csv
import math
import re

from .data.lens_surface import lens_surface
from . import helper

# ------------------------------------------------------------------------
#    Lens file parsing functions
# ------------------------------------------------------------------------

def read_lens_file(filepath: str):
    """Reads lens parameters from txt file provided by https://www.photonstophotos.net

    Args:
        filepath (str): Path to lens description file
    """
    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # open lens file and read all lines
    lens_file = open(filepath, 'r')
    lines = lens_file.readlines()

    read_modes = {
        "[descriptive data]": 0,
        "[constants]": 1,
        "[variable distances]": 2,
        "[lens data]": 3,
        "[aspherical data]": 4,
        "[cylindrical data]": 5,
        "[figure]": 6,
        "[notes]": 7,
        "[metadata]": 8
        }

    read_mode = -1
    asph_mode_a2 = False
    variable_distances = {}
    str2num = lambda input: 0 if ((input.find("ndefined")!=-1) or (input.find("nfinity")!=-1)) else float(input)
    counter = 1
    for line in lines:
        while line[-1:] == "\t" or line[-1:] == "\n": # remove trailing tabs or new lines
            line = line[0:-1]
        
        if len(line) == 0: # skip empty lines
            continue

        if line in read_modes.keys():
            read_mode = read_modes[line]
            continue

        # read main lens name and patent
        match read_mode:
            case 0: # lens name
                line_parts = re.split(r'\t+', line) # assuming tab separated information
                patent_and_model = line_parts[1]
                sep_idx = patent_and_model.find('(')
                if sep_idx != -1:
                    cg_main_lens.description.patent = patent_and_model[:sep_idx]
                    cg_main_lens.description.model = patent_and_model[sep_idx+1:patent_and_model.rfind(')')]
                else:
                    cg_main_lens.description.patent = patent_and_model
                    cg_main_lens.description.model = 'Unknown'
            case 1:
                line_parts = re.split(r'\t+', line)
                if line_parts[0] == "AsphericalA2":
                    asph_mode_a2 = True
            case 2: # Variable setup
                line_parts = re.split(r'\t+', line)
                distances = []
                for part in line_parts[1:]:
                    distances.append(str2num(part))
                variable_distances[line_parts[0]] = distances

                if line_parts[0] == "Focal Length":
                    # Check whether all distances values are the same
                    if len(distances) > 1:
                        if (distances[0] != distances[len(distances)-1] and not (0 in distances)):
                            cg_main_lens.properties.is_dynamic_focus = False
                            cg_main_lens.properties.is_zoom = True
                            for d in distances:
                                new_distance = cg_main_lens.properties.zoom_focal_lengths.add() 
                                new_distance.value = d
                        else:
                            cg_main_lens.properties.is_dynamic_focus = True
                            cg_main_lens.properties.is_zoom = False
                        cg_main_lens.properties.current_focal_length = distances[0]
                    else: # This is a work-around since the gui is not updated if these remain at their default values
                        cg_main_lens.properties.is_dynamic_focus = False
                        cg_main_lens.properties.is_zoom = False
                elif line_parts[0] == "d0": # Correction of incorrectly marked non-zoom lenses in case "Focal length" lists different values, but these are for different focus distances
                    if cg_main_lens.properties.is_zoom:
                        if distances[0] != distances[len(distances)-1]:
                            cg_main_lens.properties.is_dynamic_focus = True
                            cg_main_lens.properties.is_zoom = False

            case 3: # Lens surface data
                line_parts = re.split(r'\t+', line)

                surface = cg_main_lens.parameters.surfaces.add()
                surface.id = line_parts[0]
                surface.name = 'cg.Surface_'+str(counter).zfill(2)
                counter = counter+1 

                if line_parts[1] == "AS": # check if aperture..
                    surface.type = 0
                    surface.name = 'cg.Surface_Aperture'
                    cg_main_lens.properties.aperture_idx = len(cg_main_lens.parameters.surfaces) - 1
                    counter = counter - 1
                elif line_parts[1] == "FS": # ..or field stop..
                    surface.type = 4
                elif line_parts[1] == "CG" or line_parts[1] == "Infinity": # ..or flat/cylindrical surface
                    surface.type = 3
                    surface.radius = 0
                else:
                    surface.type = 1 # spheric surface as default - might be changed to aspheric when parsing aspheric parameters
                    surface.radius = str2num(line_parts[1])
                
                # the distance between lenses can be variable, e.g. for zoom lenses:
                if helper.is_number(line_parts[2]): # constant distance
                    new_thickness = surface.thickness.add()
                    new_thickness.value = float(line_parts[2])

                else: # variable distance depending on focal length -> check previously read data
                    for v in variable_distances[line_parts[2]]:
                        new_thickness = surface.thickness.add()
                        new_thickness.value = v
                    if cg_main_lens.properties.is_zoom:
                        cg_main_lens.properties.zoom_max_amount = len(surface.thickness)-1
                    else:
                        cg_main_lens.properties.focus_max_alpha = len(surface.thickness)-1
                surface.current_thickness = surface.thickness[0].value

                if len(line_parts) < 5: # only height remains
                    surface.height = float(line_parts[3])
                elif len(line_parts) == 5: # IOR, height remain
                    surface.ior = float(line_parts[3])
                    surface.height = float(line_parts[4])
                else: # IOR, height, V-number remain
                    surface.ior = float(line_parts[3])
                    surface.height = float(line_parts[4])
                    surface.v_number = float(line_parts[5])

                surface.radius_squared = surface.radius * surface.radius
                surface.height_squared = surface.height * surface.height

            case 4: # Aspheric data
                line_parts = re.split(r'\t+', line)
                coefficients = []
                for part in line_parts[3:]:
                    coefficients.append(str2num(part))

                # Search for lens with correct ID and set aspheric parameters
                for surface in cg_main_lens.parameters.surfaces:
                    if (surface.id == line_parts[0]) and (surface.type == 1 or surface.type == 3):
                        surface.type = 2
                        surface.conic_constant = float(line_parts[2])
                        for c in coefficients:
                            new_coeff = surface.coefficients.add()
                            new_coeff.value = c
                        surface.a2 = asph_mode_a2
            
            case 5: # Cylindrical data
                line_parts = re.split(r'\t+', line)
                id = line_parts[0]
                radius_y = 0
                if line_parts[1] != "Infinity":
                    radius_y = float(line_parts[1])
                
                # search for lens with correct ID and set aspheric parameters
                for surface in cg_main_lens.parameters.surfaces:
                    if (surface.id == id):
                        surface.type = 5
                        surface.radius_y = radius_y
                        break

    # Filter out double entries in case of touching surfaces (example in Fujifilm Fujinon 60mm F4 Super EBC (GA645 Professional))
    surface_idx = 0
    while surface_idx < len(cg_main_lens.parameters.surfaces)-1:
        current_surface = cg_main_lens.parameters.surfaces[surface_idx]
        next_surface = cg_main_lens.parameters.surfaces[surface_idx+1]
        if len(current_surface.thickness) == 1 and math.isclose(current_surface.thickness[0].value, 0, abs_tol=1e-8) and current_surface.radius == next_surface.radius:
            cg_main_lens.parameters.surfaces.remove(surface_idx)
            if cg_main_lens.properties.aperture_idx > surface_idx:
                cg_main_lens.properties.aperture_idx -= 1
            surface_idx -= 1
        surface_idx += 1
    
    # Add aperture if none was added
    if cg_main_lens.properties.aperture_idx == -1:
        last_surface = cg_main_lens.parameters.surfaces[-1]
        surface = cg_main_lens.parameters.surfaces.add()
        surface.name = 'cg.Additional_Aperture'
        surface.type = 0
        cg_main_lens.properties.aperture_idx = len(cg_main_lens.parameters.surfaces) - 1

        # Split last thickness
        thickness = 1
        
        if last_surface.radius > 0:
            sagitta = last_surface.radius - math.sqrt(last_surface.radius*last_surface.radius - last_surface.height*last_surface.height/4)
            thickness += sagitta

        new_thickness = surface.thickness.add()
        new_thickness.value = last_surface.current_thickness - thickness
        surface.current_thickness = surface.thickness[0].value

        last_surface.thickness[0].value = thickness
        last_surface.current_thickness = thickness

        surface.height = last_surface.height
        surface.height_squared = surface.height * surface.height

# ------------------------------------------------------------------------
#    Functions to load further resources from other .blend files
# ------------------------------------------------------------------------

def load_external_resources(filepath: str):
    """Loads camera collection and materials from given resource file

    Args:
        filepath (str): Path to resources.blend file in the add-on folder
    """
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection

    # load materials
    for material in ['cg.Plane_Glass_Material', 'cg.Spheric_Glass_Material', 'cg.Aspheric_Glass_Material', 'cg.MLA_Hex_Material', 'cg.Calibration_Pattern_Material', 'cg.Positional_Emitter_Material', 'cg.Cylindrical_Glass_Material']:
        # remove old material
        if material in bpy.data.materials:
            bpy.data.materials.remove(bpy.data.materials[material])
        # append new material
        bpy.ops.wm.append(filename=material, directory=f'{filepath}/Material')
        
    collection = 'cg.Camera_Collection'
    # remove old collection
    if collection in bpy.data.collections:
        bpy.data.collections.remove(bpy.data.collections[collection])
    # set active collection to imported camera collection
    bpy.ops.wm.append(filename=collection, directory=f'{filepath}/Collection')
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[collection]

    # enable fake user to prevent deletion of these materials, e.g. when cleaning up orphaned resources
    for material in bpy.data.materials:
        if material.name[0:3] == 'cg.': 
            material.use_fake_user = True

# ------------------------------------------------------------------------
#    Export of current (plenoptic) camera and ray bundles
# ------------------------------------------------------------------------

def format_lens_for_csv(surface: lens_surface, thickness: float = None):
    radius_string = ''
    # 0=variable aperture, 1=spheric, 2=aspheric, 3=flat, 4=field stop, 5=cylindrical
    if surface.type == 0:
        radius_string = 'AS'
    elif surface.type == 3:
        radius_string = 'CG'
    elif surface.type == 4:
        radius_string = 'FS'
    else:
        radius_string = f"{surface.radius:.4f}"

    return {
        "index": surface.id,
        "radius": radius_string,
        "thickness": f"{surface.current_thickness:.4f}" if thickness is None else f"{thickness:.4f}",
        "ior": "" if surface.ior == 1 else f"{surface.ior:.4f}",
        "height": f"{surface.height:.4f}",
        "vnumber": "" if surface.v_number == 0 else f"{surface.v_number:.4f}"
    }

def export_camera_for_latex(filepath: str):
    """This function generates a csv file easily parsable to create a 
    pgfplot in latex from it

    Args:
        filepath (str): Output destination
    """
    cg_focus_config = bpy.data.scenes[0].cg_focus_config
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    cg_mla = bpy.data.scenes[0].cg_mla
    cg_sensor = bpy.data.scenes[0].cg_sensor

    # Write to CSV
    with open(filepath, 'w', newline='') as file:   
        writer = csv.DictWriter(file, fieldnames=["index", "radius", "thickness", "ior", "height", "vnumber"])
        writer.writeheader()
        # Write surface data
        for i in range(0,len(cg_main_lens.parameters.surfaces)-1):
            writer.writerow(format_lens_for_csv(cg_main_lens.parameters.surfaces[i]))
        last_surface = cg_main_lens.parameters.surfaces[-1]
        final_thickness = abs(-cg_focus_config.dist_main_sensor - (last_surface.position + last_surface.radius))
        if cg_mla.parameters.type != 'None':
            final_thickness -= cg_focus_config.dist_MLA_sensor + cg_mla.parameters.thickness
        writer.writerow(format_lens_for_csv(cg_main_lens.parameters.surfaces[-1], final_thickness))

        if cg_mla.parameters.type != 'None':
            # Write MLA data
            MLA_height = cg_mla.parameters.num_MLIs * cg_mla.parameters.ML_pitch / 1000
            writer.writerow({"index": "MLA_FRONT", "radius": "MLA", "thickness": f"{cg_mla.parameters.thickness:.4f}", "ior": f"{cg_mla.parameters.num_MLIs:.4f}", "height": f"{MLA_height:.4f}", "vnumber": f"{cg_mla.parameters.ML_pitch/1000:.4f}"})
            writer.writerow({"index": "MLA_BACK", "radius": "CG", "thickness": f"{cg_focus_config.dist_MLA_sensor:.4f}", "ior": "", "height": f"{MLA_height:.4f}", "vnumber": ""})
        
        # Write sensor
        writer.writerow({"index": "SENSOR", "radius": "CG", "thickness": "0.0", "ior": "0.0", "height": f"{cg_sensor.height:.4f}", "vnumber": ""})

        # Write measurements
        writer.writerow({"index": "HCAM", "radius": "MEASURE", "thickness": f"{cg_main_lens.properties.H_cam:.4f}", "ior": "0", "height": "0", "vnumber": "0"})
        writer.writerow({"index": "HSCENE", "radius": "MEASURE", "thickness": f"{cg_main_lens.properties.H_scene:.4f}", "ior": "0", "height": "0", "vnumber": "0"})
        writer.writerow({"index": "EXIT", "radius": "MEASURE", "thickness": f"{cg_main_lens.properties.exit_pupil:.4f}", "ior": "0", "height": f"{cg_main_lens.properties.exit_pupil_radius:.4f}", "vnumber": "0"})
        writer.writerow({"index": "ENTRANCE", "radius": "MEASURE", "thickness": f"{cg_main_lens.properties.entrance_pupil:.4f}", "ior": "0", "height": f"{cg_main_lens.properties.entrance_pupil_radius:.4f}", "vnumber": "0"})