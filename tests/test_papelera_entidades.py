"""Entidades de clones en la papelera (2026-12-27): agrupar y restaurar juntos."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import papelera_entidades as pe  # noqa: E402
import revisar_papelera  # noqa: E402


def write(root: Path, relative: str, text: str, *, newline: str = "\n") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))


class NameKeyTest(unittest.TestCase):
    def test_normaliza_prefijos_de_proveedor_y_palabras_de_copia(self):
        self.assertEqual(pe._name_key("@DIG - ESPN HD [IP 1.2.3.4]"), "espn")
        self.assertEqual(pe._name_key("CGTN Español"), "cgtnespanol")
        self.assertEqual(pe._name_key("SRT lifetime"), "lifetime")
        self.assertEqual(pe._name_key("CANAL CUATRO HD"), "canalcuatro")
        self.assertEqual(pe._name_key("Lifetime TRANSCODIFICADO"), "lifetime")


class PapeleraEntidadesTest(unittest.TestCase):
    def make_root(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        write(root, "m3u.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Own.A" group-title="Series",Canal Uno\nhttp://x/a\n'
              '#EXTINF:-1 tvg-id="Own.B" group-title="Cine",Canal Dos\nhttp://x/b\n'
              '#EXTINF:-1 tvg-id="ESP.Chile" group-title="Deportes",ESPN 2 Chile\nhttp://x/ech\n'
              '#EXTINF:-1 tvg-id="ESP.Colombia" group-title="Deportes",ESPN 2 Colombia\nhttp://x/eco\n'
              '#EXTINF:-1 tvg-id="HBO.cl" group-title="Cine",HBO\nhttp://x/hbo\n')
        write(root, "2.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Nuevo.Tres" group-title="Series",Canal Tres\nhttp://x/3\n'
              '#EXTINF:-1 tvg-id="Nuevo.T1" group-title="Series",Telenovelas\nhttp://x/t1\n')
        write(root, "backups.json", json.dumps({"schema": 1, "updated": "2026-12-27", "channels": {
            "Own.A": {
                "display_name": "Canal Uno",
                "backups": [{"tvg_id": "Copy.A0", "display_name": "Canal Uno", "group": "Series",
                             "source_name": "x", "from_list": "Lista 2", "from_number": 1, "url": "http://x/a0"}],
                "papelera": [{"tvg_id": "Copy.A1", "display_name": "Canal Uno", "group": "Series",
                              "source_name": "x", "from_list": "Lista 2", "from_number": 2,
                              "url": "http://x/a1", "papelera_desde": "2026-12-20",
                              "papelera_motivo": "sin señal 7 días"}],
            },
            "Own.B": {"display_name": "Canal Dos", "backups": []},
            "ESP.Chile": {"display_name": "ESPN 2 Chile", "backups": [
                {"tvg_id": "Copy.Chile0", "display_name": "ESPN 2", "group": "Deportes",
                 "source_name": "x", "from_list": "Lista 2", "from_number": 3, "url": "http://x/ch0"}],
                "papelera": []},
            "ESP.Colombia": {"display_name": "ESPN 2 Colombia", "backups": [
                {"tvg_id": "Copy.Col0", "display_name": "ESPN 2", "group": "Deportes",
                 "source_name": "x", "from_list": "Lista 2", "from_number": 4, "url": "http://x/co0"}],
                "papelera": []},
            "HBO.cl": {"display_name": "HBO", "backups": [], "papelera": []},
        }}, ensure_ascii=False, indent=2), newline="\r\n")
        layout = {
            "schemaVersion": 1, "excludedM3u": [],
            "channels": [
                {"kind": "m3u", "tvgId": "Own.A", "name": "Canal Uno", "displayName": "Canal Uno",
                 "group": "Series", "sourceList": "1.m3u", "state": "active", "order": 1, "number": 1},
                {"kind": "m3u", "tvgId": "Own.B", "name": "Canal Dos", "displayName": "Canal Dos",
                 "group": "Cine", "sourceList": "1.m3u", "state": "active", "order": 2, "number": 2},
                {"kind": "m3u", "tvgId": "ESP.Chile", "name": "ESPN 2 Chile", "displayName": "ESPN 2 Chile",
                 "group": "Deportes", "sourceList": "1.m3u", "state": "active", "order": 3, "number": 3},
                {"kind": "m3u", "tvgId": "ESP.Colombia", "name": "ESPN 2 Colombia", "displayName": "ESPN 2 Colombia",
                 "group": "Deportes", "sourceList": "1.m3u", "state": "active", "order": 4, "number": 4},
                {"kind": "m3u", "tvgId": "HBO.cl", "name": "HBO", "displayName": "HBO",
                 "group": "Cine", "sourceList": "1.m3u", "state": "active", "order": 5, "number": 5},
                {"kind": "provider", "provider": "highfly", "catalogKey": "SkySportsF1.uk",
                 "name": "Sky Sports F1", "displayName": "Sky Sports F1", "category": "Deportes",
                 "sourceList": "1.m3u", "state": "active", "order": 6, "number": 6},
                {"kind": "m3u", "tvgId": "Copy.A0", "name": "Canal Uno [IP 2]", "displayName": "Canal Uno",
                 "group": "Series", "sourceList": "2.m3u", "state": "deleted", "order": 7, "number": 2},
                {"kind": "m3u", "tvgId": "Copy.A1", "name": "Canal Uno HD [IP 3]", "displayName": "Canal Uno",
                 "group": "Series", "sourceList": "2.m3u", "state": "deleted", "order": 8, "number": 2},
                {"kind": "m3u", "tvgId": "PublicDirect.Clone1", "name": "Canal Uno [IP 4]",
                 "displayName": "Canal Uno", "group": "Series", "sourceList": "1.m3u",
                 "state": "deleted", "order": 9, "number": 3},
                {"kind": "m3u", "tvgId": "PublicDirect.Clone2", "name": "CANAL UNO HD [IP 5]",
                 "displayName": "CANAL UNO HD", "group": "Series", "sourceList": "2.m3u",
                 "state": "deleted", "order": 10, "number": 3},
                {"kind": "m3u", "tvgId": "Clone.HBO_D", "name": "HBO D [IP 6]", "displayName": "HBO D",
                 "group": "Cine", "sourceList": "1.m3u", "state": "deleted", "order": 11, "number": 4},
                {"kind": "m3u", "tvgId": "Deleted.Espn2", "name": "ESPN 2 [IP 7]", "displayName": "ESPN 2",
                 "group": "Deportes", "sourceList": "2.m3u", "state": "deleted", "order": 12, "number": 4},
                {"kind": "m3u", "tvgId": "PublicDirect.Telenovela1", "name": "Telenovelas [IP 8]",
                 "displayName": "Telenovelas", "group": "Series", "sourceList": "2.m3u",
                 "state": "deleted", "order": 13, "number": 5},
                {"kind": "m3u", "tvgId": "PublicDirect.Otro", "name": "Otro Canal [IP 9]",
                 "displayName": "Otro Canal", "group": "Cine", "sourceList": "2.m3u",
                 "state": "deleted", "order": 14, "number": 6},
            ],
        }
        write(root, "data/channel-editor-layout.json", json.dumps(layout, ensure_ascii=False))
        write(root, "data/lista2-nuevas.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Nuevo.Tres" tvg-name="Canal Tres" group-title="Series" x-vibem3u-block="nuevas",Canal Tres\n'
              "http://x/3\n"
              '#EXTINF:-1 tvg-id="Nuevo.T1" tvg-name="Telenovelas" group-title="Series" x-vibem3u-block="nuevas",Telenovelas\n'
              "http://x/t1\n", newline="\r\n")
        write(root, "data/lista2-nuevas-papelera.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="Nuevo.U1" tvg-name="OTRO" group-title="Series" x-vibem3u-block="nuevas",OTRO\nhttp://x/u\n'
              '#EXTINF:-1 tvg-id="Nuevo.C1" tvg-name="Canal Cuatro" group-title="Series" x-vibem3u-block="nuevas",Canal Cuatro\nhttp://x/c1\n'
              '#EXTINF:-1 tvg-id="Nuevo.C2" tvg-name="CANAL CUATRO HD" group-title="Series" x-vibem3u-block="nuevas",CANAL CUATRO HD\nhttp://x/c2\n',
              newline="\r\n")
        write(root, "data/lista2-tvvoo-papelera.json", json.dumps({
            "motivo": "Canales del bloque TvVoo de Lista 2 enviados a la papelera desde la app.",
            "canales": ["spain|vavoo_DAZN%20F1%7Cgroup%3Aes"],
        }, ensure_ascii=False))
        write(root, "channel-catalog.m3u",
              "#EXTM3U\n"
              '#EXTINF:-1 tvg-id="PublicDirect.Clone1" group-title="Series",Canal Uno\nhttp://x/clone1\n'
              '#EXTINF:-1 tvg-id="PublicDirect.Clone2" group-title="Series",CANAL UNO HD\nhttp://x/clone2\n'
              '#EXTINF:-1 tvg-id="Clone.HBO_D" group-title="Cine",HBO D\nhttp://x/hd\n'
              '#EXTINF:-1 tvg-id="Deleted.Espn2" group-title="Deportes",ESPN 2\nhttp://x/e2\n'
              '#EXTINF:-1 tvg-id="PublicDirect.Telenovela1" group-title="Series",Telenovelas\nhttp://x/tn\n')
        write(root, "contracts/clones-test.json", json.dumps({
            "clones_a_respaldo": [
                {"canal": "HBO", "copia": "Clone.HBO_D", "nombre": "HBO D"},
                {"canal": "Canal Uno", "copia": "PublicDirect.Clone1", "nombre": "Canal Uno"},
            ],
            "clones": [{"l1": "ESPN 2 Chile", "l2": "ESPN 2 Colombia", "audio": "prueba de guardia"}],
        }, ensure_ascii=False))
        write(root, "presentation-overrides.json", json.dumps({
            "schema": 1, "orders": {
                "1.m3u": ["Own.A", "Own.B", "ESP.Chile", "ESP.Colombia", "HBO.cl", "SkySportsF1.uk"],
                "m3u.m3u": ["Own.A", "Own.B", "ESP.Chile", "ESP.Colombia", "HBO.cl", "SkySportsF1.uk"],
                "2.m3u": [], "m3u-externa.m3u": [],
                "channel-catalog.m3u": ["Own.A", "Own.B"],
            },
            "info_lines": {"Own.A": "#EXTINF...", "Own.B": "#EXTINF...",
                           "PublicDirect.Clone1": "#EXTINF...", "PublicDirect.Clone2": "#EXTINF..."},
            "logos": {}, "names": {}, "excluded_m3u": [
                "PublicDirect.Clone1", "PublicDirect.Clone2", "Clone.HBO_D",
                "Deleted.Espn2", "PublicDirect.Otro",
            ],
            "assets": [], "trial_m3u": [], "external_list_disabled": False,
        }, ensure_ascii=False))
        return root

    def test_groups_clones_into_entities_without_mixing_active_feeds(self):
        root = self.make_root()
        entities = pe.build_entities(root)
        uno = pe.match_entities(entities, "Canal Uno")
        self.assertEqual(1, len(uno))
        self.assertEqual("Own.A", uno[0]["id"])
        self.assertEqual(["Copy.A1"], [x["tvg_id"] for x in uno[0]["trash_backups"]])
        self.assertEqual(
            {"PublicDirect.Clone1", "PublicDirect.Clone2"},
            {x["tvg_id"] for x in uno[0]["trash_layout"]},
        )
        # Copy.A0 es respaldo vigente (no papelera): su fila no cuenta como fila de canal.
        self.assertNotIn("Copy.A0", {x["tvg_id"] for x in uno[0]["trash_layout"]})
        # Contrato de letras: HBO D es clon de HBO.
        hbo = pe.match_entities(entities, "HBO")
        self.assertEqual(1, len(hbo))
        self.assertEqual(["Clone.HBO_D"], [x["tvg_id"] for x in hbo[0]["trash_layout"]])
        # Dos feeds activos distintos nunca se unen aunque un contrato los relacione.
        chile = pe.match_entities(entities, "ESPN 2 Chile")
        colombia = pe.match_entities(entities, "ESPN 2 Colombia")
        self.assertEqual(1, len(chile))
        self.assertEqual(1, len(colombia))
        self.assertNotEqual(chile[0]["id"], colombia[0]["id"])
        self.assertNotIn("Deleted.Espn2", {x["tvg_id"] for x in chile[0]["trash_layout"]})
        # Bloque: el nombre normalizado junta los clones del mismo canal.
        cuatro = pe.match_entities(entities, "Canal Cuatro")
        self.assertEqual(1, len(cuatro))
        self.assertEqual({"Nuevo.C1", "Nuevo.C2"}, {x["tvg_id"] for x in cuatro[0]["trash_block"]})
        # Telenovelas: bloque activo y fila vieja del layout en la misma entidad.
        telenovelas = pe.match_entities(entities, "Telenovelas")
        self.assertEqual(1, len(telenovelas))
        self.assertEqual(["PublicDirect.Telenovela1"],
                         [x["tvg_id"] for x in telenovelas[0]["trash_layout"]])
        # TvVoo en papelera también forma entidad.
        tvvoo = pe.match_entities(entities, "spain|vavoo_DAZN%20F1%7Cgroup%3Aes")
        self.assertEqual(1, len(tvvoo))
        self.assertEqual(1, len(tvvoo[0]["trash_tvvoo"]))

    def test_restore_entity_brings_all_clones_together(self):
        root = self.make_root()
        dry = pe.restore_entity(root, "Canal Uno", apply=False)
        self.assertTrue(dry["ok"])
        self.assertEqual(["PublicDirect.Clone1", "PublicDirect.Clone2"], dry["layout"])
        self.assertEqual(["Copy.A1"], dry["backups"])
        # dry-run no toca archivos.
        backups = json.loads((root / "backups.json").read_text(encoding="utf-8"))
        self.assertEqual(1, len(backups["channels"]["Own.A"]["papelera"]))

        result = pe.restore_entity(root, "Canal Uno", apply=True)
        self.assertTrue(result["ok"])
        self.assertEqual({"backups": 1, "block": 0, "layout": 2, "tvvoo": 0}, result["changed"])
        backups_bytes = (root / "backups.json").read_bytes()
        self.assertIn(b"\r\n", backups_bytes)  # conserva CRLF del archivo
        backups = json.loads(backups_bytes.decode("utf-8"))
        entry = backups["channels"]["Own.A"]
        self.assertNotIn("papelera", entry)
        self.assertEqual({"Copy.A0", "Copy.A1"}, {c["tvg_id"] for c in entry["backups"]})
        restored_copy = next(c for c in entry["backups"] if c["tvg_id"] == "Copy.A1")
        self.assertNotIn("papelera_motivo", restored_copy)
        self.assertNotIn("papelera_desde", restored_copy)

        layout = json.loads((root / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        states = {row["tvgId"]: row["state"] for row in layout["channels"] if row.get("tvgId")}
        self.assertEqual("active", states["PublicDirect.Clone1"])
        self.assertEqual("active", states["PublicDirect.Clone2"])
        # Las copias de respaldo siguen ocultas como deleted.
        self.assertEqual("deleted", states["Copy.A0"])
        self.assertEqual("deleted", states["Copy.A1"])
        self.assertEqual("deleted", states["PublicDirect.Otro"])
        self.assertEqual("deleted", states["Clone.HBO_D"])
        self.assertEqual(list(range(1, len(layout["channels"]) + 1)),
                         [row["order"] for row in layout["channels"]])
        content = {"schemaVersion": layout["schemaVersion"], "excludedM3u": layout["excludedM3u"],
                   "channels": layout["channels"]}
        digest = hashlib.sha256(
            json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.assertEqual(digest, layout["approval"]["sha256"])
        self.assertEqual("chat", layout["approval"]["source"])

        presentation = json.loads((root / "presentation-overrides.json").read_text(encoding="utf-8"))
        self.assertEqual(
            ["Own.A", "Own.B", "ESP.Chile", "ESP.Colombia", "HBO.cl", "SkySportsF1.uk",
             "PublicDirect.Clone1"],
            presentation["orders"]["1.m3u"],
        )
        self.assertEqual(["PublicDirect.Clone2"], presentation["orders"]["2.m3u"])
        self.assertNotIn("PublicDirect.Clone1", presentation["excluded_m3u"])
        self.assertNotIn("PublicDirect.Clone2", presentation["excluded_m3u"])
        self.assertIn("PublicDirect.Otro", presentation["excluded_m3u"])
        self.assertEqual(["Own.A", "Own.B"], presentation["orders"]["channel-catalog.m3u"])

    def test_restore_entity_returns_all_block_clones_to_list_two(self):
        root = self.make_root()
        result = pe.restore_entity(root, "Canal Cuatro", apply=True)
        self.assertTrue(result["ok"])
        self.assertEqual(2, result["changed"]["block"])
        block_bytes = (root / "data/lista2-nuevas.m3u").read_bytes()
        self.assertIn(b"\r\n", block_bytes)
        block = pe._m3u_blocks(root / "data/lista2-nuevas.m3u")
        trash = pe._m3u_blocks(root / "data/lista2-nuevas-papelera.m3u")
        self.assertEqual({"Nuevo.Tres", "Nuevo.T1", "Nuevo.C1", "Nuevo.C2"},
                         {b["tvg_id"] for b in block})
        self.assertEqual(["Nuevo.U1"], [b["tvg_id"] for b in trash])

    def test_restore_entity_reactivates_old_layout_row_of_block_channel(self):
        root = self.make_root()
        result = pe.restore_entity(root, "Telenovelas", apply=True)
        self.assertTrue(result["ok"])
        self.assertEqual(1, result["changed"]["layout"])
        layout = json.loads((root / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        row = next(r for r in layout["channels"] if r.get("tvgId") == "PublicDirect.Telenovela1")
        self.assertEqual("active", row["state"])
        # El canal activo del bloque no se duplica ni se cambia.
        block = pe._m3u_blocks(root / "data/lista2-nuevas.m3u")
        self.assertIn("Nuevo.T1", {b["tvg_id"] for b in block})

    def test_restore_tvvoo_removes_key_from_trash(self):
        root = self.make_root()
        result = pe.restore_entity(root, "spain|vavoo_DAZN%20F1%7Cgroup%3Aes", apply=True)
        self.assertTrue(result["ok"])
        self.assertEqual(1, result["changed"]["tvvoo"])
        payload = json.loads((root / "data/lista2-tvvoo-papelera.json").read_text(encoding="utf-8"))
        self.assertEqual([], payload["canales"])

    def test_restore_ambiguous_query_changes_nothing(self):
        root = self.make_root()
        before = (root / "data/channel-editor-layout.json").read_bytes()
        result = pe.restore_entity(root, "Canal", apply=True)
        self.assertFalse(result["ok"])
        self.assertGreater(len(result["ambiguous"]), 1)
        self.assertEqual(before, (root / "data/channel-editor-layout.json").read_bytes())

    def test_name_keys_do_not_cross_feeds_or_other_active_channels(self):
        entities = pe.build_entities(self.make_root())
        names = {entity["id"]: entity["name"] for entity in entities.values()}
        self.assertEqual("Canal Uno", names["Own.A"])
        self.assertEqual("HBO", names["HBO.cl"])
        self.assertTrue(any(entity["trash_tvvoo"] for entity in entities.values()))


if __name__ == "__main__":
    unittest.main()
