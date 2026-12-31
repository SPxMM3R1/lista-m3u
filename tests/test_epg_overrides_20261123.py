"""Cobertura EPG del 2026-11-23: Red Bull World, NTV y Stingray iConcerts.

Actualizado el 2026-12-30: iConcerts usa PT1 sin desfase (se quitó el +60).

Pedido del usuario: «Revisa la programación de ambas listas, 1 por 1. No puede
quedar ningún canal sin programación, eso es imperativo». Las tres entradas
quedan declaradas en ``epg-overrides.json`` con una fuente real y un respaldo
verificado; no se inventa programación.
"""
import json
from pathlib import Path
import unittest

import update_m3u
from tests.catalog_approval import live_catalog


class EpgOverrides20261123Test(unittest.TestCase):
    def setUp(self):
        self.channels = json.loads(
            Path(update_m3u.EPG_OVERRIDES_PATH).read_text(encoding="utf-8")
        )["channels"]

    def test_red_bull_world_falls_back_to_cz1(self):
        entry = self.channels["RedBullWorldEnglish.int"]
        self.assertEqual(("cz1", "Red.Bull.TV.cz"),
                         (entry["source"], entry["source_id"]))

    def test_ntv_claro_guide_is_primary_and_covers_the_gap(self):
        entry = self.channels["45"]
        self.assertEqual(("claro-guia", "claro:chile:908362", True),
                         (entry["source"], entry["source_id"], entry.get("primary")))

    def test_stingray_iconcerts_uses_pt1_without_shift(self):
        entry = self.channels["PublicDirect.650a768cd537cb17d491e369"]
        self.assertEqual(("pt1", "Stingray.iConcerts.HD.pt"),
                         (entry["source"], entry["source_id"]))
        self.assertNotIn("shift_minutes", entry)

    def test_espn_premium_chile_uses_gatotv_chile(self):
        entry = self.channels["PublicDirect.9cd6da14085f95bfe651ca1e"]
        self.assertEqual(("gatotv", "gatotv:espn_premium_chile"),
                         (entry["source"], entry["source_id"]))

    def test_espn_premium_argentina_uses_claro_argentina(self):
        entry = self.channels["IPTVOrg.ESPNPremium.ar-HD"]
        self.assertEqual(("claro-guia", "claro:argentina:888160"),
                         (entry["source"], entry["source_id"]))

    @live_catalog
    def test_trial_channels_with_country_guide_enter_epg_scope(self):
        scope = {channel.tvg_id for channel in update_m3u.main_playlist_channels()}
        self.assertIn("PublicDirect.9cd6da14085f95bfe651ca1e", scope)
        # 2026-12-30: la app manda ESPN Premium Argentina a papelera; ya no entra al alcance.
        self.assertNotIn("IPTVOrg.ESPNPremium.ar-HD", scope)
        # 2026-12-01: ESPN 8 The Ocho entra a Lista 1 (sin guía todavía).
        # 2026-12-02: Sky Sports Main Event UHD Reino Unido salió de Lista 1 por papelera desde la app.
        # 2026-12-07: 5 clones pasan a respaldo (PR #62), entran 4 bases Z (PR #63) y salen 5 XITE
        # sin feed propio (PR #64).
        # 2026-12-08: M1 y M2 pasan a canales recuperables (PR #75). Vuelven los 5 TvVoo
        # (Sky Sports Main Event, TNT Sports 3 y 4, DAZN F1, Eurosport 2) que el PR #62 había
        # sacado de orders por error.
        # 2026-12-13: sin total fijo. La papelera desde la app saca canales de Lista 1 cuando
        # quiere (XITE Rock x Metal el 2026-12-12) y un número fijo botaba el runner de 6 h y el
        # editor web hasta que alguien lo corregía a mano.
        self.assertGreaterEqual(len(scope), 90)


if __name__ == "__main__":
    unittest.main()
