"""Fusión de los dos Universal TV (2026-12-30).

Pedido del usuario: «Los 2 Universal TV lo mismo». El principal queda como
«Universal TV» (Universal TV América Latina) y Universal TV América Latina
Este pasa a respaldo.
"""
import json
import unittest
from pathlib import Path

import update_m3u
from tests.catalog_approval import approved_by_user, layout_approval_digest, live_catalog

ROOT = Path(__file__).resolve().parents[1]
UNIVERSAL = "PublicDirect.bf407e29eec656d628dfa2d7"
ESTE = "PublicDirect.58ea257f46ae089abc03d60b"
UNIVERSAL_URL = "http://177.234.218.66:8084/play/a082/index.m3u8"
ESTE_URL = "http://181.78.8.199:8000/play/a09t/index.m3u8"


class UniversalTvFusionTest(unittest.TestCase):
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
    def test_principal_has_clean_name_and_absorbed_row_is_deleted(self):
        row = self.rows[UNIVERSAL]
        absorbed = self.rows[ESTE]
        # 2026-12-30: las bajas de ESPN 2 Sur, ESPN 3 Sur 2, ESPN 2–5 Norte y ESPN Premium
        # Argentina desde la app corren cinco números.
        self.assertEqual(("active", "1.m3u", 83, "Universal TV"),
                         (row["state"], row["sourceList"], row["number"], row["displayName"]))
        self.assertEqual(("deleted", "Universal TV"),
                         (absorbed["state"], absorbed["displayName"]))
        self.assertEqual(132, absorbed["order"])
        self.assertNotIn(ESTE, self.presentation["orders"]["m3u.m3u"])
        self.assertNotIn(ESTE, self.presentation["orders"]["1.m3u"])
        self.assertIn(ESTE, self.presentation["excluded_m3u"])
        self.assertNotIn(ESTE, self.presentation["trial_m3u"])
        self.assertEqual("Universal TV", self.presentation["names"][UNIVERSAL])
        self.assertEqual("Universal TV", self.presentation["names"][ESTE])
        active = [row for row in self.layout["channels"] if row.get("state") == "active"]
        main = [row for row in active if row.get("sourceList") == "1.m3u"]
        self.assertEqual(117, len(main))
        self.assertEqual(124, len(active))
        self.assertIs(approved_by_user(self.layout), True)
        # 2026-12-30: la papelera desde la app vuelve a sellar el layout con origen «app».
        self.assertEqual("app", self.layout["approval"]["source"])
        self.assertEqual(self.layout["approval"]["sha256"], layout_approval_digest(self.layout))

    def test_principal_keeps_signal_and_guide(self):
        epg = json.loads((ROOT / "epg-overrides.json").read_text(encoding="utf-8"))["channels"]
        entry = epg[UNIVERSAL]
        self.assertEqual(("pa1", "Canal.Universal.TV.(Panamá).pa"),
                         (entry["source"], entry["source_id"]))
        self.assertEqual({"source": "gatotv", "source_id": "gatotv:universal_tv_panregional"},
                         entry["backup"])
        streams = json.loads((ROOT / "stream-overrides.json").read_text(encoding="utf-8"))["channels"]
        self.assertEqual(UNIVERSAL_URL, streams[UNIVERSAL]["url"])

    def test_absorbed_channel_is_a_backup_with_its_quality(self):
        self.assertNotIn(ESTE, self.backups)
        entry = self.backups[UNIVERSAL]
        self.assertEqual("Universal TV", entry["display_name"])
        self.assertEqual(11, len(entry["backups"]))
        self.assertTrue(all(copy["display_name"] == "Universal TV" for copy in entry["backups"]))
        copy = next(item for item in entry["backups"] if item["tvg_id"] == ESTE)
        self.assertEqual(("Lista 1", 91, ESTE_URL),
                         (copy["from_list"], copy["from_number"], copy["url"]))
        self.assertEqual({"source": "co1", "source_id": "Universal.TV.co"}, copy["guide"])
        self.assertEqual(("Series", "UNIVERSAL [IP 181.78.8.199]",
                          "logos/catalogue/universaltvlatinamerica-us.png"),
                         (copy["group"], copy["source_name"], copy["logo"]))
        self.assertTrue(copy["quality"]["ok"])
        self.assertEqual(1080, copy["quality"]["height"])
        protected = json.loads(
            (ROOT / "contracts" / "respaldos-protegidos.json").read_text(encoding="utf-8")
        )
        self.assertEqual(UNIVERSAL, protected["respaldos"][ESTE])

    @live_catalog
    def test_lists_only_publish_the_clean_universal_tv(self):
        self.assertEqual((ROOT / "1.m3u").read_bytes(), (ROOT / "m3u.m3u").read_bytes())
        for name in ("1.m3u", "m3u.m3u"):
            text = (ROOT / name).read_text(encoding="utf-8")
            channels = update_m3u.parse_channels(text.splitlines())
            self.assertEqual(117, len(channels))
            universal = [channel for channel in channels if channel.tvg_id == UNIVERSAL]
            self.assertEqual(["Universal TV"], [channel.name for channel in universal])
            self.assertEqual([UNIVERSAL_URL], [channel.url for channel in universal])
            self.assertFalse(any(channel.tvg_id == ESTE for channel in channels))
        app = json.loads((ROOT / "data" / "app-layout.json").read_text(encoding="utf-8"))
        app_ids = {row.get("tvgId") for row in app["channels"]}
        self.assertEqual(124, len(app["channels"]))
        self.assertNotIn(ESTE, app_ids)
        self.assertIn(UNIVERSAL, app_ids)


if __name__ == "__main__":
    unittest.main()
