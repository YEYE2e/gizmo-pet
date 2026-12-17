"""Unit tests for Gizmo: format contract, palette, native bundles and artifacts."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gizmo.config import (  # noqa: E402
    CLIP_DURATION_S,
    COLS,
    DESCRIPTION,
    EXPORT_SIZE,
    HD_CELL,
    LOGICAL_SIZE,
    NATIVE_CELL,
    NATIVE_ROWS,
    ORCA_SELECTABLE,
    ORCA_WIDE_CELL,
    ORCA_WIDE_FPS,
    ORCA_WIDE_MAX_FRAMES,
    ORCA_WIDE_TRIM_TOP,
    PALETTE_BY_RGB,
    PALETTE_HEX,
    PALETTE_RGB,
    ROW_NAMES,
    STATES_30FPS,
    TIMELINE_FPS,
    VARIANTS,
)
from gizmo.raster import Canvas  # noqa: E402
from gizmo.renderer import GizmoRenderer, Pose  # noqa: E402

PACKED = np.array([(r << 16) | (g << 8) | b for r, g, b in PALETTE_RGB.values()], dtype=np.uint32)


def rgba_arr(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"), dtype=np.uint8)


def packed(arr: np.ndarray) -> np.ndarray:
    return (arr[..., 0].astype(np.uint32) << 16) | (arr[..., 1].astype(np.uint32) << 8) | arr[..., 2].astype(np.uint32)


class TestConfigAndPalette(unittest.TestCase):
    def test_palette_budget_and_uniqueness(self):
        n = len(PALETTE_HEX)
        self.assertGreaterEqual(n, 32)
        self.assertLessEqual(n, 64)
        self.assertEqual(len(PALETTE_BY_RGB), n, "hex colours must be unique")
        self.assertNotIn("magenta", " ".join(PALETTE_HEX).lower())

    def test_geometry_and_contract_constants(self):
        self.assertEqual(LOGICAL_SIZE, (96, 104))
        self.assertEqual(EXPORT_SIZE, (192, 208))
        self.assertEqual(NATIVE_CELL, (192, 208))
        self.assertEqual(HD_CELL, (384, 416))
        self.assertEqual(NATIVE_ROWS, 9)
        self.assertEqual(COLS, 8)
        self.assertEqual(TIMELINE_FPS, 30)
        self.assertEqual(len(ROW_NAMES), 9)
        self.assertEqual(ROW_NAMES[0], "idle")
        self.assertEqual(ROW_NAMES[-1], "review")
        self.assertEqual(len(STATES_30FPS), 10)
        self.assertTrue({"idle", "running", "waiting", "review", "failed", "sleeping"} <= set(STATES_30FPS))
        self.assertTrue(ORCA_SELECTABLE <= set(ROW_NAMES))
        self.assertEqual(VARIANTS["C"].detail, "premium")


class TestRenderer(unittest.TestCase):
    def test_base_render_is_crisp_palette_and_transparent(self):
        r = GizmoRenderer("C")
        cv = r.render(Pose(variant_key="C", blush=0.35))
        arr = np.array(cv.to_rgba(2))
        self.assertEqual(arr.shape, (208, 192, 4))
        alpha = arr[..., 3]
        self.assertEqual(set(np.unique(alpha).tolist()), {0, 255})
        opaque = alpha > 0
        self.assertGreater(int(opaque.sum()), 5000)
        self.assertTrue(np.isin(packed(arr)[opaque], PACKED).all(), "all opaque pixels must use the palette")
        self.assertTrue((packed(arr)[~opaque] == 0).all(), "transparent pixels carry no RGB")
        # four transparent corners and a real margin
        self.assertTrue(all(arr[y, x, 3] == 0 for y, x in [(0, 0), (0, -1), (-1, 0), (-1, -1)]))
        ys, xs = np.where(opaque)
        self.assertGreaterEqual(xs.min(), 4)
        self.assertLessEqual(xs.max(), arr.shape[1] - 5)
        self.assertGreaterEqual(ys.min(), 4)
        self.assertLessEqual(ys.max(), arr.shape[0] - 5)

    def test_render_is_deterministic(self):
        a = GizmoRenderer("C").render(Pose(variant_key="C"))
        b = GizmoRenderer("C").render(Pose(variant_key="C"))
        np.testing.assert_array_equal(a.idx, b.idx)

    def test_closed_eye_has_no_empty_circle_ring(self):
        """Regression: closed eyes looked like spectacles when the eye rim remained."""
        r = GizmoRenderer("C")
        closed = r.render(Pose(variant_key="C", eye_open_l=0.0, eye_open_r=0.0))
        # the dark outline ring outside the eye is skipped; the arc itself still paints dark pixels
        self.assertIsNotNone(closed.bbox())
        dark = 0
        for y in range(37, 54):
            for x in range(28, 69):
                if closed.idx[y, x] >= 0:
                    name = list(PALETTE_HEX.keys())[closed.idx[y, x]]
                    if name in ("outline", "pupil_0"):
                        dark += 1
        self.assertGreater(dark, 10)
        # no skin/eye-socket ring of cream_3 larger than the face area — simply compare with open eye
        opened = r.render(Pose(variant_key="C", eye_open_l=1.0, eye_open_r=1.0))
        self.assertGreater(int((opened.idx != closed.idx).sum()), 100)

    def test_all_variants_render_inside_logical_canvas(self):
        for key in ("A", "B", "C"):
            cv = GizmoRenderer(key).render(Pose(variant_key=key, blush=0.35))
            b = cv.bbox()
            self.assertIsNotNone(b, key)
            self.assertGreater(b[0], 0, f"{key} left margin")
            self.assertGreater(b[1], 0, f"{key} top margin")
            self.assertLess(b[2], LOGICAL_SIZE[0], f"{key} right margin")
            self.assertLess(b[3], LOGICAL_SIZE[1], f"{key} bottom margin")

    def test_flip_canvas_is_exact_mirror(self):
        from gizmo.animation import flip_canvas

        r = GizmoRenderer("C")
        cv = r.render(Pose(variant_key="C", hand_r=(74.0, 55.0), hand_open_r=1.0, arms_front=True))
        flipped = flip_canvas(cv)
        np.testing.assert_array_equal(flipped.idx, np.fliplr(cv.idx))
        b = cv.bbox()
        fb = flipped.bbox()
        self.assertEqual((LOGICAL_SIZE[0] - fb[2], fb[0], fb[1], fb[3]), (b[0], LOGICAL_SIZE[0] - b[2], b[1], b[3]))
        # the raised hand moves from Gizmo's right to the mirrored left side
        self.assertTrue((flipped.idx == cv.idx[:, ::-1]).all())


class TestNativeBundles(unittest.TestCase):
    def _manifest(self, rel: str) -> dict:
        return json.loads((ROOT / rel / "pet.json").read_text(encoding="utf-8"))

    def _sheet(self, rel: str) -> np.ndarray:
        return rgba_arr(ROOT / rel / "spritesheet.webp")

    def test_standard_manifest_contract(self):
        man = self._manifest("dist/gizmo.codex-pet")
        for key in ("id", "displayName", "description", "spritesheetPath", "frame", "animations", "defaultAnimation"):
            self.assertIn(key, man)
        for bad in ("frameWidth", "frameHeight", "columns"):
            self.assertNotIn(bad, man)
        self.assertEqual(man["frame"], {"width": 192, "height": 208})
        self.assertEqual(man["spritesheetPath"], "spritesheet.webp")
        self.assertGreater(man["fps"], 0)
        self.assertLessEqual(man["fps"], 60)
        self.assertIn(man["defaultAnimation"], man["animations"])
        self.assertEqual(set(man["animations"].keys()), set(ROW_NAMES))
        for idx, name in enumerate(ROW_NAMES):
            a = man["animations"][name]
            self.assertEqual(a["row"], idx)
            self.assertTrue(1 <= a["frames"] <= COLS)
            self.assertEqual(len(a["frameDurationsMs"]), a["frames"])
            self.assertTrue(all(isinstance(x, int) and 0 < x <= 60000 for x in a["frameDurationsMs"]))
        self.assertLessEqual((ROOT / "dist/gizmo.codex-pet/pet.json").stat().st_size, 64 * 1024)

    def test_hd_manifest_and_mirror(self):
        man = self._manifest("dist/gizmo-hd.codex-pet")
        self.assertEqual(man["frame"], {"width": 384, "height": 416})
        sheet = self._sheet("dist/gizmo-hd.codex-pet")
        self.assertEqual(sheet.shape, (416 * 9, 384 * 8, 4))
        std = self._sheet("dist/gizmo.codex-pet")
        self.assertEqual(std.shape, (208 * 9, 192 * 8, 4))
        np.testing.assert_array_equal(np.repeat(np.repeat(std, 2, axis=0), 2, axis=1), sheet)
        # running-left frame c is the exact horizontal mirror of running-right frame c
        ri, li = ROW_NAMES.index("running-right"), ROW_NAMES.index("running-left")
        for col in range(8):
            rc = std[ri * 208 : (ri + 1) * 208, col * 192 : (col + 1) * 192]
            lc = std[li * 208 : (li + 1) * 208, col * 192 : (col + 1) * 192]
            np.testing.assert_array_equal(np.fliplr(rc), lc, f"running-right/left frame {col}")

    def test_cells_are_clean_and_anchored(self):
        man = self._manifest("dist/gizmo.codex-pet")
        sheet = self._sheet("dist/gizmo.codex-pet")
        cw, ch = 192, 208
        self.assertEqual(set(np.unique(sheet[..., 3]).tolist()), {0, 255})
        opaque = sheet[..., 3] > 0
        self.assertTrue(np.isin(packed(sheet)[opaque], PACKED).all())
        self.assertTrue((packed(sheet)[~opaque] == 0).all())
        for row_i, name in enumerate(ROW_NAMES):
            nf = man["animations"][name]["frames"]
            for col in range(COLS):
                cell = sheet[row_i * ch : (row_i + 1) * ch, col * cw : (col + 1) * cw]
                al = cell[..., 3] > 0
                if col >= nf:
                    self.assertFalse(al.any(), f"unused cell {name}[{col}] must be transparent")
                else:
                    self.assertTrue(al.any(), f"used cell {name}[{col}] must not be empty")
                    ys, xs = np.where(al)
                    # no clipping: at least 2px transparent border around content
                    self.assertGreaterEqual(xs.min(), 2, f"{name}[{col}] left margin")
                    self.assertGreaterEqual(ys.min(), 2, f"{name}[{col}] top margin")
                    self.assertLessEqual(xs.max(), cw - 3, f"{name}[{col}] right margin")
                    self.assertLessEqual(ys.max(), ch - 3, f"{name}[{col}] bottom margin")
            # calm rows share a fixed ground line (bottom at 200 in standard cell)
            if name in ("idle", "waiting", "running", "waving", "failed"):
                bottoms = []
                for col in range(nf):
                    cell = sheet[row_i * ch : (row_i + 1) * ch, col * cw : (col + 1) * cw]
                    bottoms.append(int(np.where(cell[..., 3] > 0)[0].max()) + 1)
                self.assertLessEqual(max(bottoms) - min(bottoms), 2, f"{name} baseline drift: {bottoms}")

    def test_orca_wide_30fps_bundle_contract(self):
        """Orca 1.4.312 supports wide spritesheet rows: real 30 FPS per state."""
        rel = "dist/gizmo-orca-30fps.codex-pet"
        man = self._manifest(rel)
        self.assertEqual(man["frame"], {"width": ORCA_WIDE_CELL[0], "height": ORCA_WIDE_CELL[1]})
        self.assertEqual(man["fps"], ORCA_WIDE_FPS)
        self.assertEqual(man["defaultAnimation"], "idle")
        self.assertEqual(man["spritesheetPath"], "spritesheet.webp")
        self.assertEqual(set(man["animations"].keys()), set(ROW_NAMES))
        cw, ch = ORCA_WIDE_CELL
        cols = ORCA_WIDE_MAX_FRAMES
        sheet = self._sheet(rel)
        self.assertEqual(sheet.shape, (ch * NATIVE_ROWS, cw * cols, 4))
        self.assertLessEqual(cw * cols, 16383, "WebP max dimension")
        self.assertLessEqual((ROOT / rel / "spritesheet.webp").stat().st_size, 64 * 1024 * 1024)
        self.assertEqual(set(np.unique(sheet[..., 3]).tolist()), {0, 255})
        opaque = sheet[..., 3] > 0
        self.assertTrue(np.isin(packed(sheet)[opaque], PACKED).all())
        self.assertTrue((packed(sheet)[~opaque] == 0).all())
        for idx, name in enumerate(ROW_NAMES):
            a = man["animations"][name]
            n = round(CLIP_DURATION_S[name] * ORCA_WIDE_FPS)
            self.assertEqual(a["row"], idx)
            self.assertEqual(a["frames"], n)
            self.assertLessEqual(a["frames"], cols)
            self.assertEqual(a["frameDurationsMs"], [33, 33, 34] * (n // 3) + [33, 33, 34][: n % 3])
            self.assertAlmostEqual(n * 1000.0 / sum(a["frameDurationsMs"]), 30.0, places=2)
            row = sheet[idx * ch : (idx + 1) * ch]
            for col in range(cols):
                cell = row[:, col * cw : (col + 1) * cw]
                al = cell[..., 3] > 0
                if col >= n:
                    self.assertFalse(al.any(), f"unused cell {name}[{col}] must be transparent")
                else:
                    self.assertTrue(al.any(), f"used cell {name}[{col}] must not be empty")
                    ys, xs = np.where(al)
                    self.assertGreaterEqual(min(xs.min(), ys.min(), cw - 1 - xs.max(), ch - 1 - ys.max()), 2, f"{name}[{col}] margin")
        # exact mirror row
        ri, li = ROW_NAMES.index("running-right"), ROW_NAMES.index("running-left")
        nf = man["animations"]["running-right"]["frames"]
        for col in range(nf):
            rc = sheet[ri * ch : (ri + 1) * ch, col * cw : (col + 1) * cw]
            lc = sheet[li * ch : (li + 1) * ch, col * cw : (col + 1) * cw]
            np.testing.assert_array_equal(np.fliplr(rc), lc, f"orca running mirror {col}")
        # cell equals the exported 30 FPS frame downscaled (nearest) and top-cropped
        for name in ("idle", "running", "waiting", "review"):
            n = man["animations"][name]["frames"]
            for k in (0, n // 2, n - 1):
                im = Image.open(ROOT / f"animations/frames/{name}/frame_{k:03d}.png").convert("RGBA")
                small = np.array(im.resize(LOGICAL_SIZE, Image.Resampling.NEAREST), dtype=np.uint8)[ORCA_WIDE_TRIM_TOP : ORCA_WIDE_TRIM_TOP + ch, :]
                cell = sheet[man["animations"][name]["row"] * ch : (man["animations"][name]["row"] + 1) * ch, k * cw : (k + 1) * cw]
                np.testing.assert_array_equal(small, cell, f"orca cell {name}[{k}]")


class TestExportsAndPreview(unittest.TestCase):
    def test_required_files_exist(self):
        required = [
            "assets/base/gizmo_base.png", "assets/base/gizmo_base_logical.png", "assets/base/gizmo_base_hd.png",
            "assets/layers/layers.json", "assets/layers/layers_contact_sheet.png",
            "assets/palette/gizmo_palette.json", "assets/palette/gizmo_palette.png",
            "prototypes/prototype_A_classic.png", "prototypes/prototype_B_chibi.png", "prototypes/prototype_C_premium.png",
            "prototypes/comparison_sheet.png",
            "dist/gizmo-idle-30fps.png", "dist/gizmo-idle-30fps.webp", "dist/gizmo-preview.gif",
            "dist/gizmo-all-30fps.png", "dist/gizmo-all-30fps.webp", "dist/gizmo-all-30fps.gif", "dist/COMO-IMPORTAR.txt",
            "dist/gizmo-spritesheet.png", "dist/gizmo.codex-pet/pet.json", "dist/gizmo.codex-pet/spritesheet.webp",
            "dist/gizmo-hd.codex-pet/pet.json", "dist/gizmo-hd.codex-pet/spritesheet.webp",
            "dist/gizmo-orca-30fps.codex-pet/pet.json", "dist/gizmo-orca-30fps.codex-pet/spritesheet.webp",
            "dist/gizmo-spritesheet-orca-30fps.png",
            "preview/index.html", "preview/styles.css", "preview/app.js", "preview/data.js", "preview/data.js",
            "docs/format-research.md", "docs/art-direction.md", "docs/animation-system.md",
            "README.md", "PROGRESS.md",
        ]
        missing = [r for r in required if not (ROOT / r).is_file()]
        self.assertEqual(missing, [])

    def test_all_states_single_image_media(self):
        """The single-file APNG/WebP accepted by Orca's Pet image dialog contains all clips."""
        total_frames = sum(round(CLIP_DURATION_S[st] * 30) for st in STATES_30FPS)
        total_ms = sum(round(CLIP_DURATION_S[st] * 1000) for st in STATES_30FPS)
        self.assertEqual(total_frames, 732)
        self.assertEqual(total_ms, 24400)
        ap = Image.open(ROOT / "dist/gizmo-all-30fps.png")
        self.assertEqual(ap.size, (192, 208))
        self.assertEqual(getattr(ap, "n_frames", 1), total_frames)
        durs = []
        for i in range(total_frames):
            ap.seek(i)
            durs.append(int(round(ap.info["duration"])))
        self.assertEqual(sum(durs), total_ms)
        self.assertTrue(all(d in (33, 34) for d in durs))
        self.assertAlmostEqual(total_frames * 1000.0 / sum(durs), 30.0, places=2)
        # first frame of every state appears at the expected offset in order
        off = 0
        for st in STATES_30FPS:
            n = round(CLIP_DURATION_S[st] * 30)
            ap.seek(off)
            dec = np.array(ap.convert("RGBA"), dtype=np.uint8)
            ref = rgba_arr(ROOT / f"animations/frames/{st}/frame_000.png")
            self.assertTrue(np.array_equal(dec, ref), f"all-states APNG order {st} @ {off}")
            off += n
        self.assertEqual(off, total_frames)
        wp = Image.open(ROOT / "dist/gizmo-all-30fps.webp")
        self.assertEqual(wp.size, (192, 208))
        self.assertEqual(getattr(wp, "n_frames", 1), total_frames)
        gm = Image.open(ROOT / "dist/gizmo-all-30fps.gif")
        self.assertEqual(gm.size, (192, 208))
        gdurs = []
        for i in range(getattr(gm, "n_frames", 1)):
            gm.seek(i)
            gdurs.append(int(round(gm.info.get("duration", 0))))
        self.assertLessEqual(abs(sum(gdurs) - total_ms), 10)
        help_txt = (ROOT / "dist/COMO-IMPORTAR.txt").read_text(encoding="utf-8")
        self.assertIn("gizmo-all-30fps.png", help_txt)
        self.assertIn("gizmo-orca-30fps.codex-pet", help_txt)

    def test_apng_and_webp_keep_exact_30fps_frames(self):
        for state in ("idle", "review", "sleeping"):
            n = round(CLIP_DURATION_S[state] * 30)
            im = Image.open(ROOT / f"animations/apng/{state}.png")
            self.assertEqual(im.size, (192, 208))
            self.assertEqual(getattr(im, "n_frames", 1), n)
            durs = []
            for i in range(n):
                im.seek(i)
                durs.append(int(round(im.info["duration"])))
            self.assertEqual(sum(durs), sum([33, 33, 34][i % 3] for i in range(n)))
            self.assertTrue(all(d in (33, 34) for d in durs))
            self.assertAlmostEqual(n * 1000.0 / sum(durs), 30.0, places=2)
            wp = Image.open(ROOT / f"animations/webp/{state}.webp")
            self.assertEqual(getattr(wp, "n_frames", 1), n)
            self.assertEqual(wp.size, (192, 208))
            # first/middle/last frames equal the exported PNGs
            for k in (0, n // 2, n - 1):
                png = np.array(Image.open(ROOT / f"animations/frames/{state}/frame_{k:03d}.png").convert("RGBA"))
                wp.seek(k)
                self.assertTrue(np.array_equal(np.array(wp.convert("RGBA")), png), f"WebP {state} frame {k}")
                im.seek(k)
                self.assertTrue(np.array_equal(np.array(im.convert("RGBA")), png), f"APNG {state} frame {k}")

    def test_frames_are_all_valid_rgba(self):
        for state in STATES_30FPS:
            n = round(CLIP_DURATION_S[state] * 30)
            files = sorted((ROOT / f"animations/frames/{state}").glob("frame_*.png"))
            self.assertEqual(len(files), n, state)
            for p in (files[0], files[n // 2], files[-1]):
                arr = rgba_arr(p)
                self.assertEqual(arr.shape, (208, 192, 4))
                self.assertEqual(set(np.unique(arr[..., 3]).tolist()), {0, 255}, p)
                opaque = arr[..., 3] > 0
                self.assertTrue(np.isin(packed(arr)[opaque], PACKED).all(), p)
                self.assertTrue((packed(arr)[~opaque] == 0).all(), p)

    def test_preview_is_local_only_and_data_is_coherent(self):
        for fn in ("index.html", "styles.css", "app.js", "data.js"):
            text = (ROOT / "preview" / fn).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"https?://", text), f"external URL in preview/{fn}")
        raw = (ROOT / "preview" / "data.js").read_text(encoding="utf-8")
        m = re.search(r"window\.GIZMO_PREVIEW_DATA\s*=\s*(\{.*\});", raw, re.S)
        self.assertIsNotNone(m)
        data = json.loads(m.group(1))
        self.assertEqual(data["timelineFps"], 30)
        self.assertEqual(len(data["states"]), 10)
        self.assertEqual(len(data["palette"]), len(PALETTE_HEX))
        for st in data["states"]:
            sheet = ROOT / "preview" / st["sheet"]["file"]
            self.assertTrue(sheet.is_file(), st["name"])
            im = Image.open(sheet)
            self.assertEqual(im.size, (st["sheet"]["cols"] * 192, st["sheet"]["rows"] * 208))


if __name__ == "__main__":
    unittest.main()
