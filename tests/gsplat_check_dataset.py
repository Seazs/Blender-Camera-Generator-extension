"""Check an exported dataset with the real PlenoGS (gsplat) code. Run inside the gsplat
repo's environment (from gsplat/examples):

    python /path/to/CamGen_v2/tests/gsplat_check_dataset.py <dataset_dir>

* loads it with examples/datasets/colmap.py::Parser (depth_loss on);
* projects points3D with gsplat's reference plenoptic projection
  (gsplat/cuda/_torch_impl.py::_plenoptic_projection);
* for every copy landing inside its micro-image, compares the point depth with the
  depth decoded by PlenoGS from disparity/*.npy at that pixel. Points are on the
  surfaces, so apart from occluded copies the depths must agree.
"""
import json, os, sys

import numpy as np
import torch

sys.path.insert(0, os.getcwd())
from datasets.colmap import Parser  # noqa: E402
from gsplat.cuda._torch_impl import _plenoptic_projection  # noqa: E402

data_dir = sys.argv[1]
info = json.load(open(os.path.join(data_dir, "dataset_info.json")))
dmax = info["disparity"]["disparity_max"]
parser = Parser(data_dir, factor=1, normalize=False, test_every=8, max_disparity=dmax,
                depth_loss=True)
cam = parser.plenoptic_camera.with_render_settings(pitch=info["trainer_settings"]["pitch"])
pts = torch.tensor(parser.points, dtype=torch.float64)
print(f"{len(parser.image_names)} images, {len(pts)} points, cam: F={cam.F} M={cam.M} s={cam.s} pix={cam.pix}")

ok_all, n_all = 0, 0
for k, name in enumerate(parser.image_names):
    c2w = torch.tensor(parser.camtoworlds[k], dtype=torch.float64)
    w2c = torch.linalg.inv(c2w)
    means_c = (pts @ w2c[:3, :3].T + w2c[:3, 3]).float()
    covars = torch.eye(3).expand(len(pts), 3, 3) * (1e-5 * cam.F) ** 2
    out = _plenoptic_projection(means_c[None], covars[None].contiguous(), cam.width, cam.height,
                                cam, 0.3, 0.01 * cam.F, 1e10, 0.0, False, None)
    _, _, gids, radii, means2d, depths, _, _, centers, _ = out[:10]
    depth_map = parser.depth_maps[name]  # metres, from disparity/*.npy (PlenoGS decoding)
    u, v = means2d[:, 0].numpy(), means2d[:, 1].numpy()
    inside = np.hypot(u - centers[:, 0].numpy(), v - centers[:, 1].numpy()) < cam.gate_diameter / 2 - 1.5
    inside &= (u >= 0) & (v >= 0) & (u < cam.width) & (v < cam.height)
    j, i = u[inside].astype(int), v[inside].astype(int)
    Zp = depths.numpy()[inside]
    Zm = depth_map[i, j]
    good = (Zm > 0) & (np.abs(Zm - Zp) < 0.01 * Zp)
    occluded = (Zm > 0) & (Zm < Zp * 0.99)
    n = int(inside.sum())
    print(f"{name}: {n} copies inside micro-images, depth agrees {good.sum()}, occluded {occluded.sum()}, other {n - good.sum() - occluded.sum()}")
    ok_all += int(good.sum()); n_all += n - int(occluded.sum())

# Points are sampled on all faces, hidden ones included: an occluded copy sees a closer
# surface. Every non-occluded copy must find its own depth (a wrong projection would also
# land on farther surfaces or on the background).
frac = ok_all / max(n_all, 1)
print(f"TOTAL agreement {100 * frac:.1f}% over {n_all} non-occluded copies")
assert ok_all > 100 and frac > 0.97, frac
print("GSPLAT CHECK OK")
