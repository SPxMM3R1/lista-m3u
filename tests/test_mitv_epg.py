"""mi.tv como fuente de guía (2026-12-20, Atrescine; 2026-12-30, Space).

Pedido del usuario: «https://mi.tv/ar/canales/a3cine Usa esa». mi.tv y GatoTV traen la misma
parrilla de A3Cine; mi.tv manda y GatoTV queda de respaldo.
Para Space (2026-12-30) se usa mi.tv cl/space-hd y, en películas, el título original que
trae su primer subtítulo («El vengador del futuro» → «Total Recall»).
"""
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
import unittest
import xml.etree.ElementTree as ET

import update_m3u
from epg_sources import mitv
from epg_sources.mitv import fetch_mitv_epg, mitv_programmes

ATRESCINE = "PublicDirect.94621245112ef9180accfb2f"
SPACE = "PublicDirect.7af273823473ac60f6ed4a64"
CINECANAL = "PublicDirect.fd80dec5e49afad511890000"
GOLDEN = "PublicDirect.2f668b9b183e85d1f177f70d"
GOLDEN_EDGE = "PublicDirect.d232b1eca5d8562c42007165"
GOLDEN_PREMIERE = "PublicDirect.2abd3aff445429e27097a124"
HBO_XTREME = "PublicDirect.e1bd14954343adc40818b7c7"


def _item(time: str, title: str, synopsis: str = "") -> str:
    return (
        f'<li><a href="/ar/programas/x" class="program-link"><div class="content">'
        f'<span class="time">{time}</span>\n<h2>\n<img class="peli" src="/i.png">\t{title}\t</h2>'
        f'<span class="sub-title">Drama / 1998</span><p class="synopsis">\n{synopsis}\n</p>'
        f'</div></a></li>'
    )


def _movie_item(time: str, title: str, original: str, meta: str, synopsis: str = "") -> str:
    return (
        f'<li><a href="/cl/programas/x" class="program-link"><div class="content">'
        f'<span class="time">{time}</span><h2><img class="peli" src="/i.png">\t{title}\t</h2>'
        f'<span class="sub-title">{original}</span><span class="sub-title">{meta}</span>'
        f'<p class="synopsis">\n{synopsis}\n</p></div></a></li>'
    )


def _episode_item(time: str, title: str, episode: str, synopsis: str = "") -> str:
    return (
        f'<li><a href="/cl/programas/x" class="program-link"><div class="content">'
        f'<span class="time">{time}</span><h2>{title}</h2>'
        f'<span class="sub-title">{episode}</span>'
        f'<p class="synopsis">\n{synopsis}\n</p></div></a></li>'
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

    def test_twelve_hour_times_convert_and_wrap_midnight(self):
        page = "<ul>" + "".join([
            _item("11:28am", "Poon Raider"),
            _item("12:22pm", "Big Bang: la explosión creadora"),
            _item("11:00pm", "Educando a mamá"),
            _item("12:35am", "Amor a primera visa"),
            _item("5:37am", "The Audition"),
        ]) + "</ul>"
        items = mitv_programmes(page, date(2027, 1, 1))
        self.assertEqual(
            [datetime(2027, 1, 1, 11, 28, tzinfo=timezone.utc),
             datetime(2027, 1, 1, 12, 22, tzinfo=timezone.utc),
             datetime(2027, 1, 1, 23, 0, tzinfo=timezone.utc),
             datetime(2027, 1, 2, 0, 35, tzinfo=timezone.utc),
             datetime(2027, 1, 2, 5, 37, tzinfo=timezone.utc)],
            [start for start, _, _ in items])

    def test_twelve_hour_movie_uses_original_title_when_requested(self):
        page = "<ul>" + _movie_item(
            "5:28am", "Poon Raider", "Poon Rider", "Erótica / 2020",
            "Un grupo de chicas se entrega al placer y al goce con hombres que las complacen.",
        ) + "</ul>"
        local = mitv_programmes(page, date(2027, 1, 1))
        original = mitv_programmes(page, date(2027, 1, 1), prefer_original=True)
        self.assertEqual(["Poon Raider"], [title for _, title, _ in local])
        self.assertEqual(["Poon Rider"], [title for _, title, _ in original])

    def test_movie_original_title_is_used_only_when_requested(self):
        page = "<ul>" + "".join([
            _movie_item(
                "22:29", "El vengador del futuro", "Total Recall", "C.Ficción / 1990",
                "Douglas Quaid descubre que sus recuerdos provienen de un circuito implantado.",
            ),
            _episode_item(
                "00:32", "Hollywood One on One", "Episodio 45",
                "Disfruta de las mejores entrevistas con las personalidades de Hollywood.",
            ),
        ]) + "</ul>"
        local = mitv_programmes(page, date(2026, 12, 30))
        original = mitv_programmes(page, date(2026, 12, 30), prefer_original=True)
        self.assertEqual(["El vengador del futuro", "Hollywood One on One"],
                         [title for _, title, _ in local])
        self.assertEqual(["Total Recall", "Hollywood One on One"],
                         [title for _, title, _ in original])

    def test_movie_without_original_subtitle_keeps_localized_title(self):
        page = (
            '<ul><li><a href="/ar/programas/x" class="program-link"><div class="content">'
            '<span class="time">08:45</span><h2><img class="peli" src="/i.png">\t'
            'El juego de la Oca\t</h2><span class="sub-title">Comedia / 1966</span>'
            '<p class="synopsis">\nUna comedia española.\n</p></div></a></li></ul>'
        )
        items = mitv_programmes(page, date(2026, 12, 30), prefer_original=True)
        self.assertEqual(["El juego de la Oca"], [title for _, title, _ in items])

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

    def test_space_fetch_uses_original_movie_titles(self):
        page = "<ul>" + "".join([
            _movie_item(
                "22:29", "El vengador del futuro", "Total Recall", "C.Ficción / 1990",
                "Douglas Quaid descubre que sus recuerdos provienen de un circuito implantado.",
            ),
            _episode_item(
                "00:32", "Hollywood One on One", "Episodio 45",
                "Disfruta de las mejores entrevistas con las personalidades de Hollywood.",
            ),
            _movie_item(
                "03:00", "Terminator 2", "Terminator 2: Judgement Day", "C.Ficción / 1991",
                "Han pasado diez años desde que un Terminator falló en asesinar a Sarah Connor.",
            ),
        ]) + "</ul>"

        def fake_fetch(url, headers, **_):
            day = url.rsplit("/", 2)[1]
            return (200, page.encode(), "") if day == "2026-12-30" else (404, b"", "")

        channel = update_m3u.Channel(name="Space", tvg_id=SPACE, group="Cine",
                                     url="http://x/y.m3u8", url_line=1)
        now = datetime(2026, 12, 30, 23, 0, tzinfo=timezone.utc)
        with patch.dict(update_m3u.MITV_CHANNELS, {SPACE: "cl/space-hd"}), \
                patch.object(mitv, "fetch_bytes", fake_fetch):
            document, errors = fetch_mitv_epg([channel], now)
        titles = [p.findtext("title") for p in ET.fromstring(document).findall("programme")]
        self.assertEqual(["Total Recall", "Hollywood One on One"], titles)
        self.assertNotIn("El vengador del futuro", titles)


class AtrescineOverrideTest(unittest.TestCase):
    def test_atrescine_uses_mitv_with_gatotv_backup(self):
        with patch.dict(update_m3u.MITV_CHANNELS), patch.dict(update_m3u.GATOTV_CHANNELS), \
                patch.dict(update_m3u.CLARO_GUIDE_CHANNELS), \
                patch.dict(update_m3u.CLARO_GUIDE_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_PROGRAMME_SOURCES), \
                patch.dict(update_m3u.EPGSHARE_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_EXTRA_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_SHIFT_BY_TARGET), \
                patch.object(update_m3u, "EPG_OVERRIDE_PRIMARY_IDS",
                             set(update_m3u.EPG_OVERRIDE_PRIMARY_IDS)):
            update_m3u.apply_epg_overrides()
            self.assertEqual("ar/a3cine", update_m3u.MITV_CHANNELS[ATRESCINE])
            self.assertIn("ar/a3cine", update_m3u.MITV_ORIGINAL_TITLE_KEYS)
            self.assertEqual("a3cine", update_m3u.GATOTV_CHANNELS[ATRESCINE])
            chain = update_m3u.epg_source_chain(ATRESCINE)
            self.assertEqual(("mitv", "mitv:ar/a3cine"), chain[0])
            self.assertIn(("gatotv", "gatotv:a3cine"), chain)
            self.assertEqual({"mitv", "gatotv"}, update_m3u.epg_channel_parts(ATRESCINE))
            self.assertIn("mitv", update_m3u.epg_part_names())


class SpaceMitvOverrideTest(unittest.TestCase):
    def test_movie_channels_use_mitv_with_original_titles_and_backups(self):
        with patch.dict(update_m3u.MITV_CHANNELS), patch.dict(update_m3u.GATOTV_CHANNELS), \
                patch.dict(update_m3u.CLARO_GUIDE_CHANNELS), \
                patch.dict(update_m3u.CLARO_GUIDE_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_PROGRAMME_SOURCES), \
                patch.dict(update_m3u.EPGSHARE_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_EXTRA_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_SHIFT_BY_TARGET), \
                patch.object(update_m3u, "EPG_OVERRIDE_PRIMARY_IDS",
                             set(update_m3u.EPG_OVERRIDE_PRIMARY_IDS)):
            update_m3u.apply_epg_overrides()
            self.assertEqual("cl/space-hd", update_m3u.MITV_CHANNELS[SPACE])
            self.assertEqual("cl/cinecanal", update_m3u.MITV_CHANNELS[CINECANAL])
            self.assertEqual("cl/golden", update_m3u.MITV_CHANNELS[GOLDEN])
            self.assertEqual("cl/golden-edge", update_m3u.MITV_CHANNELS[GOLDEN_EDGE])
            self.assertEqual("cl/max-prime", update_m3u.MITV_CHANNELS[HBO_XTREME])
            for key in ("cl/space-hd", "ar/a3cine", "cl/cinecanal", "cl/golden",
                        "cl/golden-edge", "cl/max-prime"):
                self.assertIn(key, update_m3u.MITV_ORIGINAL_TITLE_KEYS)
            for key in ("cl/hbo", "cl/fox", "cl/fx", "cl/max-up", "cl/dhe", "cl/tnt"):
                self.assertNotIn(key, update_m3u.MITV_ORIGINAL_TITLE_KEYS)
            space_chain = update_m3u.epg_source_chain(SPACE)
            self.assertEqual(("mitv", "mitv:cl/space-hd"), space_chain[0])
            self.assertEqual(("co1", "Space.co"), space_chain[1])
            self.assertEqual(("epg-publicada-conservada", SPACE), space_chain[-1])
            self.assertEqual(("mitv", "mitv:cl/cinecanal"),
                             update_m3u.epg_source_chain(CINECANAL)[0])
            self.assertIn(("co1", "Cinecanal.co"), update_m3u.epg_source_chain(CINECANAL))
            golden_chain = update_m3u.epg_source_chain(GOLDEN)
            self.assertEqual(("mitv", "mitv:cl/golden"), golden_chain[0])
            self.assertIn(("claro-guia", "claro:paraguay:952481"), golden_chain)
            self.assertIn(("co1", "GOLDEN.HD.co"), golden_chain)
            golden_edge_chain = update_m3u.epg_source_chain(GOLDEN_EDGE)
            self.assertEqual(("mitv", "mitv:cl/golden-edge"), golden_edge_chain[0])
            self.assertEqual(("claro-guia", "claro:colombia:1068913"),
                             golden_edge_chain[1])
            hbo_chain = update_m3u.epg_source_chain(HBO_XTREME)
            self.assertEqual(("mitv", "mitv:cl/max-prime"), hbo_chain[0])
            self.assertIn(("claro-guia", "claro:colombia:820471"), hbo_chain)
            self.assertIn(("co1", "HBO.XTREME.co"), hbo_chain)
            self.assertIn("mitv", update_m3u.epg_part_names())


class GoldenPremiereMitvOverrideTest(unittest.TestCase):
    def test_golden_premiere_uses_mitv_12h_with_mx1_backup(self):
        with patch.dict(update_m3u.MITV_CHANNELS), patch.dict(update_m3u.GATOTV_CHANNELS), \
                patch.dict(update_m3u.CLARO_GUIDE_CHANNELS), \
                patch.dict(update_m3u.CLARO_GUIDE_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_PROGRAMME_SOURCES), \
                patch.dict(update_m3u.EPGSHARE_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_EXTRA_BACKUP_CHANNELS), \
                patch.dict(update_m3u.EPG_SHIFT_BY_TARGET), \
                patch.object(update_m3u, "EPG_OVERRIDE_PRIMARY_IDS",
                             set(update_m3u.EPG_OVERRIDE_PRIMARY_IDS)):
            update_m3u.apply_epg_overrides()
            self.assertEqual("co/golden-premier-hd", update_m3u.MITV_CHANNELS[GOLDEN_PREMIERE])
            self.assertIn("co/golden-premier-hd", update_m3u.MITV_ORIGINAL_TITLE_KEYS)
            chain = update_m3u.epg_source_chain(GOLDEN_PREMIERE)
            self.assertEqual(("mitv", "mitv:co/golden-premier-hd"), chain[0])
            self.assertIn(("mx1", "Canal.Golden.Premier.mx"), chain)
            self.assertEqual((update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, GOLDEN_PREMIERE), chain[-1])
            self.assertEqual({"mitv", "epgshare"}, update_m3u.epg_channel_parts(GOLDEN_PREMIERE))


if __name__ == "__main__":
    unittest.main()
