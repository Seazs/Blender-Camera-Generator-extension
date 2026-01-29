# ------------------------------------------------------------------------
#    Helper classes and functions for the data classes
# ------------------------------------------------------------------------

import bpy
from bpy.props import BoolProperty, CollectionProperty, FloatProperty
from bpy.types import PropertyGroup
from dataclasses import dataclass

from . import resources


class float_item(PropertyGroup):
    """ Work-around class to store list[float] via Blender's property system

    Args:
        PropertyGroup (_type_): _description_
    """
    value: FloatProperty(name="Float Value")

class list_float(PropertyGroup):
    """ Work-around classe to store list[list[float]] via Blender's property system

    Args:
        PropertyGroup (_type_): _description_

    Returns:
        _type_: _description_
    """
    items: CollectionProperty(type=float_item)
        
    def getItems(self) -> list[float]:
        result = []
        for f in self.items:
            result.append(f.value)
        return result
    
class virtual_properties(PropertyGroup):

    #
    update_dof: BoolProperty(name="update_dof", default = True)
    #
    aperture_update_coupled: BoolProperty(name="aperture_update_coupled", default = True)
    #
    update_sensor_lists: BoolProperty(name="update_sensor_lists", default = True)
    #
    zoom_min: FloatProperty(name = "zoom_min",description = "Zoom focal length minimum in mm.",default = 0,min = 0,max = 999999)
    #
    zoom_max: FloatProperty(name = "zoom_max",description = "Zoom focal length maximum in mm.",default = 500,min = 0,max = 999999)
    #
    focus_update_coupled: BoolProperty(name = "",description = "Helper property which is used to couple focus distance and main lens-to-sensor distance",default = True)
    #
    mla_H_update_coupled: BoolProperty(name = "",description = "Helper property which is used to couple MLA-sensor distance and MLA")

class component_modifiable(PropertyGroup):
    sensor: BoolProperty(name="sensor_fixed", default = True)
    aperture: BoolProperty(name="aperture_fixed", default = True)
    mla: BoolProperty(name="mla_fixed", default = True)
    num_mlis: BoolProperty(name="num_mlis_fixed", default = True)
    disparity: BoolProperty(name="disparity_fixed", default = True)