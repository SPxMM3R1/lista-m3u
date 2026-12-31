"""Regresiones del 2026-12-30: feed alemán de XITE Hits y Pluto como respaldo de Qello.

Pedido del usuario: «y el 125 es clon del 122» y «Los cambios de canales como stingray
clone y xite no los publicaste?». El 2026-12-30 Pluto TV Shows por Stingray quedó como
respaldo de Qello Concerts y la app lo mandó a papelera; el bloque de adultos ocupa
119–124.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import update_m3u  # noqa: E402
from tests.catalog_approval import approved_by_user, layout_approval_digest, live_catalog  # noqa: E402

XITE_ID = "XITEHits.nl@Germany"
XITE_URL = (
    "https://xite-samsung-de-tsv2-g31rd.amagi.tv/"
    "playlist/xiteaaaaa-xite-samsung-de/playlist.m3u8"
)
PLUTO_ID = "IPTVOrg.PlutoTVShowsporStingray.us-BR"
ZENLIFE_ID = "IPTVOrg.ZenLIFEbyStingray.ca-HD"
QELLO_ID = "QelloConcertsbyStingray.ca"


class XiteHitsSamsungDeTest(unittest.TestCase):
    def test_override_and_fallback_point_to_samsung_germany(self):
        overrides = json.loads((ROOT / "stream-overrides.json").read_text(encoding="utf-8"))
        self.assertEqual(XITE_URL, overrides["channels"][XITE_ID]["url"])
        self.assertEqual([XITE_URL], update_m3u.KNOWN_STREAM_FALLBACKS["XITE Hits Germany"])
        self.assertNotIn("samsunguk", json.dumps(overrides, ensure_ascii=False))

    @live_catalog
    def test_published_list_one_uses_the_new_feed(self):
        for name in ("1.m3u", "m3u.m3u"):
            text = (ROOT / name).read_text(encoding="utf-8")
            channels = update_m3u.parse_channels(text.splitlines())
            xite = next(channel for channel in channels if channel.tvg_id == XITE_ID)
            self.assertEqual(XITE_URL, xite.url)
        self.assertEqual((ROOT / "1.m3u").read_bytes(), (ROOT / "m3u.m3u").read_bytes())


@live_catalog
class QelloPlutoBackupTest(unittest.TestCase):
    def setUp(self):
        self.layout = json.loads(
            (ROOT / "data" / "channel-editor-layout.json").read_text(encoding="utf-8")
        )
        self.rows = {row.get("tvgId"): row for row in self.layout["channels"] if row.get("tvgId")}
        self.backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        self.presentation = json.loads(
            (ROOT / "presentation-overrides.json").read_text(encoding="utf-8")
        )

    def test_pluto_is_a_backup_of_qello_and_not_a_list_two_principal(self):
        self.assertNotIn(PLUTO_ID, self.backups)
        qello = self.backups[QELLO_ID]
        # 2026-12-30: al fusionar Sony Channel y Universal TV, Qello pasa de 122 a 120; las
        # bajas de ESPN 2 Sur, ESPN 3 Sur 2, ESPN 2–5 Norte y ESPN Premium Argentina lo
        # corren cinco más, hasta 113.
        self.assertEqual(("Qello Concerts by Stingray", "Lista 1", 113),
                         (qello["display_name"], qello["list"], qello["number"]))
        copy = next(item for item in qello["backups"] if item["tvg_id"] == PLUTO_ID)
        self.assertEqual(("Lista 2", 127, "https://jmp2.uk/plu-604b91e0692f770007d9f33f.m3u8"),
                         (copy["from_list"], copy["from_number"], copy["url"]))
        self.assertEqual({"source": "pluto", "source_id": "604b91e0692f770007d9f33f"},
                         copy["guide"])

    def test_pluto_leaves_list_two_and_layout_is_sealed(self):
        pluto = self.rows[PLUTO_ID]
        self.assertEqual("deleted", pluto["state"])
        self.assertEqual("2.m3u", pluto["sourceList"])
        active = [row for row in self.layout["channels"] if row.get("state") == "active"]
        self.assertEqual(124, len(active))
        self.assertEqual(list(range(1, 125)), sorted(row["number"] for row in active))
        self.assertEqual(118, self.rows[ZENLIFE_ID]["number"])
        self.assertTrue(approved_by_user(self.layout))
        self.assertEqual(self.layout["approval"]["sha256"],
                         layout_approval_digest(self.layout))
        # 2026-12-30: la papelera desde la app vuelve a sellar el layout con origen «app».
        self.assertEqual("app", self.layout["approval"]["source"])

    def test_list_two_publishes_zenlife_and_hidden_adult_block(self):
        adults = [
            "Nuevo.79a391565ad5b1b3",
            "Nuevo.62093e8d093825b5",
            "Nuevo.2a20506aaa2c92c9",
            "Nuevo.c058f11415ba4acc",
            "Nuevo.af751bd93099949f",
            "Nuevo.e1fd31b92ecbad0c",
        ]
        for name in ("2.m3u", "m3u-externa.m3u"):
            text = (ROOT / name).read_text(encoding="utf-8")
            identities = [
                channel.tvg_id
                for channel in update_m3u.parse_channels(text.splitlines())
            ]
            self.assertEqual(adults + [ZENLIFE_ID], identities)
        self.assertEqual([ZENLIFE_ID], self.presentation["orders"]["2.m3u"])
        self.assertEqual([ZENLIFE_ID], self.presentation["orders"]["m3u-externa.m3u"])
        self.assertIn(PLUTO_ID, self.presentation["excluded_m3u"])
        app = json.loads((ROOT / "data" / "app-layout.json").read_text(encoding="utf-8"))
        self.assertNotIn(PLUTO_ID, {row.get("tvgId") for row in app["channels"]})


if __name__ == "__main__":
    unittest.main()
