"""Títulos originales de películas y series en la EPG (2027-01-01)."""

import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import update_m3u as runner

ROOT = Path(__file__).resolve().parents[1]
CINE_CHANNEL = "PublicDirect.ef0023b214fe77f7918ee36f"  # TNT (Cine)
NON_CINE_CHANNEL = "1437"  # TVN3 (Infantil)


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

    def test_aplica_solo_en_canales_de_cine_y_series_y_solo_en_title(self):
        allowed = runner.original_title_channel_ids()
        self.assertIn(CINE_CHANNEL, allowed)
        self.assertNotIn(NON_CINE_CHANNEL, allowed)
        root = ET.fromstring(
            f'<tv><programme channel="{CINE_CHANNEL}"><title>Parque Jurásico III</title>'
            "<sub-title>Parque Jurásico III</sub-title><desc>Parque Jurásico III</desc></programme>"
            f'<programme channel="{NON_CINE_CHANNEL}"><title>Parque Jurásico III</title>'
            "<sub-title>Parque Jurásico III</sub-title><desc>Parque Jurásico III</desc></programme></tv>"
        )
        changed = runner.apply_original_movie_titles(root)
        self.assertEqual(1, changed)
        programmes = root.findall("programme")
        self.assertEqual("Jurassic Park III", programmes[0].findtext("title"))
        self.assertEqual("Parque Jurásico III", programmes[0].findtext("sub-title"))
        self.assertEqual("Parque Jurásico III", programmes[0].findtext("desc"))
        self.assertEqual("Parque Jurásico III", programmes[1].findtext("title"))
        self.assertEqual("Parque Jurásico III", programmes[1].findtext("sub-title"))
        self.assertEqual("Parque Jurásico III", programmes[1].findtext("desc"))
        self.assertEqual(0, runner.apply_original_movie_titles(root))

    def test_union_de_fragmentos_tambien_aplica_el_mapa(self):
        data = (
            f'<tv><programme channel="{CINE_CHANNEL}"><title>Parque Jurásico</title></programme>'
            f'<programme channel="{NON_CINE_CHANNEL}"><title>Parque Jurásico</title></programme></tv>'
        ).encode("utf-8")
        out = runner.normalize_styled_caps_in_epg(data)
        root = ET.fromstring(out)
        self.assertEqual(
            ["Jurassic Park", "Parque Jurásico"],
            [programme.findtext("title") for programme in root.findall("programme")],
        )

    def test_valor_del_mapa_usa_formato_de_titulo(self):
        raw = json.loads((ROOT / "data/titulos-originales.json").read_text(encoding="utf-8"))["titulos"]
        self.assertEqual("The End of Oak Street", raw["El Final De La Calle Oak"])
        root = ET.fromstring(
            f'<tv><programme channel="{CINE_CHANNEL}"><title>El Final De La Calle Oak</title></programme></tv>'
        )
        changed = runner.apply_original_movie_titles(root)
        self.assertEqual(1, changed)
        self.assertEqual("The End Of Oak Street", root.findtext("programme/title"))


if __name__ == "__main__":
    unittest.main()
