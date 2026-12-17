#!/usr/bin/env python3
"""Build docs/state-contact-sheet.png from the exported 30 FPS frames."""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from PIL import Image, ImageDraw, ImageFont

from gizmo.animation import frame_count  # noqa: E402
from gizmo.config import CLIP_DURATION_S, STATES_30FPS  # noqa: E402

SAMPLES = {
    "idle": 0,
    "running": 20,
    "waiting": 52,
    "review": 17,
    "failed": 33,
    "sleeping": 45,
    "waving": 4,
    "jumping": 13,
    "running-right": 6,
    "running-left": 6,
}


def font(size: int):
    for name in ("consola.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def main() -> None:
    cols = 5
    rows = math.ceil(len(STATES_30FPS) / cols)
    cw, ch = 236, 304
    W, H = cols * cw + 32, rows * ch + 92
    img = Image.new("RGB", (W, H), (15, 20, 28))
    d = ImageDraw.Draw(img)
    d.text((24, 18), "GIZMO · 10 ESTADOS ANIMADOS · FOTOGRAMAS REALES 192×208", font=font(24), fill=(247, 232, 203))
    d.text((24, 52), "Exportación 30 FPS (APNG / WebP) · 732 fotogramas · 96×104 lógicas ×2 nearest · fondo transparente", font=font(13), fill=(163, 177, 192))
    for i, st in enumerate(STATES_30FPS):
        x = 16 + (i % cols) * cw
        y = 84 + (i // cols) * ch
        d.rounded_rectangle((x, y, x + cw - 10, y + ch - 12), radius=14, fill=(23, 30, 41), outline=(46, 60, 78))
        n = frame_count(st)
        idx = SAMPLES.get(st, 0) % n
        frame_path = ROOT / "animations" / "frames" / st / f"frame_{idx:03d}.png"
        fr = Image.open(frame_path).convert("RGBA")
        # subtle checker behind the transparent frame
        bx, by = x + 17, y + 12
        for yy in range(0, 208, 13):
            for xx in range(0, 192, 13):
                c = (29, 39, 54) if ((xx // 13 + yy // 13) % 2 == 0) else (25, 34, 48)
                d.rectangle((bx + xx, by + yy, bx + xx + 12, by + yy + 12), fill=c)
        img.paste(fr, (bx, by), fr)
        d.text((x + 12, y + 230), st, font=font(15), fill=(240, 211, 160))
        d.text((x + 12, y + 252), f"{n} fotogramas · {CLIP_DURATION_S[st]:.1f} s", font=font(11), fill=(154, 170, 186))
        d.text((x + 12, y + 270), f"muestra: frame {idx:03d} · 192×208 RGBA", font=font(10), fill=(112, 130, 149))
    out = ROOT / "docs" / "state-contact-sheet.png"
    img.save(out, "PNG")
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
