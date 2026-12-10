import struct
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]

FAMILIES = [
    "espn-2", "espn-3", "espn-4", "espn-5", "espn-6", "espn-7", "espn-8",
    "espn-8-abajo", "espn-premium", "espn-premium-abajo",
    "eurosport-1", "eurosport-2",
    "golden-familia/golden", "golden-familia/golden-edge", "golden-familia/golden-premier",
    "hbo-familia/hbo", "hbo-familia/hbo-2", "hbo-familia/hbo-family",
    "hbo-familia/hbo-plus", "hbo-familia/hbo-pop", "hbo-familia/hbo-xtreme",
    "tnt-sports-1", "tnt-sports-2", "tnt-sports-3", "tnt-sports-4", "tnt-sports-premium",
]


def png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise AssertionError(f"{path} no es un PNG válido")
    return struct.unpack(">II", data[16:24])


def svg_dimensions(path: Path) -> tuple[float, float]:
    root = ET.parse(path).getroot()
    view = root.get("viewBox")
    if view:
        parts = view.replace(",", " ").split()
        return float(parts[2]), float(parts[3])
    width = root.get("width", "")
    height = root.get("height", "")
    return float(width.rstrip("px")), float(height.rstrip("px"))


class FamilySvgTest(unittest.TestCase):
    def test_family_svg_and_png_have_same_canvas(self):
        for name in FAMILIES:
            with self.subTest(name=name):
                svg = BASE / "logos" / f"{name}.svg"
                png = BASE / "logos" / f"{name}.png"
                self.assertTrue(svg.is_file(), f"falta {svg.relative_to(BASE)}")
                self.assertTrue(png.is_file(), f"falta {png.relative_to(BASE)}")
                self.assertGreater(svg.stat().st_size, 100, f"SVG vacío: {name}")
                self.assertEqual(svg_dimensions(svg), png_dimensions(png), name)
