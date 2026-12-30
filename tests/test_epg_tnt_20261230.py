"""EPG de los TNT (2026-12-30): fuentes corregidas tras comparar con la señal.

Pedido del usuario: «La EPG de los TNT esta mal». Fotogramas del 2026-12-30
mostraron que las guías anteriores no coincidían; quedan fijadas las fuentes
EPGShare que sí coincidían con TNT América Latina, TNT Argentina y TNT Series.
"""
import json
import unittest
from pathlib import Path

import update_m3u

ROOT = Path(__file__).resolve().parents[1]


class EpgTnt20261230Test(unittest.TestCase):
    def setUp(self):
        self.channels = json.loads(
            (ROOT / "epg-overrides.json").read_text(encoding="utf-8")
        )["channels"]

    def test_tnt_america_latina_uses_sv1_centroamerica(self):
        entry = self.channels["PublicDirect.ef0023b214fe77f7918ee36f"]
        self.assertEqual(("sv1", "Canal.TNT.(Centroamérica.y.Caribe).sv"),
                         (entry["source"], entry["source_id"]))
        self.assertEqual(("pa1", "Canal.TNT.(Panamá).pa"),
                         (entry["backup"]["source"], entry["backup"]["source_id"]))
        self.assertNotIn("shift_minutes", entry)
        self.assertNotEqual("claro-guia", entry["source"])

    def test_tnt_argentina_uses_ar1_with_sv1_sur_backup(self):
        entry = self.channels["PublicDirect.458bdf6e3fd3491c8bea5f6b"]
        self.assertEqual(("ar1", "Canal.TNT.(Argentina).ar"),
                         (entry["source"], entry["source_id"]))
        self.assertEqual(("sv1", "Canal.TNT.(Sur).sv"),
                         (entry["backup"]["source"], entry["backup"]["source_id"]))
        self.assertNotIn("shift_minutes", entry)

    def test_tnt_series_uses_pa1_panama(self):
        entry = self.channels["PublicDirect.1e188ecfa187cff642af518c"]
        self.assertEqual(("pa1", "Canal.TNT.Series.(Panamá).pa"),
                         (entry["source"], entry["source_id"]))
        self.assertNotIn("backup", entry)
        self.assertNotIn("shift_minutes", entry)

    def test_all_sources_exist_in_the_epg_catalog(self):
        for key in ("PublicDirect.ef0023b214fe77f7918ee36f",
                    "PublicDirect.458bdf6e3fd3491c8bea5f6b",
                    "PublicDirect.1e188ecfa187cff642af518c"):
            entry = self.channels[key]
            self.assertIn(entry["source"], update_m3u.EPG_SOURCES)
            if "backup" in entry:
                self.assertIn(entry["backup"]["source"], update_m3u.EPG_SOURCES)


if __name__ == "__main__":
    unittest.main()
