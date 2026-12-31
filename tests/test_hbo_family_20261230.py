"""HBO Family: variante Este (2026-12-30).

La señal emite «Cómo entrenar a tu dragón 3» de 22:01 a 23:49 CL, como Claro Colombia
792165 y EPGShare CO1/UY1. GatoTV/AR1 traen la variante Latinoamérica/Oeste con
«Dolittle» y no coinciden.
"""

import json
import unittest
from pathlib import Path

import update_m3u

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = "PublicDirect.c9a179f36540c93c7e6a67b6"


class HboFamilyGuideTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        update_m3u.apply_epg_overrides()

    def test_uses_claro_colombia_with_east_backups(self):
        self.assertEqual(
            ("claro-guia", "claro:colombia:792165"),
            update_m3u.EPG_PROGRAMME_SOURCES[CHANNEL],
        )
        self.assertEqual(
            ("co1", "HBO.Family.co"),
            update_m3u.EPGSHARE_BACKUP_CHANNELS[CHANNEL],
        )
        self.assertEqual(
            [("uy1", "[HBOFAME].HBO.Family.uy")],
            update_m3u.EPG_EXTRA_BACKUP_CHANNELS[CHANNEL],
        )
        chain = update_m3u.epg_source_chain(CHANNEL)
        self.assertEqual(
            [
                ("claro-guia", "claro:colombia:792165"),
                ("co1", "HBO.Family.co"),
                ("uy1", "[HBOFAME].HBO.Family.uy"),
                (update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, CHANNEL),
            ],
            chain,
        )
        self.assertNotIn(("gatotv", "gatotv:hbo_family_latinoamerica"), chain)
        self.assertNotIn(("ar1", "Canal.HBO.Family.Latinoamérica.ar"), chain)

    def test_not_left_in_lista2_map_or_gatotv(self):
        mapping = json.loads(
            (ROOT / "epg-l2-map.json").read_text(encoding="utf-8")
        )["channels"]
        self.assertNotIn(CHANNEL, mapping)
        self.assertNotIn(CHANNEL, update_m3u.GATOTV_CHANNELS)

    def test_backups_metadata_uses_claro_guide(self):
        entry = json.loads(
            (ROOT / "backups.json").read_text(encoding="utf-8")
        )["channels"][CHANNEL]
        expected = {"source": "claro-guia", "source_id": "claro:colombia:792165"}
        self.assertEqual(expected, entry["guide"])
        self.assertNotIn("hbo_family_latinoamerica", json.dumps(entry))
        children = list(entry.get("backups", [])) + list(entry.get("papelera", []))
        for item in children:
            if "guide" in item:
                self.assertEqual(expected, item["guide"])


if __name__ == "__main__":
    unittest.main()
