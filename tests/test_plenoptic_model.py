"""Consistency tests of plenoptic_gs/model.py (run without Blender):
    python tests/test_plenoptic_model.py
The inverse model (pixel -> ray, used by the OSL camera) must agree with the PlenoGS
forward projection (plenoptic_proj) copied from gsplat.
"""
import importlib.util, math, random, sys, pathlib

spec = importlib.util.spec_from_file_location(
    "model", pathlib.Path(__file__).resolve().parents[1] / "plenoptic_gs" / "model.py")
m = importlib.util.module_from_spec(spec); sys.modules["model"] = m; spec.loader.exec_module(m)

BASE = [
    m.PlenoParams(),                                                         # rabbit (Raytrix)
    m.PlenoParams(width=4752, height=3168, mla_center_x=2376, mla_center_y=1584,
                  mla_diameter=27.248, pix=0.003367, F=25, M=0.1124746697818368,
                  s=0.1284540739392159),                                     # virtual_scene_pleno_20
]
CASES = []
for b in BASE:
    for orient in (0, 1):
        for pitch in (False, True):
            CASES.append(b.replace(grid_orientation=orient, pitch=pitch, ox=0.05, oy=-0.03))


def point_on_ray(o, d, Z):
    t = (Z - o[2]) / d[2]
    return o[0] + t * d[0], o[1] + t * d[1], Z


def test_hex_roundtrip():
    rnd = random.Random(0)
    for c in CASES:
        for _ in range(500):
            q, r = rnd.randint(-60, 60), rnd.randint(-60, 60)
            x, y = m.lens_center(c, q, r)
            assert m.nearest_lens(c, x, y) == (q, r)


def test_ideal_ray_reprojects():
    rnd = random.Random(1)
    worst = 0.0
    for c in CASES:
        n = 0
        while n < 300:
            u, v = rnd.uniform(0, c.width), rnd.uniform(0, c.height)
            ray = m.pixel_ray_ideal(c, u, v)
            if ray is None:
                continue
            n += 1
            q, r, *_ = m.pixel_lens(c, u, v)
            lx, ly = m.lens_center(c, q, r)
            for Z in (40.0, 300.0, 2000.0, 1e5):
                X, Y, _ = point_on_ray(*ray, Z)
                pu, pv = m.project(c, X, Y, Z, lx, ly)
                worst = max(worst, abs(pu - u), abs(pv - v))
    assert worst < 1e-6, worst


def test_realistic_focus():
    """Rays of one pixel through a thin microlens converge on the in-focus depth of its type,
    at the point the pinhole model maps to that pixel."""
    rnd = random.Random(2)
    for c in CASES:
        c = c.replace(ml_types=3)
        for _ in range(100):
            u, v = rnd.uniform(0, c.width), rnd.uniform(0, c.height)
            q, r, *_ = m.pixel_lens(c, u, v, use_pitch=True)
            f = c.f_ml[m.lens_type(q, r, 3)]
            z2, vd, Z = m.in_focus_depth(c, f)
            if not (Z > c.F):
                continue
            lx, ly = m.lens_center(c, q, r)
            for _ in range(5):
                ray = m.pixel_ray_realistic(c, u, v, rnd.random(), rnd.random())
                X, Y, _ = point_on_ray(*ray, Z)
                pu, pv = m.project(c, X, Y, Z, lx, ly)
                assert abs(pu - u) < 1e-5 and abs(pv - v) < 1e-5, (pu - u, pv - v)


def test_disparity_inverse():
    for c in CASES:
        for Z in (30.0, 100.0, 1000.0):
            d = m.disparity_of_depth(c, Z)
            assert abs(m.depth_of_disparity(c, d) - Z) < 1e-6 * Z


def test_lens_type_neighbours_differ():
    for (dq, dr) in ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)):
        for q in range(-5, 5):
            for r in range(-5, 5):
                assert m.lens_type(q, r, 3) != m.lens_type(q + dq, r + dr, 3)


def test_matched_f_number_touching():
    """With the matched f-number the micro-image of a uniform scene has the gate diameter."""
    c = m.PlenoParams()
    N = m.matched_f_number(c)
    c = c.replace(f_number=N)
    # pixel on the micro-image border along x of the central lens: ray through lens centre
    q, r = m.nearest_lens(c, c.width / 2, c.height / 2)
    lx, ly = m.lens_center(c, q, r)
    gx, gy = m.micro_image_center(c, lx, ly)
    R = c.gate_diameter / 2
    # trace through this lens' centre (pinhole) for pixels just inside / outside its gate
    assert m._trace(c, gx + 0.97 * R, gy, lx, ly, None, None, None) is not None
    assert m._trace(c, gx + 1.03 * R, gy, lx, ly, None, None, None) is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
