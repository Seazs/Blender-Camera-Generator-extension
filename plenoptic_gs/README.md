# PlenoGS plenoptic camera (`plenoptic_gs/`)

Virtual focused-plenoptic (Raytrix-like) camera that matches the **PlenoGS** model
(gsplat fork, `gsplat/cuda/include/Plenoptic.cuh`, `Utils.cuh::plenoptic_proj`). It
renders with a **Cycles OSL custom camera** (Blender ≥ 5.0, CPU or OptiX) and exports
datasets that the PlenoGS `Parser` loads directly. It is independent of the physical
thick-lens CamGen pipeline.

UI: *Properties › Scene › PlenoGS Plenoptic Camera*.

## Models
| | Ideal (PlenoGS) | Realistic |
|---|---|---|
| main lens | thin lens F (optional aperture) | thin lens F, f-number (vignetting, blur) |
| microlenses | pinhole at each lens centre | thin lenses, 1 or 3 focal lengths, aperture sampled |
| micro-image of a pixel | hex cell of the lens grid, or of the pitch-compensated grid (`pitch`) | pitch-compensated grid (physical) |
| mask | optional disk = PlenoGS gate (D or D·pitch factor) | none (vignetting) |

Microlens type of lens `(q, r)` (axial coordinates of `plenoptic_nearest_lens`):
`(q - r) mod 3`, so neighbouring lenses always differ.
A thin microlens of focal f is sharp for `z2 = 1/(1/s - 1/f)`, virtual depth `v = z2/s`,
disparity `D/v`. *Focal lengths from virtual depths* sets f from v.

## Geometry (identical to PlenoGS)
* Camera frame: COLMAP (x right, y down, z forward), main lens at the camera object origin.
* MLA at F + M behind the main lens, sensor at s behind the MLA.
* Pixel (0,0) = top-left corner, pixel centres at +0.5.
* Lens (q, r) centre = `plenoptic_lens_center`. Sensor position x_s = (u − W/2)·pix
  corresponds to camera-frame lateral position ox − x_s.

`model.py` is the pure-Python reference (forward projection copied from gsplat plus the
inverse ray used by the shader). `plenoptic_camera.osl` is a line-by-line port of it.
**Keep the two in sync.**

## Workflow
1. *Create Camera*. Then set the intrinsics, or *Load cameras.txt* from a real dataset.
2. Choose *Ideal* or *Realistic*. *Match f-number* makes neighbouring micro-images touch.
3. *Views*: pick a method and click *Generate Views*. Each method keyframes one view
   per frame:
   * orbit;
   * Fibonacci sphere band;
   * random shell;
   * planar grid or lateral line around the current pose;
   * along a curve.
   *+* adds the current pose.
4. *Export Dataset* renders every frame of the scene range. It runs in a **background
   Blender process** on a copy of the file saved at launch, so this session stays usable;
   later edits do not affect a running export. The panel shows the progress and a
   *Cancel* button. The log is written to `<output>/export_log.txt`. The lock button
   exports inside the session instead, which blocks the interface.
   GPU rendering needs **OptiX**: with CUDA, OSL cameras render black. Use the
   *Use OptiX* button or render on the CPU.

```
images/0001.png …            plenoptic renders
sparse/0/cameras.txt         1 PLENOPTIC W H mla_cx mla_cy mla_rot D pix F M s ox oy 0 0 0 0 0   (mm)
sparse/0/images.txt          world->camera, t in mm (2nd line per image = id, as the PlenoGS loader needs)
sparse/0/points3D.txt        area-uniform samples on visible meshes (mm, material base colour)
disparity/0001.npy           disp/disparity_max*255, disp = s*D/z2 (exact inverse of disp_to_depth), 0 = none
disparity_preview/0001.png   8-bit preview (separate folder: the loader takes every file in disparity/)
depth/0001.npy               camera-frame Z in mm, 0 = none
pinhole/                     optional twin: same poses, PINHOLE fx = F/pix, metres
dataset_info.json            all parameters + trainer settings (pitch, disparity_max, ...)
```
The ground truth comes from a second, 1-spp render. It uses the ideal pinhole ray at
each pixel centre and writes world positions through a material override, so it is
exact (it does not average over samples).

Train with `camera_model: plenoptic`, `data_factor: 1`, and set `pitch` and
`disparity_max` to the values in `dataset_info.json`.
By default `disparity_max` = D, the micro-image diameter in px. Since disp = s·D/z2 = D/v,
every point seen by at least two microlenses (virtual depth v >= 1) has disp <= D.
Untick *Auto* to set the value by hand.

## Tests
```
python tests/test_plenoptic_model.py                                   # model vs PlenoGS projection
blender -b --factory-startup --python tests/blender_check_osl_camera.py # OSL render vs projection
blender -b --factory-startup --python tests/blender_check_export.py -- <out>  # export + depth vs ray_cast
blender -b --factory-startup --python tests/blender_check_background_export.py -- <out>  # background export + cancel
# in the gsplat repo (examples/): loads <out>/ideal with the real Parser and projects
# points3D with _torch_impl._plenoptic_projection against the exported depth
python <CamGen_v2>/tests/gsplat_check_dataset.py <out>/ideal
```
