# ------------------------------------------------------------------------
#    Main lens definition and properties
# ------------------------------------------------------------------------

import bpy
from dataclasses import dataclass
from math import floor
import numpy as np

from .helper import float_item, list_float
from . import focus_config, lens_surface, resources
from ..helper import check_and_load_cam_data
from .. import lens_math

# ------------------------------------------------------------------------
#    Update functions
# ------------------------------------------------------------------------

def update_zoom(self, context):

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    # Update configuration
    if cg_main_lens.properties.is_zoom:

        if cg_main_lens.parameters.zoom > cg_main_lens.properties.zoom_focal_lengths[len(cg_main_lens.properties.zoom_focal_lengths)-1].value:
            cg_main_lens.parameters.zoom = cg_main_lens.properties.zoom_focal_lengths[len(cg_main_lens.properties.zoom_focal_lengths)-1].value
        if cg_main_lens.parameters.zoom < cg_main_lens.properties.zoom_focal_lengths[0].value:
            cg_main_lens.parameters.zoom = cg_main_lens.properties.zoom_focal_lengths[0].value

        cg_main_lens.calculateZoomAmount(cg_main_lens.parameters.zoom)
        lens_math.calc_lens_positions(cg_main_lens.properties.zoom_amount)
        for surface in cg_main_lens.parameters.surfaces:
            if surface.type != 0:
                bpy.data.objects[surface.name].location[0] = 0.001 * surface.position
        lens_math.calc_principal_planes()
        lens_math.calc_pupils()

        if cg_main_lens.parameters.zoom_refocus:
            focus_config.focus_distance_main_lens(self, context)

def update_spectral_wavelength(self, context):
    check_and_load_cam_data(self, context)

    cg_main_lens = bpy.data.scenes[0].cg_main_lens

    wavelength = cg_main_lens.parameters.spectral_wavelength
    for surface in cg_main_lens.parameters.surfaces:
        if surface.type > 0 and surface.v_number > 0 and surface.ior > 0:
            new_ior = resources.glass_material_list.calculateIOR(wavelength*0.001, surface.glass_material_idx, surface.glass_material_offset)
            surface.ior = new_ior
    lens_math.calc_IOR_ratios()
    

    for surface in cg_main_lens.parameters.surfaces:
        name = surface.name[3:]
        match surface.type:
            case 1:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Spheric_Glass_Material_{name}']
            case 2:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Aspheric_Glass_Material_{name}']
            case 3:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Plane_Glass_Material_{name}']
            case 5:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Cylindrical_Glass_Material_{name}']
            case _:
                continue
        # Set ior ratio
        surface_material.node_tree.nodes['IOR'].outputs['Value'].default_value = surface.ior_ratio

def update_fresnel(self, context):
    cg_main_lens = bpy.data.scenes[0].cg_main_lens
    for surface in cg_main_lens.parameters.surfaces:
        name = surface.name[3:]
        match surface.type:
            case 1:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Spheric_Glass_Material_{name}']
            case 2:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Aspheric_Glass_Material_{name}']
            case 3:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Plane_Glass_Material_{name}']
            case 5:
                surface_material: bpy.types.Material = bpy.data.materials[f'cg.Cylindrical_Glass_Material_{name}']
            case _:
                continue
        # Connect correct output material with/without reflective nodes
        if cg_main_lens.parameters.fresnel_activated:
            surface_material.node_tree.links.new(surface_material.node_tree.nodes['Mix Shader'].outputs[0], surface_material.node_tree.nodes['Material Output'].inputs['Surface'])
        else:
            surface_material.node_tree.links.new(surface_material.node_tree.nodes['Refraction BSDF'].outputs[0], surface_material.node_tree.nodes['Material Output'].inputs['Surface'])

# ------------------------------------------------------------------------
#    Data classes
# ------------------------------------------------------------------------

class description(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty(name="Main Lens Name", default = '')
    manufacturer: bpy.props.StringProperty(name="Main Lens Manufacturer", default = '')
    model: bpy.props.StringProperty(name="Main Lens Model", default = '')
    patent: bpy.props.StringProperty(name="Main Lens Patent", default = '')

    def reset(self):
        """_summary_

        Returns:
            _type_: _description_
        """
        self.name = self.name.default
        self.manufacturer = self.manufacturer.default
        self.model = self.manufacturmodeler.default
        self.patent = self.patent.default

class properties(bpy.types.PropertyGroup):
    
    # Zoom lens parameters
    is_zoom: bpy.props.BoolProperty(name="is_zoom", default = False)
    zoom_max_amount : bpy.props.IntProperty(name="zoom_max_amount", default = 0)
    zoom_amount: bpy.props.FloatProperty(name="zoom_amount", default = 0)
    zoom_poly: bpy.props.CollectionProperty(type=list_float)
    zoom_focal_lengths: bpy.props.CollectionProperty(type=float_item)
    current_focal_length: bpy.props.FloatProperty(name="current_focal_length", default = 0) # distance from principal plane p_2 (EFL)

    # Parameters related to refocusing via moving lens groups
    is_dynamic_focus: bpy.props.BoolProperty(name="is_dynamic_focus", default = False)
    focus_max_alpha: bpy.props.IntProperty(name="focus_max_alpha", default = 0)
    focus_alpha: bpy.props.FloatProperty(name="focus_alpha", default = 0) # 0=infinity, focus_max_alpha=smallest focus distance
    focus_poly: bpy.props.CollectionProperty(type=list_float)
    focus_distances: bpy.props.CollectionProperty(type=float_item)

    # Distance from aperture to sensor according to patent data
    dist_main_lens_to_sensor: bpy.props.FloatProperty(name="dist_main_lens_to_sensor", default = 0)

    # Principal plane positions for focus calculations - for H_scene, the frame axis points from the aperture into the scene, for H_cam, the coordinate frame is reversed
    H_scene: bpy.props.FloatProperty(name="H_scene", default = 0)
    H_cam: bpy.props.FloatProperty(name="H_cam", default = 0)

    # Index of aperture element in the list of lens surfaces
    aperture_idx: bpy.props.IntProperty(name="aperture_idx", default = -1)

    # Location and radius of entrance pupil
    entrance_pupil: bpy.props.FloatProperty(name="entrance_pupil", default = 0)
    entrance_pupil_radius: bpy.props.FloatProperty(name="entrance_pupil_radius", default = 0)
    # Location and radius of exit pupil - this pupil's location is given in the same coordinate system as H_cam, i.e. the frame axis points from the aperture into the camera
    exit_pupil: bpy.props.FloatProperty(name="exit_pupil", default = 0)
    exit_pupil_radius: bpy.props.FloatProperty(name="exit_pupil_radius", default = 0)

    # Pupil magnification values for paraxial and half angle
    pupil_magnification_paraxial: bpy.props.FloatProperty(name="pupil_magnification_paraxial", default = 1)
    pupil_magnification: bpy.props.FloatProperty(name="pupil_magnification_paraxial", default = 1)

    # Ratio between aperture size and entrance pupil size
    aperture_entrance_ratio: bpy.props.FloatProperty(name="aperture_entrance_ratio", default = 1)

    # Effective working number which also considers the working distance
    working_f_number: bpy.props.FloatProperty(name="aperture_entrance_ratio", default = 0)

    # Specifies whether the glass material parameters are known and can be used for wavelength dependent IORs
    glass_materials_known: bpy.props.BoolProperty(name="glass_materials_known", default = False)

    # Maximum lens height in mm
    max_lens_height: bpy.props.FloatProperty(name="max_lens_height", default = 0)

    # Distance of first\last lens vertex from aperture
    dist_first_vertex: bpy.props.FloatProperty(name="max_lens_height", default = 0)
    dist_last_vertex: bpy.props.FloatProperty(name="max_lens_height", default = 0)

    def reset(self):
        """_summary_

        Returns:
            _type_: _description_
        """
        for prop in self.bl_rna.properties:
            if hasattr(prop, "default"):
                setattr(self, prop.identifier, prop.default)
            if prop.type == 'COLLECTION':
                collection = getattr(self, prop.identifier)
                collection.clear()

class parameters(bpy.types.PropertyGroup):
    ### Meta parameters for creation
    # Edge length of triangles for mesh creation
    patch_size: bpy.props.FloatProperty(name = "",description="Edge length of a lens triangle in mm.",default = 0.2,min = 0.01,max = 1000.0)

    ### Lens data
    # Lens element surface as read from a lens file
    surfaces: bpy.props.CollectionProperty(type=lens_surface.lens_surface)

    ### Configuration
    # Target zoom focal length - only available for zoom lenses
    zoom: bpy.props.FloatProperty(name = "", description = "Zoom focal length in mm.", default = 100, min = 0, max = 999999, update = update_zoom)
    # If true, the lens is refocused upon changing the zoom
    zoom_refocus: bpy.props.BoolProperty(name = "", description = "Refocus after zoom changed", default = True)

    # Wavelength to base the IORs of the lens elements on
    spectral_wavelength: bpy.props.FloatProperty(
        name = "",
        description = "Wavelength in nm used for the setting the lens IORs",
        default = 587.56,min = 300.0,max = 800.0,
        update = update_spectral_wavelength
    )
    # Activate/deactivate reflective component of the lens elements. In theory could result in advanced effects like lens flare, 
    # in practice this should be turned of since the number of samples is usually too low to see the effects
    fresnel_activated: bpy.props.BoolProperty(
        name = "",
        description = "If enabled, the glass materials will also have a reflective component. This is usually disabled since the lens coating properties are usually unknown and the effect (e.g. lens flares) without bi-directional ray tracing is negligible.",
        default = False,
        update = update_fresnel
    )

class main_lens(bpy.types.PropertyGroup):
    description: bpy.props.PointerProperty(type=description)
    properties: bpy.props.PointerProperty(type=properties)
    parameters: bpy.props.PointerProperty(type=parameters)
    

    def calculateFocusDistance(self, fix_main_lens: bool, dist_main_sensor:float) -> float:
        """Calculates the focus distance of the current configuration based on paraxial approximations

        Args:
            fix_main_lens (bool): True if focusing is performed by translating the whole lens, false if lens groups are moved separately
            dist_main_sensor (float): Should be the current value of prop_dist_main_sensor, but is only required in the case of a fixed main lens

        Returns:
            float: Focus distance in mm measured from the cameras aperture (per default placed at 0)
        """

        if fix_main_lens:
            # based on the thick lens equation (thin lens + principal planes)
            focus_distance = self.properties.H_scene + 1/(1/self.properties.current_focal_length - 1/(dist_main_sensor - self.properties.H_cam))
        else:
            # FD=1/(a*alpha^2+b*alpha)
            alpha_low = floor(self.properties.focus_alpha)
            alpha = self.properties.focus_alpha - alpha_low
            focus_distance = 1/np.polyval(self.properties.focus_poly[alpha_low].getItems(), alpha)
            
        return focus_distance

    def calculateFocusAlpha(self, fix_main_lens: bool, focus_distance: float):
        """Solves focus_distance=1/(a*alpha^2+b*alpha) for alpha

        Args:
            fix_main_lens (bool): True if focusing is performed by translating the whole lens, false if lens groups are moved separately
            focus_distance (float): Focus distance in mm measured from the cameras aperture (per default placed at 0)
        """

        if not fix_main_lens:
            # find correct poly
            poly_idx = 0
            while poly_idx < len(self.properties.focus_distances) and focus_distance < self.properties.focus_distances[poly_idx].value:
                poly_idx += 1


            poly = np.array(self.properties.focus_poly[poly_idx].getItems())
            poly[-1] -= 1/focus_distance
            roots = np.roots(poly)

            for root in roots:
                if not np.iscomplex(root):
                    root = np.real(root)
                    if root >= 0 and root <= 1:

                        self.properties.focus_alpha = poly_idx + root

    def calculateZoomAmount(self, zoom: float):
        """Calculates the zoom amount used for lens position interpolation for a given zoom focal length

        Args:
            zoom (float): Zoom focal length in mm
        """

        if self.properties.is_zoom:
            # find correct poly
            poly_idx = 0
            while poly_idx < len(self.properties.zoom_focal_lengths) and zoom > self.properties.zoom_focal_lengths[poly_idx].value:
                poly_idx += 1
            poly_idx = max(0, poly_idx-1)
            
            self.properties.zoom_amount = poly_idx + np.polyval(self.properties.zoom_poly[poly_idx].getItems(), zoom)

    def reset(self):
        """_summary_

        Returns:
            _type_: _description_
        """
        self.properties.reset()
        self.parameters.surfaces.clear()

