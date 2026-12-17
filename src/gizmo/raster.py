"""Small indexed-colour raster toolkit for crisp pixel art (no anti-aliasing)."""
from __future__ import annotations

import math
from typing import Callable, Iterable, Sequence

import numpy as np
from PIL import Image, ImageDraw

from .config import LOGICAL_SIZE, PALETTE_INDEX, PALETTE_ORDER, PALETTE_RGB

W, H = LOGICAL_SIZE
XX, YY = np.meshgrid(np.arange(W, dtype=np.float32) + 0.5, np.arange(H, dtype=np.float32) + 0.5)


_SS_GRIDS: dict[int, tuple[np.ndarray, np.ndarray]] = {}


def _supersample(fn: Callable[[np.ndarray, np.ndarray], np.ndarray], ss: int = 1) -> np.ndarray:
    """Evaluate a continuous predicate at pixel centres (ss=1) or an ss x ss subgrid.

    Pixel art uses hard logical pixels: ss=1 is the default because it is both
    crisp and ~9x cheaper than supersampling. Higher ss is available for shapes
    that benefit from coverage filtering.
    """
    if ss <= 1:
        return fn(XX, YY)
    grid = _SS_GRIDS.get(ss)
    if grid is None:
        offs = (np.arange(ss, dtype=np.float32) + 0.5) / ss
        x = (np.arange(W, dtype=np.float32)[:, None] + offs[None, :]).reshape(-1)
        y = (np.arange(H, dtype=np.float32)[:, None] + offs[None, :]).reshape(-1)
        grid = np.meshgrid(x, y)
        _SS_GRIDS[ss] = grid
    gx, gy = grid
    inside = fn(gx, gy).astype(np.uint8)
    return inside.reshape(H, ss, W, ss).mean(axis=(1, 3)) >= 0.5


def ellipse_mask(cx: float, cy: float, rx: float, ry: float, angle_deg: float = 0.0, ss: int = 1) -> np.ndarray:
    """Filled ellipse; rx/ry are radii in logical pixels."""
    if rx <= 0 or ry <= 0:
        return np.zeros((H, W), dtype=bool)
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def fn(x, y):
        dx, dy = x - cx, y - cy
        u = dx * ca + dy * sa
        v = -dx * sa + dy * ca
        return (u / rx) ** 2 + (v / ry) ** 2 <= 1.0

    return _supersample(fn, ss)


def poly_mask(points: Sequence[tuple[float, float]], ss: int = 4) -> np.ndarray:
    """Filled polygon rasterised at ss x and box-filtered to a crisp logical mask."""
    img = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(img)
    d.polygon([(x * ss, y * ss) for x, y in points], fill=255)
    small = img.resize((W, H), Image.Resampling.BOX)
    return np.asarray(small) >= 128


def capsule_mask(p1: Sequence[float], p2: Sequence[float], r1: float, r2: float | None = None, ss: int = 1) -> np.ndarray:
    """Tapered capsule between two points (pixel radii)."""
    x1, y1 = p1
    x2, y2 = p2
    if r2 is None:
        r2 = r1
    vx, vy = x2 - x1, y2 - y1
    ll = vx * vx + vy * vy

    def fn(x, y):
        if ll <= 1e-6:
            t = np.zeros_like(x)
        else:
            t = np.clip(((x - x1) * vx + (y - y1) * vy) / ll, 0.0, 1.0)
        px = x1 + t * vx
        py = y1 + t * vy
        rr = r1 + t * (r2 - r1)
        return (x - px) ** 2 + (y - py) ** 2 <= rr * rr

    return _supersample(fn, ss)


def circle_mask(cx: float, cy: float, r: float, ss: int = 1) -> np.ndarray:
    return ellipse_mask(cx, cy, r, r, ss=ss)


def shift(mask: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Shift a boolean mask by integer pixels, zero-fill."""
    out = np.zeros_like(mask)
    x0, x1 = max(0, dx), min(W, W + dx)
    y0, y1 = max(0, dy), min(H, H + dy)
    if x1 > x0 and y1 > y0:
        out[y0:y1, x0:x1] = mask[y0 - dy : y1 - dy, x0 - dx : x1 - dx]
    return out


def dilate(mask: np.ndarray, n: int = 1, diag: bool = True) -> np.ndarray:
    out = mask.copy()
    for _ in range(n):
        src = out
        out = src.copy()
        out[1:, :] |= src[:-1, :]
        out[:-1, :] |= src[1:, :]
        out[:, 1:] |= src[:, :-1]
        out[:, :-1] |= src[:, 1:]
        if diag:
            out[1:, 1:] |= src[:-1, :-1]
            out[1:, :-1] |= src[:-1, 1:]
            out[:-1, 1:] |= src[1:, :-1]
            out[:-1, :-1] |= src[1:, 1:]
    return out


def erode(mask: np.ndarray, n: int = 1, diag: bool = True) -> np.ndarray:
    return ~dilate(~mask, n=n, diag=diag)


def boundary(mask: np.ndarray, diag: bool = True) -> np.ndarray:
    """Inside pixels adjacent to the outside (inner boundary)."""
    return mask & ~erode(mask, 1, diag=diag)


def outer_outline(mask: np.ndarray, diag: bool = True, n: int = 1) -> np.ndarray:
    """Pixels just outside a mask (1px outline ring)."""
    return dilate(mask, n=n, diag=diag) & ~mask


def union(*masks: np.ndarray) -> np.ndarray:
    out = masks[0].copy()
    for m in masks[1:]:
        out |= m
    return out


def sub(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return a & ~b


def translate_mask(mask: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """Nearest-neighbour translation by integer pixels."""
    return shift(mask, int(round(dx)), int(round(dy)))


def shear_columns(mask: np.ndarray, pivot_y: float, k: float) -> np.ndarray:
    """Horizontal shear around pivot_y: dx = round((y - pivot_y) * k)."""
    out = np.zeros_like(mask)
    for y in range(H):
        dx = int(round((y + 0.5 - pivot_y) * k))
        if dx == 0:
            out[y] = mask[y]
        elif dx > 0:
            if dx < W:
                out[y, dx:] = mask[y, : W - dx]
        else:
            sx = -dx
            if sx < W:
                out[y, : W - sx] = mask[y, sx:]
    return out


class Canvas:
    """Indexed RGBA canvas: -1 is fully transparent; all colours are palette indices."""

    def __init__(self, w: int = W, h: int = H):
        self.w, self.h = w, h
        self.idx = np.full((h, w), -1, dtype=np.int16)

    def copy(self) -> "Canvas":
        c = Canvas(self.w, self.h)
        c.idx = self.idx.copy()
        return c

    def put(self, mask: np.ndarray, color) -> None:
        """Paint a boolean mask with a palette name, index, or per-pixel index array."""
        if isinstance(color, str):
            ci = PALETTE_INDEX[color]
            self.idx[mask] = ci
        elif isinstance(color, (int, np.integer)):
            self.idx[mask] = int(color)
        else:
            arr = np.asarray(color, dtype=np.int16)
            region = self.idx[: mask.shape[0], : mask.shape[1]]
            sel = mask[: region.shape[0], : region.shape[1]]
            region[sel] = arr[: region.shape[0], : region.shape[1]][sel]

    def put_array(self, color_idx: np.ndarray, mask: np.ndarray, ox: int = 0, oy: int = 0) -> None:
        """Paint color_idx (HxW) into this canvas at offset (ox, oy) where mask is true."""
        mh, mw = mask.shape
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(self.w, ox + mw), min(self.h, oy + mh)
        if x1 <= x0 or y1 <= y0:
            return
        sm = mask[y0 - oy : y1 - oy, x0 - ox : x1 - ox]
        sc = color_idx[y0 - oy : y1 - oy, x0 - ox : x1 - ox]
        reg = self.idx[y0:y1, x0:x1]
        reg[sm] = sc[sm]

    def put_canvas(self, other: "Canvas", dx: int = 0, dy: int = 0, dx_map: np.ndarray | None = None) -> None:
        """Composite another canvas where it is opaque, optionally with per-row dx offsets."""
        ys = np.arange(other.h) + dy
        for y in range(other.h):
            ty = y + dy
            if ty < 0 or ty >= self.h:
                continue
            ddx = dx if dx_map is None else dx + int(dx_map[y])
            row = other.idx[y]
            nz = row >= 0
            if not nz.any():
                continue
            xs = np.flatnonzero(nz) + ddx
            ok = (xs >= 0) & (xs < self.w)
            if ok.any():
                self.idx[ty, xs[ok]] = row[nz][ok]

    def to_rgba(self, scale: int = 1) -> Image.Image:
        h, w = self.idx.shape
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        opaque = self.idx >= 0
        if opaque.any():
            pal = np.array([PALETTE_RGB[n] for n in PALETTE_ORDER], dtype=np.uint8)
            rgba[opaque, :3] = pal[self.idx[opaque]]
            rgba[opaque, 3] = 255
        img = Image.fromarray(rgba, "RGBA")
        if scale != 1:
            img = img.resize((w * scale, h * scale), Image.Resampling.NEAREST)
        return img

    def bbox(self) -> tuple[int, int, int, int] | None:
        mask = self.idx >= 0
        ys, xs = np.where(mask)
        if len(xs) == 0:
            return None
        return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def rgba_to_rgb(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("RGB"), dtype=np.uint8)


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def rgb_to_index_array(rgb: np.ndarray) -> np.ndarray:
    """Map an RGB array (H,W,3) onto palette indices; assert every colour exists."""
    h, w, _ = rgb.shape
    out = np.full((h, w), -1, dtype=np.int16)
    for name, idx in PALETTE_INDEX.items():
        c = np.array(PALETTE_RGB[name], dtype=np.uint8)
        hit = np.all(rgb == c, axis=-1)
        out[hit] = idx
    return out
