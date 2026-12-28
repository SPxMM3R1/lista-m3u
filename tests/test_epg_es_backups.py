# Verificado en la corrida EPG 39531971168 (2026-10-21).
import unittest

import update_m3u


class DeadEs2RemovedTest(unittest.TestCase):
    """es2 (oscarbc96.github.io/epg-spain) murió el 2026-11-06 y se retiró."""

    def test_dead_source_is_not_configured(self):
        self.assertNotIn("es2", update_m3u.EPG_SOURCES)
        for channel_id in ("DAZNF1.es@TvVoo", "Vavoo.es.EUROSPORT1@TvVoo",
                           "IPTVOrg.Eurosport1.fr-Spain", "Eurosport2.es@TvVoo"):
            with self.subTest(channel=channel_id):
                chain = update_m3u.epg_source_chain(channel_id)
                self.assertNotIn("es2", {name for name, _ in chain})
                self.assertNotIn("es2", {source for source, _ in update_m3u.EPGSHARE_BACKUP_CHANNELS.get(channel_id, ())})


class AlJazeeraBackupTest(unittest.TestCase):
    """es2 dejó de publicar Al Jazeera el 2026-11-06 y el canal quedó sin guía (2026-11-28)."""

    def test_falls_back_to_de1(self):
        expected = ("de", "Al.Jazeera.de")
        self.assertEqual(expected, update_m3u.EPGSHARE_BACKUP_CHANNELS["AlJazeera.qa"])
        chain = update_m3u.epg_source_chain("AlJazeera.qa")
        self.assertEqual(("es", "Al.Jazeera.English.es"), chain[0])
        self.assertIn(expected, chain)


if __name__ == "__main__":
    unittest.main()
