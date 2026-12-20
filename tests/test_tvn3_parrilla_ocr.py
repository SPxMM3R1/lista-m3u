"""Parrilla de TVN3 por OCR (2026-12-20): solo publica una parrilla coherente."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tvn3_parrilla_ocr as ocr  # noqa: E402

GRID = """PROGRAMACION DE HOY
06:00 Calle 7
08:15 CALLE 7
11:25 Calle 7 ii
13:00 Festival de la una
14:30 31 minutos
15:00 Patiperros
17:00 Aquelarre
19:00 El dia menos pensado
21:00 Sucupira
23:00 Cine TVN3
01:30 Música en la noche
"""


class Tvn3ParrillaOcrTest(unittest.TestCase):
    def write_frames(self, folder: Path, texts: list[str]) -> None:
        for index, text in enumerate(texts):
            (folder / f"f_{index:04d}.txt").write_text(text, encoding="utf-8")

    def test_repeated_frames_publish_a_day_in_chile_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.write_frames(folder, [GRID, GRID, "ruido 12:34 x", GRID.replace("Sucupira", "Sucupíra")])
            output = folder / "1437.xml"
            self.assertEqual(0, ocr.main(["x", str(folder), "2026-12-21", str(output)]))
            text = output.read_text(encoding="utf-8")
        # 06:00 de Chile (UTC-3 en verano) = 09:00 UTC; 23:00 → 01:30 del día siguiente.
        self.assertIn('start="20261221090000 +0000" stop="20261221111500 +0000"', text)
        self.assertIn('start="20261222020000 +0000" stop="20261222043000 +0000"', text)
        self.assertIn(">Festival de la una<", text)
        self.assertIn(">Sucupira<", text)
        self.assertNotIn("12:34", text)
        self.assertNotIn("Música en la noche", text)  # el último no tiene fin: no se inventa

    def test_short_or_unreadable_grid_is_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.write_frames(folder, ["06:00 Calle 7\n08:15 Calle 7\n"] * 3 + ["13:00 x\n"])
            output = folder / "1437.xml"
            self.assertEqual(3, ocr.main(["x", str(folder), "2026-12-21", str(output)]))
            self.assertFalse(output.exists())

    def test_single_reading_does_not_count(self):
        grid = ocr.grid_from_lines([(360, "Calle 7"), (360, "Calle 7"), (495, "Calle 7 ii")])
        self.assertEqual([(360, "Calle 7")], grid)

    def test_titles_drop_ocr_noise(self):
        self.assertEqual("Festival de la una", ocr.clean_title("Festival de la una   |  ~~ 2"))
        self.assertEqual("", ocr.clean_title("~~ |; ="))
        self.assertEqual([(14 * 60 + 30, "31 minutos")], ocr.read_lines_from_text("14.30 31 minutos"))


if __name__ == "__main__":
    unittest.main()
