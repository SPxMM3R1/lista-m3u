"""Guía de DHE (Lista 1): Claro Colombia manda sobre EPGShare (2026-12-28).

La señal de DHE emitía «7500» (secuestro del vuelo Berlín–París) de 18:15 a 19:50
(hora de Chile) del 2026-12-28, pero EPGShare CO1/CL/EC1/PA1/UY1 y GatoTV publicaban
«2030» en ese bloque. Claro Colombia (DHE HD, 778928) y mi.tv traen «7500» a la misma
hora, y Claro coincide con EPGShare en el resto de la parrilla (Hancock 19:50,
Amigos con ventaja 21:30, Nuestro video prohibido 23:10).
"""

import json
from pathlib import Path
import unittest

import update_m3u

ROOT = Path(__file__).resolve().parents[1]
DHE = "PublicDirect.4d0e0db3fdae2beb2450408b"
DHE_B_PAPELERA = "PublicDirect.bf206adce05fce9ef95b62d1"


class DheEpgTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.overrides = json.loads(
            (ROOT / "epg-overrides.json").read_text(encoding="utf-8")
        )["channels"]
        cls.l2_map = json.loads(
            (ROOT / "epg-l2-map.json").read_text(encoding="utf-8")
        )
        update_m3u.apply_epg_overrides()

    def test_override_uses_claro_colombia_with_epgshare_backup(self):
        entry = self.overrides[DHE]
        self.assertEqual(
            ("claro-guia", "claro:colombia:778928"),
            (entry["source"], entry["source_id"]),
        )
        self.assertEqual(
            {"source": "co1", "source_id": "DHE.HD.co"},
            entry["backup"],
        )
        self.assertEqual(("colombia", "778928"), update_m3u.CLARO_GUIDE_CHANNELS[DHE])
        self.assertEqual(("co1", "DHE.HD.co"), update_m3u.EPGSHARE_BACKUP_CHANNELS[DHE])

    def test_claro_colombia_goes_before_epgshare_in_the_chain(self):
        chain = update_m3u.epg_source_chain(DHE)
        self.assertEqual(("claro-guia", "claro:colombia:778928"), chain[0])
        self.assertEqual(("co1", "DHE.HD.co"), chain[1])
        self.assertIn(("cl", "Canal.DHE.cl"), chain)
        self.assertLess(chain.index(("co1", "DHE.HD.co")),
                        chain.index(("cl", "Canal.DHE.cl")))
        self.assertEqual((update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, DHE), chain[-1])

    def test_active_lista1_dhe_no_longer_keeps_the_old_lista2_mapping(self):
        self.assertNotIn(DHE, self.l2_map["channels"])
        # La copia DHE B sigue en la papelera y conserva su propio mapeo.
        self.assertEqual(
            ("co1", "DHE.HD.co"),
            (
                self.l2_map["channels"][DHE_B_PAPELERA]["source"],
                self.l2_map["channels"][DHE_B_PAPELERA]["source_id"],
            ),
        )
        self.assertEqual(len(self.l2_map["channels"]), self.l2_map["count"])
        self.assertEqual(sum(self.l2_map["bySource"].values()), self.l2_map["count"])


if __name__ == "__main__":
    unittest.main()
