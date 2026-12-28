"""backups.json (2026-10-24): respaldos de canales de Lista 1 y Lista 2, legibles y coherentes con el catálogo."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BackupsJsonTest(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))
        layout = json.loads((ROOT / "data" / "channel-editor-layout.json").read_text(encoding="utf-8"))
        self.rows = {row.get("tvgId"): row for row in layout["channels"] if row.get("tvgId")}

    def test_file_fits_what_the_app_accepts(self):
        # 2026-11-04: pasó los 512 KiB de la app y las TVs dejaron de actualizarlo sin aviso. VibeM3U
        # 0.6.58 acepta 4 MiB (PublishedDirectBackups.MAX_BYTES); se avisa antes de llegar.
        self.assertLess((ROOT / "backups.json").stat().st_size, 3 * 1024 * 1024)

    def _active_list_two_ids(self) -> set[str]:
        ids = {row.get("tvgId") for row in self.rows.values()
               if row.get("state") == "active" and row.get("sourceList") == "2.m3u"}
        block = ROOT / "data" / "lista2-nuevas.m3u"
        if block.is_file():
            for line in block.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("#EXTINF") and 'tvg-id="' in line:
                    ids.add(line.split('tvg-id="', 1)[1].split('"', 1)[0])
        return {value for value in ids if value}

    def test_every_principal_is_an_active_list_one_or_list_two_channel(self):
        active_list_two = self._active_list_two_ids()
        for key, entry in self.doc["channels"].items():
            with self.subTest(channel=entry["display_name"]):
                row = self.rows.get(key)
                self.assertIsNotNone(row, "el canal principal no está en el catálogo")
                # 2026-11-02 (pedido del usuario «agrúpalo en la misma lista 2, pero con la lógica de
                # la lista 1») y 2026-12-28 (clones internos de Lista 2): hay principales de
                # Lista 1 y Lista 2 con sus clones de respaldo.
                self.assertIn(row.get("sourceList"), {"1.m3u", "2.m3u"})
                # Un principal mandado a la papelera desde la app (FX, 2026-10-30) conserva su
                # registro de respaldos por si se recupera.
                self.assertIn(row.get("state"), {"active", "hidden", "deleted"})
                if key in active_list_two:
                    # La app VibeM3U solo adjunta backups.json a las filas activas del layout:
                    # un principal del bloque de nuevas de Lista 2 debe tener su fila activa.
                    self.assertEqual("active", row.get("state"))
                    self.assertEqual("2.m3u", row.get("sourceList"))
                    self.assertEqual("Lista 2", entry.get("list"))

    def test_every_copy_is_out_of_the_lists_and_fully_described(self):
        app_fields = {"tvg_id", "display_name", "url", "group"}
        active_list_two = self._active_list_two_ids()
        seen = set()
        for entry in self.doc["channels"].values():
            # 2026-12-08: la papelera (sin señal 7 días) cumple lo mismo y no repite copias.
            for copy in entry["backups"] + entry.get("papelera", []):
                with self.subTest(copy=copy.get("tvg_id")):
                    self.assertTrue(app_fields <= copy.keys(), "faltan campos que lee la app")
                    self.assertTrue({"source_name", "from_list", "from_number"} <= copy.keys())
                    self.assertTrue(copy["url"].startswith(("http://", "https://")))
                    self.assertNotIn(copy["tvg_id"], seen, "copia repetida")
                    self.assertNotIn(copy["tvg_id"], active_list_two, "copia publicada en Lista 2")
                    seen.add(copy["tvg_id"])
                    self.assertEqual("deleted", self.rows[copy["tvg_id"]].get("state"),
                                     "una copia de respaldo sigue publicada en la lista")


if __name__ == "__main__":
    unittest.main()
