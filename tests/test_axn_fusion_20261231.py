"""Fusión de los dos AXN (2026-12-31).

Pedido del usuario: «Fusiona Los AXN (el con menos clones al con mas) Y sacale la
coletilla del feed». AXN Andina (más clones) queda como «AXN» y absorbe a AXN Centro
(menos clones), que pasa a respaldo con sus 6 copias.
"""

import json
import unittest
from pathlib import Path

import update_m3u
from tests.catalog_approval import approved_by_user, layout_approval_digest, live_catalog

ROOT = Path(__file__).resolve().parents[1]
AXN = "PublicDirect.a247897d9a490d19fa633661"
CENTRO = "PublicDirect.5a22443a3f672adf92312ddb"
AXN_URL = "http://177.234.218.66:8084/play/a07m/index.m3u8"
CENTRO_URL = "http://138.59.177.78:9999/play/a085/index.m3u8"
CENTRO_BACKUPS = [
    "PublicDirect.1971fdca894c0a019307d380",
    "PublicDirect.a88c1367b44959250b3ef9a3",
    "Nuevo.7e66a3f1eeaa1b0b",
    "Nuevo.46f5997062a7a923",
    "Nuevo.0035a5ea801432c2",
    "PublicDirect.6c7843beeb22637e936546fc",
]


class AxnFusionTest(unittest.TestCase):
    def setUp(self):
        self.layout = json.loads(
            (ROOT / "data" / "channel-editor-layout.json").read_text(encoding="utf-8")
        )
        self.rows = {row.get("tvgId"): row for row in self.layout["channels"] if row.get("tvgId")}
        self.backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        self.presentation = json.loads(
            (ROOT / "presentation-overrides.json").read_text(encoding="utf-8")
        )

    @live_catalog
    def test_principal_is_clean_and_absorbed_row_is_deleted(self):
        row = self.rows[AXN]
        absorbed = self.rows[CENTRO]
        self.assertEqual(("active", "1.m3u", 80, "AXN"),
                         (row["state"], row["sourceList"], row["number"], row["displayName"]))
        self.assertEqual(("deleted", "AXN"),
                         (absorbed["state"], absorbed["displayName"]))
        self.assertNotIn("trial", absorbed)
        for channel_id in (AXN, CENTRO):
            self.assertNotIn(channel_id, self.presentation["trial_m3u"])
            self.assertEqual("AXN", self.presentation["names"][channel_id])
        for playlist in ("1.m3u", "m3u.m3u"):
            self.assertNotIn(CENTRO, self.presentation["orders"][playlist])
            self.assertIn(AXN, self.presentation["orders"][playlist])
        self.assertIn(CENTRO, self.presentation["excluded_m3u"])
        active = [row for row in self.layout["channels"] if row.get("state") == "active"]
        main = [row for row in active if row.get("sourceList") == "1.m3u"]
        self.assertEqual((122, 116), (len(active), len(main)))
        app = json.loads((ROOT / "data" / "app-layout.json").read_text(encoding="utf-8"))
        self.assertEqual(122, len(app["channels"]))
        self.assertIs(approved_by_user(self.layout), True)
        self.assertEqual("chat", self.layout["approval"]["source"])
        self.assertEqual(self.layout["approval"]["sha256"],
                         layout_approval_digest(self.layout))

    def test_principal_keeps_signal_and_guide(self):
        epg = json.loads((ROOT / "epg-overrides.json").read_text(encoding="utf-8"))["channels"]
        entry = epg[AXN]
        self.assertEqual(("co1", "AXN.co"), (entry["source"], entry["source_id"]))
        self.assertEqual({"source": "gatotv", "source_id": "gatotv:axn_andes"},
                         entry["backup"])

    def test_absorbed_channel_is_a_backup_with_its_quality(self):
        self.assertNotIn(CENTRO, self.backups)
        entry = self.backups[AXN]
        self.assertEqual("AXN", entry["display_name"])
        self.assertEqual(24, len(entry["backups"]))
        self.assertEqual(3, len(entry["papelera"]))
        self.assertTrue(all(copy["display_name"] == "AXN"
                            for copy in entry["backups"] + entry["papelera"]))
        copy = next(item for item in entry["backups"] if item["tvg_id"] == CENTRO)
        self.assertEqual(("Lista 1", 81, CENTRO_URL),
                         (copy["from_list"], copy["from_number"], copy["url"]))
        self.assertEqual({"source": "co1", "source_id": "AXN.co"}, copy["guide"])
        self.assertEqual(("Series", "AXN-IXP [IP 138.59.177.78]"),
                         (copy["group"], copy["source_name"]))
        self.assertTrue(copy["quality"]["ok"])
        self.assertEqual(1080, copy["quality"]["height"])

    def test_former_centro_backups_are_migrated(self):
        copies = {item["tvg_id"]: item for item in self.backups[AXN]["backups"]}
        self.assertEqual(24, len(copies))
        for channel_id in CENTRO_BACKUPS:
            with self.subTest(channel=channel_id):
                self.assertIn(channel_id, copies)
                self.assertEqual("AXN", copies[channel_id]["display_name"])
        protected = json.loads(
            (ROOT / "contracts" / "respaldos-protegidos.json").read_text(encoding="utf-8")
        )["respaldos"]
        for channel_id in [CENTRO] + CENTRO_BACKUPS:
            with self.subTest(protected=channel_id):
                self.assertEqual(AXN, protected[channel_id])

    def test_removed_from_trial_epg_and_l2_map(self):
        self.assertNotIn(CENTRO, update_m3u.EPG_TRIAL_GUIDE_IDS)
        l2_map = json.loads((ROOT / "epg-l2-map.json").read_text(encoding="utf-8"))
        self.assertNotIn(CENTRO, l2_map["channels"])
        self.assertEqual(len(l2_map["channels"]), l2_map["count"])
        self.assertEqual(sum(l2_map["bySource"].values()), l2_map["count"])

    @live_catalog
    def test_published_lists_only_publish_the_clean_axn(self):
        self.assertEqual((ROOT / "1.m3u").read_bytes(), (ROOT / "m3u.m3u").read_bytes())
        for name in ("1.m3u", "m3u.m3u"):
            channels = update_m3u.parse_channels(
                (ROOT / name).read_text(encoding="utf-8").splitlines()
            )
            published = [c for c in channels if c.tvg_id in (AXN, CENTRO) or c.name.upper() == "AXN"]
            self.assertEqual([("AXN", AXN, AXN_URL)],
                             [(c.name, c.tvg_id, c.url) for c in published])


if __name__ == "__main__":
    unittest.main()
