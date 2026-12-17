"""Keyframe + procedural motion system for Gizmo at a 30 FPS internal timeline.

Each clip is a pure function ``pose_for(state, t)``. The renderer turns the
returned Pose into a 96x104 indexed frame; exporters sample the same function
for the 30 FPS animated media and for the key poses placed in the native
8x9 Orca/Codex spritesheet.
"""
from __future__ import annotations

import math

import numpy as np

from .config import (
    AMPLITUDES,
    CENTER_X,
    CLIP_DURATION_S,
    FRAME_MS,
    NATIVE_ROW_FRAMES,
    STATES_30FPS,
    TIMELINE_FPS,
)
from .renderer import GizmoRenderer, Pose
from .raster import Canvas

TAU = math.tau


# ---------------------------------------------------------------------------
# Easing / curve helpers
# ---------------------------------------------------------------------------
def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def smoothstep(x: float) -> float:
    x = clamp01(x)
    return x * x * (3.0 - 2.0 * x)


def smootherstep(x: float) -> float:
    x = clamp01(x)
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def ease_in_quad(x: float) -> float:
    x = clamp01(x)
    return x * x


def ease_out_quad(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 2


def ease_in_cubic(x: float) -> float:
    x = clamp01(x)
    return x ** 3


def ease_out_cubic(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def bump(t: float, center: float, duration: float, power: float = 1.0) -> float:
    """Smooth 0 -> 1 -> 0 pulse centered at ``center`` lasting ``duration`` seconds."""
    if duration <= 0:
        return 0.0
    p = (t - (center - duration / 2.0)) / duration
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return math.sin(math.pi * p) ** power


def window(t: float, start: float, attack: float, hold: float, release: float) -> float:
    """Eased hold window: rises from 0 at ``start`` to 1, holds, falls back to 0."""
    if t <= start:
        return 0.0
    dt = t - start
    if dt < attack:
        return smoothstep(dt / max(attack, 1e-6))
    dt -= attack
    if dt <= hold:
        return 1.0
    dt -= hold
    if dt < release:
        return 1.0 - smoothstep(dt / max(release, 1e-6))
    return 0.0


def blink_closure(t: float, times: list[float], duration: float = 0.16) -> float:
    """0 = eyes open, 1 = fully closed; a short natural blink pulse."""
    m = 0.0
    for t0 in times:
        p = (t - t0) / duration
        if 0.0 <= p <= 1.0:
            m = max(m, math.sin(math.pi * p) ** 0.75)
    return m


def eye_open(t: float, times: list[float], duration: float = 0.16, base: float = 1.0) -> float:
    return max(0.0, base * (1.0 - 0.985 * blink_closure(t, times, duration)))


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp_pt(a: tuple[float, float], b: tuple[float, float], u: float) -> tuple[float, float]:
    return (lerp(a[0], b[0], u), lerp(a[1], b[1], u))


def _default_hands(breath: float = 0.0):
    dy = -0.3 * breath
    return {
        "hl": (27.7, 82.0 + dy),
        "hr": (68.3, 82.0 + dy),
        "el": (26.2, 75.0),
        "er": (69.8, 75.0),
    }


# ---------------------------------------------------------------------------
# Pose builders per state
# ---------------------------------------------------------------------------
def pose_idle(t: float, variant_key: str = "C") -> Pose:
    dur = CLIP_DURATION_S["idle"]
    # two soft breaths per 5 s loop
    breath = 0.5 - 0.5 * math.cos(TAU * t / 2.5)
    open_amt = eye_open(t, [1.22, 3.04], 0.16)
    # occasional glances right -> left -> tiny right check, always 0 at loop seam
    gaze_x = (
        1.85 * window(t, 0.55, 0.20, 0.38, 0.20)
        - 1.85 * window(t, 2.35, 0.24, 0.50, 0.25)
        + 0.80 * window(t, 3.72, 0.16, 0.20, 0.18)
    )
    gaze_y = -0.22 * abs(gaze_x) + 0.12 * breath
    head_tilt = 1.15 * math.sin(TAU * t / dur + 0.35) + 0.55 * window(t, 2.55, 0.30, 0.45, 0.30)
    head_dx = 0.30 * math.sin(TAU * t / dur)
    head_dy = -0.62 * breath
    flick = (
        4.2 * bump(t, 0.82, 0.22)
        - 2.2 * bump(t, 2.15, 0.22)
        + 3.2 * bump(t, 3.86, 0.20)
    )
    ear_l = 1.4 * math.sin(TAU * t / dur + 0.7) + flick
    ear_r = -1.1 * math.sin(TAU * t / dur + 0.2) + 0.75 * flick - 1.6 * bump(t, 2.62, 0.20)
    hands = _default_hands(breath)
    return Pose(
        variant_key=variant_key,
        breath=breath,
        head_dx=head_dx,
        head_dy=head_dy,
        head_tilt=head_tilt,
        ear_l_raise=ear_l,
        ear_r_raise=ear_r,
        eye_open_l=open_amt,
        eye_open_r=open_amt,
        gaze_x=gaze_x,
        gaze_y=gaze_y,
        brow_l=0.0,
        brow_r=0.0,
        expression="soft_smile",
        blush=0.35 + 0.08 * breath,
        hand_l=hands["hl"],
        hand_r=hands["hr"],
        elbow_l=hands["el"],
        elbow_r=hands["er"],
    )


def pose_running(t: float, variant_key: str = "C") -> Pose:
    """Working at a little computer: alternating typing, focus, blinks, ear flicks."""
    dur = CLIP_DURATION_S["running"]
    open_amt = eye_open(t, [0.53, 1.76], 0.15)
    tap_phase = TAU * t / 0.6
    tap_l = max(0.0, math.sin(tap_phase))
    tap_r = max(0.0, math.sin(tap_phase + math.pi))
    # hands rest on keyboard corners and alternate little taps
    hl = (34.8 + 0.45 * tap_l, 88.35 - 1.10 * tap_l)
    hr = (61.2 - 0.45 * tap_r, 88.35 - 1.10 * tap_r)
    el = (25.2, 81.2)
    er = (70.8, 81.2)
    ear_l = 2.4 + 2.4 * bump(t, 0.45, 0.22) - 1.4 * bump(t, 1.55, 0.20) + 1.2 * bump(t, 2.05, 0.20)
    ear_r = 3.0 - 2.0 * bump(t, 0.45, 0.22) + 3.0 * bump(t, 1.50, 0.22) - 1.2 * bump(t, 2.05, 0.20)
    head_dy = 0.35 * math.sin(TAU * t / 1.2)
    head_tilt = 0.80 * math.sin(TAU * t / 2.4)
    return Pose(
        variant_key=variant_key,
        breath=0.25 + 0.25 * math.sin(TAU * t / 1.2),
        head_tilt=head_tilt,
        head_dy=head_dy,
        ear_l_raise=ear_l,
        ear_r_raise=ear_r,
        eye_open_l=open_amt,
        eye_open_r=open_amt,
        gaze_x=1.15 * math.sin(TAU * t / 1.2),
        gaze_y=1.35,
        brow_l=0.50,
        brow_r=0.50,
        expression="focus",
        blush=0.22,
        hand_l=hl,
        hand_r=hr,
        elbow_l=el,
        elbow_r=er,
        hand_open_l=0.05,
        hand_open_r=0.05,
        arms_front=True,
        laptop=True,
        laptop_phase=2.0 * t / dur,
        dx=0.0,
        dy=0.0,
    )


def pose_waiting(t: float, variant_key: str = "C") -> Pose:
    """Head tilt, one perked ear, curious gaze and an expectant little mouth."""
    dur = CLIP_DURATION_S["waiting"]
    open_amt = eye_open(t, [0.725, 2.305], 0.15)
    tilt = AMPLITUDES["waiting_tilt_deg"] + 0.35 * math.sin(TAU * t / dur)
    gaze_x = (
        1.65 * window(t, 0.25, 0.25, 0.45, 0.25)
        - 1.65 * window(t, 1.45, 0.25, 0.40, 0.25)
        + 0.75 * window(t, 2.45, 0.15, 0.20, 0.15)
    )
    ear_l = -3.4 + 1.1 * math.sin(TAU * t / dur + 0.4)
    ear_r = AMPLITUDES["ear_perk_deg"] + 2.0 * math.sin(TAU * t / dur) + 2.4 * bump(t, 1.75, 0.22)
    hand_chest = (35.6, 74.7 + 0.7 * math.sin(TAU * t / 1.5))
    return Pose(
        variant_key=variant_key,
        breath=0.3 + 0.25 * math.sin(TAU * t / dur),
        head_dx=-1.0,
        head_dy=-0.4,
        head_tilt=tilt,
        ear_l_raise=ear_l,
        ear_r_raise=ear_r,
        ear_r_twist=0.12,
        eye_open_l=open_amt,
        eye_open_r=open_amt,
        gaze_x=gaze_x,
        gaze_y=-0.20,
        brow_l=-0.26,
        brow_r=0.34,
        expression="curious",
        blush=0.45,
        hand_l=hand_chest,
        elbow_l=(27.0, 77.0),
        hand_open_l=0.18,
        arms_front=False,
    )


def _review_raise_targets(u: float, wave: float = 0.0):
    base = _default_hands(0.0)
    hl_u = (20.5 + 0.8 * wave, 52.5 + 0.5 * math.cos(wave * TAU))
    hr_u = (75.5 + 0.8 * wave, 52.5 - 0.5 * math.cos(wave * TAU))
    el_u = (23.0, 63.5)
    er_u = (73.0, 63.5)
    hl = lerp_pt(base["hl"], hl_u, u)
    hr = lerp_pt(base["hr"], hr_u, u)
    el = lerp_pt(base["el"], el_u, u)
    er = lerp_pt(base["er"], er_u, u)
    return hl, hr, el, er


def pose_review(t: float, variant_key: str = "C") -> Pose:
    """Success: smile, little celebration jump, arms up, happy ears, natural return."""
    dur = CLIP_DURATION_S["review"]
    # one smooth jump arc between 0.24 s and 0.86 s
    if 0.24 <= t <= 0.86:
        p = (t - 0.24) / 0.62
        jump = math.sin(math.pi * p) ** 0.9
    else:
        jump = 0.0
    # anticipation and landing compression (zero at loop seam)
    crouch = bump(t, 0.16, 0.20) + 0.8 * bump(t, 0.93, 0.20)
    arms_env = window(t, 0.10, 0.20, 0.62, 0.28)
    au = smootherstep(arms_env)
    wave = math.sin(TAU * t / 1.0)
    hl, hr, el, er = _review_raise_targets(au, wave * au)
    open_amt = eye_open(t, [1.62], 0.15)
    expression = "happy_open" if arms_env > 0.35 else "soft_smile"
    ear_l = 4.0 * jump + 2.5 * arms_env + 1.4 * math.sin(TAU * t / 1.0) * arms_env - 2.0 * bump(t, 0.95, 0.18)
    ear_r = 4.0 * jump + 2.5 * arms_env - 1.4 * math.sin(TAU * t / 1.0) * arms_env - 2.0 * bump(t, 0.95, 0.18)
    return Pose(
        variant_key=variant_key,
        dx=0.0,
        dy=-AMPLITUDES["review_jump_px"] * jump,
        breath=0.5 - 0.5 * math.cos(TAU * t / dur),
        head_dy=0.85 * crouch - 0.55 * jump,
        head_tilt=1.0 * math.sin(TAU * t / dur) * arms_env,
        ear_l_raise=ear_l,
        ear_r_raise=ear_r,
        eye_open_l=open_amt,
        eye_open_r=open_amt,
        gaze_x=0.45 * wave * arms_env,
        gaze_y=-0.30 * jump,
        brow_l=0.0,
        brow_r=0.0,
        expression=expression,
        blush=0.35 + 0.42 * arms_env,
        hand_l=hl,
        hand_r=hr,
        elbow_l=el,
        elbow_r=er,
        hand_open_l=au,
        hand_open_r=au,
        arms_front=arms_env > 0.02,
    )


def pose_idle_native(i: int, variant_key: str = "C") -> Pose:
    """Calm native idle key poses (frame index 0..7).

    Body, head and breath are held constant so Orca's 4 px CSS bob is the only
    large movement; only gaze, blinks and small ear flicks vary.
    """
    specs = [
        (0.00, 0.00, 1.0, 0.0, 0.0, 0.38),   # neutral hold
        (1.55, -0.18, 1.0, 2.0, 0.0, 0.38),  # glance right + gentle left ear flick
        (1.55, -0.18, 1.0, 0.0, 0.0, 0.40),  # glance right, ears settled
        (1.55, -0.18, 0.0, 0.0, 0.0, 0.38),  # blink (closed)
        (0.00, 0.00, 1.0, 0.0, 0.0, 0.38),   # open, centered
        (-1.55, -0.16, 1.0, 0.0, 1.2, 0.40), # glance left + gentle right ear flick
        (-1.55, -0.16, 0.0, 0.0, 1.2, 0.38), # blink while glancing left (ears held)
        (0.00, 0.00, 1.0, 0.0, 0.0, 0.38),   # long calm settle / loop seam
    ]
    gx, gy, op, el, er, blush = specs[i % len(specs)]
    hands = _default_hands(0.25)
    return Pose(
        variant_key=variant_key,
        breath=0.25,
        head_dx=0.0,
        head_dy=0.0,
        head_tilt=0.0,
        ear_l_raise=el,
        ear_r_raise=er,
        eye_open_l=op,
        eye_open_r=op,
        gaze_x=gx,
        gaze_y=gy,
        expression="soft_smile",
        blush=blush,
        hand_l=hands["hl"],
        hand_r=hands["hr"],
        elbow_l=hands["el"],
        elbow_r=hands["er"],
    )


def pose_waiting_native(i: int, variant_key: str = "C") -> Pose:
    """Calm native waiting key poses: tilted head + one ear up held across frames."""
    specs = [
        # gaze_x, eye_open, extra perked-ear raise
        (0.70, 1.0, 0.0),   # expectant, slightly right
        (0.70, 0.0, 0.0),   # blink
        (1.60, 1.0, 0.0),   # look right
        (-1.60, 1.0, 1.2),  # look left + gentle ear twitch
        (0.20, 0.0, 0.6),   # blink while returning
        (0.00, 1.0, 0.0),   # settle toward loop seam
    ]
    gx, op, ear_extra = specs[i % len(specs)]
    return Pose(
        variant_key=variant_key,
        breath=0.35,
        head_dx=-1.0,
        head_dy=-0.4,
        head_tilt=AMPLITUDES["waiting_tilt_deg"],
        ear_l_raise=-3.4,
        ear_r_raise=AMPLITUDES["ear_perk_deg"] + ear_extra,
        ear_r_twist=0.12,
        eye_open_l=op,
        eye_open_r=op,
        gaze_x=gx,
        gaze_y=-0.20,
        brow_l=-0.26,
        brow_r=0.34,
        expression="curious",
        blush=0.45,
        hand_l=(35.6, 74.6),
        elbow_l=(27.0, 77.0),
        hand_open_l=0.18,
        arms_front=False,
    )


def pose_review_native(i: int, variant_key: str = "C") -> Pose:
    """Calm native review key poses: joyful arms-up hold without whole-body motion."""
    specs = [
        # extra ear raise, extra hand offset (px), eye_open
        (0.0, 0.0, 1.0),
        (0.9, 0.5, 1.0),
        (0.0, -0.5, 1.0),
        (0.0, 0.0, 1.0),
        (0.0, 0.0, 0.0),  # blink only (small delta from frame 3)
        (0.0, 0.0, 1.0),
    ]
    ear_extra, hand_dx, op = specs[i % len(specs)]
    hl, hr, el, er = _review_raise_targets(0.94, 0.0)
    hl = (hl[0] + hand_dx, hl[1])
    hr = (hr[0] - hand_dx, hr[1])
    return Pose(
        variant_key=variant_key,
        breath=0.4,
        head_dx=0.0,
        head_dy=0.0,
        head_tilt=0.0,
        ear_l_raise=5.0 + ear_extra,
        ear_r_raise=5.0 - ear_extra,
        eye_open_l=op,
        eye_open_r=op,
        gaze_x=0.0,
        gaze_y=0.0,
        expression="happy_open",
        blush=0.65,
        hand_l=hl,
        hand_r=hr,
        elbow_l=el,
        elbow_r=er,
        hand_open_l=1.0,
        hand_open_r=1.0,
        arms_front=True,
    )


def pose_failed(t: float, variant_key: str = "C") -> Pose:
    """Error: ears droop, sad eyes look down, arms wilt, then gradual recovery."""
    dur = CLIP_DURATION_S["failed"]
    d = window(t, 0.06, 0.34, 1.12, 0.82)  # 0 at seam, full droop for the hold
    base_hands = _default_hands(0.0)
    hl = lerp_pt(base_hands["hl"], (34.2, 86.0), smoothstep(d))
    hr = lerp_pt(base_hands["hr"], (61.8, 86.0), smoothstep(d))
    el = lerp_pt(base_hands["el"], (27.0, 79.0), smoothstep(d))
    er = lerp_pt(base_hands["er"], (69.0, 79.0), smoothstep(d))
    open_amt = max(0.08, (1.0 - 0.22 * d) * eye_open(t, [0.62], 0.26))
    # gentle limit to keep drooping ear tips inside the 96px canvas
    droop = 8.2 * d
    return Pose(
        variant_key=variant_key,
        breath=(0.5 - 0.5 * math.cos(TAU * t / dur)) * (1.0 - 0.55 * d),
        head_dx=-0.5 * d,
        head_dy=1.9 * d,
        head_tilt=-1.2 * d,
        ear_l_raise=-droop,
        ear_r_raise=-droop * 1.03,
        ear_l_twist=-0.42 * d,
        ear_r_twist=-0.42 * d,
        eye_open_l=open_amt,
        eye_open_r=open_amt,
        gaze_x=0.0,
        gaze_y=1.55 * d,
        brow_l=-0.82 * d,
        brow_r=-0.82 * d,
        expression="sad" if d > 0.28 else "soft_smile",
        blush=0.35 - 0.18 * d,
        hand_l=hl,
        hand_r=hr,
        elbow_l=el,
        elbow_r=er,
        hand_open_l=0.0,
        hand_open_r=0.0,
        arms_front=False,
    )


def pose_sleeping(t: float, variant_key: str = "C") -> Pose:
    """Sleep: eyes closed, slow belly breathing, tiny head bob, minimal motion."""
    dur = CLIP_DURATION_S["sleeping"]
    breath = 0.5 - 0.5 * math.cos(TAU * t / 3.0)  # two 3 s breaths per 6 s loop
    ear_l = -4.0 + 0.8 * breath + 2.2 * bump(t, 2.20, 0.24)
    ear_r = -4.5 + 0.8 * breath + 2.2 * bump(t, 4.80, 0.24)
    hand_y = 82.6 - 0.45 * breath
    return Pose(
        variant_key=variant_key,
        breath=breath,
        head_dx=0.0,
        head_dy=2.0 - 0.7 * breath,
        head_tilt=-2.1 + 0.30 * math.sin(TAU * t / dur),
        ear_l_raise=ear_l,
        ear_r_raise=ear_r,
        eye_open_l=0.0,
        eye_open_r=0.0,
        gaze_x=0.0,
        gaze_y=0.0,
        expression="sleeping",
        blush=0.28 + 0.06 * breath,
        hand_l=(39.2, hand_y),
        hand_r=(56.8, hand_y),
        elbow_l=(28.6, 80.5),
        elbow_r=(67.4, 80.5),
        hand_open_l=0.0,
        hand_open_r=0.0,
        arms_front=False,
        sleeping=True,
    )


def pose_waving(t: float, variant_key: str = "C") -> Pose:
    """Friendly wave: right paw waves twice per 1.2 s loop."""
    dur = CLIP_DURATION_S["waving"]
    w = TAU * t / 0.6
    wave = math.sin(w)
    open_amt = eye_open(t, [0.78], 0.12)
    hr = (72.0 + 5.0 * wave, 57.0 + 0.9 * math.cos(2.0 * w))
    er = (68.4, 68.8)
    return Pose(
        variant_key=variant_key,
        breath=0.3 + 0.25 * math.sin(TAU * t / dur),
        head_dx=0.30 * wave,
        head_dy=-0.2,
        head_tilt=1.0 * wave,
        ear_l_raise=3.0 + 1.5 * wave + 2.0 * bump(t, 0.45, 0.20),
        ear_r_raise=4.5 - 1.5 * wave + 2.0 * bump(t, 0.45, 0.20),
        eye_open_l=open_amt,
        eye_open_r=open_amt,
        gaze_x=0.9 + 0.35 * wave,
        gaze_y=-0.20,
        expression="soft_smile",
        blush=0.55,
        hand_r=hr,
        elbow_r=er,
        hand_open_r=1.0,
        arms_front=True,
    )


def pose_jumping(t: float, variant_key: str = "C") -> Pose:
    """Hover jump: crouch, lift, peak, landing, settle, with zero motion at seam."""
    dur = CLIP_DURATION_S["jumping"]
    if 0.10 <= t <= 0.62:
        p = (t - 0.10) / 0.52
        env = math.sin(math.pi * p) ** 0.9
    else:
        env = 0.0
    crouch = window(t, 0.0, 0.07, 0.02, 0.08) + window(t, 0.62, 0.06, 0.02, 0.10)
    arms_env = window(t, 0.06, 0.10, 0.46, 0.10)
    au = smootherstep(arms_env)
    base = _default_hands(0.0)
    hl_u = (21.5, 53.0 - 2.0 * env)
    hr_u = (74.5, 53.0 - 2.0 * env)
    hl = lerp_pt(base["hl"], hl_u, au)
    hr = lerp_pt(base["hr"], hr_u, au)
    el = lerp_pt(base["el"], (24.0, 64.0), au)
    er = lerp_pt(base["er"], (72.0, 64.0), au)
    expression = "happy_open" if env > 0.35 else "soft_smile"
    tuck = 2.6 * env
    fl = (CENTER_X - 9.3 - 0.8 * env, 95.0 - tuck)
    fr = (CENTER_X + 9.3 + 0.8 * env, 95.0 - tuck)
    return Pose(
        variant_key=variant_key,
        dy=-AMPLITUDES["jump_height_px"] * env,
        breath=0.25 * env,
        head_dy=0.9 * crouch - 0.55 * env,
        head_tilt=0.8 * math.sin(math.pi * env),
        ear_l_raise=3.0 * env + 2.0 * arms_env - 2.5 * crouch,
        ear_r_raise=3.0 * env + 2.0 * arms_env - 2.5 * crouch,
        eye_open_l=1.0,
        eye_open_r=1.0,
        gaze_y=-0.40 * env,
        expression=expression,
        blush=0.35 + 0.42 * env,
        hand_l=hl,
        hand_r=hr,
        elbow_l=el,
        elbow_r=er,
        hand_open_l=au,
        hand_open_r=au,
        arms_front=arms_env > 0.02,
        foot_l=fl,
        foot_r=fr,
    )


def pose_running_right(t: float, variant_key: str = "C") -> Pose:
    """Directional drag scurry to the right (running-left is its exact mirror)."""
    dur = CLIP_DURATION_S["running-right"]
    w = TAU * t / 0.4  # two quick steps per 0.8 s loop
    step = math.sin(w)
    hop = abs(step)
    fl = (CENTER_X - 9.3 + 3.2 * step, 95.0 - 2.0 * max(0.0, step))
    fr = (CENTER_X + 9.3 - 3.2 * step, 95.0 - 2.0 * max(0.0, -step))
    hl = (27.7 + 2.4 * step + 1.2, 82.0 - 1.4 * hop)
    hr = (68.3 - 2.4 * step - 1.2, 82.0 - 1.4 * hop)
    el = (25.8 + 0.8 * step, 75.0)
    er = (70.2 - 0.8 * step, 75.0)
    return Pose(
        variant_key=variant_key,
        dx=0.9 * step,
        dy=-1.0 * hop,
        breath=0.3,
        head_dx=0.4 + 0.3 * step,
        head_dy=-0.3,
        head_tilt=1.7,
        ear_l_raise=3.0 - 3.0 * math.sin(2.0 * w) + 1.5 * hop,
        ear_r_raise=3.0 + 3.0 * math.sin(2.0 * w) + 1.5 * hop,
        ear_l_twist=0.12,
        ear_r_twist=0.12,
        eye_open_l=1.0,
        eye_open_r=1.0,
        gaze_x=1.75,
        gaze_y=-0.10,
        expression="happy_open",
        blush=0.52,
        hand_l=hl,
        hand_r=hr,
        elbow_l=el,
        elbow_r=er,
        hand_open_l=0.32,
        hand_open_r=0.32,
        arms_front=False,
        foot_l=fl,
        foot_r=fr,
    )


POSE_BUILDERS = {
    "idle": pose_idle,
    "running": pose_running,
    "waiting": pose_waiting,
    "review": pose_review,
    "failed": pose_failed,
    "sleeping": pose_sleeping,
    "waving": pose_waving,
    "jumping": pose_jumping,
    "running-right": pose_running_right,
    "running-left": pose_running_right,  # mirrored at render/export time
}


NATIVE_CALM_BUILDERS = {
    "idle": pose_idle_native,
    "waiting": pose_waiting_native,
    "review": pose_review_native,
}


def pose_for(state: str, t: float, variant_key: str = "C") -> Pose:
    return POSE_BUILDERS[state](t, variant_key)


# ---------------------------------------------------------------------------
# Frame generation
# ---------------------------------------------------------------------------
def frame_count(state: str) -> int:
    return int(round(CLIP_DURATION_S[state] * TIMELINE_FPS))


def frame_duration_pattern(n_frames: int) -> list[int]:
    """33/33/34 ms pattern: 100 ms per 3 frames = exact 30 FPS averaged."""
    pat = [33, 33, 34]
    return [pat[i % 3] for i in range(n_frames)]


def flip_canvas(cv: Canvas) -> Canvas:
    out = Canvas(cv.w, cv.h)
    out.idx = np.fliplr(cv.idx).copy()
    return out


def render_logical_clip(state: str, variant_key: str = "C", renderer: GizmoRenderer | None = None) -> list[Canvas]:
    """Render every 30 FPS frame at logical 96x104, including exact left mirror."""
    r = renderer or GizmoRenderer(variant_key)
    n = frame_count(state)
    dur = CLIP_DURATION_S[state]
    frames: list[Canvas] = []
    for i in range(n):
        t = dur * i / n
        cv = r.render(pose_for(state, t, variant_key))
        if state == "running-left":
            cv = flip_canvas(cv)
        frames.append(cv)
    return frames


def render_native_row(state: str, variant_key: str = "C", renderer: GizmoRenderer | None = None) -> tuple[list[Canvas], list[int]]:
    """Render the key poses for one native spritesheet row from its 30 FPS clip."""
    r = renderer or GizmoRenderer(variant_key)
    spec = NATIVE_ROW_FRAMES[state]
    times = spec["times_s"]
    durs = spec["durations_ms"]
    calm = NATIVE_CALM_BUILDERS.get(state)
    frames: list[Canvas] = []
    for i, t in enumerate(times):
        pose = calm(i, variant_key) if calm else pose_for(state, t, variant_key)
        cv = r.render(pose)
        if state == "running-left":
            cv = flip_canvas(cv)
        frames.append(cv)
    return frames, list(durs)


def backend_loop_ms(state: str) -> int:
    """Duration of a clip in milliseconds from frame count at 30 FPS."""
    return int(round(frame_count(state) * FRAME_MS))
