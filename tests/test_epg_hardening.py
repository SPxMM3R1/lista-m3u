"""Endurecimiento EPG (2026-12-27): failover por salud y ventana Claro hasta 96 h."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import epg_dispatch  # noqa: E402
import update_m3u  # noqa: E402
from epg_sources import claro  # noqa: E402

BEGIN = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


class FailoverChainTests(unittest.TestCase):
    def test_failing_first_source_is_demoted_before_published_fallback(self):
        target = None
        baseline = None
        for candidate in ("0104", "1437", "ESPN.co@Direct181", "DW.de"):
            chain = update_m3u.epg_source_chain(candidate)
            if len(chain) >= 3:
                target, baseline = candidate, chain
                break
        self.assertIsNotNone(target, "sin un canal de prueba con cadena de 3+ fuentes")
        first = baseline[0]
        part = update_m3u.epg_part_for_source(first[0]) or first[0]
        published = baseline[-1] if baseline[-1][0] == update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE else None
        with patch.dict(update_m3u.EPG_FAILOVER_FAILURES, {part: 99, first[0]: 99}):
            chain = update_m3u.epg_source_chain(target)
        self.assertEqual(sorted(chain), sorted(baseline))
        self.assertGreater(chain.index(first), chain.index(baseline[1]))
        if published is not None:
            self.assertEqual(chain[-1], published)
            self.assertLess(chain.index(first), len(chain) - 1)

    def test_no_failures_keeps_chain_unchanged(self):
        with patch.dict(update_m3u.EPG_FAILOVER_FAILURES, {}, clear=True):
            self.assertEqual(update_m3u.epg_source_chain("0104"),
                             update_m3u.epg_source_chain("0104"))


class ClaroWindowChainTests(unittest.TestCase):
    def test_region_chains_windows_until_96h(self):
        calls = []

        def fake_window(_key, _region, wanted, begin, _end):
            calls.append(begin)
            return {tid: [(begin, begin + timedelta(hours=30), "Programa", "")] for tid in wanted}

        with patch.object(claro, "_fetch_claro_window", side_effect=fake_window):
            programmes = claro._fetch_claro_region("k", "colombia", {"tid": "1"}, BEGIN, BEGIN + timedelta(hours=96))
        items = programmes["tid"]
        self.assertGreaterEqual(len(calls), 5)
        self.assertGreaterEqual(max(item[1] for item in items), BEGIN + timedelta(hours=90))
        starts = [item[0] for item in items]
        self.assertEqual(starts, sorted(set(starts)))

    def test_region_stops_when_window_brings_nothing_new(self):
        calls = []

        def fake_window(_key, _region, wanted, begin, _end):
            calls.append(begin)
            if len(calls) == 1:
                return {tid: [(begin, begin + timedelta(hours=20), "Programa", "")] for tid in wanted}
            return {}

        with patch.object(claro, "_fetch_claro_window", side_effect=fake_window):
            programmes = claro._fetch_claro_region("k", "colombia", {"tid": "1"}, BEGIN, BEGIN + timedelta(hours=96))
        self.assertEqual(len(calls), 2)
        self.assertEqual(max(item[1] for item in programmes["tid"]), BEGIN + timedelta(hours=20))


class CoverageSkipTests(unittest.TestCase):
    def test_covered_part_is_skipped_unless_forced_or_needed(self):
        state = {"schema": 1, "parts": {"a": {"nextDue": epg_dispatch.stamp(BEGIN - timedelta(hours=1))},
                                        "b": {"nextDue": epg_dispatch.stamp(BEGIN - timedelta(hours=1))}}}
        self.assertEqual([], epg_dispatch.due_parts(state, ["a"], BEGIN, covered={"a"}))
        self.assertEqual(["a"], epg_dispatch.due_parts(state, ["a"], BEGIN, covered={"a"}, forced={"a"}))
        self.assertEqual(["a"], epg_dispatch.due_parts(
            state, ["a"], BEGIN, covered={"a"}, needed={"a"}))
        self.assertEqual(["b"], epg_dispatch.due_parts(state, ["a", "b"], BEGIN, covered={"a"}))


if __name__ == "__main__":
    unittest.main()
