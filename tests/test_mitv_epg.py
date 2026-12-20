"""mi.tv como fuente de guía (2026-12-20, Atrescine sin guía).

Pedido del usuario: «https://mi.tv/ar/canales/a3cine Usa esa». mi.tv y GatoTV traen la misma
parrilla de A3Cine; mi.tv manda y GatoTV queda de respaldo.
"""
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
import unittest

import update_m3u
from epg_sources import mitv
from epg_sources.mitv import fetch_mitv_epg, mitv_programmes

ATRESCINE = "PublicDirect.94621245112ef9180accfb2f"


def _item(time: str, title: str, synopsis: str = "") -> str:
    return (
        f'<li><a href="/ar/programas/x" class="program-link"><div class="content">'
        f'<span class="time">{time}</span>\n<h2>\n<img class="peli" src="/i.png">\t{title}\t</h2>'
        f'<span class="sub-title">Drama / 1998</span><p class="synopsis">\n{synopsis}\n</p>'
        f'</div></a></li>'
    )


PAGE_20 = "<ul>" + "".join([
    _item("05:10", "Celedonio y yo somos así"),
    _item("20:30", "Finisterre", "Berto y Mario son dos hermanos gallegos que crecen juntos."),
    _item("22:00", "El penalti más largo del mundo"),
    _item("03:15", "Vientos de La Habana"),
]) + "</ul>"
PAGE_21 = "<ul>" + "".join([
    _item("05:00", "El juego de la Oca"),
    _item("06:45", "¡Dispara!"),
]) + "</ul>"


class MitvProgrammesTest(unittest.TestCase):
    def test_hours_wrap_to_the_next_utc_day(self):
        items = mitv_programmes(PAGE_20, date(2026, 12, 20))
        self.assertEqual(
            [datetime(2026, 12, 20, 5, 10, tzinfo=timezone.utc),
             datetime(2026, 12, 20, 20, 30, tzinfo=timezone.utc),
             datetime(2026, 12, 20, 22, 0, tzinfo=timezone.utc),
             datetime(2026, 12, 21, 3, 15, tzinfo=timezone.utc)],
            [start for start, _, _ in items])
        self.assertEqual("Finisterre", items[1][1])
        self.assertIn("hermanos gallegos", items[1][2])
        self.assertEqual("", items[0][2])

    def test_fetch_joins_days_and_ends_each_programme_at_the_next_start(self):
        pages = {"2026-12-20": PAGE_20, "2026-12-21": PAGE_21}

        def fake_fetch(url, headers, **_):
            self.assertTrue(url.endswith("/0"))
            day = url.rsplit("/", 2)[1]
            return (200, pages[day].encode(), "") if day in pages else (404, b"", "")

        channel = update_m3u.Channel(name="Atrescine", tvg_id=ATRESCINE, group="Cine",
                                     url="http://x/y.m3u8", url_line=1)
        now = datetime(2026, 12, 20, 21, 0, tzinfo=timezone.utc)
        with patch.dict(update_m3u.MITV_CHANNELS, {ATRESCINE: "ar/a3cine"}), \
                patch.object(mitv, "fetch_bytes", fake_fetch):
            document, errors = fetch_mitv_epg([channel], now)
        text = document.decode("utf-8")
        self.assertIn('channel="mitv:ar/a3cine"', text)
        # 03:15 → 05:00 del día siguiente; el último (06:45) no tiene fin y no se publica.
        self.assertIn('start="20261221001500 -0300" stop="20261221020000 -0300"', text)
        self.assertNotIn("Dispara", text)
        # Un programa sin siguiente dentro de 6 h no se alarga: 05:10 → 20:30 se descarta.
        self.assertNotIn("Celedonio", text)
        self.assertTrue(any(key.startswith("ar/a3cine:") for key in errors))


class AtrescineOverrideTest(unittest.TestCase):
    def test_atrescine_uses_mitv_with_gatotv_backup(self):
        with patch.dict(update_m3u.MITV_CHANNELS), patch.dict(update_m3u.GATOTV_CHANNELS), \
                patch.dict(update_m3u.EPG_PROGRAMME_SOURCES), \
                patch.dict(update_m3u.EPGSHARE_BACKUP_CHANNELS):
            update_m3u.apply_epg_overrides()
            self.assertEqual("ar/a3cine", update_m3u.MITV_CHANNELS[ATRESCINE])
            self.assertEqual("a3cine", update_m3u.GATOTV_CHANNELS[ATRESCINE])
            chain = update_m3u.epg_source_chain(ATRESCINE)
            self.assertEqual(("mitv", "mitv:ar/a3cine"), chain[0])
            self.assertIn(("gatotv", "gatotv:a3cine"), chain)
            self.assertEqual({"mitv", "gatotv"}, update_m3u.epg_channel_parts(ATRESCINE))
            self.assertIn("mitv", update_m3u.epg_part_names())


if __name__ == "__main__":
    unittest.main()
