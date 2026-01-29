# ------------------------------------------------------------------------
#    This file contains functions for creating and deleting cameras
# ------------------------------------------------------------------------

import bpy

from . import create_meshes as cm
from .data import resources
from .data.lens_surface import lens_surface
from . import camgen_io

def create_camera():
    """Loads the necessary resources for a camera and coordinates the creation of meshes

    Returns:
        _type_: _description_
    """
    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # Load camera basics, such as sensor, MLA and materials
    camgen_io.load_external_resources(resources.addon_directory / 'Resources'/'resources.blend')

    # Create lenses
    edgelength_target = cg_main_lens.parameters.patch_size
    outer_vertices = []
    for surface in cg_main_lens.parameters.surfaces:
        # Surface types: 0=aperture, 1=spheric, 2=aspheric, 3=flat, 4=field stop, 5=cylindrical
        match surface.type:
            case 0:

                # Get neighboring lens heights
                apt_idx = cg_main_lens.properties.aperture_idx
                height = cg_main_lens.parameters.surfaces[apt_idx].height
                if apt_idx > 0:
                    height = max(height, cg_main_lens.parameters.surfaces[apt_idx-1].height)
                if apt_idx < len(cg_main_lens.parameters.surfaces)-1:
                    height = max(height, cg_main_lens.parameters.surfaces[apt_idx+1].height)

                # Create aperture
                outer_vertices.append(cm.create_aperture(height/2))

                # Set aperture plane size
                height = cg_main_lens.parameters.surfaces[apt_idx].height
                bpy.data.objects['cg.Iris'].scale = (0.001 * height, 0.001 * height, 0.001 * height)
            case 1:
                outer_vertices.append(cm.create_spherical_lens_surface(edgelength_target, surface.radius, surface.height/2, surface.position, surface.name))
            case 2:
                outer_vertices.append(cm.create_aspheric_lens_surface(edgelength_target, surface.radius, surface.height/2, surface.conic_constant, surface.coefficients, surface.a2, surface.position, surface.name))
            case 3:
                outer_vertices.append(cm.create_flat_surface(surface.height/2, surface.position, surface.name))
            case 4:
                outer_vertices.append(cm.create_field_stop(surface.height/2, surface.position, surface.name))
            case 5:
                cylinder_vertices = cm.create_cylindrical_lens_surface(edgelength_target, surface.radius, surface.radius_y, surface.height/2, surface.position, surface.name)
                outer_vertices.append(cylinder_vertices[0])
                outer_vertices.append(cylinder_vertices[1])
        
        if surface.type != 0 and surface.type != 4:
            # Create and set material
            surface_material = create_lens_material(surface.name[3:], surface)
            bpy.data.objects[surface.name].data.materials.append(surface_material)

    # Create housing
    cm.create_housing(outer_vertices, edgelength_target, cg_main_lens.properties.current_focal_length + cg_main_lens.properties.H_cam)
    
    # Bind housing vertices to the respective lenses (for moving lens groups around)
    housing_ring_idx = 0
    for idx, surface in enumerate(cg_main_lens.parameters.surfaces):

        # Create new vertex group
        vertex_group_name = "cg.housing_group_"+str(idx)
        bpy.data.objects['cg.Objective_Housing'].vertex_groups.new(name=vertex_group_name)

        # Create new hook
        hook_name = "cg.housing_hook_"+str(idx)
        bpy.data.objects['cg.Objective_Housing'].modifiers.new(hook_name, type='HOOK')

        # Hook group to surface
        if surface.type == 0:
            bpy.data.objects['cg.Objective_Housing'].modifiers[hook_name].object = bpy.data.objects['cg.Iris']
        else:
            bpy.data.objects['cg.Objective_Housing'].modifiers[hook_name].object = bpy.data.objects[surface.name]
        bpy.data.objects['cg.Objective_Housing'].modifiers[hook_name].vertex_group = vertex_group_name

        ring_x = outer_vertices[housing_ring_idx][0]

        # Add all vertices with current x-coordinate (within treshold) to vertex group
        for v_idx, v in enumerate(bpy.data.meshes['cg.Housing_Mesh'].vertices):
            if abs(v.co[0] - ring_x) < 0.00001:
                bpy.data.objects['cg.Objective_Housing'].vertex_groups[vertex_group_name].add([v_idx],1.0, 'ADD')

        if surface.type == 5:
            housing_ring_idx += 1
            ring_x = outer_vertices[housing_ring_idx][0]

            # Add all vertices with current x-coordinate (within treshold) to vertex group
            for v_idx, v in enumerate(bpy.data.meshes['cg.Housing_Mesh'].vertices):
                if abs(v.co[0] - ring_x) < 0.00001:
                    bpy.data.objects['cg.Objective_Housing'].vertex_groups[vertex_group_name].add([v_idx],1.0, 'ADD')
        
        housing_ring_idx += 1


    return

def create_lens_material(name: str, surface: lens_surface) -> bpy.types.Material:
    """Uses the glass material templates to create a lens surface material

    Args:
        name (str): String to be added to the material name
        surface (data.lens_surface): Surface data


    Returns:
        bpy.types.Material: Glass surface material
    """

    # Create a copy of the respective material
    match surface.type:
        case 1:
            surface_material: bpy.types.Material = bpy.data.materials['cg.Spheric_Glass_Material'].copy()
            surface_material.name = f'cg.Spheric_Glass_Material_{name}'
        case 2:
            surface_material: bpy.types.Material = bpy.data.materials['cg.Aspheric_Glass_Material'].copy()
            surface_material.name = f'cg.Aspheric_Glass_Material_{name}'

            # Set aspheric parameters to shader
            surface_material.node_tree.nodes['k'].outputs['Value'].default_value = surface.conic_constant
            surface_material.node_tree.nodes['r'].outputs['Value'].default_value = surface.radius
            if surface.a2:
                coefficient_names = ['a_2', 'a_4', 'a_6', 'a_8', 'a_10', 'a_12']
            else:
                coefficient_names = ['a_4', 'a_6', 'a_8', 'a_10', 'a_12']
            # Warn user about ignored additional coefficients if more are available
            if(len(surface.coefficients) > 6):
                #TODO -> Use blender tools for this
                print("WARNING: Additional aspheric coefficients ignored!")

            for i in range(0, min(6,len(surface.coefficients))):
                surface_material.node_tree.nodes[coefficient_names[i]].outputs['Value'].default_value = surface.coefficients[i].value

        case 3:
            surface_material: bpy.types.Material = bpy.data.materials['cg.Plane_Glass_Material'].copy()
            surface_material.name = f'cg.Plane_Glass_Material_{name}'
        case 5:
            surface_material: bpy.types.Material = bpy.data.materials['cg.Cylindrical_Glass_Material'].copy()
            surface_material.name = f'cg.Cylindrical_Glass_Material_{name}'
            # Set flat dimension
            if surface.radius == 0:
                surface_material.node_tree.nodes['Flat Dimension Multiplier'].inputs[1].default_value = [1,0,1]

        case _:
            return

    # set ior ratio
    surface_material.node_tree.nodes['IOR'].outputs['Value'].default_value = surface.ior_ratio


    return surface_material

def create_calibration_pattern():
    """Creates a plane with a shader featuring different calibration pattern options
    """
    # create new pattern
    cm.create_calibration_pattern_object()
    # set material
    if 'cg.Calibration_Pattern' in bpy.data.objects and 'cg.Calibration_Pattern_Material' in bpy.data.materials:
        bpy.data.objects['cg.Calibration_Pattern'].data.materials.append(bpy.data.materials['cg.Calibration_Pattern_Material'])