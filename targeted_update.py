"""Apply safe, channel-scoped repository changes.

This module is intentionally separate from ``run_m3u_6h.py``.  It never
advances the six-hour state files and never performs a full catalogue probe.
The scheduled workflows remain responsible for volatile resolver renewal.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import change_plan
import update_m3u
import vibem3u_selection


PROJECT_ROOT = Path(__file__).resolve().parent
PLAYLIST_NAMES = (
    "channel-catalog.m3u",
    "m3u.m3u",
    "m3u-externa.m3u",
    "1.m3u",
    "2.m3u",
)
PLAYLIST_PATHS = tuple(PROJECT_ROOT / name for name in PLAYLIST_NAMES)
EPG_PATH = PROJECT_ROOT / "epg.xml"
PRESENTATION_OVERRIDES_PATH = PROJECT_ROOT / "presentation-overrides.json"
STREAM_OVERRIDES_PATH = PROJECT_ROOT / "stream-overrides.json"
EPG_MANUAL_OVERRIDES_PATH = PROJECT_ROOT / "epg-manual-overrides.xml"
# TVN3 (tvg-id 1437) solo recibe de Zapping el ``nowplaying`` (~2–5 h) desde GitHub: la
# página completa rebota por país y Claro Chile no entrega parrilla. Su corrida dirigida
# no puede exigir el mínimo general de 12 h o nunca publicaría; se pide al menos 1 h real
# por delante y se mantiene el resto de los controles (sin inventar datos, fragmento y
# publicación en el release).
TVN3_CHANNEL_ID = "1437"
TVN3_MINIMUM_FUTURE = timedelta(hours=1)


def _decode_utf8_text(data: bytes) -> str | None:
    """Decode a text snapshot, treating binary assets as non-text inputs."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _git_text(base: str, path: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{base}:{path}"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return _decode_utf8_text(result.stdout)


def repository_plan(base: str) -> tuple[change_plan.ChangePlan, dict[str, str], dict[str, str]]:
    """Classify the committed diff from ``base`` to ``HEAD``."""
    if not base or set(base) == {"0"}:
        raise change_plan.ChangePlanError(
            "el push no tiene un commit base comparable; requiere corrida completa"
        )
    result = subprocess.run(
        ["git", "diff", "--name-only", f"{base}..HEAD"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    paths = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    before: dict[str, str] = {}
    after: dict[str, str] = {}
    for path in paths:
        old = _git_text(base, path)
        if old is not None:
            before[path] = old
        current = PROJECT_ROOT / path
        if current.is_file():
            current_text = _decode_utf8_text(current.read_bytes())
            if current_text is not None:
                after[path] = current_text
    return change_plan.classify_changes(paths, before=before, after=after), before, after


def _records(text: str) -> dict[str, tuple[str, str]]:
    channels = update_m3u.parse_channels(text.splitlines())
    return {
        channel.tvg_id: (text.splitlines()[channel.info_line], channel.url)
        for channel in channels
    }


def _manifest_entries(text: str, *, path: str) -> dict[str, dict[str, str]]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise change_plan.ChangePlanError(f"{path}: JSON invalido: {error}") from error
    raw_channels = payload.get("channels") if isinstance(payload, dict) else None
    if raw_channels is None and isinstance(payload, dict):
        raw_channels = payload
    entries: dict[str, dict[str, str]] = {}
    if isinstance(raw_channels, dict):
        iterator = raw_channels.items()
        for channel_id, raw_entry in iterator:
            entry = raw_entry if isinstance(raw_entry, dict) else {"url": raw_entry}
            entries[str(channel_id).strip()] = {
                str(key): str(value).strip()
                for key, value in entry.items()
                if value is not None
            }
    elif isinstance(raw_channels, list):
        for raw_entry in raw_channels:
            if not isinstance(raw_entry, dict):
                raise change_plan.ChangePlanError(f"{path}: entrada de canal invalida")
            channel_id = raw_entry.get("tvg_id", raw_entry.get("tvg-id"))
            if channel_id is None:
                raise change_plan.ChangePlanError(f"{path}: entrada sin tvg_id")
            entries[str(channel_id).strip()] = {
                str(key): str(value).strip()
                for key, value in raw_entry.items()
                if value is not None
            }
    else:
        raise change_plan.ChangePlanError(f"{path}: channels debe ser objeto o lista")
    entries = {channel_id: entry for channel_id, entry in entries.items() if channel_id}
    if not entries:
        raise change_plan.ChangePlanError(f"{path}: no declara canales")
    return entries


def _collect_stream_urls(
    plan: change_plan.ChangePlan,
    before: dict[str, str],
    after: dict[str, str],
) -> dict[str, str]:
    updates: dict[str, str] = {}
    # Manual dispatch can be used as a scoped validation of the URLs already
    # present in the catalog. A push carrying a manifest still must provide a
    # concrete URL and therefore cannot take this shortcut.
    if not plan.changed_files:
        return updates
    for path in plan.changed_files:
        if path not in change_plan._PLAYLIST_PATHS:
            continue
        if path not in before or path not in after:
            continue
        before_records = _records(before[path])
        after_records = _records(after[path])
        for channel_id in set(before_records) & set(after_records):
            old_url = before_records[channel_id][1]
            new_url = after_records[channel_id][1]
            if old_url == new_url:
                continue
            previous = updates.setdefault(channel_id, new_url)
            if previous != new_url:
                raise change_plan.ChangePlanError(
                    f"{channel_id}: el commit propone URLs distintas en varias listas"
                )

    manifest_path = "stream-overrides.json"
    if manifest_path in after:
        for channel_id, entry in _manifest_entries(after[manifest_path], path=manifest_path).items():
            url = entry.get("url") or entry.get("stream_url") or entry.get("candidate_url")
            if not url or not url.startswith(("http://", "https://")):
                raise change_plan.ChangePlanError(
                    f"{manifest_path}: {channel_id} necesita url, stream_url o candidate_url"
                )
            previous = updates.setdefault(channel_id, url)
            if previous != url:
                raise change_plan.ChangePlanError(
                    f"{channel_id}: URL de stream contradictoria"
                )
    missing = sorted(set(plan.channel_ids) - set(updates))
    if missing:
        raise change_plan.ChangePlanError(
            "no se pudo obtener la URL nueva para: " + ", ".join(missing)
        )
    return updates


def _collect_info_updates(
    plan: change_plan.ChangePlan,
    before: dict[str, str],
    after: dict[str, str],
) -> dict[str, str]:
    updates: dict[str, str] = {}
    for path in plan.changed_files:
        if path not in change_plan._PLAYLIST_PATHS:
            continue
        if path not in before or path not in after:
            continue
        before_records = _records(before[path])
        after_records = _records(after[path])
        for channel_id in set(before_records) & set(after_records):
            old_info = before_records[channel_id][0]
            new_info = after_records[channel_id][0]
            if old_info == new_info:
                continue
            previous = updates.setdefault(channel_id, new_info)
            if previous != new_info:
                raise change_plan.ChangePlanError(
                    f"{channel_id}: metadatos contradictorios en varias listas"
                )
    return updates


def _lista2_new_block_ids() -> set[str]:
    """IDs del bloque manual de señales nuevas: no tienen fila de layout ni orden."""
    path = update_m3u.LISTA2_NEW_BLOCK_PATH
    if not path.is_file():
        return set()
    return {
        channel.tvg_id
        for channel in update_m3u.parse_channels(
            path.read_text(encoding="utf-8-sig").splitlines()
        )
    }


def _presentation_order_ids(lines: list[str]) -> list[str]:
    """IDs de ``orders`` como los escribe el editor (``buildPresentationOverrides``).

    Las filas TvVoo van con la clave del layout (``x-resolver-stable-id``), no con el
    ``tvg-id`` «…@TvVoo» (AGENTS.md). El 2026-12-07 este paso escribió los ``…@TvVoo``; el
    test de deriva los rechazó, se sacaron de ``orders`` a mano y el mantenimiento borró de
    Lista 1 Sky Sports Main Event, TNT Sports 3 y 4, DAZN F1 y Eurosport 2.
    """
    ids: list[str] = []
    for channel in update_m3u.parse_channels(lines):
        line = lines[channel.info_line] if 0 <= channel.info_line < len(lines) else ""
        attributes = dict(update_m3u._M3U_ATTRIBUTE_PATTERN.findall(line))
        stable_id = attributes.get(update_m3u.STABLE_ID_ATTRIBUTE, "").strip()
        if attributes.get("x-resolver") == "tvvoo" and stable_id:
            ids.append(stable_id)
        else:
            ids.append(channel.tvg_id)
    return ids


def _changed_presentation_orders(
    plan: change_plan.ChangePlan,
    before: dict[str, str],
    after: dict[str, str],
) -> dict[str, list[str]]:
    orders: dict[str, list[str]] = {}
    new_block_ids = _lista2_new_block_ids()
    for path in plan.changed_files:
        if path not in change_plan._PLAYLIST_PATHS:
            continue
        if path not in before or path not in after:
            continue
        # El bloque TvVoo de Lista 2 no tiene orden editorial: va siempre al final.
        before_ids = _presentation_order_ids(
            update_m3u.strip_tvvoo_catalog_block(before[path].splitlines())
        )
        after_ids = _presentation_order_ids(
            update_m3u.strip_tvvoo_catalog_block(after[path].splitlines())
        )
        # Las señales del bloque manual tampoco tienen fila de layout: van al final de
        # Lista 2 y no deben entrar a ``orders`` (el test de deriva las rechaza).
        before_ids = [channel_id for channel_id in before_ids if channel_id not in new_block_ids]
        after_ids = [channel_id for channel_id in after_ids if channel_id not in new_block_ids]
        if before_ids != after_ids:
            orders[path] = after_ids
    return orders


def _json_object(path: Path, text: str | None) -> dict[str, object]:
    if text is None and not path.exists():
        return {}
    raw = text if text is not None else path.read_text(encoding="utf-8-sig")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as error:
        raise change_plan.ChangePlanError(f"{path.name}: JSON invalido: {error}") from error
    if not isinstance(payload, dict):
        raise change_plan.ChangePlanError(f"{path.name}: se esperaba un objeto JSON")
    return payload


def persist_presentation_overrides(
    plan: change_plan.ChangePlan,
    before: dict[str, str],
    after: dict[str, str],
) -> bool:
    """Record the editorial intent so the six-hour runner reapplies it."""
    info_lines = _collect_info_updates(plan, before, after)
    orders = _changed_presentation_orders(plan, before, after)
    assets = sorted(
        path.replace("\\", "/")
        for path in plan.changed_files
        if path.startswith("logos/")
    )
    manifest_text = after.get("presentation-overrides.json")
    payload = _json_object(PRESENTATION_OVERRIDES_PATH, manifest_text)
    payload["schema"] = 1
    presentation = payload.get("presentation", payload)
    if not isinstance(presentation, dict):
        raise change_plan.ChangePlanError(
            "presentation-overrides.json: presentation debe ser un objeto"
        )
    manifest_orders = presentation.setdefault("orders", {})
    manifest_info = presentation.setdefault("info_lines", {})
    manifest_assets = presentation.setdefault("assets", [])
    if not isinstance(manifest_orders, dict) or not isinstance(manifest_info, dict):
        raise change_plan.ChangePlanError(
            "presentation-overrides.json: orders e info_lines deben ser objetos"
        )
    if not isinstance(manifest_assets, list):
        raise change_plan.ChangePlanError(
            "presentation-overrides.json: assets debe ser una lista"
        )
    changed = False
    for playlist_name, order in orders.items():
        if manifest_orders.get(playlist_name) != order:
            manifest_orders[playlist_name] = order
            changed = True
    for channel_id, info_line in info_lines.items():
        if manifest_info.get(channel_id) != info_line:
            manifest_info[channel_id] = info_line
            changed = True
    merged_assets = sorted({str(asset) for asset in manifest_assets} | set(assets))
    if merged_assets != manifest_assets:
        presentation["assets"] = merged_assets
        changed = True
    if not changed and PRESENTATION_OVERRIDES_PATH.exists():
        return False
    PRESENTATION_OVERRIDES_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return True


def persist_stream_overrides(
    updates: dict[str, str],
    after: dict[str, str],
) -> bool:
    """Make a directed stream choice visible to future scheduled runs."""
    manifest_text = after.get("stream-overrides.json")
    payload = _json_object(STREAM_OVERRIDES_PATH, manifest_text)
    payload["schema"] = 1
    channels = payload.setdefault("channels", {})
    if not isinstance(channels, dict):
        raise change_plan.ChangePlanError(
            "stream-overrides.json: channels debe ser un objeto"
        )
    changed = False
    for channel_id, url in updates.items():
        if not update_m3u.is_persistable_stream_override_url(url):
            raise change_plan.ChangePlanError(
                f"{channel_id}: el cambio dirigido contiene una URL temporal; "
                "usa una URL estable sin query ni token"
            )
        entry = channels.get(channel_id)
        if not isinstance(entry, dict):
            entry = {}
        if entry.get("url") != url:
            entry["url"] = url
            changed = True
        entry.setdefault("reason", "cambio dirigido persistente")
        channels[channel_id] = entry
    if not changed and STREAM_OVERRIDES_PATH.exists():
        return False
    STREAM_OVERRIDES_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return True


def _playlist_lines() -> dict[Path, list[str]]:
    return {
        path: path.read_text(encoding="utf-8-sig").splitlines()
        for path in PLAYLIST_PATHS
        if path.exists()
    }


def apply_playlist_text_updates(
    texts: dict[str, str],
    url_updates: dict[str, str],
    info_updates: dict[str, str],
) -> dict[str, str]:
    """Apply only the requested records to in-memory playlist text."""
    updated: dict[str, str] = {}
    for path, text in texts.items():
        lines = text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
        channels = update_m3u.parse_channels(lines)
        for channel in channels:
            if channel.tvg_id in info_updates:
                lines[channel.info_line] = info_updates[channel.tvg_id]
            if channel.tvg_id in url_updates:
                lines[channel.url_line] = url_updates[channel.tvg_id]
        updated[path] = "\n".join(lines) + "\n"
    return updated


def reorder_playlist_lines(lines: list[str], desired_ids: list[str]) -> list[str]:
    """Rebuild presentation order while retaining current channel records."""
    channels = update_m3u.parse_channels(lines)
    if not channels:
        # Lista vacía (2026-11-22, Lista 2 entera pasó a Lista 1): solo la cabecera; sin esto
        # quedaban miles de cabeceras de grupo y líneas en blanco heredadas del catálogo.
        header = [line for line in lines if line.startswith("#EXTM3U")]
        return header[:1] or ["#EXTM3U"]
    rank = {channel_id: index for index, channel_id in enumerate(desired_ids)}
    ordered = sorted(
        channels,
        key=lambda channel: (rank.get(channel.tvg_id, len(rank)), channel.info_line),
    )
    first_info = min(channel.info_line for channel in channels)
    header = [line for line in lines[:first_info] if line.startswith("#EXTM3U")]
    if not header:
        header = ["#EXTM3U"]
    result = list(header)
    previous_group = None
    for channel in ordered:
        if channel.group != previous_group:
            result.extend(["", f"# {channel.group}" if channel.group else ""])
            previous_group = channel.group
        result.extend((lines[channel.info_line], lines[channel.url_line]))
    return result


def _filter_catalog_membership(
    catalog_lines: list[str], selected_ids: set[str] | frozenset[str]
) -> list[str]:
    """Filter using offsets parsed after presentation may have reordered the catalogue."""
    catalog_channels = update_m3u.parse_channels(catalog_lines)
    return update_m3u.filter_playlist_to_channel_ids(
        catalog_lines,
        catalog_channels,
        selected_ids,
    )


def _apply_playlist_updates(
    url_updates: dict[str, str],
    info_updates: dict[str, str],
) -> dict[Path, list[str]]:
    texts = {
        path.name: "\n".join(lines) + "\n"
        for path, lines in _playlist_lines().items()
    }
    updated_texts = apply_playlist_text_updates(texts, url_updates, info_updates)
    return {
        PROJECT_ROOT / name: text.splitlines()
        for name, text in updated_texts.items()
    }


def _effective_editor_partition(
    catalog_lines: list[str],
    configured_main_lines: list[str],
    presentation_overrides: dict[str, object],
) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    catalog_channels = update_m3u.parse_channels(catalog_lines)
    catalog_by_id = {
        channel.tvg_id: channel for channel in catalog_channels if channel.tvg_id
    }
    configured_main: set[str] = set()
    for channel in update_m3u.parse_channels(configured_main_lines):
        catalog_id = update_m3u.catalog_id_for_public_channel(channel, catalog_channels)
        if catalog_id is None:
            raise ValueError(f"{channel.tvg_id}: la Lista 1 contiene una identidad ajena al catálogo")
        configured_main.add(catalog_id)
    app_only_ids = update_m3u.app_only_resolver_channel_ids(catalog_channels)
    # Filas TvVoo/Highfly del editor (2026-10-18): su catalogKey del orden pasa a la entrada
    # del catálogo para que se escriban en la lista que eligió el usuario.
    reconciliation = vibem3u_selection.reconcile_selection(
        update_m3u.load_vibem3u_selection(),
        catalog_channels,
        catalog_lines,
    )
    presentation_overrides = update_m3u.apply_provider_order_overrides(
        presentation_overrides,
        reconciliation,
    )
    desired_main, excluded_ids = update_m3u.apply_web_direct_membership(
        configured_main,
        app_only_ids,
        catalog_channels,
        presentation_overrides,
    )
    health = update_m3u.load_health_state()
    demoted = update_m3u.automatic_demoted_main_ids(health, set(catalog_by_id))
    # Los canales en prueba no se validan: tampoco se degradan.
    trial = update_m3u.trial_m3u_ids(presentation_overrides)
    expected_main = frozenset(set(desired_main) - (set(demoted) - set(trial)))
    if not expected_main:
        raise RuntimeError("La Lista 1 no puede quedar vacía; reactiva o reasigna un canal.")
    current_catalog_ids = set(catalog_by_id)
    excluded_current = frozenset(set(excluded_ids) & current_catalog_ids)
    external_scope = frozenset(current_catalog_ids - set(expected_main) - set(excluded_current))
    available = update_m3u.external_available_ids_from_health(
        catalog_channels,
        external_scope,
        health,
    )
    expected_external = (
        frozenset()
        if update_m3u.external_list_disabled(presentation_overrides)
        else update_m3u.external_publication_channel_ids(
            catalog_channels,
            external_scope,
            available_ids=available,
        )
    )
    return expected_main, expected_external, excluded_current


def _validate_partition(updated: dict[Path, list[str]]) -> None:
    catalog_lines = updated[PROJECT_ROOT / "channel-catalog.m3u"]
    main_lines = updated[PROJECT_ROOT / "m3u.m3u"]
    external_lines = updated[PROJECT_ROOT / "m3u-externa.m3u"]
    presentation = update_m3u.load_presentation_overrides()
    expected_main, expected_external, excluded_ids = _effective_editor_partition(
        catalog_lines,
        main_lines,
        presentation,
    )
    update_m3u.validate_resolver_contract(catalog_lines)
    update_m3u.validate_public_playlist_partition(
        catalog_lines,
        main_lines,
        external_lines,
        expected_main,
        expected_external_ids=expected_external,
        excluded_ids=excluded_ids,
    )


def _write_playlists(updated: dict[Path, list[str]]) -> None:
    # El bloque de señales nuevas es la fuente de esas filas en m3u-externa.m3u: se escribe
    # primero para que with_lista2_new_block lea ya las URLs/metadatos actualizados.
    block_path = update_m3u.LISTA2_NEW_BLOCK_PATH
    if block_path in updated:
        block_text = "\n".join(updated[block_path]) + "\n"
        current = block_path.read_text(encoding="utf-8-sig") if block_path.is_file() else None
        if current != block_text:
            block_path.parent.mkdir(parents=True, exist_ok=True)
            block_path.write_text(block_text, encoding="utf-8", newline="\n")
    for path, lines in updated.items():
        if path == block_path:
            continue
        if path.name == "m3u-externa.m3u":
            # Bloque TvVoo y señales nuevas de Lista 2 (fuera del layout y del catálogo):
            # siempre al final, igual que en update_m3u.
            lines = update_m3u.with_lista2_new_block(update_m3u.with_tvvoo_catalog_block(lines))
        if path.suffix == ".m3u" and not update_m3u.parse_channels(lines):
            # Lista sin canales: solo la cabecera, sin las cabeceras de grupo del catálogo.
            lines = reorder_playlist_lines(lines, [])
        new_text = "\n".join(lines) + "\n"
        if path.read_text(encoding="utf-8-sig") == new_text:
            continue
        path.write_text(new_text, encoding="utf-8", newline="\n")
    update_m3u.sync_short_playlist_aliases()


def apply_presentation(
    plan: change_plan.ChangePlan,
    before: dict[str, str],
    after: dict[str, str],
) -> None:
    persist_presentation_overrides(plan, before, after)
    info_updates = _collect_info_updates(plan, before, after)
    updated = _apply_playlist_updates({}, info_updates)
    _with_lista2_new_block_updates(updated, {}, info_updates)
    if "channel-catalog.m3u" in plan.changed_files:
        catalog_before = before.get("channel-catalog.m3u", "")
        catalog_after = after.get("channel-catalog.m3u", "")
        if catalog_before and catalog_after:
            before_ids = [channel.tvg_id for channel in update_m3u.parse_channels(catalog_before.splitlines())]
            after_catalog = update_m3u.parse_channels(updated[PROJECT_ROOT / "channel-catalog.m3u"])
            after_ids = [channel.tvg_id for channel in after_catalog]
            if before_ids != after_ids:
                for path in (
                    PROJECT_ROOT / "m3u.m3u",
                    PROJECT_ROOT / "m3u-externa.m3u",
                ):
                    if path in updated:
                        updated[path] = reorder_playlist_lines(updated[path], after_ids)
    presentation_overrides = update_m3u.load_presentation_overrides()
    catalog_lines = updated[PROJECT_ROOT / "channel-catalog.m3u"]
    catalog_channels = update_m3u.parse_channels(catalog_lines)
    selection = update_m3u.load_vibem3u_selection()
    reconciliation = vibem3u_selection.reconcile_selection(
        selection,
        catalog_channels,
        catalog_lines,
    )
    presentation_overrides = update_m3u.apply_provider_logo_overrides(
        presentation_overrides,
        reconciliation,
    )
    presentation_overrides = update_m3u.apply_provider_name_overrides(
        presentation_overrides,
        reconciliation,
    )
    presentation_overrides = update_m3u.apply_provider_order_overrides(
        presentation_overrides,
        reconciliation,
    )
    for path, lines in updated.items():
        update_m3u.apply_presentation_overrides(
            lines,
            path.name,
            presentation_overrides,
        )
    # La materializacion de la seleccion tambien fija el marcador VibeM3U y el
    # slug vigente del proveedor; el runner completo lo hace en update_m3u.main.
    # Sin esto, la Lista 2 publicada (complemento del catalogo) divergiria del
    # catalogo en las filas de proveedor gestionadas.
    if selection.present:
        update_m3u.apply_vibem3u_selection(
            updated[PROJECT_ROOT / "channel-catalog.m3u"],
            reconciliation,
        )
    expected_main, expected_external, excluded_ids = _effective_editor_partition(
        catalog_lines,
        updated[PROJECT_ROOT / "m3u.m3u"],
        presentation_overrides,
    )
    updated[PROJECT_ROOT / "m3u.m3u"] = _filter_catalog_membership(
        catalog_lines,
        expected_main,
    )
    updated[PROJECT_ROOT / "m3u-externa.m3u"] = _filter_catalog_membership(
        catalog_lines,
        expected_external,
    )
    update_m3u.apply_presentation_overrides(
        updated[PROJECT_ROOT / "m3u.m3u"], "m3u.m3u", presentation_overrides
    )
    update_m3u.apply_presentation_overrides(
        updated[PROJECT_ROOT / "m3u-externa.m3u"], "m3u-externa.m3u", presentation_overrides
    )
    updated[PROJECT_ROOT / "m3u-externa.m3u"] = update_m3u.move_external_research_blocks_to_end(
        updated[PROJECT_ROOT / "m3u-externa.m3u"],
        frozenset(),
        update_m3u.EXTERNAL_DASH_TAIL_CHANNEL_IDS,
    )
    _validate_partition(updated)
    for path in PROJECT_ROOT.joinpath("logos").glob("**/*"):
        if path.is_file() and path.stat().st_size == 0:
            raise RuntimeError(f"logo vacio: {path.relative_to(PROJECT_ROOT)}")
    _write_playlists(updated)
    print(f"Cambio editorial validado sin red: {', '.join(plan.changed_files)}")


def _with_lista2_new_block_updates(
    updated: dict[Path, list[str]],
    url_updates: dict[str, str],
    info_updates: dict[str, str],
) -> None:
    block_path = update_m3u.LISTA2_NEW_BLOCK_PATH
    if not block_path.is_file():
        return
    block_text = block_path.read_text(encoding="utf-8-sig")
    if not block_text.endswith("\n"):
        block_text += "\n"
    changed = apply_playlist_text_updates(
        {"data/lista2-nuevas.m3u": block_text}, url_updates, info_updates
    )["data/lista2-nuevas.m3u"]
    updated[block_path] = changed.splitlines()


def apply_stream(
    plan: change_plan.ChangePlan,
    before: dict[str, str],
    after: dict[str, str],
) -> None:
    url_updates = _collect_stream_urls(plan, before, after)
    persist_stream_overrides(url_updates, after)
    info_updates = _collect_info_updates(plan, before, after)
    updated = _apply_playlist_updates(
        update_m3u.stream_override_urls(),
        info_updates,
    )
    _with_lista2_new_block_updates(updated, update_m3u.stream_override_urls(), info_updates)
    catalog_lines = updated[PROJECT_ROOT / "channel-catalog.m3u"]
    catalog_channels = {
        channel.tvg_id: channel
        for channel in update_m3u.parse_channels(catalog_lines)
    }
    block_path = update_m3u.LISTA2_NEW_BLOCK_PATH
    block_channels = {
        channel.tvg_id: channel
        for channel in update_m3u.parse_channels(updated.get(block_path, []))
    }
    allow_geo = bool(os.environ.get("CI", "").lower() == "true")
    for channel_id in plan.channel_ids:
        channel = catalog_channels.get(channel_id) or block_channels.get(channel_id)
        if channel is None:
            raise RuntimeError(f"stream dirigido: falta el canal {channel_id}")
        result = update_m3u.check_channel(channel, allow_ci_geo_block=allow_geo)
        print(f"  [{'OK' if result.ok else 'FALLO'}] {channel.name}: {result.detail}")
        if not result.ok:
            raise RuntimeError(f"stream no validado para {channel_id}: {result.detail}")
    _validate_partition(updated)
    _write_playlists(updated)
    print(
        "Streams dirigidos publicados sin renovar otros canales: "
        + ", ".join(plan.channel_ids)
    )


def merge_epg_xml(
    existing: bytes,
    replacement: bytes,
    target_ids: set[str] | frozenset[str],
) -> bytes:
    """Replace only target channels/programmes and preserve the rest."""
    existing_root = ET.fromstring(existing)
    replacement_root = ET.fromstring(replacement)
    if existing_root.tag != "tv" or replacement_root.tag != "tv":
        raise ValueError("ambos documentos EPG deben tener raiz <tv>")
    targets = set(target_ids)
    replacement_channels = {
        element.get("id", ""): element
        for element in replacement_root.findall("channel")
        if element.get("id", "") in targets
    }
    missing = sorted(targets - set(replacement_channels))
    if missing:
        raise ValueError("la EPG dirigida no devolvio canales: " + ", ".join(missing))

    for element in list(existing_root.findall("channel")):
        if element.get("id", "") in targets:
            existing_root.remove(element)
    for element in list(existing_root.findall("programme")):
        if element.get("channel", "") in targets:
            existing_root.remove(element)

    # Un build dirigido solo conoce a los canales pedidos: no debe pisar los metadatos
    # globales de la guía publicada (recuentos de descripciones, próximo refresco,
    # alcance...). Se renueva la hora de generación y se agregan atributos nuevos; el
    # plazo global ya calculado (``data-next-refresh-at``) se conserva como antes.
    for key, value in replacement_root.attrib.items():
        if key == "data-generated-at" or key not in existing_root.attrib:
            existing_root.set(key, value)

    insertion_index = next(
        (
            index
            for index, element in enumerate(list(existing_root))
            if element.tag == "programme"
        ),
        len(list(existing_root)),
    )
    for channel_id in sorted(targets):
        existing_root.insert(insertion_index, copy.deepcopy(replacement_channels[channel_id]))
        insertion_index += 1
    for programme in replacement_root.findall("programme"):
        if programme.get("channel", "") in targets:
            existing_root.append(copy.deepcopy(programme))

    ET.indent(existing_root, space="  ")
    return ET.tostring(existing_root, encoding="utf-8", xml_declaration=True) + b"\n"


def _apply_epg_manifest(after: dict[str, str], channel_ids: set[str]) -> None:
    text = after.get("epg-overrides.json")
    if not text:
        return
    entries = _manifest_entries(text, path="epg-overrides.json")
    for channel_id in channel_ids:
        entry = entries.get(channel_id, {})
        source = entry.get("source")
        source_id = entry.get("source_id") or entry.get("sourceId")
        if not source or not source_id:
            continue
        update_m3u.EPG_PROGRAMME_SOURCES[channel_id] = (source, source_id)


def _epg_subset(document: bytes, target_ids: set[str]) -> bytes:
    root = ET.fromstring(document)
    if root.tag != "tv":
        raise ValueError("la EPG debe tener raiz <tv>")
    subset = ET.Element("tv", root.attrib)
    for channel in root.findall("channel"):
        if channel.get("id", "") in target_ids:
            subset.append(copy.deepcopy(channel))
    missing = sorted(
        target_ids
        - {
            channel.get("id", "")
            for channel in subset.findall("channel")
        }
    )
    if missing:
        raise ValueError("la EPG no contiene canales: " + ", ".join(missing))
    for programme in root.findall("programme"):
        if programme.get("channel", "") in target_ids:
            subset.append(copy.deepcopy(programme))
    ET.indent(subset, space="  ")
    return ET.tostring(subset, encoding="utf-8", xml_declaration=True) + b"\n"


def _epg_target_last_stop(root: ET.Element, channel_id: str) -> datetime | None:
    latest: datetime | None = None
    for programme in root.findall("programme"):
        if programme.get("channel", "") != channel_id:
            continue
        try:
            stop = update_m3u.xmltv_datetime(programme.get("stop", ""))
        except ValueError:
            continue
        if latest is None or stop > latest:
            latest = stop
    return latest


def refresh_epg_index_targets(document: bytes, target_ids: set[str]) -> bool:
    """Actualiza en ``epg/indice.json`` solo las entradas de los canales dirigidos.

    El índice que usan el editor y el despachador sale del release ``datos``; una
    publicación dirigida cambia el fragmento (y el tar del estado) sin unir toda la guía,
    así que aquí se refresca solo la entrada de cada canal tocado. Si no hay índice o no
    existe la entrada, no se inventa: la próxima unión completa lo arma.
    """
    index_path = PROJECT_ROOT / "epg" / "indice.json"
    if not index_path.is_file():
        return False
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(index, dict) or not isinstance(index.get("channels"), list):
        return False
    root = ET.fromstring(document)
    elements = {
        element.get("id", ""): element for element in root.findall("channel")
    }
    changed = False
    for entry in index["channels"]:
        if not isinstance(entry, dict):
            continue
        channel_id = str(entry.get("id", ""))
        if channel_id not in target_ids:
            continue
        element = elements.get(channel_id)
        last_stop = _epg_target_last_stop(root, channel_id)
        values = {
            "guideSource": (
                element.get("data-guide-source", "") if element is not None else ""
            ),
            "manual": bool(
                element is not None and element.get("data-manual") == "true"
            ),
            "lastStop": (
                last_stop.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
                if last_stop is not None
                else None
            ),
        }
        for key, value in values.items():
            if entry.get(key) != value:
                entry[key] = value
                changed = True
    if not changed:
        return False
    index["generatedAt"] = (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    index_path.write_text(
        json.dumps(index, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return True


def _persist_epg_manual_overrides(replacement: bytes, target_ids: set[str]) -> None:
    if EPG_MANUAL_OVERRIDES_PATH.exists():
        existing = EPG_MANUAL_OVERRIDES_PATH.read_bytes()
    else:
        existing = b'<?xml version="1.0" encoding="utf-8"?>\n<tv />\n'
    merged = merge_epg_xml(existing, replacement, target_ids)
    EPG_MANUAL_OVERRIDES_PATH.write_bytes(merged)


def _epg_target_scope(channel_ids: set[str]) -> tuple[set[str], set[str]]:
    """Return main-playlist and managed optional targets; reject catalog-only rows."""
    if not channel_ids:
        raise RuntimeError("EPG dirigida: no se especificaron canales objetivo")
    main_channels = update_m3u.main_playlist_channels()
    main_ids = {channel.tvg_id for channel in main_channels if channel.tvg_id}
    _scope_channels, scope_ids = update_m3u.epg_scope_channels()
    outside_scope = channel_ids - scope_ids
    if outside_scope:
        raise RuntimeError(
            "EPG dirigida: canales fuera del alcance publicado (Lista 1 + "
            "seleccion gestionada): " + ", ".join(sorted(outside_scope))
        )
    return channel_ids & main_ids, channel_ids - main_ids


def _validate_targeted_epg(
    document: bytes,
    target_ids: set[str],
    main_target_ids: set[str],
    optional_target_ids: set[str],
) -> None:
    """Validate only the refreshed channels, using the runner's horizons.

    The canonical channel catalog also contains inactive rows and is not the
    expected scope of the published EPG. Validating it here made every
    targeted update fail on unrelated catalog-only channels.
    """
    update_m3u.epg_status_from_xml(
        _epg_subset(document, target_ids),
        target_ids,
        now=datetime.now(timezone.utc),
        minimum_future=update_m3u.EPG_NON_MAIN_MINIMUM_FUTURE,
        allow_empty_ids=update_m3u.EPG_ALLOWED_EMPTY_IDS | optional_target_ids,
        minimum_future_by_channel={
            # TVN3 solo tiene el nowplaying de Zapping (~2–5 h) desde GitHub; se le exige
            # una hora real por delante en vez del mínimo general de 12 h.
            channel_id: (
                TVN3_MINIMUM_FUTURE
                if channel_id == TVN3_CHANNEL_ID
                else update_m3u.EPG_MAIN_MINIMUM_FUTURE
            )
            for channel_id in main_target_ids
        },
    )


def apply_epg(
    plan: change_plan.ChangePlan,
    after: dict[str, str],
) -> None:
    if not EPG_PATH.exists():
        raise RuntimeError("no existe epg.xml para hacer una actualizacion parcial")
    target_ids = set(plan.channel_ids)
    main_target_ids, optional_target_ids = _epg_target_scope(target_ids)
    catalog_lines = (PROJECT_ROOT / "channel-catalog.m3u").read_text(
        encoding="utf-8-sig"
    ).splitlines()
    catalog_channels = update_m3u.parse_channels(catalog_lines)
    selected = [channel for channel in catalog_channels if channel.tvg_id in target_ids]
    if len(selected) != len(target_ids):
        missing = sorted(target_ids - {channel.tvg_id for channel in selected})
        raise RuntimeError("EPG dirigida: faltan canales: " + ", ".join(missing))
    # epg.xml + epg-2.xml juntos: un canal de Lista 2 vive en epg-2.xml (2026-10-21).
    existing = update_m3u.read_combined_epg()
    status: dict | None = None
    if "epg.xml" in plan.changed_files and "epg.xml" in after:
        replacement = _epg_subset(
            after["epg.xml"].encode("utf-8"),
            target_ids,
        )
        _persist_epg_manual_overrides(replacement, target_ids)
    else:
        _apply_epg_manifest(after, target_ids)
        temporary = EPG_PATH.with_name(".epg-targeted.xml")
        temporary.write_bytes(existing)
        try:
            status = update_m3u.refresh_epg_targets(
                selected,
                output_path=temporary,
                main_target_ids=main_target_ids,
                optional_target_ids=optional_target_ids,
            )
            replacement = temporary.read_bytes()
        finally:
            temporary.unlink(missing_ok=True)
            temporary.with_suffix(".xml.tmp").unlink(missing_ok=True)
        if isinstance(status, dict) and status.get("preserved"):
            # Conservar la guía publicada no exime de comprobar que siga cubriendo el
            # horizonte exigido: si ya está vencida, la corrida debe avisar igual.
            _validate_targeted_epg(
                existing, target_ids, main_target_ids, optional_target_ids
            )
            print(
                "EPG dirigida: se conserva la guia publicada por fallo de fuente: "
                + ", ".join(sorted(target_ids))
            )
            return
        if target_ids == {TVN3_CHANNEL_ID} and isinstance(status, dict):
            source = (status.get("guide_sources") or {}).get(TVN3_CHANNEL_ID)
            if source in {
                None,
                "",
                "pendiente",
                update_m3u.PUBLISHED_EPG_FALLBACK_SOURCE,
            }:
                # Sin Zapping ni Claro no se republica la guía vieja como si fuera nueva;
                # si ya no cubre el mínimo, la validación falla para que el runner avise.
                _validate_targeted_epg(
                    existing, target_ids, main_target_ids, optional_target_ids
                )
                print(
                    "TVN3: Zapping/Claro no aportaron parrilla nueva; "
                    "se conserva la guia publicada."
                )
                return
    merged = merge_epg_xml(existing, replacement, target_ids)
    _validate_targeted_epg(
        merged,
        target_ids,
        main_target_ids,
        optional_target_ids,
    )
    update_m3u.write_split_epg(merged)
    # Guía por canal (2026-10-12): el cambio dirigido también queda en el fragmento de cada
    # canal; si no, la próxima unión lo pisaría con la guía anterior.
    fragments = update_m3u.epg_fragments.split_epg(merged)
    for channel_id in target_ids:
        if channel_id in fragments:
            update_m3u.epg_fragments.write_fragment(
                update_m3u.EPG_FRAGMENTS_DIR, channel_id, fragments[channel_id]
            )
    try:
        refresh_epg_index_targets(merged, target_ids)
    except Exception as error:  # noqa: BLE001 (el indice no bloquea la guia)
        print(f"AVISO: no se pudo actualizar epg/indice.json: {error}", file=sys.stderr)
    print(
        "EPG dirigida publicada sin reconstruir otros canales: "
        + ", ".join(sorted(target_ids))
    )


def execute(plan: change_plan.ChangePlan, before: dict[str, str], after: dict[str, str]) -> int:
    if plan.kind is change_plan.ChangeKind.NOOP:
        print("Sin artefactos publicos dirigidos; no se ejecuta ningun actualizador.")
        return 0
    if plan.kind is change_plan.ChangeKind.FULL:
        # A broad commit still may contain an individually understandable
        # stream/order/logo edit. Record that intent before deferring the
        # expensive maintenance run, so the next full runner cannot erase it.
        try:
            stream_probe = change_plan.ChangePlan(
                change_plan.ChangeKind.STREAM,
                changed_files=plan.changed_files,
            )
            stream_updates = _collect_stream_urls(stream_probe, before, after)
            if stream_updates:
                persist_stream_overrides(stream_updates, after)
            persist_presentation_overrides(plan, before, after)
        except change_plan.ChangePlanError as error:
            print(f"Aviso: no se pudo persistir una intencion dirigida: {error}")
        print(
            "Cambio amplio diferido a la proxima ventana completa: " + plan.reason
        )
        return 0
    if plan.kind is change_plan.ChangeKind.PRESENTATION:
        apply_presentation(plan, before, after)
    elif plan.kind is change_plan.ChangeKind.STREAM:
        apply_stream(plan, before, after)
    elif plan.kind is change_plan.ChangeKind.EPG:
        apply_epg(plan, after)
    else:  # pragma: no cover - enum exhaustiveness guard
        raise RuntimeError(f"tipo de cambio desconocido: {plan.kind}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Aplica cambios dirigidos sin mantenimiento completo.")
    parser.add_argument("--base", help="SHA base del push de GitHub")
    parser.add_argument(
        "--mode",
        choices=("auto", "presentation", "stream", "epg"),
        default="auto",
    )
    parser.add_argument("--channel-ids", nargs="*", default=[])
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.mode == "auto":
        if not args.base:
            raise SystemExit("--base es obligatorio en modo auto")
        plan, before, after = repository_plan(args.base)
    else:
        paths = [
            "stream-overrides.json" if args.mode == "stream" else "epg-overrides.json"
        ]
        if args.mode == "presentation":
            paths = ["presentation"]
        elif args.mode == "stream":
            paths = []
        ids = tuple(sorted(set(args.channel_ids)))
        kind = change_plan.ChangeKind(args.mode)
        plan = change_plan.ChangePlan(kind, channel_ids=ids, changed_files=tuple(paths))
        before, after = {}, {}
    print(json.dumps(plan.as_dict(), ensure_ascii=False, indent=2))
    return execute(plan, before, after)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (change_plan.ChangePlanError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
