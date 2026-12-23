"""Informe de señales de la TV (VibeM3U 0.7.04, 2026-12-13): suma a backups.json y uso en el ranking."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reports = load("apply_tv_reports", "scripts/apply_tv_reports.py")
ranking = load("backup_ranking_tv", "scripts/backup_ranking.py")


def q(height=1080, kbps=6000, ok=True, stable=95, **extra):
    value = {"height": height, "width": height * 16 // 9, "fps": 29.97, "kbps": kbps, "ok": ok,
             "interlaced": False, "audio": "aac", "ac3": False, **extra}
    if stable is not None:
        value["estabilidad"] = {"dias": [stable] * 3, "puntaje": stable}
    return value


def backups():
    return {"channels": {"P": {"display_name": "AXN", "group": "Cine", "principal_quality": q(),
                                "backups": [{"tvg_id": "a", "url": "http://a/1.m3u8", "quality": q()},
                                            {"tvg_id": "b", "url": "http://b/1.m3u8", "quality": q(ok=False, stable=None)}],
                                "papelera": [{"tvg_id": "c", "url": "http://c/1.m3u8", "quality": q(ok=False)}]}}}


class ApplyTest(unittest.TestCase):
    URLS = {"http://p/1.m3u8", "http://a/1.m3u8", "http://b/1.m3u8", "http://c/1.m3u8"}

    def test_reports_add_up_per_url_and_unknown_urls_are_dropped(self):
        stats = {"urls": {"http://viejo/x.m3u8": {"dias": {}}}}
        matched = reports.apply(stats, [
            {"fecha": "2026-12-13", "senales": {"http://p/1.m3u8": {"abre": 2, "falla": 0, "ms": 1000, "cortes": 1},
                                                "http://b/1.m3u8": {"abre": 1, "falla": 1, "ms": 3000},
                                                "http://otro/x.m3u8": {"abre": 5}}},
            {"fecha": "2026-12-13", "senales": {"http://p/1.m3u8": {"abre": 2, "falla": 1, "ms": 3000}}},
            {"fecha": "mal", "senales": {"http://p/1.m3u8": {"abre": 9}}},
        ], self.URLS)
        self.assertEqual(3, matched)
        self.assertEqual({"abre": 4, "falla": 1, "cortes": 1, "ms": 2000},
                         stats["urls"]["http://p/1.m3u8"]["dias"]["2026-12-13"])
        self.assertNotIn("http://viejo/x.m3u8", stats["urls"])

    def test_only_the_last_seven_dates_are_kept(self):
        target = {}
        for day in range(1, 10):
            reports.merge_day(target, f"2026-12-0{day}", {"abre": 1})
        self.assertEqual(7, len(target["dias"]))
        self.assertNotIn("2026-12-01", target["dias"])


tv_crypto = load("tv_crypto", "scripts/tv_crypto.py")


@unittest.skipUnless(tv_crypto.available(), "sin la librería cryptography")
class CryptoTest(unittest.TestCase):
    """2026-12-13: «Haz que la info vaya encriptada»."""

    @classmethod
    def setUpClass(cls):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption())
        cls.public = key.public_key().public_bytes(serialization.Encoding.PEM,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo)

    def test_round_trip_and_nothing_in_clear(self):
        report = {"fecha": "2026-12-13", "senales": {"http://p/1.m3u8": {"abre": 1}}}
        document = tv_crypto.encrypt(report, self.public)
        self.assertNotIn("http://p", json.dumps(document))
        self.assertEqual(report, tv_crypto.decrypt(document, self.private))

    def test_published_public_key_is_rsa(self):
        from cryptography.hazmat.primitives import serialization
        key = serialization.load_pem_public_key(tv_crypto.PUBLIC_KEY_PATH.read_bytes())
        self.assertGreaterEqual(key.key_size, 3072)

    def test_tv_data_is_loaded_for_ranking_and_never_written(self):
        data = backups()
        stats = {"urls": {"http://p/1.m3u8": {"dias": {"2026-12-13": {"abre": 1}}},
                          "http://b/1.m3u8": {"dias": {"2026-12-13": {"abre": 2}}}}}
        original = reports.STATS_PATH
        with tempfile.TemporaryDirectory() as folder:
            reports.STATS_PATH = Path(folder) / "tv-stats.enc.json"
            reports.STATS_PATH.write_text(json.dumps(tv_crypto.encrypt(stats, self.public)), encoding="utf-8")
            try:
                self.assertEqual(2, reports.load_tv_into(data, {"P": "http://p/1.m3u8"}, self.private))
            finally:
                reports.STATS_PATH = original
        self.assertIn("principal_tv", data["channels"]["P"])
        self.assertEqual(2, data["channels"]["P"]["backups"][1]["tv"]["dias"]["2026-12-13"]["abre"])
        reports.strip_tv(data)
        self.assertNotIn("principal_tv", data["channels"]["P"])
        self.assertNotIn("tv", data["channels"]["P"]["backups"][1])


class RankingTest(unittest.TestCase):
    def test_copy_that_opens_on_tv_beats_one_that_opens_nowhere(self):
        tv_ok = {"dias": {"2026-12-13": {"abre": 1, "falla": 0}}}
        self.assertGreater(ranking.rank_key(q(ok=False, stable=None), tv=tv_ok),
                           ranking.rank_key(q(ok=False, stable=None)))
        self.assertGreater(ranking.rank_key(q(720)), ranking.rank_key(q(ok=False, stable=None), tv=tv_ok))

    def test_copy_that_only_fails_on_tv_loses_points(self):
        tv_bad = {"dias": {"2026-12-13": {"abre": 0, "falla": 2}}}
        self.assertEqual(ranking.score(q()) - 25, ranking.score(q(), tv=tv_bad))

    def test_tv_opening_time_replaces_github(self):
        tv_slow = {"dias": {"2026-12-13": {"abre": 2, "falla": 0, "ms": 11000}}}
        self.assertEqual(ranking.score(q(abre_ms=500)) - 10, ranking.score(q(abre_ms=500), tv=tv_slow))

    def test_copy_that_opens_on_tv_does_not_go_to_trash(self):
        dead = {**q(ok=False, stable=None), "sin_senal_desde": "2026-12-01", "last_ok": q()}
        entry = {"display_name": "AXN", "backups": [{"tvg_id": "a", "url": "http://a/1.m3u8", "quality": dead,
                                                     "tv": {"dias": {"2026-12-12": {"abre": 1}}}}]}
        self.assertEqual((0, 0), ranking.move_dead_copies(entry, "2026-12-13T09:00:00Z"))
        entry["backups"][0].pop("tv")
        self.assertEqual((1, 0), ranking.move_dead_copies(entry, "2026-12-13T09:00:00Z"))


class TvWatchedTimeTest(unittest.TestCase):
    """2026-12-23 («Aplica las 3»): la app informa segundos vistos y los cortes pasan a «por hora»."""

    def test_merge_sums_watched_seconds(self):
        target = {}
        reports.merge_day(target, "2026-12-23", {"abre": 1, "cortes": 1, "visto": 600})
        reports.merge_day(target, "2026-12-23", {"abre": 2, "cortes": 0, "visto": 1200})
        self.assertEqual({"abre": 3, "falla": 0, "cortes": 1, "visto": 1800, "ms": 0}, target["dias"]["2026-12-23"])
        reports.merge_day(target, "2026-12-22", {"abre": 1, "cortes": 2})
        self.assertNotIn("visto", target["dias"]["2026-12-22"])

    def test_home_stability_weighs_by_watched_time(self):
        self.assertIsNone(ranking.tv_stability({"dias": {"2026-12-23": {"abre": 1, "cortes": 5}}}))
        self.assertIsNone(ranking.tv_stability({"dias": {"2026-12-23": {"abre": 1, "cortes": 0, "visto": 60}}}))
        self.assertEqual((80.0, 1.0), ranking.tv_stability({"dias": {
            "2026-12-22": {"abre": 1, "cortes": 2, "visto": 3600}, "2026-12-23": {"abre": 1, "cortes": 2, "visto": 3600},
            "2026-12-21": {"abre": 1, "cortes": 9}}}))
        # Media hora sin cortes: pesa la mitad.
        half = {"dias": {"2026-12-23": {"abre": 1, "cortes": 0, "visto": 1800}}}
        self.assertEqual((100.0, 0.5), ranking.tv_stability(half))
        self.assertAlmostEqual(80.0, ranking.stability_points(q(stable=60), half))
        self.assertGreater(ranking.score(q(stable=60), tv=half), ranking.score(q(stable=60)))
        # Se corta en la casa aunque GitHub la vea estable: baja.
        bad = {"dias": {"2026-12-23": {"abre": 3, "cortes": 12, "visto": 3600}}}
        self.assertLess(ranking.score(q(stable=100), tv=bad), ranking.score(q(stable=60)))


if __name__ == "__main__":
    unittest.main()
