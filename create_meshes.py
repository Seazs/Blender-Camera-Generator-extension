# ------------------------------------------------------------------------
#    This file contains functions for creating the meshes of camera 
#    components
# ------------------------------------------------------------------------

import bpy
import math
import mathutils

from typing import List

from . import delete
from .data.helper import float_item

# ------------------------------------------------------------------------
#    Helper functions
# ------------------------------------------------------------------------

def calc_sagitta(half_lens_height: float, surface_radius: float) -> float:
    """Calculates sagitta for a spherical lens component with the given parameters. 
    ATTENTION: Input parameters need to have the same unit! The output will have the same unit

    Args:
        half_lens_height (float): Half lens height
        surface_radius (float): Radius of sphere that defines the lens component

    Returns:
        float: Sagitta, i.e. the thickness of the lens component if the back surface is flat
    """
    
    if half_lens_height > surface_radius:
        return surface_radius
    return surface_radius - math.sqrt(surface_radius * surface_radius - half_lens_height * half_lens_height)

def find_outer_vertex(vertices: bpy.types.MeshVertices) -> bpy.types.MeshVertex:
    """Finds the outer vertex, i.e. the vertex in a given list with the largest z value

    Args:
        vertices (bpy.types.MeshVertices): List of vertices, usually a lens component's mesh

    Returns:
        bpy.types.MeshVertex: Vertex with largets z value
    """
    
    outer_vertex = vertices[0]
    for vertex in vertices:
        if vertex.co.z > outer_vertex.co.z:
            outer_vertex = vertex
    return outer_vertex

# ------------------------------------------------------------------------
#    Surface component creation
# ------------------------------------------------------------------------

def create_field_stop(field_stop_height: float, position: float, name: str) -> List[float]:
    """Creates a field stop

    Args:
        field_stop_height (float): Half height in mm
        position (float): Distance from aperture plane in mm measured along the optical axis
        name (str): Lens element name

    Returns:
        List[float]: Outer vertex for housing calculation
    """

    # create empty object (relevant for binding housing vertices)
    #bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.empty_add()
    field_stop_object : bpy.types.Object = bpy.context.active_object
    field_stop_object.name = name
    bpy.context.view_layer.objects.active = field_stop_object
    field_stop_object.select_set(True)

    # set the lens position
    bpy.ops.object.transform_apply()
    field_stop_object.location[0] = position * 0.001

    # set parent
    field_stop_object.parent = bpy.data.objects['cg.Objective']
    field_stop_object.select_set(False)

    return [position * 0.001, 0, field_stop_height * 0.001]

def create_flat_surface(half_lens_height: float, position: float, name: str) -> List[float]:
    """Creates a flat surface mesh for lenses without curvature

    Args:
        half_lens_height (float): Half lens height in mm
        position (float): Distance from aperture plane in mm measured along the optical axis
        name (str): Lens element name

    Returns:
        List[float]: Outer vertex for housing calculation
    """

    # create a triangle fan circle
    if bpy.context.active_object:
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.primitive_circle_add(vertices = 64, radius = half_lens_height * 0.001, fill_type = 'TRIFAN', calc_uvs = False, rotation = (0, math.pi / 2, 0))
    circle: bpy.types.Object = bpy.context.active_object
    circle.name = name
    circle.parent = bpy.data.objects['cg.Objective']
    bpy.ops.object.transform_apply()
    circle.location[0] = position * 0.001

    # flip normals (in edit mode)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.flip_normals()
    bpy.ops.object.mode_set(mode="OBJECT")

    # return outer vertex for housing calculation
    outer_vertex: bpy.types.MeshVertex = find_outer_vertex(circle.data.vertices)
    return [outer_vertex.co.x + position * 0.001, outer_vertex.co.y, outer_vertex.co.z]

def create_spherical_lens_surface(edgelength_target: float, sphere_radius: float, half_lens_height: float, position: float, name: str) -> List[float]:
    """Creates a spherical lens surface with uniformly distributed vertices

    Args:
        edgelength_target (float): Target distance between mesh vertices in mm
        sphere_radius (float): Radius of sphere that defines the lens component in mm
        half_lens_height (float): Half lens height in mm
        position (float): Distance of the sphere's center from the aperture plane in mm measured along the optical axis
        name (str): Lens element name

    Raises:
        ValueError: 

    Returns:
        List[float]: Outer vertex for housing calculation
    """
    # Check lens direction
    flip = (sphere_radius < 0.0)
    sphere_radius = abs(sphere_radius)

    # Center vertex
    vertices = [mathutils.Vector((sphere_radius, 0, 0))]
    triangles = []

    # Calculate rotation from center vertex to vertex of next ring
    angle_vert = 2 * math.asin(edgelength_target / (2 * sphere_radius))
    R_vert = mathutils.Matrix.Rotation(-angle_vert, 3, 'Y')

    current_vertex = R_vert @ vertices[0]
    start_idx_last_ring = 0
    size_last_ring = 1
    start_idx_new_ring = 0
    size_new_ring = 0
    step_size = 0

    while current_vertex.z < half_lens_height:

        # Add first vertex of new ring
        vertices.append(current_vertex)
        start_idx_new_ring = start_idx_last_ring + size_last_ring
        # Calculate size of new ring
        size_new_ring = math.ceil(math.pi / abs(math.asin(edgelength_target / (2 * current_vertex.z))))
        R_radial = mathutils.Matrix.Rotation(2*math.pi / size_new_ring, 3, 'X')
        # Calculate step size for face creation
        step_size = size_last_ring/size_new_ring

        float_idx = 0
        dist_high = 1
        last_idx_current_ring = start_idx_new_ring
        last_idx_prev_ring = start_idx_last_ring

        if start_idx_last_ring == 0:
            # Create first ring
            for i in range(1,size_new_ring):
                # Create new vertex on ring
                current_vertex = R_radial @ current_vertex
                vertices.append(current_vertex)
                triangles.append([0, start_idx_new_ring + i - 1, start_idx_new_ring + i])
            # Add final triangle
            triangles.append([0, start_idx_new_ring + i, start_idx_new_ring])

        else:
            for i in range(1,size_new_ring):
                # Create new vertex on ring
                current_vertex = R_radial @ current_vertex
                vertices.append(current_vertex)
                float_idx = float_idx + step_size

                # Add new face depending on distance to previous ring vertices
                dist_low_new =  float_idx - last_idx_prev_ring + start_idx_last_ring

                if dist_low_new < 0.5:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_current_ring+1])
                elif dist_low_new < dist_high:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_current_ring+1])
                    if last_idx_prev_ring + 1 != start_idx_new_ring: # Prevent index overflow for last vertex in current ring
                        triangles.append([last_idx_prev_ring, last_idx_current_ring+1, last_idx_prev_ring + 1])
                        last_idx_prev_ring = last_idx_prev_ring + 1
                else:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_prev_ring + 1])
                    triangles.append([last_idx_current_ring, last_idx_current_ring+1, last_idx_prev_ring + 1])
                    last_idx_prev_ring = last_idx_prev_ring + 1

                dist_high = last_idx_prev_ring - start_idx_last_ring + 1 - float_idx
                last_idx_current_ring = last_idx_current_ring + 1

            # Add last triangles
            triangles.append([last_idx_prev_ring, last_idx_current_ring, start_idx_last_ring])
            triangles.append([start_idx_last_ring, last_idx_current_ring, start_idx_new_ring])

        # Go on to next ring
        current_vertex = R_vert @ vertices[start_idx_new_ring]
        start_idx_last_ring = start_idx_new_ring
        size_last_ring = size_new_ring


    # Create new mesh and object
    lens_mesh = bpy.data.meshes.new(name)
    lens_object = bpy.data.objects.new(name, lens_mesh)
    camera_collection = bpy.data.collections.get("cg.Camera_Collection")
    camera_collection.objects.link(lens_object)

    if bpy.context.active_object:
        bpy.context.active_object.select_set(False)
    bpy.context.view_layer.objects.active = lens_object
    lens_object.select_set(True)

    # Create mesh from the calculated and converted data
    lens_mesh.from_pydata(vertices,[],triangles)

    # Rotate the lens and flip normals according to its orientation
    if flip:
        lens_object.rotation_euler[1] = math.pi
    else:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.flip_normals()
    
    # Set the lens position
    bpy.ops.object.mode_set(mode="OBJECT")
    lens_object.scale = (0.001,0.001,0.001)
    bpy.ops.object.transform_apply()
    lens_object.location[0] = position * 0.001

    # Set parent
    lens_object.parent = bpy.data.objects['cg.Objective']
    lens_object.select_set(False)

    # Calculate outer vertex for housing creation
    outer_vert = vertices[start_idx_new_ring]
    if flip:
        outer_vert.x = -outer_vert.x + position
    else:
        outer_vert.x = outer_vert.x + position
    return outer_vert/1000

def create_aspheric_lens_surface(edgelength_target: float, radius: float, half_lens_height: float, conic_constant: float,
    coefficients: list[float_item], a2:bool, position: float, name: str) -> List[float]:
    """Creates an aspheric lens surface with uniformly distributed vertices

    Args:
        edgelength_target (float): Target distance between mesh vertices in mm
        radius (float): Radius of basis quadric surface in mm
        half_lens_height (float): Half lens height in mm
        conic_constant (float): Conic constant used for describing the basis quadric surface
        coefficients (list[float_item]): Polynom coefficients describing the deviation from the quadric surface
        a2 (bool): if true, polynomial will start with z^2 instead of z^4
        position (float): Distance of the lens center from the aperture plane in mm measured along the optical axis
        name (str): Lens element name

    Raises:
        ValueError: 

    Returns:
        List[float]: Outer vertex for housing calculation
    """

    def aspheric(z:float) -> float:
        """Calculates the distance between a plane and the aspheric surface

        Args:
            z (float): distance of point from optical axis in mm

        Returns:
            float: Distance plane to surface
        """
        poly = 0
        z2 = z * z
        if a2:
            z_pow = 1
        else:
            z_pow = z2

        for coeff in coefficients:
            z_pow = z_pow * z2
            poly = poly + z_pow * coeff.value
        
        quadric = 0
        if radius != 0:
            quadric = z2/(radius * (1 + math.sqrt(1 - (1 + conic_constant)*(z2 / (radius * radius)))))

        return quadric + poly

    def aspheric_deriv(z:float) -> float:
        """Calculates the derivative of the aspheric distance function above

        Args:
            z (float): distance of point from optical axis in mm

        Returns:
            float: Derivative of the distance function
        """
        poly = 0
        z2 = z * z

        if a2:
            factor = 0
            z_pow = z
        else:
            factor = 2
            z_pow = z * z2

        for coeff in coefficients:
            factor = factor + 2
            poly = poly + factor * z_pow * coeff.value
            z_pow = z_pow * z2
        
        quadric = 0
        if radius != 0:
            kappa = (conic_constant + 1) / (radius * radius)
            c = radius * (1 + math.sqrt(1 - kappa * z2))
            quadric = 2 * z / (radius * ( 1 + c)) + z2 * z * kappa / (radius * c * (1+c)*(1+c))

        return quadric + poly

    def next_z(z:float) -> float:
        """Given the z component of the first lens vertex of a ring, the z component 
        of the first vertex of the next ring is calculated based on the method of similar
        triangles. Instead of increasing z by the target edge length, we go into the direction
        of the current derivative to create the next ring. This approximate procedure
        works well for sufficiently small edge lengths.

        Args:
            z (float): Component of the first lens vertex of a ring

        Returns:
            float: z component of the first vertex of the next ring
        """
        m = aspheric_deriv(z)
        return z + edgelength_target / math.sqrt(1 + m*m)

    def next_vertex(vertex: mathutils.Vector) -> mathutils.Vector:
        """Uses the functions above to calculate the first vertex of the next ring

        Args:
            vertex (mathutils.Vector): First vertex of previous ring

        Returns:
            mathutils.Vector: First vertex of next ring
        """
        z = next_z(vertex[2])
        return mathutils.Vector((radius - aspheric(z), 0, z))

    # Center vertex
    vertices = [mathutils.Vector((radius, 0, 0))]
    triangles = []

    # Calculate first vertex of next ring
    current_vertex = next_vertex(vertices[0])
    start_idx_last_ring = 0
    size_last_ring = 1
    start_idx_new_ring = 0
    size_new_ring = 0
    step_size = 0

    while current_vertex.z < half_lens_height:

        # Add first vertex of new ring
        vertices.append(current_vertex)
        start_idx_new_ring = start_idx_last_ring + size_last_ring
        # Calculate size of new ring
        size_new_ring = math.ceil(math.pi / abs(math.asin(edgelength_target / (2 * current_vertex.z))))
        R_radial = mathutils.Matrix.Rotation(2*math.pi / size_new_ring, 3, 'X')
        # Calculate step size for face creation
        step_size = size_last_ring/size_new_ring

        float_idx = 0
        dist_high = 1
        last_idx_current_ring = start_idx_new_ring
        last_idx_prev_ring = start_idx_last_ring

        if start_idx_last_ring == 0:
            # create first ring
            for i in range(1,size_new_ring):
                # create new vertex on ring
                current_vertex = R_radial @ current_vertex
                vertices.append(current_vertex)
                triangles.append([0, start_idx_new_ring + i - 1, start_idx_new_ring + i])
            # add final triangle
            triangles.append([0, start_idx_new_ring + i, start_idx_new_ring])

        else:
            for i in range(1,size_new_ring):
                # create new vertex on ring
                current_vertex = R_radial @ current_vertex
                vertices.append(current_vertex)
                float_idx = float_idx + step_size

                # add new face depending on distance to previous ring vertices
                dist_low_new =  float_idx - last_idx_prev_ring + start_idx_last_ring

                if dist_low_new < 0.5:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_current_ring+1])
                elif dist_low_new < dist_high:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_current_ring+1])
                    if last_idx_prev_ring + 1 != start_idx_new_ring: # prevent index overflow for last vertex in current ring
                        triangles.append([last_idx_prev_ring, last_idx_current_ring+1, last_idx_prev_ring + 1])
                        last_idx_prev_ring = last_idx_prev_ring + 1
                else:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_prev_ring + 1])
                    triangles.append([last_idx_current_ring, last_idx_current_ring+1, last_idx_prev_ring + 1])
                    last_idx_prev_ring = last_idx_prev_ring + 1

                dist_high = last_idx_prev_ring - start_idx_last_ring + 1 - float_idx
                last_idx_current_ring = last_idx_current_ring + 1

            # add last triangles
            triangles.append([last_idx_prev_ring, last_idx_current_ring, start_idx_last_ring])
            triangles.append([start_idx_last_ring, last_idx_current_ring, start_idx_new_ring])

        # go on to next ring
        current_vertex = next_vertex(vertices[start_idx_new_ring])
        start_idx_last_ring = start_idx_new_ring
        size_last_ring = size_new_ring


    # create new mesh and object
    lens_mesh = bpy.data.meshes.new(name)
    lens_object = bpy.data.objects.new(name, lens_mesh)
    camera_collection = bpy.data.collections.get("cg.Camera_Collection")
    camera_collection.objects.link(lens_object)

    if bpy.context.active_object:
        bpy.context.active_object.select_set(False)
    bpy.context.view_layer.objects.active = lens_object
    lens_object.select_set(True)

    # create mesh from the calculated and converted data
    lens_mesh.from_pydata(vertices,[],triangles)

    # flip normals
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.flip_normals()
    
    # set the lens position
    bpy.ops.object.mode_set(mode="OBJECT")
    lens_object.scale = (0.001,0.001,0.001)
    bpy.ops.object.transform_apply()
    lens_object.location[0] = position * 0.001

    # set parent
    lens_object.parent = bpy.data.objects['cg.Objective']
    lens_object.select_set(False)

    # calculate outer vertex for housing creation
    outer_vert = vertices[start_idx_new_ring]
    outer_vert.x = outer_vert.x + position
    return outer_vert/1000

def create_cylindrical_lens_surface(edgelength_target: float, radius: float, radius_y: float, half_lens_height: float, position: float, name: str) -> List[List[float]]:
    """_summary_

    Args:
        edgelength_target (float): Target distance between mesh vertices in mm
        radius (float): Radius of horizontal section in mm
        radius_y (float): Radius of vertical section in mm
        half_lens_height (float): Half lens height in mm
        position (float): Distance of the sphere's center from the aperture plane in mm measured along the optical axis
        name (str): Lens element name

    Raises:
        ValueError: 

    Returns:
        List[float]: Outer vertex for housing calculation
    """

    # Check lens direction
    flip = (min(radius,radius_y) < 0.0)
    radius_curve = max(abs(radius),abs(radius_y))

    # Center vertex
    vertices = [mathutils.Vector((radius_curve, 0, 0))]
    triangles = []

    # Calculate rotation from center vertex to vertex of next ring
    angle_vert = 2 * math.asin(edgelength_target / (2 * radius_curve))
    R_vert = mathutils.Matrix.Rotation(-angle_vert, 3, 'Y')

    current_vertex = R_vert @ vertices[0]
    start_idx_last_ring = 0
    size_last_ring = 1
    start_idx_new_ring = 0
    size_new_ring = 0
    step_size = 0

    while current_vertex.z < half_lens_height:

        # Add first vertex of new ring
        vertices.append(current_vertex)
        start_idx_new_ring = start_idx_last_ring + size_last_ring
        # Calculate size of new ring
        size_new_ring = math.ceil(math.pi / abs(math.asin(edgelength_target / (2 * current_vertex.z))))
        R_radial = mathutils.Matrix.Rotation(2*math.pi / size_new_ring, 3, 'X')
        # Calculate step size for face creation
        step_size = size_last_ring/size_new_ring

        float_idx = 0
        dist_high = 1
        last_idx_current_ring = start_idx_new_ring
        last_idx_prev_ring = start_idx_last_ring

        if start_idx_last_ring == 0:
            # Create first ring
            for i in range(1,size_new_ring):
                # Create new vertex on ring
                current_vertex = R_radial @ current_vertex
                translated_vertex = current_vertex.copy()
                translated_vertex.x = math.sqrt(radius_curve*radius_curve - translated_vertex.z*translated_vertex.z)
                vertices.append(translated_vertex)
                triangles.append([0, start_idx_new_ring + i - 1, start_idx_new_ring + i])
            # Add final triangle
            triangles.append([0, start_idx_new_ring + i, start_idx_new_ring])

        else:
            for i in range(1,size_new_ring):
                # Create new vertex on ring
                current_vertex = R_radial @ current_vertex
                translated_vertex = current_vertex.copy()
                translated_vertex.x = math.sqrt(radius_curve*radius_curve - translated_vertex.z*translated_vertex.z)
                vertices.append(translated_vertex)
                float_idx = float_idx + step_size

                # Add new face depending on distance to previous ring vertices
                dist_low_new =  float_idx - last_idx_prev_ring + start_idx_last_ring

                if dist_low_new < 0.5:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_current_ring+1])
                elif dist_low_new < dist_high:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_current_ring+1])
                    if last_idx_prev_ring + 1 != start_idx_new_ring: # Prevent index overflow for last vertex in current ring
                        triangles.append([last_idx_prev_ring, last_idx_current_ring+1, last_idx_prev_ring + 1])
                        last_idx_prev_ring = last_idx_prev_ring + 1
                else:
                    triangles.append([last_idx_prev_ring, last_idx_current_ring, last_idx_prev_ring + 1])
                    triangles.append([last_idx_current_ring, last_idx_current_ring+1, last_idx_prev_ring + 1])
                    last_idx_prev_ring = last_idx_prev_ring + 1

                dist_high = last_idx_prev_ring - start_idx_last_ring + 1 - float_idx
                last_idx_current_ring = last_idx_current_ring + 1

            # Add last triangles
            triangles.append([last_idx_prev_ring, last_idx_current_ring, start_idx_last_ring])
            triangles.append([start_idx_last_ring, last_idx_current_ring, start_idx_new_ring])

        # Go on to next ring
        current_vertex = R_vert @ vertices[start_idx_new_ring]
        start_idx_last_ring = start_idx_new_ring
        size_last_ring = size_new_ring

    # Create new mesh and object
    lens_mesh = bpy.data.meshes.new(name)
    lens_object = bpy.data.objects.new(name, lens_mesh)
    camera_collection = bpy.data.collections.get("cg.Camera_Collection")
    camera_collection.objects.link(lens_object)

    if bpy.context.active_object:
        bpy.context.active_object.select_set(False)
    bpy.context.view_layer.objects.active = lens_object
    lens_object.select_set(True)

    # Create mesh from the calculated and converted data
    lens_mesh.from_pydata(vertices,[],triangles)

    # Rotate the lens and flip normals according to its orientation
    if abs(radius_y) < abs(radius):
        lens_object.rotation_euler[0] = math.pi / 2
    if flip:
        lens_object.rotation_euler[1] = math.pi
    else:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.flip_normals()
    
    # Set the lens position
    bpy.ops.object.mode_set(mode="OBJECT")
    lens_object.scale = (0.001,0.001,0.001)
    bpy.ops.object.transform_apply()
    lens_object.location[0] = position * 0.001

    # Set parent
    lens_object.parent = bpy.data.objects['cg.Objective']
    lens_object.select_set(False)

    # Calculate outer vertex for housing creation
    outer_vert = vertices[start_idx_new_ring]
    outer_vert_2 = outer_vert.copy()
    outer_verts = []
    if flip:
        outer_vert.x = -outer_vert.x + position
        outer_vert_2.x = -radius_curve + position
        outer_vert_2 /= 1000
        outer_vert /= 1000
        outer_verts = [outer_vert, outer_vert_2]
    else:
        outer_vert.x = outer_vert.x + position
        outer_vert_2.x = radius_curve + position
        outer_vert_2 /= 1000
        outer_vert /= 1000
        outer_verts = [outer_vert_2, outer_vert]

    return outer_verts

# ------------------------------------------------------------------------
#    Housing and aperture
# ------------------------------------------------------------------------

def create_housing(outer_vertices: List[float], patch_size: float, focal_point: float):
    """Creates the camera housing as a rotational surface defined by the outer vertices of the lens elements

    Args:
        outer_vertices (List[float]): List of outer vertices of all lens elements
        patch_size (float): Target edge length of a lens element triangle in mm.
        focal_point (float): Distance between focal point and aperture in mm.
    """

    mesh = bpy.data.meshes['cg.Housing_Mesh']

    # Create a vertex list
    mesh.vertices.add(len(outer_vertices)+3)

    # Add outer lens vertices to vertex list
    min_z = outer_vertices[0][2]
    for i in range(0, len(outer_vertices)):
        mesh.vertices[i].co.x = outer_vertices[i][0]
        mesh.vertices[i].co.y = outer_vertices[i][1]
        mesh.vertices[i].co.z = outer_vertices[i][2]
        min_z = min(min_z, outer_vertices[i][2])

    # Add camera housing vertices to list by extending the last outer vertices (similar to extruding the model)
    mesh.vertices[len(
        outer_vertices)].co.x = mesh.vertices[len(outer_vertices)-1].co.x
    mesh.vertices[len(
        outer_vertices)].co.y = mesh.vertices[len(outer_vertices)-1].co.y
    mesh.vertices[len(
        outer_vertices)].co.z = 0.025 # Adjusted to fit every preset sensor (maximum 35mm full-frame) into housing

    mesh.vertices[len(
        outer_vertices)+1].co.x = - 0.001 * 2 * focal_point
    mesh.vertices[len(
        outer_vertices)+1].co.y = mesh.vertices[len(outer_vertices)].co.y
    mesh.vertices[len(
        outer_vertices)+1].co.z = mesh.vertices[len(outer_vertices)].co.z

    mesh.vertices[len(
        outer_vertices)+2].co.x = mesh.vertices[len(outer_vertices)+1].co.x
    mesh.vertices[len(outer_vertices)+2].co.y = 0.0
    mesh.vertices[len(outer_vertices)+2].co.z = 0.0

    # Connect vertices
    bpy.context.view_layer.objects.active = bpy.data.objects['cg.Objective_Housing']
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action='DESELECT') 
    for i in range(0, len(outer_vertices)+2):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.object.mode_set(mode="OBJECT")
        # Select two vertices
        bpy.data.objects['cg.Objective_Housing'].data.vertices[i].select = True
        bpy.data.objects['cg.Objective_Housing'].data.vertices[i+1].select = True
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.edge_face_add()

    # Select all vertices to create a rotational surface
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.mesh.select_all(action='SELECT')
    # Use the spin operator to create the rotational surface
    max_radial_vertex_count = math.ceil(2*math.pi*min_z / (0.001 * patch_size))
    bpy.ops.mesh.spin(steps=max_radial_vertex_count, angle=2.0 * math.pi, axis=(1, 0, 0), center=(0, 0, 0))
    # Remove double vertices resulting from the spinning
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=0.0, use_unselected=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.data.objects['cg.Objective_Housing'].display_type = 'BOUNDS'


def create_aperture(max_height: float) -> List[float]:
    """Creates the aperture via difference modifier

    Args:
        max_height (float): Maximum half aperture height in mm

    Returns:
        List[float]: Outer vertex for housing calculation
    """
    cg_aperture = bpy.data.scenes[0].cg_aperture

    # check if old opening exists and delete it
    delete.old_opening()

    # create circle
    iris_scale = bpy.data.objects['cg.Iris'].scale[0]
    num_of_blades = cg_aperture.blades
    bpy.ops.mesh.primitive_circle_add(
        vertices=num_of_blades, radius=0.5/iris_scale, location=(0, 0, 0))
    # rename
    bpy.context.active_object.name = "cg.Opening"
    # rotate
    bpy.context.active_object.rotation_euler[0] = 0.5 * math.pi
    bpy.context.active_object.rotation_euler[2] = 0.5 * math.pi

    # switch to edit mode, add face and extrude object
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.edge_face_add()
    bpy.ops.mesh.extrude_edges_move()
    bpy.ops.transform.translate(value=(0.01, 0, 0))
    bpy.ops.mesh.edge_face_add()
    bpy.ops.mesh.select_all()
    bpy.ops.mesh.normals_make_consistent(inside=False)
    # switch back to object mode and reset position
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.active_object.location[0] = -0.005
    bpy.ops.object.transform_apply()
    # move object to aperture empty
    bpy.context.active_object.parent = bpy.data.objects['cg.Iris']
    # rescale opening according to currently set scaling
    bpy.data.objects['cg.Opening'].scale[1] = cg_aperture.size/1000.0
    bpy.data.objects['cg.Opening'].scale[2] = cg_aperture.size/1000.0
    # rotate opening according to currently set angle
    bpy.data.objects['cg.Opening'].rotation_euler[0] = cg_aperture.rotation/180.0*math.pi
    # set difference modifier of aperture plane to use new shape
    bpy.data.objects['cg.Aperture_Plane'].modifiers['Difference'].object = bpy.data.objects['cg.Opening']
    bpy.data.objects['cg.Opening'].hide_viewport = True
    bpy.data.objects['cg.Opening'].hide_render = True
    bpy.context.view_layer.objects.active=None

    return [0, 0, max_height * 0.001]

# ------------------------------------------------------------------------
#    Calibration pattern
# ------------------------------------------------------------------------

def create_calibration_pattern_object():
    """Creates a calibration pattern model and locates it in front of the camera
    """

    # create new plane
    bpy.ops.mesh.primitive_plane_add(size=1, rotation=(0, 0.5*math.pi, 0), location=(0, 0, 0))
    bpy.ops.object.transform_apply()
    calibration_pattern = bpy.context.active_object
    calibration_pattern.name = 'cg.Calibration_Pattern'

    # set location and rotation relative to camera if available
    if 'cg.Camera' in bpy.data.objects:
        calibration_pattern.location = bpy.data.objects['cg.Camera'].location
        calibration_pattern.rotation_euler = bpy.data.objects['cg.Camera'].rotation_euler
        bpy.ops.object.transform_apply(location = True, rotation = False, scale = False, properties = False)