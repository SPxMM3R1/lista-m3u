import contextlib
import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

import update_m3u
import targeted_update
import change_plan

from targeted_update import (
    apply_playlist_text_updates,
    merge_epg_xml,
    reorder_playlist_lines,
)
import os

from catalog_approval import live_catalog  # noqa: E402


def xml(*programmes: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<tv data-generated-at="2026-09-18T12:00:00+00:00">'
        '<channel id="one"><display-name>One</display-name></channel>'
        '<channel id="two"><display-name>Two</display-name></channel>'
        + "".join(programmes)
        + "</tv>\n"
    ).encode()


class TargetedUpdateTest(unittest.TestCase):
    def test_repository_plan_skips_binary_web_assets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project_root = Path(directory)
            asset = project_root / "site" / "assets" / "fonts" / "font.ttf"
            asset.parent.mkdir(parents=True)
            asset.write_bytes(b"\x00\xff\xfe")
            diff_result = CompletedProcess(
                args=["git", "diff"],
                returncode=0,
                stdout="site/assets/fonts/font.ttf\n",
                stderr="",
            )
            show_result = CompletedProcess(
                args=["git", "show"],
                returncode=0,
                stdout=b"\x00\xff\xfe",
                stderr=b"",
            )
            with (
                patch.object(targeted_update, "PROJECT_ROOT", project_root),
                patch.object(
                    targeted_update.subprocess,
                    "run",
                    side_effect=[diff_result, show_result],
                ),
            ):
                plan, before, after = targeted_update.repository_plan("a" * 40)

        self.assertEqual(change_plan.ChangeKind.FULL, plan.kind)
        self.assertEqual(("site/assets/fonts/font.ttf",), plan.changed_files)
        self.assertEqual({}, before)
        self.assertEqual({}, after)

    @live_catalog
    def test_presentation_intent_is_persisted_for_the_scheduled_runner(self) -> None:
        before = {
            "channel-catalog.m3u": (
                '#EXTM3U\n'
                '#EXTINF:-1 tvg-id="one" group-title="News",One\n'
                'https://example.test/one.m3u8\n'
                '#EXTINF:-1 tvg-id="two" group-title="Sports",Two\n'
                'https://example.test/two.m3u8\n'
            )
        }
        after = {
            "channel-catalog.m3u": (
                '#EXTM3U\n'
                '#EXTINF:-1 tvg-id="two" group-title="Sports",Two\n'
                'https://example.test/two.m3u8\n'
                '#EXTINF:-1 tvg-id="one" group-title="News",One editado\n'
                'https://example.test/one.m3u8\n'
            )
        }
        plan = change_plan.ChangePlan(
            change_plan.ChangeKind.PRESENTATION,
            channel_ids=("one", "two"),
            changed_files=("channel-catalog.m3u",),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "presentation-overrides.json"
            with patch.object(targeted_update, "PRESENTATION_OVERRIDES_PATH", path):
                self.assertTrue(
                    targeted_update.persist_presentation_overrides(
                        plan, before, after
                    )
                )
            payload = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(
            ["two", "one"],
            payload["orders"]["channel-catalog.m3u"],
        )
        self.assertIn("One editado", payload["info_lines"]["one"])

    def test_stream_intent_is_persisted_for_the_scheduled_runner(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stream-overrides.json"
            with patch.object(targeted_update, "STREAM_OVERRIDES_PATH", path):
                self.assertTrue(
                    targeted_update.persist_stream_overrides(
                        {"one": "https://example.test/new.m3u8"}, {}
                    )
                )
            payload = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(
            "https://example.test/new.m3u8",
            payload["channels"]["one"]["url"],
        )

    def test_stream_intent_rejects_a_signed_playback_url(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stream-overrides.json"
            with patch.object(targeted_update, "STREAM_OVERRIDES_PATH", path):
                with self.assertRaises(change_plan.ChangePlanError):
                    targeted_update.persist_stream_overrides(
                        {"one": "https://cdn.example/live.m3u8?token=secret"},
                        {},
                    )

    def test_direct_epg_change_is_locked_for_future_full_refreshes(self) -> None:
        locked = (
            b'<?xml version="1.0" encoding="utf-8"?>\n'
            b'<tv><channel id="one"><display-name>One manual</display-name>'
            b'</channel><programme channel="one" start="20260918100000 +0000" '
            b'stop="20260918110000 +0000"><title>Manual</title></programme></tv>\n'
        )
        generated = (
            b'<?xml version="1.0" encoding="utf-8"?>\n'
            b'<tv><channel id="one"><display-name>One automatic</display-name>'
            b'</channel><programme channel="one" start="20260918100000 +0000" '
            b'stop="20260918110000 +0000"><title>Automatic</title></programme></tv>\n'
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "epg-manual-overrides.xml"
            path.write_bytes(locked)
            output = update_m3u.apply_epg_manual_overrides(generated, path)

        self.assertIn(b"Manual", output)
        self.assertNotIn(b"Automatic", output)

    def test_partial_epg_refresh_ignores_locks_for_other_channels(self) -> None:
        locked = (
            b'<tv><channel id="one" /><channel id="two" />'
            b'<programme channel="one" start="1" stop="2" />'
            b'<programme channel="two" start="1" stop="2" /></tv>'
        )
        generated = b'<tv><channel id="one" /><programme channel="one" /></tv>'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "epg-manual-overrides.xml"
            path.write_bytes(locked)
            output = update_m3u.apply_epg_manual_overrides(
                generated,
                path,
                allowed_ids={"one"},
            )

        self.assertIn(b'channel="one"', output)
        self.assertNotIn(b'channel="two"', output)

    def test_epg_override_is_validated_and_applied_without_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "epg-overrides.json"
            path.write_text(
                '{"channels": {"temporary": {"source": "sky-oficial", '
                '"source_id": "4091"}}}',
                encoding="utf-8",
            )
            previous = update_m3u.EPG_PROGRAMME_SOURCES.get("temporary")
            try:
                applied = update_m3u.apply_epg_overrides(path)
                self.assertEqual(("sky-oficial", "4091"), applied["temporary"])
            finally:
                if previous is None:
                    update_m3u.EPG_PROGRAMME_SOURCES.pop("temporary", None)
                else:
                    update_m3u.EPG_PROGRAMME_SOURCES["temporary"] = previous

    def test_targeted_epg_validation_uses_only_refreshed_channels(self) -> None:
        document = (
            b'<tv><channel id="active"/><channel id="inactive"/>'
            b'<programme channel="active" start="20261014000000 +0000" '
            b'stop="20261014130000 +0000"><title>Active</title></programme>'
            b'<programme channel="inactive" start="20261014000000 +0000" '
            b'stop="20261014130000 +0000"><title>Inactive</title></programme></tv>'
        )
        target_ids = {"active"}
        with patch.object(update_m3u, "epg_status_from_xml") as validate:
            targeted_update._validate_targeted_epg(
                document,
                target_ids,
                main_target_ids=target_ids,
                optional_target_ids=set(),
            )

        validated_document, expected_ids = validate.call_args.args
        validation_options = validate.call_args.kwargs
        self.assertEqual(target_ids, expected_ids)
        self.assertIn(b'id="active"', validated_document)
        self.assertNotIn(b'id="inactive"', validated_document)
        self.assertEqual(
            update_m3u.EPG_NON_MAIN_MINIMUM_FUTURE,
            validation_options["minimum_future"],
        )
        self.assertEqual(
            {"active": update_m3u.EPG_MAIN_MINIMUM_FUTURE},
            validation_options["minimum_future_by_channel"],
        )

    def test_targeted_epg_rejects_channels_outside_published_scope(self) -> None:
        active = update_m3u.Channel("Active", "", 0, tvg_id="active")
        managed = update_m3u.Channel("Managed", "", 0, tvg_id="managed")
        with (
            patch.object(update_m3u, "main_playlist_channels", return_value=[active]),
            patch.object(
                update_m3u,
                "epg_scope_channels",
                return_value=([active, managed], {"active", "managed"}),
            ),
        ):
            main_targets, optional_targets = targeted_update._epg_target_scope(
                {"active", "managed"}
            )
            self.assertEqual({"active"}, main_targets)
            self.assertEqual({"managed"}, optional_targets)
            with self.assertRaisesRegex(RuntimeError, "no se especificaron"):
                targeted_update._epg_target_scope(set())
            with self.assertRaisesRegex(RuntimeError, "fuera del alcance publicado"):
                targeted_update._epg_target_scope({"inactive"})

    def test_reorder_keeps_records_and_rebuilds_group_headers(self) -> None:
        lines = [
            "#EXTM3U",
            "# News",
            '#EXTINF:-1 tvg-id="one" group-title="News",One',
            "https://example.test/one.m3u8",
            "# Sports",
            '#EXTINF:-1 tvg-id="two" group-title="Sports",Two',
            "https://example.test/two.m3u8",
        ]

        reordered = reorder_playlist_lines(lines, ["two", "one"])

        self.assertLess(
            reordered.index('#EXTINF:-1 tvg-id="two" group-title="Sports",Two'),
            reordered.index('#EXTINF:-1 tvg-id="one" group-title="News",One'),
        )
        self.assertIn("# Sports", reordered)
        self.assertIn("# News", reordered)

    def test_reorder_of_empty_list_keeps_only_the_header(self) -> None:
        lines = ['#EXTM3U x-tvg-url="https://example.test/epg.xml"', "", "# Cine", "", "", "# Series", ""]

        self.assertEqual(
            ['#EXTM3U x-tvg-url="https://example.test/epg.xml"'],
            reorder_playlist_lines(lines, []),
        )

    def test_catalog_filter_reparses_line_offsets_after_presentation_reorder(self) -> None:
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one" group-title="News",One',
            "https://example.test/one.m3u8",
            '#EXTINF:-1 tvg-id="two" group-title="Sports",Two',
            "https://example.test/two.m3u8",
            '#EXTINF:-1 tvg-id="three" group-title="News",Three',
            "https://example.test/three.m3u8",
        ]
        stale_offsets = update_m3u.parse_channels(lines)
        self.assertEqual(["one", "two", "three"], [row.tvg_id for row in stale_offsets])
        update_m3u.apply_presentation_overrides(
            lines,
            "channel-catalog.m3u",
            {"orders": {"channel-catalog.m3u": ["three", "two", "one"]}},
        )

        filtered = targeted_update._filter_catalog_membership(lines, {"one", "three"})

        self.assertEqual(
            {"one", "three"},
            {row.tvg_id for row in update_m3u.parse_channels(filtered)},
        )

    def test_presentation_orders_use_layout_key_for_tvvoo_rows(self) -> None:
        # 2026-12-07: el cambio dirigido escribió «DAZNF1.es@TvVoo» en orders; el test de
        # deriva lo rechazó, se sacó a mano y el mantenimiento borró 5 canales de Lista 1.
        key = "spain|vavoo_DAZN%20F1%7Cgroup%3Aes"
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one" group-title="News",One',
            "https://example.test/one.m3u8",
            '#EXTINF:-1 tvg-id="DAZNF1.es@TvVoo" group-title="Deportes" x-resolver="tvvoo" '
            f'x-resolver-stable-id="{key}",DAZN F1',
            "tvvoo://channel/spain%7Cvavoo_DAZN%2520F1%257Cgroup%253Aes",
            '#EXTINF:-1 tvg-id="SkySportsF1.uk" x-resolver="highfly" '
            'x-resolver-stable-id="now-sky-sports-f1",Sky Sports F1',
            "vibem3u://resolver/highfly/now-sky-sports-f1",
        ]
        self.assertEqual(
            ["one", key, "SkySportsF1.uk"],
            targeted_update._presentation_order_ids(lines),
        )

    def test_scheduled_runner_reapplies_presentation_order_and_metadata(self) -> None:
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one" group-title="News",One',
            "https://example.test/one.m3u8",
            '#EXTINF:-1 tvg-id="two" group-title="Sports",Two',
            "https://example.test/two.m3u8",
        ]
        overrides = {
            "orders": {"channel-catalog.m3u": ["two", "one"]},
            "info_lines": {
                "one": '#EXTINF:-1 tvg-id="one" group-title="News",One editado'
            },
        }

        changed = update_m3u.apply_presentation_overrides(
            lines,
            "channel-catalog.m3u",
            overrides,
        )

        self.assertTrue(changed)
        self.assertLess(
            lines.index('#EXTINF:-1 tvg-id="two" group-title="Sports",Two'),
            lines.index('#EXTINF:-1 tvg-id="one" group-title="News",One editado'),
        )

    def test_presentation_logo_override_uses_repository_asset(self) -> None:
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one" tvg-logo="https://old.example/one.png",One',
            "https://example.test/one.m3u8",
        ]

        changed = update_m3u.apply_presentation_overrides(
            lines,
            "m3u.m3u",
            {"logos": {"one": "logos/13c.png"}},
        )

        self.assertTrue(changed)
        self.assertIn(
            f'tvg-logo="{update_m3u.LOCAL_LOGOS_PUBLIC_BASE}/13c.png"',
            lines[1],
        )
        self.assertNotIn("old.example", lines[1])

    def test_presentation_logo_override_can_use_historical_repository_asset(self) -> None:
        history_root = Path(__file__).resolve().parents[1] / "logos" / "history"
        supported_extensions = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
        historical_logo = next(
            path
            for path in sorted(history_root.iterdir())
            if path.suffix.casefold() in supported_extensions
        )
        logo_path = historical_logo.relative_to(history_root.parents[1]).as_posix()
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one" tvg-logo="https://old.example/one.png",One',
            "https://example.test/one.m3u8",
        ]

        changed = update_m3u.apply_presentation_overrides(
            lines,
            "m3u.m3u",
            {"logos": {"one": logo_path}},
        )

        self.assertTrue(changed)
        self.assertIn(f"{update_m3u.LOCAL_LOGOS_PUBLIC_BASE}/history/", lines[1])
        self.assertIn(historical_logo.name, lines[1])
        self.assertNotIn("old.example", lines[1])

    def test_presentation_name_override_changes_app_label_without_changing_identity(self) -> None:
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one" tvg-name="Nombre fuente",Nombre fuente',
            "https://example.test/one.m3u8",
        ]

        changed = update_m3u.apply_presentation_overrides(
            lines,
            "m3u.m3u",
            {"names": {"one": "Mi canal favorito"}},
        )

        self.assertTrue(changed)
        self.assertTrue(lines[1].endswith(",Mi canal favorito"))
        parsed = update_m3u.parse_channels(lines)
        self.assertEqual("one", parsed[0].tvg_id)
        self.assertEqual("Mi canal favorito", parsed[0].display_name)

    @patch.dict(
        update_m3u.TVVOO_STREAM_RESOLVER_IDS,
        {"Sky Sports F1": ("vavoo_SKY%20SPORTS%20F1%7Cgroup%3Auk",)},
    )
    @patch.dict(
        update_m3u.TVVOO_STREAM_RESOLVER_IDS_BY_TVG_ID,
        {"SkySportsF1.uk": ("vavoo_SKY%20SPORTS%20F1%7Cgroup%3Auk",)},
    )
    def test_name_override_keeps_catalog_name_of_name_keyed_tvvoo_channel(self) -> None:
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="SkySportsF1.uk" tvg-name="Sky Sports F1" '
            'x-resolver="tvvoo",Sky Sports F1',
            "https://example.test/f1.m3u8",
        ]

        changed = update_m3u.apply_presentation_overrides(
            lines,
            "channel-catalog.m3u",
            {"names": {"SkySportsF1.uk": "SKY SPORTS F1"}},
        )

        self.assertFalse(changed)
        channel = update_m3u.parse_channels(lines)[0]
        self.assertEqual("Sky Sports F1", channel.name)
        self.assertEqual("tvvoo", update_m3u.resolver_attributes_for(channel)["x-resolver"])

    @patch.dict(
        update_m3u.TVVOO_STREAM_RESOLVER_IDS,
        {"ESPN 3": ("vavoo_ESPN%203%7Cgroup%3Aar",)},
    )
    def test_direct_channel_display_name_does_not_inherit_tvvoo_identity(self) -> None:
        tvg_id = "PublicDirect.3d519bc9027bf3427d250d7c"
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="PublicDirect.3d519bc9027bf3427d250d7c" '
            'group-title="Deportes",ESPN 3 [IP source]',
            "https://direct.example/espn3.m3u8",
        ]
        stale_info_line = (
            '#EXTINF:-1 tvg-id="PublicDirect.3d519bc9027bf3427d250d7c" '
            'group-title="Deportes" x-resolver="tvvoo" '
            'x-resolver-ids="vavoo_ESPN%203%7Cgroup%3Aar",ESPN 3'
        )
        overrides = {
            "info_lines": {tvg_id: stale_info_line},
            "names": {tvg_id: "ESPN 3"},
        }

        update_m3u.apply_presentation_overrides(lines, "channel-catalog.m3u", overrides)
        update_m3u.apply_presentation_overrides(lines, "channel-catalog.m3u", overrides)

        channel = update_m3u.parse_channels(lines)[0]
        self.assertEqual("ESPN 3", channel.name)
        self.assertEqual({}, update_m3u.resolver_attributes_for(channel))
        self.assertNotIn('x-resolver="tvvoo"', lines[1])

    def test_provider_name_override_maps_only_after_identity_match(self) -> None:
        from types import SimpleNamespace

        reconciliation = SimpleNamespace(matched=(SimpleNamespace(
            row=SimpleNamespace(catalog_key="spain|vavoo_ESPN%201%7Cgroup%3Aes"),
            catalog_id="ESPN1.es@TvVoo",
        ),))
        result = update_m3u.apply_provider_name_overrides(
            {"names": {"spain|vavoo_ESPN%201%7Cgroup%3Aes": "ESPN Deportes"}},
            reconciliation,
        )

        self.assertEqual("ESPN Deportes", result["names"]["ESPN1.es@TvVoo"])
        self.assertEqual(
            "ESPN Deportes",
            result["names"]["spain|vavoo_ESPN%201%7Cgroup%3Aes"],
        )

    def test_presentation_name_loader_rejects_newlines_and_urls(self) -> None:
        for label in ("Canal\ninyectado", "https://example.test/live.m3u8"):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "presentation-overrides.json"
                path.write_text(json.dumps({"schema": 1, "names": {"one": label}}), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "nombre visible invalido"):
                    update_m3u.load_presentation_overrides(path)

    def test_presentation_logo_override_ignores_paths_outside_logo_directory(self) -> None:
        lines = ["#EXTM3U", '#EXTINF:-1 tvg-id="one",One', "stream"]
        original = lines[1]

        with contextlib.redirect_stderr(io.StringIO()):
            changed = update_m3u.apply_presentation_overrides(
                lines,
                "m3u.m3u",
                {"logos": {"one": "logos/../../outside.png"}},
            )

        self.assertFalse(changed)
        self.assertEqual(original, lines[1])

    def test_stream_update_changes_only_requested_record(self) -> None:
        playlist = """#EXTM3U
#EXTINF:-1 tvg-id="one",One
https://example.test/one.m3u8
#EXTINF:-1 tvg-id="two",Two
https://example.test/two.m3u8
"""

        updated = apply_playlist_text_updates(
            {"channel-catalog.m3u": playlist},
            {"two": "https://example.test/two-new.m3u8"},
            {},
        )["channel-catalog.m3u"]

        self.assertIn("https://example.test/one.m3u8", updated)
        self.assertIn("https://example.test/two-new.m3u8", updated)
        self.assertNotIn("https://example.test/two.m3u8", updated)

    def test_scheduled_runner_applies_a_stream_lock(self) -> None:
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one",One',
            "https://example.test/one-old.m3u8",
        ]

        applied = update_m3u.apply_stream_overrides(
            lines,
            {"one": "https://example.test/one-fixed.m3u8"},
        )

        self.assertEqual({"one"}, applied)
        self.assertEqual("https://example.test/one-fixed.m3u8", lines[-1])

    def test_repair_does_not_replace_a_stream_lock(self) -> None:
        channel = update_m3u.Channel(
            name="Canal fijado",
            url="https://example.test/fixed.m3u8",
            url_line=1,
            tvg_id="fixed",
        )
        lines = ["#EXTM3U", channel.url]
        result = update_m3u.CheckResult(channel.name, channel.url, False, "down")

        with patch.object(update_m3u, "discover_official_candidates") as discover:
            repaired = update_m3u.repair_failed_channels(
                lines,
                [channel],
                [result],
                allow_ci_geo_block=False,
                protected_channel_ids={"fixed"},
            )

        self.assertEqual([], repaired)
        self.assertEqual(channel.url, lines[1])
        discover.assert_not_called()

    def test_merge_replaces_only_requested_channel(self) -> None:
        existing = xml(
            '<programme channel="one" start="20260918100000 +0000" stop="20260918110000 +0000"><title>Old one</title></programme>',
            '<programme channel="two" start="20260918100000 +0000" stop="20260918110000 +0000"><title>Keep two</title></programme>',
        )
        replacement = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<tv data-generated-at="2026-09-18T13:00:00+00:00">'
            '<channel id="one"><display-name>One fresh</display-name></channel>'
            '<programme channel="one" start="20260918100000 +0000" stop="20260918110000 +0000"><title>New one</title></programme>'
            '</tv>\n'
        ).encode()

        merged = merge_epg_xml(existing, replacement, {"one"})
        text = merged.decode()

        self.assertIn("One fresh", text)
        self.assertIn("New one", text)
        self.assertIn("Keep two", text)
        self.assertNotIn("Old one", text)
        self.assertIn('data-generated-at="2026-09-18T13:00:00+00:00"', text)

    def test_merge_fails_when_target_has_no_replacement_channel(self) -> None:
        existing = xml(
            '<programme channel="one" start="20260918100000 +0000" stop="20260918110000 +0000"><title>Old one</title></programme>'
        )
        replacement = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<tv><channel id="two"><display-name>Two</display-name></channel>'
            '<programme channel="two" start="20260918100000 +0000" stop="20260918110000 +0000"><title>Two</title></programme>'
            '</tv>\n'
        ).encode()

        with self.assertRaises(ValueError):
            merge_epg_xml(existing, replacement, {"one"})


if __name__ == "__main__":
    unittest.main()


class Lista2NewBlockTest(unittest.TestCase):
    def test_write_playlists_keeps_lista2_new_block(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            external = root / "m3u-externa.m3u"
            external.write_text("#EXTM3U\n", encoding="utf-8")
            block = root / "nuevas.m3u"
            block.write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="Nuevo.1" tvg-logo="x" '
                'x-vibem3u-block="nuevas",Nueva\nhttp://example.invalid/1.m3u8\n',
                encoding="utf-8",
            )
            lines = [
                "#EXTM3U",
                '#EXTINF:-1 tvg-id="A" group-title="Cine",A',
                "http://example.invalid/a.m3u8",
            ]
            original = update_m3u.with_lista2_new_block
            with patch.object(
                update_m3u,
                "with_lista2_new_block",
                side_effect=lambda value: original(value, block),
            ), patch.object(update_m3u, "sync_short_playlist_aliases"):
                targeted_update._write_playlists({external: lines})
            text = external.read_text(encoding="utf-8")
            self.assertIn('tvg-id="A"', text)
            self.assertEqual(text.count('x-vibem3u-block="nuevas"'), 1)

    def test_stream_override_updates_lista2_new_block_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            block = Path(directory) / "nuevas.m3u"
            block.write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="Nuevo.1" x-vibem3u-block="nuevas",Nueva\n'
                "http://example.invalid/vieja.m3u8\n",
                encoding="utf-8",
            )
            applied = update_m3u.apply_stream_overrides_to_lista2_new_block(
                {"Nuevo.1": "http://example.invalid/nueva.m3u8"}, path=block
            )
            self.assertEqual({"Nuevo.1"}, applied)
            self.assertIn("http://example.invalid/nueva.m3u8", block.read_text(encoding="utf-8"))
            self.assertNotIn("http://example.invalid/vieja.m3u8", block.read_text(encoding="utf-8"))

    def test_write_playlists_uses_updated_lista2_new_block_before_external(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            block = root / "nuevas.m3u"
            block.write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="Nuevo.1" x-vibem3u-block="nuevas",Nueva\n'
                "http://example.invalid/vieja.m3u8\n",
                encoding="utf-8",
            )
            external = root / "m3u-externa.m3u"
            external.write_text("#EXTM3U\n", encoding="utf-8")
            updated = {
                block: [
                    "#EXTM3U",
                    '#EXTINF:-1 tvg-id="Nuevo.1" x-vibem3u-block="nuevas",Nueva',
                    "http://example.invalid/nueva.m3u8",
                ],
                external: ["#EXTM3U"],
            }
            with patch.object(update_m3u, "LISTA2_NEW_BLOCK_PATH", block), patch.object(
                update_m3u, "sync_short_playlist_aliases"
            ):
                targeted_update._write_playlists(updated)
            text = external.read_text(encoding="utf-8")
            self.assertIn("http://example.invalid/nueva.m3u8", text)
            self.assertNotIn("http://example.invalid/vieja.m3u8", text)

class TargetedEpgRefreshTest(unittest.TestCase):
    TARGET = update_m3u.Channel(
        name="One",
        tvg_id="one",
        group="Cine",
        url="http://example.test/one.m3u8",
        url_line=1,
    )

    def _times(self):
        now = datetime.now(timezone.utc)
        return now - timedelta(hours=1), now + timedelta(hours=30)

    def _guides(self, start, stop, *, source_title: str):
        source = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<tv><channel id="One.co"><display-name>One</display-name></channel>'
            f'<programme channel="One.co" start="{update_m3u.xmltv_format_chile(start)}" '
            f'stop="{update_m3u.xmltv_format_chile(stop)}"><title>{source_title}</title></programme>'
            '</tv>'
        ).encode("utf-8")
        existing = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<tv data-generated-at="2026-12-30T23:00:00+00:00">'
            '<channel id="one"><display-name>One</display-name></channel>'
            '<channel id="two"><display-name>Two</display-name></channel>'
            f'<programme channel="one" start="{update_m3u.xmltv_format_chile(start)}" '
            f'stop="{update_m3u.xmltv_format_chile(stop)}"><title>Programa viejo</title></programme>'
            f'<programme channel="two" start="{update_m3u.xmltv_format_chile(start)}" '
            f'stop="{update_m3u.xmltv_format_chile(stop)}"><title>Ajeno</title></programme>'
            '</tv>'
        ).encode("utf-8")
        return source, existing

    def test_refresh_targets_fetches_only_needed_parts_and_builds_only_targets(self):
        start, stop = self._times()
        source, existing = self._guides(start, stop, source_title="Programa nuevo")
        calls = []

        def fake_fetch(name, channels, expected_ids, now):
            calls.append(name)
            if name == update_m3u.EPGSHARE_PART:
                return update_m3u.EpgPart(documents={"co1": source})
            if name in {update_m3u.ZAPPING_EPG_SOURCE, update_m3u.CLARO_SYNOPSIS_PART}:
                return update_m3u.EpgPart()
            raise AssertionError(f"parte no esperada: {name}")

        chain = [("co1", "One.co"), (update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, "one")]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "epg.xml"
            output.write_bytes(existing)
            with patch.object(update_m3u, "apply_epg_overrides", return_value={}), \
                    patch.object(update_m3u, "epg_source_chain", return_value=chain), \
                    patch.object(update_m3u, "refresh_epg_failover_state", return_value={}), \
                    patch.object(update_m3u, "apply_epg_manual_overrides",
                                 side_effect=lambda data, **_: data), \
                    patch.object(update_m3u, "add_app_epg_aliases",
                                 side_effect=lambda data: data), \
                    patch.object(update_m3u, "fetch_epg_part", side_effect=fake_fetch):
                status = update_m3u.refresh_epg_targets(
                    [self.TARGET],
                    output_path=output,
                    main_target_ids={"one"},
                    optional_target_ids=set(),
                )
            result = ET.fromstring(output.read_bytes())
        self.assertEqual(
            {update_m3u.EPGSHARE_PART, update_m3u.ZAPPING_EPG_SOURCE,
             update_m3u.CLARO_SYNOPSIS_PART},
            set(calls),
        )
        self.assertEqual(3, len(calls))
        self.assertEqual(["one"], [item.get("id") for item in result.findall("channel")])
        self.assertEqual(
            ["Programa Nuevo"],
            [item.findtext("title") for item in result.findall("programme")],
        )
        self.assertTrue(status["updated"])

    def test_refresh_targets_preserves_existing_guide_when_epgshare_fails(self):
        start, stop = self._times()
        _, existing = self._guides(start, stop, source_title="Programa nuevo")

        def fake_fetch(name, channels, expected_ids, now):
            if name == update_m3u.EPGSHARE_PART:
                return update_m3u.EpgPart(errors={"co1": "HTTP 500"})
            return update_m3u.EpgPart()

        chain = [("co1", "One.co"), (update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE, "one")]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "epg.xml"
            output.write_bytes(existing)
            with patch.object(update_m3u, "apply_epg_overrides", return_value={}), \
                    patch.object(update_m3u, "epg_source_chain", return_value=chain), \
                    patch.object(update_m3u, "refresh_epg_failover_state", return_value={}), \
                    patch.object(update_m3u, "fetch_epg_part", side_effect=fake_fetch):
                status = update_m3u.refresh_epg_targets(
                    [self.TARGET],
                    output_path=output,
                    main_target_ids={"one"},
                    optional_target_ids=set(),
                )
            result = ET.fromstring(output.read_bytes())
        self.assertTrue(status.get("preserved"))
        self.assertEqual(["one"], [item.get("id") for item in result.findall("channel")])
        self.assertEqual(
            ["Programa viejo"],
            [item.findtext("title") for item in result.findall("programme")],
        )

    def test_apply_epg_uses_targeted_refresh(self):
        plan = change_plan.ChangePlan(
            change_plan.ChangeKind.EPG,
            channel_ids=("one",),
            changed_files=("epg-overrides.json",),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "channel-catalog.m3u").write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="one" group-title="Cine",One\n'
                "https://example.test/one.m3u8\n",
                encoding="utf-8",
            )
            epg_path = root / "epg.xml"
            epg_path.write_bytes(xml())
            calls = {}

            def fake_targeted(channels, *, output_path, main_target_ids=None,
                              optional_target_ids=None):
                calls["ids"] = [channel.tvg_id for channel in channels]
                calls["main"] = main_target_ids
                calls["optional"] = optional_target_ids
                Path(output_path).write_bytes(xml(
                    '<programme channel="one" start="20261014000000 +0000" '
                    'stop="20261014130000 +0000"><title>Nuevo</title></programme>'
                ))
                return {"updated": True}

            with patch.object(targeted_update, "PROJECT_ROOT", root), \
                    patch.object(targeted_update, "EPG_PATH", epg_path), \
                    patch.object(targeted_update, "_epg_target_scope",
                                 return_value=({"one"}, set())), \
                    patch.object(targeted_update, "_validate_targeted_epg"), \
                    patch.object(update_m3u, "read_combined_epg", return_value=xml()), \
                    patch.object(update_m3u, "write_split_epg") as write_split, \
                    patch.object(update_m3u.epg_fragments, "split_epg", return_value={}), \
                    patch.object(update_m3u, "refresh_epg_targets",
                                 side_effect=fake_targeted):
                targeted_update.apply_epg(plan, {})
        self.assertEqual(["one"], calls["ids"])
        self.assertEqual({"one"}, calls["main"])
        self.assertEqual(set(), calls["optional"])
        self.assertTrue(write_split.called)

    def test_apply_epg_validates_existing_guide_when_refresh_is_preserved(self):
        plan = change_plan.ChangePlan(
            change_plan.ChangeKind.EPG,
            channel_ids=("one",),
            changed_files=("epg-overrides.json",),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "channel-catalog.m3u").write_text(
                '#EXTM3U\n#EXTINF:-1 tvg-id="one" group-title="Cine",One\n'
                "https://example.test/one.m3u8\n",
                encoding="utf-8",
            )
            epg_path = root / "epg.xml"
            epg_path.write_bytes(xml())
            with patch.object(targeted_update, "PROJECT_ROOT", root), \
                    patch.object(targeted_update, "EPG_PATH", epg_path), \
                    patch.object(targeted_update, "_epg_target_scope",
                                 return_value=({"one"}, set())), \
                    patch.object(targeted_update, "_validate_targeted_epg") as validate, \
                    patch.object(update_m3u, "read_combined_epg", return_value=xml()), \
                    patch.object(update_m3u, "write_split_epg") as write_split, \
                    patch.object(update_m3u, "refresh_epg_targets",
                                 return_value={"updated": False, "preserved": True}):
                targeted_update.apply_epg(plan, {})
        validate.assert_called_once_with(xml(), {"one"}, {"one"}, set())
        self.assertFalse(write_split.called)
