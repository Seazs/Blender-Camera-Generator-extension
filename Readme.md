# PlenoGS Plenoptic Camera for Blender

A Blender add-on that simulates a **focused plenoptic camera** (Raytrix-like: main lens +
hexagonal microlens array) and turns any Blender scene into a **virtual plenoptic
dataset** with exact ground truth.

It was written for [**PlenoGS: Direct 3D Gaussian Splatting Training from Plenoptic Camera
Images**](https://lisa-vr.github.io/PlenoGS/) (A. Bienfait, S. Dury, D. Bonatto, LISA,
Université Libre de Bruxelles). The camera reproduces the PlenoGS projection model
exactly, and the datasets load directly in the PlenoGS (gsplat) trainer. Nothing in it is
tied to Gaussian splatting, though: see [Other uses](#other-uses).

It started from the Blender add-on
[**Camera Generator**](https://gitlab.com/ungetym/blender-camera-generator) by *Tim Michels,
Arne Petersen, Luca Palmieri, Reinhard Koch*. Its physical thick-lens camera generator
has been removed; only the plenoptic camera remains.

## Features
- **Two camera models**, rendered with a Cycles OSL custom camera:
  - **Ideal**: thin main lens + pinhole microlenses. This is exactly the PlenoGS model.
  - **Realistic**: thin microlenses with 1 or 3 different focal lengths (as in multi-focus
    Raytrix cameras) and a finite main-lens aperture, which gives defocus blur and vignetting.
- **Every intrinsic of the PlenoGS model**: resolution, MLA centre, micro-image diameter,
  pixel size, main-lens focal length F, MLA and sensor distances M and s, optical-centre
  offset, grid orientation, pitch compensation. The defaults are a real Raytrix calibration.
  A `cameras.txt` from a real dataset can be loaded.
- **View placement**: orbit, sphere band, random shell, planar grid, lateral line, or
  along a curve. One view per frame, keyframed on the camera.
- **Dataset export**:
  - images;
  - a COLMAP `PLENOPTIC` sparse model (`cameras.txt`, `images.txt`, `points3D.txt`);
  - per-pixel **disparity** and **depth** ground truth;
  - an optional **pinhole twin** of the dataset with the same poses.
- The export runs in a **background Blender process**, so you can keep working.
  The panel shows progress and has a *Cancel* button.

## Installation
Requires **Blender 5.0** or later. OSL custom cameras appeared in 5.0.

**Option A: clone into the add-ons folder** (best if you want to update with `git pull`).
```powershell
cd "$env:APPDATA\Blender Foundation\Blender\5.0\scripts\addons"
git clone https://github.com/Seazs/Blender-Camera-Generator-extension.git CamGen_v2
```
On Linux the folder is `~/.config/blender/5.0/scripts/addons`, and on macOS it is
`~/Library/Application Support/Blender/5.0/scripts/addons`.

**Option B: install from a zip.**
1. Download the repository as a zip.
2. Rename the folder inside it to `CamGen_v2` and re-zip it.
3. In Blender, go to *Edit › Preferences › Add-ons*, open the **⌄** menu at the top right,
   choose *Install from Disk…*, and pick the zip.

Then enable **PlenoGS Plenoptic Camera** in the add-on list. Keep the folder name
`CamGen_v2`: the test scripts import the add-on under that name.

**GPU rendering.** Use **OptiX** (NVIDIA RTX) or the CPU. With the CUDA backend, Cycles
renders OSL cameras black. The panel warns about this and has a *Use OptiX* button.

## Quick start
Everything is in *Properties › Scene › **PlenoGS Plenoptic Camera***.

1. **Create the camera.** Click *Create Camera*. This adds `PlenoGS_Camera`, sets it as
   the scene camera, and sets the render resolution. Look through it with Numpad 0 and
   switch the viewport to *Rendered* to see the micro-images live.
2. **Set the intrinsics** in the *Intrinsics* subpanel, either by hand or with *Load
   cameras.txt* from a real plenoptic dataset. The *Optical Model* subpanel shows derived
   values: pitch factor, micro-image diameter, the depth of the plane conjugate to
   the MLA, the matched f-number and, in realistic mode, the depth at which each
   microlens type is sharp.
3. **Choose the model.** *Ideal* is the PlenoGS model. *Realistic* needs 1 or 3
   microlens focal lengths: *Focal lengths from virtual depths* computes them from the
   virtual depths at which each lens type should be sharp. The *Match f-number* button (the small icon button next to
   the f-number) sets the aperture so that neighbouring micro-images just touch.
4. **Tune the render** in the *Render* subpanel: samples, exposure, pixel filter.
5. **Place the views.** Set a *Target* object (the views look at it), pick a method, set
   the number of views and the distances, then click *Generate Views*. Scrub the
   timeline to check them, or press *+* to add the current viewport pose as a view.
6. **Export.** Choose the output folder and the ground truth you want, then click
   *Export Dataset*. Each frame of the scene range becomes one image. The file is copied
   when you click, so later edits do not change a running export. The log is written to
   `<output>/export_log.txt`.

Ready-made scenes are in `demo/`. `plenogs_detailed.blend` has resolution targets
(Siemens stars, bar patterns), fine textures, editable texts and thin structures, which
makes it a good accuracy test.

### Output
```
images/0001.png …            plenoptic renders
sparse/0/cameras.txt         PLENOPTIC intrinsics (mm)
sparse/0/images.txt          world-to-camera poses (mm)
sparse/0/points3D.txt        points sampled on the visible meshes (mm, with colour)
disparity/0001.npy           disparity, PlenoGS encoding (disp / disparity_max * 255)
disparity_preview/0001.png   8-bit preview
depth/0001.npy               camera-frame depth Z in mm (0 = background)
pinhole/                     optional pinhole twin (COLMAP PINHOLE, metres)
dataset_info.json            all parameters and the settings to give the trainer
```

### Training with PlenoGS
Use `camera_model: plenoptic` and `data_factor: 1`. Set `pitch` and `disparity_max` to
the values in `dataset_info.json`. By default `disparity_max` is the micro-image diameter
D in pixels: disparity = D / v, and any point seen by at least two microlenses has
virtual depth v ≥ 1.

## Other uses
The camera and the exporter are generic. Beyond PlenoGS, the add-on is useful for:
- **Plenoptic depth estimation.** Exact disparity and depth maps for every view make a
  benchmark for disparity estimators and virtual-depth algorithms.
- **Calibration research.** The intrinsics are known exactly, so a calibration method
  can be checked against them. Render calibration targets, or change one parameter at a
  time: MLA rotation, centre, pitch.
- **Camera and MLA design.** Before building hardware, compare focal lengths, f-numbers,
  1 vs 3 microlens types, or MLA/sensor distances, and see their effect on depth of field
  and micro-image overlap.
- **Light-field processing.** Refocusing, all-in-focus rendering, sub-aperture
  extraction and super-resolution, tested on scenes with known geometry.
- **Other neural reconstructions.** NeRF or other 3D reconstruction methods adapted to
  plenoptic images, in a COLMAP-style format. The pinhole twin gives a conventional
  baseline with the same poses.
- **Teaching.** A visual way to see how micro-images, virtual depth and disparity relate.

## Documentation and tests
Technical details are in [plenoptic_gs/README.md](plenoptic_gs/README.md): the
equations, the camera frame conventions, the file formats, and how the ground truth is
computed. It also lists the test scripts. They check the camera against the PlenoGS
projection, the rendered micro-images against the model, and the exported depth against
Blender ray casts.

## Credits
- PlenoGS: A. Bienfait, S. Dury, D. Bonatto, LISA – ULB. Project page:
  <https://lisa-vr.github.io/PlenoGS/>
- Camera Generator, the original add-on: T. Michels, A. Petersen, L. Palmieri, R. Koch.
  Repository: <https://gitlab.com/ungetym/blender-camera-generator>
