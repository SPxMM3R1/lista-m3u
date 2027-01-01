"""Renombres de feeds únicos tras las bajas desde la app (2027-01-01)."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RENAMES = {
    "PublicDirect.ef0023b214fe77f7918ee36f": "TNT",
    "PublicDirect.de3e91d7c885d797352686e1": "Warner Channel",
    "PublicDirect.3baff060c4b46b169d34e62e": "Universal Premiere",
    "PublicDirect.8da65ba545fa9fd2512f9901": "History",
}


class RenombresFeedsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        cls.backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        cls.active = [
            row for row in cls.layout["channels"]
            if row.get("state") == "active" and row.get("sourceList") == "1.m3u"
        ]
        cls.by_id = {row.get("tvgId"): row for row in cls.active}

    def test_nombres_sin_coletilla(self):
        for key, name in RENAMES.items():
            row = self.by_id.get(key)
            self.assertIsNotNone(row, key)
            self.assertEqual(name, row.get("displayName"), key)
            self.assertEqual(name, self.backups[key].get("display_name"), key)
        names = [row.get("displayName") for row in self.active]
        self.assertEqual(len(names), len(set(names)))

    def test_copias_con_el_nombre_nuevo(self):
        for key, name in RENAMES.items():
            entry = self.backups[key]
            for copy in entry.get("backups", []) + entry.get("papelera", []):
                self.assertEqual(name, copy.get("display_name"), copy.get("tvg_id"))

    def test_espn_mantiene_sus_feeds(self):
        espn = [row.get("displayName", "") for row in self.active if row.get("displayName", "").startswith("ESPN")]
        self.assertTrue(any("Chile" in name for name in espn))
        self.assertTrue(any("Colombia" in name for name in espn))


if __name__ == "__main__":
    unittest.main()
