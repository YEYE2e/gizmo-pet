"""Tests for the 30 FPS animation engine and native key-pose adaptation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gizmo.animation import (  # noqa: E402
    blink_closure,
    frame_count,
    frame_duration_pattern,
    pose_for,
    render_logical_clip,
    render_native_row,
)
from gizmo.config import (  # noqa: E402
    CLIP_DURATION_S,
    LOGICAL_SIZE,
    NATIVE_ROW_FRAMES,
    ROW_NAMES,
    STATES_30FPS,
    TIMELINE_FPS,
)
from gizmo.renderer import GizmoRenderer  # noqa: E402


def change_pct(a: np.ndarray, b: np.ndarray) -> float:
    aa = a[..., 3] > 0
    ab = b[..., 3] > 0
    union = aa | ab
    diff = (np.abs(a[..., :3].astype(np.int16) - b[..., :3].astype(np.int16)).max(axis=-1) > 24) | (aa != ab)
    return 100.0 * float((diff & union).sum()) / max(int(union.sum()), 1)


class TestTimeline(unittest.TestCase):
    def test_clip_lengths_and_targets(self):
        self.assertEqual(TIMELINE_FPS, 30)
        self.assertEqual(frame_count("idle"), 150)
        self.assertEqual(frame_count("running"), 72)
        self.assertEqual(frame_count("waiting"), 90)
        self.assertEqual(frame_count("review"), 60)
        self.assertEqual(frame_count("failed"), 72)
        self.assertEqual(frame_count("sleeping"), 180)
        self.assertEqual(frame_count("waving"), 36)
        self.assertEqual(frame_count("jumping"), 24)
        self.assertEqual(frame_count("running-right"), 24)
        self.assertEqual(frame_count("running-left"), 24)
        self.assertTrue(4.0 <= CLIP_DURATION_S["idle"] <= 6.0)
        self.assertTrue(2.0 <= CLIP_DURATION_S["running"] <= 3.0)
        self.assertAlmostEqual(CLIP_DURATION_S["waiting"], 3.0)

    def test_frame_delays_average_exact_30fps(self):
        for n in (150, 72, 90, 60, 180, 36, 24):
            d = frame_duration_pattern(n)
            self.assertEqual(len(d), n)
            self.assertTrue(all(x in (33, 34) for x in d))
            self.assertAlmostEqual(n * 1000.0 / sum(d), 30.0, delta=0.04)
        self.assertEqual(sum(frame_duration_pattern(150)), 5000)
        self.assertEqual(sum(frame_duration_pattern(60)), 2000)

    def test_blink_curve(self):
        self.assertEqual(blink_closure(0.0, [1.0], 0.2), 0.0)
        self.assertGreater(blink_closure(1.1, [1.0], 0.2), 0.99)
        self.assertEqual(blink_closure(1.3, [1.0], 0.2), 0.0)

    def test_pose_functions_are_finite_and_inside_canvas_for_sample_frames(self):
        r = GizmoRenderer("C")
        for st in STATES_30FPS:
            n = frame_count(st)
            for i in (0, n // 3, n // 2, (2 * n) // 3, n - 1):
                t = CLIP_DURATION_S[st] * i / n
                cv = r.render(pose_for(st, t, "C"))
                b = cv.bbox()
                self.assertIsNotNone(b, f"{st} frame {i}")
                self.assertGreater(b[0], 0, f"{st} frame {i} left clipping {b}")
                self.assertGreater(b[1], 0, f"{st} frame {i} top clipping {b}")
                self.assertLess(b[2], LOGICAL_SIZE[0], f"{st} frame {i} right clipping {b}")
                self.assertLess(b[3], LOGICAL_SIZE[1], f"{st} frame {i} bottom clipping {b}")

    def test_loops_join_smoothly(self):
        r = GizmoRenderer("C")
        for st in ("idle", "running", "waiting", "review", "sleeping"):
            frames = render_logical_clip(st, "C", r)
            a = np.array(frames[-1].to_rgba(2))
            b = np.array(frames[0].to_rgba(2))
            c = np.array(frames[1].to_rgba(2))
            seam = change_pct(a, b)
            first_step = change_pct(a, c)
            self.assertLessEqual(seam, 6.0, f"{st} seam {seam:.2f}%")
            self.assertLessEqual(seam, first_step + 8.0, f"{st} seam {seam:.2f}% vs step {first_step:.2f}%")


class TestNativeRows(unittest.TestCase):
    def test_native_timings_and_calm_rows(self):
        self.assertEqual(sum(NATIVE_ROW_FRAMES["idle"]["durations_ms"]), 5000)
        self.assertEqual(sum(NATIVE_ROW_FRAMES["running"]["durations_ms"]), 2400)
        self.assertEqual(sum(NATIVE_ROW_FRAMES["waiting"]["durations_ms"]), 3000)
        r = GizmoRenderer("C")
        for row in ROW_NAMES:
            frames, durs = render_native_row(row, "C", r)
            spec = NATIVE_ROW_FRAMES[row]
            self.assertEqual(len(frames), len(durs))
            self.assertEqual(len(frames), len(spec["times_s"]))
            self.assertTrue(1 <= len(frames) <= 8)
            self.assertTrue(all(0 < d <= 60000 for d in durs))
            arrs = [np.array(f.to_rgba(2)) for f in frames]
            if row in ("idle", "waiting", "review"):
                mx = max(change_pct(arrs[i], arrs[(i + 1) % len(arrs)]) for i in range(len(arrs)))
                self.assertLess(mx, 12.0, f"calm native row {row} changes {mx:.2f}%")

    def test_native_review_is_calm_but_30fps_review_jumps(self):
        r = GizmoRenderer("C")
        native, _ = render_native_row("review", "C", r)
        nb = [f.bbox() for f in native]
        # feet stay planted (no whole-body jump); only ear tips may move by 1-2 px
        self.assertTrue(all(b[3] == nb[0][3] for b in nb), "native review hold should keep feet planted")
        self.assertLessEqual(max(b[1] for b in nb) - min(b[1] for b in nb), 2, "native review should not jump vertically")
        clip = render_logical_clip("review", "C", r)
        tops = [f.bbox()[1] for f in clip]
        self.assertGreaterEqual(max(tops) - min(tops), 4, "30 FPS review should contain a visible jump")


if __name__ == "__main__":
    unittest.main()
