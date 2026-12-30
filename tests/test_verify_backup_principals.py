"""scripts/verify_backup_principals.py: la principal publicada es la mejor medida (2026-12-30)."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "verify_backup_principals", ROOT / "scripts" / "verify_backup_principals.py")
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)


def quality(height=1080, kbps=6000, qscore=100.0, stability=100.0):
    return {
        "ok": True, "height": height, "width": height * 16 // 9, "fps": 30.0, "kbps": kbps,
        "interlaced": False, "audio": "aac", "ac3": False, "audio_51": False,
        "calidad": {"v": 2, "dias": [qscore] * 4, "puntaje": qscore, "hasta": "2026-12-29"},
        "estabilidad": {"v": 2, "dias": [stability] * 10, "puntaje": stability},
    }


def playlist(path: Path, channels: dict[str, str]):
    lines = ["#EXTM3U"]
    for key, url in channels.items():
        lines += [f'#EXTINF:-1 tvg-id="{key}",{key}', url]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class VerifyBackupPrincipalsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.principal_url = "http://x/p.m3u8"
        self.copy_url = "http://x/c.m3u8"
        self.clean = self.channel(quality(), copy=quality(height=720, kbps=3000, qscore=70.0, stability=90.0))

    def tearDown(self):
        self.folder.cleanup()

    def channel(self, principal, copy=None, **extra):
        entry = {"display_name": "AXN", "principal_quality": principal, "backups": [], **extra}
        if copy is not None:
            entry["backups"] = [{"tvg_id": "c", "url": self.copy_url, "source_name": "c", "quality": copy}]
        return entry

    def write(self, channels: dict, streams: dict | None = None):
        (self.root / "backups.json").write_text(
            json.dumps({"schema": 1, "channels": channels}, ensure_ascii=False), encoding="utf-8")
        (self.root / "stream-overrides.json").write_text(
            json.dumps(streams or {"channels": {}}, ensure_ascii=False), encoding="utf-8")
        listed = {key: entry.get("principal_url", self.principal_url) for key, entry in channels.items()}
        playlist(self.root / "m3u.m3u", listed)
        playlist(self.root / "m3u-externa.m3u", {})

    def artifact(self, principal: str, copies: dict[str, str] | None = None) -> Path:
        path = self.root / "calidad.json"
        path.write_text(json.dumps({"measured_at": "2026-12-30 09:15 UTC", "results": {},
                                    "manifest": {"channels": {
                                        "b": {"principal": principal,
                                              "copies": copies or {"c": self.copy_url}}}}}),
                        encoding="utf-8")
        return path

    def test_clean_state_passes(self):
        self.write({"b": self.clean})
        report = verify.verify(self.root, use_tv=False)
        self.assertEqual([], report["violaciones"])
        self.assertEqual(1, report["revisados"])

    def test_better_copy_without_swap_is_a_violation(self):
        worse = quality(height=720, kbps=2000, qscore=60.0, stability=90.0)
        better = quality(height=1080, kbps=6000, qscore=100.0, stability=100.0)
        self.write({"b": self.channel(worse, copy=better)})
        report = verify.verify(self.root, use_tv=False)
        self.assertEqual(1, len(report["violaciones"]))
        self.assertIn("gana por evidencia", report["violaciones"][0]["motivo"])

    def test_unapplied_stream_override_is_a_violation(self):
        self.write({"b": self.clean},
                   streams={"channels": {"b": {"url": "http://x/otra.m3u8", "reason": "prueba"}}})
        report = verify.verify(self.root, use_tv=False)
        self.assertTrue(any("no coincide con la lista publicada" in item["motivo"]
                            for item in report["violaciones"]))

    def test_manifest_accepts_the_measured_url_and_rejects_another(self):
        self.write({"b": self.clean})
        report = verify.verify(self.root, self.artifact(self.principal_url), use_tv=False)
        self.assertEqual([], report["violaciones"])

        report = verify.verify(self.root, self.artifact("http://x/vieja.m3u8"), use_tv=False)
        self.assertTrue(any("no es una de las medidas" in item["motivo"]
                            for item in report["violaciones"]))

    def test_stale_channel_is_declared_and_not_ordered(self):
        self.write({"b": self.clean})
        stale = self.root / "estancados.txt"
        stale.write_text("b\n", encoding="utf-8")
        report = verify.verify(self.root, self.artifact("http://x/vieja.m3u8"), stale, use_tv=False)
        self.assertEqual([], report["violaciones"])
        self.assertTrue(any("medición desactualizada" in item["motivo"]
                            for item in report["excepciones"]))

    def test_manual_pin_is_an_exception(self):
        worse = quality(height=720, kbps=2000, qscore=60.0, stability=90.0)
        better = quality(height=1080, kbps=6000, qscore=100.0, stability=100.0)
        entry = self.channel(worse, copy=better, principal_manual={"url": self.principal_url,
                                                                   "desde": "2026-12-30"})
        self.write({"b": entry})
        report = verify.verify(self.root, use_tv=False)
        self.assertEqual([], report["violaciones"])
        self.assertTrue(any("elegida en la app" in item["motivo"] for item in report["excepciones"]))


if __name__ == "__main__":
    unittest.main()
