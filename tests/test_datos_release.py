"""Archivos generados en release (datos_release.py): empaquetado y URL públicas."""
import tarfile
import tempfile
import unittest
from pathlib import Path

import datos_release


class DatosReleaseTest(unittest.TestCase):
    def test_pack_excludes_manual_corrections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "epg" / "canales").mkdir(parents=True)
            (root / "epg" / "manual").mkdir(parents=True)
            (root / "epg" / "canales" / "a.xml").write_text("<tv/>")
            (root / "epg" / "manual" / "fix.xml").write_text("<tv/>")
            archive = datos_release.pack_state(root)
            with tarfile.open(archive, "r:gz") as tar:
                names = tar.getnames()
            self.assertIn("epg/canales/a.xml", names)
            self.assertFalse(any(n.startswith("epg/manual") for n in names))

    def test_extract_never_overwrites_manual_corrections(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            dst = Path(tmp) / "dst"
            (src / "epg" / "canales").mkdir(parents=True)
            (src / "epg" / "manual").mkdir(parents=True)
            (src / "epg" / "canales" / "a.xml").write_text("nuevo")
            (src / "epg" / "manual" / "fix.xml").write_text("de-release")
            archive = datos_release.pack_state(src)
            (dst / "epg" / "manual").mkdir(parents=True)
            (dst / "epg" / "manual" / "fix.xml").write_text("de-git")
            datos_release._extract_state(archive, dst)
            self.assertEqual((dst / "epg" / "canales" / "a.xml").read_text(), "nuevo")
            self.assertEqual((dst / "epg" / "manual" / "fix.xml").read_text(), "de-git")

    def test_public_url_uses_release_tag(self):
        url = datos_release.public_url("epg.xml")
        self.assertTrue(url.startswith("https://github.com/"))
        self.assertTrue(url.endswith(f"/releases/download/{datos_release.TAG}/epg.xml"))


if __name__ == "__main__":
    unittest.main()
