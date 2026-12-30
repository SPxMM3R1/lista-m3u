"""Guías de ESPN: ESPN 6 y ESPN 7 vuelven a CO1 (2026-12-30).

Pedido del usuario: «Los ESPN Tienen mal la programacion, haz un analisis paso a
paso, de calidad de la informacion». El directo de ESPN 6 mostraba el compacto
Bayern-PSG / PSG-Arsenal y el de ESPN 7, Wimbledon; las guías UY1 que se habían
puesto el 2026-11-01 (ESPN.6.HD.uy y ESPN.7.HD.uy) anunciaban US Open/Moto2 y no
correspondían a esas señales. Zapping Chile queda solo para los feeds de Chile.
"""
import unittest

import update_m3u

ESPN6 = "ESPN7.co@Direct181"
ESPN7 = "PublicDirect.ac1fca2303c88b6a69359958"
ESPN_CHILE = "ESPN.co@Direct181"
ESPN2_CHILE = "PublicDirect.42095e66e7aa9b52a50125ae"
ESPN3_SUR = "WinSports.co@Direct181"
ESPN4_AL = "ESPN4.co@Direct181"
ESPN5_CHILE = "WinPlusFutbol.co@Direct181"


class EspnEpgSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        update_m3u.apply_epg_overrides()

    def test_espn6_and_7_use_the_co1_guides(self):
        chain6 = update_m3u.epg_source_chain(ESPN6)
        chain7 = update_m3u.epg_source_chain(ESPN7)
        self.assertEqual(("co1", "ESPN.6.HD.co"), chain6[0])
        self.assertEqual(
            ("sv1", "Canal.ESPN.6.(Centroamérica.y.República.Dominicana).sv"),
            chain6[1],
        )
        self.assertEqual(("co1", "ESPN.7.HD.co"), chain7[0])
        self.assertEqual(("claro-guia", "claro:paraguay:953254"), chain7[1])
        for chain, old in ((chain6, ("uy1", "ESPN.6.HD.uy")),
                           (chain7, ("uy1", "ESPN.7.HD.uy"))):
            self.assertNotIn(old, chain)
            self.assertNotIn(("uy1", "ESPN.6.HD.uy"), chain)
            self.assertNotIn(("uy1", "ESPN.7.HD.uy"), chain)
            self.assertFalse(any(source == "zapping-guia-publica" for source, _ in chain))

    def test_zapping_only_for_the_verified_chile_feeds(self):
        zapping = update_m3u.ZAPPING_EPG_CHANNELS
        self.assertEqual("espn", zapping.get(ESPN_CHILE))
        self.assertEqual("espn2", zapping.get(ESPN2_CHILE))
        for channel_id in (ESPN3_SUR, ESPN4_AL, ESPN6, ESPN7, ESPN5_CHILE):
            self.assertNotIn(channel_id, zapping)

    def test_other_espn_feeds_keep_their_own_primary_guides(self):
        self.assertEqual(("co1", "ESPN.3.co"), update_m3u.epg_source_chain(ESPN3_SUR)[0])
        self.assertEqual(("claro-guia", "claro:argentina:888068"),
                         update_m3u.epg_source_chain(ESPN4_AL)[0])
        self.assertEqual(("claro-guia", "claro:paraguay:952450"),
                         update_m3u.epg_source_chain(ESPN5_CHILE)[0])


if __name__ == "__main__":
    unittest.main()
