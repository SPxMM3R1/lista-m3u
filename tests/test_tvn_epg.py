import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import update_m3u
from epg_sources import chv, dw, la_red, red_bull, tecnocentro, tvn, zapping


def channel(name: str, tvg_id: str) -> update_m3u.Channel:
    return update_m3u.Channel(
        name=name,
        url="https://example.invalid/live.m3u8",
        url_line=0,
        tvg_id=tvg_id,
        display_name=name,
    )


class TvnEpgTests(unittest.TestCase):
    # Estas pruebas usan TVN (0104) como ejemplo de fuente oficial. Desde 2026-11-22 el 0104
    # publicado usa GatoTV con "primary"; aquí se fija la cadena base (oficial, Zapping, CL).
    def setUp(self):
        original = update_m3u.apply_epg_overrides

        def base_tvn():
            update_m3u.EPG_PROGRAMME_SOURCES["0104"] = ("cl", "Canal.TVN.(Chile).cl")
            update_m3u.GATOTV_CHANNELS.pop("0104", None)
            update_m3u.EPG_OVERRIDE_PRIMARY_IDS.discard("0104")

        def wrapped(*args, **kwargs):
            result = original(*args, **kwargs)
            base_tvn()
            return result

        for patcher in (patch.dict(update_m3u.EPG_PROGRAMME_SOURCES),
                        patch.dict(update_m3u.GATOTV_CHANNELS),
                        patch.object(update_m3u, "EPG_OVERRIDE_PRIMARY_IDS", set()),
                        patch.object(update_m3u, "apply_epg_overrides", wrapped)):
            patcher.start()
            self.addCleanup(patcher.stop)
        base_tvn()
        super().setUp()

    def test_direct_espn_181_uses_the_chilean_guide(self) -> None:
        # 2026-10-24: guía Claro Chile (verificada con fotograma: Arsenal vs Everton); la
        # EPGShare chilena anterior queda de respaldo.
        # 2026-11-01: EPGShare CL1 (misma parrilla) primero; Claro Chile de respaldo.
        target = "ESPN.co@Direct181"
        source = ("cl", "Canal.ESPN.(Chile).cl")
        overrides = json.loads(Path("epg-overrides.json").read_text(encoding="utf-8"))
        entry = overrides["channels"][target]
        self.assertEqual(source, (entry["source"], entry["source_id"]))
        self.assertEqual({"source": "claro-guia", "source_id": "claro:chile:793457"}, entry["backup"])
        with patch.dict(update_m3u.EPG_PROGRAMME_SOURCES, {target: source}):
            chain = update_m3u.epg_source_chain(target)
            # 2026-11-21: Zapping Chile (espn) manda en las horas cercanas; CL1 rellena el resto.
            self.assertEqual((update_m3u.ZAPPING_EPG_SOURCE, target), chain[0])
            self.assertEqual(source, chain[1])
            self.assertNotIn(("co1", "ESPN.co"), chain)

    def test_espn5_uses_verified_spanish_feed_not_portuguese_sd_entry(self) -> None:
        target = "WinPlusFutbol.co@Direct181"
        update_m3u.apply_epg_overrides()
        # 2026-10-24: Claro Paraguay (fotograma Köln vs Schalke); la UY1 en español respalda.
        # 2026-11-01: la UY1 en español (misma parrilla) primero; Claro Paraguay de respaldo.
        # 2026-11-07: CO1 (fotograma Wrexham vs. Wolves, trae el partido en el subtítulo).
        # 2026-11-14: Claro Paraguay otra vez (fotograma final ATP Estocolmo Fritz vs. Tirante,
        # que CO1 dejaba como «ESPN 5 Sur»); CO1 queda de respaldo.
        self.assertEqual(("claro-guia", "claro:paraguay:952450"), update_m3u.EPG_PROGRAMME_SOURCES[target])
        self.assertEqual(("paraguay", "952450"), update_m3u.CLARO_GUIDE_CHANNELS[target])
        self.assertEqual(("co1", "ESPN.5.co"), update_m3u.EPGSHARE_BACKUP_CHANNELS[target])
        self.assertNotIn(("uy1", "[ESPN5SD].ESPN.5.uy"), update_m3u.epg_source_chain(target))

    def test_espn5_fresh_correct_feed_replaces_wrong_published_guide_without_time_shift(self) -> None:
        target = "WinPlusFutbol.co@Direct181"
        fresh = ET.Element("tv")
        fresh_uy = ET.Element("tv")
        previous = ET.Element("tv")
        slots = [
            ("20261006000000 +0000", "20261006020000 +0000", "Francia vs. Bélgica"),
            ("20261006020000 +0000", "20261006040000 +0000", "Rumania vs. Suecia"),
        ]
        for start, stop, subtitle in slots:
            good = ET.SubElement(fresh, "programme", {
                "channel": "ESPN.5.co", "start": start, "stop": stop})
            ET.SubElement(good, "title", {"lang": "es"}).text = "UEFA Nations League"
            ET.SubElement(good, "sub-title", {"lang": "es"}).text = subtitle
            for root, source in [(fresh_uy, "[ESPN5SD].ESPN.5.uy"), (previous, target)]:
                wrong = ET.SubElement(root, "programme", {
                    "channel": source, "start": start, "stop": stop})
                ET.SubElement(wrong, "title", {"lang": "pt"}).text = "Boxe Internacional"
        output, status = update_m3u.build_epg(
            {"co1": ET.tostring(fresh), "uy1": ET.tostring(fresh_uy), update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE: ET.tostring(previous)},
            [channel("ESPN 5 Sur", target)], {},
            now=datetime(2026, 10, 6, 2, 5, tzinfo=timezone.utc))
        published = ET.fromstring(output)
        programmes = published.findall("programme")
        self.assertEqual(2, len(programmes))
        self.assertEqual(
            [update_m3u.normalize_epg_title(pair[2]) for pair in slots],
            [p.findtext("sub-title") for p in programmes],
        )
        self.assertTrue(all(p.get("channel") == target for p in programmes))
        self.assertTrue(all(p.findtext("title") == "UEFA Nations League" for p in programmes))
        for programme, (start, stop, _) in zip(programmes, slots):
            self.assertEqual(update_m3u.xmltv_datetime(start), update_m3u.xmltv_datetime(programme.get("start")))
            self.assertEqual(update_m3u.xmltv_datetime(stop), update_m3u.xmltv_datetime(programme.get("stop")))
        self.assertEqual("co1", status["guide_sources"][target])

    def test_epg_generated_at_parses_xmltv_timestamp_as_utc(self) -> None:
        root = ET.Element("tv", {"data-generated-at": "2026-08-28T18:00:00-04:00"})

        self.assertEqual(
            update_m3u.epg_generated_at(ET.tostring(root)),
            datetime(2026, 8, 28, 22, tzinfo=timezone.utc),
        )
        self.assertIsNone(update_m3u.epg_generated_at(b"<tv"))

    def test_red_bull_spanish_uses_chile_regional_guide(self) -> None:
        self.assertEqual(
            "https://www.redbull.tv/es_CL/epg",
            update_m3u.RED_BULL_SPANISH_EPG_PAGE,
        )

    def test_red_bull_spanish_does_not_fallback_to_global_api(self) -> None:
        now = datetime(2026, 9, 12, 20, tzinfo=timezone.utc)
        with patch.object(
            red_bull,
            "red_bull_page_schedule",
            side_effect=RuntimeError("pagina regional no disponible"),
        ), patch.object(
            # Conexion chilena: se lee la pagina en vivo (y aqui falla).
            red_bull, "red_bull_request_country", return_value="cl"
        ), patch.object(red_bull, "red_bull_api_schedule") as global_api:
            schedules, sources, errors = update_m3u.fetch_red_bull_schedules(
                {update_m3u.RED_BULL_CHILE_ID}, now
            )

        self.assertEqual({}, schedules)
        self.assertEqual(set(), sources)
        self.assertIn(
            f"red_bull:{update_m3u.RED_BULL_CHILE_ID}",
            errors,
        )
        global_api.assert_not_called()

    def test_red_bull_spanish_schedule_is_marked_as_regional_official(self) -> None:
        now = datetime(2026, 9, 12, 20, tzinfo=timezone.utc)
        cards = [
            {
                "start_time": (now + timedelta(minutes=index * 30)).isoformat(),
                "end_time": (now + timedelta(minutes=(index + 1) * 30)).isoformat(),
                "title": f"Batalla oficial {index}",
                "lang": "es",
            }
            for index in range(5)
        ]
        output, status = update_m3u.build_epg(
            {},
            [channel("Red Bull TV Español", update_m3u.RED_BULL_CHILE_ID)],
            {update_m3u.RED_BULL_CHILE_ID: cards},
            now=now,
        )

        root = ET.fromstring(output)
        programme_titles = [
            element.text
            for element in root.findall("programme/title")
            if element.text
        ]
        self.assertIn("Batalla Oficial 0", programme_titles)
        self.assertEqual(
            "red-bull-es-oficial-page",
            status["guide_sources"][update_m3u.RED_BULL_CHILE_ID],
        )

    def test_chv_parser_extracts_official_weekly_cards(self) -> None:
        days = []
        for index, day_name in enumerate(
            ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
        ):
            days.append(
                f'''
                <div class="schedule-section__list" data-day="{day_name}">
                  <article class="schedule-card">
                    <div class="schedule-card__hour">09:30</div>
                    <strong class="schedule-card__title"><a>NOTICIAS {day_name}</a></strong>
                  </article>
                </div>
                '''
            )

        schedules = update_m3u.chv_schedule_items("\n".join(days))

        self.assertEqual(7, len(schedules))
        self.assertEqual("NOTICIAS lunes", schedules[0][0][1])
        self.assertEqual("09:30", schedules[3][0][0].strftime("%H:%M"))

    def test_official_chv_schedule_overrides_aggregated_schedule(self) -> None:
        now = datetime(2026, 8, 24, 12, tzinfo=timezone.utc)
        html = "".join(
            f'''
            <div class="schedule-section__list">
              <article class="schedule-card">
                <div class="schedule-card__hour">{hour:02d}:00</div>
                <div class="schedule-card__title"><a>PROGRAMA OFICIAL {index}</a></div>
              </article>
            </div>
            '''
            for index, hour in enumerate((9, 10, 11, 12, 13, 14, 15))
        )
        with patch.object(
            chv,
            "fetch_bytes",
            return_value=(200, html.encode("utf-8"), update_m3u.CHV_PROGRAMMING_PAGE),
        ):
            official, error = update_m3u.fetch_chv_official_epg(
                [channel("CHV", "0106")], now
            )

        self.assertIsNone(error)
        self.assertIsNotNone(official)
        aggregated = ET.Element("tv")
        bad = ET.SubElement(
            aggregated,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=25)),
                "channel": "0106",
            },
        )
        ET.SubElement(bad, "title").text = "AGREGADA INCORRECTA"

        output, status = update_m3u.build_epg(
            {
                # Zapping y TecnoCentro mandan en CHV (la oficial omite los
                # noticieros); sin ellos, la oficial sigue ganándole a la agregada.
                "cl": ET.tostring(aggregated, encoding="utf-8"),
                update_m3u.CHV_OFFICIAL_EPG_SOURCE: official,
            },
            [channel("CHV", "0106")],
            {},
            now=now,
        )
        root = ET.fromstring(output)
        titles = [
            item.findtext("title", "")
            for item in root.findall("./programme[@channel='0106']")
        ]
        self.assertIn("Programa Oficial 3", titles)
        self.assertNotIn("AGREGADA INCORRECTA", titles)
        self.assertEqual(
            update_m3u.CHV_OFFICIAL_EPG_SOURCE,
            root.find("./channel[@id='0106']").get("data-guide-source"),
        )
        self.assertGreater(status["programmes"], 0)

    def test_dw_english_parser_and_official_source_use_english_schedule(self) -> None:
        now = datetime(2026, 8, 24, 12, tzinfo=timezone.utc)
        records = []
        for index in range(5):
            start = now + timedelta(hours=index)
            stop = start + timedelta(hours=1)
            records.append(
                "{"
                f'"startDate":"{start.strftime("%Y-%m-%dT%H:%M:%SZ")}",'
                f'"endDate":"{stop.strftime("%Y-%m-%dT%H:%M:%SZ")}",'
                '"program":{"name":"DW NEWS"},'
                f'"programElement":{{"name":"WORLD UPDATE {index}"}}'
                "}"
            )
        html = "<script>" + ",".join(records) + "</script>"

        slots = update_m3u.dw_english_schedule_slots(html)
        self.assertEqual(5, len(slots))
        self.assertEqual("DW News: World Update 0", slots[0][2])

        with patch.object(
            dw,
            "fetch_bytes",
            return_value=(
                200,
                html.encode("utf-8"),
                update_m3u.DW_ENGLISH_PROGRAMMING_PAGE,
            ),
        ):
            official, error = update_m3u.fetch_dw_english_official_epg(
                [channel("DW English", "DWEnglish.de")], now
            )

        self.assertIsNone(error)
        self.assertIsNotNone(official)
        root = ET.fromstring(official)
        self.assertEqual(
            "DW News: World Update 0",
            root.find("./programme").findtext("title"),
        )

    def test_dw_spanish_uses_official_spanish_schedule_not_international_epg(self) -> None:
        self.assertNotIn("DW.de", update_m3u.EPG_PROGRAMME_SOURCES)
        now = datetime(2026, 8, 24, 12, tzinfo=timezone.utc)
        records = []
        for index in range(5):
            start = now + timedelta(hours=index)
            stop = start + timedelta(hours=1)
            records.append(
                "{"
                f'"startDate":"{start.strftime("%Y-%m-%dT%H:%M:%SZ")}",'
                f'"endDate":"{stop.strftime("%Y-%m-%dT%H:%M:%SZ")}",'
                '"program":{"name":"DW NOTICIAS"},'
                f'"programElement":{{"name":"ACTUALIDAD LATINOAMERICANA {index}"}}'
                "}"
            )
        html = "<script>" + ",".join(records) + "</script>"

        with patch.object(
            dw,
            "fetch_bytes",
            return_value=(
                200,
                html.encode("utf-8"),
                update_m3u.DW_SPANISH_PROGRAMMING_PAGE,
            ),
        ):
            official, error = update_m3u.fetch_dw_spanish_official_epg(
                [channel("DW Español", "DW.de")], now
            )

        self.assertIsNone(error)
        self.assertIsNotNone(official)
        output, status = update_m3u.build_epg(
            {update_m3u.DW_SPANISH_OFFICIAL_EPG_SOURCE: official},
            [channel("DW Español", "DW.de")],
            {},
            now=now,
        )
        root = ET.fromstring(output)
        titles = [
            item.findtext("title", "")
            for item in root.findall("./programme[@channel='DW.de']")
        ]
        self.assertIn(
            "DW Noticias: Actualidad Latinoamericana 0",
            titles,
        )
        self.assertNotIn("The Day", titles)
        self.assertEqual(
            update_m3u.DW_SPANISH_OFFICIAL_EPG_SOURCE,
            root.find("./channel[@id='DW.de']").get("data-guide-source"),
        )
        self.assertGreater(status["programmes"], 0)

    def test_zapping_dwe_is_dw_spanish_and_only_gives_synopses(self) -> None:
        # ``dwe`` publica DW Español: no rellena la parrilla de DW English.
        self.assertNotIn("DWEnglish.de", update_m3u.ZAPPING_EPG_CHANNELS)
        self.assertEqual("dwe", update_m3u.ZAPPING_DESCRIPTION_CHANNELS["DW.de"])
        self.assertNotIn(
            update_m3u.ZAPPING_EPG_SOURCE,
            [source for source, _ in update_m3u.epg_source_chain("DW.de")],
        )

    def _donation_epg(self, official_title: str, zapping_title: str, *, shift=timedelta(0)):
        now = datetime(2026, 8, 24, 12, tzinfo=timezone.utc)
        start = now - timedelta(minutes=30)
        stop = now + timedelta(hours=1)
        official = ET.Element("tv")
        programme = ET.SubElement(
            official,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(start),
                "stop": update_m3u.xmltv_format_chile(stop),
                "channel": "0102",
            },
        )
        ET.SubElement(programme, "title").text = official_title
        zapping = ET.Element("tv")
        donor = ET.SubElement(
            zapping,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(start + shift),
                "stop": update_m3u.xmltv_format_chile(stop + shift),
                "channel": update_m3u.ZAPPING_DESCRIPTION_ID_PREFIX + "0102",
            },
        )
        ET.SubElement(donor, "title").text = zapping_title
        ET.SubElement(donor, "desc").text = "Michael Knight y KITT luchan contra el crimen."
        la_red = next(s for s in update_m3u.OFFICIAL_EPG_SOURCES if "0102" in s.targets)
        output, _ = update_m3u.build_epg(
            {
                la_red.name: ET.tostring(official, encoding="utf-8"),
                update_m3u.ZAPPING_EPG_SOURCE: ET.tostring(zapping, encoding="utf-8"),
            },
            [channel("La Red", "0102")],
            {},
            now=now,
        )
        root = ET.fromstring(output)
        return [
            (item.findtext("title"), item.findtext("desc"))
            for item in root.findall("./programme[@channel='0102']")
        ]

    def test_synopsis_is_donated_when_time_and_title_match(self) -> None:
        programmes = self._donation_epg("El Auto Fantástico (estreno)", "El auto fantástico")
        self.assertIn(
            ("El Auto Fantástico (Estreno)", "Michael Knight y KITT luchan contra el crimen."),
            programmes,
        )

    def test_synopsis_is_not_donated_to_another_programme(self) -> None:
        programmes = self._donation_epg("Miami Vice", "El auto fantástico")
        self.assertTrue(all(desc is None for title, desc in programmes if title == "Miami Vice"))

    def test_synopsis_is_not_donated_from_another_day(self) -> None:
        programmes = self._donation_epg(
            "El Auto Fantástico", "El auto fantástico", shift=timedelta(hours=24)
        )
        self.assertTrue(all(desc is None for title, desc in programmes if title == "El Auto Fantástico"))

    def test_description_only_programmes_never_enter_the_schedule(self) -> None:
        programmes = self._donation_epg("Miami Vice", "El auto fantástico")
        self.assertNotIn("El auto fantástico", [title for title, _ in programmes])

    def test_title_matching_handles_brand_and_series_names(self) -> None:
        match = update_m3u.epg_titles_match
        self.assertTrue(match("Chilevisión noticias central", "CHV Noticias central"))
        self.assertTrue(match("Teletrece AM", "Teletrece A.M."))
        self.assertTrue(match("A fondo: Guerra en Ucrania", "A fondo - Debates sin rodeos"))
        self.assertTrue(match("ZonaDocu", "Zona docu"))
        self.assertFalse(match("24 Horas Central", "24 Horas al día"))
        self.assertFalse(match("El tiempo", "Detrás del muro"))

    def test_final_epg_titles_are_not_all_uppercase(self) -> None:
        now = datetime(2026, 8, 24, 12, tzinfo=timezone.utc)
        source_root = ET.Element("tv")
        programme = ET.SubElement(
            source_root,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=25)),
                "channel": "0104",
            },
        )
        ET.SubElement(programme, "title").text = "THE DAY NEWS"

        output, _ = update_m3u.build_epg(
            {update_m3u.ZAPPING_EPG_SOURCE: ET.tostring(source_root, encoding="utf-8")},
            [channel("TVN", "0104")],
            {},
            now=now,
        )

        root = ET.fromstring(output)
        self.assertEqual(
            "The Day News",
            root.find("./programme[@channel='0104']").findtext("title"),
        )
        self.assertEqual("verified-source-only", root.get("data-description-policy"))

    def test_descriptions_keep_real_synopsis_and_drop_source_boilerplate(self) -> None:
        root = ET.Element("tv")
        real = ET.SubElement(root, "programme", {"channel": "real"})
        ET.SubElement(real, "desc", {"lang": "es"}).text = (
            "<p>Una mirada breve a la historia y sus protagonistas.</p>"
        )
        duplicate = ET.SubElement(real, "desc", {"lang": "es"})
        duplicate.text = "Una sinopsis real mucho más completa para el mismo programa."
        metadata = ET.SubElement(root, "programme", {"channel": "metadata"})
        ET.SubElement(metadata, "desc", {"lang": "es"}).text = (
            "Programación oficial consultada en TVN."
        )
        technical = ET.SubElement(root, "programme", {"channel": "technical"})
        ET.SubElement(technical, "desc", {"lang": "es"}).text = (
            "Programación continua de la señal en vivo; no publica una parrilla "
            "horaria XMLTV estable."
        )

        status = update_m3u.sanitize_xmltv_descriptions(root)

        self.assertEqual({"programmes": 1, "channels": 1}, status)
        self.assertEqual(
            "Una sinopsis real mucho más completa para el mismo programa.",
            real.findtext("desc"),
        )
        self.assertIsNone(metadata.find("desc"))
        self.assertIsNone(technical.find("desc"))

    def test_mexico_epgshare_mapping_covers_telehit(self) -> None:
        self.assertEqual(
            update_m3u.EPG_SOURCES["mx1"],
            "https://epgshare01.online/epgshare01/epg_ripper_MX1.xml.gz",
        )
        update_m3u.apply_epg_overrides()
        # 2026-10-24: Telehit Música usa Claro Guatemala (Mixología); distinto de Telehit.
        # 2026-11-01: EPGShare MX1 (misma parrilla) primero; Claro Guatemala de respaldo.
        self.assertEqual(
            update_m3u.EPG_PROGRAMME_SOURCES["TelehitMusica.mx@SD"],
            ("mx1", "Canal.Telehit.Música.mx"),
        )
        self.assertIn(("mx1", "Canal.Telehit.Música.mx"),
                      update_m3u.epg_source_chain("TelehitMusica.mx@SD"))

    def test_hbo_uses_gatotv_from_overrides(self) -> None:
        # 2026-11-02 (pedido del usuario «Para HBOs saca de GatoTV»): un override GatoTV registra
        # su slug y deja la guía anterior de respaldo.
        target = "PublicDirect.9b6311dbc0425cf6e545649a"
        update_m3u.apply_epg_overrides()
        self.assertEqual(("gatotv", "gatotv:hbo_latinoamerica"), update_m3u.EPG_PROGRAMME_SOURCES[target])
        self.assertEqual("hbo_latinoamerica", update_m3u.GATOTV_CHANNELS[target])
        self.assertIn(("mx1", "Canal.HBO.(México).mx"), update_m3u.epg_source_chain(target))

    def test_epgshare_scope_skips_feeds_without_catalogue_targets(self) -> None:
        sources = update_m3u.epgshare_source_names_for(
            [
                channel("TVN", "0104"),
                channel("La Red", "0102"),
            ]
        )

        self.assertEqual(sources, frozenset({"cl"}))
        self.assertNotIn("au1", update_m3u.EPG_SOURCES)
        self.assertNotIn("sg1", update_m3u.EPG_SOURCES)
        self.assertNotIn("ng1", update_m3u.EPG_SOURCES)

    def test_mexico_epgshare_mapping_produces_named_programmes(self) -> None:
        now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
        source_root = ET.Element("tv")
        for source_id, title in (
            ("Canal.Telehit.Música.mx", "Top 10"),
        ):
            ET.SubElement(source_root, "channel", {"id": source_id})
            programme = ET.SubElement(
                source_root,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(
                        now - timedelta(hours=1)
                    ),
                    "stop": update_m3u.xmltv_format_chile(
                        now + timedelta(hours=25)
                    ),
                    "channel": source_id,
                },
            )
            ET.SubElement(programme, "title").text = title

        output, status = update_m3u.build_epg(
            {"mx1": ET.tostring(source_root, encoding="utf-8")},
            [
                channel("Telehit Música", "TelehitMusica.mx@SD"),
            ],
            {},
            now=now,
        )

        root = ET.fromstring(output)
        self.assertEqual(
            root.find("./programme[@channel='TelehitMusica.mx@SD']").findtext(
                "title"
            ),
            "Top 10",
        )
        self.assertEqual(
            status["guide_sources"]["TelehitMusica.mx@SD"],
            "mx1",
        )

    def test_tvn3_survives_failure_from_another_zapping_page(self) -> None:
        now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
        channels = [channel("TVN3", "1437"), channel("Mega", "0105")]
        tvn3_rows = [
            (now - timedelta(hours=1), "Pasiones"),
            (now + timedelta(hours=11), "Calle 7"),
            (now + timedelta(hours=23), "Siempre lunes"),
            (now + timedelta(hours=35), "El dia menos pensado"),
        ]

        def fake_fetch(url, *_args, **_kwargs):
            if url == update_m3u.ZAPPING_NOWPLAYING_URL:
                return 200, b'{"data":{"schedule":{}}}', url
            if url.endswith("/tvn3/"):
                return 200, b"tvn3", url
            raise TimeoutError("fallo simulado independiente")

        def fake_rows(page_html: str):
            return tvn3_rows if page_html == "tvn3" else []

        with patch.object(zapping, "fetch_bytes", side_effect=fake_fetch), patch.object(
            zapping, "zapping_schedule_rows", side_effect=fake_rows
        ):
            source, errors = update_m3u.fetch_zapping_epg(channels, now)

        self.assertIsNotNone(source)
        self.assertNotIn("1437", errors)
        self.assertIn("0105", errors)
        source_root = ET.fromstring(source)
        self.assertEqual(
            {programme.get("channel") for programme in source_root.findall("programme")},
            {"1437"},
        )

        output, status = update_m3u.build_epg(
            {update_m3u.ZAPPING_EPG_SOURCE: source},
            [channels[0]],
            {},
            now=now,
        )
        output_root = ET.fromstring(output)
        tvn3 = output_root.find("./channel[@id='1437']")
        self.assertIsNotNone(tvn3)
        self.assertEqual(tvn3.findtext("url"), update_m3u.TVN3_OFFICIAL_PAGE)
        self.assertEqual(tvn3.get("data-guide-source"), update_m3u.ZAPPING_EPG_SOURCE)
        self.assertGreater(status["programmes"], 0)

    def test_tvn3_uses_public_nowplaying_when_html_is_geoblocked(self) -> None:
        now = datetime(2026, 8, 28, 18, tzinfo=timezone.utc)
        channels = [channel("TVN3", "1437")]
        cards = [
            {
                "start_time": int((now - timedelta(hours=1)).timestamp()),
                "end_time": int(now.timestamp()),
                "title": "Siempre lunes",
            },
            {
                "start_time": int(now.timestamp()),
                "end_time": int((now + timedelta(hours=1)).timestamp()),
                "title": "¿Dónde está Elisa?",
            },
            {
                "start_time": int((now + timedelta(hours=1)).timestamp()),
                "end_time": int((now + timedelta(hours=2)).timestamp()),
                "title": "Legado: tierra adentro",
            },
        ]
        payload = {
            "data": {
                "schedule": {
                    "tvn3": {
                        "past": [cards[0]],
                        "now": cards[1],
                        "next": [cards[2]],
                    }
                }
            }
        }

        def fake_fetch(url, *_args, **_kwargs):
            raise TimeoutError("Acceso denegado: Pais no permitido")

        curl_result = SimpleNamespace(
            stdout=json.dumps(payload, ensure_ascii=False).encode()
        )
        with patch.object(
            zapping, "fetch_bytes", side_effect=fake_fetch
        ), patch.object(
            update_m3u.subprocess, "run", return_value=curl_result
        ) as curl_run:
            source, errors = update_m3u.fetch_zapping_epg(channels, now)

        self.assertIsNotNone(source)
        self.assertEqual(errors, {})
        self.assertEqual(2, curl_run.call_count)
        now_playing_command = curl_run.call_args_list[0].args[0]
        self.assertIn("--connect-to", now_playing_command)
        self.assertIn(
            "charly.zappingtv.com:443:cl-apig.zappingtv.com:443",
            now_playing_command,
        )
        page_command = curl_run.call_args_list[1].args[0]
        self.assertIn(
            "guia.zappingtv.com:443:cl-apig.zappingtv.com:443",
            page_command,
        )
        root = ET.fromstring(source)
        programmes = root.findall("programme")
        self.assertEqual(len(programmes), 3)
        self.assertEqual(
            [programme.findtext("title") for programme in programmes],
            ["Siempre lunes", "¿Dónde está Elisa?", "Legado: tierra adentro"],
        )
        self.assertEqual({item.get("channel") for item in programmes}, {"1437"})

        output, status = update_m3u.build_epg(
            {update_m3u.ZAPPING_EPG_SOURCE: source}, channels, {}, now=now
        )
        output_root = ET.fromstring(output)
        tvn3 = output_root.find("./channel[@id='1437']")
        self.assertEqual(tvn3.get("data-guide"), "parrilla real parcial")
        self.assertEqual(status["programmes"], 3)
        self.assertNotIn(
            "TVN3",
            [item.findtext("title") for item in output_root.findall("programme")],
        )

    def test_principal_channel_without_real_source_stays_pending_without_filler(self) -> None:
        now = datetime(2026, 8, 28, 18, microsecond=914576, tzinfo=timezone.utc)
        real = channel("TVN", "0104")
        real_doc = ET.Element("tv")
        programme = ET.SubElement(
            real_doc,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=25)),
                "channel": "Canal.TVN.(Chile).cl",
            },
        )
        ET.SubElement(programme, "title").text = "Programa real"
        output, status = update_m3u.build_epg(
            {"cl": ET.tostring(real_doc)},
            [channel("Canal sin fuente", "unknown.channel"), real],
            {},
            now=now,
            coverage_required_ids={"unknown.channel"},
        )

        root = ET.fromstring(output)
        entry = root.find("./channel[@id='unknown.channel']")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.get("data-guide"), "pendiente de guia")
        self.assertEqual(entry.get("data-guide-source"), "pendiente")
        programmes = root.findall("./programme[@channel='unknown.channel']")
        self.assertEqual(programmes, [])
        self.assertEqual(status["pending_channels"], ["unknown.channel"])
        self.assertEqual(status["continuity_blocks_added"], 0)
        main_status = update_m3u.validate_main_playlist_epg(
            [channel("Canal sin fuente", "unknown.channel")],
            data=output,
            now=now,
        )
        self.assertFalse(main_status["ok"])

    def test_tecnocentro_drops_interleaved_overlapping_schedule(self) -> None:
        # TNT Sports Premium (2026-10-31): la página intercala una segunda parrilla.
        def item(start, stop, title):
            return ('<div class="schedule-item"><div class="schedule-time">'
                    f'{start} - {stop}</div><div class="schedule-title">{title}</div></div>')
        page = "".join([
            item("13:30", "15:30", "Coquimbo vs. La Calera"),
            item("14:15", "15:15", "Intercalado"),
            item("15:30", "17:30", "Colo-Colo vs. U. de Chile"),
            item("17:15", "19:15", "Otro intercalado"),
            item("17:30", "18:00", "Previa"),
        ]).encode()
        now = datetime(2026, 10, 31, 16, tzinfo=timezone.utc)
        def fetch(url, *args, **kwargs):
            return 200, (page if "date=2026-10-31" in url else b""), {}
        with patch.object(tecnocentro, "fetch_bytes", side_effect=fetch):
            data, errors = tecnocentro.fetch_tecnocentro_epg([channel("TVN", "0104")], now)
        titles = [p.findtext("title") for p in ET.fromstring(data).findall("programme")]
        self.assertEqual(["Coquimbo vs. La Calera", "Colo-Colo vs. U. de Chile", "Previa"], titles)
        self.assertEqual({}, errors)

    def test_partial_official_guide_uses_tecnocentro_backup(self) -> None:
        now = datetime(2026, 9, 26, 18, tzinfo=timezone.utc)
        tvn = channel("TVN", "0104")
        official = ET.Element("tv")
        official_programme = ET.SubElement(
            official,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=3)),
                "channel": "Canal.TVN.(Chile).cl",
            },
        )
        ET.SubElement(official_programme, "title", {"lang": "es"}).text = (
            "Programa oficial"
        )
        tecnocentro = ET.Element("tv")
        backup_programme = ET.SubElement(
            tecnocentro,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now + timedelta(hours=3)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=20)),
                "channel": "LCH1225",
            },
        )
        ET.SubElement(backup_programme, "title", {"lang": "es"}).text = (
            "Parrilla TecnoCentro"
        )

        output, status = update_m3u.build_epg(
            {
                "cl": ET.tostring(official),
                "tecnocentro": ET.tostring(tecnocentro),
            },
            [tvn],
            {},
            now=now,
            coverage_required_ids={tvn.tvg_id},
        )

        root = ET.fromstring(output)
        titles = [
            programme.findtext("title")
            for programme in root.findall("./programme[@channel='0104']")
        ]
        self.assertIn("Programa Oficial", titles)
        self.assertIn("Parrilla TecnoCentro", titles)
        self.assertNotIn("0104", status["pending_channels"])
        entry = root.find("./channel[@id='0104']")
        # La fuente informada es la de más prioridad que aportó programas.
        self.assertEqual(entry.get("data-guide-source"), "cl")

    def test_backup_never_overlaps_real_guide_blocks(self) -> None:
        now = datetime(2026, 9, 26, 18, tzinfo=timezone.utc)
        tvn = channel("TVN", "0104")
        official = ET.Element("tv")
        official_programme = ET.SubElement(
            official,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=8)),
                "channel": "Canal.TVN.(Chile).cl",
            },
        )
        ET.SubElement(official_programme, "title", {"lang": "es"}).text = (
            "Programa oficial"
        )
        tecnocentro = ET.Element("tv")
        overlapping = ET.SubElement(
            tecnocentro,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now + timedelta(hours=2)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=10)),
                "channel": "LCH1225",
            },
        )
        ET.SubElement(overlapping, "title", {"lang": "es"}).text = "Bloque repetido"

        output, _ = update_m3u.build_epg(
            {
                "cl": ET.tostring(official),
                "tecnocentro": ET.tostring(tecnocentro),
            },
            [tvn],
            {},
            now=now,
            coverage_required_ids={tvn.tvg_id},
        )

        root = ET.fromstring(output)
        programmes = root.findall("./programme[@channel='0104']")
        titles = [programme.findtext("title") for programme in programmes]
        # El respaldo solo aporta lo que queda después de la parrilla oficial,
        # recortado a su fin: sin solape y sin hueco.
        self.assertEqual(titles, ["Programa Oficial", "Bloque Repetido"])
        self.assertEqual(programmes[0].get("stop"), programmes[1].get("start"))
        self.assertEqual(
            update_m3u.xmltv_datetime(programmes[1].get("start")),
            now + timedelta(hours=8),
        )

    def test_backup_blocks_inside_the_real_guide_are_dropped_even_in_the_past(self) -> None:
        now = datetime(2026, 9, 26, 18, tzinfo=timezone.utc)
        slots = [(-10, -6), (-6, -1), (-1, 3)]
        official = ET.Element("tv")
        for start, stop in slots:
            programme = ET.SubElement(official, "programme", {
                "start": update_m3u.xmltv_format_chile(now + timedelta(hours=start)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=stop)),
                "channel": "Canal.TVN.(Chile).cl",
            })
            ET.SubElement(programme, "title").text = f"Oficial {start}"
        tecnocentro = ET.Element("tv")
        for start, stop in [(-9, -5), (-5, -1), (2, 30)]:
            programme = ET.SubElement(tecnocentro, "programme", {
                "start": update_m3u.xmltv_format_chile(now + timedelta(hours=start)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=stop)),
                "channel": "LCH1225",
            })
            ET.SubElement(programme, "title").text = f"Respaldo {start}"

        output, _ = update_m3u.build_epg(
            {"cl": ET.tostring(official), "tecnocentro": ET.tostring(tecnocentro)},
            [channel("TVN", "0104")],
            {},
            now=now,
            coverage_required_ids={"0104"},
        )

        programmes = sorted(
            (
                update_m3u.xmltv_datetime(item.get("start")),
                update_m3u.xmltv_datetime(item.get("stop")),
                item.findtext("title"),
            )
            for item in ET.fromstring(output).findall("./programme[@channel='0104']")
        )
        # «Oficial -10» terminó hace 6 h: queda fuera por EPG_PAST_RETENTION.
        self.assertEqual(
            [title for _start, _stop, title in programmes],
            ["Oficial -6", "Oficial -1", "Respaldo 2"],
        )
        for previous, current in zip(programmes, programmes[1:]):
            self.assertLessEqual(previous[1], current[0])
        self.assertEqual(programmes[-1][0], now + timedelta(hours=3))

    def test_programmes_that_ended_long_ago_are_not_published(self) -> None:
        now = datetime(2026, 10, 9, 18, tzinfo=timezone.utc)
        source = ET.Element("tv")
        for start, stop in [(-72, -70), (-8, -7), (-7, -2), (-2, 30)]:
            programme = ET.SubElement(source, "programme", {
                "start": update_m3u.xmltv_format_chile(now + timedelta(hours=start)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=stop)),
                "channel": "Canal.TVN.(Chile).cl",
            })
            ET.SubElement(programme, "title").text = f"Programa {start}"

        output, _ = update_m3u.build_epg(
            {"cl": ET.tostring(source)},
            [channel("TVN", "0104")],
            {},
            now=now,
            coverage_required_ids={"0104"},
        )

        titles = [item.findtext("title")
                  for item in ET.fromstring(output).findall("./programme[@channel='0104']")]
        self.assertNotIn("Programa -72", titles)
        self.assertNotIn("Programa -8", titles)
        self.assertIn("Programa -7", titles)
        self.assertIn("Programa -2", titles)

    def test_zapping_channels_with_tecnocentro_guide_keep_it_as_continuation(self) -> None:
        # Zapping solo publica el programa actual y los siguientes: si el canal
        # tiene parrilla TecnoCentro, esta debe quedar como continuación.
        for target_id, (source_name, source_id) in update_m3u.EPG_PROGRAMME_SOURCES.items():
            if source_name == "tecnocentro" and target_id in update_m3u.ZAPPING_EPG_CHANNELS:
                self.assertEqual(
                    update_m3u.TECNOCENTRO_BACKUP_CHANNELS.get(target_id), source_id, target_id
                )

    def test_free_segments_fill_before_between_and_after(self) -> None:
        base = datetime(2026, 9, 30, 3, 0, tzinfo=timezone.utc)
        hour = timedelta(hours=1)
        covered = [(base, base + hour), (base + 2 * hour, base + 3 * hour)]
        segments = update_m3u.free_segments

        self.assertEqual(
            segments(base - hour, base + 4 * hour, covered),
            [(base - hour, base), (base + hour, base + 2 * hour), (base + 3 * hour, base + 4 * hour)],
        )
        self.assertEqual(segments(base, base + hour, covered), [])
        self.assertEqual(
            segments(base + hour / 2, base + hour + hour / 2, covered),
            [(base + hour, base + hour + hour / 2)],
        )
        # Menos de un minuto libre no se publica.
        self.assertEqual(
            segments(base - timedelta(seconds=30), base + hour, covered), []
        )

    def _merge(self, now, documents):
        output, status = update_m3u.build_epg(
            {name: ET.tostring(root) for name, root in documents.items()},
            [channel("TVN", "0104")],
            {},
            now=now,
            coverage_required_ids={"0104"},
        )
        return sorted(
            (
                update_m3u.xmltv_datetime(item.get("start")),
                update_m3u.xmltv_datetime(item.get("stop")),
                item.findtext("title"),
            )
            for item in ET.fromstring(output).findall("./programme[@channel='0104']")
        ), status

    @staticmethod
    def _guide(channel_id, now, slots):
        root = ET.Element("tv")
        for start, stop, title in slots:
            programme = ET.SubElement(root, "programme", {
                "start": update_m3u.xmltv_format_chile(now + timedelta(hours=start)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=stop)),
                "channel": channel_id,
            })
            ET.SubElement(programme, "title").text = title
        return root

    def test_lower_sources_fill_gaps_around_the_official_guide(self) -> None:
        now = datetime(2026, 9, 26, 18, tzinfo=timezone.utc)
        official = self._guide("0104", now, [(0, 2, "Oficial A"), (4, 6, "Oficial B")])
        tecnocentro = self._guide("LCH1225", now, [(-1, 1, "Respaldo 1"), (1, 5, "Respaldo 2"), (5, 30, "Respaldo 3")])

        programmes, status = self._merge(
            now, {update_m3u.TVN_OFFICIAL_EPG_SOURCE: official, "tecnocentro": tecnocentro}
        )

        self.assertEqual(
            [(round((a - now).total_seconds() / 3600), round((b - now).total_seconds() / 3600), t)
             for a, b, t in programmes],
            [(-1, 0, "Respaldo 1"), (0, 2, "Oficial A"), (2, 4, "Respaldo 2"),
             (4, 6, "Oficial B"), (6, 30, "Respaldo 3")],
        )
        self.assertNotIn("0104", status["pending_channels"])

    def test_returning_official_guide_replaces_the_published_fallback(self) -> None:
        now = datetime(2026, 9, 26, 18, tzinfo=timezone.utc)
        published = self._guide("0104", now, [(-12, -7, "Muy viejo"), (-2, 10, "Publicado"), (10, 24, "Publicado 2")])
        official = self._guide("0104", now, [(-1, 3, "Oficial nuevo")])

        programmes, _status = self._merge(
            now,
            {
                update_m3u.TVN_OFFICIAL_EPG_SOURCE: official,
                update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE: published,
            },
        )

        self.assertEqual(
            [(round((a - now).total_seconds() / 3600), round((b - now).total_seconds() / 3600), t)
             for a, b, t in programmes],
            [(-2, -1, "Publicado"), (-1, 3, "Oficial Nuevo"), (3, 10, "Publicado"), (10, 24, "Publicado 2")],
        )

    def test_la_red_never_uses_forbidden_sources(self) -> None:
        chain = update_m3u.epg_source_chain("0102")
        self.assertEqual(chain[0], (update_m3u.LA_RED_OFFICIAL_EPG_SOURCE, "0102"))
        self.assertNotIn(("cl", "Canal.La.Red.(Chile).cl"), chain)
        self.assertNotIn((update_m3u.ZAPPING_EPG_SOURCE, "0102"), chain)
        self.assertEqual(chain[-1], (update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, "0102"))

    def test_source_chain_priority_for_a_zapping_channel(self) -> None:
        chain = update_m3u.epg_source_chain("Meganoticias.cl")
        self.assertEqual(
            chain,
            [
                (update_m3u.ZAPPING_EPG_SOURCE, "Meganoticias.cl"),
                ("tecnocentro", "LCH7159"),
                (update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, "Meganoticias.cl"),
            ],
        )

    def test_tecnocentro_backup_channels_are_downloaded(self) -> None:
        now = datetime(2026, 9, 26, 18, tzinfo=timezone.utc)
        calls: list[str] = []

        def fake_fetch(url, headers, timeout=None, limit=None):
            calls.append(url)
            return 200, b"<html></html>", headers

        with patch.object(
            tecnocentro, "fetch_bytes", side_effect=fake_fetch
        ), patch.object(
            tecnocentro, "tecnocentro_schedule_items", return_value=[]
        ):
            data, errors = update_m3u.fetch_tecnocentro_epg(
                [
                    channel("TVN", "0104"),
                    channel("Meganoticias", "Meganoticias.cl"),
                ],
                now,
            )

        self.assertIsNone(data)
        self.assertTrue(any("channel=LCH1225" in url for url in calls))
        self.assertTrue(any("channel=LCH7159" in url for url in calls))
        self.assertIn("0104", errors)

    def test_existing_twelve_hour_guide_is_extended_for_the_next_refresh(self) -> None:
        now = datetime(2026, 8, 28, 18, tzinfo=timezone.utc)
        tvn = channel("TVN", "0104")
        root = ET.Element("tv", {"data-main-continuity-hours": "12"})
        ET.SubElement(root, "channel", {"id": tvn.tvg_id})
        programme = ET.SubElement(
            root,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(
                    now + update_m3u.EPG_MAIN_MINIMUM_FUTURE
                ),
                "channel": tvn.tvg_id,
            },
        )
        ET.SubElement(programme, "title", {"lang": "es"}).text = "Programa real"

        extended, added = update_m3u.ensure_main_epg_refresh_buffer(
            ET.tostring(root, encoding="utf-8"), {tvn.tvg_id}, now=now
        )
        extended_root = ET.fromstring(extended)

        self.assertGreater(added[tvn.tvg_id], 0)
        self.assertEqual(
            update_m3u.epg_coverage_gaps(
                extended,
                {tvn.tvg_id},
                now=now,
                minimum_future=update_m3u.EPG_MAIN_CONTINUITY_BUFFER,
            ),
            [],
        )
        self.assertEqual(extended_root.get("data-main-continuity-hours"), "18")
        self.assertTrue(
            update_m3u.validate_main_playlist_epg([tvn], data=extended, now=now)["ok"]
        )

    def test_main_schedule_never_uses_live_except_for_rewind(self) -> None:
        now = datetime(2026, 8, 28, 18, 0, 0, 914576, tzinfo=timezone.utc)
        tvn = channel("TVN", "0104")
        rewind = channel("Rewind TV", update_m3u.EPG_MAIN_LIVE_CHANNEL_ID)
        root = ET.Element("tv")
        for item in (tvn, rewind):
            ET.SubElement(root, "channel", {"id": item.tvg_id})

        def add_programme(
            channel_id: str, start: datetime, stop: datetime, title: str
        ) -> None:
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(start),
                    "stop": update_m3u.xmltv_format_chile(stop),
                    "channel": channel_id,
                },
            )
            ET.SubElement(programme, "title").text = title

        add_programme(
            "0104", now - timedelta(hours=1), now + timedelta(hours=2), "Live"
        )
        add_programme(
            "0104", now + timedelta(hours=2), now + timedelta(hours=4), "Noticias reales"
        )
        add_programme(
            "0104",
            now + timedelta(hours=40),
            now + timedelta(hours=41),
            "Programa de pasado mañana",
        )
        add_programme(
            update_m3u.EPG_MAIN_LIVE_CHANNEL_ID,
            now - timedelta(hours=1),
            now + timedelta(hours=2),
            "Título recibido del proveedor",
        )

        extended, _ = update_m3u.extend_main_epg_coverage(
            ET.tostring(root, encoding="utf-8"),
            {tvn.tvg_id, rewind.tvg_id},
            now=now,
        )
        output_root = ET.fromstring(extended)
        tvn_programmes = output_root.findall("./programme[@channel='0104']")
        rewind_programmes = output_root.findall(
            f"./programme[@channel='{rewind.tvg_id}']"
        )
        horizon = now.replace(microsecond=0) + update_m3u.EPG_MAIN_CONTINUITY_BUFFER

        self.assertIn("Noticias reales", [item.findtext("title") for item in tvn_programmes])
        self.assertTrue(
            all(item.findtext("title") != "Live" for item in tvn_programmes)
        )
        self.assertIn(
            update_m3u.EPG_MAIN_FALLBACK_TITLE,
            [item.findtext("title") for item in tvn_programmes],
        )
        self.assertTrue(rewind_programmes)
        self.assertTrue(
            all(item.findtext("title") == "Live" for item in rewind_programmes)
        )
        # La guía real se integra completa: el margen de 18 h es un mínimo,
        # no un tope. El Live de Rwnd redondea su final a la hora siguiente.
        self.assertIn(
            "Programa de pasado mañana",
            [item.findtext("title") for item in tvn_programmes],
        )
        rewind_last_stop = max(
            update_m3u.xmltv_datetime(item.get("stop", ""))
            for item in rewind_programmes
        )
        self.assertGreaterEqual(rewind_last_stop, horizon)
        self.assertEqual((0, 0, 0), (
            rewind_last_stop.minute,
            rewind_last_stop.second,
            rewind_last_stop.microsecond,
        ))
        self.assertTrue(
            update_m3u.validate_main_playlist_epg(
                [tvn, rewind], data=extended, now=now
            )["ok"]
        )

    def test_build_epg_leaves_internal_gaps_without_filler(self) -> None:
        now = datetime(2026, 8, 28, 18, tzinfo=timezone.utc)
        source_root = ET.Element("tv")
        for start, stop, title in (
            (now - timedelta(hours=1), now + timedelta(hours=2), "Bloque real A"),
            (now + timedelta(hours=4), now + timedelta(hours=30), "Bloque real B"),
        ):
            programme = ET.SubElement(
                source_root,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(start),
                    "stop": update_m3u.xmltv_format_chile(stop),
                    "channel": "Canal.TVN.(Chile).cl",
                },
            )
            ET.SubElement(programme, "title").text = title

        output, status = update_m3u.build_epg(
            {"cl": ET.tostring(source_root)},
            [channel("TVN", "0104")],
            {},
            now=now,
        )

        root = ET.fromstring(output)
        tvn = root.find("./channel[@id='0104']")
        self.assertEqual(tvn.get("data-guide"), "parrilla real parcial")
        technical = root.findall(
            "./programme[@channel='0104']/title[.='Live']"
        )
        self.assertEqual(len(technical), 0)
        self.assertEqual(status["continuity_blocks_added"], 0)
        self.assertNotEqual(
            update_m3u.epg_coverage_gaps(
                output,
                {"0104"},
                now=now,
                minimum_future=timedelta(hours=24),
            ),
            [],
        )

    def test_13go_uses_diego_y_glot_for_real_and_continuity_blocks(self) -> None:
        now = datetime(2026, 8, 28, 18, tzinfo=timezone.utc)
        source = b"""<?xml version="1.0" encoding="UTF-8"?>
<tv>
  <channel id="13kids"><display-name>13 Go</display-name></channel>
  <programme start="20260828170000 +0000" stop="20260828190000 +0000" channel="13kids">
    <title lang="es">Programa que no debe mostrarse</title>
    <sub-title lang="es">Episodio temporal</sub-title>
  </programme>
</tv>
"""

        output, status = update_m3u.build_epg(
            {update_m3u.CANAL13_13GO_EPG_SOURCE: source},
            [channel("13 Go", "13Kids.cl")],
            {},
            now=now,
        )

        root = ET.fromstring(output)
        channel_element = root.find("./channel[@id='13Kids.cl']")
        self.assertEqual(
            channel_element.get("data-guide"),
            "parrilla Diego y Glot + continuidad",
        )
        programmes = root.findall("./programme[@channel='13Kids.cl']")
        self.assertGreater(len(programmes), 1)
        self.assertEqual(
            {item.findtext("title") for item in programmes}, {"Diego Y Glot"}
        )
        self.assertFalse(any(item.find("sub-title") is not None for item in programmes))
        self.assertEqual(status["programmes"], len(root.findall("programme")))

    def test_official_tvn_json_never_populates_tvn3(self) -> None:
        now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
        channels = [channel("TVN", "0104"), channel("TVN3", "1437")]
        items = []
        for hour in range(8, 14):
            items.append(
                {
                    "senal": 5,
                    "fecha": "28/08/2026",
                    "horaInicio": f"{hour:02d}:00:00",
                    "horaTermino": f"{hour + 1:02d}:00:00",
                    "programa": f"Programa TVN {hour}",
                }
            )
        body = f"jsonp({json.dumps(items)});".encode()

        with patch.object(
            tvn,
            "fetch_bytes",
            return_value=(200, body, "https://estaticos.tvn.cl/epg/tvn/"),
        ):
            source, error = update_m3u.fetch_tvn_official_epg(channels, now)

        self.assertIsNone(error)
        self.assertIsNotNone(source)
        root = ET.fromstring(source)
        self.assertEqual(
            {programme.get("channel") for programme in root.findall("programme")},
            {"0104"},
        )

    def test_la_red_official_source_overrides_aggregated_schedule(self) -> None:
        now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
        la_red = channel("La Red", "0102")

        def source(channel_id: str, title: str) -> bytes:
            root = ET.Element("tv")
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                    "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=25)),
                    "channel": channel_id,
                },
            )
            ET.SubElement(programme, "title").text = title
            return ET.tostring(root, encoding="utf-8", xml_declaration=True)

        output, status = update_m3u.build_epg(
            {
                "cl": source("Canal.La.Red.(Chile).cl", "EPGShare incorrecta"),
                update_m3u.ZAPPING_EPG_SOURCE: source("0102", "Zapping incorrecta"),
                update_m3u.LA_RED_OFFICIAL_EPG_SOURCE: source(
                    "0102", "La Red oficial"
                ),
            },
            [la_red],
            {},
            now=now,
        )

        root = ET.fromstring(output)
        programme = root.find("./programme[@channel='0102']")
        self.assertEqual(programme.findtext("title"), "La Red Oficial")
        la_red_epg = root.find("./channel[@id='0102']")
        self.assertEqual(
            la_red_epg.get("data-guide-source"),
            update_m3u.LA_RED_OFFICIAL_EPG_SOURCE,
        )
        self.assertEqual(status["programmes"], 1)

    def test_epg_overlap_is_reported_without_invalidating_the_whole_guide(self) -> None:
        now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
        root = ET.Element("tv")
        ET.SubElement(root, "channel", {"id": "overlap.channel"})
        for start, stop, title in (
            (now - timedelta(hours=1), now + timedelta(hours=2), "Bloque A"),
            (now + timedelta(hours=1), now + timedelta(hours=25), "Bloque B"),
        ):
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(start),
                    "stop": update_m3u.xmltv_format_chile(stop),
                    "channel": "overlap.channel",
                },
            )
            ET.SubElement(programme, "title").text = title

        status = update_m3u.epg_status_from_xml(
            ET.tostring(root, encoding="utf-8", xml_declaration=True),
            {"overlap.channel"},
            now=now,
            minimum_future=timedelta(hours=24),
        )

        self.assertTrue(status["ok"])
        self.assertIn("overlap.channel", status["warnings"][0])

    def test_la_red_does_not_fallback_to_aggregated_epg(self) -> None:
        now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
        la_red = channel("La Red", "0102")

        def source(channel_id: str, title: str) -> bytes:
            root = ET.Element("tv")
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                    "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=25)),
                    "channel": channel_id,
                },
            )
            ET.SubElement(programme, "title").text = title
            return ET.tostring(root, encoding="utf-8", xml_declaration=True)

        output, status = update_m3u.build_epg(
            {
                "cl": source("Canal.TVN.(Chile).cl", "Programa real"),
                update_m3u.ZAPPING_EPG_SOURCE: source("0102", "Zapping no autorizada"),
            },
            [la_red, channel("TVN", "0104")],
            {},
            now=now,
        )

        root = ET.fromstring(output)
        titles = [item.findtext("title", "") for item in root.findall("programme")]
        self.assertFalse(any("no autorizada" in title for title in titles))
        self.assertIn("Programa Real", titles)
        la_red_epg = root.find("./channel[@id='0102']")
        self.assertEqual(la_red_epg.get("data-guide-source"), "pendiente")
        self.assertEqual(status["programmes"], 1)
        self.assertEqual(status["pending_channels"], ["0102"])

    def test_la_red_weekly_tabs_roll_forward_from_today(self) -> None:
        # Domingo 27-09 22:00 en Chile: la pestaña "mon" es mañana, no el lunes pasado.
        days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        page = "".join(
            f'<div class="tab_content shows-list {day}" id="{day}">'
            + "".join(
                f'<div class="item parent"><div class="hour"><p>{hour}</p></div>'
                f'<p class="programa-name">{day} {hour}</p></div>'
                for hour in ("07:00", "13:00", "21:00")
            )
            + "</div>"
            for day in days
        )
        now = datetime(2026, 9, 27, 22, tzinfo=update_m3u.CHILE_TIMEZONE)
        with patch.object(la_red, "fetch_bytes", return_value=(200, page.encode(), {})):
            body, error = update_m3u.fetch_la_red_official_epg([channel("La Red", "0102")], now)

        self.assertIsNone(error)
        root = ET.fromstring(body)
        starts = {
            item.findtext("title"): item.get("start")
            for item in root.findall("./programme[@channel='0102']")
        }
        self.assertTrue(starts["mon 07:00"].startswith("20260928070000"))
        self.assertTrue(starts["sun 21:00"].startswith("20260927210000"))
        self.assertTrue(starts["sat 21:00"].startswith("20261003210000"))

    def test_la_red_reuses_last_published_guide_when_official_is_down(self) -> None:
        now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
        la_red = channel("La Red", "0102")
        published = ET.Element("tv")
        programme = ET.SubElement(
            published,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=25)),
                "channel": "0102",
            },
        )
        ET.SubElement(programme, "title", {"lang": "es"}).text = "La Red publicada"

        output, status = update_m3u.build_epg(
            {
                "cl": ET.tostring(
                    ET.Element("tv"), encoding="utf-8", xml_declaration=True
                ),
                update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE: ET.tostring(
                    published, encoding="utf-8", xml_declaration=True
                ),
            },
            [la_red],
            {},
            now=now,
        )

        root = ET.fromstring(output)
        titles = [
            item.findtext("title")
            for item in root.findall("./programme[@channel='0102']")
        ]
        self.assertEqual(titles, ["La Red Publicada"])
        la_red_epg = root.find("./channel[@id='0102']")
        self.assertEqual(
            la_red_epg.get("data-guide-source"),
            update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE,
        )
        self.assertNotIn("0102", status["pending_channels"])

    def test_epg_reuses_only_main_playlist_ids_and_drops_retired_channels(self) -> None:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        active = channel("Canal activo", "active.channel")
        retired = channel("Canal retirado", "retired.channel")
        stale = channel("Canal antiguo", "stale.channel")

        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary = Path(temporary_directory)
            epg_path = temporary / "epg.xml"
            public_playlist = temporary / "m3u.m3u"
            root = ET.Element(
                "tv",
                {"data-generated-at": (now - timedelta(hours=1)).isoformat()},
            )
            for item in (active, retired, stale):
                ET.SubElement(root, "channel", {"id": item.tvg_id})
                programme = ET.SubElement(
                    root,
                    "programme",
                    {
                        "start": update_m3u.xmltv_format_chile(
                            now - timedelta(hours=1)
                        ),
                        "stop": update_m3u.xmltv_format_chile(
                            now + timedelta(days=8)
                        ),
                        "channel": item.tvg_id,
                    },
                )
                ET.SubElement(programme, "title").text = f"Programa {item.name}"
            epg_path.write_bytes(
                ET.tostring(root, encoding="utf-8", xml_declaration=True)
            )
            public_playlist.write_text(
                "#EXTM3U\n"
                '#EXTINF:-1 tvg-id="active.channel",Canal activo\n'
                "https://example.invalid/live.m3u8\n",
                encoding="utf-8",
            )
            catalog_path = temporary / "channel-catalog.m3u"
            catalog_path.write_text(
                "#EXTM3U\n"
                '#EXTINF:-1 tvg-id="active.channel",Canal activo\n'
                "https://example.invalid/live.m3u8\n",
                encoding="utf-8",
            )

            with patch.object(update_m3u, "EPG_PATH", epg_path), patch.object(
                update_m3u, "DEFAULT_PLAYLIST", public_playlist
            ), patch.object(update_m3u, "CHANNEL_CATALOG_PATH", catalog_path), patch.object(
                update_m3u, "load_epg_l2_map", return_value={}
            ):
                status = update_m3u.refresh_epg([active, retired])
            published_root = ET.fromstring(epg_path.read_bytes())

        self.assertTrue(status["reused"])
        self.assertEqual(status["channels"], 1)
        self.assertEqual(
            {item.get("id") for item in published_root.findall("channel")},
            {"active.channel"},
        )
        self.assertEqual(
            {item.get("channel") for item in published_root.findall("programme")},
            {"active.channel"},
        )
        self.assertEqual(published_root.get("data-epg-scope"), "m3u.m3u")

    def test_single_source_run_extends_a_stale_published_guide(self) -> None:
        # 2026-10-12: con los runners detenidos la guía publicada quedó corta y las
        # corridas de una sola fuente abortaban. Ahora la usan de respaldo.
        now = datetime.now(timezone.utc).replace(microsecond=0)
        active = channel("Canal activo", "active.channel")
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary = Path(temporary_directory)
            epg_path = temporary / "epg.xml"
            root = ET.Element("tv", {"data-generated-at": (now - timedelta(hours=12)).isoformat()})
            ET.SubElement(root, "channel", {"id": active.tvg_id})
            programme = ET.SubElement(root, "programme", {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=12)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=2)),
                "channel": active.tvg_id,
            })
            ET.SubElement(programme, "title").text = "Programa publicado"
            epg_path.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))
            playlist = temporary / "m3u.m3u"
            playlist.write_text(
                "#EXTM3U\n"
                '#EXTINF:-1 tvg-id="active.channel",Canal activo\n'
                "https://example.invalid/live.m3u8\n",
                encoding="utf-8",
            )
            with patch.object(update_m3u, "EPG_PATH", epg_path), patch.object(
                update_m3u, "DEFAULT_PLAYLIST", playlist
            ), patch.object(update_m3u, "CHANNEL_CATALOG_PATH", playlist), patch.object(
                update_m3u, "collect_epg_parts",
                lambda *args, **kwargs: {"tvn-oficial": update_m3u.EpgPart()},
            ):
                update_m3u.refresh_epg([active], force=True, parts_only=True)
            published = ET.fromstring(epg_path.read_bytes())

        titles = [item.findtext("title") for item in published.findall("programme")
                  if item.get("channel") == active.tvg_id]
        self.assertIn("Programa Publicado", titles)

    def test_main_playlist_epg_gate_requires_every_principal_channel(self) -> None:
        now = datetime(2026, 8, 29, 12, microsecond=914576, tzinfo=timezone.utc)
        principal = [channel("TVN", "0104"), channel("Meganoticias", "Meganoticias.cl")]

        root = ET.Element("tv", {"data-generated-at": now.isoformat()})
        for item in principal:
            ET.SubElement(
                root,
                "channel",
                {"id": item.tvg_id, "data-guide": "parrilla oficial"},
            )
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                    "stop": update_m3u.xmltv_format_chile(now + timedelta(days=8)),
                    "channel": item.tvg_id,
                },
            )
            ET.SubElement(programme, "title").text = f"Programa {item.name}"
        data = ET.tostring(root, encoding="utf-8", xml_declaration=True)

        status = update_m3u.validate_main_playlist_epg(principal, data=data, now=now)

        self.assertTrue(status["ok"], status)
        self.assertEqual(status["required_channels"], 2)
        self.assertEqual(status["coverage_percent"], 100)
        self.assertEqual(status["minimum_future_hours"], 12)

        stale = ET.Element("tv")
        for item in principal:
            ET.SubElement(stale, "channel", {"id": item.tvg_id})
            programme = ET.SubElement(
                stale,
                "programme",
                {
                    "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                    "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=11)),
                    "channel": item.tvg_id,
                },
            )
            ET.SubElement(programme, "title").text = f"Programa {item.name}"
        stale_status = update_m3u.validate_main_playlist_epg(
            principal, data=ET.tostring(stale, encoding="utf-8"), now=now
        )
        self.assertFalse(stale_status["ok"])
        self.assertIn("horizonte exigido: 12 horas", stale_status["error"])

        incomplete = update_m3u.validate_main_playlist_epg(
            principal[:1], data=data, now=now
        )
        self.assertTrue(incomplete["ok"])

        missing = ET.Element("tv")
        ET.SubElement(missing, "channel", {"id": "0104"})
        missing_programme = ET.SubElement(
            missing,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=5)),
                "channel": "0104",
            },
        )
        ET.SubElement(missing_programme, "title").text = "TVN"
        failed = update_m3u.validate_main_playlist_epg(
            principal, data=ET.tostring(missing, encoding="utf-8"), now=now
        )
        self.assertFalse(failed["ok"])
        self.assertIn("Meganoticias.cl", failed["error"])

        gapped = ET.Element("tv")
        for item in principal:
            ET.SubElement(gapped, "channel", {"id": item.tvg_id})
        for tvg_id, first_stop, next_start in (
            ("0104", now + timedelta(hours=2), now + timedelta(hours=3)),
            ("Meganoticias.cl", now + timedelta(hours=5), now + timedelta(hours=5)),
        ):
            for start, stop in (
                (now - timedelta(hours=1), first_stop),
                (next_start, now + timedelta(days=8)),
            ):
                programme = ET.SubElement(
                    gapped,
                    "programme",
                    {
                        "start": update_m3u.xmltv_format_chile(start),
                        "stop": update_m3u.xmltv_format_chile(stop),
                        "channel": tvg_id,
                    },
                )
                ET.SubElement(programme, "title").text = f"Programa {tvg_id}"
        gap_status = update_m3u.validate_main_playlist_epg(
            principal,
            data=ET.tostring(gapped, encoding="utf-8"),
            now=now,
        )
        self.assertFalse(gap_status["ok"])
        self.assertIn("huecos de programación", gap_status["error"])
        self.assertIn("0104", gap_status["error"])

    def test_existing_epg_is_extended_before_a_source_outage_is_preserved(self) -> None:
        now = datetime(2026, 8, 29, 12, microsecond=914576, tzinfo=timezone.utc)
        tvn = channel("TVN", "0104")
        root = ET.Element("tv", {"data-generated-at": now.isoformat()})
        ET.SubElement(
            root,
            "channel",
            {
                "id": tvn.tvg_id,
                "data-guide": "parrilla oficial",
                "data-guide-source": update_m3u.TVN_OFFICIAL_EPG_SOURCE,
            },
        )
        programme = ET.SubElement(
            root,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=5)),
                "channel": tvn.tvg_id,
            },
        )
        ET.SubElement(programme, "title").text = "Parrilla oficial"

        extended, added = update_m3u.extend_main_epg_coverage(
            ET.tostring(root, encoding="utf-8"), {tvn.tvg_id}, now=now
        )
        status = update_m3u.validate_main_playlist_epg([tvn], data=extended, now=now)
        extended_root = ET.fromstring(extended)
        entry = extended_root.find("./channel[@id='0104']")

        self.assertTrue(status["ok"])
        self.assertEqual(status["minimum_future_hours"], 12)
        self.assertEqual(
            update_m3u.epg_coverage_gaps(
                extended,
                {"0104"},
                now=now,
                minimum_future=update_m3u.EPG_MAIN_CONTINUITY_BUFFER,
            ),
            [],
        )
        self.assertGreater(added["0104"], 0)
        self.assertIn(
            "parrilla oficial + Programación por confirmar",
            entry.get("data-guide"),
        )
        self.assertEqual(
            entry.get("data-guide-source"), update_m3u.TVN_OFFICIAL_EPG_SOURCE
        )
        self.assertEqual(
            extended_root.get("data-main-continuity-hours"),
            str(int(update_m3u.EPG_MAIN_CONTINUITY_BUFFER.total_seconds() // 3600)),
        )


class EpgManagedScopeTest(unittest.TestCase):
    def test_published_fallback_never_recycles_continuity_placeholders(self) -> None:
        now = datetime(2026, 8, 28, 18, tzinfo=timezone.utc)
        document = ET.Element("tv")
        ET.SubElement(
            document,
            "channel",
            {
                "id": "1437",
                "data-guide": update_m3u.EPG_MAIN_FALLBACK_TITLE,
                "data-guide-source": "continuidad-tecnica",
            },
        )
        filler = ET.SubElement(
            document,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=2)),
                "channel": "1437",
            },
        )
        ET.SubElement(filler, "title").text = update_m3u.EPG_MAIN_FALLBACK_TITLE
        ET.SubElement(
            document,
            "channel",
            {"id": "0104", "data-guide": "parrilla real", "data-guide-source": "tvn-oficial"},
        )
        real = ET.SubElement(
            document,
            "programme",
            {
                "start": update_m3u.xmltv_format_chile(now - timedelta(hours=1)),
                "stop": update_m3u.xmltv_format_chile(now + timedelta(hours=25)),
                "channel": "0104",
            },
        )
        ET.SubElement(real, "title").text = "Programa real"

        stripped = update_m3u.strip_epg_filler_programmes(
            ET.tostring(document, encoding="utf-8")
        )

        root = ET.fromstring(stripped)
        self.assertEqual(root.findall("./programme[@channel='1437']"), [])
        self.assertEqual(
            [item.findtext("title") for item in root.findall("./programme[@channel='0104']")],
            ["Programa real"],
        )

    def test_managed_catalog_channels_with_guide_source_join_the_scope(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "channel-catalog.m3u"
            path.write_text(
                "\n".join(
                    [
                        "#EXTM3U",
                        '#EXTINF:-1 tvg-id="SkySportsF1.uk" '
                        'x-vibem3u-selection="managed",Sky Sports F1',
                        "https://example.invalid/f1.m3u8",
                        '#EXTINF:-1 tvg-id="Highfly.Unmapped" '
                        'x-vibem3u-selection="managed",Sin guia',
                        "https://example.invalid/no-guide.m3u8",
                        '#EXTINF:-1 tvg-id="0104",TVN',
                        "https://example.invalid/tvn.m3u8",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            extras = update_m3u.epg_scope_extra_channels({"0104"}, path=path)

        self.assertEqual(["SkySportsF1.uk"], [channel.tvg_id for channel in extras])


if __name__ == "__main__":
    unittest.main()
