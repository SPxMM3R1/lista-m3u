"""tools/probe_stability.py (2026-12-08): estabilidad de 30 s en vivo para elegir la principal."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("probe_stability", ROOT / "tools/probe_stability.py")
stability = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stability)


class ProbeStabilityTest(unittest.TestCase):
    def test_segments_arriving_in_jumps_are_not_stalls(self):
        # Colchón de 18 s al entrar y segmentos de 6 s que llegan cada 6 s: sin cortes.
        samples = [(0.5, 6.0), (0.8, 12.0), (1.0, 18.0), (7.0, 24.0), (13.0, 30.0)]
        self.assertEqual((30.0, 0), stability.parse_progress(samples))

    def test_slow_download_counts_stalls(self):
        samples = [(0.5, 6.0), (1.0, 12.0), (11.0, 18.0), (21.0, 24.0), (30.0, 30.0)]
        self.assertEqual((30.0, 2), stability.parse_progress(samples))

    def test_decoder_warnings_at_start_are_not_errors(self):
        # Diagnóstico 2026-12-08: estas líneas salían ~80 veces en casi todas las señales.
        for line in ("[h264 @ 0x5e3c0] non-existing PPS 0 referenced", "[h264 @ 0x5e3c0] no frame!",
                     "[NULL @ 0x5cf40] non-existing PPS 0 referenced", "    Last message repeated 1 times"):
            self.assertFalse(stability.is_stream_error(line), line)
        for line in ("[hls @ 0x1] Failed to open segment 12 of playlist 0",
                     "[http @ 0x1] HTTP error 404 Not Found",
                     "[mpegts @ 0x1] Packet corrupt (stream = 0, dts = 1)"):
            self.assertTrue(stability.is_stream_error(line), line)

    def test_score(self):
        self.assertEqual(100, stability.score(True, 0, 0))
        self.assertEqual(65, stability.score(True, 1, 2))
        self.assertEqual(25, stability.score(True, 1, 50))
        self.assertEqual(0, stability.score(False, 0, 0))


    def test_long_reads_count_per_30_seconds(self):
        # 2026-12-23: 3 cortes en 90 s pesan como 1 en 30 s.
        self.assertEqual(stability.score(True, 1, 0), stability.score(True, 3, 0, 90))
        self.assertEqual(stability.score(True, 0, 2), stability.score(True, 0, 6, 90))
        self.assertEqual(135, stability.timeout_for(90))

    def test_cuts_at_the_same_time_on_several_servers_are_github(self):
        def read(host, cuts=(), errors=(), start=0.0, end=40.0):
            return {"host": host, "inicio": start, "fin": end, "objetivo": 30, "alcanzo": True, "segundos": 30.0,
                    "cortes": len(cuts), "errores": len(errors), "cortes_t": list(cuts), "errores_t": list(errors),
                    "puntaje": stability.score(True, len(cuts), len(errors))}
        reads = [read("a:1", cuts=[10.0]), read("b:1", cuts=[11.0]), read("c:1", errors=[12.0]),
                 read("d:1"), read("e:1", cuts=[30.0])]
        cleaned, dropped = stability.discount_shared(reads)
        self.assertEqual(3, dropped)
        self.assertEqual([100, 100, 100, 100, 75], [item["puntaje"] for item in cleaned])
        self.assertEqual(1, cleaned[0]["descartados"])
        self.assertNotIn("cortes_t", cleaned[0])

    def test_one_bad_server_is_not_github(self):
        # Tres lecturas del mismo servidor cortadas a la vez: es el servidor, cuenta.
        reads = [{"host": "a:1", "inicio": 0.0, "fin": 40.0, "objetivo": 30, "alcanzo": True, "segundos": 30.0,
                  "cortes": 1, "errores": 0, "cortes_t": [10.0 + n], "errores_t": [], "puntaje": 75}
                 for n in range(3)]
        reads.append({"host": "b:1", "inicio": 0.0, "fin": 40.0, "objetivo": 30, "alcanzo": True,
                      "segundos": 30.0, "cortes": 0, "errores": 0, "cortes_t": [], "errores_t": [], "puntaje": 100})
        cleaned, dropped = stability.discount_shared(reads)
        self.assertEqual(0, dropped)
        self.assertEqual([75, 75, 75, 100], [item["puntaje"] for item in cleaned])


if __name__ == "__main__":
    unittest.main()
