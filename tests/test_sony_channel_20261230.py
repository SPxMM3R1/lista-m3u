"""Fusión de los dos Sony Channel (2026-12-30).

Pedido del usuario: «Los 2 Sony Channel dan lo mismo, fusionaos y eliina la
coletilla del feed». El principal queda como «Sony Channel» (Sony Channel
Andes) y Sony Channel Centro pasa a respaldo.
"""
import json
import unittest
from pathlib import Path

import update_m3u
from tests.catalog_approval import approved_by_user, layout_approval_digest, live_catalog

ROOT = Path(__file__).resolve().parents[1]
SONY = "PublicDirect.9c28a0d10a09856e98930cdc"
CENTRO = "PublicDirect.d00547e43ee6a8657892ecf3"
CENTRO_URL = "http://187.245.231.226:8000/play/a0oc/index.m3u8"


class SonyChannelFusionTest(unittest.TestCase):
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
        row = self.rows[SONY]
        absorbed = self.rows[CENTRO]
        self.assertEqual(("active", "1.m3u", "Sony Channel"),
                         (row["state"], row["sourceList"], row["displayName"]))
        self.assertEqual(("deleted", "Sony Channel"), (absorbed["state"], absorbed["displayName"]))
        self.assertNotIn(CENTRO, self.presentation["orders"]["m3u.m3u"])
        self.assertNotIn(CENTRO, self.presentation["orders"]["1.m3u"])
        self.assertIn(CENTRO, self.presentation["excluded_m3u"])
        self.assertNotIn(CENTRO, self.presentation["trial_m3u"])
        self.assertEqual("Sony Channel", self.presentation["names"][SONY])
        active = [row for row in self.layout["channels"] if row.get("state") == "active"]
        main = [row for row in active if row.get("sourceList") == "1.m3u"]
        # 2026-12-30: las bajas de ESPN 2 Sur, ESPN 3 Sur 2, ESPN 2–5 Norte y ESPN Premium
        # Argentina desde la app dejan Lista 1 en 117 y el total activo en 124 (7 en Lista 2).
        self.assertEqual(117, len(main))
        self.assertEqual(124, len(active))
        self.assertIs(approved_by_user(self.layout), True)
        # 2026-12-30: la papelera desde la app vuelve a sellar el layout con origen «app».
        self.assertEqual("app", self.layout["approval"]["source"])
        self.assertEqual(self.layout["approval"]["sha256"], layout_approval_digest(self.layout))

    def test_absorbed_channel_is_a_backup_with_its_quality(self):
        self.assertNotIn(CENTRO, self.backups)
        entry = self.backups[SONY]
        self.assertEqual("Sony Channel", entry["display_name"])
        copy = next(item for item in entry["backups"] if item["tvg_id"] == CENTRO)
        self.assertEqual(("Lista 1", 90, CENTRO_URL),
                         (copy["from_list"], copy["from_number"], copy["url"]))
        self.assertEqual({"source": "pa1", "source_id": "Canal.Sony.(Panamá).pa"}, copy["guide"])
        self.assertEqual(("Series", "SONY HD [IP 187.245.231.226]"),
                         (copy["group"], copy["source_name"]))
        self.assertTrue(copy["quality"]["ok"])
        self.assertEqual(1080, copy["quality"]["height"])
        protected = json.loads(
            (ROOT / "contracts" / "respaldos-protegidos.json").read_text(encoding="utf-8")
        )
        self.assertEqual(SONY, protected["respaldos"][CENTRO])

    @live_catalog
    def test_lists_only_publish_the_clean_sony_channel(self):
        self.assertEqual((ROOT / "1.m3u").read_bytes(), (ROOT / "m3u.m3u").read_bytes())
        for name in ("1.m3u", "m3u.m3u"):
            text = (ROOT / name).read_text(encoding="utf-8")
            channels = update_m3u.parse_channels(text.splitlines())
            self.assertEqual(117, len(channels))
            sony = [channel for channel in channels if channel.tvg_id == SONY]
            self.assertEqual(["Sony Channel"], [channel.name for channel in sony])
            self.assertFalse(any(channel.tvg_id == CENTRO for channel in channels))
        app = json.loads((ROOT / "data" / "app-layout.json").read_text(encoding="utf-8"))
        app_ids = {row.get("tvgId") for row in app["channels"]}
        self.assertNotIn(CENTRO, app_ids)
        self.assertIn(SONY, app_ids)


if __name__ == "__main__":
    unittest.main()
