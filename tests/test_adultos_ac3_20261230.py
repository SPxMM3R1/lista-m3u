"""Adultos del escaneo AC3 a Lista 2 (2026-12-30).

Pedido del usuario: «Esas se incluyeron? si no ponlas en lista 2, con la etiqueta
correcta para que queden ocultos a menos que la app las desbloquee». Son las seis
señales adultas del escaneo AC3/5.1 del 2026-12-28 que no estaban publicadas.
"""
import json
import unittest
from pathlib import Path

import update_m3u
from tests.catalog_approval import live_catalog

ROOT = Path(__file__).resolve().parents[1]
ZENLIFE = "IPTVOrg.ZenLIFEbyStingray.ca-HD"
LOGO_BASE = "https://raw.githubusercontent.com/SPxMM3R1/lista-m3u/main/"

ESPERADOS = [
    # 2026-12-30: las bajas de ESPN 2 Sur, ESPN 3 Sur 2, ESPN 2–5 Norte y ESPN Premium
    # Argentina desde la app corren el bloque cinco números: queda en 119–124.
    {
        "tvg_id": "Nuevo.79a391565ad5b1b3",
        "nombre": "Playboy",
        "url": "http://181.78.106.127:5000/play/a0oo/index.m3u8",
        "logo": "logos/lista2/45698fbc3e27.png",
        "numero": 119,
    },
    {
        "tvg_id": "Nuevo.62093e8d093825b5",
        "nombre": "Playboy",
        "url": "http://138.59.177.78:9999/play/a0bu/index.m3u8",
        "logo": "logos/lista2/45698fbc3e27.png",
        "numero": 120,
    },
    {
        "tvg_id": "Nuevo.2a20506aaa2c92c9",
        "nombre": "PlayBoy Latino",
        "url": "http://138.59.177.78:9999/play/a0ak/index.m3u8",
        "logo": "logos/lista2/texto-playboy-latino.png",
        "numero": 121,
    },
    {
        "tvg_id": "Nuevo.c058f11415ba4acc",
        "nombre": "SexTream",
        "url": "http://138.59.177.78:9999/play/a0aj/index.m3u8",
        "logo": "logos/lista2/texto-sextream.png",
        "numero": 122,
    },
    {
        "tvg_id": "Nuevo.af751bd93099949f",
        "nombre": "VENUS",
        "url": "http://181.78.106.127:5000/play/a0so/index.m3u8",
        "logo": "logos/lista2/eb4a659dba75.png",
        "numero": 123,
    },
    {
        "tvg_id": "Nuevo.e1fd31b92ecbad0c",
        "nombre": "VENUS",
        "url": "http://138.59.177.78:9999/play/a0dj/index.m3u8",
        "logo": "logos/lista2/eb4a659dba75.png",
        "numero": 124,
    },
]
IDS = [item["tvg_id"] for item in ESPERADOS]


@live_catalog
class AdultosAc3Lista2Test(unittest.TestCase):
    def setUp(self):
        self.layout = json.loads(
            (ROOT / "data" / "channel-editor-layout.json").read_text(encoding="utf-8")
        )
        self.rows = {row.get("tvgId"): row for row in self.layout["channels"] if row.get("tvgId")}
        self.adultos = json.loads((ROOT / "adultos.json").read_text(encoding="utf-8"))
        self.backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        self.presentation = json.loads(
            (ROOT / "presentation-overrides.json").read_text(encoding="utf-8")
        )
        block_lines = (ROOT / "data" / "lista2-nuevas.m3u").read_text(encoding="utf-8-sig").splitlines()
        self.block_lines = block_lines
        self.block_records = {}
        for index, line in enumerate(block_lines):
            if line.startswith("#EXTINF") and 'tvg-id="' in line:
                channel_id = line.split('tvg-id="', 1)[1].split('"', 1)[0]
                self.block_records[channel_id] = (line, block_lines[index + 1])

    def test_block_rows_have_adult_label_logo_and_url(self):
        self.assertEqual(IDS, list(self.block_records))
        for item in ESPERADOS:
            with self.subTest(channel=item["tvg_id"]):
                info, url = self.block_records[item["tvg_id"]]
                self.assertIn('group-title="Adultos"', info)
                self.assertIn('x-vibem3u-block="nuevas"', info)
                self.assertIn(f'tvg-name="{item["nombre"]}"', info)
                self.assertTrue(info.endswith(f',{item["nombre"]}'))
                self.assertIn(f'tvg-logo="{LOGO_BASE}{item["logo"]}"', info)
                self.assertEqual(item["url"], url)
                self.assertTrue((ROOT / item["logo"]).is_file())

    def test_layout_and_backups_entries_are_active_and_complete(self):
        for item in ESPERADOS:
            with self.subTest(channel=item["tvg_id"]):
                row = self.rows[item["tvg_id"]]
                self.assertEqual(("active", "2.m3u", "Adultos", item["nombre"], item["numero"]),
                                 (row["state"], row["sourceList"], row["group"],
                                  row["displayName"], row["number"]))
                self.assertEqual(item["logo"], row["logoPath"])
                self.assertEqual(item["logo"], row["logoOverride"])
                entry = self.backups[item["tvg_id"]]
                self.assertEqual(("Lista 2", item["numero"], "Adultos", item["nombre"]),
                                 (entry["list"], entry["number"], entry["group"], entry["display_name"]))
                self.assertEqual([], entry["backups"])

    def test_adultos_json_hides_all_six(self):
        channels = self.adultos["channels"]
        self.assertEqual(sorted(channels), channels)
        self.assertEqual(len(channels), len(set(channels)))
        for channel_id in IDS:
            self.assertIn(channel_id, channels)
        self.assertEqual("2026-12-30", self.adultos["updated"])

    def test_layout_counts_and_presentation_keep_block_out_of_orders(self):
        active = [row for row in self.layout["channels"] if row.get("state") == "active"]
        main = [row for row in active if row.get("sourceList") == "1.m3u"]
        external = [row for row in active if row.get("sourceList") == "2.m3u"]
        # 2026-12-30: la app manda a papelera ESPN 2 Sur y ESPN 3 Sur 2 y, más tarde,
        # ESPN 2–5 Norte y ESPN Premium Argentina (Lista 1: 124 → 117; activos: 131 → 124);
        # el bloque de adultos conserva sus 6 filas al final.
        self.assertEqual((124, 117, 7), (len(active), len(main), len(external)))
        self.assertEqual(list(range(1, 125)), sorted(row["number"] for row in active))
        for channel_id in IDS:
            self.assertNotIn(channel_id, self.presentation["orders"]["2.m3u"])
            self.assertNotIn(channel_id, self.presentation["orders"]["m3u-externa.m3u"])
            self.assertNotIn(channel_id, self.presentation["excluded_m3u"])
            self.assertNotIn(channel_id, self.presentation["trial_m3u"])
        self.assertEqual([ZENLIFE], self.presentation["orders"]["2.m3u"])

    def test_published_lists_have_the_hidden_adult_group(self):
        self.assertEqual((ROOT / "2.m3u").read_bytes(), (ROOT / "m3u-externa.m3u").read_bytes())
        for name in ("2.m3u", "m3u-externa.m3u"):
            channels = update_m3u.parse_channels(
                (ROOT / name).read_text(encoding="utf-8").splitlines()
            )
            self.assertEqual(IDS + [ZENLIFE], [channel.tvg_id for channel in channels])
            adults = [channel for channel in channels if channel.tvg_id in IDS]
            self.assertEqual(IDS, [channel.tvg_id for channel in adults])
            for channel in adults:
                self.assertEqual("Adultos", channel.group)
        main_ids = {
            channel.tvg_id
            for channel in update_m3u.parse_channels(
                (ROOT / "m3u.m3u").read_text(encoding="utf-8").splitlines()
            )
        }
        self.assertTrue(set(IDS).isdisjoint(main_ids))
        app = json.loads((ROOT / "data" / "app-layout.json").read_text(encoding="utf-8"))
        self.assertEqual(124, len(app["channels"]))
        app_rows = {row.get("tvgId"): row for row in app["channels"]}
        for channel_id in IDS:
            self.assertEqual("Adultos", app_rows[channel_id]["group"])


if __name__ == "__main__":
    unittest.main()
