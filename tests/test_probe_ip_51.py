"""tools/probe_ip_51.py: escaneo de pistas 5.1 en las playlists públicas de 5 IPs."""

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("probe_ip_51", ROOT / "tools" / "probe_ip_51.py")
probe_ip_51 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe_ip_51)

PLAYLIST = """#EXTM3U
#EXTINF:-1 group-title="-",ADULTOS 1
http://h:1/play/a001/index.m3u8
#EXTINF:-1 group-title="-",GOLDEN
http://h:1/play/a002/index.m3u8
#EXTINF:-1 group-title="-",ALCATEL GOLDEN
http://h:1/play/a002/index.m3u8
#EXTINF:-1 group-title="-",Adult Swim
http://h:1/play/a003/index.m3u8
"""

LISTA = """#EXTM3U
#EXTINF:-1 tvg-id="0001" group-title="Películas",Golden
http://h:1/play/a002/index.m3u8
"""

BACKUPS = {
    "channels": {
        "PublicDirect.abc": {
            "display_name": "Golden Edge",
            "list": "Lista 1",
            "number": 76,
            "backups": [
                {
                    "tvg_id": "PublicDirect.def",
                    "source_name": "GOLDEN EDGE [IP h]",
                    "url": "http://h:1/play/a009/index.m3u8",
                    "quality": {"audio_channels": 6, "audio_langs": ["spa", "eng"]},
                }
            ],
            "papelera": [],
        }
    }
}


class AdultFilterTest(unittest.TestCase):
    def test_adult_names_are_skipped_but_adult_swim_is_kept(self):
        for name in ("ADULTOS 1", "ADULTOS 10", "Playboy", "PlayBoy Latino", "VENUS", "SexTream"):
            self.assertTrue(probe_ip_51.is_adult_name(name), name)
        for name in ("Adult Swim", "Z ADULT SWIM", "ADULT SWIN-IXP", "IVC (ADULTSWIM)",
                     "CineMax", "FX", "BANDAMAX", "Z CINEMAX"):
            self.assertFalse(probe_ip_51.is_adult_name(name), name)

    def test_named_adults_can_be_included_while_adultos_block_stays_out(self):
        text = (
            "#EXTM3U\n"
            "#EXTINF:-1,ADULTOS 1\nhttp://h:1/play/a001/index.m3u8\n"
            "#EXTINF:-1,Playboy\nhttp://h:1/play/a010/index.m3u8\n"
            "#EXTINF:-1,VENUS\nhttp://h:1/play/a011/index.m3u8\n"
            "#EXTINF:-1,SexTream\nhttp://h:1/play/a012/index.m3u8\n"
            "#EXTINF:-1,Adult Swim\nhttp://h:1/play/a013/index.m3u8\n"
        )
        loaded = {"h:1": {"text": text}}
        known = {"by_url": {}, "names": {}}
        entries, skipped, counts = probe_ip_51.build_entries(loaded, known, include_named_adult=True)
        self.assertEqual([], [e["name"] for e in entries if e["name"] == "ADULTOS 1"])
        self.assertEqual(["Adult Swim", "Playboy", "VENUS", "SexTream"][:1] + ["Playboy", "VENUS", "SexTream"],
                         [e["name"] for e in entries])
        self.assertEqual([False, True, True, True], [e["adult"] for e in entries])
        self.assertEqual(1, len(skipped))
        self.assertEqual("block", skipped[0]["kind"])
        self.assertEqual({"entries": 5, "skippedAdult": 1, "uniqueUrls": 4}, counts["h:1"])
        default_entries, default_skipped, _ = probe_ip_51.build_entries(loaded, known)
        self.assertEqual(["Adult Swim"], [e["name"] for e in default_entries])
        self.assertEqual(4, len(default_skipped))


class PlaylistPlanTest(unittest.TestCase):
    def setUp(self):
        self.known = {
            "by_url": {
                "http://h:1/play/a002/index.m3u8": [
                    {"source": "Lista 1", "channelId": "0001", "displayName": "Golden",
                     "list": "Lista 1", "number": None, "kind": "principal"}
                ],
                "http://h:1/play/a009/index.m3u8": [
                    {"source": "backups.json:backup", "channelId": "PublicDirect.abc",
                     "displayName": "Golden Edge", "list": "Lista 1", "number": 76,
                     "kind": "backup", "audioChannels": 6}
                ],
            },
            "names": {"golden": ["Golden"], "golden edge": ["Golden Edge"]},
        }
        self.loaded = {
            "h:1": {
                "host": "h:1", "url": "http://h:1/playlist.m3u8", "sha256": "x", "bytes": 1,
                "text": PLAYLIST + "#EXTINF:-1,EXTRA\nhttp://h:1/play/a050/index.m3u8\n"
                               "#EXTINF:-1,COPIAS\nhttp://h:1/play/a009/index.m3u8\n",
                "source": "test",
            }
        }

    def test_entries_are_deduped_by_url_and_sorted_known_first(self):
        entries, skipped, counts = probe_ip_51.build_entries(self.loaded, self.known)
        urls = [entry["url"] for entry in entries]
        self.assertEqual(
            ["http://h:1/play/a002/index.m3u8", "http://h:1/play/a009/index.m3u8",
             "http://h:1/play/a003/index.m3u8", "http://h:1/play/a050/index.m3u8"],
            urls,
        )
        golden = entries[0]
        self.assertEqual(["GOLDEN", "ALCATEL GOLDEN"], [golden["name"], *golden["aliases"]])
        self.assertTrue(golden["inLista1"])
        self.assertEqual("Golden", golden["catalogRefs"][0]["displayName"])
        self.assertTrue(entries[1]["backupOf"])
        self.assertEqual(1, len(skipped))
        self.assertEqual("ADULTOS 1", skipped[0]["name"])
        self.assertEqual({"entries": 6, "skippedAdult": 1, "uniqueUrls": 4}, counts["h:1"])

    def test_unknown_url_has_no_refs_and_keeps_name_hint(self):
        entries, _, _ = probe_ip_51.build_entries(self.loaded, self.known)
        extra = entries[-1]
        self.assertFalse(extra["inLista1"])
        self.assertEqual([], extra["backupOf"])
        self.assertEqual([], extra["catalogNameHints"])


class FfprobeParsingTest(unittest.TestCase):
    def test_any_track_with_six_channels_counts_as_51(self):
        payload = {"streams": [
            {"index": 1, "codec_name": "ac3", "channels": 2, "channel_layout": "stereo",
             "tags": {"language": "spa"}},
            {"index": 2, "codec_name": "ac3", "channels": 2, "channel_layout": "stereo",
             "tags": {"language": "eng"}},
            {"index": 3, "codec_name": "ac3", "channels": 6, "channel_layout": "5.1(side)",
             "tags": {"language": "spa", "title": "5.1"}},
            {"index": 4, "codec_name": "ac3", "channels": 6, "channel_layout": "5.1(side)",
             "tags": {"language": "eng"}},
        ]}
        tracks, error = probe_ip_51.parse_ffprobe_output(json.dumps(payload))
        self.assertIsNone(error)
        self.assertEqual([1, 2, 3, 4], [track["i"] for track in tracks])
        self.assertEqual("5.1(side)", tracks[2]["layout"])
        self.assertEqual("spa", tracks[2]["lang"])
        self.assertEqual("5.1", tracks[2]["title"])
        summary = probe_ip_51.summarize_tracks(tracks)
        self.assertTrue(summary["has51"])
        self.assertEqual([3, 4], summary["surround"])

    def test_first_track_only_51_still_counts(self):
        payload = {"streams": [
            {"index": 1, "codec_name": "ac3", "channels": 6, "channel_layout": "5.1(side)",
             "tags": {"language": "spa"}},
        ]}
        tracks, _ = probe_ip_51.parse_ffprobe_output(json.dumps(payload))
        self.assertEqual([1], probe_ip_51.summarize_tracks(tracks)["surround"])

    def test_stereo_only_and_quad_are_not_51(self):
        payload = {"streams": [
            {"index": 1, "codec_name": "aac", "channels": 2, "channel_layout": "stereo"},
            {"index": 2, "codec_name": "aac", "channels": 4, "channel_layout": "quad"},
        ]}
        tracks, _ = probe_ip_51.parse_ffprobe_output(json.dumps(payload))
        self.assertFalse(probe_ip_51.summarize_tracks(tracks)["has51"])

    def test_empty_streams_and_bad_json(self):
        tracks, error = probe_ip_51.parse_ffprobe_output('{"streams": []}')
        self.assertEqual([], tracks)
        self.assertIsNone(error)
        self.assertFalse(probe_ip_51.summarize_tracks(tracks)["has51"])
        tracks, error = probe_ip_51.parse_ffprobe_output("no es json")
        self.assertEqual([], tracks)
        self.assertIn("JSON", error)


def _check(tracks, error=None):
    return {"elapsedMs": 1, "error": error, "tracks": tracks,
            "has51": any(int(track.get("ch") or 0) >= 6 for track in tracks)}


STEREO = [{"i": 1, "codec": "aac", "ch": 2, "layout": "stereo", "lang": "spa", "title": "", "bitrate": None}]
SURROUND = [
    {"i": 1, "codec": "ac3", "ch": 2, "layout": "stereo", "lang": "spa", "title": "", "bitrate": None},
    {"i": 2, "codec": "ac3", "ch": 6, "layout": "5.1(side)", "lang": "spa", "title": "", "bitrate": None},
]


class ProbeUrlTest(unittest.TestCase):
    def test_51_is_probed_twice_to_confirm(self):
        checks = [_check(SURROUND), _check(SURROUND)]
        with mock.patch.object(probe_ip_51, "probe_once", side_effect=checks) as once, \
                mock.patch.object(probe_ip_51.time, "sleep"):
            result = probe_ip_51.probe_url("http://h:1/play/a/index.m3u8", 18.0)
        self.assertEqual(2, once.call_count)
        self.assertTrue(result["ok"])
        self.assertTrue(result["has51"])
        self.assertTrue(result["confirmed51"])
        self.assertEqual([2], result["surround"])
        self.assertIsNone(result["error"])

    def test_stereo_is_probed_once(self):
        with mock.patch.object(probe_ip_51, "probe_once", return_value=_check(STEREO)) as once:
            result = probe_ip_51.probe_url("http://h:1/play/a/index.m3u8", 18.0)
        once.assert_called_once()
        self.assertTrue(result["ok"])
        self.assertFalse(result["has51"])
        self.assertFalse(result["confirmed51"])

    def test_error_is_retried_once_and_can_recover(self):
        side = [_check([], "timeout"), _check(STEREO)]
        with mock.patch.object(probe_ip_51, "probe_once", side_effect=side) as once, \
                mock.patch.object(probe_ip_51.time, "sleep"):
            result = probe_ip_51.probe_url("http://h:1/play/a/index.m3u8", 18.0)
        self.assertEqual(2, once.call_count)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["error"])
        self.assertEqual(2, result["attempts"])

    def test_two_errors_stay_error(self):
        side = [_check([], "timeout"), _check([], "HTTP 500")]
        with mock.patch.object(probe_ip_51, "probe_once", side_effect=side), \
                mock.patch.object(probe_ip_51.time, "sleep"):
            result = probe_ip_51.probe_url("http://h:1/play/a/index.m3u8", 18.0)
        self.assertFalse(result["ok"])
        self.assertEqual("HTTP 500", result["error"])
        self.assertFalse(result["has51"])

    def test_confirmation_error_still_keeps_first_51(self):
        side = [_check(SURROUND), _check([], "timeout"), _check(SURROUND)]
        with mock.patch.object(probe_ip_51, "probe_once", side_effect=side), \
                mock.patch.object(probe_ip_51.time, "sleep"):
            result = probe_ip_51.probe_url("http://h:1/play/a/index.m3u8", 18.0)
        self.assertTrue(result["ok"])
        self.assertTrue(result["has51"])
        self.assertTrue(result["confirmed51"])
        self.assertIsNone(result["error"])


class NameHintTest(unittest.TestCase):
    def test_normalization_strips_vendor_prefixes_and_quality_suffixes(self):
        cases = {
            "ALCATEL GOLDEN": "golden",
            "ALCATEL GOLDEN EDGE MD2": "golden edge",
            "ZXGOLDEN EDGE": "golden edge",
            "@DIG - GOLDEN HD": "golden",
            "MPTS 1 AMC": "amc",
            "Z ANIMAL PLANET": "animal planet",
            "X CINE FAMILIAR": "cine familiar",
            "1 AXN HD_a0uq": "axn",
            "TELEHIT MUSICA": "telehit musica",
        }
        for raw, expected in cases.items():
            self.assertEqual(expected, probe_ip_51._suffix_name(raw), raw)

    def test_catalog_hint_is_exact_normalized_match_only(self):
        known = {"names": {"golden": ["Golden"], "golden edge": ["Golden Edge"]}}
        self.assertEqual(["Golden"], probe_ip_51.catalog_name_hints("ALCATEL GOLDEN", known))
        self.assertEqual(["Golden Edge"], probe_ip_51.catalog_name_hints("ZXGOLDEN EDGE", known))
        self.assertEqual([], probe_ip_51.catalog_name_hints("GOLDEN PREMIERE", known))


class KnownLoadingTest(unittest.TestCase):
    def test_urls_are_indexed_from_lista_and_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            lista = tmp_path / "1.m3u"
            lista.write_text(LISTA, encoding="utf-8")
            backups = tmp_path / "backups.json"
            backups.write_text(json.dumps(BACKUPS), encoding="utf-8")
            known = probe_ip_51.load_known([("Lista 1", lista)], backups)
        golden = known["by_url"]["http://h:1/play/a002/index.m3u8"]
        self.assertEqual("Lista 1", golden[0]["source"])
        self.assertEqual("0001", golden[0]["channelId"])
        edge = known["by_url"]["http://h:1/play/a009/index.m3u8"]
        self.assertEqual("backups.json:backup", edge[0]["source"])
        self.assertEqual(6, edge[0]["audioChannels"])
        self.assertIn("golden", known["names"])
        self.assertIn("golden edge", known["names"])


class MissingEntriesTest(unittest.TestCase):
    def test_selects_only_unprobed_non_adult_urls(self):
        entries = [
            {"url": "http://h:1/play/a/index.m3u8", "adult": False},
            {"url": "http://h:1/play/b/index.m3u8", "adult": False},
            {"url": "http://h:1/play/c/index.m3u8", "adult": False},
            {"url": "http://h:1/play/d/index.m3u8", "adult": True},
        ]
        previous = {"entries": [
            {"url": "http://h:1/play/a/index.m3u8", "probed": True},
            {"url": "http://h:1/play/b/index.m3u8", "probed": False},
            {"url": "http://h:1/play/c/index.m3u8", "probed": False},
        ]}
        planned = probe_ip_51.missing_entries(entries, previous)
        self.assertEqual([
            "http://h:1/play/b/index.m3u8",
            "http://h:1/play/c/index.m3u8",
        ], [entry["url"] for entry in planned])

    def test_unknown_previous_urls_are_missing_and_output_contains_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "h_1.m3u8").write_text(PLAYLIST, encoding="utf-8")
            previous = tmp_path / "prev.json"
            previous.write_text(json.dumps({"entries": [
                {"url": "http://h:1/play/a002/index.m3u8", "probed": True},
            ]}), encoding="utf-8")
            out = tmp_path / "run.json"
            with mock.patch.object(probe_ip_51, "download_playlists", side_effect=AssertionError("no red")), \
                    mock.patch.object(probe_ip_51, "probe_once", return_value=_check(STEREO)), \
                    mock.patch.object(probe_ip_51, "urlopen", side_effect=AssertionError("no red")):
                code = probe_ip_51.main([
                    "--execute",
                    "--playlists-dir", str(tmp_path),
                    "--host", "h:1",
                    "--missing-from", str(previous),
                    "--lista", f"Lista 1={tmp_path / 'no-existe.m3u'}",
                    "--backups", str(tmp_path / "no-existe.json"),
                    "--out", str(out),
                ])
            payload = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(0, code)
        # a002 ya estaba sondeada, a001 es adulta: solo a003 (Adult Swim) queda pendiente.
        self.assertEqual(1, payload["summary"]["probed"])
        self.assertEqual(1, payload["summary"]["notProbed"])
        self.assertEqual(["http://h:1/play/a003/index.m3u8"],
                         [entry["url"] for entry in payload["entries"] if entry["probed"]])


class NoNetworkByDefaultTest(unittest.TestCase):
    def test_simulation_with_local_playlists_does_not_call_ffprobe(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "h_1.m3u8").write_text(PLAYLIST, encoding="utf-8")
            out = io.StringIO()
            with mock.patch.object(probe_ip_51, "probe_once",
                                   side_effect=AssertionError("no debe sondear sin --execute")), \
                    mock.patch.object(probe_ip_51, "urlopen",
                                      side_effect=AssertionError("no debe salir a la red")), \
                    redirect_stdout(out):
                code = probe_ip_51.main([
                    "--playlists-dir", str(tmp_path),
                    "--host", "h:1",
                    "--lista", f"Lista 1={tmp_path / 'no-existe.m3u'}",
                    "--backups", str(tmp_path / "no-existe.json"),
                ])
        self.assertEqual(0, code)
        self.assertIn("Simulación", out.getvalue())
        self.assertIn("2 URLs", out.getvalue())

    def test_workers_and_delay_are_bounded(self):
        parser = probe_ip_51.build_parser()
        with self.assertRaises(SystemExit):
            probe_ip_51.main(["--workers", "5", "--execute", "--out", "x.json"])
        with self.assertRaises(SystemExit):
            probe_ip_51.main(["--delay-ms", "10", "--execute", "--out", "x.json"])


if __name__ == "__main__":
    unittest.main()
