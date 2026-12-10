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
