# Description
Blender add-on for a plenoptic camera that matches the PlenoGS (gsplat) model, used to
create virtual plenoptic datasets. It started from the Blender add-on
[**Camera Generator**](https://gitlab.com/ungetym/blender-camera-generator) by *Tim Michels,
Arne Petersen, Luca Palmieri, Reinhard Koch*; its physical thick-lens camera generator has
been removed.

# PlenoGS plenoptic camera
New panel *Properties › Scene › PlenoGS Plenoptic Camera* (Blender ≥ 5.0). It adds an
idealised plenoptic camera that matches the PlenoGS (gsplat) model. The camera is a
Cycles OSL custom camera with two models:
- **ideal**: thin main lens + pinhole microlenses;
- **realistic**: thin microlenses of 1 or 3 focal lengths + a finite aperture.

The panel also places views (orbit, sphere, random, grid, line, curve) and exports a
dataset: images, a COLMAP `PLENOPTIC` sparse model, disparity, depth and an optional
pinhole twin. See [plenoptic_gs/README.md](plenoptic_gs/README.md).
