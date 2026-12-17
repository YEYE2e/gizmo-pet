"""Procedural pixel-art Gizmo renderer built from independent components.

The redesign follows the supplied Gizmo references: oversized peach/tan ears,
chocolate fur with a warm pixel-cluster shading, cream face patches and fluffy
belly, big glossy dark-brown eyes, coral nose, cream paws and little feet.

Everything is drawn in logical 96x104 space with hard palette indices (no
anti-aliasing, no semi-transparent pixels) and exported with nearest-neighbour
scaling. Poses only move the rig; no frame is authored as a separate bitmap.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Sequence

import numpy as np

from .config import (
    AMPLITUDES,
    CENTER_X,
    EAR_ANCHOR_L,
    EAR_ANCHOR_R,
    HEAD_CY,
    HEAD_NECK_PIVOT,
    LOGICAL_SIZE,
    PALETTE_INDEX,
    PALETTE_ORDER,
    RAMPS,
    VARIANTS,
    Variant,
)
from .raster import (
    Canvas,
    H,
    W,
    XX,
    YY,
    boundary,
    capsule_mask,
    circle_mask,
    dilate,
    ellipse_mask,
    erode,
    outer_outline,
    poly_mask,
    union,
)

XI, YI = np.meshgrid(np.arange(W, dtype=np.int32), np.arange(H, dtype=np.int32))


# ---------------------------------------------------------------------------
# Pose
# ---------------------------------------------------------------------------
@dataclass
class Pose:
    variant_key: str = "C"

    # whole character translation (pixels, rounded at composite time)
    dx: float = 0.0
    dy: float = 0.0

    # torso breathing / crouch
    breath: float = 0.0          # 0..1 local belly/chest bulge
    body_dy: float = 0.0
    lean: float = 0.0            # degrees of body shear (top moves with +)

    # head group
    head_dx: float = 0.0
    head_dy: float = 0.0
    head_tilt: float = 0.0       # degrees, + = top leans right

    # ears: positive = perk/raise, negative = droop
    ear_l_raise: float = 0.0
    ear_r_raise: float = 0.0
    ear_l_twist: float = 0.0
    ear_r_twist: float = 0.0

    # eyes
    eye_open_l: float = 1.0
    eye_open_r: float = 1.0
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    brow_l: float = 0.0          # + focused/curious, - sad, 0 relaxed
    brow_r: float = 0.0

    # face expression
    expression: str = "soft_smile"  # soft_smile,focus,happy_open,sad,curious,sleeping
    blush: float = 0.0

    # arms (global logical coords). None -> relaxed side pose.
    hand_l: tuple[float, float] | None = None
    hand_r: tuple[float, float] | None = None
    elbow_l: tuple[float, float] | None = None
    elbow_r: tuple[float, float] | None = None
    hand_open_l: float = 0.0
    hand_open_r: float = 0.0
    arms_front: bool = False

    # feet (centers). None -> standing default.
    foot_l: tuple[float, float] | None = None
    foot_r: tuple[float, float] | None = None

    # props / effects
    laptop: bool = False
    laptop_phase: float = 0.0

    # extra flags
    sleeping: bool = False
    happy_eyes: bool = False

    @property
    def variant(self) -> Variant:
        return VARIANTS[self.variant_key]

    def but(self, **kwargs) -> "Pose":
        return replace(self, **kwargs)


# ---------------------------------------------------------------------------
# Palette utilities
# ---------------------------------------------------------------------------
def _build_darken_map() -> dict[int, int]:
    out: dict[int, int] = {}
    for name, ramp in RAMPS.items():
        for i, col in enumerate(ramp):
            if i > 0:
                out[PALETTE_INDEX[col]] = PALETTE_INDEX[ramp[i - 1]]
    scalar = {
        "outline": "outline",
        "pupil_0": "pupil_0",
        "pupil_1": "pupil_0",
        "mouth_0": "outline",
        "nose_hi": "nose",
        "nose": "pink_2",
        "tongue": "pink_2",
    }
    for a, b in scalar.items():
        out[PALETTE_INDEX[a]] = PALETTE_INDEX[b]
    for i in range(len(PALETTE_ORDER)):
        out.setdefault(i, i)
    return out


DARKEN_MAP = _build_darken_map()
DARKEN_LUT = np.arange(len(PALETTE_INDEX), dtype=np.int16)
for _k, _v in DARKEN_MAP.items():
    DARKEN_LUT[_k] = _v


def _ramp_lut(names: Sequence[str]) -> np.ndarray:
    return np.array([PALETTE_INDEX[n] for n in names], dtype=np.int16)


def _block_noise(seed: int, cell: int = 3) -> np.ndarray:
    """Deterministic blocky pixel-cluster noise in [-1, 1]."""
    bx = (XI // cell).astype(np.int64)
    by = (YI // cell).astype(np.int64)
    n = (bx * 374761393 + by * 668265263 + (seed + 11) * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return ((n & 0xFFFF).astype(np.float32) / 32767.5) - 1.0


def _pixel_hash(seed: int = 0) -> np.ndarray:
    n = (XI.astype(np.int64) * 374761393 + YI.astype(np.int64) * 668265263 + (seed + 3) * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return ((n & 0xFFFF).astype(np.float32) / 32767.5) - 1.0


def _put_ramp(
    cv: Canvas,
    mask: np.ndarray,
    field: np.ndarray | float,
    names: Sequence[str],
    noise: float = 0.0,
    seed: int = 0,
    cell: int = 3,
) -> None:
    """Paint ``mask`` quantising a 0..1 brightness field into a palette ramp."""
    n = len(names)
    f = np.asarray(field, dtype=np.float32)
    if noise:
        f = f + noise * _block_noise(seed, cell)
    pos = np.clip((np.clip(f, 0.0, 0.9999) * n).astype(np.int16), 0, n - 1)
    lut = _ramp_lut(names)
    cv.put(mask, lut[pos])


def _ellipse_field(cx: float, cy: float, rx: float, ry: float, bias: float = 0.5, gain: float = 0.36) -> np.ndarray:
    nx = np.clip((XX - cx) / max(rx, 1e-3), -1.2, 1.2)
    ny = np.clip((YY - cy) / max(ry, 1e-3), -1.2, 1.2)
    return bias - gain * (0.58 * nx + 0.82 * ny)


def _rotate_point(x: float, y: float, cx: float, cy: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    dx, dy = x - cx, y - cy
    return cx + dx * c - dy * s, cy + dx * s + dy * c


def _unit(vx: float, vy: float) -> tuple[float, float]:
    n = math.hypot(vx, vy)
    if n < 1e-6:
        return 0.0, 1.0
    return vx / n, vy / n


def _rotate_vec(vx: float, vy: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return vx * c - vy * s, vx * s + vy * c


def _transform_canvas(cv: Canvas, deg: float = 0.0, pivot: tuple[float, float] = HEAD_NECK_PIVOT,
                      dx: float = 0.0, dy: float = 0.0) -> Canvas:
    """Crisp nearest-neighbour rotate/translate of an indexed canvas."""
    out = Canvas(cv.w, cv.h)
    px, py = pivot
    ox = XX - dx - px
    oy = YY - dy - py
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    sx = px + ox * c + oy * s
    sy = py - ox * s + oy * c
    ix = np.floor(sx).astype(np.int32)
    iy = np.floor(sy).astype(np.int32)
    valid = (ix >= 0) & (ix < cv.w) & (iy >= 0) & (iy < cv.h)
    src = cv.idx[np.clip(iy, 0, cv.h - 1), np.clip(ix, 0, cv.w - 1)]
    out.idx[valid] = src[valid]
    return out


def _shift_canvas(cv: Canvas, dx: int, dy: int) -> Canvas:
    if dx == 0 and dy == 0:
        return cv.copy()
    out = Canvas(cv.w, cv.h)
    out.put_canvas(cv, dx, dy)
    return out


def _paint_ring(cv: Canvas, mask: np.ndarray, color: str, clip: np.ndarray | None = None) -> np.ndarray:
    ring = outer_outline(mask, diag=True) & ~mask
    if clip is not None:
        ring &= clip
    cv.put(ring, color)
    return ring


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------
class GizmoRenderer:
    def __init__(self, variant_key: str = "C"):
        self.variant_key = variant_key
        self.v = VARIANTS[variant_key]
        self.eye_y = 45.4
        self.ex_l = CENTER_X - self.v.eye_sep / 2.0
        self.ex_r = CENTER_X + self.v.eye_sep / 2.0

    # ------------------------------------------------------------------ body
    def _draw_body(self, cv: Canvas, pose: Pose) -> None:
        v = self.v
        cx = CENTER_X
        br = max(0.0, min(1.0, pose.breath))
        cy = 77.4 + pose.body_dy
        rx = v.body_rx * (1.0 + 0.045 * br)
        ry = v.body_ry * (1.0 + 0.065 * br)

        torso = ellipse_mask(cx, cy, rx, ry, ss=2)
        # rounded shoulder fluff and lower-side fur tufts for a plush silhouette
        torso |= circle_mask(cx - rx * 0.74, cy - ry * 0.42, 4.6, ss=2)
        torso |= circle_mask(cx + rx * 0.74, cy - ry * 0.42, 4.6, ss=2)
        torso |= poly_mask([(cx - rx + 1.0, cy + 1.0), (cx - rx - 2.4, cy + 5.2), (cx - rx + 2.4, cy + 6.4)], ss=4)
        torso |= poly_mask([(cx + rx - 1.0, cy + 1.0), (cx + rx + 2.4, cy + 5.2), (cx + rx - 2.4, cy + 6.4)], ss=4)
        torso |= poly_mask([(cx - rx * 0.62, cy + ry * 0.72), (cx - rx * 0.35, cy + ry + 1.4), (cx - rx * 0.15, cy + ry * 0.82)], ss=4)
        torso |= poly_mask([(cx + rx * 0.62, cy + ry * 0.72), (cx + rx * 0.35, cy + ry + 1.4), (cx + rx * 0.15, cy + ry * 0.82)], ss=4)

        field = _ellipse_field(cx, cy, rx, ry, bias=0.65, gain=0.48)
        # warm rim light on the left shoulder, deeper shade lower-right
        field += 0.09 * np.clip(-(XX - cx) / rx, -1, 1) - 0.06 * np.clip((YY - cy) / ry, -1, 1)
        _put_ramp(cv, torso, field, ["brown_1", "brown_2", "brown_3", "brown_4", "brown_5", "brown_6"], noise=0.03, seed=1)

        # big fluffy cream belly (the signature Gizmo front)
        bcy = 79.0 + pose.body_dy
        brx = 10.4 * (1.0 + 0.04 * br)
        bry = 12.2 * (1.0 + 0.06 * br)
        belly = ellipse_mask(cx, bcy, brx, bry, ss=2)
        # scalloped fluffy lower edge and sides
        for ox, oy, rr in [(-7.4, 5.4, 2.7), (-3.6, 7.6, 2.7), (0.0, 8.2, 2.8), (3.6, 7.6, 2.7), (7.4, 5.4, 2.7),
                           (-8.2, 0.6, 2.4), (8.2, 0.6, 2.4), (-4.5, -7.8, 3.1), (0.0, -8.5, 3.4), (4.5, -7.8, 3.1)]:
            belly |= circle_mask(cx + ox, bcy + oy * (bry / 12.2), rr * (brx / 10.4), ss=2)
        belly &= torso
        bfield = _ellipse_field(cx, bcy, brx, bry, bias=0.86, gain=0.52)
        bfield += 0.07 * np.clip(-(XX - cx) / brx, -1, 1)
        # dither the shadow edge with the blocky texture
        bfield += 0.04 * _block_noise(4, 2) * np.clip((YY - (bcy - 2)) / 12.0, 0, 1)
        _put_ramp(cv, belly, bfield, ["cream_2", "cream_3", "cream_4", "cream_5", "white"], noise=0.018, seed=2, cell=2)

        # chest tuft peeking under the chin
        chest = ellipse_mask(cx, 64.4 + pose.body_dy, 7.6, 4.0, ss=2)
        chest |= circle_mask(cx - 4.6, 66.2 + pose.body_dy, 2.6, ss=2)
        chest |= circle_mask(cx + 4.6, 66.2 + pose.body_dy, 2.6, ss=2)
        chest &= torso
        _put_ramp(cv, chest, _ellipse_field(cx, 65.0, 7.0, 4.0, bias=0.78, gain=0.40),
                  ["cream_3", "cream_4", "cream_5", "white"], noise=0.03, seed=5, cell=2)

    # ------------------------------------------------------------------ legs
    def _draw_legs(self, cv: Canvas, pose: Pose) -> None:
        cx = CENTER_X
        defaults = [((cx - 9.3, 95.0), -1), ((cx + 9.3, 95.0), 1)]
        for (fx, fy), side in [
            ((pose.foot_l if pose.foot_l is not None else defaults[0][0]), -1),
            ((pose.foot_r if pose.foot_r is not None else defaults[1][0]), 1),
        ]:
            hip = (cx + side * 7.6, 88.2)
            leg = capsule_mask(hip, (fx, fy - 2.0), 3.9, 3.2)
            _put_ramp(cv, leg, _ellipse_field(fx, fy - 4.0, 5.0, 6.0, bias=0.52, gain=0.34),
                      ["brown_1", "brown_2", "brown_3", "brown_4", "brown_5"], noise=0.04, seed=6 + side)

            foot = ellipse_mask(fx, fy, 7.25, 4.05, ss=2)
            # three rounded toes on the lower rim
            for ox in (-4.05, 0.0, 4.05):
                foot |= circle_mask(fx + ox, fy + 2.2 - (0.35 if ox == 0 else 0.0), 1.85, ss=2)
            ffield = _ellipse_field(fx, fy, 6.9, 4.2, bias=0.88, gain=0.44)
            _put_ramp(cv, foot, ffield, ["tan_1", "tan_2", "tan_3", "tan_4", "tan_5"], noise=0.035, seed=8 + side, cell=2)
            # toe separations and rosy toe beans
            sep = np.zeros((H, W), dtype=bool)
            for ox in (-2.05, 2.05):
                sep |= (np.abs(XX - (fx + ox)) <= 0.55) & (YY >= fy + 0.2) & (YY <= fy + 3.8)
            sep &= foot
            cv.put(sep, "brown_2")
            for ox in (-3.9, 0.0, 3.9):
                pad = ellipse_mask(fx + ox, fy + 2.65, 0.95, 0.7, ss=2) & foot & ~sep
                cv.put(pad, "pink_3")
            # tiny highlight on the upper-left of the foot
            hl = ellipse_mask(fx - 2.6, fy - 1.7, 2.2, 1.1, ss=2) & foot & ~sep
            cv.put(hl, "cream_5")

    # ------------------------------------------------------------------ arms
    def _default_hand(self, side: int) -> tuple[tuple[float, float], tuple[float, float]]:
        if side < 0:
            return (26.2, 75.0), (27.7, 82.0)
        return (69.8, 75.0), (68.3, 82.0)

    def _draw_arm_side(self, cv: Canvas, pose: Pose, side: int) -> None:
        cx = CENTER_X
        if side < 0:
            hand = pose.hand_l if pose.hand_l is not None else self._default_hand(-1)[1]
            elbow = pose.elbow_l if pose.elbow_l is not None else self._default_hand(-1)[0]
            open_amt = max(0.0, min(1.0, pose.hand_open_l))
        else:
            hand = pose.hand_r if pose.hand_r is not None else self._default_hand(1)[1]
            elbow = pose.elbow_r if pose.elbow_r is not None else self._default_hand(1)[0]
            open_amt = max(0.0, min(1.0, pose.hand_open_r))

        shoulder = (cx + side * 13.6, 68.6)
        upper = capsule_mask(shoulder, elbow, 3.7, 3.1)
        fore = capsule_mask(elbow, hand, 3.0, 2.45)
        arm = upper | fore
        _put_ramp(cv, arm, _ellipse_field((shoulder[0] + hand[0]) / 2, (shoulder[1] + hand[1]) / 2, 10.0, 12.0,
                                         bias=0.57, gain=0.40),
                  ["brown_1", "brown_2", "brown_3", "brown_4", "brown_5", "brown_6"], noise=0.028, seed=12 + side)

        # paw: rounded cream mitten with three fingers oriented along forearm
        hx, hy = hand
        dx, dy = _unit(hx - elbow[0], hy - elbow[1])
        nx, ny = -dy, dx  # perpendicular
        palm = ellipse_mask(hx, hy, 3.65, 3.35, ss=2)
        for k in (-1, 0, 1):
            ang = k * (25.0 + 13.0 * open_amt)
            fx_dir, fy_dir = _rotate_vec(dx, dy, ang)
            base = (hx + fx_dir * 1.6, hy + fy_dir * 1.6)
            length = 1.15 + 2.45 * open_amt
            tip = (hx + fx_dir * (1.7 + length), hy + fy_dir * (1.7 + length))
            palm |= capsule_mask(base, tip, 1.42, 1.18)
        pfield = _ellipse_field(hx, hy, 4.5, 4.5, bias=0.84, gain=0.42)
        _put_ramp(cv, palm, pfield, ["tan_2", "tan_3", "tan_4", "tan_5", "cream_5"], noise=0.03, seed=15 + side, cell=2)
        # finger creases between the three digits
        for k in (-1, 1):
            ang = k * (18.0 + 11.0 * open_amt)
            fx_dir, fy_dir = _rotate_vec(dx, dy, ang)
            p0 = (hx + nx * k * 1.05 + fx_dir * 1.4, hy + ny * k * 1.05 + fy_dir * 1.4)
            p1 = (hx + nx * k * 1.25 + fx_dir * (2.4 + 1.0 * open_amt), hy + ny * k * 1.25 + fy_dir * (2.4 + 1.0 * open_amt))
            crease = capsule_mask(p0, p1, 0.55, 0.55)
            cv.put(crease & palm, "brown_2")
        # small pad/highlight on the paw
        hl = circle_mask(hx - 1.3, hy - 1.4, 1.05, ss=2) & palm
        cv.put(hl, "cream_5")
        pad = ellipse_mask(hx + 0.6, hy + 1.2, 1.35, 0.95, ss=2) & palm
        cv.put(pad, "pink_3")

    def _draw_arm(self, cv: Canvas, pose: Pose, side: str) -> None:
        self._draw_arm_side(cv, pose, -1 if side == "L" else 1)

    def _draw_arms(self, cv: Canvas, pose: Pose) -> None:
        self._draw_arm_side(cv, pose, -1)
        self._draw_arm_side(cv, pose, 1)

    # ------------------------------------------------------------------ ears
    def _draw_ear(self, cv: Canvas, pose: Pose, side: str) -> None:
        v = self.v
        left = side == "L"
        ax, ay = EAR_ANCHOR_L if left else EAR_ANCHOR_R
        raise_deg = pose.ear_l_raise if left else pose.ear_r_raise
        twist = pose.ear_l_twist if left else pose.ear_r_twist
        angle = (v.ear_raise + raise_deg + 15.0 * twist) * (1.0 if left else -1.0)
        base = [(2.5, -10.0), (-8.5, -18.0), (-24.0, -23.0), (-22.0, -12.0), (-14.0, -3.0), (-1.5, 6.5)]
        pts: list[tuple[float, float]] = []
        for lx, ly in base:
            x = lx * v.ear_width * (1.0 if left else -1.0)
            y = ly * v.ear_len
            rx, ry = _rotate_vec(x, y, angle)
            pts.append((ax + rx, ay + ry))
        ear = poly_mask(pts, ss=4)
        if not ear.any():
            return

        # outer ear in warm tan / peach
        field = _ellipse_field(CENTER_X, 34.0, 36.0, 32.0, bias=0.66, gain=0.46)
        field += 0.12 * np.clip((-(XX - CENTER_X) if left else (XX - CENTER_X)) / 30.0, -1, 1)
        _put_ramp(cv, ear, field, ["tan_2", "tan_3", "tan_4", "tan_5"], noise=0.035, seed=21 + int(left), cell=2)

        # rosy/cream inner ear, eroded away from the fur rim
        inner = erode(ear, 2, diag=True)
        inner |= (erode(ear, 1, diag=False) & (np.abs(YY - 30.0) < 8.0) & (np.abs(XX - ax) < 12.0))
        if inner.any():
            ifield = _ellipse_field(CENTER_X, 32.0, 30.0, 28.0, bias=0.62, gain=0.45)
            _put_ramp(cv, inner, ifield, ["tan_3", "pink_3", "pink_4", "tan_5"], noise=0.03, seed=23 + int(left), cell=2)
            # two soft ear creases pointing toward the tip
            for lx0, ly0, lx1, ly1 in [(-6.0, -7.0, -16.5, -14.5), (-9.0, -1.0, -19.0, -7.0)]:
                p0 = _rotate_vec(lx0 * v.ear_width * (1.0 if left else -1.0), ly0 * v.ear_len, angle)
                p1 = _rotate_vec(lx1 * v.ear_width * (1.0 if left else -1.0), ly1 * v.ear_len, angle)
                crease = capsule_mask((ax + p0[0], ay + p0[1]), (ax + p1[0], ay + p1[1]), 0.62, 0.48)
                cv.put(crease & inner, "pink_1")
            # inner lower-edge shading
            low = inner & boundary(ear, diag=True) & (YY > ay - 3.0)
            cv.put(low, "tan_2")

        # brown fur at the ear base where it meets the head, plus cream fluff dots
        base_mask = ellipse_mask(ax + (2.2 if left else -2.2), ay + 1.6, 5.4, 6.2, ss=2) & ear
        _put_ramp(cv, base_mask, _ellipse_field(ax, ay, 6.0, 6.5, bias=0.55, gain=0.35),
                  ["brown_1", "brown_2", "brown_3", "brown_4"], noise=0.05, seed=27 + int(left))
        fluff = circle_mask(ax - (2.0 if left else -2.0), ay - 4.4, 1.55, ss=2) & ear
        cv.put(fluff, "cream_4")
        fluff2 = circle_mask(ax - (5.2 if left else -5.2), ay - 1.4, 1.1, ss=2) & ear
        cv.put(fluff2, "cream_5")

    # ------------------------------------------------------------------ head
    def _head_masks(self, pose: Pose) -> dict[str, np.ndarray]:
        v = self.v
        cx = CENTER_X
        cy = 47.0
        head = ellipse_mask(cx, cy, v.head_rx, v.head_ry, ss=2)
        tufts = np.zeros((H, W), dtype=bool)
        # fluffy cheek tufts and a soft crown tuft
        tufts |= poly_mask([(cx - v.head_rx + 3.6, cy + 1.6), (cx - v.head_rx - 2.6, cy + 5.2), (cx - v.head_rx + 1.8, cy + 8.2)], ss=4)
        tufts |= poly_mask([(cx + v.head_rx - 3.6, cy + 1.6), (cx + v.head_rx + 2.6, cy + 5.2), (cx + v.head_rx - 1.8, cy + 8.2)], ss=4)
        tufts |= poly_mask([(cx - 5.6, cy - v.head_ry + 4.4), (cx - 3.1, cy - v.head_ry - 2.2), (cx - 0.4, cy - v.head_ry + 3.6)], ss=4)
        tufts |= poly_mask([(cx - 1.3, cy - v.head_ry + 3.3), (cx + 1.1, cy - v.head_ry - 3.0), (cx + 3.4, cy - v.head_ry + 3.4)], ss=4)
        head_all = head | tufts

        eye_sep = v.eye_sep
        patch_l = ellipse_mask(cx - eye_sep / 2 - 0.2, 46.0, 9.55, 9.75, ss=2)
        patch_r = ellipse_mask(cx + eye_sep / 2 + 0.2, 46.0, 9.55, 9.75, ss=2)
        cheeks = ellipse_mask(cx, 53.5, 12.3, 8.8, ss=2)
        # fluffy cream cheek puffs
        cheek_fluff = circle_mask(cx - 12.0, 53.6, 3.2, ss=2) | circle_mask(cx + 12.0, 53.6, 3.2, ss=2)
        white = (patch_l | patch_r | cheeks | cheek_fluff) & head_all
        # brown forehead blaze dipping between the eyes
        blaze = poly_mask(
            [(cx - 4.1, cy - v.head_ry + 0.2), (cx + 4.1, cy - v.head_ry + 0.2),
             (cx + 2.9, cy - 7.2), (cx, cy - 2.4), (cx - 2.9, cy - 7.2)],
            ss=4,
        )
        white &= ~(blaze & head)
        # keep a brown rim around the outside of the face
        white &= erode(head_all, 1, diag=False) | (ellipse_mask(cx, 50.5, 11.0, 8.5, ss=2))
        white &= head_all

        muzzle = ellipse_mask(cx, 52.1, v.muzzle_rx, v.muzzle_ry, ss=2) & head_all
        return {"head": head, "head_all": head_all, "white": white, "muzzle": muzzle, "blaze": blaze}

    def _draw_head_base(self, cv: Canvas, pose: Pose, masks: dict[str, np.ndarray] | None = None) -> dict[str, np.ndarray]:
        v = self.v
        cx = CENTER_X
        cy = 47.0
        m = masks or self._head_masks(pose)
        head_all = m["head_all"]

        # brown fur skull
        field = _ellipse_field(cx, cy, v.head_rx, v.head_ry, bias=0.61, gain=0.46)
        field += 0.08 * np.clip(-(XX - cx) / v.head_rx, -1, 1)
        _put_ramp(cv, head_all, field, ["brown_1", "brown_2", "brown_3", "brown_4", "brown_5", "brown_6"],
                  noise=0.03, seed=31)

        # cream face patches and fluffy cheeks
        wfield = _ellipse_field(cx, 47.0, v.head_rx * 0.78, v.head_ry * 0.95, bias=0.84, gain=0.46)
        wfield += 0.07 * np.clip(-(XX - cx) / 13.0, -1, 1)
        wfield += 0.035 * _block_noise(33, 2)
        _put_ramp(cv, m["white"], wfield, ["cream_2", "cream_3", "cream_4", "cream_5", "white"], noise=0.02, seed=34, cell=2)

        # soft rosy-tan muzzle
        mfield = _ellipse_field(cx, 52.1, v.muzzle_rx, v.muzzle_ry, bias=0.78, gain=0.42)
        _put_ramp(cv, m["muzzle"], mfield, ["tan_3", "tan_4", "tan_5", "cream_5"], noise=0.03, seed=36, cell=2)

        # little crown fur strokes (light on top-left, dark on lower-right)
        crown = head_all & (YY < cy - 5.0) & (m["white"] == False)  # noqa: E712
        if crown.any():
            for x0, y0, x1, y1, col in [
                (cx - 9.0, 36.6, cx - 5.2, 34.6, "brown_5"),
                (cx - 3.4, 34.4, cx + 0.5, 32.4, "brown_5"),
                (cx + 3.6, 35.0, cx + 7.2, 36.8, "brown_3"),
                (cx - 12.6, 44.0, cx - 10.0, 42.2, "brown_5"),
            ]:
                cv.put(capsule_mask((x0, y0), (x1, y1), 0.62, 0.5) & crown, col)

        # tiny cream fur tufts inside the ear bases
        for side, ax in ((-1, EAR_ANCHOR_L[0]), (1, EAR_ANCHOR_R[0])):
            fl = circle_mask(ax + side * 1.5, 34.8, 1.35, ss=2) & head_all
            cv.put(fl, "cream_4")
        return m

    # ------------------------------------------------------------------ face
    def _draw_eye(
        self,
        cv: Canvas,
        pose: Pose,
        side: int,
        head_all: np.ndarray,
        include_pupils: bool = True,
        include_glints: bool = True,
        force_closed: bool = False,
    ) -> None:
        v = self.v
        sign = -1 if side < 0 else 1
        cx = self.ex_l if side < 0 else self.ex_r
        cy = self.eye_y
        rx, ry = v.eye_rx, v.eye_ry
        open_amt = 0.0 if force_closed else max(0.0, min(1.0, pose.eye_open_l if side < 0 else pose.eye_open_r))

        sclera = ellipse_mask(cx, cy, rx, ry, ss=2)

        if open_amt <= 0.14:
            # closed eyelid: happy/sleepy downward arc, no full empty ring
            dx = XX - cx
            span = rx * 0.94
            arc_y = cy + 0.75 + 1.15 * (1.0 - np.clip(dx / span, -1.0, 1.0) ** 2)
            lid = (np.abs(dx) <= span * 0.9) & (YY >= arc_y - 3.3) & (YY < arc_y - 0.75) & sclera
            cv.put(lid & head_all, "cream_4")
            arc = (np.abs(dx) <= span) & (np.abs(YY - arc_y) <= 1.0)
            cv.put(arc & head_all, "outline")
            # tiny outer corner lash
            lash = capsule_mask((cx + sign * rx * 0.88, cy + 0.2), (cx + sign * (rx + 1.3), cy - 1.0), 0.62, 0.45)
            cv.put(lash & head_all, "outline")
            return

        top = cy - ry + (1.0 - open_amt) * (2.0 * ry * 0.86)
        bot = cy + ry - (1.0 - open_amt) * (2.0 * ry * 0.10)
        clip = (YY >= top) & (YY <= bot)
        eye_visible = sclera & clip & head_all

        # eye white with a warm shaded upper rim
        cv.put(eye_visible, "white")
        shade = eye_visible & (YY < top + 1.5) & (XX > cx - rx * 0.2)
        cv.put(shade, "cream_4")

        gx = max(-1.7, min(1.7, pose.gaze_x))
        gy = max(-1.45, min(1.35, pose.gaze_y))
        ix = cx + gx
        iy = cy + gy + 0.10
        irx = rx * 0.88
        iry = ry * 0.90
        iris = ellipse_mask(ix, iy, irx, iry, ss=2) & eye_visible
        if iris.any():
            # clean cel-shaded dark-brown iris bands (no noisy texture)
            ifield = 0.50 + 0.30 * np.clip((YY - iy) / iry, -1, 1) - 0.08 * np.clip((XX - ix) / irx, -1, 1)
            _put_ramp(cv, iris, ifield, ["iris_1", "iris_2", "iris_3", "iris_4", "iris_5"], noise=0.0, seed=41)
            # dark limbal ring
            ring = iris & ~erode(iris, 1, diag=True)
            cv.put(ring, "iris_0")
            # warm lower crescent reflection
            refl = ellipse_mask(ix + irx * 0.12, iy + iry * 0.46, irx * 0.52, iry * 0.26, ss=2) & iris
            cv.put(refl & ~ring, "iris_4")
            if include_pupils:
                prx, pry = irx * 0.55, iry * 0.58
                pupil = ellipse_mask(ix, iy + 0.15, prx, pry, ss=2) & iris
                cv.put(pupil, "pupil_0")
                cv.put(pupil & boundary(pupil, diag=True) & (YY > iy + pry * 0.3), "pupil_1")
            if include_glints:
                g1 = circle_mask(ix - irx * 0.36, iy - iry * 0.38, 1.45, ss=2) & iris
                cv.put(g1, "white")
                g2 = circle_mask(ix + irx * 0.36, iy + iry * 0.32, 0.76, ss=2) & iris
                cv.put(g2, "white")
                g3 = circle_mask(ix - irx * 0.02, iy - iry * 0.62, 0.52, ss=2) & iris
                cv.put(g3, "cream_5")

        # selective eye rim: dark lash on top/outer, soft warm lower rim (no goggle ring)
        rim = outer_outline(sclera, diag=True) & ~sclera & head_all & clip
        top_rim = rim & (YY < cy - ry * 0.25)
        low_rim = rim & ~top_rim
        # soft cream lower lid instead of a full dark ring (avoids a "glasses" look)
        cv.put(low_rim, "cream_3")
        cv.put(top_rim, "brown_1")

        # thicker upper lash line and two tiny outer lashes
        lash_band = sclera & (YY >= top) & (YY < top + 1.55) & clip
        cv.put(lash_band, "outline")
        lx0 = cx + sign * rx * 0.82
        lash_a = capsule_mask((lx0, cy - ry * 0.82), (lx0 + sign * 1.5, cy - ry * 1.02), 0.55, 0.4)
        lash_b = capsule_mask((lx0 - sign * 0.8, cy - ry * 0.82), (lx0 + sign * 0.4, cy - ry * 1.08), 0.5, 0.35)
        cv.put((lash_a | lash_b) & head_all, "outline")

    def _draw_pupil_only(self, cv: Canvas, pose: Pose, side: int) -> None:
        sign = -1 if side < 0 else 1
        cx = self.ex_l if side < 0 else self.ex_r
        cy = self.eye_y
        rx, ry = self.v.eye_rx, self.v.eye_ry
        irx, iry = rx * 0.88, ry * 0.90
        ix = cx + max(-1.7, min(1.7, pose.gaze_x))
        iy = cy + max(-1.45, min(1.35, pose.gaze_y)) + 0.10
        sclera = ellipse_mask(cx, cy, rx, ry, ss=2)
        iris = ellipse_mask(ix, iy, irx, iry, ss=2) & sclera
        pup = ellipse_mask(ix, iy + 0.15, irx * 0.55, iry * 0.58, ss=2) & iris
        cv.put(pup, "pupil_0")
        cv.put(pup & boundary(pup, diag=True) & (YY > iy + iry * 0.58 * 0.3), "pupil_1")
        g1 = circle_mask(ix - irx * 0.36, iy - iry * 0.38, 1.45, ss=2) & iris
        cv.put(g1, "white")
        g2 = circle_mask(ix + irx * 0.36, iy + iry * 0.32, 0.76, ss=2) & iris
        cv.put(g2, "white")
        g3 = circle_mask(ix - irx * 0.02, iy - iry * 0.62, 0.52, ss=2) & iris
        cv.put(g3, "cream_5")

    def _draw_brow(self, cv: Canvas, pose: Pose, side: int, head_all: np.ndarray) -> None:
        sign = -1 if side < 0 else 1
        brow = pose.brow_l if side < 0 else pose.brow_r
        if abs(brow) < 0.12:
            return
        cx = self.ex_l if side < 0 else self.ex_r
        by = self.eye_y - self.v.eye_ry - 2.1
        mag = min(1.0, abs(brow))
        if brow > 0:
            # focused / curious: inner end lower
            inner_y = by + 0.9 * mag
            outer_y = by - 0.45 * mag
        else:
            # sad: inner end up
            inner_y = by - 0.95 * mag
            outer_y = by + 0.55 * mag
        inner = (cx - sign * 2.7, inner_y)
        outer = (cx + sign * 2.7, outer_y)
        brow_mask = capsule_mask(inner, outer, 0.62, 0.5) & head_all
        cv.put(brow_mask, "brown_1")

    def _draw_mouth(self, cv: Canvas, pose: Pose, head_all: np.ndarray, white_mask: np.ndarray) -> None:
        cx = CENTER_X
        # coral nose with dark outline, highlight and nostrils
        nose_y = 49.65
        nose_mask = ellipse_mask(cx, nose_y, 2.32, 1.85, ss=2)
        nose_mask |= circle_mask(cx - 1.25, nose_y - 0.25, 1.2, ss=2)
        nose_mask |= circle_mask(cx + 1.25, nose_y - 0.25, 1.2, ss=2)
        _paint_ring(cv, nose_mask, "brown_1", clip=head_all)
        cv.put(nose_mask & head_all, "nose")
        cv.put(ellipse_mask(cx + 0.55, nose_y + 0.75, 1.35, 0.75, ss=2) & nose_mask & head_all, "pink_2")
        cv.put(circle_mask(cx - 1.05, nose_y - 0.65, 0.72, ss=2) & nose_mask & head_all, "nose_hi")
        cv.put((np.abs(XX - (cx - 0.95)) < 0.55) & (np.abs(YY - (nose_y + 0.55)) < 0.6), "pink_0")
        cv.put((np.abs(XX - (cx + 0.95)) < 0.55) & (np.abs(YY - (nose_y + 0.55)) < 0.6), "pink_0")

        clip = (white_mask | head_all) & head_all
        # philtrum
        philtrum = (np.abs(XX - cx) <= 0.55) & (YY >= nose_y + 1.7) & (YY <= nose_y + 3.05)
        cv.put(philtrum & clip & ~nose_mask, "brown_1")

        expr = pose.expression
        my = 54.35
        dx = XX - cx
        if expr == "happy_open":
            cavity = ellipse_mask(cx, 55.0, 3.65, 2.65, ss=2)
            cavity |= ellipse_mask(cx, 54.2, 4.25, 1.15, ss=2)
            cv.put(outer_outline(cavity, diag=True) & ~cavity & clip, "brown_1")
            cv.put(cavity & clip, "mouth_0")
            tongue = ellipse_mask(cx, 55.85, 2.15, 1.18, ss=2) & cavity & clip
            cv.put(tongue, "tongue")
            cv.put(ellipse_mask(cx - 0.6, 55.55, 0.9, 0.45, ss=2) & tongue, "pink_4")
            # two tiny white fangs at the corners
            for s in (-1, 1):
                fang = poly_mask([(cx + s * 1.65 - 0.75, 53.4), (cx + s * 1.65 + 0.75, 53.4), (cx + s * 1.65, 54.65)], ss=4)
                cv.put(fang & cavity & clip, "white")
        elif expr == "focus":
            line = (np.abs(dx) <= 2.5) & (np.abs(YY - (my + 0.25)) <= 0.72)
            cv.put(line & clip, "mouth_0")
            cv.put(circle_mask(cx + 2.8, my + 0.65, 0.55, ss=2) & clip, "mouth_0")
        elif expr == "curious":
            cavity = ellipse_mask(cx, 54.75, 1.7, 1.85, ss=2)
            _paint_ring(cv, cavity, "brown_1", clip=clip)
            cv.put(cavity & clip, "mouth_0")
            tongue = ellipse_mask(cx, 55.45, 0.95, 0.78, ss=2) & cavity & clip
            cv.put(tongue, "tongue")
        elif expr == "sad":
            arc_y = 53.95 + 1.05 * np.clip(dx / 3.55, -1, 1) ** 2
            arc = (np.abs(dx) <= 3.45) & (np.abs(YY - arc_y) <= 0.78)
            cv.put(arc & clip, "mouth_0")
            cv.put(circle_mask(cx - 3.55, 54.75, 0.55, ss=2) & clip, "mouth_0")
        elif expr == "sleeping":
            span = 2.25
            arc_y = my + 0.35 + 0.55 * (1.0 - np.clip(dx / span, -1, 1) ** 2)
            arc = (np.abs(dx) <= span) & (np.abs(YY - arc_y) <= 0.68)
            cv.put(arc & clip, "mouth_0")
        else:  # soft_smile
            span = 3.85
            arc_y = my + 0.10 + 0.95 * (1.0 - np.clip(dx / span, -1, 1) ** 2)
            arc = (np.abs(dx) <= span) & (np.abs(YY - arc_y) <= 0.82)
            cv.put(arc & clip, "mouth_0")
            # tiny dimples at the corners
            for s in (-1, 1):
                cv.put(circle_mask(cx + s * (span + 0.1), my + 0.05, 0.58, ss=2) & clip, "mouth_0")

        # soft chin fluff highlight under the mouth
        chin = ellipse_mask(cx, 58.3, 3.6, 1.25, ss=2) & white_mask
        cv.put(chin, "cream_5")

    def _draw_blush_and_brows(self, cv: Canvas, pose: Pose, m: dict[str, np.ndarray]) -> None:
        cx = CENTER_X
        white = m["white"]
        blush = max(0.0, min(1.0, pose.blush))
        if blush > 0.05:
            stipple = ((XI + YI) % 2 == 0)
            mask_l = ellipse_mask(cx - 10.6, 52.0, 2.55, 1.45, ss=2) & white & stipple
            mask_r = ellipse_mask(cx + 10.6, 52.0, 2.55, 1.45, ss=2) & white & stipple
            cv.put(mask_l | mask_r, "pink_4")
            if blush > 0.48:
                solid_l = ellipse_mask(cx - 10.6, 52.0, 1.15, 0.75, ss=2) & white
                solid_r = ellipse_mask(cx + 10.6, 52.0, 1.15, 0.75, ss=2) & white
                cv.put(solid_l | solid_r, "pink_3")
        self._draw_brow(cv, pose, -1, m["head_all"])
        self._draw_brow(cv, pose, 1, m["head_all"])

    # ------------------------------------------------------------------ fur details
    def _draw_fur_details(self, cv: Canvas, pose: Pose, clip: np.ndarray | None = None, part: str = "all") -> None:
        cx = CENTER_X

        def put(mask: np.ndarray, col: str) -> None:
            if clip is not None:
                mask = mask & clip
            cv.put(mask, col)

        if part in ("all", "body"):
            # cream belly fur strokes
            put(capsule_mask((cx - 5.0, 72.0), (cx - 6.2, 76.0), 0.62, 0.42), "cream_4")
            put(capsule_mask((cx + 4.8, 83.5), (cx + 6.0, 88.0), 0.7, 0.45), "cream_3")
            put(capsule_mask((cx - 1.0, 86.5), (cx + 1.2, 89.2), 0.6, 0.42), "cream_3")
            put(circle_mask(cx - 7.4, 71.8, 1.15, ss=2), "white")
            put(circle_mask(cx + 5.6, 80.0, 1.0, ss=2), "cream_5")
            # shoulder / arm fur highlights
            put(capsule_mask((cx - 12.8, 72.4), (cx - 12.0, 75.8), 0.62, 0.42), "brown_5")
            put(capsule_mask((cx + 12.5, 75.0), (cx + 12.0, 78.2), 0.6, 0.4), "brown_4")
        if part in ("all", "head"):
            # head crown strokes
            put(capsule_mask((cx - 8.0, 35.6), (cx - 4.4, 33.9), 0.58, 0.42), "brown_6")
            put(capsule_mask((cx + 4.4, 34.2), (cx + 8.0, 36.0), 0.58, 0.42), "brown_4")
            put(capsule_mask((cx - 13.0, 45.5), (cx - 11.2, 43.4), 0.55, 0.4), "brown_5")
            # cheek tuft strokes
            put(circle_mask(cx - 15.8, 53.4, 0.9, ss=2), "brown_5")
            put(circle_mask(cx + 15.8, 53.4, 0.9, ss=2), "brown_4")

    # ------------------------------------------------------------------ laptop
    def _draw_laptop(self, cv: Canvas, pose: Pose) -> None:
        # compact terminal laptop in front of Gizmo while working
        # screen lid
        lid = poly_mask([(33.4, 77.6), (62.6, 77.6), (64.0, 89.2), (32.0, 89.2)], ss=4)
        # rounded top corners feel nicer
        lid &= (YY >= 77.6) & (YY <= 89.2)
        base = poly_mask([(32.0, 89.0), (64.0, 89.0), (67.4, 94.0), (28.6, 94.0)], ss=4)
        body = lid | base

        # dark outline around the prop
        cv.put(outer_outline(body, diag=True) & ~body, "tech_0")
        cv.put(lid, "tech_1")
        cv.put(boundary(lid, diag=True) & (YY < 80.0), "tech_3")
        cv.put(base, "tech_2")
        cv.put(base & (YY >= 92.6), "tech_1")
        cv.put(base & (YY < 90.2), "tech_4")

        # screen
        screen = poly_mask([(35.2, 79.6), (60.8, 79.6), (61.7, 87.8), (34.3, 87.8)], ss=4) & lid
        cv.put(boundary(screen, diag=True) & screen, "tech_0")
        inner = erode(screen, 1, diag=True)
        _put_ramp(cv, inner, _ellipse_field(48, 83.5, 14, 6, bias=0.45, gain=0.35),
                  ["screen_0", "screen_1", "glow_1"], noise=0.02, seed=51, cell=2)

        # terminal code lines and a blinking cursor
        phase = pose.laptop_phase % 1.0
        lines = [
            (80.8, 36.6, 13.5, "glow_3"),
            (82.4, 38.0, 18.0, "glow_2"),
            (84.0, 36.8, 11.5, "glow_2"),
            (85.6, 39.4, 15.0, "glow_1"),
        ]
        for i, (y, x0, length, col) in enumerate(lines):
            yy = np.abs(YY - y) <= 0.55
            scroll = 1.4 * math.sin((phase * math.tau) + i * 0.8)
            xx = (XX >= x0) & (XX <= x0 + length + scroll)
            cv.put((yy & xx) & inner, col)
        # cursor
        cur_on = 0.5 + 0.5 * math.sin(phase * math.tau * 2.0)
        if cur_on > 0.10:
            cur = (YY >= 83.2) & (YY <= 85.0) & (XX >= 54.4) & (XX <= 55.6)
            cv.put(cur & inner, "glow_3")
        # hinge dots
        for x in (37.5, 40.0, 43.0):
            cv.put(circle_mask(x, 89.1, 0.55, ss=2), "tech_0")

    # ------------------------------------------------------------------ compose
    def _add_inner_rim(self, cv: Canvas) -> None:
        opaque = cv.idx >= 0
        if not opaque.any():
            return
        below = np.zeros_like(opaque)
        below[:-1, :] = opaque[1:, :]
        right = np.zeros_like(opaque)
        right[:, :-1] = opaque[:, 1:]
        rim = opaque & (~below | ~right)
        rim &= cv.idx != PALETTE_INDEX["outline"]
        if rim.any():
            cv.idx[rim] = DARKEN_LUT[cv.idx[rim]]

    def _add_outline(self, cv: Canvas) -> None:
        opaque = cv.idx >= 0
        ring = dilate(opaque, 1, diag=False) & ~opaque
        if ring.any():
            cv.put(ring, "outline")

    def render(self, pose: Pose) -> Canvas:
        # --- character body canvas (body, legs, back arms, head group) ---
        char = Canvas()
        self._draw_body(char, pose)
        self._draw_legs(char, pose)
        if not pose.arms_front:
            self._draw_arms(char, pose)

        head_cv = Canvas()
        self._draw_ear(head_cv, pose, "L")
        self._draw_ear(head_cv, pose, "R")
        masks = self._draw_head_base(head_cv, pose)
        self._draw_blush_and_brows(head_cv, pose, masks)
        self._draw_eye(head_cv, pose, -1, masks["head_all"])
        self._draw_eye(head_cv, pose, 1, masks["head_all"])
        self._draw_mouth(head_cv, pose, masks["head_all"], masks["white"])
        self._draw_fur_details(head_cv, pose, clip=masks["head_all"] & (head_cv.idx >= 0), part="head")

        head_t = _transform_canvas(head_cv, pose.head_tilt, HEAD_NECK_PIVOT, pose.head_dx, pose.head_dy)
        char.put_canvas(head_t)

        # ambient occlusion under the chin (darken existing pixels)
        chin = ellipse_mask(CENTER_X, 64.6, 10.5, 2.25, ss=2) & (char.idx >= 0)
        if chin.any():
            char.idx[chin] = DARKEN_LUT[char.idx[chin]]

        self._draw_fur_details(char, pose, clip=char.idx >= 0, part="body")
        self._add_inner_rim(char)
        self._add_outline(char)

        final = _shift_canvas(char, int(round(pose.dx)), int(round(pose.dy)))

        # laptop is drawn before raised/front arms so the hands rest over the keyboard
        if pose.laptop:
            lap = Canvas()
            self._draw_laptop(lap, pose)
            lap_s = _shift_canvas(lap, int(round(pose.dx)), int(round(pose.dy)))
            final.put_canvas(lap_s)

        if pose.arms_front:
            arms = Canvas()
            self._draw_arms(arms, pose)
            self._add_inner_rim(arms)
            self._add_outline(arms)
            arms_s = _shift_canvas(arms, int(round(pose.dx)), int(round(pose.dy)))
            final.put_canvas(arms_s)

        return final


# ---------------------------------------------------------------------------
# Layer export helpers
# ---------------------------------------------------------------------------
LAYER_ORDER = [
    "body",
    "legs",
    "arms",
    "ear_left",
    "ear_right",
    "head",
    "eyes",
    "pupils",
    "eyelids",
    "mouth",
    "shadows",
    "fur_details",
    "laptop",
]


def render_layers(renderer: GizmoRenderer, pose: Pose | None = None) -> dict[str, Canvas]:
    """Render editable individual components at a neutral pose (96x104 grid)."""
    p = pose or Pose(variant_key=renderer.variant_key, blush=0.35)
    layers: dict[str, Canvas] = {}

    c = Canvas()
    renderer._draw_body(c, p)
    layers["body"] = c

    c = Canvas()
    renderer._draw_legs(c, p)
    layers["legs"] = c

    c = Canvas()
    renderer._draw_arms(c, p)
    layers["arms"] = c

    c = Canvas()
    renderer._draw_ear(c, p, "L")
    layers["ear_left"] = c
    c = Canvas()
    renderer._draw_ear(c, p, "R")
    layers["ear_right"] = c

    masks = renderer._head_masks(p)
    c = Canvas()
    renderer._draw_head_base(c, p, masks)
    layers["head"] = c

    c = Canvas()
    renderer._draw_eye(c, p, -1, masks["head_all"], include_pupils=False, include_glints=False)
    renderer._draw_eye(c, p, 1, masks["head_all"], include_pupils=False, include_glints=False)
    layers["eyes"] = c

    c = Canvas()
    renderer._draw_pupil_only(c, p, -1)
    renderer._draw_pupil_only(c, p, 1)
    layers["pupils"] = c

    closed = p.but(eye_open_l=0.0, eye_open_r=0.0)
    c = Canvas()
    renderer._draw_eye(c, closed, -1, masks["head_all"], force_closed=True)
    renderer._draw_eye(c, closed, 1, masks["head_all"], force_closed=True)
    layers["eyelids"] = c

    c = Canvas()
    renderer._draw_mouth(c, p, masks["head_all"], masks["white"])
    layers["mouth"] = c

    # internal ambient-occlusion overlay (derived from the rendered body so
    # every pixel uses a real darkened palette colour)
    body_cv = layers["body"]
    chin = ellipse_mask(CENTER_X, 64.6, 10.5, 2.25, ss=2) & (body_cv.idx >= 0)
    side_shade = ellipse_mask(CENTER_X + 7.0, 84.0, 7.0, 11.0, ss=2) & (body_cv.idx >= 0)
    sh = Canvas()
    sm = chin | side_shade
    if sm.any():
        sh.idx[sm] = DARKEN_LUT[body_cv.idx[sm]]
    layers["shadows"] = sh

    c = Canvas()
    renderer._draw_fur_details(c, p)
    layers["fur_details"] = c

    c = Canvas()
    renderer._draw_laptop(c, p)
    layers["laptop"] = c
    return layers


def inside_ellipse_mask(cx: float, cy: float, rx: float, ry: float) -> np.ndarray:
    return ((XX - cx) / max(rx, 1e-3)) ** 2 + ((YY - cy) / max(ry, 1e-3)) ** 2 <= 1.0
