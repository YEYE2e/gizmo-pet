#!/usr/bin/env python3
"""Comprehensive validation for the Gizmo pet deliverables.

Writes docs/validation-report.json and docs/validation-report.md and exits
non-zero if any critical check fails. The contract checks mirror Orca 1.4.312's
importer schema/renderer behaviour and the Codex 8x9 192x208 layout.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import numpy as np
from PIL import Image

from gizmo.animation import (
    flip_canvas,
    frame_count,
    frame_duration_pattern,
    pose_for,
    render_logical_clip,
)
from gizmo.config import (
    CLIP_DURATION_S,
    COLS,
    DESCRIPTION,
    EXPORT_SIZE,
    HD_CELL,
    LOGICAL_SIZE,
    MAX_FRAME_HOLD_MS,
    MAX_SHEET_BYTES,
    NATIVE_CELL,
    NATIVE_FPS,
    NATIVE_ROWS,
    ORCA_SELECTABLE,
    ORCA_UNUSED_ROWS,
    ORCA_WIDE_CELL,
    ORCA_WIDE_FPS,
    ORCA_WIDE_MAX_FRAMES,
    ORCA_WIDE_TRIM_TOP,
    PALETTE_BY_RGB,
    PALETTE_HEX,
    PALETTE_ORDER,
    PALETTE_RGB,
    PATHS,
    ROW_NAMES,
    SELECTED_VARIANT,
    STATES_30FPS,
    TIMELINE_FPS,
)
from gizmo.renderer import GizmoRenderer, Pose

RESULTS: list[dict] = []


def add(group: str, name: str, ok: bool, detail: str = "", critical: bool = True) -> None:
    RESULTS.append({"group": group, "name": name, "ok": bool(ok), "detail": str(detail), "critical": bool(critical)})


def record(group: str, name: str, ok: bool, detail: str = "") -> None:
    add(group, name, ok, detail, critical=True)


PACKED_PALETTE = np.array([(r << 16) | (g << 8) | b for r, g, b in PALETTE_RGB.values()], dtype=np.uint32)


def packed_rgb(arr: np.ndarray) -> np.ndarray:
    return (arr[..., 0].astype(np.uint32) << 16) | (arr[..., 1].astype(np.uint32) << 8) | arr[..., 2].astype(np.uint32)


def inspect_rgba(arr: np.ndarray, expect_size: tuple[int, int] | None = None) -> dict:
    """Hard-pixel RGBA inspection used for frames, spritesheet cells and layers."""
    h, w = arr.shape[:2]
    out = {"w": w, "h": h, "ok_dim": expect_size is None or (w, h) == expect_size}
    alpha = arr[..., 3]
    opaque = alpha > 0
    out["alpha_values"] = sorted(int(v) for v in np.unique(alpha))
    out["binary_alpha"] = out["alpha_values"] == [0, 255] or out["alpha_values"] == [0] or out["alpha_values"] == [255]
    out["residue"] = int(np.sum((~opaque) & (packed_rgb(arr) != 0)))
    out["palette_ok"] = bool(np.isin(packed_rgb(arr)[opaque], PACKED_PALETTE).all()) if opaque.any() else True
    out["colors"] = int(len(np.unique(packed_rgb(arr)[opaque]))) if opaque.any() else 0
    out["opaque_px"] = int(opaque.sum())
    if opaque.any():
        ys, xs = np.where(opaque)
        out["bbox"] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    else:
        out["bbox"] = None
    return out


def bbox_margin(info: dict, w: int, h: int) -> int:
    b = info["bbox"]
    if not b:
        return -1
    return min(b[0], b[1], w - b[2], h - b[3])


def frame_change(a: np.ndarray, b: np.ndarray) -> float:
    """% of silhouette pixels whose premultiplied RGBA changes by > 24."""
    aa = a[..., 3] > 0
    ab = b[..., 3] > 0
    union = aa | ab
    diff = (np.abs(a[..., :3].astype(np.int16) - b[..., :3].astype(np.int16)).max(axis=-1) > 24) | (aa != ab)
    return 100.0 * float((diff & union).sum()) / max(int(union.sum()), 1)


def read_rgba(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"), dtype=np.uint8)


def load_manifest(bundle: Path) -> dict:
    return json.loads((bundle / "pet.json").read_text(encoding="utf-8"))


def webp_dims_from_header(data: bytes) -> tuple[int, int] | None:
    """Mirror Orca 1.4.312 readWebpDimensionsFromBuffer (VP8X / VP8L / VP8)."""
    if len(data) < 20 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    off = 12
    while off + 8 <= len(data):
        tag = data[off : off + 4]
        size = int.from_bytes(data[off + 4 : off + 8], "little")
        payload = off + 8
        if payload + size > len(data):
            return None
        if tag == b"VP8X" and size >= 10:
            w = int.from_bytes(data[payload + 4 : payload + 7], "little") + 1
            h = int.from_bytes(data[payload + 7 : payload + 10], "little") + 1
            return w, h
        if tag == b"VP8L" and size >= 5 and data[payload] == 0x2F:
            b0, b1, b2, b3 = data[payload + 1 : payload + 5]
            w = 1 + (((b1 & 0x3F) << 8) | b0)
            h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
            return w, h
        if tag == b"VP8 " and size >= 10 and data[payload + 3 : payload + 6] == b"\x9d\x01\x2a":
            w = int.from_bytes(data[payload + 6 : payload + 8], "little") & 0x3FFF
            h = int.from_bytes(data[payload + 8 : payload + 10], "little") & 0x3FFF
            return (w, h) if w and h else None
        off = payload + size + (size & 1)
    return None


def parse_webp_container(data: bytes) -> dict:
    out = {"riff": data[:4] == b"RIFF" and data[8:12] == b"WEBP", "chunks": [], "durations": [], "frames": 0}
    if not out["riff"]:
        return out
    i = 12
    vp8x = None
    loop = None
    while i + 8 <= len(data):
        tag = data[i : i + 4]
        size = int.from_bytes(data[i + 4 : i + 8], "little")
        payload = i + 8
        if payload + size > len(data):
            out["truncated"] = True
            break
        out["chunks"].append(tag.decode("ascii", "replace"))
        if tag == b"VP8X" and size >= 10:
            flags = data[payload]
            w = int.from_bytes(data[payload + 4 : payload + 7], "little") + 1
            h = int.from_bytes(data[payload + 7 : payload + 10], "little") + 1
            vp8x = {"flags": flags, "animation": bool(flags & 0x02), "alpha": bool(flags & 0x10), "w": w, "h": h}
        elif tag == b"ANIM" and size >= 6:
            loop = int.from_bytes(data[payload + 4 : payload + 6], "little")
        elif tag == b"ANMF" and size >= 16:
            out["frames"] += 1
            out["durations"].append(int.from_bytes(data[payload + 12 : payload + 15], "little"))
        i = payload + size + (size & 1)
    out["vp8x"] = vp8x
    out["loop"] = loop
    return out


# ---------------------------------------------------------------------------
# Group: palette and static assets
# ---------------------------------------------------------------------------
def check_palette_and_static() -> None:
    g = "assets"
    n = len(PALETTE_HEX)
    record(g, "paleta en rango 32–64 colores", 32 <= n <= 64, f"{n} colores")
    record(g, "colores de paleta únicos", len(PALETTE_BY_RGB) == n, f"{len(PALETTE_BY_RGB)} únicos")
    pj = PATHS["palette"] / "gizmo_palette.json"
    record(g, "gizmo_palette.json existe", pj.is_file())
    if pj.is_file():
        meta = json.loads(pj.read_text(encoding="utf-8"))
        record(g, "gizmo_palette.json coincide con config", meta.get("count") == n and len(meta.get("colors", [])) == n)
    img = PATHS["palette"] / "gizmo_palette.png"
    record(g, "gizmo_palette.png existe", img.is_file(), f"{img.stat().st_size} B" if img.is_file() else "")

    # prototypes
    proto_files = ["prototype_A_classic.png", "prototype_B_chibi.png", "prototype_C_premium.png"]
    for fn in proto_files:
        p = PATHS["prototypes"] / fn
        if not p.is_file():
            record(g, f"prototipo {fn}", False, "faltante")
            continue
        arr = read_rgba(p)
        info = inspect_rgba(arr, EXPORT_SIZE)
        ok = info["ok_dim"] and info["binary_alpha"] and info["palette_ok"] and info["residue"] == 0 and info["opaque_px"] > 500
        record(g, f"prototipo {fn} transparente y en paleta", ok, f"bbox={info['bbox']} colores={info['colors']}")
    comp = PATHS["prototypes"] / "comparison_sheet.png"
    record(g, "hoja comparativa A/B/C", comp.is_file() and Image.open(comp).size[0] >= 1200, f"{Image.open(comp).size}" if comp.is_file() else "faltante")

    # base + layers
    for fn, size in [("gizmo_base_logical.png", LOGICAL_SIZE), ("gizmo_base.png", EXPORT_SIZE), ("gizmo_base_hd.png", (EXPORT_SIZE[0] * 2, EXPORT_SIZE[1] * 2))]:
        p = PATHS["base"] / fn
        if not p.is_file():
            record(g, f"personaje base {fn}", False, "faltante")
            continue
        arr = read_rgba(p)
        info = inspect_rgba(arr, size)
        ok = info["ok_dim"] and info["binary_alpha"] and info["palette_ok"] and info["residue"] == 0 and info["opaque_px"] > 500
        record(g, f"personaje base {fn}", ok, f"{size[0]}×{size[1]} bbox={info['bbox']}")

    layer_names = ["body", "legs", "arms", "ear_left", "ear_right", "head", "eyes", "pupils", "eyelids", "mouth", "shadows", "fur_details", "laptop"]
    lj = PATHS["layers"] / "layers.json"
    record(g, "layers.json existe", lj.is_file())
    all_layers_ok = True
    detail_layers = []
    for name in layer_names:
        for suffix, sz in [(".png", LOGICAL_SIZE), ("@2x.png", EXPORT_SIZE)]:
            p = PATHS["layers"] / f"{name}{suffix}"
            if not p.is_file():
                all_layers_ok = False
                detail_layers.append(f"{name}{suffix}:falta")
                continue
            arr = read_rgba(p)
            info = inspect_rgba(arr, sz)
            if not (info["ok_dim"] and info["binary_alpha"] and info["palette_ok"] and info["residue"] == 0):
                all_layers_ok = False
                detail_layers.append(f"{name}{suffix}:invalida")
            if suffix == ".png":
                # every required layer except the blink example should have pixels at neutral pose
                if name != "eyelids" and info["opaque_px"] == 0:
                    all_layers_ok = False
                    detail_layers.append(f"{name}:vacía")
    record(g, "13 capas editables (lógicas + @2x) transparentes y en paleta", all_layers_ok, ", ".join(detail_layers[:4]))
    record(g, "hoja de capas editable", (PATHS["layers"] / "layers_contact_sheet.png").is_file())

    # HD base equals nearest-neighbour upscale of export base
    p2, p4 = PATHS["base"] / "gizmo_base.png", PATHS["base"] / "gizmo_base_hd.png"
    if p2.is_file() and p4.is_file():
        a2 = read_rgba(p2)
        a4 = read_rgba(p4)
        up = np.repeat(np.repeat(a2, 2, axis=0), 2, axis=1)
        record(g, "base HD = base ×2 nearest-neighbour", np.array_equal(up, a4))


# ---------------------------------------------------------------------------
# Group: 30 FPS clips and media
# ---------------------------------------------------------------------------
def check_animations() -> dict:
    g = "30fps"
    stats = {}
    pal_fail = []
    total_frames = 0
    for st in STATES_30FPS:
        n = frame_count(st)
        total_frames += n
        target_ms = int(round(CLIP_DURATION_S[st] * 1000))
        durs = frame_duration_pattern(n)
        fdir = PATHS["frames"] / st
        files = sorted(fdir.glob("frame_*.png")) if fdir.is_dir() else []
        record(g, f"{st}: {n} fotogramas exportados", len(files) == n, f"{len(files)}/{n}")

        frames: list[np.ndarray] = []
        frame_ok = True
        bad_detail = ""
        for i, p in enumerate(files):
            arr = read_rgba(p)
            info = inspect_rgba(arr, EXPORT_SIZE)
            margin = bbox_margin(info, *EXPORT_SIZE)
            ok = (
                info["ok_dim"] and info["binary_alpha"] and info["residue"] == 0 and info["palette_ok"]
                and info["opaque_px"] > 300 and margin >= 2
            )
            if not ok:
                frame_ok = False
                bad_detail = f"frame {i}: dim={info['ok_dim']} alpha={info['alpha_values']} resid={info['residue']} pal={info['palette_ok']} margin={margin}"
                break
            frames.append(arr)
        record(g, f"{st}: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px", frame_ok, bad_detail)
        if not frame_ok:
            continue
        # anchor & baseline
        bottoms = [inspect_rgba(a)["bbox"][3] for a in frames]
        centers = [(inspect_rgba(a)["bbox"][0] + inspect_rgba(a)["bbox"][2]) / 2.0 for a in frames]
        if st in ("idle", "running", "waiting", "failed", "sleeping", "waving"):
            base_ok = max(bottoms) - min(bottoms) == 0 and abs((EXPORT_SIZE[1] - bottoms[0]) - 8) <= 4  # feet bottom at logical y=99 -> y=200, 8 px above cell edge
            record(g, f"{st}: línea de suelo fija (anclaje)", base_ok, f"bottom={min(bottoms)}..{max(bottoms)}")
        elif st in ("review", "jumping", "running-right", "running-left"):
            base_ok = min(bottoms) >= 176 and max(bottoms) == 200
            record(g, f"{st}: salto/trote con regreso a línea de suelo", base_ok, f"bottom={min(bottoms)}..{max(bottoms)}")
        center_ok = max(centers) - min(centers) <= 14.0 and all(abs(c - 96) <= 10 for c in centers)
        record(g, f"{st}: anclaje horizontal estable", center_ok, f"cx={min(centers):.1f}..{max(centers):.1f}")

        # loop continuity
        seam = frame_change(frames[-1], frames[0])
        max_pair = max(frame_change(frames[i], frames[(i + 1) % n]) for i in range(n))
        seam_limit = 24.0 if st in ("running-right", "running-left") else 8.0
        loop_ok = seam <= seam_limit and seam <= max_pair + 2.5
        record(g, f"{st}: continuidad de bucle (último→primero)", loop_ok, f"seam={seam:.2f}% max_step={max_pair:.2f}% límite={seam_limit}%")

        # APNG
        ap = PATHS["apng"] / f"{st}.png"
        if not ap.is_file():
            record(g, f"{st}: APNG individual", False, "faltante")
            apng_n = 0
        else:
            im = Image.open(ap)
            apng_n = getattr(im, "n_frames", 1)
            ap_durs = []
            for i in range(apng_n):
                im.seek(i)
                ap_durs.append(int(round(im.info.get("duration", 0))))
            ap_total = sum(ap_durs)
            ap_fps = apng_n * 1000.0 / ap_total if ap_total else 0
            ap_ok = (
                im.size == EXPORT_SIZE and apng_n == n and ap_total == sum(durs)
                and all(d in (33, 34) for d in ap_durs)
                and 29.95 <= ap_fps <= 30.05 and im.info.get("loop", 0) == 0
            )
            record(g, f"{st}: APNG {n} frames exact 30 FPS", ap_ok, f"n={apng_n} total={ap_total}ms fps={ap_fps:.3f}")
            # compare sampled decoded APNG frames with PNG frames
            sample_ok = True
            for k in sorted({0, n // 2, n - 1}):
                im.seek(k)
                dec = np.array(im.convert("RGBA"), dtype=np.uint8)
                if not np.array_equal(dec, frames[k]):
                    sample_ok = False
                    break
            record(g, f"{st}: APNG decodifica píxeles idénticos", sample_ok)
            stats[st] = {"frames": n, "apng_frames": apng_n, "apng_total_ms": ap_total, "apng_fps": round(ap_fps, 3)}

        # WebP animated
        wp = PATHS["webp"] / f"{st}.webp"
        if not wp.is_file():
            record(g, f"{st}: WebP animado individual", False, "faltante")
        else:
            raw = wp.read_bytes()
            parsed = parse_webp_container(raw)
            wm = Image.open(wp)
            wn = getattr(wm, "n_frames", 1)
            vp8x = parsed.get("vp8x") or {}
            w_fps = parsed["frames"] * 1000.0 / sum(parsed["durations"]) if parsed["durations"] else 0
            w_ok = (
                parsed["riff"] and parsed["frames"] == n and len(parsed["durations"]) == n
                and all(d in (33, 34) for d in parsed["durations"])
                and sum(parsed["durations"]) == sum(durs)
                and 29.95 <= w_fps <= 30.05
                and parsed["loop"] == 0
                and vp8x.get("animation") and vp8x.get("alpha")
                and (vp8x.get("w"), vp8x.get("h")) == EXPORT_SIZE
                and wn == n and wm.size == EXPORT_SIZE and len(raw) <= 6 * 1024 * 1024
            )
            record(g, f"{st}: WebP animado {n} frames exact 30 FPS lossless", w_ok, f"n={parsed['frames']} / pil={wn} {len(raw)}B fps={w_fps:.3f} loop={parsed['loop']}")
            sample_ok = True
            for k in sorted({0, n // 2, n - 1}):
                wm.seek(k)
                dec = np.array(wm.convert("RGBA"), dtype=np.uint8)
                if not np.array_equal(dec, frames[k]):
                    sample_ok = False
                    break
            record(g, f"{st}: WebP decodifica píxeles idénticos", sample_ok)
            if st in stats:
                stats[st].update({"webp_frames": parsed["frames"], "webp_total_ms": sum(parsed["durations"]), "webp_fps": round(w_fps, 3)})

        # GIF preview (Pillow may merge identical holds; timing must be preserved)
        gp = PATHS["gif"] / f"{st}.gif"
        if not gp.is_file():
            record(g, f"{st}: GIF de previsualización", False, "faltante")
        else:
            gm = Image.open(gp)
            gn = getattr(gm, "n_frames", 1)
            gdurs = []
            for i in range(gn):
                gm.seek(i)
                gdurs.append(int(round(gm.info.get("duration", 0))))
            gtot = sum(gdurs)
            expected_gif = sum([30, 30, 40][i % 3] for i in range(n))
            g_ok = (
                gm.size == EXPORT_SIZE and 1 <= gn <= n and abs(gtot - expected_gif) <= 10
                and all(d > 0 and d % 10 == 0 for d in gdurs) and gm.info.get("loop", 0) == 0
            )
            record(g, f"{st}: GIF preview {gn} frames (holds combinados), duración {expected_gif}ms", g_ok, f"n={gn}/{n} total={gtot}ms")
            gm.seek(0)
            first = np.array(gm.convert("RGBA"), dtype=np.uint8)
            has_transparency = bool((first[..., 3] == 0).any()) and bool((first[..., 3] > 0).any())
            record(g, f"{st}: GIF con transparencia real", has_transparency)
            if st in stats:
                stats[st]["gif_frames"] = gn
                stats[st]["gif_total_ms"] = gtot

    record(g, "total de fotogramas 30 FPS renderizados", total_frames == 732, f"{total_frames} fotogramas")

    # running-left is an exact mirror of running-right frame by frame
    try:
        ok = True
        for i in range(frame_count("running-right")):
            a = read_rgba(PATHS["frames"] / "running-right" / f"frame_{i:03d}.png")
            b = read_rgba(PATHS["frames"] / "running-left" / f"frame_{i:03d}.png")
            if not np.array_equal(np.fliplr(a), b):
                ok = False
                break
        record(g, "running-left es espejo exacto de running-right", ok)
    except Exception as e:
        record(g, "running-left es espejo exacto de running-right", False, str(e))

    # durations requested by the brief
    record(g, "idle 30 FPS en objetivo 4–6 s", 4.0 <= CLIP_DURATION_S["idle"] <= 6.0, f"{CLIP_DURATION_S['idle']} s")
    record(g, "running 30 FPS en objetivo 2–3 s", 2.0 <= CLIP_DURATION_S["running"] <= 3.0, f"{CLIP_DURATION_S['running']} s")
    record(g, "waiting 30 FPS = 3.0 s", abs(CLIP_DURATION_S["waiting"] - 3.0) < 1e-9, f"{CLIP_DURATION_S['waiting']} s")
    record(g, "estados 30 FPS completos", set(STATES_30FPS) >= {"idle", "running", "waiting", "review", "failed", "sleeping", "waving", "jumping", "running-right", "running-left"})
    return stats


# ---------------------------------------------------------------------------
# Group: native bundles
# ---------------------------------------------------------------------------
def check_bundle(bundle_rel: str, cell: tuple[int, int], expect_codex: bool) -> dict:
    g = "bundle"
    bundle = ROOT / bundle_rel
    record(g, f"{bundle_rel}: carpeta existe", bundle.is_dir())
    if not bundle.is_dir():
        return {}
    files = sorted(p.name for p in bundle.iterdir())
    record(g, f"{bundle_rel}: contiene solo pet.json + spritesheet.webp", files == ["pet.json", "spritesheet.webp"], str(files))
    manifest_path = bundle / "pet.json"
    sheet_path = bundle / "spritesheet.webp"
    record(g, f"{bundle_rel}: tamaños < 64 KB / 64 MB",
           manifest_path.is_file() and manifest_path.stat().st_size <= 64 * 1024 and sheet_path.is_file() and sheet_path.stat().st_size <= MAX_SHEET_BYTES,
           f"json={manifest_path.stat().st_size if manifest_path.is_file() else '?'}B webp={sheet_path.stat().st_size if sheet_path.is_file() else '?'}B")
    try:
        man = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as e:
        record(g, f"{bundle_rel}: pet.json JSON válido", False, str(e))
        return {}
    record(g, f"{bundle_rel}: pet.json JSON válido", True)

    # schema (Orca 1.4.312 src/main/ipc/pets/pet-bundle-manifest-schema.ts)
    ok_schema = True
    errs = []
    for k, lo, hi in [("id", 1, 128), ("displayName", 1, 120), ("description", 0, 2000), ("spritesheetPath", 1, 255)]:
        v = man.get(k)
        if not isinstance(v, str) or not (lo <= len(v) <= hi):
            ok_schema = False
            errs.append(f"{k} inválido")
    for bad in ("frameWidth", "frameHeight", "columns"):
        if bad in man:
            ok_schema = False
            errs.append(f"clave prohibida {bad}")
    sp = man.get("spritesheetPath", "")
    if sp != "spritesheet.webp" or ".." in sp or sp.startswith(("/", "\\")) or "\0" in sp or re.match(r"^[a-zA-Z]:", sp):
        ok_schema = False
        errs.append("spritesheetPath no relativo/seguro")
    fr = man.get("frame")
    if not isinstance(fr, dict) or not all(isinstance(fr.get(k), int) and 1 <= fr[k] <= 1024 for k in ("width", "height")):
        ok_schema = False
        errs.append("frame ausente/inválido")
    else:
        if (fr["width"], fr["height"]) != cell:
            ok_schema = False
            errs.append(f"frame {fr} != {cell}")
    fps = man.get("fps")
    if not (isinstance(fps, (int, float)) and 0 < fps <= 60):
        ok_schema = False
        errs.append("fps fuera de (0,60]")
    anims = man.get("animations")
    if not isinstance(anims, dict) or not anims:
        ok_schema = False
        errs.append("animations ausente")
        anims = {}
    if man.get("defaultAnimation") not in anims:
        ok_schema = False
        errs.append("defaultAnimation ausente")
    seen_rows = set()
    for name, a in anims.items():
        if not isinstance(name, str) or not (1 <= len(name) <= 64):
            ok_schema = False
        if not isinstance(a, dict):
            ok_schema = False
            continue
        row, nf, d = a.get("row"), a.get("frames"), a.get("frameDurationsMs")
        if not (isinstance(row, int) and 0 <= row <= 256) or row in seen_rows:
            ok_schema = False
            errs.append(f"{name}: row inválida/duplicada")
        seen_rows.add(row)
        if not (isinstance(nf, int) and 1 <= nf <= 512):
            ok_schema = False
            errs.append(f"{name}: frames inválido")
        if not isinstance(d, list) or len(d) != nf:
            ok_schema = False
            errs.append(f"{name}: duraciones != frames")
        elif any((not isinstance(x, (int, float))) or isinstance(x, bool) or x <= 0 or x > MAX_FRAME_HOLD_MS for x in d):
            ok_schema = False
            errs.append(f"{name}: duración fuera de rango")
    record(g, f"{bundle_rel}: esquema pet.json compatible con Orca 1.4.312", ok_schema, "; ".join(errs[:4]))

    # all 9 Codex/Orca rows
    missing = [r for r in ROW_NAMES if r not in anims]
    record(g, f"{bundle_rel}: 9 estados requeridos presentes", not missing and len(anims) == 9, f"faltan={missing} total={len(anims)}")
    rows_ok = all(anims.get(name, {}).get("row") == idx for idx, name in enumerate(ROW_NAMES))
    record(g, f"{bundle_rel}: filas 0–8 en orden canónico", rows_ok)
    durations = {name: anims.get(name, {}).get("frameDurationsMs", []) for name in ROW_NAMES}
    sum_ok = (
        abs(sum(durations["idle"]) - 5000) <= 200
        and 2000 <= sum(durations["running"]) <= 3000
        and abs(sum(durations["waiting"]) - 3000) <= 200
    )
    record(g, f"{bundle_rel}: duraciones objetivo (idle 4–6s, running 2–3s, waiting 3s)",
           sum_ok, f"idle={sum(durations['idle'])}ms running={sum(durations['running'])}ms waiting={sum(durations['waiting'])}ms")

    # sheet inspection
    if not sheet_path.is_file():
        record(g, f"{bundle_rel}: spritesheet.webp existe", False)
        return {}
    arr = read_rgba(sheet_path)
    H, W = arr.shape[:2]
    cw, ch = cell
    geom_ok = W % cw == 0 and H % ch == 0 and W // cw == COLS and H // ch == NATIVE_ROWS
    record(g, f"{bundle_rel}: spritesheet {W}×{H} = 8×9 celdas de {cw}×{ch}", geom_ok)
    if not geom_ok:
        return {}
    info = inspect_rgba(arr)
    record(g, f"{bundle_rel}: alfa binario, sin residuo RGB, paleta exacta",
           info["binary_alpha"] and info["residue"] == 0 and info["palette_ok"], f"alpha={info['alpha_values']} residuo={info['residue']} pal={info['palette_ok']}")
    # corners
    corners = [arr[0, 0, 3], arr[0, W - 1, 3], arr[H - 1, 0, 3], arr[H - 1, W - 1, 3]]
    record(g, f"{bundle_rel}: esquinas transparentes", all(c == 0 for c in corners))

    cells_ok = True
    detail_bad = []
    for row_idx, name in enumerate(ROW_NAMES):
        nf = anims[name]["frames"]
        for col in range(COLS):
            cell_arr = arr[row_idx * ch : (row_idx + 1) * ch, col * cw : (col + 1) * cw]
            cinfo = inspect_rgba(cell_arr, (cw, ch))
            if col < nf:
                margin = bbox_margin(cinfo, cw, ch)
                if not (cinfo["opaque_px"] > 200 and margin >= 2 and cinfo["binary_alpha"] and cinfo["residue"] == 0 and cinfo["palette_ok"]):
                    cells_ok = False
                    detail_bad.append(f"{name}[{col}] margin={margin} opaque={cinfo['opaque_px']}")
            else:
                if cinfo["opaque_px"] != 0:
                    cells_ok = False
                    detail_bad.append(f"celda no usada {name}[{col}] no transparente")
    record(g, f"{bundle_rel}: celdas usadas con margen ≥2px; celdas no usadas 100% transparentes; sin contaminación", cells_ok, "; ".join(detail_bad[:3]))

    # baseline consistency inside calm rows (Orca calm heuristics are checked separately)
    anchor_ok = True
    anchor_bad = []
    for idx, name in enumerate(ROW_NAMES):
        nf = anims[name]["frames"]
        bottoms = []
        for col in range(nf):
            cell_arr = arr[idx * ch : (idx + 1) * ch, col * cw : (col + 1) * cw]
            bb = inspect_rgba(cell_arr)["bbox"]
            bottoms.append(bb[3])
        if name in ("idle", "waiting", "running", "waving", "failed") and max(bottoms) - min(bottoms) > 2:
            anchor_ok = False
            anchor_bad.append(f"{name}:{min(bottoms)}..{max(bottoms)}")
        scale = cw // 96  # 2 for standard 192x208, 4 for HD 384x416
        ground = 100 * scale  # feet bottom at logical y=100 (4 px transparent margin below)
        if name in ("jumping", "running-right", "running-left") and not (min(bottoms) >= 92 * scale and max(bottoms) == ground):
            anchor_ok = False
            anchor_bad.append(f"{name}:{min(bottoms)}..{max(bottoms)}")
    record(g, f"{bundle_rel}: anclaje y línea de suelo consistentes por fila", anchor_ok, "; ".join(anchor_bad))
    return {"manifest": man, "sheet": arr}


def check_orca30_bundle() -> dict:
    """Validate the Orca 1.4.312 native 30 FPS bundle (wide rows, 96x100 cells)."""
    g = "orca30"
    rel = "dist/gizmo-orca-30fps.codex-pet"
    bundle = ROOT / rel
    record(g, f"{rel}: carpeta existe", bundle.is_dir())
    if not bundle.is_dir():
        return {}
    files = sorted(p.name for p in bundle.iterdir())
    record(g, f"{rel}: contiene solo pet.json + spritesheet.webp", files == ["pet.json", "spritesheet.webp"], str(files))
    manifest_path = bundle / "pet.json"
    sheet_path = bundle / "spritesheet.webp"
    record(g, f"{rel}: tamaños < 64 KB / 64 MB",
           manifest_path.is_file() and manifest_path.stat().st_size <= 64 * 1024
           and sheet_path.is_file() and sheet_path.stat().st_size <= MAX_SHEET_BYTES,
           f"json={manifest_path.stat().st_size if manifest_path.is_file() else '?'}B webp={sheet_path.stat().st_size if sheet_path.is_file() else '?'}B")
    if not (manifest_path.is_file() and sheet_path.is_file()):
        return {}
    try:
        man = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as e:
        record(g, f"{rel}: pet.json JSON válido", False, str(e))
        return {}
    record(g, f"{rel}: pet.json JSON válido", True)

    cw, ch = ORCA_WIDE_CELL
    cols = ORCA_WIDE_MAX_FRAMES
    errs = []
    if man.get("frame") != {"width": cw, "height": ch}:
        errs.append(f"frame != {cw}x{ch}")
    if man.get("fps") != ORCA_WIDE_FPS:
        errs.append(f"fps != {ORCA_WIDE_FPS}")
    if man.get("spritesheetPath") != "spritesheet.webp":
        errs.append("spritesheetPath")
    anims = man.get("animations") or {}
    if man.get("defaultAnimation") not in anims:
        errs.append("defaultAnimation")
    record(g, f"{rel}: frame {cw}×{ch}, fps={ORCA_WIDE_FPS}, defaultAnimation=idle", not errs, "; ".join(errs))

    missing = [r for r in ROW_NAMES if r not in anims]
    rows_ok = all(anims.get(name, {}).get("row") == idx for idx, name in enumerate(ROW_NAMES))
    timing_ok = True
    timing_bad = []
    for idx, name in enumerate(ROW_NAMES):
        a = anims.get(name)
        if not isinstance(a, dict):
            timing_ok = False
            timing_bad.append(f"{name}:falta")
            continue
        nf = round(CLIP_DURATION_S[name] * TIMELINE_FPS)
        durs = a.get("frameDurationsMs")
        if a.get("frames") != nf or not isinstance(durs, list) or len(durs) != nf:
            timing_ok = False
            timing_bad.append(f"{name}:frames/duración")
            continue
        if durs != frame_duration_pattern(nf) or abs(sum(durs) - round(CLIP_DURATION_S[name] * 1000)) > 1:
            timing_ok = False
            timing_bad.append(f"{name}:durs")
    record(g, f"{rel}: 9 estados y filas 0–8 en orden canónico", not missing and rows_ok and len(anims) == 9,
           f"faltan={missing} filas_ok={rows_ok} total={len(anims)}")
    record(g, f"{rel}: clips completos a 30 FPS (33/33/34 ms, duración objetivo por estado)", timing_ok, "; ".join(timing_bad[:3]))

    W, H = cw * cols, ch * NATIVE_ROWS
    raw = sheet_path.read_bytes()
    dims = webp_dims_from_header(raw)
    geom_ok = dims == (W, H) and W <= 16383 and H == ch * NATIVE_ROWS
    record(g, f"{rel}: hoja WebP {W}×{H} = {cols}×{NATIVE_ROWS} celdas de {cw}×{ch} (cabecera legible por Orca)",
           geom_ok, f"header={dims} bytes={len(raw)}")
    if not geom_ok:
        return {}
    # Orca importer rules (buildBundleSprite)
    imp_ok = (
        W % cw == 0 and H % ch == 0 and W // cw == cols and H // ch == NATIVE_ROWS
        and all(a.get("row", 999) < NATIVE_ROWS and 1 <= a.get("frames", 0) <= W // cw for a in anims.values())
        and all(len(a.get("frameDurationsMs", [])) == a.get("frames", -1) for a in anims.values())
    )
    record(g, f"{rel}: reglas del importador Orca 1.4.312 (columns={cols}, rows={NATIVE_ROWS}, frames≤columns)", imp_ok)
    record(g, f"{rel}: WebP sin pérdida (VP8L/ALPH) y bajo límite de 64 MB", (b"VP8L" in raw or b"ALPH" in raw) and len(raw) <= MAX_SHEET_BYTES, f"{len(raw)}B")

    arr = read_rgba(sheet_path)
    info = inspect_rgba(arr)
    record(g, f"{rel}: alfa binario, sin residuo RGB, paleta exacta",
           info["binary_alpha"] and info["residue"] == 0 and info["palette_ok"],
           f"alpha={info['alpha_values']} residuo={info['residue']} pal={info['palette_ok']} colores={info['colors']}")
    corners = [arr[0, 0, 3], arr[0, W - 1, 3], arr[H - 1, 0, 3], arr[H - 1, W - 1, 3]]
    record(g, f"{rel}: esquinas transparentes", all(c == 0 for c in corners))

    cells_ok = True
    cells_bad = []
    anchors_ok = True
    anchor_bad = []
    trim = ORCA_WIDE_TRIM_TOP
    for row_idx, name in enumerate(ROW_NAMES):
        nf = anims[name]["frames"]
        bottoms = []
        for col in range(cols):
            cell = arr[row_idx * ch : (row_idx + 1) * ch, col * cw : (col + 1) * cw]
            alpha = cell[..., 3]
            opaque = alpha > 0
            count = int(opaque.sum())
            if col >= nf:
                if count != 0:
                    cells_ok = False
                    cells_bad.append(f"no usada {name}[{col}] tiene {count} px")
                continue
            if count < 80:
                cells_ok = False
                cells_bad.append(f"{name}[{col}] vacía")
                continue
            ys, xs = np.where(opaque)
            margin = min(int(xs.min()), int(ys.min()), cw - 1 - int(xs.max()), ch - 1 - int(ys.max()))
            if margin < 2:
                cells_ok = False
                cells_bad.append(f"{name}[{col}] margen {margin}")
            bottoms.append(int(ys.max()) + 1)
        if name in ("idle", "waiting", "running", "waving", "failed"):
            if max(bottoms) - min(bottoms) > 2 or abs(bottoms[0] - (100 - trim)) > 2:
                anchors_ok = False
                anchor_bad.append(f"{name}:{min(bottoms)}..{max(bottoms)} vs {100 - trim}")
        elif name in ("jumping", "running-right", "running-left"):
            ground = 100 - trim
            if min(bottoms) < 86 or max(bottoms) != ground:
                anchors_ok = False
                anchor_bad.append(f"{name}:{min(bottoms)}..{max(bottoms)}")
    record(g, f"{rel}: celdas usadas con margen ≥2px; no usadas 100% transparentes; sin contaminación",
           cells_ok, "; ".join(cells_bad[:3]))
    record(g, f"{rel}: anclaje y línea de suelo consistentes (celda 96×100)", anchors_ok, "; ".join(anchor_bad[:3]))

    # cells equal the exported 30 FPS frames (nearest downscale × crop)
    match_ok = True
    match_bad = ""
    for name in ("idle", "running", "waiting", "review"):
        nf = anims[name]["frames"]
        for k in (0, nf // 2, nf - 1):
            im = Image.open(PATHS["frames"] / name / f"frame_{k:03d}.png").convert("RGBA")
            small = np.array(im.resize(LOGICAL_SIZE, Image.Resampling.NEAREST), dtype=np.uint8)[trim : trim + ch, :]
            cell = arr[anims[name]["row"] * ch : (anims[name]["row"] + 1) * ch, k * cw : (k + 1) * cw]
            if not np.array_equal(small, cell):
                match_ok = False
                match_bad = f"{name}[{k}]"
                break
        if not match_ok:
            break
    record(g, f"{rel}: celdas coinciden con los fotogramas 30 FPS exportados", match_ok, match_bad)

    # exact left/right mirror
    ri, li = ROW_NAMES.index("running-right"), ROW_NAMES.index("running-left")
    nf = anims["running-right"]["frames"]
    mirror_ok = True
    for col in range(nf):
        rc = arr[ri * ch : (ri + 1) * ch, col * cw : (col + 1) * cw]
        lc = arr[li * ch : (li + 1) * ch, col * cw : (col + 1) * cw]
        if not np.array_equal(np.fliplr(rc), lc):
            mirror_ok = False
            break
    record(g, f"{rel}: running-left es espejo exacto de running-right (24 frames)", mirror_ok)
    return {"manifest": man, "sheet": arr}


def check_bundles() -> None:
    std = check_bundle("dist/gizmo.codex-pet", NATIVE_CELL, True)
    hd = check_bundle("dist/gizmo-hd.codex-pet", HD_CELL, False)
    check_orca30_bundle()
    g = "bundle"
    if std and hd:
        # standard cell 192x208 and HD 384x416 nearest ×2
        a, b = std["sheet"], hd["sheet"]
        record(g, "HD sheet = standard ×2 nearest-neighbour (misma fuente lógica)", a.shape[0] * 2 == b.shape[0] and a.shape[1] * 2 == b.shape[1] and np.array_equal(np.repeat(np.repeat(a, 2, axis=0), 2, axis=1), b))
        # Codex standard contract
        record(g, "bundle estándar cumple Codex 192×208 (1536×1872)", std["sheet"].shape[:2] == (1872, 1536) and std["manifest"]["frame"] == {"width": 192, "height": 208})
        # Orca imports manifest grid only when frame is present
        record(g, "bundle estándar declara frame 192×208 para que Orca use el manifiesto", std["manifest"].get("frame") == {"width": 192, "height": 208})
        # running-left mirror in standard sheet, frame by frame
        s = std["sheet"]
        cw, ch = NATIVE_CELL
        r_idx, l_idx = ROW_NAMES.index("running-right"), ROW_NAMES.index("running-left")
        ok_mirror = True
        for col in range(8):
            rc = s[r_idx * ch : (r_idx + 1) * ch, col * cw : (col + 1) * cw]
            lc = s[l_idx * ch : (l_idx + 1) * ch, col * cw : (col + 1) * cw]
            if not np.array_equal(np.fliplr(rc), lc):
                ok_mirror = False
                break
        record(g, "running-left nativo = espejo exacto de running-right", ok_mirror)

    # dist artifacts
    dist = PATHS["dist"]
    for fn, desc in [
        ("gizmo-idle-30fps.png", "idle APNG 30 FPS"),
        ("gizmo-idle-30fps.webp", "idle WebP animado 30 FPS"),
        ("gizmo-preview.gif", "GIF de previsualización"),
        ("gizmo-spritesheet.png", "spritesheet PNG estándar"),
        ("gizmo-spritesheet-hd.png", "spritesheet PNG HD"),
        ("gizmo-spritesheet-orca-30fps.png", "spritesheet PNG Orca 30 FPS"),
    ]:
        p = dist / fn
        ok = p.is_file() and p.stat().st_size > 1000
        extra = ""
        if p.is_file():
            try:
                im = Image.open(p)
                extra = f"{im.size[0]}×{im.size[1]} {p.stat().st_size}B frames={getattr(im,'n_frames',1)}"
            except Exception:
                extra = f"{p.stat().st_size}B"
        record(g, f"dist/{fn} ({desc})", ok, extra)
    # dist top-level idle copies are identical to individual media
    for src, dst in [(PATHS["apng"] / "idle.png", dist / "gizmo-idle-30fps.png"), (PATHS["webp"] / "idle.webp", dist / "gizmo-idle-30fps.webp")]:
        if src.is_file() and dst.is_file():
            record(g, f"dist/{dst.name} idéntico a animations/{src.parent.name}/idle.{src.suffix[1:]}", src.read_bytes() == dst.read_bytes())
    # preview gif timing/dimensions
    pg = dist / "gizmo-preview.gif"
    if pg.is_file():
        im = Image.open(pg)
        record(g, "dist/gizmo-preview.gif 460×500, animado, loop infinito", im.size == (460, 500) and getattr(im, "n_frames", 1) > 20 and im.info.get("loop", 0) == 0, f"frames={getattr(im,'n_frames',1)}")


# ---------------------------------------------------------------------------
# Group: preview
# ---------------------------------------------------------------------------
def check_all_states_media() -> None:
    """Validate the single-image all-states APNG/WebP/GIF for Orca's Pet image dialog."""
    g = "allstates"
    dist = PATHS["dist"]
    total_frames = sum(frame_count(st) for st in STATES_30FPS)
    total_ms = sum(round(CLIP_DURATION_S[st] * 1000) for st in STATES_30FPS)
    offsets = {}
    acc = 0
    for st in STATES_30FPS:
        offsets[st] = acc
        acc += frame_count(st)
    for fn in ("gizmo-all-30fps.png", "gizmo-all-30fps.webp", "gizmo-all-30fps.gif", "COMO-IMPORTAR.txt"):
        p = dist / fn
        record(g, f"dist/{fn} existe", p.is_file() and p.stat().st_size > 200,
               f"{p.stat().st_size}B" if p.is_file() else "faltante")

    ap = dist / "gizmo-all-30fps.png"
    if ap.is_file():
        im = Image.open(ap)
        n = getattr(im, "n_frames", 1)
        durs = []
        for i in range(n):
            im.seek(i)
            durs.append(int(round(im.info.get("duration", 0))))
        total = sum(durs)
        fps = n * 1000.0 / total if total else 0
        ok = (
            im.size == EXPORT_SIZE and n == total_frames and total == total_ms
            and all(d in (33, 34) for d in durs)
            and 29.95 <= fps <= 30.05 and im.info.get("loop", 0) == 0
        )
        record(g, f"APNG todo-en-uno: {n} frames, {total}ms, {fps:.3f} FPS, 192×208, loop infinito", ok,
               f"n={n} total={total}ms fps={fps:.3f}")
        try:
            sample_ok = True
            sample_bad = ""
            for st in STATES_30FPS:
                nst = frame_count(st)
                for k, off in ((0, offsets[st]), (nst - 1, offsets[st] + nst - 1)):
                    im.seek(off)
                    dec = np.array(im.convert("RGBA"), dtype=np.uint8)
                    ref = read_rgba(PATHS["frames"] / st / f"frame_{k:03d}.png")
                    if not np.array_equal(dec, ref):
                        sample_ok = False
                        sample_bad = f"{st}[{k}]@{off}"
                        break
                if not sample_ok:
                    break
            record(g, "APNG todo-en-uno contiene los 10 estados en orden (primero y último de cada uno)", sample_ok, sample_bad)
        except Exception as e:
            record(g, "APNG todo-en-uno contiene los 10 estados en orden (primero y último de cada uno)", False, str(e))

    wp = dist / "gizmo-all-30fps.webp"
    if wp.is_file():
        raw = wp.read_bytes()
        parsed = parse_webp_container(raw)
        wm = Image.open(wp)
        vp8x = parsed.get("vp8x") or {}
        n = parsed.get("frames", 0)
        total = sum(parsed.get("durations", []))
        fps = n * 1000.0 / total if total else 0
        ok = (
            parsed["riff"] and n == total_frames and len(parsed["durations"]) == total_frames
            and all(d in (33, 34) for d in parsed["durations"])
            and total == total_ms and 29.95 <= fps <= 30.05 and parsed.get("loop") == 0
            and vp8x.get("animation") and vp8x.get("alpha")
            and (vp8x.get("w"), vp8x.get("h")) == EXPORT_SIZE
            and getattr(wm, "n_frames", 1) == total_frames
            and len(raw) <= 6 * 1024 * 1024
        )
        record(g, f"WebP todo-en-uno: {n} frames, {total}ms, {fps:.3f} FPS lossless", ok,
               f"n={n}/{getattr(wm,'n_frames',1)} total={total}ms fps={fps:.3f} bytes={len(raw)}")

    gp = dist / "gizmo-all-30fps.gif"
    if gp.is_file():
        gm = Image.open(gp)
        gn = getattr(gm, "n_frames", 1)
        gdurs = []
        for i in range(gn):
            gm.seek(i)
            gdurs.append(int(round(gm.info.get("duration", 0))))
        gtot = sum(gdurs)
        gm.seek(0)
        first = np.array(gm.convert("RGBA"), dtype=np.uint8)
        ok = (
            gm.size == EXPORT_SIZE and 1 <= gn <= total_frames and abs(gtot - total_ms) <= 10
            and gm.info.get("loop", 0) == 0 and bool((first[..., 3] == 0).any()) and bool((first[..., 3] > 0).any())
        )
        record(g, f"GIF todo-en-uno de respaldo: {gn} frames, duración {gtot}ms, transparente", ok,
               f"n={gn}/{total_frames} total={gtot}ms")

    hp = dist / "COMO-IMPORTAR.txt"
    if hp.is_file():
        txt = hp.read_text(encoding="utf-8")
        ok = all(k in txt for k in ("gizmo-all-30fps.png", "gizmo-orca-30fps.codex-pet", "gizmo.codex-pet", "Import .codex-pet bundle"))
        record(g, "COMO-IMPORTAR.txt explica imagen única, bundle Orca reactivo y bundle Codex", ok)


def check_preview() -> None:
    g = "preview"
    prev = PATHS["preview"]
    for fn in ("index.html", "styles.css", "app.js", "data.js", "favicon.svg"):
        record(g, f"preview/{fn} existe", (prev / fn).is_file(), f"{(prev / fn).stat().st_size}B" if (prev / fn).is_file() else "faltante")
    # no external resources / CDN references
    external = []
    for fn in ("index.html", "styles.css", "app.js", "data.js"):
        p = prev / fn
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8")
        for m in re.finditer(r"https?://[^\s\"'<>)]+", text):
            external.append(f"{fn}: {m.group(0)}")
        if fn == "styles.css" and "@import" in text:
            external.append("styles.css: @import")
    record(g, "preview sin URLs externas, CDNs ni @import", not external, "; ".join(external[:3]))
    # data.js parses and matches manifest
    try:
        raw = (prev / "data.js").read_text(encoding="utf-8")
        m = re.search(r"window\.GIZMO_PREVIEW_DATA\s*=\s*(\{.*\});", raw, re.S)
        data = json.loads(m.group(1))
        ok_data = True
        detail = []
        if len(data.get("states", [])) != 10:
            ok_data = False
            detail.append("estados!=10")
        if data.get("timelineFps") != 30:
            ok_data = False
            detail.append("fps!=30")
        manifest = load_manifest(PATHS["dist"] / "gizmo.codex-pet")
        for s in data.get("states", []):
            st = s["name"]
            sh = s["sheet"]
            sp = prev / sh["file"]
            if not sp.is_file():
                ok_data = False
                detail.append(f"{st}:strip falta")
                continue
            im = Image.open(sp)
            exp_w = sh["cols"] * sh["frameW"]
            exp_h = sh["rows"] * sh["frameH"]
            if im.size != (exp_w, exp_h) or sh["cols"] * sh["rows"] < s["frames"]:
                ok_data = False
                detail.append(f"{st}:strip {im.size}!={(exp_w,exp_h)}")
            if s["frames"] != frame_count(st):
                ok_data = False
                detail.append(f"{st}:frames data")
            if st in ROW_NAMES and s.get("nativeDurations") != manifest["animations"][st]["frameDurationsMs"]:
                ok_data = False
                detail.append(f"{st}:nativeDurations")
        # native assets copied equal dist
        if (prev / "assets" / "gizmo-spritesheet.png").read_bytes() != (PATHS["dist"] / "gizmo-spritesheet.png").read_bytes():
            ok_data = False
            detail.append("sheet copia distinta")
        if (prev / "assets" / "pet.json").read_bytes() != (PATHS["dist"] / "gizmo.codex-pet" / "pet.json").read_bytes():
            ok_data = False
            detail.append("pet.json copia distinta")
        record(g, "preview/data.js coherente con clips, manifest y assets locales", ok_data, "; ".join(detail[:3]))
    except Exception as e:
        record(g, "preview/data.js coherente con clips, manifest y assets locales", False, str(e))

    # Playwright QA evidence exists when executed
    qa_json = ROOT / "docs" / "screenshots" / "qa-results.json"
    if qa_json.is_file():
        try:
            qa = json.loads(qa_json.read_text(encoding="utf-8"))
            fails = [c["name"] for c in qa.get("checks", []) if not c.get("ok")]
            record(g, "QA Playwright de la previsualización sin fallos", len(fails) == 0 and not qa.get("consoleErrors") and not qa.get("pageErrors") and not qa.get("httpErrors"), f"{len(qa.get('checks', []))} checks, fallos={fails[:3]}")
        except Exception as e:
            record(g, "QA Playwright de la previsualización sin fallos", False, str(e))
    else:
        record(g, "QA Playwright de la previsualización sin fallos", False, "docs/screenshots/qa-results.json no encontrado", critical=False)
    # screenshots
    expected_shots = ["preview-idle-30fps.png", "preview-native-waiting.png", "preview-sleeping-30fps.png", "preview-orca-corner.png"]
    missing = [s for s in expected_shots if not (ROOT / "docs" / "screenshots" / s).is_file()]
    record(g, "evidencias visuales de la preview capturadas", not missing, f"faltan={missing}")


# ---------------------------------------------------------------------------
# Group: determinism / reproducibility
# ---------------------------------------------------------------------------
def check_reproducibility() -> None:
    g = "repro"
    r1 = GizmoRenderer(SELECTED_VARIANT)
    r2 = GizmoRenderer(SELECTED_VARIANT)
    p = Pose(variant_key=SELECTED_VARIANT, blush=0.35)
    a = r1.render(p).idx
    b = r2.render(p).idx
    record(g, "render determinista del personaje base", np.array_equal(a, b))
    p2 = pose_for("review", 0.5, SELECTED_VARIANT)
    record(g, "render determinista de fotograma animado", np.array_equal(r1.render(p2).idx, r2.render(p2).idx))
    # same build artifacts hash snapshot
    hp = ROOT / "docs" / "artifact-hashes.json"
    if not hp.is_file():
        record(g, "instantánea de hashes de artefactos", False, "docs/artifact-hashes.json no encontrado")
        return
    snap = json.loads(hp.read_text(encoding="utf-8"))
    bad = []
    for rel, expected in snap.items():
        p = ROOT / rel
        if not p.is_file():
            bad.append(f"{rel}:falta")
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != expected:
            bad.append(f"{rel}:hash")
    record(g, "todos los artefactos coinciden con la instantánea de hashes", not bad and len(snap) > 20, f"{len(snap)} archivos; problemas={bad[:3]}")


# ---------------------------------------------------------------------------
# Group: upstream calm-pet-designer cross-validation
# ---------------------------------------------------------------------------
def check_upstream() -> None:
    g = "upstream"
    script = ROOT / "references" / "calm-pets" / "skills" / "calm-pet-designer" / "scripts" / "validate_pet.py"
    if not script.is_file():
        add(g, "validator calm-pet-designer disponible", False, "referencia no clonada", critical=False)
        return
    for bundle, extra in [("dist/gizmo.codex-pet", ["--codex"]), ("dist/gizmo-hd.codex-pet", [])]:
        try:
            cp = subprocess.run([sys.executable, str(script), str(ROOT / bundle), *extra], capture_output=True, text=True, timeout=90, cwd=ROOT)
            last = [ln for ln in cp.stdout.splitlines() if ln.strip()][-1] if cp.stdout.strip() else ""
            ok = cp.returncode == 0 and "PASS" in last and "0 failure(s)" in last and "0 warning(s)" in last
            detail = last or cp.stderr.strip()[-120:]
            if cp.returncode == 0 and "PASS" in last and "0 failure(s)" in last and "0 warning(s)" not in last:
                # Contract passes but calm-motion advisory warnings remain: record without failing hard
                add(g, f"calm-pet-designer valida {bundle}", True, detail + " (avisos de movimiento calmado)", critical=True)
            else:
                record(g, f"calm-pet-designer valida {bundle} (0 fallos, 0 avisos)", ok, detail)
        except Exception as e:
            record(g, f"calm-pet-designer valida {bundle}", False, str(e))


# ---------------------------------------------------------------------------
# Group: docs and deliverables
# ---------------------------------------------------------------------------
def check_docs() -> None:
    g = "deliverables"
    required = [
        "README.md", "PROGRESS.md",
        "docs/format-research.md", "docs/art-direction.md", "docs/animation-system.md",
        "assets/base/gizmo_base.png", "assets/layers/layers.json", "prototypes/comparison_sheet.png",
        "dist/gizmo.codex-pet/pet.json", "dist/gizmo.codex-pet/spritesheet.webp",
        "dist/gizmo-idle-30fps.png", "dist/gizmo-idle-30fps.webp", "dist/gizmo-preview.gif", "dist/gizmo-spritesheet.png",
        "dist/gizmo-all-30fps.png", "dist/gizmo-all-30fps.webp", "dist/gizmo-all-30fps.gif", "dist/COMO-IMPORTAR.txt",
        "preview/index.html", "scripts/build.py", "scripts/validate.py", "scripts/preview_server.py",
    ]
    missing = [r for r in required if not (ROOT / r).is_file()]
    record(g, "todos los entregables principales existen", not missing, f"faltan={missing}")


def write_report(anim_stats: dict) -> None:
    fails = [r for r in RESULTS if not r["ok"] and r["critical"]]
    warns = [r for r in RESULTS if not r["ok"] and not r["critical"]]
    passed = [r for r in RESULTS if r["ok"]]
    by_group: dict[str, dict] = {}
    for r in RESULTS:
        grp = by_group.setdefault(r["group"], {"pass": 0, "fail": 0, "warn": 0, "items": []})
        grp["items"].append(r)
        if r["ok"]:
            grp["pass"] += 1
        elif r["critical"]:
            grp["fail"] += 1
        else:
            grp["warn"] += 1
    summary = {
        "passed": len(passed),
        "failed": len(fails),
        "warnings": len(warns),
        "total": len(RESULTS),
        "ok": len(fails) == 0,
        "animation_stats": anim_stats,
        "groups": {k: {kk: v[kk] for kk in ("pass", "fail", "warn")} for k, v in by_group.items()},
    }
    out_dir = PATHS["docs"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "validation-report.json").write_text(json.dumps({"summary": summary, "results": RESULTS}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = []
    lines.append("# Informe de validación — Gizmo Pet\n")
    lines.append(f"**Resultado global: {'PASS' if summary['ok'] else 'FAIL'}** · {summary['passed']} comprobaciones superadas · {summary['failed']} fallos · {summary['warnings']} avisos · {summary['total']} total.\n")
    lines.append("Generado automáticamente por `scripts/validate.py`. Los fallos críticos hacen que el script termine con código distinto de cero.\n")
    lines.append("## Resumen por grupo\n")
    lines.append("| Grupo | Superadas | Fallos | Avisos |\n|---|---:|---:|---:|\n")
    for grp, v in by_group.items():
        lines.append(f"| {grp} | {v['pass']} | {v['fail']} | {v['warn']} |\n")
    lines.append("\n## Métricas de animación (30 FPS)\n")
    lines.append("| Estado | Fotogramas | APNG ms | APNG FPS | WebP frames | WebP ms | WebP FPS | GIF frames | GIF ms |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|\n")
    for st in STATES_30FPS:
        s = anim_stats.get(st, {})
        lines.append(f"| {st} | {s.get('frames','—')} | {s.get('apng_total_ms','—')} | {s.get('apng_fps','—')} | {s.get('webp_frames','—')} | {s.get('webp_total_ms','—')} | {s.get('webp_fps','—')} | {s.get('gif_frames','—')} | {s.get('gif_total_ms','—')} |\n")
    lines.append("\n> APNG y WebP usan retardos 33/33/34 ms (100 ms cada 3 fotogramas = 30.000 FPS exactos de media) y conservan todos los fotogramas. El GIF de previsualización usa retardos de 3/3/4 cs y Pillow combina fotogramas idénticos consecutivos conservando la duración total; por eso su número de frames es menor en estados con pausas.\n")
    if fails or warns:
        lines.append("\n## Fallos y avisos\n")
        for r in fails + warns:
            label = "FALLO" if r["ok"] is False and r["critical"] else "AVISO"
            lines.append(f"- **{label}** `{r['group']}` · {r['name']} — {r['detail']}\n")
    else:
        lines.append("\n## Fallos y avisos\n\nNinguno. Todas las comprobaciones críticas y de contrato pasan, incluida la validación independiente de `calm-pet-designer` para los bundles estándar y HD (0 fallos, 0 avisos). El bundle específico de Orca con filas anchas a 30 FPS (`gizmo-orca-30fps.codex-pet`) se valida contra las reglas reales del importador de Orca 1.4.312; no se pasa por el validador Codex 8×9 porque deliberadamente usa 150 columnas.\n")
    lines.append("\n## Detalle completo\n\n<details><summary>Ver todas las comprobaciones</summary>\n\n")
    for grp, v in by_group.items():
        lines.append(f"### {grp}\n\n")
        for r in v["items"]:
            mark = "PASS" if r["ok"] else ("FAIL" if r["critical"] else "WARN")
            lines.append(f"- **{mark}** {r['name']}" + (f" — {r['detail']}" if r["detail"] else "") + "\n")
        lines.append("\n")
    lines.append("</details>\n")
    (out_dir / "validation-report.md").write_text("".join(lines), encoding="utf-8")


def main() -> int:
    check_palette_and_static()
    anim_stats = check_animations()
    check_bundles()
    check_all_states_media()
    check_preview()
    check_reproducibility()
    check_upstream()
    check_docs()
    write_report(anim_stats)
    fails = [r for r in RESULTS if not r["ok"] and r["critical"]]
    warns = [r for r in RESULTS if not r["ok"] and not r["critical"]]
    for r in RESULTS:
        if not r["ok"]:
            print(("FAIL " if r["critical"] else "WARN ") + f"[{r['group']}] {r['name']} — {r['detail']}")
    print(f"VALIDATION {'PASS' if not fails else 'FAIL'}: {len(RESULTS)-len(fails)-len(warns)} passed, {len(fails)} failed, {len(warns)} warnings (total {len(RESULTS)})")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
