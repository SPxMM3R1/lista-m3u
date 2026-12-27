"""Revisión semanal de la papelera (2026-12-27): candidatos por nombre y reporte."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import revisar_papelera  # noqa: E402


def write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class NormalizeNameTest(unittest.TestCase):
    def test_quality_and_punctuation_are_ignored(self):
        self.assertEqual(revisar_papelera.normalize_name("A&E HD"), "ae")
        self.assertEqual(revisar_papelera.normalize_name("TNT Series HD"), "tntseries")
        self.assertEqual(revisar_papelera.normalize_name("Space México [IP 1.2.3.4]"), "spacemexico")
        self.assertEqual(revisar_papelera.normalize_name("24 Horas (720p)"), "24horas")
        self.assertEqual(revisar_papelera.normalize_name("A&E (PRINCIPAL)"), "ae")
        self.assertNotEqual(
            revisar_papelera.normalize_name("Cartoon Network (Turkiye)"),
            revisar_papelera.normalize_name("Cartoon Network"),
        )
        self.assertNotEqual(
            revisar_papelera.normalize_name("AMC (Afghanistan)"),
            revisar_papelera.normalize_name("AMC"),
        )


class CollectCandidatesTest(unittest.TestCase):
    def make_root(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        write(root, "m3u.m3u", "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Uno.cl" group-title="Nacionales",Canal Uno\nhttp://active/uno.m3u8\n')
        write(root, "2.m3u", "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Dos.cl" group-title="Series",Canal Dos HD\nhttp://active/dos.m3u8\n')
        write(root, "backups.json", json.dumps({"channels": {
            "Uno.cl": {
                "display_name": "Canal Uno",
                "backups": [{"tvg_id": "B1", "display_name": "Canal Uno", "url": "http://current/uno.m3u8"}],
                "papelera": [{"tvg_id": "B2", "display_name": "Canal Uno", "url": "http://trash/uno-backup.m3u8",
                              "papelera_motivo": "regla ESPN", "quality": {"ok": False, "height": 720}}],
            },
        }}, ensure_ascii=False))
        write(root, "data/lista2-nuevas-papelera.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="N1" group-title="Series",CANAL DOS\nhttp://trash/dos.m3u8\n'
              '#EXTINF:-1 tvg-id="N2" group-title="Series",Canal Dos HD\nhttp://trash/dos-dup.m3u8\n'
              '#EXTINF:-1 tvg-id="N3" group-title="Series",Canal Dos\nhttp://active/dos.m3u8\n'
              '#EXTINF:-1 tvg-id="N4" group-title="Series",Canal Raro\nhttp://trash/raro.m3u8\n')
        write(root, "channel-catalog.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="D1" group-title="Series",Canal Dos\nhttp://trash/layout-dos.m3u8\n'
              '#EXTINF:-1 tvg-id="D2",Viejo\nhttp://trash/viejo.m3u8\n')
        write(root, "data/channel-editor-layout.json", json.dumps({"channels": [
            {"state": "deleted", "kind": "m3u", "tvgId": "D1", "displayName": "Canal Dos", "sourceList": "1.m3u"},
            {"state": "active", "kind": "m3u", "tvgId": "D2", "displayName": "Viejo", "sourceList": "1.m3u"},
        ]}))
        return root

    def test_candidates_by_name_deduplicated_and_skipping_used_urls(self):
        root = self.make_root()
        candidates, summary = revisar_papelera.collect_candidates(root)
        urls = {candidate["url"] for candidate in candidates}
        self.assertIn("http://trash/uno-backup.m3u8", urls)  # respaldo en papelera
        self.assertIn("http://trash/dos.m3u8", urls)  # bloque por nombre "CANAL DOS"
        self.assertIn("http://trash/layout-dos.m3u8", urls)  # layout borrado por nombre
        self.assertNotIn("http://trash/raro.m3u8", urls)  # no coincide con nada
        self.assertNotIn("http://active/dos.m3u8", urls)  # URL activa
        self.assertNotIn("http://current/uno.m3u8", urls)  # respaldo vigente
        by_url = {c["url"]: c for c in candidates}
        backup = by_url["http://trash/uno-backup.m3u8"]
        self.assertEqual(backup["motivos"], ["regla ESPN"])
        self.assertFalse(backup["prior_ok"])
        self.assertTrue(any(m["kind"] == "respaldo" for m in backup["matches"]))
        self.assertEqual(summary["candidatos"], len(candidates))

    def test_probe_and_report_only_list_opening_candidates(self):
        candidates = [
            {"url": "http://a/ok.m3u8", "names": ["Uno"], "sources": ["x"], "motivos": [],
             "matches": [{"kind": "activo", "channel": "Uno", "detail": "Lista 1 · Uno"}],
             "host": "a", "result": {"ok": True, "width": 1280, "height": 720, "fps": 30.0}},
            {"url": "http://b/no.m3u8", "names": ["Dos"], "sources": ["x"], "motivos": [],
             "matches": [{"kind": "activo", "channel": "Dos", "detail": "Lista 1 · Dos"}],
             "host": "b", "result": {"ok": False, "error": "TimeoutExpired"}},
        ]
        summary = {"candidatos": 2, "papeleras": {"x": 2}}
        report, markdown = revisar_papelera.build_report(candidates, summary, "2026-12-27T00:00:00+00:00")
        self.assertEqual(report["summary"]["abren"], 1)
        self.assertEqual(report["summary"]["no_abren"], 1)
        self.assertIn("Lista 1 · Uno", markdown)
        self.assertIn("1280x720", markdown)
        self.assertNotIn("Dos", markdown)

    def test_probe_url_marks_open_with_frames(self):
        payload = json.dumps({
            "streams": [{"width": 1280, "height": 720, "avg_frame_rate": "30000/1001"}],
            "frames": [{"pts_time": "0.0"}, {"pts_time": "0.03"}],
        })
        with patch.object(revisar_papelera.subprocess, "run",
                          return_value=type("R", (), {"stdout": payload})()):
            result = revisar_papelera.probe_url("http://example/x", 2)
        self.assertTrue(result["ok"])
        self.assertEqual((result["width"], result["height"], result["fps"]), (1280, 720, 29.97))


if __name__ == "__main__":
    unittest.main()
