# ------------------------------------------------------------------------
#    PlenoGS plenoptic camera add-on.
#    Originally based on Camera Generator (Tim Michels et al.); the physical
#    thick-lens generator has been removed, only the PlenoGS camera remains.
# ------------------------------------------------------------------------

bl_info = {
    "name": "PlenoGS Plenoptic Camera",
    "author": "Tim Michels (Camera Generator), PlenoGS adaptation",
    "description": "Plenoptic camera matching the PlenoGS (gsplat) model: OSL camera, "
                   "view placement and dataset export.",
    "blender": (5, 0, 0),
    "version": (2, 0, 0),
    "location": "Properties > Scene > PlenoGS Plenoptic Camera",
    "warning": "",
    "category": "Camera",
}

from . import plenoptic_gs


def register():
    plenoptic_gs.register()


def unregister():
    plenoptic_gs.unregister()
