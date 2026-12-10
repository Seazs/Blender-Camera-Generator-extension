# ------------------------------------------------------------------------
#    Pure-python reference of the PlenoGS plenoptic camera model
#
#    Mirrors gsplat (PlenoGS) exactly:
#      - gsplat/cuda/include/Plenoptic.cuh : hex grid, micro-image centres (pitch)
#      - gsplat/cuda/include/Utils.cuh     : plenoptic_proj (thin main lens +
#                                            pinhole microlens projection)
#      - gsplat/plenoptic/utils.py         : disparity <-> depth
#    and adds the inverse direction (pixel -> camera ray) used by the OSL camera
#    (plenoptic_camera.osl must stay in sync with pixel_ray_* below).
#
#    No Blender import here: the module is usable (and tested) outside Blender.
#
#    Conventions (same as PlenoGS)
#    -----------------------------
#    * Camera frame = COLMAP/OpenCV: X right, Y down, Z forward (into the scene).
#      The main lens is a thin lens of focal F at the origin.
#    * The MLA is at distance F + M behind the main lens, the sensor at s behind
#      the MLA. Lengths (pix, F, M, s, ox, oy) share one unit (mm in cameras.txt).
#    * Pixel coordinates: (0, 0) = top-left image corner, pixel (i, j) covers
#      [j, j+1] x [i, i+1]; its centre is (j + 0.5, i + 0.5).
#    * Sensor frame (length unit): x_s = (u - W/2) * pix, y_s = (v - H/2) * pix.
#      A point at sensor-frame position x_s is at camera-frame lateral position
#      ox - x_s (the read-out is flipped, so the image is upright).
#    * Microlens (q, r) has its optical centre at the sensor-frame position of
#      its pixel centre plenoptic_lens_center(q, r).
# ------------------------------------------------------------------------

import math
from dataclasses import dataclass, replace

SQRT3 = math.sqrt(3.0)


@dataclass(frozen=True)
class PlenoParams:
    width: int = 3840               # sensor size [px]
    height: int = 2160
    mla_center_x: float = 1912.17   # MLA grid origin [px]
    mla_center_y: float = 1092.96
    mla_diameter: float = 34.978    # microlens pitch [px]
    pix: float = 0.00224            # pixel size [mm]
    F: float = 25.0                 # main-lens focal length [mm]
    M: float = -0.0399              # main-lens focal plane -> MLA [mm]
    s: float = 0.3643               # MLA -> sensor [mm]
    ox: float = 0.0                 # main-lens optical centre offset [mm]
    oy: float = 0.0
    grid_orientation: int = 0       # 0 horizontal (pointy-top), 1 vertical (flat-top)
    pitch: bool = True              # micro-image centre != microlens centre

    # --- realistic model only ---
    f_number: float = 0.0           # main lens; <= 0: unlimited aperture
    ml_types: int = 1               # 1 or 3 microlens types
    f_ml: tuple = (0.546, 0.455, 0.410)  # microlens focal lengths [mm] per type

    @property
    def mla_rotation(self) -> float:
        """Value written in cameras.txt (PlenoGS reads 0 -> horizontal, pi/2 -> vertical)."""
        return 0.0 if self.grid_orientation == 0 else math.pi / 2

    @property
    def pitch_factor(self) -> float:
        """(F + M + s) / (F + M)  (micro-image / microlens magnification)."""
        return (self.F + self.M + self.s) / (self.F + self.M)

    @property
    def gate_diameter(self) -> float:
        return self.mla_diameter * (self.pitch_factor if self.pitch else 1.0)

    @property
    def o_px(self):
        """Main-lens optical centre on the sensor [px]."""
        return (self.ox / self.pix + self.width / 2.0, self.oy / self.pix + self.height / 2.0)

    @property
    def focus_distance(self) -> float:
        """Object depth Z [length] conjugate to the MLA plane (inf if M == 0)."""
        if abs(self.M) < 1e-12:
            return math.inf
        return self.F * (self.F + self.M) / self.M

    def replace(self, **kw) -> "PlenoParams":
        return replace(self, **kw)


# ------------------------------------------------------------------ hex grid
def nearest_lens(c: PlenoParams, px: float, py: float):
    """plenoptic_nearest_lens: axial (q, r) of the hex cell containing (px, py)."""
    size = c.mla_diameter / SQRT3
    x = px - c.mla_center_x
    y = -py + c.mla_center_y
    if c.grid_orientation == 0:
        q_frac = (SQRT3 / 3.0 * x - 1.0 / 3.0 * y) / size
        r_frac = (2.0 / 3.0 * y) / size
    else:
        q_frac = (2.0 / 3.0 * x) / size
        r_frac = (-1.0 / 3.0 * x + SQRT3 / 3.0 * y) / size
    s_frac = -q_frac - r_frac
    q = _roundf(q_frac)
    r = _roundf(r_frac)
    s_round = _roundf(s_frac)
    q_diff, r_diff, s_diff = abs(q - q_frac), abs(r - r_frac), abs(s_round - s_frac)
    if q_diff > r_diff and q_diff > s_diff:
        q = -r - s_round
    elif r_diff > s_diff:
        r = -q - s_round
    return q, r


def _roundf(x: float) -> int:
    """C roundf (half away from zero), unlike python's banker's round."""
    return int(math.floor(x + 0.5)) if x >= 0 else -int(math.floor(-x + 0.5))


def lens_center(c: PlenoParams, q: int, r: int):
    """plenoptic_lens_center: centre [px] of lens (q, r)."""
    size = c.mla_diameter / SQRT3
    if c.grid_orientation == 0:
        x = size * SQRT3 * (q + r / 2.0)
        y = size * 1.5 * r
    else:
        x = size * 1.5 * q
        y = size * SQRT3 * (r + q / 2.0)
    return x + c.mla_center_x, -y + c.mla_center_y


def micro_image_center(c: PlenoParams, lx: float, ly: float):
    """plenoptic_micro_image_center (pitch compensation)."""
    a = c.pitch_factor
    ox, oy = c.o_px
    return (lx - ox) * a + ox, (ly - oy) * a + oy


def lens_type(q: int, r: int, n_types: int) -> int:
    """Microlens type of lens (q, r): 3-colouring of the hex grid (neighbours differ)."""
    if n_types <= 1:
        return 0
    return (q - r) % 3


def pixel_lens(c: PlenoParams, u: float, v: float, use_pitch: bool = None):
    """Lens whose micro-image (gate) contains pixel position (u, v).

    Returns (q, r, gate_center_x, gate_center_y, gate_radius).
    With pitch compensation the micro-image grid is the lens grid scaled by the
    pitch factor around the optical centre o, so the cell is found in lens space.
    """
    use_pitch = c.pitch if use_pitch is None else use_pitch
    if use_pitch:
        a = c.pitch_factor
        ox, oy = c.o_px
        q, r = nearest_lens(c, (u - ox) / a + ox, (v - oy) / a + oy)
        lx, ly = lens_center(c, q, r)
        gx, gy = micro_image_center(c, lx, ly)
        return q, r, gx, gy, c.mla_diameter * a / 2.0
    q, r = nearest_lens(c, u, v)
    gx, gy = lens_center(c, q, r)
    return q, r, gx, gy, c.mla_diameter / 2.0


# ---------------------------------------------------------- forward model
def project(c: PlenoParams, X: float, Y: float, Z: float, lens_cx: float, lens_cy: float):
    """plenoptic_proj (mean only): pixel [px] of camera-frame point through lens centre."""
    W, H, pix, F, M, s = c.width, c.height, c.pix, c.F, c.M, c.s
    cx_mm = (lens_cx - W / 2.0) * pix
    cy_mm = (lens_cy - H / 2.0) * pix
    FmZ = F - Z
    x1, y1, z1 = F * X / FmZ, F * Y / FmZ, F * Z / FmZ
    x2 = -x1 - cx_mm + c.ox
    y2 = -y1 - cy_mm + c.oy
    z2 = -z1 - F - M
    x3 = s * x2 + z2 * (lens_cx * pix)
    y3 = s * y2 + z2 * (lens_cy * pix)
    return x3 / z2 / pix, y3 / z2 / pix


def z2_of_depth(c: PlenoParams, Z):
    """Signed distance MLA -> main-lens image of a point at camera depth Z."""
    z1 = c.F * Z / (c.F - Z)
    return -z1 - c.F - c.M


def disparity_of_depth(c: PlenoParams, Z):
    """Disparity [px] = s * D / z2 (inverse of PlenoGS disp_to_depth). Works on numpy arrays."""
    return c.s * c.mla_diameter / z2_of_depth(c, Z)


def depth_of_disparity(c: PlenoParams, disp):
    """PlenoGS disp_to_depth (with disparity already in px)."""
    z_raw = c.s * c.mla_diameter / disp
    return c.F * (z_raw + c.F + c.M) / (z_raw + c.M)


# ------------------------------------------------------------ inverse model
def _thin_lens(t_in: float, h: float, f: float) -> float:
    """Paraxial (exact for an ideal thin lens) slope change: t_out = t_in - h / f."""
    return t_in - h / f


def pixel_ray_ideal(c: PlenoParams, u: float, v: float, mask: bool = True):
    """Camera ray of pixel position (u, v) in the ideal (pinhole microlens) model.

    Returns (origin, direction) in the camera frame (origin on the main lens,
    direction with dz = 1, length unit of the params) or None if masked out.
    """
    q, r, gx, gy, gr = pixel_lens(c, u, v)
    if mask and (u - gx) ** 2 + (v - gy) ** 2 > gr * gr:
        return None
    lx, ly = lens_center(c, q, r)
    return _trace(c, u, v, lx, ly, None, None, None)


def pixel_ray_realistic(c: PlenoParams, u: float, v: float, rand_x: float, rand_y: float,
                        circular_lenses: bool = True):
    """Camera ray of pixel (u, v) in the realistic model (thin microlenses of 1 or 3
    focal lengths, finite main-lens aperture). rand_* in [0, 1) sample the microlens
    aperture uniformly. Returns (origin, direction) or None if the ray is vignetted."""
    q, r, _, _, _ = pixel_lens(c, u, v, use_pitch=True)
    lx, ly = lens_center(c, q, r)
    # uniform sample of the microlens disk (radius D/2 px)
    rad = c.mla_diameter / 2.0 * math.sqrt(rand_x)
    phi = 2.0 * math.pi * rand_y
    mx, my = lx + rad * math.cos(phi), ly + rad * math.sin(phi)
    f = c.f_ml[lens_type(q, r, c.ml_types)]
    return _trace(c, u, v, lx, ly, mx, my, f)


def _trace(c, u, v, lx, ly, mx, my, f_ml):
    pix, F, M, s = c.pix, c.F, c.M, c.s
    W2, H2 = c.width / 2.0, c.height / 2.0
    # camera-frame lateral positions [length]
    Sx, Sy = c.ox - (u - W2) * pix, c.oy - (v - H2) * pix          # sensor point
    Cx, Cy = c.ox - (lx - W2) * pix, c.oy - (ly - H2) * pix        # microlens centre
    if f_ml is None:          # pinhole microlens: ray through the lens centre
        mX, mY = Cx, Cy
        tx, ty = (Cx - Sx) / s, (Cy - Sy) / s
    else:
        mX, mY = c.ox - (mx - W2) * pix, c.oy - (my - H2) * pix
        tx = _thin_lens((mX - Sx) / s, mX - Cx, f_ml)
        ty = _thin_lens((mY - Sy) / s, mY - Cy, f_ml)
    # propagate MLA -> main lens (distance F + M)
    Lx, Ly = mX + tx * (F + M), mY + ty * (F + M)
    if c.f_number > 0:
        ap = F / (2.0 * c.f_number)
        if Lx * Lx + Ly * Ly > ap * ap:
            return None
    return (Lx, Ly, 0.0), (_thin_lens(tx, Lx, F), _thin_lens(ty, Ly, F), 1.0)


# ------------------------------------------------------------ helpers / info
def matched_f_number(c: PlenoParams) -> float:
    """Main-lens f-number whose micro-images (through the lens centres) just touch:
    aperture A with A * s / (F + M) = D_phys * (F + M + s) / (F + M)."""
    D_phys = c.mla_diameter * c.pix
    A = D_phys * (c.F + c.M + c.s) / c.s
    return c.F / A


def in_focus_depth(c: PlenoParams, f_ml: float):
    """Object depth Z sharply imaged by a thin microlens of focal f_ml.

    Microlens images the main-lens image at distance z2 (beyond the MLA, z2 > 0 is a
    virtual object) onto the sensor: 1/s = 1/f + 1/z2 -> z2 = 1 / (1/s - 1/f).
    Returns (z2, virtual_depth = z2 / s, Z) (Z = inf/negative if not reachable).
    """
    inv = 1.0 / c.s - 1.0 / f_ml
    if abs(inv) < 1e-15:
        return math.inf, math.inf, math.inf
    z2 = 1.0 / inv
    d_img = z2 + c.F + c.M                    # main-lens image distance
    if abs(d_img - c.F) < 1e-15:
        return z2, z2 / c.s, math.inf
    Z = c.F * d_img / (d_img - c.F)
    return z2, z2 / c.s, Z


def ml_focal_for_virtual_depth(c: PlenoParams, v: float) -> float:
    """Microlens focal length focusing a virtual depth v = z2 / s on the sensor."""
    z2 = v * c.s
    return 1.0 / (1.0 / c.s - 1.0 / z2)


def microlens_count(c: PlenoParams) -> int:
    """Number of lens centres inside the sensor (informative)."""
    n = 0
    q0, r0 = nearest_lens(c, c.width / 2.0, c.height / 2.0)
    rng = int(max(c.width, c.height) / c.mla_diameter) + 3
    for q in range(q0 - 2 * rng, q0 + 2 * rng + 1):
        for r in range(r0 - 2 * rng, r0 + 2 * rng + 1):
            x, y = lens_center(c, q, r)
            if 0 <= x < c.width and 0 <= y < c.height:
                n += 1
    return n
