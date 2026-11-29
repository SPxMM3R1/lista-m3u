"""Segunda fuente de guía y avisos de canales sin guía (2026-11-29).

Autentic History y Al Jazeera English quedaron sin guía: su única fuente viva se cayó
(WhaleTV+ cambió su acceso; es2 dejó de publicar el 2026-11-06 sin que nadie lo notara).
"""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import epg_dispatch  # noqa: E402
import update_m3u  # noqa: E402

NOW = datetime(2026, 11, 29, 3, 0, tzinfo=timezone.utc)


class ExtraBackupChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Las fuentes principales de varios canales vienen de epg-overrides.json.
        update_m3u.apply_epg_overrides()

    def test_extra_backups_go_after_the_main_sources_and_before_the_published_guide(self):
        for channel_id, extras in update_m3u.EPG_EXTRA_BACKUP_CHANNELS.items():
            with self.subTest(channel=channel_id):
                chain = update_m3u.epg_source_chain(channel_id)
                self.assertEqual((update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, channel_id), chain[-1])
                for extra in extras:
                    self.assertIn(extra, chain)
                    self.assertGreater(chain.index(extra), 0)

    def test_extra_backup_sources_are_downloadable(self):
        known = set(update_m3u.EPG_SOURCES) | set(update_m3u.FAST_EPG_SOURCES)
        for channel_id, extras in update_m3u.EPG_EXTRA_BACKUP_CHANNELS.items():
            for source_name, _source_id in extras:
                with self.subTest(channel=channel_id, source=source_name):
                    self.assertIn(source_name, known)
                    self.assertIsNotNone(update_m3u.epg_part_for_source(source_name))

    def test_fast_part_is_listed_and_downloads_only_used_feeds(self):
        self.assertIn(update_m3u.FAST_EPG_PART, update_m3u.epg_part_names())
        self.assertEqual("fast", update_m3u.epg_part_for_source("roku"))
        self.assertEqual(["roku"], update_m3u.fast_source_names_for({"IPTVOrg.LoveNature.ca-4K"}))
        self.assertEqual([], update_m3u.fast_source_names_for({"AlJazeera.qa"}))

    def test_fast_part_renews_every_two_hours(self):
        self.assertEqual(2 * 3600, epg_dispatch.interval_for("fast").total_seconds())

    def test_overrides_accept_a_list_of_backups(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "epg-overrides.json"
            path.write_text(json.dumps({"channels": {"Prueba.cl": {
                "source": "cl", "source_id": "Canal.Prueba.cl",
                "backups": [{"source": "roku", "source_id": "abc"}],
            }}}), encoding="utf-8")
            try:
                update_m3u.apply_epg_overrides(path)
                self.assertEqual([("roku", "abc")], update_m3u.EPG_EXTRA_BACKUP_CHANNELS["Prueba.cl"])
                self.assertIn(("roku", "abc"), update_m3u.epg_source_chain("Prueba.cl"))
            finally:
                update_m3u.EPG_EXTRA_BACKUP_CHANNELS.pop("Prueba.cl", None)
                update_m3u.EPG_PROGRAMME_SOURCES.pop("Prueba.cl", None)

    def test_overrides_reject_unknown_backup_source(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "epg-overrides.json"
            path.write_text(json.dumps({"channels": {"Prueba.cl": {
                "source": "cl", "source_id": "Canal.Prueba.cl",
                "backups": [{"source": "inventada", "source_id": "x"}],
            }}}), encoding="utf-8")
            try:
                with self.assertRaises(ValueError):
                    update_m3u.apply_epg_overrides(path)
            finally:
                update_m3u.EPG_EXTRA_BACKUP_CHANNELS.pop("Prueba.cl", None)
                update_m3u.EPG_PROGRAMME_SOURCES.pop("Prueba.cl", None)


class StaleFeedTest(unittest.TestCase):
    def test_feed_whose_last_programme_ended_is_an_error(self):
        old = b'<tv><programme start="20261106100000 +0000" stop="20261106110000 +0000" channel="x"/></tv>'
        self.assertIn("sin programas futuros", update_m3u.stale_feed_error(old, NOW))

    def test_feed_with_future_programmes_is_fine(self):
        fresh = b'<tv><programme start="20261129020000 -0300" stop="20261129050000 -0300" channel="x"/></tv>'
        self.assertIsNone(update_m3u.stale_feed_error(fresh, NOW))

    def test_feed_without_programmes_is_an_error(self):
        self.assertEqual("sin programas", update_m3u.stale_feed_error(b"<tv></tv>", NOW))


class FeedAlertTest(unittest.TestCase):
    def test_feed_failures_accumulate_and_reach_the_alert(self):
        state = {"schema": 1, "parts": {}}
        for _ in range(epg_dispatch.ALERT_MIN_FAILURES):
            state = epg_dispatch.record_feeds(state, {"es"}, {"es2": "sin programas futuros"}, NOW)
        self.assertEqual(0, state["feeds"]["es"]["failures"])
        rows = epg_dispatch.failing_sources(state)
        self.assertEqual(["feed es2"], [row["part"] for row in rows])
        state = epg_dispatch.record_feeds(state, {"es2"}, {}, NOW)
        self.assertEqual([], epg_dispatch.failing_sources(state))

    def test_channels_without_guide_or_short_enter_the_alert(self):
        pending = {"details": {
            "AutenticHistory.de": {"kind": "sin-guia", "futureHours": 0.0},
            "AlJazeera.qa": {"kind": "guia-corta", "futureHours": 1.8},
            "RedBullWorldEnglish.int": {"kind": "guia-corta", "futureHours": 21.0},
        }}
        rows = epg_dispatch.channels_without_guide(pending)
        self.assertEqual(["AlJazeera.qa", "AutenticHistory.de"], [row["id"] for row in rows])
        body = epg_dispatch.channels_body(rows, [("RealWild.us", "plex1")])
        self.assertIn("tools/epg_buscar_respaldo.py", body)
        self.assertIn("`RealWild.us` (plex1)", body)


if __name__ == "__main__":
    unittest.main()
