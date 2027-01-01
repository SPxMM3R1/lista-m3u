"""Títulos originales de películas en la EPG (2027-01-01)."""

import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import update_m3u as runner

ROOT = Path(__file__).resolve().parents[1]


class TitulosOriginalesTest(unittest.TestCase):
    def test_mapa_normaliza_claves_sin_colisiones_de_valor(self):
        raw = json.loads((ROOT / "data/titulos-originales.json").read_text(encoding="utf-8"))["titulos"]
        seen = {}
        for localized, original in raw.items():
            key = runner.epg_title_key(localized)
            self.assertTrue(key, localized)
            self.assertTrue(original.strip(), localized)
            self.assertEqual(seen.setdefault(key, original), original, localized)

    def test_parque_jurasico_en_variantes(self):
        titles = runner.load_original_movie_titles()
        cases = {
            "Parque Jurásico": "Jurassic Park",
            "PARQUE JURASICO III": "Jurassic Park III",
            "jurassic park 3": "Jurassic Park III",
            "Jurassic Park 2: El Mundo Perdido": "The Lost World: Jurassic Park",
            "Jurassic World: el reino caido": "Jurassic World: Fallen Kingdom",
            "Mundo Jurásico: Dominio": "Jurassic World: Dominion",
            "Jurassic World: Renace": "Jurassic World Rebirth",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(expected, titles[runner.epg_title_key(source)])

    def test_aplica_en_cualquier_canal_y_solo_en_title(self):
        root = ET.fromstring(
            '<tv><programme channel="canal-a"><title>Parque Jurásico III</title>'
            '<sub-title>Parque Jurásico III</sub-title><desc>Parque Jurásico III</desc></programme>'
            '<programme channel="canal-b"><title>Noticiero Central</title></programme></tv>'
        )
        changed = runner.apply_original_movie_titles(root)
        self.assertEqual(1, changed)
        programmes = root.findall("programme")
        self.assertEqual("Jurassic Park III", programmes[0].findtext("title"))
        self.assertEqual("Parque Jurásico III", programmes[0].findtext("sub-title"))
        self.assertEqual("Parque Jurásico III", programmes[0].findtext("desc"))
        self.assertEqual("Noticiero Central", programmes[1].findtext("title"))
        self.assertEqual(0, runner.apply_original_movie_titles(root))

    def test_union_de_fragmentos_tambien_aplica_el_mapa(self):
        data = '<tv><programme channel="x"><title>Parque Jurásico</title></programme></tv>'.encode("utf-8")
        out = runner.normalize_styled_caps_in_epg(data).decode("utf-8")
        self.assertIn("Jurassic Park", out)
        self.assertNotIn("Parque Jur", out)


if __name__ == "__main__":
    unittest.main()
