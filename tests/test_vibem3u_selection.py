import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import update_m3u
import vibem3u_selection


class VibeM3USelectionTest(unittest.TestCase):
    def write_manifest(self, payload: dict) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "vibem3u-selection.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def base_manifest(self, channels: list[dict]) -> dict:
        return {
            "schemaVersion": 1,
            "source": "vibem3u-android",
            "selectionSignature": "a" * 64,
            "sources": [
                {"provider": "highfly", "enabled": True, "channels": channels}
            ],
        }

    def test_highfly_catalog_key_survives_resource_rotation(self) -> None:
        path = self.write_manifest(
            self.base_manifest(
                [
                    {
                        "provider": "highfly",
                        "catalogKey": "SkySportsTennis.uk",
                        "providerResourceId": "leaf:tennis-847291",
                        "resolverSlug": "tennis-847291",
                        "name": "Sky Sports Tennis",
                        "group": "Deportes",
                        "category": "Tennis",
                        "countryKey": "uk",
                        "identityState": "canonical",
                        "order": 1,
                    }
                ]
            )
        )
        document = vibem3u_selection.load_selection(path)
        channel = SimpleNamespace(
            tvg_id="SkySportsTennis.uk",
            name="Sky Sports Tennis",
            display_name="Sky Sports Tennis",
            info_line=1,
        )
        result = vibem3u_selection.reconcile_selection(
            document,
            [channel],
            [
                "#EXTM3U",
                '#EXTINF:-1 tvg-id="SkySportsTennis.uk",Sky Sports Tennis',
                "https://papacito.cfd/m3u/old/live.m3u8",
            ],
        )
        self.assertEqual(frozenset({"SkySportsTennis.uk"}), result.selected_catalog_ids)
        self.assertEqual("catalogKey=tvg-id", result.matched[0].match)

    def test_tvvoo_selection_prefers_canonical_row_over_external_mirror(self) -> None:
        payload = {
            "schemaVersion": 1,
            "source": "vibem3u-android",
            "selectionSignature": "a" * 64,
            "sources": [
                {
                    "provider": "tvvoo",
                    "enabled": True,
                    "channels": [
                        {
                            "provider": "tvvoo",
                            "catalogKey": (
                                "uk|vavoo_SKY%20SPORTS%20F1%20FHD%7Cgroup%3Auk"
                            ),
                            "providerResourceId": (
                                "uk|vavoo_SKY%20SPORTS%20F1%20FHD%7Cgroup%3Auk"
                            ),
                            "name": "SKY SPORTS F1",
                            "group": "Deportes",
                            "category": "Motor Sports",
                            "identityState": "canonical",
                            "order": 1,
                        }
                    ],
                }
            ],
        }
        document = vibem3u_selection.load_selection(self.write_manifest(payload))
        lines = [
            "#EXTM3U",
            (
                '#EXTINF:-1 tvg-id="Vavoo.uk.SKYSPORTSF1@TvVoo" x-resolver="tvvoo" '
                'x-resolver-ids="vavoo_SKY%20SPORTS%20F1%20FHD%7Cgroup%3Auk",Sky F1 UK'
            ),
            "http://example.invalid/external.m3u8",
            (
                '#EXTINF:-1 tvg-id="SkySportsF1.uk" x-resolver="tvvoo" '
                'x-resolver-ids="vavoo_SKY%20SPORTS%20F1%20FHD%7Cgroup%3Auk",Sky Sports F1'
            ),
            "http://example.invalid/managed.m3u8",
        ]
        mirror = SimpleNamespace(
            tvg_id="Vavoo.uk.SKYSPORTSF1@TvVoo",
            name="Sky F1 UK",
            display_name="Sky F1 UK",
            info_line=1,
        )
        managed = SimpleNamespace(
            tvg_id="SkySportsF1.uk",
            name="Sky Sports F1",
            display_name="Sky Sports F1",
            info_line=3,
        )

        result = vibem3u_selection.reconcile_selection(
            document, [mirror, managed], lines
        )

        self.assertEqual(
            frozenset({"SkySportsF1.uk"}), result.selected_catalog_ids
        )
        self.assertEqual("catalogKey=resolver-alias", result.matched[0].match)

    def test_empty_category_is_valid_editorial_metadata(self) -> None:
        payload = self.base_manifest(
            [
                {
                    "provider": "highfly",
                    "catalogKey": "SkySportsTennis.uk",
                    "providerResourceId": "leaf:tennis-847291",
                    "resolverSlug": "tennis-847291",
                    "name": "Sky Sports Tennis",
                    "group": "Deportes",
                    "category": "",
                    "identityState": "canonical",
                    "order": 1,
                }
            ]
        )

        document = vibem3u_selection.load_selection(self.write_manifest(payload))

        self.assertEqual("", document.rows[0].category)

    def test_duplicate_provider_resources_share_one_stable_selection_row(self) -> None:
        channels = []
        for order, resource in enumerate(
                ("leaf:f1-3949409", "leaf:f1-4k-344334"),
                start=1,
        ):
            channels.append(
                {
                    "provider": "highfly",
                    "catalogKey": "SkySportsF1.uk",
                    "providerResourceId": resource,
                    "resolverSlug": resource[5:],
                    "name": "Sky Sports F1",
                    "group": "Deportes",
                    "category": "Motor Sports",
                    "identityState": "canonical",
                    "order": order,
                }
            )

        document = vibem3u_selection.load_selection(
            self.write_manifest(self.base_manifest(channels))
        )

        self.assertEqual(1, len(document.rows))
        self.assertEqual("leaf:f1-3949409", document.rows[0].provider_resource_id)

    def test_tvvoo_matches_by_encoded_resolver_alias(self) -> None:
        stable_id = "unitedkingdom|vavoo_SKY%201%7Cgroup%3Auk"
        path = self.write_manifest(
            {
                "schemaVersion": 1,
                "sources": [
                    {
                        "provider": "tvvoo",
                        "enabled": True,
                        "channels": [
                            {
                                "provider": "tvvoo",
                                "catalogKey": stable_id,
                                "providerResourceId": stable_id,
                                "name": "Sky 1",
                                "group": "Deportes",
                                "category": "Deportes",
                                "countryKey": "unitedkingdom",
                                "aliases": ["vavoo_SKY%201%7Cgroup%3Auk"],
                                "identityState": "canonical",
                                "order": 1,
                            }
                        ],
                    }
                ],
            }
        )
        document = vibem3u_selection.load_selection(path)
        channel = SimpleNamespace(
            tvg_id="Sky1.uk@TvVoo",
            name="Sky 1",
            display_name="Sky 1",
            info_line=1,
        )
        result = vibem3u_selection.reconcile_selection(
            document,
            [channel],
            [
                "#EXTM3U",
                '#EXTINF:-1 tvg-id="Sky1.uk@TvVoo" '
                'x-resolver-ids="vavoo_SKY%201%7Cgroup%3Auk",Sky 1',
                "https://example.invalid/live.m3u8",
            ],
        )
        self.assertEqual({"Sky1.uk@TvVoo"}, set(result.selected_catalog_ids))
        self.assertEqual("catalogKey=resolver-alias", result.matched[0].match)

    def test_extra_country_version_does_not_make_the_row_ambiguous(self) -> None:
        # ESPN 2 Latam (2026-10-04): una fila con las versiones ES y AR toca dos fichas;
        # manda la del alias del catalogKey, para no perder su guía.
        stable_id = "spain|vavoo_ESPN%202%7Cgroup%3Aes"
        path = self.write_manifest(
            {
                "schemaVersion": 1,
                "sources": [
                    {
                        "provider": "tvvoo",
                        "enabled": True,
                        "channels": [
                            {
                                "provider": "tvvoo",
                                "catalogKey": stable_id,
                                "providerResourceId": stable_id,
                                "name": "ESPN 2",
                                "group": "España",
                                "category": "Sport",
                                "countryKey": "spain",
                                "aliases": [
                                    "vavoo_ESPN%202%7Cgroup%3Aes",
                                    "vavoo_ESPN%202%7Cgroup%3Aar",
                                ],
                                "identityState": "canonical",
                                "order": 1,
                            }
                        ],
                    }
                ],
            }
        )
        document = vibem3u_selection.load_selection(path)
        spain = SimpleNamespace(tvg_id="Vavoo.es.ESPN2@TvVoo", name="ESPN 2",
                                display_name="ESPN 2", info_line=1)
        arabia = SimpleNamespace(tvg_id="Vavoo.ar.ESPN2@TvVoo", name="ESPN 2",
                                 display_name="ESPN 2", info_line=3)
        result = vibem3u_selection.reconcile_selection(
            document,
            [spain, arabia],
            [
                "#EXTM3U",
                '#EXTINF:-1 tvg-id="Vavoo.es.ESPN2@TvVoo" '
                'x-resolver-ids="vavoo_ESPN%202%7Cgroup%3Aes",ESPN 2',
                "https://example.invalid/es.m3u8",
                '#EXTINF:-1 tvg-id="Vavoo.ar.ESPN2@TvVoo" '
                'x-resolver-ids="vavoo_ESPN%202%7Cgroup%3Aar",ESPN 2',
                "https://example.invalid/ar.m3u8",
            ],
            tvvoo_variants={},
        )
        self.assertEqual({"Vavoo.es.ESPN2@TvVoo"}, set(result.selected_catalog_ids))
        self.assertEqual([], list(result.pending))

    def test_provisional_and_missing_rows_stay_pending(self) -> None:
        path = self.write_manifest(
            self.base_manifest(
                [
                    {
                        "provider": "highfly",
                        "catalogKey": "Highfly.New.uk",
                        "providerResourceId": "leaf:new-123456",
                        "resolverSlug": "new-123456",
                        "name": "New",
                        "group": "Deportes",
                        "category": "Tennis",
                        "identityState": "provisional",
                        "order": 1,
                    },
                    {
                        "provider": "highfly",
                        "catalogKey": "SkySportsMissing.uk",
                        "providerResourceId": "leaf:missing-123456",
                        "resolverSlug": "missing-123456",
                        "name": "Missing",
                        "group": "Deportes",
                        "category": "Tennis",
                        "identityState": "canonical",
                        "order": 2,
                    },
                ]
            )
        )
        result = vibem3u_selection.reconcile_selection(
            vibem3u_selection.load_selection(path),
            [],
            ["#EXTM3U"],
        )
        self.assertEqual(0, len(result.matched))
        self.assertEqual(
            {"identity_provisional", "catalog_not_found"},
            {item["reason"] for item in result.pending},
        )

    def test_rejects_hls_and_mismatched_highfly_resource(self) -> None:
        payload = self.base_manifest(
            [
                {
                    "provider": "highfly",
                    "catalogKey": "SkySportsTennis.uk",
                    "providerResourceId": "leaf:tennis-847291",
                    "resolverSlug": "other-847291",
                    "name": "Sky Sports Tennis",
                    "group": "Deportes",
                    "category": "Tennis",
                    "identityState": "canonical",
                    "order": 1,
                    "playbackUrl": "https://example.invalid/live.m3u8",
                }
            ]
        )
        with self.assertRaises(vibem3u_selection.SelectionError):
            vibem3u_selection.load_selection(self.write_manifest(payload))

    def test_marker_round_trip(self) -> None:
        line = '#EXTINF:-1 tvg-id="SkySportsTennis.uk",Sky Sports Tennis'
        marked = vibem3u_selection.with_selection_marker(line, True)
        self.assertTrue(vibem3u_selection.selection_marker_is_managed(marked))
        self.assertFalse(
            vibem3u_selection.selection_marker_is_managed(
                vibem3u_selection.with_selection_marker(marked, False)
            )
        )

    def test_runner_marks_match_and_updates_only_highfly_reference(self) -> None:
        path = self.write_manifest(
            self.base_manifest(
                [
                    {
                        "provider": "highfly",
                        "catalogKey": "SkySportsTennis.uk",
                        "providerResourceId": "leaf:tennis-847291",
                        "resolverSlug": "tennis-847291",
                        "name": "Sky Sports Tennis",
                        "group": "Deportes",
                        "category": "Tennis",
                        "identityState": "canonical",
                        "order": 1,
                    }
                ]
            )
        )
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="SkySportsTennis.uk" '
            'x-resolver="highfly" x-resolver-id="old-123456" '
            'x-resolver-manifest="https://sports.highfly.to/manifest.json" '
            'x-resolver-refresh="on_play",Sky Sports Tennis',
            "https://papacito.cfd/m3u/old-123456/live.m3u8",
        ]
        previous_runtime_map = dict(update_m3u.HIGHFLY_RUNTIME_RESOLVER_CHANNELS)
        self.addCleanup(
            lambda: (
                update_m3u.HIGHFLY_RUNTIME_RESOLVER_CHANNELS.clear(),
                update_m3u.HIGHFLY_RUNTIME_RESOLVER_CHANNELS.update(previous_runtime_map),
            )
        )
        document = vibem3u_selection.load_selection(path)
        reconciliation = vibem3u_selection.reconcile_selection(
            document, update_m3u.parse_channels(lines), lines
        )
        changed, updates = update_m3u.apply_vibem3u_selection(lines, reconciliation)
        self.assertTrue(changed)
        self.assertEqual(2, updates)
        self.assertIn('x-vibem3u-selection="managed"', lines[1])
        self.assertIn('x-resolver-id="tennis-847291"', lines[1])
        self.assertEqual(
            "https://papacito.cfd/m3u/tennis-847291/live.m3u8", lines[2]
        )

    def test_highfly_reference_follows_identity_after_catalog_shift(self) -> None:
        # 2026-12-26: con fichas nuevas en el catálogo, la posición conciliada apuntaba a otra
        # fila y ESPN 5 quedó con el resolutor de Sky Sports Premier League.
        path = self.write_manifest(
            self.base_manifest(
                [
                    {
                        "provider": "highfly",
                        "catalogKey": "SkySportsTennis.uk",
                        "providerResourceId": "leaf:tennis-847291",
                        "resolverSlug": "tennis-847291",
                        "name": "Sky Sports Tennis",
                        "group": "Deportes",
                        "category": "Tennis",
                        "identityState": "canonical",
                        "order": 1,
                    }
                ]
            )
        )
        espn = [
            '#EXTINF:-1 tvg-id="WinPlusFutbol.co@Direct181",ESPN 5 Chile',
            "http://192.0.2.1/espn5.m3u8",
        ]
        tennis = [
            '#EXTINF:-1 tvg-id="SkySportsTennis.uk" x-resolver="highfly" '
            'x-resolver-id="old-123456",Sky Sports Tennis',
            "https://papacito.cfd/m3u/old-123456/live.m3u8",
        ]
        previous_runtime_map = dict(update_m3u.HIGHFLY_RUNTIME_RESOLVER_CHANNELS)
        self.addCleanup(
            lambda: (
                update_m3u.HIGHFLY_RUNTIME_RESOLVER_CHANNELS.clear(),
                update_m3u.HIGHFLY_RUNTIME_RESOLVER_CHANNELS.update(previous_runtime_map),
            )
        )
        before = ["#EXTM3U", *tennis, *espn]
        reconciliation = vibem3u_selection.reconcile_selection(
            vibem3u_selection.load_selection(path), update_m3u.parse_channels(before), before
        )
        after = ["#EXTM3U", *espn, *tennis]
        update_m3u.apply_vibem3u_selection(after, reconciliation)
        self.assertEqual(espn, after[1:3])
        self.assertIn('x-resolver-id="tennis-847291"', after[3])


if __name__ == "__main__":
    unittest.main()


class HighflySelectionOverOtherResolverTest(unittest.TestCase):
    """Selección Highfly sobre una fila que el catálogo resuelve con TvVoo."""

    @mock.patch.dict(
        update_m3u.TVVOO_STREAM_RESOLVER_IDS,
        {"Sky Sports F1": ("vavoo_SKY%20SPORTS%20F1%7Cgroup%3Auk",)},
    )
    @mock.patch.dict(
        update_m3u.TVVOO_STREAM_RESOLVER_IDS_BY_TVG_ID,
        {"SkySportsF1.uk": ("vavoo_SKY%20SPORTS%20F1%7Cgroup%3Auk",)},
    )
    def test_marks_managed_without_rewriting_the_catalog_resolver(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "vibem3u-selection.json"
        path.write_text(json.dumps({
            "schemaVersion": 1,
            "sources": [{"provider": "highfly", "enabled": True, "channels": [{
                "provider": "highfly", "catalogKey": "SkySportsF1.uk",
                "providerResourceId": "leaf:now-34343434", "resolverSlug": "now-34343434",
                "name": "SKY SPORTS F1", "group": "Deportes", "identityState": "canonical", "order": 1,
            }]}],
        }), encoding="utf-8")
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="SkySportsF1.uk" tvg-name="Sky Sports F1" x-resolver="tvvoo" '
            'x-resolver-ids="vavoo_SKY%20SPORTS%20F1%7Cgroup%3Auk",Sky Sports F1',
            "http://example.test/f1",
        ]
        reconciliation = vibem3u_selection.reconcile_selection(
            vibem3u_selection.load_selection(path), update_m3u.parse_channels(lines), lines
        )

        update_m3u.apply_vibem3u_selection(lines, reconciliation)

        self.assertIn('x-vibem3u-selection="managed"', lines[1])
        self.assertIn('x-resolver="tvvoo"', lines[1])
        self.assertNotIn("now-34343434", lines[1])


class SkyF1ProviderSeparationTest(unittest.TestCase):
    """Sky F1 es Highfly en el catálogo; sus alias TvVoo van en x-tvvoo-aliases.

    Una selección Highfly y una TvVoo de F1 encuentran la misma fila (misma EPG y
    logo), pero cada una conserva su proveedor: la fila no pasa a ser TvVoo.
    """

    ALIAS = "vavoo_SKY%20SPORTS%20F1%20FHD%7Cgroup%3Auk"

    def lines(self) -> list[str]:
        return [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="SkySportsF1.uk" tvg-name="Sky Sports F1" '
            f'x-tvvoo-aliases="{self.ALIAS}" x-resolver="highfly" x-resolver-id="now-34343434" '
            f'x-resolver-manifest="{update_m3u.HIGHFLY_MANIFEST_URL}" x-resolver-refresh="on_play",Sky Sports F1',
            "https://papacito.cfd/m3u/now-34343434/live.m3u8",
        ]

    def reconcile(self, row: dict, lines: list[str]):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "vibem3u-selection.json"
        path.write_text(json.dumps({
            "schemaVersion": 1,
            "sources": [{"provider": row["provider"], "enabled": True, "channels": [row]}],
        }), encoding="utf-8")
        return vibem3u_selection.reconcile_selection(
            vibem3u_selection.load_selection(path), update_m3u.parse_channels(lines), lines
        )

    def test_highfly_selection_keeps_the_highfly_row(self) -> None:
        lines = self.lines()
        reconciliation = self.reconcile({
            "provider": "highfly", "catalogKey": "SkySportsF1.uk",
            "providerResourceId": "leaf:now-34343434", "resolverSlug": "now-34343434",
            "name": "SKY SPORTS F1", "group": "Deportes", "identityState": "canonical", "order": 1,
        }, lines)

        self.assertEqual(["SkySportsF1.uk"], [m.catalog_id for m in reconciliation.matched])
        update_m3u.apply_vibem3u_selection(lines, reconciliation)
        self.assertIn('x-resolver="highfly"', lines[1])
        self.assertIn(f'x-tvvoo-aliases="{self.ALIAS}"', lines[1])

    def test_tvvoo_selection_matches_through_the_separate_aliases(self) -> None:
        lines = self.lines()
        reconciliation = self.reconcile({
            "provider": "tvvoo", "catalogKey": f"unitedkingdom|{self.ALIAS}",
            "providerResourceId": f"unitedkingdom|{self.ALIAS}", "countryKey": "unitedkingdom",
            "aliases": [self.ALIAS], "name": "SKY SPORTS F1 FHD", "group": "Reino Unido",
            "identityState": "canonical", "order": 1,
        }, lines)

        self.assertEqual(["SkySportsF1.uk"], [m.catalog_id for m in reconciliation.matched])
        update_m3u.apply_vibem3u_selection(lines, reconciliation)
        self.assertIn('x-resolver="highfly"', lines[1])
        self.assertEqual(
            {"SkySportsF1.uk": [f"unitedkingdom|{self.ALIAS}@TvVoo"]},
            update_m3u.app_epg_alias_ids(lines, reconciliation.document),
        )

    def test_separate_aliases_do_not_make_the_row_tvvoo(self) -> None:
        channel = update_m3u.parse_channels(self.lines())[0]
        self.assertEqual("highfly", update_m3u.resolver_engine_for(channel))
