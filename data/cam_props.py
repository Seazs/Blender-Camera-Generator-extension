# ------------------------------------------------------------------------
#  General (plenoptic) camera properties (combined main lens+MLA) like DoF
# ------------------------------------------------------------------------
import bpy
from dataclasses import dataclass
from .helper import float_item

class camera_properties(bpy.types.PropertyGroup):
    # DoF minimum and maximum distances for different microlens types
    DoF_min: bpy.props.CollectionProperty(type=float_item)
    DoF_max: bpy.props.CollectionProperty(type=float_item)

