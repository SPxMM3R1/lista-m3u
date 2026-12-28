import json
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

import update_m3u
from epg_sources import rt


class RtSpanishEpgTest(unittest.TestCase):
    NOW = datetime(2026, 12, 26, 21, 0, tzinfo=timezone.utc)
    CHANNELS = [SimpleNamespace(tvg_id=update_m3u.RT_SPANISH_CHANNEL_ID)]

    def day(self, day: int, hours: range) -> bytes:
        return json.dumps([
            {"time": datetime(2026, 12, day, hour, tzinfo=timezone.utc).timestamp() * 1000,
             "name": f"Programa {day}-{hour}", "description": ""}
            for hour in hours
        ]).encode()

    def test_ends_with_next_start_and_uses_second_domain(self) -> None:
        def fetch(url, headers, **_):
            if "esrt.site" in url:
                raise ConnectionResetError("cortada")
            if "26-12-2026" in url:
                return 200, self.day(26, range(24)), url
            if "27-12-2026" in url:
                return 200, self.day(27, range(12)), url
            return 404, b"", url

        with mock.patch.object(rt, "fetch_bytes", fetch):
            body, error = rt.fetch_rt_spanish_epg(self.CHANNELS, self.NOW)
        self.assertIsNone(error)
        programmes = ET.fromstring(body).findall("programme")
        self.assertEqual(35, len(programmes))
        self.assertEqual("20261226210000 +0000", programmes[21].get("start"))
        self.assertEqual("20261226220000 +0000", programmes[21].get("stop"))
        self.assertEqual("Programa 26-21", programmes[21].findtext("title"))

    def test_reports_error_when_only_the_past_is_published(self) -> None:
        def fetch(url, headers, **_):
            return (200, self.day(26, range(12)), url) if "26-12" in url else (404, b"", url)

        with mock.patch.object(rt, "fetch_bytes", fetch):
            body, error = rt.fetch_rt_spanish_epg(self.CHANNELS, self.NOW + timedelta(hours=1))
        self.assertIsNone(body)
        self.assertIn("demasiado corta", error)


class RtSpanishGuideSourceTest(unittest.TestCase):
    def test_claro_colombia_is_primary_and_official_stays_as_backup(self) -> None:
        update_m3u.apply_epg_overrides()
        channel_id = update_m3u.RT_SPANISH_CHANNEL_ID
        self.assertEqual(("colombia", "1393998"), update_m3u.CLARO_GUIDE_CHANNELS[channel_id])
        chain = update_m3u.epg_source_chain(channel_id)
        self.assertEqual(("claro-guia", "claro:colombia:1393998"), chain[0])
        self.assertIn(
            (update_m3u.RT_SPANISH_OFFICIAL_EPG_SOURCE, channel_id), chain)
        self.assertIn("claro-guia", update_m3u.epg_channel_parts(channel_id))


if __name__ == "__main__":
    unittest.main()
