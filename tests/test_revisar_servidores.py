"""Revisión semanal de servidores (2026-12-27): inventario, catálogo y candidatos."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import papelera_entidades as pe  # noqa: E402
import revisar_servidores as rv  # noqa: E402


def write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ServerLabelTest(unittest.TestCase):
    def test_astra_label_token_and_index_are_stripped(self):
        keys = rv.server_label_keys("1 AXN HD_a0uq")
        self.assertIn("axn", keys)
        keys = rv.server_label_keys("@DIG -  CARACOL TV HD2")
        self.assertIn("caracoltv", keys)
        keys = rv.server_label_keys("11 - Repretel")
        self.assertIn("repretel", keys)
        self.assertNotIn("11", keys)
        keys = rv.server_label_keys("02-La Red")
        self.assertIn("lared", keys)

    def test_raw_label_key_goes_before_leading_digit_strip(self):
        keys = rv.server_label_keys("24 Horas")
        self.assertEqual(keys[0], "24horas")
        self.assertIn("horas", keys)


class ParseServerPlaylistTest(unittest.TestCase):
    def test_parses_names_and_resolves_relative_urls(self):
        text = (
            "#EXTM3U\n"
            "#EXTINF:-1,1 AXN HD_a0uq\nhttp://1.2.3.4:8000/play/a0kf/index.m3u8\n"
            '#EXTINF:-1 group-title="Series",Canal Dos\n/play/xyz/index.m3u8\n'
            "#EXTINF:-1,sin url\n"
        )
        items = rv.parse_server_playlist(text, "http://1.2.3.4:8000/playlist.m3u8")
        self.assertEqual(2, len(items))
        self.assertEqual("1 AXN HD_a0uq", items[0]["name"])
        self.assertEqual("http://1.2.3.4:8000/play/a0kf/index.m3u8", items[0]["url"])
        self.assertEqual("Canal Dos", items[1]["name"])
        self.assertEqual("http://1.2.3.4:8000/play/xyz/index.m3u8", items[1]["url"])
        self.assertEqual("Series", items[1]["group"])

    def test_media_hls_segments_are_not_channel_entries(self):
        text = (
            "#EXTM3U\n#EXT-X-TARGETDURATION:6\n"
            "#EXTINF:6.0,\nhttp://1.2.3.4:8000/seg/0001.ts\n"
        )
        self.assertEqual([], rv.parse_server_playlist(text, "http://1.2.3.4:8000/playlist.m3u8"))


class InventoryAndAnalysisTest(unittest.TestCase):
    def make_root(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        write(root, "m3u.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Uno.cl" group-title="Series",Canal Uno\n'
              "http://203.0.113.10:8000/play/a100/index.m3u8\n"
              '#EXTINF:-1 tvg-id="Dos.cl" group-title="Cine",Canal Dos\n'
              "https://cdn.example.com/live/dos.m3u8\n")
        write(root, "2.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Tres.cl" group-title="Series",Canal Tres\n'
              "https://play.example.com/play/px1/index.m3u8\n"
              '#EXTINF:-1 tvg-id="Cuatro.cl" group-title="Series",Canal Cuatro\n'
              "http://203.0.113.11:9000/other/cuatro.m3u8\n")
        write(root, "backups.json", json.dumps({"channels": {
            "Uno.cl": {
                "display_name": "Canal Uno",
                "backups": [{"tvg_id": "Copy.Uno", "display_name": "Canal Uno",
                             "url": "http://203.0.113.12:8000/play/b1/index.m3u8"}],
                "papelera": [{"tvg_id": "Old.Uno", "display_name": "Canal Uno",
                              "url": "http://203.0.113.13:8000/play/b2/index.m3u8",
                              "papelera_motivo": "sin señal 7 días"}],
            },
        }}, ensure_ascii=False))
        write(root, "channel-catalog.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Uno.cl" group-title="Series",Canal Uno\nhttp://203.0.113.10:8000/play/a100/index.m3u8\n'
              '#EXTINF:-1 tvg-id="Old.cl" group-title="Series",Canal Viejo\n'
              "http://203.0.113.14:8000/play/old/index.m3u8\n")
        write(root, "data/channel-editor-layout.json", json.dumps({"schemaVersion": 1, "channels": [
            {"kind": "m3u", "tvgId": "Uno.cl", "displayName": "Canal Uno", "name": "Canal Uno",
             "sourceList": "1.m3u", "state": "active", "order": 1, "number": 1},
            {"kind": "m3u", "tvgId": "Dos.cl", "displayName": "Canal Dos", "name": "Canal Dos",
             "sourceList": "1.m3u", "state": "active", "order": 2, "number": 2},
            {"kind": "m3u", "tvgId": "Tres.cl", "displayName": "Canal Tres", "name": "Canal Tres",
             "sourceList": "2.m3u", "state": "active", "order": 3, "number": 3},
            {"kind": "m3u", "tvgId": "Cuatro.cl", "displayName": "Canal Cuatro", "name": "Canal Cuatro",
             "sourceList": "2.m3u", "state": "active", "order": 4, "number": 4},
            {"kind": "m3u", "tvgId": "Old.cl", "displayName": "Canal Viejo",
             "name": "Canal Viejo [IP 1]", "sourceList": "2.m3u", "state": "deleted",
             "order": 5, "number": 5},
        ]}, ensure_ascii=False))
        write(root, "data/lista2-nuevas.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Nuevo.Cinco" group-title="Series",Canal Cinco\n'
              "http://203.0.113.16:8000/play/new1/index.m3u8\n")
        write(root, "data/lista2-nuevas-papelera.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Nuevo.Seis" group-title="Series",Canal Seis\n'
              "http://203.0.113.15:8000/play/new2/index.m3u8\n")
        return root

    def test_inventory_collects_all_sources_and_only_candidate_hosts(self):
        root = self.make_root()
        inv = rv.collect_inventory(root)
        hosts = {item["host"] for item in inv["candidate_hosts"]}
        self.assertIn("203.0.113.10:8000", hosts)
        self.assertIn("203.0.113.11:9000", hosts)  # IP aunque no tenga /play/
        self.assertIn("203.0.113.12:8000", hosts)  # respaldo vigente
        self.assertIn("203.0.113.13:8000", hosts)  # papelera respaldo
        self.assertIn("203.0.113.14:8000", hosts)  # layout borrado vía catálogo
        self.assertIn("203.0.113.15:8000", hosts)  # papelera bloque
        self.assertIn("play.example.com", hosts)  # dominio con /play/
        self.assertNotIn("cdn.example.com", hosts)  # dominio sin /play/: no se sondea
        self.assertIn(("203.0.113.10:8000", "/play/a100/index.m3u8", ""), inv["known_endpoints"])
        sources = inv["sources"]
        self.assertEqual(1, sources["Papelera layout (catálogo)"])
        self.assertEqual(1, sources["Respaldo (backups.json)"])
        self.assertEqual(1, sources["Papelera respaldo"])

    def test_analyze_playlists_finds_new_urls_of_known_channels(self):
        root = self.make_root()
        inv = rv.collect_inventory(root)
        entities = pe.build_entities(root, root / "channel-catalog.m3u")
        fetched = {
            "203.0.113.10:8000": {"ok": True, "status": 200, "text": (
                "#EXTM3U\n"
                "#EXTINF:-1,1 CANAL UNO HD_a0uq\nhttp://203.0.113.10:8000/play/a100/index.m3u8\n"
                "#EXTINF:-1,CANAL UNO\nhttp://203.0.113.10:8000/play/a200/index.m3u8\n"
                "#EXTINF:-1,CANAL DOS HD2\nhttp://203.0.113.10:8000/play/dos1/index.m3u8\n"
                "#EXTINF:-1,OTRO RARO\nhttp://203.0.113.10:8000/play/otro/index.m3u8\n"
            )},
            "play.example.com": {"ok": True, "status": 200, "text": (
                "#EXTM3U\n"
                "#EXTINF:-1,Canal Tres\n/play/px2/index.m3u8\n"
            )},
            "203.0.113.11:9000": {"ok": False, "status": 404, "error": "HTTP 404"},
        }
        result = rv.analyze_playlists(inv, entities, fetched)
        by_channel = {item["channel"]: item for item in result["candidates"]}
        self.assertEqual({"Canal Uno", "Canal Dos", "Canal Tres"}, set(by_channel))
        uno = by_channel["Canal Uno"]
        self.assertEqual("http://203.0.113.10:8000/play/a200/index.m3u8", uno["url"])
        self.assertEqual("Lista 1", uno["state"])
        self.assertEqual(1, uno["existing_on_host"])
        self.assertEqual(0, uno["missing_on_host"])
        dos = by_channel["Canal Dos"]
        self.assertEqual(0, dos["existing_on_host"])
        tres = by_channel["Canal Tres"]
        self.assertEqual("Lista 2", tres["state"])
        self.assertEqual("play.example.com", tres["server"])
        self.assertEqual(1, tres["existing_on_host"])
        self.assertEqual(1, tres["missing_on_host"])
        totals = result["totals"]
        self.assertEqual(4, totals["urls_nuevas"])
        self.assertEqual(3, totals["nuevas_canales_conocidos"])
        self.assertEqual(1, totals["nuevas_sin_coincidencia"])
        servers = {item["host"]: item for item in result["servers"]}
        self.assertFalse(servers["203.0.113.11:9000"]["ok"])
        self.assertEqual(200, servers["203.0.113.10:8000"]["status"])
        self.assertEqual(1, servers["203.0.113.10:8000"]["known"])
        self.assertEqual(3, servers["203.0.113.10:8000"]["new"])

    def test_run_scan_probes_and_report_hides_candidate_urls(self):
        root = self.make_root()

        def fake_fetch(url, timeout=10.0):
            if "203.0.113.10:8000" in url:
                return {"ok": True, "status": 200, "text": (
                    "#EXTM3U\n"
                    "#EXTINF:-1,CANAL UNO\nhttp://203.0.113.10:8000/play/a200/index.m3u8\n"
                )}
            return {"ok": False, "status": None, "error": "sin respuesta"}

        seen = []

        def fake_probe(candidates, *, timeout, workers, per_host):
            seen.extend(candidates)
            return [{**item, "result": {"ok": True, "width": 1280, "height": 720, "fps": 30.0}}
                    for item in candidates]

        report, markdown, _inventory = rv.run_scan(
            root, root / "channel-catalog.m3u",
            fetch_fn=fake_fetch, probe_fn=fake_probe,
        )
        self.assertEqual(1, len(seen))
        self.assertEqual(1, report["summary"]["abren"])
        self.assertEqual(0, report["summary"]["no_abren"])
        self.assertIn("Canal Uno", markdown)
        self.assertIn("1280x720", markdown)
        self.assertNotIn("http://203.0.113.10:8000/play/a200", markdown)
        self.assertEqual("http://203.0.113.10:8000/play/a200/index.m3u8",
                         report["candidates"][0]["url"])

    def test_state_baselines_first_scan_and_reports_only_new_endpoints(self):
        root = self.make_root()
        state_path = root / "data" / "servidores-estado.json"

        def playlist(*extra):
            lines = [
                "#EXTM3U",
                "#EXTINF:-1,CANAL UNO",
                "http://203.0.113.10:8000/play/a100/index.m3u8",
                "#EXTINF:-1,CANAL UNO",
                "http://203.0.113.10:8000/play/a200/index.m3u8",
            ]
            for token in extra:
                lines += ["#EXTINF:-1,CANAL UNO", f"http://203.0.113.10:8000/play/{token}/index.m3u8"]
            return {"ok": True, "status": 200, "text": "\n".join(lines) + "\n"}

        def fetch_ok_with_extra(url, timeout=10.0):
            if "203.0.113.10:8000" in url:
                return playlist(*args_extra)
            return {"ok": False, "status": None, "error": "sin respuesta"}

        def fetch_error(url, timeout=10.0):
            return {"ok": False, "status": None, "error": "sin respuesta"}

        args_extra: tuple[str, ...] = ()
        # Primera lectura: línea base silenciosa (guarda endpoints, no reporta).
        report, _md, _inv = rv.run_scan(
            root, root / "channel-catalog.m3u", fetch_fn=fetch_ok_with_extra,
            probe_enabled=False, state_path=state_path, update_state=True,
        )
        self.assertEqual([], report["candidates"])
        self.assertTrue(report["summary"]["estado_actualizado"])
        self.assertGreaterEqual(report["summary"]["baseline_hosts"], 1)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        host = "203.0.113.10:8000"
        id_a100 = rv.state_endpoint_id(
            host, rv.canonical_endpoint("http://203.0.113.10:8000/play/a100/index.m3u8")
        )
        id_a200 = rv.state_endpoint_id(
            host, rv.canonical_endpoint("http://203.0.113.10:8000/play/a200/index.m3u8")
        )
        self.assertEqual(sorted([id_a100, id_a200]), state["hosts"][host])
        self.assertNotIn("/play/a100/index.m3u8", state_path.read_text(encoding="utf-8"))
        # Estado anterior con rutas crudas se migra solo a huellas.
        self.assertEqual(id_a100, rv.normalize_state_endpoint(host, "/play/a100/index.m3u8"))
        self.assertEqual(id_a100, rv.normalize_state_endpoint(host, id_a100))

        # Segunda lectura con error: conserva el estado anterior y no reporta nada.
        report, _md, _inv = rv.run_scan(
            root, root / "channel-catalog.m3u", fetch_fn=fetch_error,
            probe_enabled=False, state_path=state_path, update_state=True,
        )
        self.assertEqual([], report["candidates"])
        self.assertFalse(report["summary"]["estado_actualizado"])
        state_after_error = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["hosts"], state_after_error["hosts"])

        # Tercera lectura: aparece a300; a200 ya estaba visto y no se reporta como nuevo.
        args_extra = ("a300",)
        report, _md, _inv = rv.run_scan(
            root, root / "channel-catalog.m3u", fetch_fn=fetch_ok_with_extra,
            probe_enabled=False, state_path=state_path, update_state=True,
        )
        self.assertEqual(["http://203.0.113.10:8000/play/a300/index.m3u8"],
                         [item["url"] for item in report["candidates"]])
        self.assertTrue(report["summary"]["estado_actualizado"])
        state_final = json.loads(state_path.read_text(encoding="utf-8"))
        id_a300 = rv.state_endpoint_id(
            host, rv.canonical_endpoint("http://203.0.113.10:8000/play/a300/index.m3u8")
        )
        self.assertIn(id_a300, state_final["hosts"][host])

    def test_trash_only_channels_are_not_reported_as_known_active_signals(self):
        root = self.make_root()
        inv = rv.collect_inventory(root)
        entities = pe.build_entities(root, root / "channel-catalog.m3u")
        fetched = {"203.0.113.10:8000": {"ok": True, "status": 200, "text": (
            "#EXTM3U\n"
            "#EXTINF:-1,CANAL VIEJO\nhttp://203.0.113.10:8000/play/viejo/index.m3u8\n"
        )}}
        result = rv.analyze_playlists(inv, entities, fetched)
        self.assertEqual([], result["candidates"])
        self.assertEqual(1, result["totals"]["nuevas_sin_coincidencia"])

    def test_probe_limit_marks_remaining_as_unprobed(self):
        candidates = [
            {"url": f"http://h/{index}", "channel": f"Canal {index}"} for index in range(4)
        ]

        def fake_probe(items, **kwargs):
            return [{**item, "result": {"ok": False, "error": "Timeout"}} for item in items]

        probed = rv._probe_candidates(candidates, fake_probe, timeout=1, workers=1,
                                      per_host=1, max_probe=2)
        self.assertEqual(2, sum(1 for item in probed if item.get("result")))
        self.assertEqual(2, sum(1 for item in probed if item.get("result") is None))

    def test_media_playlist_response_is_not_counted_as_channel_list(self):
        server = {"host": "203.0.113.10:8000", "ok": True, "status": 200, "error": "",
                  "entries": 0, "known": 0, "new": 0, "new_known_channel": 0, "new_other": 0}
        parsed = rv.parse_server_playlist("#EXTM3U\n#EXTINF:10.0,\nseg.ts\n", "http://x/playlist.m3u8")
        self.assertEqual([], parsed)
        self.assertFalse(server["ok"] and parsed)


class FetchTest(unittest.TestCase):
    def test_fetch_rejects_non_m3u(self):
        class Response:
            status = 200
            def __init__(self, data): self.data = data
            def read(self, _limit): return self.data
            def geturl(self): return "http://203.0.113.10:8000/playlist.m3u8"
            def __enter__(self): return self
            def __exit__(self, *args): return False

        with patch.object(rv.urllib.request, "urlopen", return_value=Response(b"<html>no</html>")):
            result = rv.fetch_playlist_text("http://203.0.113.10:8000/playlist.m3u8", 1)
        self.assertFalse(result["ok"])
        self.assertEqual("no es M3U", result["error"])


if __name__ == "__main__":
    unittest.main()
