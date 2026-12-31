import json
import unittest
from pathlib import Path

import update_m3u as runner


ROOT = Path(__file__).resolve().parents[1]

ALCATEL_LISTA1 = {
    "PublicDirect.a247897d9a490d19fa633661": {
        # 2026-12-24: un canal por feed («con nombre del feed»): «AXN Chile» y «AXN Centroamérica»; 2026-12-28, nombres FTA reales «AXN Andina» y «AXN Centro».
        # 2026-12-31: el usuario fusiona los dos AXN (el de menos clones en el de más) y queda «AXN».
        "name": "AXN",
        "logo": "logos/catalogue/axnlatinamerica-us.png",
        "trial": False,
    },
    "PublicDirect.39057ce89326a34e33998e2e": {
        "name": "History Channel 2",
        "logo": "logos/catalogue/history2latinamerica-us.png",
        "trial": False,
    },
    "PublicDirect.8da65ba545fa9fd2512f9901": {
        "name": "History Latinoamérica",
        "logo": "logos/catalogue/history-channel-lam.png",
        "trial": False,
    },
    "PublicDirect.9c28a0d10a09856e98930cdc": {
        # 2026-12-26: un canal por feed: «Sony Channel Chile» y «Sony Channel Centroamérica»;
        # 2026-12-28, nombres FTA «Sony Channel Andes» y «Sony Channel Centro»; 2026-12-30,
        # el usuario los fusiona (dan lo mismo) y queda «Sony Channel» sin coletilla de feed.
        "name": "Sony Channel",
        "logo": "logos/catalogue/sonychannelandes-us.png",
        "trial": False,
    },
    "PublicDirect.376c74e4d0452f743fd2c811": {
        "name": "Sony Movies",
        "logo": "logos/catalogue/sonymovieslatinamerica-us.png",
        # 2026-10-21: definitivo para recibir guía (Claro Argentina), a pedido.
        "trial": False,
    },
    "PublicDirect.8b604de41196cd4fe991d551": {
        "name": "Studio Universal",
        "logo": "logos/catalogue/studiouniversallatinamerica-white.png",
        "trial": False,
    },
    "PublicDirect.12addda8ba8591c579cdebfa": {
        "name": "Telehit",
        "logo": "logos/catalogue/telehit-mx.png",
        "trial": False,
    },
    "PublicDirect.bf407e29eec656d628dfa2d7": {
        # 2026-12-26: un canal por feed: «Universal TV Centroamérica» y «Universal TV Colombia»;
        # 2026-12-28, nombres FTA «Universal TV América Latina» y «Universal TV América Latina Este»;
        # 2026-12-30, el usuario los fusiona (dan lo mismo) y queda «Universal TV» a secas.
        "name": "Universal TV",
        "logo": "logos/catalogue/universaltvlatinamerica-us.png",
        "trial": False,
    },
    "PublicDirect.1701b6c4abbcc431fb481536": {
        "name": "USA Network",
        "logo": "logos/catalogue/usa-network-us.svg",
        "trial": False,
    },
}

EPG_OVERRIDES = {
    "PublicDirect.39057ce89326a34e33998e2e": ("pa1", "Canal.History.2.(Panamá).pa"),
    "PublicDirect.9c28a0d10a09856e98930cdc": ("pa1", "Canal.Sony.(Panamá).pa"),
    "PublicDirect.8b604de41196cd4fe991d551": ("pa1", "Canal.Studio.Universal.(Panamá).pa"),
    "PublicDirect.12addda8ba8591c579cdebfa": ("mx1", "Canal.Telehit.mx"),
    "PublicDirect.bf407e29eec656d628dfa2d7": ("pa1", "Canal.Universal.TV.(Panamá).pa"),
    "PublicDirect.1701b6c4abbcc431fb481536": ("pa1", "Canal.USA.Network.(Panamá).pa"),
}


class AlcatelLista1Test(unittest.TestCase):
    def test_requested_channels_have_clean_names_logos_and_expected_epg_state(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = {row["tvgId"]: row for row in layout["channels"] if row.get("tvgId")}
        presentation = json.loads((ROOT / "presentation-overrides.json").read_text(encoding="utf-8"))
        epg = json.loads((ROOT / "epg-overrides.json").read_text(encoding="utf-8"))["channels"]

        for channel_id, expected in ALCATEL_LISTA1.items():
            row = rows.get(channel_id)
            if row is None or row.get("state") != "active":
                # 2026-11-13: el usuario borró Studio Universal desde la app; las bajas
                # desde la TV mandan (ver AGENTS.md) y no se re-crean sin pedido.
                continue
            with self.subTest(channel=channel_id):
                self.assertEqual("1.m3u", row["sourceList"])
                self.assertEqual("active", row["state"])
                self.assertEqual(expected["name"], row["displayName"])
                self.assertEqual(expected["name"], presentation["names"][channel_id])
                self.assertEqual(expected["logo"], row["logoPath"])
                self.assertEqual(expected["logo"], presentation["logos"][channel_id])
                self.assertTrue((ROOT / expected["logo"]).is_file())
                self.assertEqual(expected["trial"], row.get("trial", False))
                self.assertEqual(expected["trial"], channel_id in presentation["trial_m3u"])

        # 2026-10-24: guía Claro elegida con fotograma; la anterior queda de respaldo.
        # 2026-11-01 (pedido del usuario «cambiar todas las de Claro a EPG Share»): donde EPGShare
        # tiene la misma parrilla, va primero y Claro queda de respaldo.
        for channel_id, (source, source_id) in EPG_OVERRIDES.items():
            if channel_id not in epg or rows.get(channel_id, {}).get("state") != "active":
                continue
            entry = epg[channel_id]
            if channel_id == "PublicDirect.bf407e29eec656d628dfa2d7":
                # 2026-12-24 (medido desde el PC del usuario: cambios de 21:50 y 22:40 UTC): PA1 con
                # GatoTV panregional de respaldo; CO1 Universal.TV.co solo traía «Será anunciado».
                self.assertEqual(("pa1", "Canal.Universal.TV.(Panamá).pa"), (entry["source"], entry["source_id"]))
                self.assertEqual(("gatotv", "gatotv:universal_tv_panregional"),
                                 (entry["backup"]["source"], entry["backup"]["source_id"]))
                continue
            if channel_id == "PublicDirect.a247897d9a490d19fa633661":
                # 2026-12-24: AXN pasa la programación Colombia/Andes (CSI: Miami a las 20:10 UTC):
                # CO1 AXN.co con GatoTV axn_andes de respaldo; Argentina/Uruguay iban con otra serie.
                self.assertEqual(("co1", "AXN.co"), (entry["source"], entry["source_id"]))
                self.assertEqual({"source": "gatotv", "source_id": "gatotv:axn_andes"}, entry["backup"])
                continue
            if entry["source"] == "claro-guia":
                self.assertEqual({"source": source, "source_id": source_id}, entry["backup"])
            else:
                self.assertEqual("claro-guia", entry["backup"]["source"])
        sony = epg["PublicDirect.376c74e4d0452f743fd2c811"]
        self.assertEqual(("gatotv", "gatotv:sony_movies_latinoamerica"),
                         (sony["source"], sony["source_id"]))
        history = epg["PublicDirect.8da65ba545fa9fd2512f9901"]
        # 2026-11-21: parrilla de Chile (fotograma «Grandes escapes»); Colombia queda de respaldo.
        # 2026-12-24: las copias pasan el feed Colombia (El Precio de la Historia con avisos colombianos;
        # Chile anunciaba Misterios del pantano): CO1 primero, la variante en mayúsculas de respaldo.
        # 2026-12-25: PA1 Panamá es la única que acierta los dos títulos vistos (Casos insólitos y
        # Civilización perdida) con el mismo atraso de 19 min; CO1 queda de respaldo.
        self.assertEqual(("pa1", "Canal.History.(Panamá).pa"), (history["source"], history["source_id"]))
        self.assertEqual(("co1", "History.Channel.co"), (history["backup"]["source"], history["backup"]["source_id"]))
        self.assertEqual(19, history["shift_minutes"])

    def test_telehit_and_requested_rows_are_ordered_in_lista1_only(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = {row["tvgId"]: row for row in layout["channels"] if row.get("tvgId")}
        telehit_musica = rows["TelehitMusica.mx@SD"]
        telehit = rows["PublicDirect.12addda8ba8591c579cdebfa"]
        # 2026-10-21: RWND pasó al primer lugar de Música (#41) y Telehit bajó uno.
        # 2026-10-25: TNT Sports Premium (Chile) entró en Lista 1 (#30) y corrió todo +1.
        # 2026-11-04: corrido +1 por CNN en Lista 1 (18).
        # 2026-11-13: sin números fijos (ESPN Colombia entró como 41 y todo se corrió uno): basta
        # con que Telehit Música vaya justo después de Telehit.
        # 2026-12-06: «Telehit ZX» entra justo después de Telehit (pedido del usuario «zxtelehit
        # después del Telehit»), así que Telehit Música queda dos más abajo.
        # 2026-12-07: Telehit ZX volvió a respaldo (16 clones a backups.json, PR #62): Telehit
        # Música vuelve a ir justo después de Telehit.
        telehit_zx = rows["PublicDirect.c2fbb4cca191466b22cac3cf"]
        self.assertEqual("deleted", telehit_zx["state"])
        self.assertEqual(telehit["number"] + 1, telehit_musica["number"])
        # 2026-12-05: Lista 1 sin coletilla de feed (pedido del usuario).
        self.assertEqual("Telehit Música", telehit_musica["displayName"])
        # 2026-10-21: logo blanco «TELEHIT MÚSICA» (el que se usaba hasta el 20-10), a pedido.
        self.assertEqual("logos/telehit-musica-mx.png", telehit_musica["logoPath"])

        main_ids = {
            channel.tvg_id
            for channel in runner.parse_channels((ROOT / "m3u.m3u").read_text(encoding="utf-8").splitlines())
        }
        external_ids = {
            channel.tvg_id
            for channel in runner.parse_channels((ROOT / "m3u-externa.m3u").read_text(encoding="utf-8").splitlines())
        }
        active_alcatel = {
            channel_id
            for channel_id in ALCATEL_LISTA1
            if rows.get(channel_id, {}).get("state") == "active"
        }
        self.assertTrue(active_alcatel.issubset(main_ids))
        self.assertTrue(set(ALCATEL_LISTA1).isdisjoint(external_ids))
        self.assertIn("TelehitMusica.mx@SD", main_ids)
        self.assertNotIn("PublicDirect.a8ae71c151a6f81599bff876", external_ids)

    def test_telehit_musica_uses_the_former_backup_as_its_only_source(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = {row["tvgId"]: row for row in layout["channels"] if row.get("tvgId")}
        primary = rows["TelehitMusica.mx@SD"]
        backup_id = "PublicDirect.a8ae71c151a6f81599bff876"
        backup = rows[backup_id]
        self.assertNotIn("backupm3u", primary)
        self.assertEqual("1.m3u", primary["sourceList"])
        self.assertEqual("2.m3u", backup["sourceList"])
        self.assertEqual("active", primary["state"])
        self.assertEqual("deleted", backup["state"])
        self.assertIs(backup.get("trial"), True)
        self.assertEqual("Telehit Música", backup["displayName"])
        self.assertEqual("logos/catalogue/telehitmusica-mx.png", backup["logoPath"])

        canonical = {
            channel.tvg_id: channel
            for channel in runner.parse_channels(
                (ROOT / "channel-catalog.m3u").read_text(encoding="utf-8").splitlines()
            )
        }
        self.assertEqual(canonical[backup_id].url, canonical["TelehitMusica.mx@SD"].url)
        self.assertEqual("logos/telehit-musica-mx.png", primary["logoPath"])


if __name__ == "__main__":
    unittest.main()
