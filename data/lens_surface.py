# ------------------------------------------------------------------------
#    This file specifies a lens surface element
# ------------------------------------------------------------------------

import bpy
from dataclasses import dataclass
from .helper import float_item

class lens_surface(bpy.types.PropertyGroup):
    type: bpy.props.IntProperty(name="type", default = -1) # 0=variable aperture, 1=spheric, 2=aspheric, 3=flat, 4=field stop, 5=cylindrical

    radius: bpy.props.FloatProperty(name="radius", default = 0)
    radius_squared: bpy.props.FloatProperty(name="radius_squared", default = 0)
    radius_y: bpy.props.FloatProperty(name="radius", default = 0) # For cylindrical surfaces
    thickness: bpy.props.CollectionProperty(type=float_item) # Varies depending on zoom and/or focus
    current_thickness: bpy.props.FloatProperty(name="current_thickness", default = 0)
    ior: bpy.props.FloatProperty(name="ior", default = 1) # Dependent on material and wavelength
    
    v_number: bpy.props.FloatProperty(name="v_number", default = 0)
    height: bpy.props.FloatProperty(name="height", default = 0)
    height_squared: bpy.props.FloatProperty(name="height_squared", default = 0)

    sagitta: bpy.props.FloatProperty(name="sagitta", default = 0) # Calculated based on height and radius

    position: bpy.props.FloatProperty(name="position", default = 0)
    ior_ratio: bpy.props.FloatProperty(name="ior_ratio", default = 1)

    # Aspheric parameters
    conic_constant: bpy.props.FloatProperty(name="conic_constant")
    coefficients: bpy.props.CollectionProperty(type=float_item)
    a2: bpy.props.BoolProperty(name="asph_poly_a2", default = False)

    # Proxy geometry for aspheric surface
    proxy_center_scene: bpy.props.FloatProperty(name="proxy_center_scene", default = 0)
    proxy_center_cam: bpy.props.FloatProperty(name="proxy_center_cam", default = 0)
    proxy_z_min: bpy.props.FloatProperty(name="proxy_z_min", default = 0)
    proxy_z_mid: bpy.props.FloatProperty(name="proxy_z_mid", default = 0)
    proxy_z_max: bpy.props.FloatProperty(name="proxy_z_max", default = 0)

    # Index of material in glass database
    glass_material_idx: bpy.props.IntProperty(name="glass_material_idx", default = -1)
    # Offset at Fraunhofer line n_d between this material and the database material
    glass_material_offset: bpy.props.FloatProperty(name="glass_material_offset", default = 0)

    # ID - following the numbering from https://www.photonstophotos.net
    id: bpy.props.StringProperty(name="id", default = '')
    # Surface name to set for the surface object
    name: bpy.props.StringProperty(name="name", default = '')