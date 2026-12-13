"""Informe de señales de la TV (VibeM3U 0.7.04, 2026-12-13): suma a backups.json y uso en el ranking."""

import importlib.util
import sys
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
    def test_reports_go_to_principal_and_copies_and_add_up(self):
        data = backups()
        matched = reports.apply(data, [
            {"fecha": "2026-12-13", "senales": {"http://p/1.m3u8": {"abre": 2, "falla": 0, "ms": 1000, "cortes": 1},
                                                "http://b/1.m3u8": {"abre": 1, "falla": 1, "ms": 3000},
                                                "http://otro/x.m3u8": {"abre": 5}}},
            {"fecha": "2026-12-13", "senales": {"http://p/1.m3u8": {"abre": 2, "falla": 1, "ms": 3000}}},
            {"fecha": "mal", "senales": {"http://p/1.m3u8": {"abre": 9}}},
        ], {"P": "http://p/1.m3u8"})
        self.assertEqual(3, matched)
        principal = data["channels"]["P"]["principal_tv"]["dias"]["2026-12-13"]
        self.assertEqual({"abre": 4, "falla": 1, "cortes": 1, "ms": 2000}, principal)
        self.assertEqual(1, data["channels"]["P"]["backups"][1]["tv"]["dias"]["2026-12-13"]["abre"])

    def test_only_the_last_seven_dates_are_kept(self):
        target = {}
        for day in range(1, 10):
            reports.merge_day(target, f"2026-12-0{day}", {"abre": 1})
        self.assertEqual(7, len(target["dias"]))
        self.assertNotIn("2026-12-01", target["dias"])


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


if __name__ == "__main__":
    unittest.main()
