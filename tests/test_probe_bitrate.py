"""tools/probe_bitrate.py: audio en una representación HLS aparte (2026-12-28, Mega)."""

import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("probe_bitrate", ROOT / "tools" / "probe_bitrate.py")
probe_bitrate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe_bitrate)


def packet_frames(args, deadline=None):
    """Salida mínima de ffprobe para paquetes y cuadros (probe ok)."""
    if "packet=size,pts_time" in args:
        return json.dumps({"packets": [{"pts_time": str(i / 5), "size": 1000} for i in range(12)]})
    return json.dumps({"frames": [{"pts_time": str(i / 5), "interlaced_frame": 0} for i in range(12)]})


def audio_stream(codec="ac3", channels=2, lang="spa"):
    return {"codec_type": "audio", "codec_name": codec, "channels": channels,
            "tags": {"language": lang}}


class SeparateAudioTest(unittest.TestCase):
    def test_audio_comes_from_master_when_variant_has_none(self):
        video = {"codec_type": "video", "codec_name": "h264"}
        audio = {"codec_type": "audio", "codec_name": "aac", "channels": 2,
                 "tags": {"language": "es"}}
        info = {"streams": [video]}
        with mock.patch.object(probe_bitrate, "read_streams",
                               return_value={"streams": [audio]}) as reader:
            self.assertTrue(probe_bitrate.complete_separate_audio(
                info, "https://x/master.m3u8", "https://x/video.m3u8", 10.0))
        reader.assert_called_once_with("https://x/master.m3u8", 10.0, audio_only=True)
        self.assertEqual([video, audio], info["streams"])

    def test_muxed_audio_does_not_query_master(self):
        audio = {"codec_type": "audio", "codec_name": "aac"}
        info = {"streams": [{"codec_type": "video"}, audio]}
        with mock.patch.object(probe_bitrate, "read_streams") as reader:
            self.assertFalse(probe_bitrate.complete_separate_audio(
                info, "https://x/master.m3u8", "https://x/video.m3u8", 10.0))
        reader.assert_not_called()

    def test_probe_keeps_video_and_takes_audio_from_master(self):
        video = {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                 "avg_frame_rate": "30000/1001"}
        audio = {"codec_type": "audio", "codec_name": "aac", "channels": 2,
                 "tags": {"language": "es"}}
        reads = []

        def fake_read(url, deadline, audio_only=False):
            reads.append((url, audio_only))
            return {"streams": [audio]} if audio_only else {"streams": [video]}

        def fake_run(args, deadline=None):
            if "packet=size,pts_time" in args:
                return json.dumps({"packets": [{"pts_time": str(i / 5), "size": 1000}
                                               for i in range(12)]})
            return json.dumps({"frames": [{"pts_time": str(i / 5), "interlaced_frame": 0}
                                          for i in range(12)]})

        with mock.patch.object(probe_bitrate, "best_variant",
                               return_value=("http://x/video.m3u8", 4)), \
                mock.patch.object(probe_bitrate, "read_streams", side_effect=fake_read), \
                mock.patch.object(probe_bitrate, "run", side_effect=fake_run):
            result = probe_bitrate.probe(("0105", "Mega", "http://x/master.m3u8"))

        self.assertEqual([("http://x/video.m3u8", False), ("http://x/master.m3u8", True)], reads)
        self.assertTrue(result["ok"])
        self.assertEqual("http://x/master.m3u8", result["url"])
        self.assertEqual("http://x/video.m3u8", result["variant_url"])
        self.assertEqual("aac", result["audio_codec"])
        self.assertEqual(["aac"], result["audio_codecs"])
        self.assertEqual(["es"], result["audio_langs"])
        self.assertEqual([2], result["audio_channels_all"])
        self.assertFalse(result["audio_51"])


class AllAudioTracksTest(unittest.TestCase):
    """2026-12-28: el 5.1 puede estar en cualquier pista, no solo en la primera."""

    VIDEO = {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
             "avg_frame_rate": "30000/1001"}

    def test_all_audio_tracks_expose_channels_and_51(self):
        audio = [audio_stream("ac3", 2, "spa"), audio_stream("ac3", 2, "eng"),
                 audio_stream("ac3", 6, "spa"), audio_stream("ac3", 6, "eng")]
        with mock.patch.object(probe_bitrate, "best_variant",
                               return_value=("http://x/video.m3u8", 0)), \
                mock.patch.object(probe_bitrate, "read_streams",
                                  return_value={"streams": [self.VIDEO, *audio]}), \
                mock.patch.object(probe_bitrate, "run", side_effect=packet_frames):
            result = probe_bitrate.probe(("x", "Golden", "http://x/video.m3u8"))

        self.assertEqual(2, result["audio_channels"])          # la 1.ª pista no cambia de significado
        self.assertEqual([2, 2, 6, 6], result["audio_channels_all"])
        self.assertTrue(result["audio_51"])
        self.assertEqual(["spa", "eng", "spa", "eng"], result["audio_langs"])
        self.assertEqual(["ac3"], result["audio_codecs"])

    def test_stereo_only_tracks_are_not_51_and_missing_channels_count_zero(self):
        audio = [audio_stream("aac", 2, "spa"), audio_stream("aac", 2, "eng"),
                 {"codec_type": "audio", "codec_name": "aac"}]
        with mock.patch.object(probe_bitrate, "best_variant",
                               return_value=("http://x/video.m3u8", 0)), \
                mock.patch.object(probe_bitrate, "read_streams",
                                  return_value={"streams": [self.VIDEO, *audio]}), \
                mock.patch.object(probe_bitrate, "run", side_effect=packet_frames):
            result = probe_bitrate.probe(("x", "Estéreo", "http://x/video.m3u8"))

        self.assertEqual(2, result["audio_channels"])
        self.assertEqual([2, 2, 0], result["audio_channels_all"])
        self.assertFalse(result["audio_51"])

    def test_master_audio_tracks_added_by_complete_separate_audio_count_for_51(self):
        # Mega: la variante solo trae video; las pistas (incluida una 5.1) vienen de la maestra.
        audio = [audio_stream("aac", 2, "spa"), audio_stream("ac3", 6, "spa")]
        reads = []

        def fake_read(url, deadline, audio_only=False):
            reads.append((url, audio_only))
            return {"streams": audio} if audio_only else {"streams": [self.VIDEO]}

        with mock.patch.object(probe_bitrate, "best_variant",
                               return_value=("http://x/video.m3u8", 4)), \
                mock.patch.object(probe_bitrate, "read_streams", side_effect=fake_read), \
                mock.patch.object(probe_bitrate, "run", side_effect=packet_frames):
            result = probe_bitrate.probe(("0105", "Mega", "http://x/master.m3u8"))

        self.assertEqual([("http://x/video.m3u8", False), ("http://x/master.m3u8", True)], reads)
        self.assertEqual(2, result["audio_channels"])
        self.assertEqual([2, 6], result["audio_channels_all"])
        self.assertTrue(result["audio_51"])

    def test_no_audio_tracks_exposes_empty_list_and_false(self):
        with mock.patch.object(probe_bitrate, "best_variant",
                               return_value=("http://x/video.m3u8", 0)), \
                mock.patch.object(probe_bitrate, "read_streams",
                                  return_value={"streams": [self.VIDEO]}), \
                mock.patch.object(probe_bitrate, "run", side_effect=packet_frames):
            result = probe_bitrate.probe(("x", "Mudo", "http://x/video.m3u8"))

        self.assertEqual([], result["audio_channels_all"])
        self.assertFalse(result["audio_51"])
        self.assertNotIn("audio_channels", result)
        self.assertEqual([], result["audio_langs"])
        self.assertEqual([], result["audio_codecs"])


class InterlacedFpsTest(unittest.TestCase):
    def test_1080i_declared_59_94_counts_decoded_frames(self):
        # 2026-12-28: ffprobe declara 60000/1001 (campos) pero se decodifican 29,97 cuadros.
        video = {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                 "avg_frame_rate": "60000/1001"}

        def fake_run(args, deadline=None):
            if "packet=size,pts_time" in args:
                return json.dumps({"packets": [{"pts_time": str(i / 5), "size": 1000}
                                               for i in range(12)]})
            return json.dumps({"frames": [{"pts_time": str(i / 29.97), "interlaced_frame": 1}
                                          for i in range(36)]})

        with mock.patch.object(probe_bitrate, "best_variant",
                               return_value=("http://x/video.m3u8", 1)), \
                mock.patch.object(probe_bitrate, "read_streams", return_value={"streams": [video]}), \
                mock.patch.object(probe_bitrate, "run", side_effect=fake_run):
            result = probe_bitrate.probe(("0106", "1080i", "http://x/video.m3u8"))

        self.assertTrue(result["interlaced"])
        self.assertEqual("60000/1001", result["fps"])
        self.assertAlmostEqual(29.97, result["fps_measured"], places=2)


if __name__ == "__main__":
    unittest.main()
