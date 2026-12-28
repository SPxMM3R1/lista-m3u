"""scripts/measure_backup_quality.py (2026-10-31): medición de respaldos para el selector de la app."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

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


    def test_contenders_are_principal_and_two_best_copies_that_open(self):
        ok = {"ok": True, "height": 720}
        backups = {"channels": {
            "A": {"backups": [{"tvg_id": "a1", "quality": {"ok": False, "fails": 3}}, {"tvg_id": "a2", "quality": ok},
                              {"tvg_id": "a3", "quality": ok}, {"tvg_id": "a4", "quality": ok}]},
            "B": {"backups": [{"tvg_id": "b1"}]},
        }}
        self.assertEqual({"A", "a2", "a3"}, measure.contenders(backups, {"A": "http://x/a.m3u8"}))


if __name__ == "__main__":
    unittest.main()
