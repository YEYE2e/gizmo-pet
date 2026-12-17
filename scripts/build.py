#!/usr/bin/env python3
"""Reproducible build pipeline for the Gizmo desktop pet.

Usage:
    python scripts/build.py all          # everything from scratch
    python scripts/build.py palette
    python scripts/build.py prototypes
    python scripts/build.py base
    python scripts/build.py animations
    python scripts/build.py package
    python scripts/build.py preview

The pipeline uses only Python + Pillow + NumPy and writes all deliverables
under assets/, prototypes/, animations/, preview/ and dist/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from gizmo.animation import (
    flip_canvas,
    frame_count,
    frame_duration_pattern,
    render_logical_clip,
    render_native_row,
)
from gizmo.config import (
    COLS,
    DESCRIPTION,
    EXPORT_SIZE,
    EXPORT_SCALE,
    HD_CELL,
    HD_SCALE,
    HD_SIZE,
    LOGICAL_SIZE,
    NATIVE_CELL,
    NATIVE_FPS,
    NATIVE_ROW_FRAMES,
    NATIVE_ROWS,
    ORCA_SELECTABLE,
    ORCA_UNUSED_ROWS,
    ORCA_WIDE_CELL,
    ORCA_WIDE_FPS,
    ORCA_WIDE_MAX_FRAMES,
    ORCA_WIDE_TRIM_TOP,
    PALETTE_HEX,
    PALETTE_INDEX,
    PALETTE_ORDER,
    PALETTE_RGB,
    PATHS,
    RAMPS,
    ROW_NAMES,
    SELECTED_VARIANT,
    STATES_30FPS,
    TIMELINE_FPS,
    VARIANTS,
    CLIP_DURATION_S,
)
from gizmo.renderer import GizmoRenderer, Pose, render_layers
from gizmo.raster import Canvas

LOGICAL_W, LOGICAL_H = LOGICAL_SIZE
CELL_W, CELL_H = EXPORT_SIZE

# Extra UI colors for the animated preview GIF (not part of the pet palette).
PREVIEW_UI_COLORS = ["#0d131b", "#141c27", "#1c2836", "#f4e8ce", "#e0a456", "#a9b7c6"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def ensure_dirs() -> None:
    for p in PATHS.values():
        p.mkdir(parents=True, exist_ok=True)
    (PATHS["frames"]).mkdir(exist_ok=True)
    (PATHS["preview"] / "assets" / "frames").mkdir(parents=True, exist_ok=True)


def load_font(size: int):
    for name in ("consola.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def save_rgba(canvas: Canvas, path: Path, scale: int = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.to_rgba(scale).save(path, "PNG")


def save_png_image(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG")


def clear_transparent(img: Image.Image) -> Image.Image:
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    arr[arr[..., 3] == 0, :3] = 0
    return Image.fromarray(arr, "RGBA")


def save_webp_lossless(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = clear_transparent(img)
    img.save(path, "WEBP", lossless=True, exact=True, method=6, quality=100)


def canvas_to_rgba(cv: Canvas, scale: int = EXPORT_SCALE) -> Image.Image:
    return cv.to_rgba(scale)


def make_contact_card(draw, x, y, w, h, fill, outline=None, radius=18):
    draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill, outline=outline, width=1)


def hash_tree(paths: list[Path]) -> dict[str, str]:
    out = {}
    for base in paths:
        if base.is_file():
            files = [base]
        elif base.is_dir():
            files = sorted(p for p in base.rglob("*") if p.is_file() and p.name != "artifact-hashes.json")
        else:
            files = []
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            out[rel] = h.hexdigest()
    return out


# ---------------------------------------------------------------------------
# Palette swatches
# ---------------------------------------------------------------------------
def build_palette() -> None:
    out = PATHS["palette"]
    meta = {
        "name": "Gizmo 16-bit palette",
        "count": len(PALETTE_HEX),
        "logical_size": list(LOGICAL_SIZE),
        "export_size": list(EXPORT_SIZE),
        "colors": [
            {"name": n, "hex": PALETTE_HEX[n], "rgb": list(PALETTE_RGB[n])}
            for n in PALETTE_ORDER
        ],
        "ramps": RAMPS,
    }
    (out / "gizmo_palette.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    cols = 8
    rows = math.ceil(len(PALETTE_ORDER) / cols)
    sw, sh = 132, 78
    label_h = 60
    img = Image.new("RGB", (cols * sw + 40, rows * sh + label_h + 40), (16, 21, 29))
    d = ImageDraw.Draw(img)
    title_font = load_font(26)
    small_font = load_font(13)
    tiny_font = load_font(11)
    d.text((24, 16), f"GIZMO · PALETA PIXEL ART ({len(PALETTE_HEX)} COLORES)", font=title_font, fill=(247, 232, 203))
    d.text(
        (24, 46),
        "sRGB · píxeles lógicos 96×104 · exportación nearest-neighbor 192×208 (×2) / 384×416 (×4)",
        font=small_font,
        fill=(169, 183, 198),
    )
    for i, name in enumerate(PALETTE_ORDER):
        cx = 20 + (i % cols) * sw
        cy = label_h + 20 + (i // cols) * sh
        rgb = PALETTE_RGB[name]
        d.rounded_rectangle((cx, cy, cx + sw - 10, cy + sh - 10), radius=8, fill=rgb, outline=(54, 66, 82))
        hexv = PALETTE_HEX[name]
        lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        tc = (20, 20, 20) if lum > 150 else (245, 240, 230)
        d.text((cx + 7, cy + 6), name, font=tiny_font, fill=tc)
        d.text((cx + 7, cy + sh - 34), hexv.upper(), font=tiny_font, fill=tc)
    img.save(out / "gizmo_palette.png", "PNG")


# ---------------------------------------------------------------------------
# Prototypes A / B / C + comparison sheet
# ---------------------------------------------------------------------------
PROTOTYPE_FILES = {
    "A": "prototype_A_classic.png",
    "B": "prototype_B_chibi.png",
    "C": "prototype_C_premium.png",
}


def build_prototypes() -> dict[str, Canvas]:
    out = PATHS["prototypes"]
    out.mkdir(parents=True, exist_ok=True)
    canvases: dict[str, Canvas] = {}
    for key in ("A", "B", "C"):
        r = GizmoRenderer(key)
        cv = r.render(Pose(variant_key=key, blush=0.35))
        canvases[key] = cv
        save_rgba(cv, out / PROTOTYPE_FILES[key], EXPORT_SCALE)
    build_comparison_sheet(canvases)
    return canvases


def build_comparison_sheet(canvases: dict[str, Canvas]) -> None:
    W, H = 1380, 1000
    bg = (15, 20, 28)
    panel = (23, 30, 41)
    panel_sel = (30, 33, 39)
    gold = (224, 164, 86)
    cream = (247, 232, 203)
    muted = (163, 177, 192)
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    f_title = load_font(32)
    f_sub = load_font(15)
    f_name = load_font(19)
    f_small = load_font(12)
    f_tiny = load_font(11)
    f_badge = load_font(11)

    d.text((40, 26), "GIZMO · TRES PROPUESTAS DE PIXEL ART", font=f_title, fill=cream)
    d.text(
        (40, 68),
        "Mismo rig procedural, misma paleta de 51 colores y anclaje. Vistas ampliadas (384×416) y a tamaño real (192×208) sobre fondo oscuro y claro.",
        font=f_sub,
        fill=muted,
    )

    col_w = 420
    gap = 20
    left = 40
    y0 = 104
    card_h = 846
    titles = {"A": "GIZMO CLÁSICO", "B": "GIZMO CHIBI", "C": "GIZMO PREMIUM"}
    subtitles = {
        "A": "Proporciones cercanas al Mogwai cinematográfico",
        "B": "Cabeza y ojos más grandes, máxima ternura",
        "C": "Pixel art 16-bit: pelaje, luz cálida y expresividad",
    }
    notes = {
        "A": ["Fiel al Mogwai cinematográfico", "Cabeza y ojos contenidos", "Más alto y sobrio"],
        "B": ["Cabeza y ojos más grandes", "Cuerpo más pequeño y compacto", "Máxima ternura tipo chibi"],
        "C": ["Pelaje y luz con más detalle", "Equilibrio de proporciones y expresión", "Legible a 60 px y 208 px"],
    }
    for idx, key in enumerate(("A", "B", "C")):
        v = VARIANTS[key]
        x0 = left + idx * (col_w + gap)
        selected = key == SELECTED_VARIANT
        make_contact_card(d, x0, y0, col_w, card_h, panel_sel if selected else panel, outline=gold if selected else (48, 61, 78), radius=22)
        d.text((x0 + 22, y0 + 16), f"{key} · {titles[key]}", font=f_name, fill=gold if selected else cream)
        if selected:
            badge = "SELECCIONADA"
            bbox = d.textbbox((0, 0), badge, font=f_badge)
            bw = bbox[2] + 20
            d.rounded_rectangle((x0 + col_w - bw - 16, y0 + 15, x0 + col_w - 16, y0 + 39), radius=12, fill=gold)
            d.text((x0 + col_w - bw - 6, y0 + 21), badge, font=f_badge, fill=(24, 18, 12))
        d.text((x0 + 22, y0 + 42), subtitles[key], font=f_small, fill=muted)
        # Enlarged view (logical x4 = 384x416)
        big = canvases[key].to_rgba(4)
        bx = x0 + (col_w - 384) // 2
        by = y0 + 68
        # subtle checker card behind transparent sprite
        for yy in range(0, 416, 16):
            for xx in range(0, 384, 16):
                c = (25, 33, 45) if ((xx // 16 + yy // 16) % 2 == 0) else (22, 29, 40)
                d.rectangle((bx + xx, by + yy, bx + xx + 15, by + yy + 15), fill=c)
        d.rectangle((bx - 1, by - 1, bx + 384, by + 416), outline=(45, 58, 75))
        img.paste(big, (bx, by), big)
        # Real-size views on dark and light cards
        ry = by + 424
        d.text((x0 + 22, ry), "TAMAÑO REAL · 192×208", font=f_tiny, fill=muted)
        real = canvases[key].to_rgba(EXPORT_SCALE)
        dark_x = x0 + 26
        light_x = x0 + col_w - 26 - 192
        d.rounded_rectangle((dark_x - 6, ry + 20, dark_x + 198, ry + 228), radius=12, fill=(10, 14, 20), outline=(41, 53, 69))
        d.rounded_rectangle((light_x - 6, ry + 20, light_x + 198, ry + 228), radius=12, fill=(242, 231, 208), outline=(215, 201, 174))
        img.paste(real, (dark_x, ry + 26), real)
        img.paste(real, (light_x, ry + 26), real)
        # Notes
        ny = ry + 246
        for j, line in enumerate(notes[key]):
            d.text((x0 + 24, ny + j * 19), f"· {line}", font=f_small, fill=cream if selected else muted)

    d.text(
        (40, 966),
        "Criterios: fidelidad a Gizmo · calidad artística 16-bit · legibilidad reducida · consistencia entre estados · facilidad de animación procedural.",
        font=f_tiny,
        fill=(133, 148, 165),
    )
    d.text((W - 250, 966), "Seleccionada: C · Gizmo Premium Pixel Art", font=f_tiny, fill=gold)
    img.save(PATHS["prototypes"] / "comparison_sheet.png", "PNG")


# ---------------------------------------------------------------------------
# Base character + editable layers
# ---------------------------------------------------------------------------
def build_base() -> None:
    r = GizmoRenderer(SELECTED_VARIANT)
    p = Pose(variant_key=SELECTED_VARIANT, blush=0.35)
    base = r.render(p)
    save_rgba(base, PATHS["base"] / "gizmo_base_logical.png", 1)
    save_rgba(base, PATHS["base"] / "gizmo_base.png", EXPORT_SCALE)
    save_rgba(base, PATHS["base"] / "gizmo_base_hd.png", HD_SCALE)

    layers = render_layers(r, p)
    # Make the laptop layer a useful standalone prop layer (shown while working).
    laptop_cv = Canvas()
    r._draw_laptop(laptop_cv, Pose(variant_key=SELECTED_VARIANT, laptop=True, laptop_phase=0.25))
    layers["laptop"] = laptop_cv

    layer_meta = {
        "canvas": list(LOGICAL_SIZE),
        "export_2x": list(EXPORT_SIZE),
        "layers": [],
        "z_order_reference": [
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
        ],
    }
    descriptions = {
        "body": "Torso marrón chocolate, vientre crema esponjoso con borde festoneado, pecho y hombros.",
        "legs": "Piernas marrones cortas y patitas crema con tres dedos y almohadillas rosadas.",
        "arms": "Brazos marrón chocolate y manitas crema con tres dedos orientados al antebrazo.",
        "ear_left": "Oreja izquierda enorme: borde durazno, interior rosado/crema, pliegues y base de pelaje.",
        "ear_right": "Oreja derecha enorme: borde durazno, interior rosado/crema, pliegues y base de pelaje.",
        "head": "Cráneo marrón con copete, mejillas esponjosas crema, parches oculares claros, hocico durazno y llama frontal.",
        "eyes": "Esclerótica, iris marrón oscuro cálido y anillo limbal, sin pupilas ni brillos.",
        "pupils": "Pupilas oscuras y destellos blancos separados para animar la mirada.",
        "eyelids": "Párpados cerrados de ejemplo con arco relajado y pestañas (parpadeo/duerme).",
        "mouth": "Nariz coral con brillo y fosas, filtro y boca según expresión (sonrisa suave neutra).",
        "shadows": "Oclusión ambiental interna (bajo mentón y costado del cuerpo).",
        "fur_details": "Trazos y matas de pelaje superpuestos en cabeza, hombros y vientre.",
        "laptop": "Computadora portátil con pantalla terminal y cursor animado (estado running).",
    }
    contact_items = []
    for name in layer_meta["z_order_reference"]:
        cv = layers[name]
        save_rgba(cv, PATHS["layers"] / f"{name}.png", 1)
        save_rgba(cv, PATHS["layers"] / f"{name}@2x.png", EXPORT_SCALE)
        layer_meta["layers"].append(
            {"name": name, "file": f"{name}.png", "file_2x": f"{name}@2x.png", "description": descriptions[name]}
        )
        contact_items.append((name, cv))
    (PATHS["layers"] / "layers.json").write_text(json.dumps(layer_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Contact sheet of all layers
    cols = 4
    tw, th = 244, 264
    rows = math.ceil(len(contact_items) / cols)
    sheet = Image.new("RGB", (cols * tw + 32, rows * th + 88), (15, 20, 28))
    d = ImageDraw.Draw(sheet)
    d.text((24, 18), "GIZMO · CAPAS EDITABLES (96×104 lógicas, ×2 en el archivo @2x)", font=load_font(22), fill=(247, 232, 203))
    d.text((24, 50), "Cada capa es un PNG RGBA transparente; el generador las reconstruye y transforma de forma independiente.", font=load_font(13), fill=(163, 177, 192))
    for i, (name, cv) in enumerate(contact_items):
        cx = 16 + (i % cols) * tw
        cy = 82 + (i // cols) * th
        make_contact_card(d, cx, cy, tw - 12, th - 12, (31, 40, 54), outline=(45, 58, 75), radius=12)
        # subtle checker so dark pixels (pupils, outline) remain readable in the layer preview
        for yy in range(34, th - 16, 12):
            for xx in range(10, tw - 20, 12):
                if ((xx // 12 + yy // 12) % 2) == 0:
                    d.rectangle((cx + xx, cy + yy, cx + xx + 11, cy + yy + 11), fill=(27, 36, 49))
        d.text((cx + 12, cy + 10), name, font=load_font(14), fill=(240, 222, 188))
        im = cv.to_rgba(2)
        if cv.bbox() is None:
            d.text((cx + 12, cy + 120), "(capa vacía en pose neutra)", font=load_font(11), fill=(130, 145, 160))
        else:
            sheet.paste(im, (cx + 16, cy + 34), im)
    sheet.save(PATHS["layers"] / "layers_contact_sheet.png", "PNG")


# ---------------------------------------------------------------------------
# 30 FPS animation rendering + exports
# ---------------------------------------------------------------------------
def frame_delay_pattern(n: int) -> list[int]:
    pat = [33, 33, 34]
    return [pat[i % 3] for i in range(n)]


def gif_delay_pattern(n: int) -> list[int]:
    # centisecond GIF delays: 3/3/4 cs -> 100 ms per 3 frames -> average 30 fps
    pat = [30, 30, 40]
    return [pat[i % 3] for i in range(n)]


def animated_apng_save(frames: list[Image.Image], durations: list[int], path: Path) -> None:
    """APNG writer that keeps every 30 FPS frame.

    Pillow's PNG writer folds identical consecutive frames into a longer hold.
    Alternating OP_NONE / OP_BACKGROUND disposal prevents that merge (every
    frame is a full-canvas image, so clearing to background is invisible).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    disposals = [0 if i % 2 == 0 else 1 for i in range(len(frames))]
    frames[0].save(
        path,
        format="PNG",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        disposal=disposals,
        blend=0,
    )


def _webp_chunk(tag: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if len(payload) % 2 else b""
    return tag + len(payload).to_bytes(4, "little") + payload + pad


def _still_webp_image_chunks(im: Image.Image) -> list[tuple[bytes, bytes]]:
    """Encode one lossless RGBA WebP still and return its image-data chunks."""
    from io import BytesIO

    buf = BytesIO()
    im.save(buf, format="WEBP", lossless=True, exact=True, quality=100, method=4)
    data = buf.getvalue()
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("unexpected still WebP header")
    chunks: list[tuple[bytes, bytes]] = []
    i = 12
    while i + 8 <= len(data):
        tag = data[i : i + 4]
        size = int.from_bytes(data[i + 4 : i + 8], "little")
        payload = data[i + 8 : i + 8 + size]
        if tag in (b"ALPH", b"VP8 ", b"VP8L"):
            chunks.append((tag, payload))
        i += 8 + size + (size & 1)
    if not chunks:
        raise ValueError("no WebP image chunks found")
    return chunks


def animated_webp_save(frames: list[Image.Image], durations: list[int], path: Path) -> None:
    """Write a lossless animated WebP with exactly one frame per timeline frame.

    libwebp's animation encoder merges identical consecutive frames. We build
    the RIFF container ourselves (VP8X + ANIM + one ANMF per frame, each frame
    a full-canvas lossless VP8L payload, blending disabled) so plays at a true
    30 FPS average (33/33/34 ms) with the exact expected frame count.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    widths = {im.size for im in frames}
    if len(widths) != 1:
        raise ValueError("all frames must share the same size")
    w, h = frames[0].size
    if len(frames) != len(durations):
        raise ValueError("durations length must match frames")
    # VP8X: animation (0x02) + alpha (0x10)
    vp8x = bytes([0x12, 0x00, 0x00, 0x00]) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    anim = (0).to_bytes(4, "little") + (0).to_bytes(2, "little")  # transparent BGRA background, infinite loop
    body = _webp_chunk(b"VP8X", vp8x) + _webp_chunk(b"ANIM", anim)
    for im, dur in zip(frames, durations):
        payload = (
            (0).to_bytes(3, "little") * 2
            + (w - 1).to_bytes(3, "little")
            + (h - 1).to_bytes(3, "little")
            + int(dur).to_bytes(3, "little")
            + bytes([0x02])  # disposal none, blending: do not blend (full frame replaces previous)
        )
        for tag, chunk_payload in _still_webp_image_chunks(im):
            payload += _webp_chunk(tag, chunk_payload)
        body += _webp_chunk(b"ANMF", payload)
    out = b"RIFF" + (4 + len(body)).to_bytes(4, "little") + b"WEBP" + body
    path.write_bytes(out)


def gif_from_logical_frames(logical_frames: list[Canvas], path: Path, durations_ms: list[int]) -> None:
    """Transparent GIF with exact palette indices (index 0 reserved for transparency)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pal = [0, 0, 0] + [v for name in PALETTE_ORDER for v in PALETTE_RGB[name]]
    pal += [0] * (768 - len(pal))
    pimgs: list[Image.Image] = []
    for cv in logical_frames:
        arr = np.kron(cv.idx, np.ones((EXPORT_SCALE, EXPORT_SCALE), dtype=np.int16))
        p = np.zeros(arr.shape, dtype=np.uint8)
        opaque = arr >= 0
        p[opaque] = (arr[opaque] + 1).astype(np.uint8)
        im = Image.fromarray(p, mode="P")
        im.putpalette(pal)
        im.info["transparency"] = 0
        pimgs.append(im)
    pimgs[0].save(
        path,
        format="GIF",
        save_all=True,
        append_images=pimgs[1:],
        duration=durations_ms,
        loop=0,
        transparency=0,
        disposal=2,
        optimize=False,
    )


def build_preview_strip(frames: list[Image.Image], out_path: Path, cols: int) -> tuple[int, int]:
    n = len(frames)
    cols = max(1, min(cols, n))
    rows = math.ceil(n / cols)
    fw, fh = frames[0].size
    sheet = Image.new("RGBA", (cols * fw, rows * fh), (0, 0, 0, 0))
    for i, im in enumerate(frames):
        sheet.paste(im, ((i % cols) * fw, (i // cols) * fh))
    save_png_image(sheet, out_path)
    return cols, rows


# Cache of logical clips rendered by build_animations so a full `build.py all`
# does not render the same 732 frames twice for packaging.
_LOGICAL_CLIPS: dict[str, list[Canvas]] = {}


def build_animations() -> dict:
    r = GizmoRenderer(SELECTED_VARIANT)
    summary = {"fps": TIMELINE_FPS, "frame_ms": 1000 / TIMELINE_FPS, "states": {}}
    preview_frames_dir = PATHS["preview"] / "assets" / "frames"
    preview_frames_dir.mkdir(parents=True, exist_ok=True)

    for st in STATES_30FPS:
        t0 = time.time()
        logical = render_logical_clip(st, SELECTED_VARIANT, r)
        _LOGICAL_CLIPS[st] = logical
        n = len(logical)
        durs = frame_delay_pattern(n)
        gif_durs = gif_delay_pattern(n)

        # individual frames (export resolution 192x208, RGBA, nearest-neighbour)
        fdir = PATHS["frames"] / st
        if fdir.exists():
            shutil.rmtree(fdir)
        fdir.mkdir(parents=True, exist_ok=True)
        rgba_frames: list[Image.Image] = []
        for i, cv in enumerate(logical):
            im = cv.to_rgba(EXPORT_SCALE)
            im.save(fdir / f"frame_{i:03d}.png", "PNG")
            rgba_frames.append(im)

        # APNG / WebP / GIF
        animated_apng_save(rgba_frames, durs, PATHS["apng"] / f"{st}.png")
        animated_webp_save(rgba_frames, durs, PATHS["webp"] / f"{st}.webp")
        gif_from_logical_frames(logical, PATHS["gif"] / f"{st}.gif", gif_durs)

        # preview frame strip
        strip_cols = min(15, n)
        cols, rows = build_preview_strip(rgba_frames, preview_frames_dir / f"{st}.png", strip_cols)

        native_row = ROW_NAMES.index(st) if st in ROW_NAMES else None
        summary["states"][st] = {
            "frames": n,
            "duration_s": CLIP_DURATION_S[st],
            "frame_durations_ms": durs,
            "gif_durations_ms": gif_durs,
            "native_row": native_row,
            "preview_sheet": {"file": f"assets/frames/{st}.png", "cols": cols, "rows": rows, "frameW": CELL_W, "frameH": CELL_H},
        }
        print(f"  [{st:13s}] {n:3d} frames, {CLIP_DURATION_S[st]:.1f}s, {time.time()-t0:.1f}s")
    return summary


# ---------------------------------------------------------------------------
# Native spritesheet bundles (standard Codex 192x208 and Orca HD 384x416)
# ---------------------------------------------------------------------------
def build_native_sheet(cell: tuple[int, int], scale: int) -> tuple[Image.Image, dict, dict[int, list[Canvas]]]:
    r = GizmoRenderer(SELECTED_VARIANT)
    cw, ch = cell
    sheet = Image.new("RGBA", (cw * COLS, ch * NATIVE_ROWS), (0, 0, 0, 0))
    anims = {}
    logical_rows: dict[int, list[Canvas]] = {}
    for row_idx, name in enumerate(ROW_NAMES):
        frames, durs = render_native_row(name, SELECTED_VARIANT, r)
        logical_rows[row_idx] = frames
        anims[name] = {"row": row_idx, "frames": len(frames), "frameDurationsMs": durs}
        for col_idx, cv in enumerate(frames):
            im = cv.to_rgba(scale)
            sheet.paste(im, (col_idx * cw, row_idx * ch))
    return sheet, anims, logical_rows


def build_package() -> dict:
    dist = PATHS["dist"]
    dist.mkdir(parents=True, exist_ok=True)

    # Standard (Codex 192x208) and HD (Orca 384x416) sheets
    std_sheet, std_anims, std_logical = build_native_sheet(NATIVE_CELL, EXPORT_SCALE)
    hd_sheet, hd_anims, _ = build_native_sheet(HD_CELL, HD_SCALE)

    def write_bundle(
        bundle_dir: Path,
        pet_id: str,
        display_name: str,
        desc: str,
        cell: tuple[int, int],
        sheet: Image.Image,
        anims: dict,
        fps: int = NATIVE_FPS,
    ):
        if bundle_dir.exists():
            shutil.rmtree(bundle_dir)
        bundle_dir.mkdir(parents=True, exist_ok=True)
        save_webp_lossless(sheet, bundle_dir / "spritesheet.webp")
        manifest = {
            "id": pet_id,
            "displayName": display_name,
            "description": desc,
            "spritesheetPath": "spritesheet.webp",
            # Always declare the frame grid: Orca 1.4.312 only uses manifest
            # animations when `frame` is present (otherwise it drops to auto-detection).
            "frame": {"width": cell[0], "height": cell[1]},
            "fps": fps,
            "defaultAnimation": "idle",
            "animations": anims,
        }
        (bundle_dir / "pet.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    write_bundle(
        dist / "gizmo.codex-pet",
        "gizmo",
        "Gizmo",
        DESCRIPTION,
        NATIVE_CELL,
        std_sheet,
        std_anims,
    )
    write_bundle(
        dist / "gizmo-hd.codex-pet",
        "gizmo-hd",
        "Gizmo HD",
        DESCRIPTION + " Versión HD (384×416) para Orca a tamaño 208 o 104.",
        HD_CELL,
        hd_sheet,
        hd_anims,
    )
    save_png_image(std_sheet, dist / "gizmo-spritesheet.png")
    save_png_image(hd_sheet, dist / "gizmo-spritesheet-hd.png")

    # ------------------------------------------------------------------
    # Orca 1.4.312 native bundle with real 30 FPS rows.
    # Orca derives columns = sheetWidth / frame.width and supports up to 512
    # frames per animation, so we can fit the full clips in 150 columns at
    # logical 96x104 cells. This is Orca-only: Codex still uses the standard
    # 8x9 192x208 bundle above.
    # ------------------------------------------------------------------
    from gizmo.animation import render_logical_clip

    r30 = GizmoRenderer(SELECTED_VARIANT)
    cw, ch = ORCA_WIDE_CELL
    trim = ORCA_WIDE_TRIM_TOP
    cols = ORCA_WIDE_MAX_FRAMES
    orca_sheet = Image.new("RGBA", (cw * cols, ch * NATIVE_ROWS), (0, 0, 0, 0))
    orca_anims: dict = {}
    for row_idx, name in enumerate(ROW_NAMES):
        n_frames = frame_count(name)
        durs = frame_duration_pattern(n_frames)
        orca_anims[name] = {
            "row": row_idx,
            "frames": n_frames,
            "frameDurationsMs": durs,
        }
        logical_clip = _LOGICAL_CLIPS.get(name)
        if logical_clip is not None:
            for col_idx, cv in enumerate(logical_clip):
                cell_cv = Canvas(cw, ch)
                cell_cv.idx = cv.idx[trim : trim + ch, :].copy()
                orca_sheet.paste(cell_cv.to_rgba(1), (col_idx * cw, row_idx * ch))
        else:
            # standalone `build.py package`: reuse the exported 192x208 frames
            # (exact nearest-neighbour downscale) instead of re-rendering 732 frames
            for col_idx in range(n_frames):
                fpath = PATHS["frames"] / name / f"frame_{col_idx:03d}.png"
                im = Image.open(fpath).convert("RGBA")
                if im.size != (cw, ch):
                    im = im.resize((cw, ch), Image.Resampling.NEAREST)
                orca_sheet.paste(im, (col_idx * cw, row_idx * ch))
    write_bundle(
        dist / "gizmo-orca-30fps.codex-pet",
        "gizmo-orca-30fps",
        "Gizmo 30 FPS",
        DESCRIPTION
        + " Bundle para Orca 1.4.312 con animaciones completas a 30 FPS por estado"
        " (celda lógica 96×104; usa tamaño 210 px para ~2× o 310 px para ~3×).",
        (cw, ch),
        orca_sheet,
        orca_anims,
        fps=ORCA_WIDE_FPS,
    )
    save_png_image(orca_sheet, dist / "gizmo-spritesheet-orca-30fps.png")

    # Top-level 30 FPS idle deliverables
    shutil.copyfile(PATHS["apng"] / "idle.png", dist / "gizmo-idle-30fps.png")
    shutil.copyfile(PATHS["webp"] / "idle.webp", dist / "gizmo-idle-30fps.webp")

    # Animated README/preview GIF on a designed dark surface with caption.
    # Use the full 30 FPS idle clip (150 frames), not the 8-pose native row.
    idle_30fps = _LOGICAL_CLIPS.get("idle") or render_logical_clip("idle", SELECTED_VARIANT, r30)
    build_preview_gif(idle_30fps, dist / "gizmo-preview.gif")

    # Single-image showcase accepted by Orca's "Upload your own… / Pet image"
    # dialog: all 10 states concatenated in one APNG/WebP/GIF loop.
    all_states = build_all_states_media(dist)
    build_import_help(dist)

    return {"standard": std_anims, "hd": hd_anims, "orca30": orca_anims, "all_states": all_states}


def _export_frame_to_logical_canvas(im: Image.Image) -> Canvas:
    """Convert an exported 192x208 RGBA frame back to a logical 96x104 Canvas."""
    arr = np.array(im.convert("RGBA"), dtype=np.uint8)
    if arr.shape[0] == LOGICAL_H * EXPORT_SCALE and arr.shape[1] == LOGICAL_W * EXPORT_SCALE:
        arr = arr[::EXPORT_SCALE, ::EXPORT_SCALE]
    else:
        arr = np.array(im.convert("RGBA").resize(LOGICAL_SIZE, Image.Resampling.NEAREST), dtype=np.uint8)
    cv = Canvas()
    cv.idx = np.full((LOGICAL_H, LOGICAL_W), -1, dtype=np.int16)
    opaque = arr[..., 3] > 0
    rgb = (arr[..., 0].astype(np.uint32) << 16) | (arr[..., 1].astype(np.uint32) << 8) | arr[..., 2].astype(np.uint32)
    code_to_idx = {}
    for name, idx in PALETTE_INDEX.items():
        r, g, b = PALETTE_RGB[name]
        code_to_idx[(r << 16) | (g << 8) | b] = idx
    for code in np.unique(rgb[opaque]).tolist():
        idx = code_to_idx.get(int(code))
        if idx is not None:
            cv.idx[opaque & (rgb == code)] = idx
    return cv


# Order of the single-image "all states" showcase loop (all accepted by Orca's
# "Upload your own… / Pet image" dialog, which only accepts image files).
ALL_STATES_ORDER = [
    "idle",
    "running",
    "waiting",
    "review",
    "failed",
    "sleeping",
    "waving",
    "jumping",
    "running-right",
    "running-left",
]


def build_all_states_media(dist: Path) -> dict:
    """One APNG/WebP/GIF containing every state in sequence.

    Orca's "Upload your own…" picker only accepts single image files. This
    showcase image lets that dialog display every animation in one loop. It is
    not state-reactive; state reactivity requires the .codex-pet bundle menu.
    """
    frames: list[Image.Image] = []
    logicals: list[Canvas] = []
    durs: list[int] = []
    for st in ALL_STATES_ORDER:
        n = frame_count(st)
        durs.extend(frame_delay_pattern(n))
        clip = _LOGICAL_CLIPS.get(st)
        if clip is not None:
            for cv in clip:
                logicals.append(cv)
                frames.append(cv.to_rgba(EXPORT_SCALE))
        else:
            for i in range(n):
                im = Image.open(PATHS["frames"] / st / f"frame_{i:03d}.png").convert("RGBA")
                frames.append(im)
                logicals.append(_export_frame_to_logical_canvas(im))
    gif_durs = gif_delay_pattern(len(frames))
    animated_apng_save(frames, durs, dist / "gizmo-all-30fps.png")
    animated_webp_save(frames, durs, dist / "gizmo-all-30fps.webp")
    gif_from_logical_frames(logicals, dist / "gizmo-all-30fps.gif", gif_durs)
    return {"frames": len(frames), "duration_ms": sum(durs), "fps": len(frames) * 1000.0 / sum(durs)}


def build_import_help(dist: Path) -> None:
    lines = [
        "GIZMO — CÓMO IMPORTAR (Orca 1.4.312 / Codex)",
        "==============================================",
        "",
        "1) SI EN ORCA SOLO VES EL DIÁLOGO «Pick pet» CON FILTRO «Pet image»",
        "   (ese diálogo acepta un único archivo de imagen: PNG/APNG, WebP, GIF)",
        "   ------------------------------------------------------------------",
        "   Elige:  dist/gizmo-all-30fps.png   (APNG recomendado: todos los estados)",
        "   o bien: dist/gizmo-all-30fps.webp  (WebP animado lossless)",
        "   o bien: dist/gizmo-all-30fps.gif   (GIF de respaldo)",
        "",
        "   Ese archivo contiene TODAS las animaciones en secuencia (idle, running,",
        "   waiting, review, failed, sleeping, waving, jumping, running-right,",
        "   running-left) a 30 FPS durante 24,4 s en bucle.",
        "   IMPORTANTE: al ser una imagen única, Orca la reproduce siempre en bucle",
        "   y NO cambia de estado según lo que hagan tus agentes.",
        "",
        "2) PARA QUE ORCA 1.4.312 CAMBIE DE ANIMACIÓN SEGÚN EL AGENTE (30 FPS reales)",
        "   ---------------------------------------------------------------------------",
        "   El diálogo «Pick pet / Pet image» NO sirve para esto. Usa el OTRO menú:",
        "   Menú Pet (barra de estado) -> Choose pet -> Import .codex-pet bundle…",
        "   (se abre un selector de carpeta titulado «Pick a .codex-pet bundle»).",
        "   Selecciona la CARPETA:  dist/gizmo-orca-30fps.codex-pet",
        "   (o el archivo pet.json que hay dentro).",
        "   Cierra Orca por completo y vuelve a abrirlo.",
        "   En Pet -> Choose pet elige «Gizmo 30 FPS» y pon Size en 210 px (≈2×) o",
        "   310 px (≈3×).",
        "   Estados que Orca 1.4.312 reproduce solo: idle, running, waiting, review,",
        "   jumping, running-right y running-left. waving/failed son para Codex.",
        "",
        "3) PARA CODEX (formato oficial 8×9, 192×208)",
        "   ------------------------------------------",
        "   Usa la CARPETA: dist/gizmo.codex-pet",
        "   (contiene pet.json + spritesheet.webp 1536×1872, 8 columnas × 9 filas).",
        "   Cópiala a tu carpeta de mascotas de Codex (por ejemplo ~/.codex/pets/gizmo)",
        "   y elige «Gizmo» en Settings -> Appearance -> Pets o con /pet.",
        "",
        "4) ARCHIVOS SUELTOS",
        "   -----------------",
        "   dist/gizmo-idle-30fps.png / .webp : solo idle en bucle (lo que ya probaste).",
        "   dist/gizmo-hd.codex-pet          : bundle 8×9 HD (384×416) para Orca/Codex.",
        "   dist/gizmo-spritesheet*.png      : hojas para inspección.",
        "",
    ]
    (dist / "COMO-IMPORTAR.txt").write_text("\n".join(lines), encoding="utf-8")


def build_preview_gif(idle_logical: list[Canvas], out_path: Path) -> None:
    W, H = 460, 500
    bg = (13, 19, 27)
    panel = (20, 28, 39)
    line = (30, 42, 56)
    cream = (244, 232, 206)
    gold = (224, 164, 86)
    muted = (154, 170, 186)

    ui_rgb = [tuple(int(c[i : i + 2], 16) for i in (1, 3, 5)) for c in PREVIEW_UI_COLORS]
    pet_rgb = [PALETTE_RGB[n] for n in PALETTE_ORDER]
    palette_colors = ui_rgb + pet_rgb
    assert len(palette_colors) <= 256
    pal = [v for rgb in palette_colors for v in rgb]
    pal += [0] * (768 - len(pal))
    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(pal)

    base = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(base)
    # subtle decorative grid (flat colours to stay palette-exact)
    for gx in range(0, W, 32):
        d.line([(gx, 0), (gx, H)], fill=(16, 23, 33), width=1)
    for gy in range(0, H, 32):
        d.line([(0, gy), (W, gy)], fill=(16, 23, 33), width=1)
    d.rounded_rectangle((20, 18, W - 20, H - 56), radius=22, fill=panel, outline=line, width=2)
    # corner accents
    d.line([(38, 40), (38, 28), (50, 28)], fill=gold, width=2)
    d.line([(W - 38, 40), (W - 38, 28), (W - 50, 28)], fill=gold, width=2)
    d.line([(38, H - 78), (38, H - 66), (50, H - 66)], fill=gold, width=2)
    d.line([(W - 38, H - 78), (W - 38, H - 66), (W - 50, H - 66)], fill=gold, width=2)
    f_cap = load_font(17)
    f_small = load_font(12)
    d.text((34, H - 47), "GIZMO", font=f_cap, fill=gold)
    d.text((112, H - 44), "Mogwai pixel art · idle · 30 FPS · 96×104 lógicas", font=f_small, fill=muted)

    # Pre-quantize the background plate with the fixed palette
    base_p = base.quantize(palette=pal_img, dither=Image.Dither.NONE)
    rgb_lookup = {rgb: i for i, rgb in enumerate(palette_colors)}
    bg_idx = len(ui_rgb)  # palette index where the pet palette starts

    pframes = []
    for cv in idle_logical:
        p = np.array(base_p, dtype=np.uint8)
        # render pet at logical x4 (384x416) and place inside the rounded card
        up = np.kron(cv.idx, np.ones((4, 4), dtype=np.int16))
        ox, oy = (W - 384) // 2, 34
        region = p[oy : oy + up.shape[0], ox : ox + up.shape[1]]
        opaque = up >= 0
        region[opaque] = (up[opaque] + bg_idx).astype(np.uint8)
        im = Image.fromarray(p, mode="P")
        im.putpalette(pal)
        pframes.append(im)
    pframes[0].save(
        out_path,
        format="GIF",
        save_all=True,
        append_images=pframes[1:],
        duration=gif_delay_pattern(len(pframes)),
        loop=0,
        optimize=False,
        disposal=1,
    )


# ---------------------------------------------------------------------------
# Preview data + static assets
# ---------------------------------------------------------------------------
def build_preview(anim_summary: dict | None = None) -> None:
    preview = PATHS["preview"]
    assets = preview / "assets"
    (assets / "frames").mkdir(parents=True, exist_ok=True)
    # Copy native sheet and manifest for the Orca simulation / sheet inspector
    shutil.copyfile(PATHS["dist"] / "gizmo-spritesheet.png", assets / "gizmo-spritesheet.png")
    shutil.copyfile(PATHS["dist"] / "gizmo.codex-pet" / "pet.json", assets / "pet.json")
    # Copy base still for reference
    shutil.copyfile(PATHS["base"] / "gizmo_base.png", assets / "gizmo_base.png")

    if anim_summary is None:
        # rebuild metadata from config + frame counts (no re-render)
        anim_summary = {"fps": TIMELINE_FPS, "states": {}}
        for st in STATES_30FPS:
            n = frame_count(st)
            cols = min(15, n)
            rows = math.ceil(n / cols)
            anim_summary["states"][st] = {
                "frames": n,
                "duration_s": CLIP_DURATION_S[st],
                "native_row": ROW_NAMES.index(st) if st in ROW_NAMES else None,
                "preview_sheet": {"file": f"assets/frames/{st}.png", "cols": cols, "rows": rows, "frameW": CELL_W, "frameH": CELL_H},
            }

    manifest = json.loads((PATHS["dist"] / "gizmo.codex-pet" / "pet.json").read_text(encoding="utf-8"))
    state_labels = {
        "idle": ("Idle", "Respiración suave, parpadeos, orejas y miradas ocasionales."),
        "running": ("Working / Running", "Sentado frente a una computadora pequeña, escribiendo con las dos manos."),
        "waiting": ("Waiting", "Cabeza inclinada, una oreja levantada, mirada curiosa y mano en el pecho."),
        "review": ("Review / Success", "Sonrisa, salto de celebración, brazos arriba y regreso natural."),
        "failed": ("Failed / Error", "Orejas caídas, mirada baja, expresión triste y recuperación gradual."),
        "sleeping": ("Sleeping", "Ojos cerrados, respiración lenta y movimientos mínimos (solo 30 FPS)."),
        "waving": ("Waving", "Saludo amistoso con la patita derecha."),
        "jumping": ("Jumping", "Salto de hover con anticipación, impulso, ápice y aterrizaje."),
        "running-right": ("Running Right", "Trotecito al arrastrar hacia la derecha."),
        "running-left": ("Running Left", "Espejo exacto de running-right."),
    }
    states = []
    for st in STATES_30FPS:
        s = anim_summary["states"][st]
        label, desc = state_labels[st]
        states.append(
            {
                "name": st,
                "label": label,
                "description": desc,
                "frames": s["frames"],
                "durationS": s["duration_s"],
                "nativeRow": s["native_row"],
                "nativePlayable": st in ORCA_SELECTABLE,
                "inCodexContract": st in ROW_NAMES,
                "sheet": s["preview_sheet"],
                "nativeDurations": manifest["animations"].get(st, {}).get("frameDurationsMs") if st in ROW_NAMES else None,
            }
        )

    data = {
        "name": "Gizmo",
        "version": "1.0.0",
        "timelineFps": TIMELINE_FPS,
        "logicalSize": list(LOGICAL_SIZE),
        "exportSize": list(EXPORT_SIZE),
        "palette": [PALETTE_HEX[n] for n in PALETTE_ORDER],
        "states": states,
        "native": {
            "manifest": manifest,
            "sheet": "assets/gizmo-spritesheet.png",
            "cols": COLS,
            "rows": NATIVE_ROWS,
            "cell": list(NATIVE_CELL),
            "sheetSize": [NATIVE_CELL[0] * COLS, NATIVE_CELL[1] * NATIVE_ROWS],
            "playableInOrca": sorted(ORCA_SELECTABLE),
            "unusedInOrca": sorted(ORCA_UNUSED_ROWS),
            "orcaVersion": "1.4.312",
            "orcaDefaultSize": 180,
        },
        "scales": [60, 104, 180, 208],
    }
    (preview / "data.js").write_text(
        "// Generated by scripts/build.py preview. Local only; no network requests.\n"
        "window.GIZMO_PREVIEW_DATA = " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )


def write_hashes() -> None:
    targets = [
        PATHS["base"],
        PATHS["layers"],
        PATHS["palette"],
        PATHS["prototypes"],
        PATHS["apng"],
        PATHS["webp"],
        PATHS["gif"],
        PATHS["frames"],
        PATHS["dist"],
        PATHS["preview"] / "data.js",
        PATHS["preview"] / "index.html",
        PATHS["preview"] / "styles.css",
        PATHS["preview"] / "app.js",
        PATHS["preview"] / "favicon.svg",
        PATHS["preview"] / "assets" / "frames",
        PATHS["preview"] / "assets" / "gizmo-spritesheet.png",
        PATHS["preview"] / "assets" / "pet.json",
        PATHS["preview"] / "assets" / "gizmo_base.png",
    ]
    hashes = hash_tree(targets)
    (PATHS["docs"] / "artifact-hashes.json").write_text(json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "target",
        choices=["all", "palette", "prototypes", "base", "animations", "package", "preview", "hashes"],
        nargs="?",
        default="all",
    )
    args = ap.parse_args()
    ensure_dirs()
    t_all = time.time()

    if args.target in ("all", "palette"):
        print("[build] palette")
        build_palette()
    if args.target in ("all", "prototypes"):
        print("[build] prototypes A/B/C + comparison sheet")
        build_prototypes()
    if args.target in ("all", "base"):
        print("[build] base character + editable layers")
        build_base()
    summary = None
    if args.target in ("all", "animations"):
        print("[build] 30 FPS animations (frames, APNG, WebP, GIF, preview strips)")
        summary = build_animations()
        (PATHS["docs"] / "animation-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if args.target in ("all", "package"):
        print("[build] native bundles (standard + HD + Orca 30 FPS) + dist artifacts")
        build_package()
    if args.target in ("all", "preview"):
        print("[build] preview data + static assets")
        build_preview(summary)
    if args.target in ("all", "hashes"):
        print("[build] artifact hashes")
        write_hashes()
    print(f"[build] done in {time.time()-t_all:.1f}s")


if __name__ == "__main__":
    main()
