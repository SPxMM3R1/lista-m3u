"""Runner horario de TVN3 por Zapping y flujo EPG dirigido solo para 1437 (2026-12-31).

TVN3 solo recibe el ``nowplaying`` de Zapping (~2–5 h) desde GitHub: la página completa
rebota por país y Claro Chile no entrega parrilla. El workflow nuevo corre cada hora,
ejecuta el modo EPG dirigido con ``--channel-ids 1437`` y publica únicamente el cambio
de TVN3 en el release ``datos`` sin reconstruir la EPG completa.
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import change_plan  # noqa: E402
import targeted_update  # noqa: E402
import update_m3u  # noqa: E402

TVN3 = targeted_update.TVN3_CHANNEL_ID
WORKFLOW = ROOT / ".github" / "workflows" / "tvn3-zapping.yml"

BASE_ROOT_ATTRIBUTES = {
    "generator-info-name": "lista-m3u updater",
    "source-info-name": "EPGShare01, FreeEPG, Zapping, TecnoCentro, fuentes oficiales",
    "data-description-policy": "verified-source-only",
    "data-description-programmes": "999",
    "data-description-channels": "77",
    "data-next-refresh-at": "2026-12-31T06:44:54+00:00",
    "data-main-continuity-hours": "18",
    "data-continuity-policy": "real-sources-only-except-rewind",
    "data-epg-scope": "m3u.m3u",
    "data-generated-at": "2026-12-31T03:45:52+00:00",
}


def _xmltv(moment: datetime) -> str:
    return update_m3u.xmltv_format_chile(moment)


def _document(
    channels: dict[str, list[tuple[datetime, datetime, str, str | None]]],
    *,
    attrs: dict[str, str] | None = None,
    channel_attrs: dict[str, dict[str, str]] | None = None,
) -> bytes:
    root = ET.Element("tv", dict(attrs or {}))
    for channel_id, items in channels.items():
        channel = ET.SubElement(root, "channel", {"id": channel_id})
        channel.attrib.update((channel_attrs or {}).get(channel_id, {}))
        ET.SubElement(channel, "display-name").text = (
            "TVN3" if channel_id == TVN3 else channel_id
        )
        for start, stop, title, description in items:
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": _xmltv(start),
                    "stop": _xmltv(stop),
                    "channel": channel_id,
                },
            )
            ET.SubElement(programme, "title").text = title
            if description:
                ET.SubElement(programme, "desc").text = description
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def _canonical(element: ET.Element) -> bytes:
    clone = ET.fromstring(ET.tostring(element))
    for node in clone.iter():
        node.text = (node.text or "").strip() or None
        node.tail = (node.tail or "").strip() or None
    return ET.tostring(clone)


def _channel_payload(root: ET.Element, channel_id: str) -> tuple[list[bytes], list[bytes]]:
    channels = [
        _canonical(element)
        for element in root.findall("channel")
        if element.get("id") == channel_id
    ]
    programmes = [
        _canonical(element)
        for element in root.findall("programme")
        if element.get("channel") == channel_id
    ]
    return channels, programmes


def _epoch(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Tvn3WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = WORKFLOW.read_text(encoding="utf-8")
        cls.lines = cls.text.splitlines()
        cls.code = "\n".join(
            line for line in cls.lines if not line.lstrip().startswith("#")
        )

    def test_schedule_runs_every_hour_and_allows_manual_dispatch(self) -> None:
        crons = re.findall(
            r'^\s*-\s*cron:\s*["\']([^"\']+)["\']\s*$', self.text, re.MULTILINE
        )
        self.assertEqual(1, len(crons))
        minute, hour, day, month, weekday = crons[0].split()
        self.assertRegex(minute, r"^\d+$")
        self.assertTrue(0 <= int(minute) <= 59)
        # Cualquier hora, todos los días: una corrida por hora.
        self.assertEqual("*", hour)
        self.assertEqual("*", day)
        self.assertEqual("*", month)
        self.assertEqual("*", weekday)
        self.assertRegex(self.text, r"(?m)^on:\s*$")
        self.assertRegex(self.text, r"(?m)^  schedule:\s*$")
        self.assertRegex(self.text, r"(?m)^  workflow_dispatch:\s*$")
        self.assertNotRegex(self.text, r"(?m)^  (push|pull_request):")

    def test_workflow_run_triggers_are_a_backup_for_the_unreliable_cron(self) -> None:
        block = re.search(r"(?ms)^  workflow_run:\n(.*?)(?=^\S|\Z)", self.text)
        self.assertIsNotNone(block, "falta el respaldo workflow_run del cron")
        body = block.group(1)
        names = re.findall(r"(?m)^      - (.+)$", body.split("    types:")[0])
        self.assertGreaterEqual(len(names), 5)
        self.assertIn("Actualizar EPG", names)
        self.assertIn("Actualizar canales M3U", names)
        self.assertIn("Catalogo liviano de la app", names)
        self.assertRegex(body, r"(?m)^    types:\n      - completed$")
        self.assertRegex(body, r"(?m)^    branches:\n      - main$")
        # Cada nombre debe existir y ninguno de esos flujos puede escuchar a TVN3: sin bucles.
        by_name: dict[str, tuple[Path, str]] = {}
        for path in (ROOT / ".github" / "workflows").glob("*.yml"):
            text = path.read_text(encoding="utf-8")
            match = re.search(r"(?m)^name:\s*(.+?)\s*$", text)
            if match:
                by_name[match.group(1)] = (path, text)
        for name in names:
            self.assertIn(name, by_name, f"workflow_run a un flujo inexistente: {name}")
            path, text = by_name[name]
            self.assertNotIn(
                "EPG TVN3 por Zapping", text, f"{path.name} no debe escuchar a TVN3"
            )
        self.assertIn(
            "if: github.event_name != 'workflow_run' || "
            "github.event.workflow_run.conclusion == 'success'",
            self.text,
        )

    def test_workflow_is_only_for_tvn3_in_targeted_epg_mode(self) -> None:
        commands = [
            line.strip()
            for line in self.code.splitlines()
            if "targeted_update.py" in line
        ]
        self.assertEqual(1, len(commands))
        command = commands[0]
        self.assertRegex(command, r"^run:\s*python targeted_update\.py\b")
        self.assertRegex(command, r"--mode\s+epg\b")
        match = re.search(r"--channel-ids\s+(\S+)", command)
        self.assertIsNotNone(match)
        self.assertEqual([TVN3], match.group(1).split())

    def test_workflow_never_invokes_the_full_epg_or_channel_maintenance(self) -> None:
        for forbidden in (
            "--refresh-epg-only",
            "--build-epg-fragments",
            "--assemble-epg",
            "epg_dispatch.py",
            "run_epg_6h.py",
            "update-epg.yml",
            "update-channels.yml",
            "targeted-changes.yml",
            "gh workflow run",
            "--fetch-epg-part",
            "--force",
            "--all",
        ):
            self.assertNotIn(forbidden, self.code, forbidden)
        update_commands = [
            line.strip()
            for line in self.code.splitlines()
            if "update_m3u.py" in line
        ]
        self.assertEqual(1, len(update_commands))
        self.assertIn("--verify-epg-published", update_commands[0])

    def test_workflow_keeps_the_repository_safety_pattern(self) -> None:
        checkout = self.lines.index("      - name: Descargar repositorio")
        self.assertEqual(
            "        uses: actions/checkout@v4", self.lines[checkout + 1]
        )
        self.assertEqual("        with:", self.lines[checkout + 2])
        self.assertEqual("          ref: main", self.lines[checkout + 3])
        self.assertRegex(
            self.code,
            r"(?m)^permissions:\n  contents: write$",
        )
        self.assertRegex(
            self.code,
            r"(?ms)^concurrency:\n(?:  #.*\n)?  group: m3u-publisher\n"
            r"  cancel-in-progress: false$",
        )
        self.assertIn("actions/setup-python@v5", self.code)
        self.assertRegex(self.code, r'python-version:\s*"3\.12"')
        self.assertRegex(
            self.code,
            r"python -m pip install --disable-pip-version-check --no-input tzdata",
        )
        self.assertGreaterEqual(self.code.count("GH_TOKEN: ${{ github.token }}"), 2)

    def test_workflow_only_publishes_changed_release_assets_and_verifies_them(self) -> None:
        self.assertIn("datos_release.py pull", self.code)
        self.assertIn(
            "datos_release.py push epg.xml epg-estado.tar.gz", self.code
        )
        self.assertNotIn("push-changed", self.code)
        self.assertIn("publish_epg.keep_published_guide_if_prune_only()", self.code)
        self.assertNotIn("publish_epg.py", self.code)
        self.assertIn("--verify-epg-published", self.code)
        self.assertIn("/releases/download/$DATOS_RELEASE/epg.xml", self.code)
        order = [
            self.code.index("datos_release.py pull"),
            self.code.index("targeted_update.py --mode epg --channel-ids 1437"),
            self.code.index("datos_release.py push epg.xml epg-estado.tar.gz"),
            self.code.index("--verify-epg-published"),
        ]
        self.assertEqual(sorted(order), order)

    def test_workflow_yaml_shape_is_basic_well_formed(self) -> None:
        self.assertNotIn("\t", self.text)
        top_level = [
            line for line in self.lines if line and not line.startswith((" ", "#"))
        ]
        for key in (
            "name:",
            "on:",
            "env:",
            "permissions:",
            "concurrency:",
            "jobs:",
        ):
            self.assertTrue(
                any(line.startswith(key) for line in top_level), key
            )
        self.assertEqual(1, top_level.count("jobs:"))
        self.assertIn("  tvn3:", self.lines)
        self.assertIn("    runs-on: ubuntu-latest", self.lines)
        for number, line in enumerate(self.lines, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip(" "))
            self.assertEqual(0, indent % 2, f"linea {number}: sangria impar")
        steps = [line for line in self.lines if re.match(r"^      - (name|uses):", line)]
        self.assertGreaterEqual(len(steps), 8)
        self.assertTrue(any(re.match(r"^      - name: ", line) for line in steps))


class Tvn3TargetedEpgTest(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc).replace(microsecond=0)

    def _existing_guide(self, *, tvn3_end_hours: float = 3.0) -> bytes:
        now = self.now
        return _document(
            {
                TVN3: [
                    (now - timedelta(hours=2), now - timedelta(hours=1), "Viejo Pasado", None),
                    (now - timedelta(hours=1), now + timedelta(hours=1), "Viejo Uno", None),
                    (
                        now + timedelta(hours=1),
                        now + timedelta(hours=tvn3_end_hours),
                        "Viejo Dos",
                        None,
                    ),
                ],
                "otro": [
                    (now - timedelta(hours=1), now + timedelta(hours=24), "Ajeno", None)
                ],
            },
            attrs=BASE_ROOT_ATTRIBUTES,
            channel_attrs={
                TVN3: {
                    "data-guide": "parrilla real parcial",
                    "data-guide-source": "zapping-guia-publica",
                },
                "otro": {
                    "data-guide": "parrilla real",
                    "data-guide-source": "epgshare",
                },
            },
        )

    @contextlib.contextmanager
    def _epg_patches(self, fake_fetch):
        with patch.object(update_m3u, "apply_epg_overrides", return_value={}), \
                patch.object(update_m3u, "refresh_epg_failover_state", return_value={}), \
                patch.object(
                    update_m3u,
                    "apply_epg_manual_overrides",
                    side_effect=lambda data, **_: data,
                ), \
                patch.object(
                    update_m3u, "add_app_epg_aliases", side_effect=lambda data: data
                ), \
                patch.object(update_m3u, "fetch_epg_part", side_effect=fake_fetch):
            yield

    def _run_fast_flow(self, root: Path, fake_fetch, *, before_plan_hook=None):
        epg_path = root / "epg.xml"
        epg2_path = root / "epg-2.xml"
        (root / "epg" / "canales").mkdir(parents=True, exist_ok=True)
        (root / "channel-catalog.m3u").write_text(
            '#EXTM3U\n#EXTINF:-1 tvg-id="1437" group-title="Nacionales",TVN3\n'
            "https://example.test/tvn3.m3u8\n",
            encoding="utf-8",
        )
        plan = change_plan.ChangePlan(
            change_plan.ChangeKind.EPG,
            channel_ids=(TVN3,),
            changed_files=("epg-overrides.json",),
        )
        with patch.object(targeted_update, "PROJECT_ROOT", root), \
                patch.object(targeted_update, "EPG_PATH", epg_path), \
                patch.object(update_m3u, "EPG_PATH", epg_path), \
                patch.object(update_m3u, "EPG2_PATH", epg2_path), \
                patch.object(
                    update_m3u, "EPG_FRAGMENTS_DIR", root / "epg" / "canales"
                ), \
                patch.object(update_m3u, "epg_list2_ids", return_value=set()), \
                patch.object(
                    targeted_update,
                    "_epg_target_scope",
                    return_value=({TVN3}, set()),
                ), \
                patch.object(
                    update_m3u,
                    "refresh_epg",
                    side_effect=AssertionError("no debe correr la EPG completa"),
                ), \
                patch.object(
                    update_m3u,
                    "assemble_epg_from_fragments",
                    side_effect=AssertionError("no debe unir toda la EPG"),
                ), \
                self._epg_patches(fake_fetch):
            if before_plan_hook is not None:
                before_plan_hook()
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = targeted_update.execute(plan, {}, {})
        return code, epg_path, epg2_path

    def test_refresh_epg_targets_tvn3_downloads_only_its_parts_and_builds_only_tvn3(self):
        now = self.now
        existing = self._existing_guide()
        zapping = _document(
            {
                TVN3: [
                    (now - timedelta(minutes=30), now + timedelta(hours=1), "Zapping Uno", None),
                    (now + timedelta(hours=1), now + timedelta(hours=2), "Zapping Dos", None),
                ]
            }
        )
        claro = _document(
            {
                "sinopsis:1437": [
                    (
                        now + timedelta(hours=2),
                        now + timedelta(hours=4),
                        "Claro Tres",
                        "Sinopsis real",
                    )
                ]
            }
        )
        calls: list[str] = []
        seen: list[tuple[list[str], set[str]]] = []

        def fake_fetch(name, channels, expected_ids, now_arg):
            calls.append(name)
            seen.append(([channel.tvg_id for channel in channels], set(expected_ids)))
            if name == update_m3u.ZAPPING_EPG_SOURCE:
                return update_m3u.EpgPart(documents={name: zapping})
            if name == update_m3u.CLARO_SYNOPSIS_PART:
                return update_m3u.EpgPart(documents={name: claro})
            raise AssertionError(f"parte no esperada: {name}")

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "epg.xml"
            output.write_bytes(existing)
            with self._epg_patches(fake_fetch):
                status = update_m3u.refresh_epg_targets(
                    [
                        update_m3u.Channel(
                            name="TVN3",
                            tvg_id=TVN3,
                            group="Nacionales",
                            url="https://example.test/tvn3.m3u8",
                            url_line=1,
                        )
                    ],
                    output_path=output,
                    main_target_ids={TVN3},
                    optional_target_ids=set(),
                )
            result = ET.fromstring(output.read_bytes())

        self.assertEqual(
            [update_m3u.ZAPPING_EPG_SOURCE, update_m3u.CLARO_SYNOPSIS_PART], calls
        )
        self.assertEqual([([TVN3], {TVN3}), ([TVN3], {TVN3})], seen)
        self.assertEqual([TVN3], [channel.get("id") for channel in result.findall("channel")])
        titles = [item.findtext("title") for item in result.findall("programme")]
        self.assertIn("Zapping Uno", titles)
        self.assertIn("Zapping Dos", titles)
        self.assertIn("Claro Tres", titles)
        self.assertEqual(
            {TVN3}, {item.get("channel") for item in result.findall("programme")}
        )
        self.assertEqual(
            update_m3u.ZAPPING_EPG_SOURCE, status["guide_sources"][TVN3]
        )
        self.assertIn(update_m3u.ZAPPING_EPG_SOURCE, status["sources"])
        self.assertIn(update_m3u.CLARO_SYNOPSIS_PART, status["sources"])

    def test_fast_flow_updates_only_tvn3_and_preserves_every_other_channel(self):
        now = self.now
        existing = self._existing_guide(tvn3_end_hours=2.0)
        zapping = _document(
            {
                TVN3: [
                    (now - timedelta(minutes=30), now + timedelta(hours=1), "Zapping Uno", None),
                    (now + timedelta(hours=1), now + timedelta(hours=4), "Zapping Dos", None),
                ]
            }
        )
        calls: list[str] = []

        def fake_fetch(name, channels, expected_ids, now_arg):
            calls.append(name)
            if name == update_m3u.ZAPPING_EPG_SOURCE:
                return update_m3u.EpgPart(documents={name: zapping})
            if name == update_m3u.CLARO_SYNOPSIS_PART:
                return update_m3u.EpgPart(
                    errors={f"{name}:{TVN3}": "Claro Chile sin eventos"}
                )
            raise AssertionError(f"parte no esperada: {name}")

        before_root = ET.fromstring(existing)
        old_index_entry = {
            "id": TVN3,
            "file": "1437.xml",
            "name": "TVN3",
            "keys": ["m3u:1437"],
            "guideSource": "zapping-guia-publica",
            "manual": False,
            "lastStop": _epoch(now + timedelta(hours=2)),
        }
        other_index_entry = {
            "id": "otro",
            "file": "otro.xml",
            "name": "Otro",
            "keys": ["m3u:otro"],
            "guideSource": "epgshare",
            "manual": False,
            "lastStop": _epoch(now + timedelta(hours=24)),
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "epg").mkdir()
            (root / "epg.xml").write_bytes(existing)
            (root / "epg" / "indice.json").write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "generatedAt": "2026-12-31T03:46:00Z",
                        "channels": [old_index_entry, other_index_entry],
                    },
                    indent=1,
                )
                + "\n",
                encoding="utf-8",
            )
            code, epg_path, epg2_path = self._run_fast_flow(root, fake_fetch)
            after_bytes = epg_path.read_bytes()
            after_root = ET.fromstring(after_bytes)
            fragment = root / "epg" / "canales" / "1437.xml"
            self.assertTrue(fragment.is_file())
            fragment_root = ET.fromstring(fragment.read_bytes())
            index = json.loads(
                (root / "epg" / "indice.json").read_text(encoding="utf-8")
            )
            fragment_names = sorted(
                item.name for item in (root / "epg" / "canales").glob("*.xml")
            )
            new_tvn3_stop = max(
                item.get("stop", "")
                for item in after_root.findall("programme")
                if item.get("channel") == TVN3
            )
            self.assertTrue(epg2_path.is_file())

        self.assertEqual(0, code)
        self.assertEqual(
            [update_m3u.ZAPPING_EPG_SOURCE, update_m3u.CLARO_SYNOPSIS_PART], calls
        )
        self.assertEqual(
            {TVN3, "otro"}, {item.get("id") for item in after_root.findall("channel")}
        )
        # El canal ajeno y sus programas quedan intactos; TVN3 es el único que cambia.
        self.assertEqual(
            _channel_payload(before_root, "otro"),
            _channel_payload(after_root, "otro"),
        )
        titles = [
            item.findtext("title")
            for item in after_root.findall("programme")
            if item.get("channel") == TVN3
        ]
        self.assertIn("Zapping Uno", titles)
        self.assertIn("Zapping Dos", titles)
        channel = after_root.find(f"channel[@id='{TVN3}']")
        self.assertEqual("zapping-guia-publica", channel.get("data-guide-source"))
        # La raíz conserva los metadatos globales; solo se renueva la hora de generación.
        self.assertNotEqual(BASE_ROOT_ATTRIBUTES["data-generated-at"], after_root.get("data-generated-at"))
        self.assertEqual(
            BASE_ROOT_ATTRIBUTES["data-next-refresh-at"],
            after_root.get("data-next-refresh-at"),
        )
        self.assertEqual(
            BASE_ROOT_ATTRIBUTES["data-description-programmes"],
            after_root.get("data-description-programmes"),
        )
        self.assertEqual("m3u.m3u", after_root.get("data-epg-scope"))
        # El fragmento de TVN3 se actualiza; no se escribe ningún otro fragmento.
        self.assertEqual(
            [TVN3], [item.get("id") for item in fragment_root.findall("channel")]
        )
        self.assertEqual(["1437.xml"], fragment_names)
        # El índice del editor refleja solo el cambio de TVN3.
        updated_index = {entry["id"]: entry for entry in index["channels"]}
        self.assertEqual(
            {
                "id": TVN3,
                "file": "1437.xml",
                "name": "TVN3",
                "keys": ["m3u:1437"],
                "guideSource": "zapping-guia-publica",
                "manual": False,
                "lastStop": _epoch(now + timedelta(hours=4)),
            },
            updated_index[TVN3],
        )
        self.assertEqual(other_index_entry, updated_index["otro"])
        self.assertEqual(_xmltv(now + timedelta(hours=4)), new_tvn3_stop)
        self.assertNotEqual("2026-12-31T03:46:00Z", index["generatedAt"])
        self.assertRegex(index["generatedAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_fast_flow_does_not_republish_when_sources_fail_and_guide_is_preserved(self):
        now = self.now
        existing = self._existing_guide(tvn3_end_hours=3.0)

        def fake_fetch(name, channels, expected_ids, now_arg):
            return update_m3u.EpgPart(errors={f"{name}:{TVN3}": "HTTP 502"})

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "epg").mkdir()
            (root / "epg.xml").write_bytes(existing)
            index_before = json.dumps(
                {
                    "schema": 1,
                    "generatedAt": "2026-12-31T03:46:00Z",
                    "channels": [
                        {
                            "id": TVN3,
                            "file": "1437.xml",
                            "name": "TVN3",
                            "keys": ["m3u:1437"],
                            "guideSource": "zapping-guia-publica",
                            "manual": False,
                            "lastStop": _epoch(now + timedelta(hours=3)),
                        }
                    ],
                },
                indent=1,
            ) + "\n"
            (root / "epg" / "indice.json").write_text(index_before, encoding="utf-8")
            code, epg_path, _ = self._run_fast_flow(root, fake_fetch)
            after = epg_path.read_bytes()
            index_after = (root / "epg" / "indice.json").read_text(encoding="utf-8")
            fragments = list((root / "epg" / "canales").glob("*.xml"))

        self.assertEqual(0, code)
        self.assertEqual(existing, after)
        self.assertEqual(index_before, index_after)
        self.assertEqual([], fragments)

    def test_fast_flow_fails_when_sources_fail_and_remaining_guide_is_too_short(self):
        now = self.now
        existing = _document(
            {
                TVN3: [
                    (now - timedelta(hours=1), now + timedelta(minutes=30), "Casi vencida", None)
                ],
                "otro": [
                    (now - timedelta(hours=1), now + timedelta(hours=24), "Ajeno", None)
                ],
            },
            attrs=BASE_ROOT_ATTRIBUTES,
            channel_attrs={
                TVN3: {
                    "data-guide": "parrilla real parcial",
                    "data-guide-source": "zapping-guia-publica",
                },
                "otro": {
                    "data-guide": "parrilla real",
                    "data-guide-source": "epgshare",
                },
            },
        )

        def fake_fetch(name, channels, expected_ids, now_arg):
            return update_m3u.EpgPart(errors={f"{name}:{TVN3}": "HTTP 502"})

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "epg").mkdir()
            (root / "epg.xml").write_bytes(existing)
            with self.assertRaisesRegex(
                ValueError, r"programacion insuficiente para: 1437"
            ):
                self._run_fast_flow(root, fake_fetch)

    def test_tvn3_accepts_short_guide_but_other_main_channels_keep_twelve_hours(self):
        now = self.now
        short_tvn3 = _document(
            {TVN3: [(now - timedelta(hours=1), now + timedelta(hours=3), "TVN3", None)]}
        )
        targeted_update._validate_targeted_epg(short_tvn3, {TVN3}, {TVN3}, set())
        short_other = _document(
            {"otro": [(now - timedelta(hours=1), now + timedelta(hours=3), "Otro", None)]}
        )
        with self.assertRaisesRegex(ValueError, r"programacion insuficiente para: otro"):
            targeted_update._validate_targeted_epg(short_other, {"otro"}, {"otro"}, set())
        too_short = _document(
            {
                TVN3: [
                    (
                        now - timedelta(hours=1),
                        now + timedelta(minutes=30),
                        "TVN3",
                        None,
                    )
                ]
            }
        )
        with self.assertRaisesRegex(ValueError, r"programacion insuficiente para: 1437"):
            targeted_update._validate_targeted_epg(too_short, {TVN3}, {TVN3}, set())

    def test_merge_preserves_global_metadata_and_adds_only_new_attributes(self):
        now = self.now
        existing = _document(
            {
                TVN3: [(now, now + timedelta(hours=1), "Viejo", None)],
                "otro": [(now, now + timedelta(hours=1), "Ajeno", None)],
            },
            attrs=BASE_ROOT_ATTRIBUTES,
        )
        replacement = _document(
            {TVN3: [(now, now + timedelta(hours=2), "Nuevo", None)]},
            attrs={
                "data-generated-at": "2026-12-31T06:00:00+00:00",
                "data-description-programmes": "1",
                "data-next-refresh-at": "2026-12-31T09:00:00+00:00",
                "data-continuity-policy": "otra",
                "data-nuevo": "si",
            },
        )
        merged = ET.fromstring(
            targeted_update.merge_epg_xml(existing, replacement, {TVN3})
        )
        self.assertEqual("2026-12-31T06:00:00+00:00", merged.get("data-generated-at"))
        self.assertEqual("999", merged.get("data-description-programmes"))
        self.assertEqual(
            BASE_ROOT_ATTRIBUTES["data-next-refresh-at"],
            merged.get("data-next-refresh-at"),
        )
        self.assertEqual(
            BASE_ROOT_ATTRIBUTES["data-continuity-policy"],
            merged.get("data-continuity-policy"),
        )
        self.assertEqual("si", merged.get("data-nuevo"))


class Tvn3CliTest(unittest.TestCase):
    def test_manual_mode_epg_with_channel_1437_builds_a_targeted_plan(self):
        captured = {}

        def fake_execute(plan, before, after):
            captured["plan"] = plan
            captured["before"] = before
            captured["after"] = after
            return 0

        with patch.object(targeted_update, "execute", side_effect=fake_execute), \
                patch.object(
                    targeted_update,
                    "repository_plan",
                    side_effect=AssertionError("no debe clasificar un push"),
                ), \
                patch.object(
                    sys,
                    "argv",
                    ["targeted_update.py", "--mode", "epg", "--channel-ids", "1437"],
                ), \
                contextlib.redirect_stdout(io.StringIO()):
            code = targeted_update.main()
        plan = captured["plan"]
        self.assertEqual(0, code)
        self.assertIs(change_plan.ChangeKind.EPG, plan.kind)
        self.assertEqual((TVN3,), plan.channel_ids)
        self.assertEqual(("epg-overrides.json",), plan.changed_files)
        self.assertEqual({}, captured["before"])
        self.assertEqual({}, captured["after"])


if __name__ == "__main__":
    unittest.main()
