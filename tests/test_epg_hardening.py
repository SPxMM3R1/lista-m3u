"""Endurecimiento EPG (2026-12-27): failover por salud y ventana Claro hasta 96 h."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os  # noqa: E402

import epg_dispatch  # noqa: E402
import update_m3u  # noqa: E402
from epg_sources import claro, zapping  # noqa: E402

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


class ZappingPageBreakerTests(unittest.TestCase):
    def test_zapping_part_runs_hourly(self):
        self.assertEqual(timedelta(hours=1), epg_dispatch.interval_for("zapping-guia-publica"))

    def test_page_geo_block_trips_breaker_and_nowplaying_covers_all(self):
        import json as _json
        import xml.etree.ElementTree as ET

        now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
        items = list(update_m3u.ZAPPING_EPG_CHANNELS.items())[:8]
        channels = [
            update_m3u.Channel(name=slug, url="http://x", url_line=1, tvg_id=tid)
            for tid, slug in items
        ]
        schedule = {}
        for _tid, slug in items:
            schedule[slug] = {
                "past": [{"start_time": int((now - timedelta(hours=1)).timestamp()),
                          "end_time": int(now.timestamp()), "title": "Pasado"}],
                "now": {"start_time": int(now.timestamp()),
                        "end_time": int((now + timedelta(hours=1)).timestamp()), "title": "Actual"},
                "next": [{"start_time": int((now + timedelta(hours=1)).timestamp()),
                          "end_time": int((now + timedelta(hours=2)).timestamp()), "title": "Siguiente"}],
            }
        payload = _json.dumps({"data": {"schedule": schedule}}).encode()
        page_calls = []

        def fake_page(url):
            page_calls.append(url)
            raise RuntimeError("HTTP 502 (geo)")

        with patch.object(zapping, "fetch_zapping_nowplaying_bytes", return_value=payload), \
                patch.object(zapping, "fetch_zapping_page_bytes", side_effect=fake_page):
            source, errors = zapping.fetch_zapping_epg(channels, now)

        self.assertIsNotNone(source)
        self.assertLess(len(page_calls), len(items))
        self.assertLessEqual(len(page_calls), 6)
        root = ET.fromstring(source)
        self.assertEqual(
            {p.get("channel") for p in root.findall("programme")},
            {tid for tid, _slug in items},
        )


class ZappingRelayTests(unittest.TestCase):
    def test_relay_first_for_tvn3_when_configured(self):
        calls = []

        def fake_fetch(url, headers=None, **_kwargs):
            calls.append((url, dict(headers or {})))
            return 200, b"<html>relay-ok</html>", url

        env = {"ZAPPING_PAGE_RELAY_URL": "https://relay.example.test/",
               "ZAPPING_PAGE_RELAY_TOKEN": "sekret"}
        with patch.dict(os.environ, env), patch.object(zapping, "fetch_bytes", side_effect=fake_fetch):
            body = zapping.fetch_zapping_page_bytes("https://guia.zappingtv.com/tvn3/")
        self.assertEqual(body, b"<html>relay-ok</html>")
        self.assertEqual(calls[0][0], "https://relay.example.test/tvn3/")
        self.assertEqual(calls[0][1].get("X-Relay-Token"), "sekret")
        self.assertEqual(len(calls), 1)

    def test_relay_skipped_without_env_and_for_other_slugs(self):
        calls = []

        def fake_fetch(url, *_args, **_kwargs):
            calls.append(url)
            return 200, b"<html>directo</html>", url

        with patch.dict(os.environ, {"ZAPPING_PAGE_RELAY_URL": "https://relay.example.test"}), \
                patch.object(zapping, "fetch_bytes", side_effect=fake_fetch):
            zapping.fetch_zapping_page_bytes("https://guia.zappingtv.com/mega/")
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(zapping, "fetch_bytes", side_effect=fake_fetch):
            zapping.fetch_zapping_page_bytes("https://guia.zappingtv.com/tvn3/")
        self.assertEqual(calls[:2], ["https://guia.zappingtv.com/mega/",
                                     "https://guia.zappingtv.com/tvn3/"])


if __name__ == "__main__":
    unittest.main()
