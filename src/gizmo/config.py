"""Central configuration for Gizmo: palette, geometry, timing, poses and export.

Everything a designer may want to tune lives here. The renderer, animation
clips, exporters, validators and preview all read these values.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# ---------------------------------------------------------------------------
# Canvas / export contract
# ---------------------------------------------------------------------------
LOGICAL_SIZE = (96, 104)          # authoring resolution (pixels)
EXPORT_SCALE = 2                  # nearest-neighbour scale -> 192 x 208
EXPORT_SIZE = (LOGICAL_SIZE[0] * EXPORT_SCALE, LOGICAL_SIZE[1] * EXPORT_SCALE)
HD_SCALE = 4                      # Orca HD bundle cells -> 384 x 416
HD_SIZE = (LOGICAL_SIZE[0] * HD_SCALE, LOGICAL_SIZE[1] * HD_SCALE)

TIMELINE_FPS = 30
FRAME_MS = 1000.0 / TIMELINE_FPS  # 33.333... ms
COLS = 8
NATIVE_ROWS = 9
NATIVE_CELL = EXPORT_SIZE         # 192 x 208 (Codex standard + Orca)
HD_CELL = HD_SIZE                 # 384 x 416 (Orca HD)
# Orca 1.4.312 derives columns/rows from sheet dimensions and supports wide rows.
# Native 30 FPS bundle: 150 columns x 9 rows, 96x104 logical cells (same art as
# the 30 FPS clips, so every frame keeps safe transparent margins).
ORCA_WIDE_TRIM_TOP = 0
ORCA_WIDE_CELL = (LOGICAL_SIZE[0], LOGICAL_SIZE[1] - ORCA_WIDE_TRIM_TOP)
ORCA_WIDE_FPS = TIMELINE_FPS
NATIVE_FPS = 8                    # Codex default; Orca uses frameDurationsMs
MAX_NATIVE_FPS = 60
MAX_FRAME_HOLD_MS = 60_000
MAX_SHEET_BYTES = 64 * 1024 * 1024

# Native row order required by Codex and documented for Orca.
ROW_NAMES = [
    "idle",
    "running-right",
    "running-left",
    "waving",
    "jumping",
    "failed",
    "waiting",
    "running",
    "review",
]

# Orca 1.4.312's PetOverlay can actually select these animation names.
ORCA_SELECTABLE = {
    "idle",
    "running",
    "waiting",
    "review",
    "jumping",
    "running-right",
    "running-left",
}
# Rows accepted in the 8x9 bundle but never selected by Orca 1.4.312 (Codex may use them).
ORCA_UNUSED_ROWS = {"waving", "failed"}

# States exported as smooth 30 FPS animated media (APNG + WebP + frames + GIF).
STATES_30FPS = [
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

# Loop duration in seconds. Every clip is quantised to a whole number of
# 30 FPS frames: round(duration * 30).
CLIP_DURATION_S = {
    "idle": 5.0,        # 150 frames, 4-6 s target
    "running": 2.4,     # 72 frames, 2-3 s target (typing at laptop)
    "waiting": 3.0,     # 90 frames, 3 s target
    "review": 2.0,      # 60 frames, celebration jump + return
    "failed": 2.4,      # 72 frames, slump + gradual recovery
    "sleeping": 6.0,    # 180 frames, slow breathing
    "waving": 1.2,      # 36 frames, two wave cycles
    "jumping": 0.8,     # 24 frames, hover jump
    "running-right": 0.8,  # 24 frames, drag scurry
    "running-left": 0.8,   # 24 frames, mirrored scurry
}

ORCA_WIDE_MAX_FRAMES = max(round(CLIP_DURATION_S[n] * TIMELINE_FPS) for n in ROW_NAMES)

# Native manifest timings (ms per frame). At most 8 frames per row.
# These are key poses sampled from the 30 FPS clips, NOT a claim of 30 FPS.
NATIVE_ROW_FRAMES = {
    "idle": {
        # calm hold -> glance right -> breathe -> blink -> settle -> glance left -> blink -> long hold
        "times_s": [0.00, 0.70, 1.10, 1.30, 1.70, 2.75, 3.12, 3.80],
        "durations_ms": [700, 260, 200, 140, 650, 280, 130, 2640],
    },
    "running-right": {
        "times_s": [0.00, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70],
        "durations_ms": [100] * 8,
    },
    "running-left": {
        "times_s": [0.00, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70],
        "durations_ms": [100] * 8,
    },
    "waving": {
        # four classic wave phases (two cycles compressed into a holdable loop)
        "times_s": [0.00, 0.15, 0.30, 0.45],
        "durations_ms": [190, 190, 190, 330],
    },
    "jumping": {
        "times_s": [0.00, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70],
        "durations_ms": [100, 100, 100, 100, 100, 100, 100, 100],
    },
    "failed": {
        "times_s": [0.00, 0.35, 0.70, 1.05, 1.40, 1.75, 2.05, 2.30],
        "durations_ms": [350, 350, 350, 350, 350, 300, 250, 100],
    },
    "waiting": {
        "times_s": [0.00, 0.80, 0.95, 1.75, 2.38, 2.55],
        "durations_ms": [800, 150, 800, 630, 170, 450],
    },
    "running": {
        # offset by 75 ms so the 300 ms holds catch alternating taps and both blinks
        "times_s": [0.075, 0.375, 0.675, 0.975, 1.275, 1.575, 1.875, 2.175],
        "durations_ms": [300, 300, 300, 300, 300, 300, 300, 300],
    },
    "review": {
        # native row holds the joyful arms-up pose; the 30 FPS clip adds the full jump
        "times_s": [0.00, 0.30, 0.60, 0.90, 1.20, 1.65],
        "durations_ms": [300, 300, 300, 300, 450, 350],
    },
}

# ---------------------------------------------------------------------------
# Palette (51 colours; sRGB hex). Every opaque pixel comes from this table.
# Modelled on the classic Gizmo pixel art references: chocolate fur, peach/tan
# ears, cream belly and muzzle, glossy warm-brown eyes and coral nose.
# ---------------------------------------------------------------------------
PALETTE_HEX = {
    # selective outline
    "outline": "#140b0a",
    # chocolate / chestnut fur
    "brown_0": "#2a1612",
    "brown_1": "#3b1f18",
    "brown_2": "#4d2c25",
    "brown_3": "#633a2f",
    "brown_4": "#7d4a36",
    "brown_5": "#965a3e",
    "brown_6": "#b06e49",
    "brown_7": "#c98a5b",
    # white / cream fluff
    "cream_0": "#6b5948",
    "cream_1": "#947d67",
    "cream_2": "#b9a38c",
    "cream_3": "#d6c3ad",
    "cream_4": "#eadcc9",
    "cream_5": "#f8f0e3",
    "white": "#ffffff",
    # peach / tan ears, hands, feet
    "tan_0": "#6f4632",
    "tan_1": "#966240",
    "tan_2": "#bd8355",
    "tan_3": "#d9a06f",
    "tan_4": "#edc091",
    "tan_5": "#f7d6b1",
    # rosy inner ears, blush, toes
    "pink_0": "#7d3d3a",
    "pink_1": "#a95751",
    "pink_2": "#d07a70",
    "pink_3": "#ea9c8f",
    "pink_4": "#f8c8bb",
    # glossy dark-brown eyes
    "iris_0": "#1c0d09",
    "iris_1": "#32160e",
    "iris_2": "#4a2112",
    "iris_3": "#662f18",
    "iris_4": "#864220",
    "iris_5": "#a85b2b",
    "iris_6": "#c77b3f",
    # pupils
    "pupil_0": "#080505",
    "pupil_1": "#18100e",
    # nose / mouth
    "mouth_0": "#3f1716",
    "nose": "#c9695f",
    "nose_hi": "#f3a89b",
    "tongue": "#e2837e",
    # laptop / terminal prop
    "tech_0": "#11171f",
    "tech_1": "#1d2630",
    "tech_2": "#2b3844",
    "tech_3": "#3e5161",
    "tech_4": "#587282",
    "tech_5": "#7c99a8",
    "screen_0": "#0b2427",
    "screen_1": "#153d41",
    "glow_1": "#3a978f",
    "glow_2": "#76d2ba",
    "glow_3": "#c0f9e4",
}

PALETTE_ORDER = list(PALETTE_HEX.keys())
PALETTE_RGB = {
    k: tuple(int(v[i : i + 2], 16) for i in (1, 3, 5)) for k, v in PALETTE_HEX.items()
}
PALETTE_INDEX = {k: i for i, k in enumerate(PALETTE_ORDER)}
PALETTE_BY_RGB = {rgb: i for i, rgb in enumerate(PALETTE_RGB.values())}
assert len(PALETTE_BY_RGB) == len(PALETTE_RGB) == len(PALETTE_HEX), "palette has duplicate colours"
assert 32 <= len(PALETTE_HEX) <= 64, "palette must stay in the 32-64 colour budget"

RAMPS = {
    "brown": [f"brown_{i}" for i in range(8)],
    "cream": [f"cream_{i}" for i in range(6)] + ["white"],
    "tan": [f"tan_{i}" for i in range(6)],
    "pink": [f"pink_{i}" for i in range(5)],
    "iris": [f"iris_{i}" for i in range(7)],
    "tech": [f"tech_{i}" for i in range(6)],
    "glow": ["screen_0", "screen_1", "glow_1", "glow_2", "glow_3"],
}


def ramp_index(field_value: float, ramp_len: int) -> int:
    """Map a 0..1 field to a ramp index, clamped."""
    if field_value <= 0.0:
        return 0
    if field_value >= 1.0:
        return ramp_len - 1
    return min(ramp_len - 1, int(field_value * ramp_len))


# ---------------------------------------------------------------------------
# Art-direction variants (prototypes A, B, C)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Variant:
    key: str
    name: str
    subtitle: str
    head_rx: float
    head_ry: float
    eye_rx: float
    eye_ry: float
    eye_sep: float
    body_rx: float
    body_ry: float
    ear_len: float
    ear_width: float
    ear_raise: float
    muzzle_rx: float
    muzzle_ry: float
    detail: str  # "classic", "chibi", "premium"


VARIANTS = {
    "A": Variant(
        key="A",
        name="Gizmo clásico",
        subtitle="Proporciones fieles al Mogwai de las referencias",
        head_rx=21.0,
        head_ry=15.2,
        eye_rx=5.9,
        eye_ry=6.2,
        eye_sep=18.6,
        body_rx=14.4,
        body_ry=14.8,
        ear_len=1.00,
        ear_width=1.04,
        ear_raise=0.8,
        muzzle_rx=7.8,
        muzzle_ry=5.3,
        detail="classic",
    ),
    "B": Variant(
        key="B",
        name="Gizmo chibi",
        subtitle="Cabeza y ojos más grandes, máxima ternura",
        head_rx=22.8,
        head_ry=16.8,
        eye_rx=6.8,
        eye_ry=7.3,
        eye_sep=19.8,
        body_rx=13.8,
        body_ry=14.4,
        ear_len=1.02,
        ear_width=1.09,
        ear_raise=1.6,
        muzzle_rx=8.0,
        muzzle_ry=5.3,
        detail="chibi",
    ),
    "C": Variant(
        key="C",
        name="Gizmo premium pixel art",
        subtitle="Orejas enormes, pelaje chocolate y expresión tierna 16-bit",
        head_rx=21.8,
        head_ry=15.8,
        eye_rx=6.35,
        eye_ry=6.85,
        eye_sep=19.2,
        body_rx=15.0,
        body_ry=15.2,
        ear_len=1.04,
        ear_width=1.07,
        ear_raise=1.8,
        muzzle_rx=8.3,
        muzzle_ry=5.7,
        detail="premium",
    ),
}

SELECTED_VARIANT = "C"

# ---------------------------------------------------------------------------
# Anchor / geometry constants at logical 96 x 104
# ---------------------------------------------------------------------------
CENTER_X = 48.0
BASELINE_Y = 99.0          # bottom of feet (outline may reach 100)
HEAD_CY = 47.0
HEAD_NECK_PIVOT = (48.0, 62.0)
EAR_ANCHOR_L = (35.0, 37.0)
EAR_ANCHOR_R = (61.0, 37.0)
EAR_TIP_BASE_L = (11.0, 14.0)
EAR_TIP_BASE_R = (85.0, 14.0)
SHOULDER_L = (34.2, 68.6)
SHOULDER_R = (61.8, 68.6)

# Game-feel / animation amplitudes centralised for designers.
AMPLITUDES = {
    "breath_body_px": 0.9,
    "breath_chest_px": 1.0,
    "idle_head_dx": 1.0,
    "idle_head_dy": 0.8,
    "idle_head_tilt_deg": 1.8,
    "waiting_tilt_deg": 4.0,
    "ear_idle_deg": 4.0,
    "ear_perk_deg": 13.0,
    "ear_droop_deg": 20.0,
    "jump_height_px": 4.6,
    "review_jump_px": 4.4,
    "blink_duration_s": 0.14,
    "blink_duration_fast_s": 0.10,
    "gaze_px": 2.0,
}

# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
PATHS = {
    "base": ROOT / "assets" / "base",
    "layers": ROOT / "assets" / "layers",
    "palette": ROOT / "assets" / "palette",
    "prototypes": ROOT / "prototypes",
    "frames": ROOT / "animations" / "frames",
    "apng": ROOT / "animations" / "apng",
    "webp": ROOT / "animations" / "webp",
    "gif": ROOT / "animations" / "gif",
    "preview": ROOT / "preview",
    "dist": ROOT / "dist",
    "docs": ROOT / "docs",
    "tests": ROOT / "tests",
}

DESCRIPTION = (
    "Gizmo, el adorable Mogwai de orejas enormes color durazno, pelaje marrón "
    "chocolate, mejillas y vientre crema esponjosos y grandes ojos marrón oscuro "
    "brillantes, en pixel art retro de 16 bits con animaciones expresivas."
)
