"""scripts/measure_backup_quality.py (2026-10-31): medición de respaldos para el selector de la app."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("measure_backup_quality", ROOT / "scripts/measure_backup_quality.py")
measure = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(measure)


class MeasureBackupQualityTest(unittest.TestCase):
    def test_summary_keeps_what_the_app_reads(self):
        self.assertEqual(
            {"height": 1080, "width": 1920, "fps": 29.97, "kbps": 2600, "ok": True, "interlaced": False,
             "audio": "aac", "ac3": True, "audio_51": False},
            measure.summary({"ok": True, "height": 1080, "width": 1920, "fps": "30000/1001", "kbps": 2600,
                             "audio_codec": "aac", "audio_codecs": ["aac", "ac3"]}),
        )
        self.assertEqual(
            {"height": 0, "width": 0, "fps": 0.0, "kbps": 0, "ok": False, "interlaced": False,
             "audio": "", "ac3": False, "audio_51": False},
            measure.summary({"ok": False, "fps": "0/0"}),
        )

    def test_summary_prefers_decoded_frame_rate(self):
        # 1080i: ffprobe declara 60000/1001 (campos) pero se decodifican 29,97 cuadros (OSD).
        self.assertEqual(29.97, measure.summary(
            {"ok": True, "height": 1080, "width": 1920, "fps": "60000/1001", "fps_measured": 29.97, "kbps": 3000}
        )["fps"])

    def test_summary_stores_video_codec(self):
        # 2027-01-01: el ranking necesita el códec para el multiplicador HEVC/H.265.
        summary = measure.summary(
            {"ok": True, "height": 1080, "width": 1920, "fps": "30000/1001", "kbps": 3000,
             "video_codec": "HEVC"}
        )
        self.assertEqual("hevc", summary["video_codec"])
        measured = measure.summary(
            {"ok": True, "height": 1080, "width": 1920, "fps_measured": 29.97, "kbps": 3000,
             "video_codec": "hevc"}
        )
        self.assertEqual("hevc", measured["video_codec"])
        self.assertNotIn("video_codec", measure.summary(
            {"ok": True, "height": 1080, "width": 1920, "fps": "30000/1001", "kbps": 3000}
        ))

    def test_summary_normalizes_declared_fields_for_interlaced(self):
        # 2026-12-28: sin fps_measured, un entrelazado declara campos; se guarda en cuadros.
        def fps(**values):
            return measure.summary({"ok": True, "height": 1080, "width": 1920, "kbps": 3000, **values})["fps"]

        self.assertEqual(29.97, fps(fps="60000/1001", interlaced=True))
        self.assertEqual(25.0, fps(fps="50/1", interlaced=True))
        self.assertEqual(29.97, fps(fps="30000/1001", interlaced=True))
        self.assertEqual(59.94, fps(fps="60000/1001", interlaced=False))
        self.assertEqual(29.97, fps(fps="60000/1001", fps_measured=29.97, interlaced=True))

    def test_summary_stores_audio_channels_for_51_bonus(self):
        summary = measure.summary(
            {"ok": True, "height": 1080, "width": 1920, "fps": "30000/1001", "kbps": 3000,
             "audio_codec": "ac3", "audio_codecs": ["ac3"], "audio_channels": 6}
        )
        self.assertEqual(6, summary["audio_channels"])
        self.assertTrue(summary["ac3"])
        # Resultado viejo sin audio_51: se deriva de la 1.ª pista (audio_channels ≥ 6).
        self.assertTrue(summary["audio_51"])

    def test_summary_marks_51_when_a_secondary_track_has_six_channels(self):
        # 2026-12-28: 1.ª pista estéreo + 3.ª 5.1 (Golden, Golden Edge, Telehit...).
        summary = measure.summary(
            {"ok": True, "height": 1080, "width": 1920, "fps": "30000/1001", "kbps": 3000,
             "audio_codec": "ac3", "audio_codecs": ["ac3"], "audio_channels": 2,
             "audio_channels_all": [2, 2, 6], "audio_51": True}
        )
        self.assertEqual(2, summary["audio_channels"])   # sigue siendo la 1.ª pista
        self.assertTrue(summary["audio_51"])

    def test_summary_derives_audio_51_from_all_tracks_when_flag_is_missing(self):
        summary = measure.summary(
            {"ok": True, "height": 1080, "audio_channels": 2, "audio_channels_all": [2, 2, 6]}
        )
        self.assertEqual(2, summary["audio_channels"])
        self.assertTrue(summary["audio_51"])
        self.assertFalse(measure.summary(
            {"ok": True, "height": 1080, "audio_channels": 2, "audio_channels_all": [2, 2]}
        )["audio_51"])

    def test_summary_explicit_audio_51_false_wins_over_audio_channels(self):
        # Un audio_51 explícito manda: si ninguna pista tiene 6+, no hay bono aunque la 1.ª
        # declare 6 (no debería pasar en el probe, pero fija la precedencia para el ranking).
        summary = measure.summary({"ok": True, "height": 1080, "audio_channels": 6, "audio_51": False})
        self.assertEqual(6, summary["audio_channels"])
        self.assertFalse(summary["audio_51"])

    def test_summary_without_audio_stores_false_audio_51(self):
        summary = measure.summary({"ok": True, "height": 1080, "fps": "30000/1001", "kbps": 3000})
        self.assertEqual("", summary["audio"])
        self.assertFalse(summary["audio_51"])
        self.assertNotIn("audio_channels", summary)

    def test_summary_marks_interlaced(self):
        # 2026-11-02: VibeM3U 0.6.55 muestra «1080i» con interlaced = True.
        self.assertTrue(measure.summary(
            {"ok": True, "height": 1080, "fps_measured": 29.97, "kbps": 3000, "interlaced": True})["interlaced"])

    def test_principal_urls_skip_resolvers(self):
        with tempfile.TemporaryDirectory() as folder:
            playlist = Path(folder) / "m3u.m3u"
            playlist.write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="a" x-resolver="tvn",TVN\nhttps://x/tvn.m3u8\n'
                '#EXTINF:-1 tvg-id="b",AXN\nhttp://x/axn.m3u8\n',
                encoding="utf-8",
            )
            self.assertEqual({"b": "http://x/axn.m3u8"}, measure.principal_urls(playlist))

    def test_apply_writes_principal_and_copies(self):
        doc = {"channels": {"b": {"display_name": "AXN", "backups": [{"tvg_id": "c", "url": "http://x/c"}]}}}
        results = {
            "b": {"height": 1080, "width": 1920, "fps": 30.0, "kbps": 1900, "ok": True},
            "c": {"height": 0, "width": 0, "fps": 0.0, "kbps": 0, "ok": False},
        }
        self.assertEqual(2, measure.apply(doc, results, "2026-10-31 12:00 UTC"))
        self.assertEqual(1900, doc["channels"]["b"]["principal_quality"]["kbps"])
        self.assertFalse(doc["channels"]["b"]["backups"][0]["quality"]["ok"])
        self.assertEqual("2026-10-31 12:00 UTC", doc["quality_measured"])

    def test_apply_keeps_audio_51_and_documents_it(self):
        # 2026-12-28: audio_51 sobrevive a apply y al carry/last_ok tras una falla.
        good = measure.summary(
            {"ok": True, "height": 1080, "width": 1920, "fps": "30000/1001", "kbps": 3000,
             "audio_codec": "ac3", "audio_codecs": ["ac3"], "audio_channels": 2,
             "audio_channels_all": [2, 2, 6], "audio_51": True}
        )
        bad = measure.summary({"ok": False, "fps": "0/0"})
        doc = {"channels": {"b": {"display_name": "Golden", "backups": []}}}
        measure.apply(doc, {"b": good}, "2026-12-28 23:30 UTC")
        quality = doc["channels"]["b"]["principal_quality"]
        self.assertEqual(2, quality["audio_channels"])
        self.assertTrue(quality["audio_51"])
        self.assertIn("audio_51", doc["fields"]["principal_quality / backups[].quality"])
        self.assertIn("audio_51", doc["fields"]["backups[] (orden)"])
        # Falla: la medición del día no trae pistas (false), pero last_ok conserva el +5.
        measure.apply(doc, {"b": bad}, "2026-12-29 09:15 UTC")
        failed = doc["channels"]["b"]["principal_quality"]
        self.assertFalse(failed["audio_51"])
        self.assertTrue(failed["last_ok"]["audio_51"])
        self.assertEqual(2, failed["last_ok"]["audio_channels"])
        # Al volver a abrir, el audio_51 del resultado nuevo se escribe tal cual.
        measure.apply(doc, {"b": good}, "2026-12-29 23:30 UTC")
        self.assertTrue(doc["channels"]["b"]["principal_quality"]["audio_51"])

    def test_published_principal_url_prefers_stream_override(self):
        with tempfile.TemporaryDirectory() as folder:
            playlist = Path(folder) / "m3u.m3u"
            playlist.write_text('#EXTM3U\n#EXTINF:-1 tvg-id="b",AXN\nhttp://x/axn.m3u8\n', encoding="utf-8")
            streams = {"channels": {"b": {"url": "http://y/axn.m3u8"}, "z": {"url": "http://y/z.m3u8"}}}
            self.assertEqual({"b": "http://y/axn.m3u8"}, measure.published_principal_urls(playlist, streams))

    def test_published_principal_urls_reads_list_one_and_list_two(self):
        # 2026-12-28: los respaldos de Lista 2 (incluido el bloque de nuevas) se miden y ordenan igual.
        with tempfile.TemporaryDirectory() as folder:
            main = Path(folder) / "m3u.m3u"
            external = Path(folder) / "m3u-externa.m3u"
            main.write_text('#EXTM3U\n#EXTINF:-1 tvg-id="A",A\nhttp://a/1.m3u8\n', encoding="utf-8")
            external.write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="Nuevo.B",B\nhttp://b/vieja.m3u8\n'
                '#EXTINF:-1 tvg-id="C" x-resolver="tvn",C\nhttp://c/1.m3u8\n',
                encoding="utf-8",
            )
            streams = {"channels": {"Nuevo.B": {"url": "http://b/nueva.m3u8"}}}
            self.assertEqual(
                {"A": "http://a/1.m3u8", "Nuevo.B": "http://b/nueva.m3u8"},
                measure.published_principal_urls((main, external), streams),
            )
            self.assertEqual(("m3u.m3u", "m3u-externa.m3u"),
                             tuple(path.name for path in measure.PLAYLIST_PATHS))

    def test_apply_keeps_last_good_measurement_after_one_failure(self):
        good = {"height": 1080, "width": 1920, "fps": 30.0, "kbps": 1900, "ok": True}
        bad = {"height": 0, "width": 0, "fps": 0.0, "kbps": 0, "ok": False}
        doc = {"channels": {"b": {"display_name": "AXN", "principal_quality": good, "backups": []}}}
        measure.apply(doc, {"b": bad}, "2026-12-07 09:15 UTC")
        quality = doc["channels"]["b"]["principal_quality"]
        self.assertEqual((1, good), (quality["fails"], quality["last_ok"]))
        measure.apply(doc, {"b": bad}, "2026-12-08 09:15 UTC")
        self.assertEqual(2, doc["channels"]["b"]["principal_quality"]["fails"])
        measure.apply(doc, {"b": good}, "2026-12-09 09:15 UTC")
        quality = dict(doc["channels"]["b"]["principal_quality"])
        # Las dos fallas cuentan 0 en la estabilidad; un día sin lectura en vivo no suma.
        self.assertEqual([0, 0], quality.pop("estabilidad")["dias"])
        # La medición buena de hoy estrena el historial de calidad promediada.
        self.assertEqual({"dias": [59.0], "puntaje": 59.0, "hasta": "2026-12-09"}, quality.pop("calidad"))
        self.assertEqual(good, quality)

    def test_manifest_and_apply_skip_channels_changed_while_measuring(self):
        def result(kbps):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False,
                    "estabilidad_hoy": {"segundos": 90.0, "cortes": 0, "errores": 0, "puntaje": 95}}

        doc = {"channels": {
            "b": {"display_name": "AXN", "principal_quality": {"ok": True, "height": 720, "kbps": 1000},
                  "backups": [{"tvg_id": "c", "url": "http://x/c.m3u8"}]},
            "ok": {"display_name": "Otro"},
        }}
        urls_before = {"b": "http://x/p.m3u8", "ok": "http://x/o.m3u8"}
        manifest = measure.measurement_manifest(doc, urls_before)
        self.assertEqual({"b": {"principal": "http://x/p.m3u8", "copies": {"c": "http://x/c.m3u8"}},
                          "ok": {"principal": "http://x/o.m3u8", "copies": {}}}, manifest["channels"])
        before_b = json.loads(json.dumps(doc["channels"]["b"]))
        # La principal de «b» cambió entre medir y publicar; «ok» sigue igual.
        urls_after = {"b": "http://x/nueva.m3u8", "ok": "http://x/o.m3u8"}
        stale = []
        written = measure.apply(doc, {"b": result(5000), "c": result(3000), "ok": result(4000)},
                                "2026-12-30 09:15 UTC", urls=urls_after, manifest=manifest, stale=stale)
        self.assertEqual(["b"], stale)
        self.assertEqual(before_b, doc["channels"]["b"])
        self.assertEqual(1, written)
        self.assertEqual(4000, doc["channels"]["ok"]["principal_quality"]["kbps"])

    def test_apply_skips_the_channel_when_a_copy_url_changed(self):
        def result(kbps):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False}

        doc = {"channels": {"b": {
            "principal_quality": {"ok": True, "height": 1080, "kbps": 1000},
            "backups": [{"tvg_id": "c", "url": "http://x/c.m3u8"}],
        }}}
        urls = {"b": "http://x/p.m3u8"}
        manifest = measure.measurement_manifest(doc, urls)
        doc["channels"]["b"]["backups"][0]["url"] = "http://x/c-nueva.m3u8"
        before = json.loads(json.dumps(doc))
        stale = []
        written = measure.apply(doc, {"b": result(7000), "c": result(6000)},
                                "2026-12-30 09:15 UTC", urls=urls, manifest=manifest, stale=stale)
        self.assertEqual(["b"], stale)
        self.assertEqual(before["channels"], doc["channels"])
        self.assertEqual(0, written)

    def test_apply_with_matching_manifest_updates_principal_and_copies(self):
        def result(kbps):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False}

        doc = {"channels": {"b": {
            "principal_quality": {"ok": True, "height": 720, "kbps": 1000},
            "backups": [{"tvg_id": "c", "url": "http://x/c.m3u8"}],
        }}}
        urls = {"b": "http://x/p.m3u8"}
        manifest = measure.measurement_manifest(doc, urls)
        stale = []
        written = measure.apply(doc, {"b": result(5000), "c": result(3000)},
                                "2026-12-30 09:15 UTC", urls=urls, manifest=manifest, stale=stale)
        self.assertEqual([], stale)
        self.assertEqual(2, written)
        self.assertEqual(5000, doc["channels"]["b"]["principal_quality"]["kbps"])
        self.assertEqual(3000, doc["channels"]["b"]["backups"][0]["quality"]["kbps"])

    def test_apply_skips_a_copy_moved_to_another_channel_with_another_url(self):
        def result(kbps):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False}

        def old(kbps):
            return {"ok": True, "height": 480, "width": 854, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False}

        before = {"channels": {
            "A": {"principal_quality": old(1000), "backups": [
                {"tvg_id": "X", "url": "http://x/old.m3u8", "quality": old(700)},
                {"tvg_id": "Y", "url": "http://x/y.m3u8", "quality": old(800)}]},
            "B": {"principal_quality": old(1200), "backups": []},
        }}
        urls = {"A": "http://x/a.m3u8", "B": "http://x/b.m3u8"}
        manifest = measure.measurement_manifest(before, urls)
        doc = json.loads(json.dumps(before))
        moved = doc["channels"]["A"]["backups"].pop(0)
        moved["url"] = "http://x/new.m3u8"       # se mudó de canal mientras se medía
        doc["channels"]["B"]["backups"] = [moved]
        before_b = json.loads(json.dumps(doc["channels"]["B"]))
        stale = []
        written = measure.apply(doc, {"A": result(5000), "Y": result(4000),
                                      "B": result(6000), "X": result(9999)},
                                "2026-12-30 09:15 UTC", urls=urls, manifest=manifest, stale=stale)
        self.assertEqual(["B"], stale)
        self.assertEqual(before_b, doc["channels"]["B"])   # no recibe la medición de old.m3u8
        self.assertEqual(700, doc["channels"]["B"]["backups"][0]["quality"]["kbps"])
        self.assertEqual(5000, doc["channels"]["A"]["principal_quality"]["kbps"])
        self.assertEqual(4000, doc["channels"]["A"]["backups"][0]["quality"]["kbps"])
        self.assertEqual(2, written)

    def test_apply_does_not_assign_a_copy_measurement_to_a_colliding_orphan_principal(self):
        def result(kbps):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False}

        old = {"ok": True, "height": 480, "kbps": 100, "fps": 30.0, "audio": "aac"}
        doc = {"channels": {
            "huérfano": {"display_name": "ESPN 2 viejo",
                         "principal_quality": json.loads(json.dumps(old)), "backups": []},
            "A": {"display_name": "ESPN 2", "principal_quality": json.loads(json.dumps(old)),
                  "backups": [{"tvg_id": "huérfano", "url": "http://x/copia.m3u8",
                               "quality": json.loads(json.dumps(old))}]},
        }}
        urls = {"A": "http://x/a.m3u8"}   # «huérfano» no tiene URL directa en las listas
        manifest = measure.measurement_manifest(doc, urls)
        stale = []
        written = measure.apply(doc, {"A": result(5000), "huérfano": result(9999)},
                                "2026-12-30 09:15 UTC", urls=urls, manifest=manifest, stale=stale)
        self.assertEqual([], stale)
        self.assertEqual(old, doc["channels"]["huérfano"]["principal_quality"])
        self.assertEqual(9999, doc["channels"]["A"]["backups"][0]["quality"]["kbps"])
        self.assertEqual(5000, doc["channels"]["A"]["principal_quality"]["kbps"])
        self.assertEqual(2, written)

    def test_recheck_signals_flags_close_races_only(self):
        def quality(kbps, stability):
            base = 70.0 if kbps == 3000 else 76.0 if kbps == 3600 else 100.0
            return {
                "ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                "interlaced": False, "audio": "aac", "ac3": False,
                "calidad": {"v": 2, "dias": [base] * 4, "puntaje": base, "hasta": "2026-12-29"},
                "estabilidad": {"v": 2, "dias": [stability] * 10, "puntaje": stability},
            }

        def measured(kbps, stability):
            return {
                "ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False,
                "estabilidad_hoy": {"segundos": 90.0, "cortes": 0, "errores": 0,
                                    "puntaje": stability},
            }

        principal = quality(3000, 90.0)
        doc = {"channels": {
            "close": {"principal_quality": principal,
                      "backups": [{"tvg_id": "a", "url": "http://x/a.m3u8",
                                   "quality": quality(3600, 95.0)}]},
            "clear": {"principal_quality": principal,
                      "backups": [{"tvg_id": "b", "url": "http://x/b.m3u8",
                                   "quality": quality(6000, 100.0)}]},
        }}
        urls = {"close": "http://x/close.m3u8", "clear": "http://x/clear.m3u8"}
        results = {"close": measured(3000, 90.0), "a": measured(3600, 95.0),
                   "clear": measured(3000, 90.0), "b": measured(6000, 100.0)}
        self.assertEqual({"close", "a"},
                         measure.recheck_signals(doc, urls, results, "2026-12-30 09:15 UTC",
                                                 use_tv=False))

    def test_main_rechecks_a_close_race_before_changing_the_principal(self):
        def quality(kbps, points, stability):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False,
                    "calidad": {"v": 2, "dias": [points] * 4, "puntaje": points,
                                "hasta": "2026-12-29"},
                    "estabilidad": {"v": 2, "dias": [stability] * 10, "puntaje": stability}}

        def measured(kbps, stability):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False,
                    "estabilidad_hoy": {"segundos": 90.0, "cortes": 0, "errores": 0,
                                        "puntaje": stability}}

        principal = quality(3000, 70.0, 90.0)
        backups = {"channels": {
            "close": {"display_name": "Close", "principal_quality": principal,
                      "backups": [{"tvg_id": "a", "url": "http://x/a.m3u8",
                                   "quality": quality(3600, 76.0, 95.0)}]},
            "clear": {"display_name": "Clear", "principal_quality": principal,
                      "backups": [{"tvg_id": "b", "url": "http://x/b.m3u8",
                                   "quality": quality(6000, 100.0, 100.0)}]},
        }}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            main_list = root / "m3u.m3u"
            main_list.write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="close",Close\nhttp://x/close.m3u8\n'
                '#EXTINF:-1 tvg-id="clear",Clear\nhttp://x/clear.m3u8\n', encoding="utf-8")
            (root / "m3u-externa.m3u").write_text("#EXTM3U\n", encoding="utf-8")
            backups_path = root / "backups.json"
            streams_path = root / "stream-overrides.json"
            backups_path.write_text(json.dumps(backups), encoding="utf-8")
            streams_path.write_text(json.dumps({"channels": {}}), encoding="utf-8")
            artifact, changed, stale = root / "calidad.json", root / "cambiados.txt", root / "estancados.txt"
            calls = []

            def fake_measure(items, long_ids=None):
                calls.append(([item[0] for item in items], set(long_ids or set())))
                if len(calls) == 1:
                    return {"close": measured(3000, 90.0), "a": measured(3600, 95.0),
                            "clear": measured(3000, 90.0), "b": measured(6000, 100.0)}
                # La segunda lectura desmiente la ventaja de la copia: no debe cambiar.
                return {"close": measured(3000, 90.0), "a": measured(2400, 80.0)}

            with mock.patch.object(measure, "BACKUPS_PATH", backups_path), \
                    mock.patch.object(measure, "STREAMS_PATH", streams_path), \
                    mock.patch.object(measure, "PLAYLIST_PATHS",
                                      (main_list, root / "m3u-externa.m3u")), \
                    mock.patch.object(measure, "measure", side_effect=fake_measure), \
                    mock.patch.object(sys, "argv", [
                        "measure_backup_quality.py", "--save", str(artifact),
                        "--changed", str(changed), "--stale", str(stale)]):
                self.assertEqual(0, measure.main())

            self.assertEqual(2, len(calls))
            self.assertEqual({"close", "a"}, set(calls[1][0]))
            self.assertEqual({"close", "a"}, calls[1][1])
            self.assertEqual("clear\n", changed.read_text(encoding="utf-8"))
            final_streams = json.loads(streams_path.read_text(encoding="utf-8"))
            self.assertEqual({"clear"}, set(final_streams["channels"]))
            self.assertEqual("http://x/b.m3u8", final_streams["channels"]["clear"]["url"])
            saved = json.loads(artifact.read_text(encoding="utf-8"))
            self.assertIn("manifest", saved)
            self.assertEqual(2400, saved["results"]["a"]["kbps"])

    def test_every_direct_list_two_channel_is_measured(self):
        # 2026-12-28: las 4 activas de Lista 2 (incluidas las 3 Stingray sin copias) tienen entrada
        # y entran al medidor; el workflow lee las principales directas de ambas listas.
        layout = json.loads((ROOT / "data" / "channel-editor-layout.json").read_text(encoding="utf-8"))
        backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))
        streams = json.loads((ROOT / "stream-overrides.json").read_text(encoding="utf-8"))
        urls = measure.published_principal_urls(streams=streams)
        list_two = {row.get("tvgId") for row in layout["channels"]
                    if row.get("state") == "active" and row.get("sourceList") == "2.m3u"}
        block = ROOT / "data" / "lista2-nuevas.m3u"
        if block.is_file():
            for line in block.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("#EXTINF") and 'tvg-id="' in line:
                    list_two.add(line.split('tvg-id="', 1)[1].split('"', 1)[0])
        direct = {key for key in list_two if key in urls}
        self.assertTrue(direct)
        measured = {key for key, _, _ in measure.targets(backups, urls)}
        self.assertEqual(set(), direct - measured)

    def test_trash_copies_are_measured_once_a_day(self):
        doc = {"channels": {"b": {"display_name": "AXN", "backups": [{"tvg_id": "c", "url": "http://x/c"}],
                                  "papelera": [{"tvg_id": "d", "display_name": "AXN", "url": "http://x/d"}]}}}
        self.assertIn(("d", "AXN", "http://x/d"), measure.targets(doc, {}))
        measure.apply(doc, {"d": {"height": 0, "width": 0, "fps": 0.0, "kbps": 0, "ok": False}},
                      "2026-12-08 09:15 UTC")
        self.assertEqual("2026-12-08", doc["channels"]["b"]["papelera"][0]["quality"]["sin_senal_desde"])

    def test_signals_take_turns_by_server(self):
        # 2026-12-13: muchas copias seguidas del mismo servidor dejaban a los hilos esperando turno.
        rows = [{"url": f"http://a/{i}"} for i in range(3)] + [{"url": "http://b/0"}, {"url": "http://c/0"}]
        self.assertEqual(["http://a/0", "http://b/0", "http://c/0", "http://a/1", "http://a/2"],
                         [row["url"] for row in measure.by_host_turns(rows)])


    def test_contenders_are_principal_close_copies_and_promising_new_ones(self):
        def quality(height, kbps, qdays, sdays):
            value = {"ok": True, "height": height, "width": height * 16 // 9, "fps": 30.0,
                     "kbps": kbps, "interlaced": False, "audio": "aac", "ac3": False}
            if qdays:
                value["calidad"] = {"dias": qdays, "puntaje": sum(qdays) / len(qdays), "v": 2}
            if sdays:
                value["estabilidad"] = {"v": 2, "dias": sdays,
                                        "puntaje": sum(sdays) / len(sdays)}
            return value

        principal = quality(720, 2000, [62.0] * 4, [90.0] * 10)
        backups = {"channels": {
            "A": {
                "principal_quality": principal,
                "backups": [
                    {"tvg_id": "a1", "url": "http://x/a1.m3u8", "quality": {"ok": False, "fails": 3}},
                    {"tvg_id": "a2", "url": "http://x/a2.m3u8",
                     "quality": quality(1080, 6000, [100.0] * 4, [95.0] * 10)},
                    {"tvg_id": "a3", "url": "http://x/a3.m3u8",
                     "quality": quality(1080, 6000, [100.0] * 4, [85.0] * 10)},
                    {"tvg_id": "a4", "url": "http://x/a4.m3u8",
                     "quality": quality(480, 500, [32.0] * 4, [20.0] * 10)},
                    # Nueva prometedora: calidad cerca de la principal pero una sola muestra.
                    {"tvg_id": "a5", "url": "http://x/a5.m3u8",
                     "quality": quality(1080, 5000, [95.0], [90.0])},
                ],
            },
            "B": {"principal_quality": principal, "backups": []},
        }}
        self.assertEqual({"A", "a2", "a3", "a5", "B"},
                         measure.contenders(backups, {"A": "http://x/a.m3u8", "B": "http://x/b.m3u8"}))

    def test_contenders_cap_the_long_reads_at_five_copies(self):
        def high(index):
            return {"tvg_id": f"c{index}", "url": f"http://x/c{index}.m3u8",
                    "quality": {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": 6000,
                                "interlaced": False, "audio": "aac", "ac3": False,
                                "calidad": {"dias": [100.0] * 4, "puntaje": 100.0, "v": 2},
                                "estabilidad": {"v": 2, "dias": [100.0] * 10, "puntaje": 100.0}}}

        copies = [high(index) for index in range(7)]
        backups = {"channels": {"A": {"backups": copies}}}
        self.assertEqual({"A", "c0", "c1", "c2", "c3", "c4"},
                         measure.contenders(backups, {"A": "http://x/a.m3u8"}))

    def test_contenders_add_promising_new_copies_beyond_the_five_close_ones(self):
        def quality(kbps, qdays, sdays):
            return {"ok": True, "height": 1080, "width": 1920, "fps": 30.0, "kbps": kbps,
                    "interlaced": False, "audio": "aac", "ac3": False,
                    "calidad": {"dias": qdays, "puntaje": sum(qdays) / len(qdays), "v": 2},
                    "estabilidad": {"v": 2, "dias": sdays, "puntaje": sum(sdays) / len(sdays)}}

        close = [{"tvg_id": f"c{index}", "url": f"http://x/c{index}.m3u8",
                  "quality": quality(6000, [90.0] * 4, [90.0] * 10)} for index in range(5)]
        # Una sola muestra y calidad a 10 puntos de la principal: no quedan cerca por puntaje
        # (75 contra 90), pero son prometedoras y reciben un cupo extra de lectura larga.
        new = [{"tvg_id": f"n{index}", "url": f"http://x/n{index}.m3u8",
                "quality": quality(4000, [80.0], [80.0])} for index in range(2)]
        backups = {"channels": {"A": {
            "principal_quality": quality(6000, [90.0] * 4, [90.0] * 10),
            "backups": close + new,
        }}}
        self.assertEqual({"A", "c0", "c1", "c2", "c3", "c4", "n0", "n1"},
                         measure.contenders(backups, {"A": "http://x/a.m3u8"}))


class BackupQualityWorkflowTest(unittest.TestCase):
    def test_publish_does_not_swallow_list_failures_and_verifies_before_and_after(self):
        workflow = (ROOT / ".github" / "workflows" / "backup-quality.yml").read_text(encoding="utf-8")
        self.assertNotIn('|| echo "Aviso', workflow)
        self.assertIn("verify_backup_principals.py", workflow)
        self.assertIn("--artifact \"$RUNNER_TEMP/calidad.json\"", workflow)
        self.assertIn("--stale \"$RUNNER_TEMP/estancados.txt\"", workflow)
        self.assertEqual(2, workflow.count("python scripts/verify_backup_principals.py"))


if __name__ == "__main__":
    unittest.main()
