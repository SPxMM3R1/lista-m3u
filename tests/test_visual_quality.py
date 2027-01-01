import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import probe_visual_quality as visual


class VisualQualityTest(unittest.TestCase):
    def test_star_720_high_bitrate_beats_1080_low(self):
        low = visual.visual_score(block=1.75, blur=5.97, bpp=visual.bpp_of(
            {"width": 1920, "height": 1080, "kbps": 2487, "fps": 29.97}))
        high = visual.visual_score(block=1.36, blur=5.15, bpp=visual.bpp_of(
            {"width": 1280, "height": 720, "kbps": 3807, "fps": 29.97}))
        self.assertLess(low, high)
        self.assertGreater(high - low, 20)

    def test_parse_metrics_averages_block_and_blur(self):
        block, blur = visual.parse_metrics(
            "lavfi.block=2.0\nlavfi.blur=7.0\nlavfi.block=4.0\nlavfi.blur=9.0\n")
        self.assertEqual(3.0, block)
        self.assertEqual(8.0, blur)

    def test_bpp_uses_width_height_fps_and_kbps(self):
        self.assertAlmostEqual(0.1, visual.bpp_of(
            {"width": 1280, "height": 720, "kbps": 2304, "fps": 25}), places=6)
        self.assertEqual(0.0, visual.bpp_of({"width": 0, "height": 720, "kbps": 1000, "fps": 25}))

    def test_motion_blur_lowers_the_visual_score(self):
        base = visual.visual_score(block=1.5, blur=5.0, bpp=0.08)
        penalized = visual.visual_score(block=1.5, blur=5.0, bpp=0.08, motion_blur=80.0)
        self.assertAlmostEqual(base - visual.MOTION_BLUR_MAX_PENALTY * 0.8, penalized, places=1)
        self.assertGreater(base, penalized)

    def test_blur_and_motion_blur_penalties_are_stronger(self):
        base = visual.visual_score(block=1.5, blur=4.0, bpp=0.08)
        blurry = visual.visual_score(block=1.5, blur=8.0, bpp=0.08)
        self.assertAlmostEqual(base - 0.25 * 4.0 * visual.BLUR_STEP, blurry, places=1)
        self.assertGreaterEqual(base - blurry, 12.0)
        moving = visual.visual_score(block=1.5, blur=4.0, bpp=0.08, motion_blur=100.0)
        self.assertAlmostEqual(base - visual.MOTION_BLUR_MAX_PENALTY, moving, places=1)
        self.assertGreaterEqual(base - moving, 25.0)

    def test_parse_motion_blur_pairs_blur_and_motion_by_frame(self):
        # Cuadro 0: blur 10 (exceso (10-4)/6=1) y motion 8 (tope 1) → 1.
        # Cuadro 1: blur 4 (sin exceso) con motion 8 → 0. Promedio 50.
        text = (
            "frame:0 pts:0 pts_time:0\nlavfi.block=1.5\nlavfi.blur=10\nlavfi.vmafmotion.score=8\n"
            "frame:1 pts:1 pts_time:0.04\nlavfi.block=1.5\nlavfi.blur=4\nlavfi.vmafmotion.score=8\n"
        )
        self.assertEqual(50.0, visual.parse_motion_blur(text))
        self.assertIsNone(visual.parse_motion_blur("lavfi.blur=5\n"))
