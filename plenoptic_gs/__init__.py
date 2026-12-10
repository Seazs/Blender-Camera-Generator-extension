# ------------------------------------------------------------------------
#    PlenoGS plenoptic camera: an idealised plenoptic camera matching the
#    PlenoGS (gsplat) model, rendered with a Cycles OSL custom camera, plus
#    view placement and dataset export (COLMAP PLENOPTIC + disparity).
#    (The original Camera Generator thick-lens pipeline has been removed.)
# ------------------------------------------------------------------------
import bpy
from bpy.props import PointerProperty

from . import background, export, operators, panel, properties, views

_classes = (properties.classes + operators.classes + views.classes + export.classes
            + background.classes + panel.classes)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.cg_plenogs = PointerProperty(type=properties.PlenoGSSettings)


def unregister():
    background.cancel()
    del bpy.types.Scene.cg_plenogs
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
