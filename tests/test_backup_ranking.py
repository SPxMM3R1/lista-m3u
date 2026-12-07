"""scripts/backup_ranking.py (2026-12-07): la medición diaria ordena las versiones de cada canal."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("backup_ranking", ROOT / "scripts/backup_ranking.py")
ranking = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ranking)


def q(height=1080, fps=29.97, kbps=3000, ok=True, audio="aac", ac3=False, interlaced=False, **extra):
    return {"height": height, "width": height * 16 // 9, "fps": fps, "kbps": kbps, "ok": ok,
            "interlaced": interlaced, "audio": audio, "ac3": ac3, **extra}


def copy(tvg_id, quality, url=None):
    return {"tvg_id": tvg_id, "url": url or f"http://x/{tvg_id}.m3u8", "source_name": tvg_id, "quality": quality}


class RankKeyTest(unittest.TestCase):
    def test_ac3_wins_only_from_720p(self):
        self.assertGreater(ranking.rank_key(q(720, ac3=True)), ranking.rank_key(q(1080)))
        self.assertLess(ranking.rank_key(q(480, ac3=True)), ranking.rank_key(q(1080)))

    def test_order_opens_audio_height_fps_scan_bitrate(self):
        ordered = [q(1080, 59.94), q(1080, 29.97), q(1080, 29.97, interlaced=True), q(720, 59.94, kbps=9000),
                   q(1080, audio=""), q(ok=False)]
        self.assertEqual(ordered, sorted(ordered, key=ranking.rank_key, reverse=True))

    def test_one_failure_keeps_place_two_drop(self):
        good = q(1080)
        self.assertEqual(ranking.rank_key(good), ranking.rank_key(ranking.carry_failures(good, q(ok=False, height=0))))
        twice = ranking.carry_failures(ranking.carry_failures(good, q(ok=False)), q(ok=False))
        self.assertEqual((0,), ranking.rank_key(twice))

    def test_old_measurements_without_audio_are_not_penalized(self):
        old = {"height": 1080, "fps": 29.97, "kbps": 3000, "ok": True}
        self.assertEqual(ranking.rank_key(q(1080)), ranking.rank_key(old))

    def test_persistable_matches_update_m3u_rule(self):
        self.assertTrue(ranking.is_persistable_url("http://1.2.3.4:8000/play/a0/index.m3u8"))
        for url in ("tvvoo://channel/x", "https://x/a.m3u8?token=1", "https://x/sunshine/a.m3u8", ""):
            self.assertFalse(ranking.is_persistable_url(url), url)


class OrderChannelTest(unittest.TestCase):
    def entry(self, principal, *copies):
        return {"display_name": "AXN", "source_name": "principal", "principal_quality": principal,
                "backups": list(copies)}

    def test_copies_sorted_by_quality_stably(self):
        entry = self.entry(q(1080, 59.94), copy("a", q(720)), copy("b", q(ok=False)), copy("c", q(1080)),
                           copy("d", q(720)))
        self.assertIsNone(ranking.order_channel(entry, None, "d1"))
        self.assertEqual(["c", "a", "d", "b"], [item["tvg_id"] for item in entry["backups"]])

    def test_principal_changes_after_two_measurements(self):
        entry = self.entry(q(720), copy("a", q(1080, ac3=True)), copy("b", q(1080)))
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d1"))
        self.assertEqual(1, entry["candidata"]["mediciones"])
        # La misma medición aplicada otra vez (reintento del push) no cuenta doble.
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d1"))
        swap = ranking.order_channel(entry, "http://x/p.m3u8", "d2")
        self.assertEqual({"url": "http://x/a.m3u8", "slot": "a", "old_url": "http://x/p.m3u8"}, swap)
        self.assertNotIn("candidata", entry)
        self.assertTrue(entry["principal_quality"]["ac3"])
        self.assertEqual("a", entry["source_name"])
        self.assertEqual(["b", "a"], [item["tvg_id"] for item in entry["backups"]])
        self.assertEqual("http://x/p.m3u8", entry["backups"][1]["url"])

    def test_challenger_resets_when_another_wins(self):
        entry = self.entry(q(720), copy("a", q(1080)))
        ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        entry["backups"][0]["quality"] = q(ok=False)
        entry["backups"][0]["quality"]["fails"] = 2
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d2"))
        self.assertNotIn("candidata", entry)

    def test_principal_kept_when_it_does_not_open_or_is_fixed(self):
        # Desde EE. UU. puede ser bloqueo por país: no se cambia una principal que no abrió.
        for principal, extra, url in ((q(ok=False), {}, "http://x/p.m3u8"),
                                      (q(480), {"orden_fijo": True}, "http://x/p.m3u8"),
                                      (q(480), {}, "tvvoo://channel/x"),
                                      (q(480), {}, None)):
            entry = {**self.entry(principal, copy("a", q(1080))), **extra}
            for day in ("d1", "d2", "d3"):
                self.assertIsNone(ranking.order_channel(entry, url, day))

    def test_order_all_pins_new_url_in_stream_overrides(self):
        backups = {"channels": {"b": self.entry(q(720), copy("a", q(1080)))}}
        streams = {"schema": 1, "channels": {}}
        urls = {"b": "http://x/p.m3u8"}
        self.assertEqual([], ranking.order_all(backups, urls, streams, "2026-12-07 09:15 UTC"))
        self.assertEqual(["b"], ranking.order_all(backups, urls, streams, "2026-12-08 09:15 UTC"))
        self.assertEqual("http://x/a.m3u8", streams["channels"]["b"]["url"])
        self.assertIn("2026-12-08", streams["channels"]["b"]["reason"])


if __name__ == "__main__":
    unittest.main()
