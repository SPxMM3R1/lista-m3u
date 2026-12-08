#!/usr/bin/env python3
"""Restaura un canal recuperable desde data/canales-recuperables.json.

Solo cambia un canal por vez. El workflow lo llama después de validar la URL
dos veces; también se puede usar a mano:

    python scripts/restaurar_canal.py --tvg-id XITE80sFlashback.us --url URL
    python scripts/restaurar_canal.py ... --dry-run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / "data" / "channel-editor-layout.json"
REGISTRY = ROOT / "data" / "canales-recuperables.json"
OVERRIDES = ROOT / "presentation-overrides.json"
STREAM_OVERRIDES = ROOT / "stream-overrides.json"
LISTS = ("m3u.m3u", "1.m3u")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_layout(layout: dict) -> None:
    content = {
        "schemaVersion": layout.get("schemaVersion"),
        "excludedM3u": layout.get("excludedM3u", []),
        "channels": layout.get("channels", []),
    }
    digest = hashlib.sha256(
        json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    layout["approval"] = {"source": "chat", "sha256": digest}
    LAYOUT.write_text(
        json.dumps(layout, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_overrides(overrides: dict) -> None:
    OVERRIDES.write_bytes(
        (json.dumps(overrides, ensure_ascii=False, indent=2) + "\n")
        .replace("\n", "\r\n")
        .encode("utf-8")
    )


def m3u_entry(entry: dict, url: str) -> str:
    logo = entry.get("logo") or "logos/xite.svg"
    if not logo.startswith("http"):
        logo = f"https://raw.githubusercontent.com/SPxMM3R1/lista-m3u/main/{logo}"
    name = entry.get("display_name") or entry.get("source_name") or entry["tvg_id"]
    source = entry.get("source_name") or name
    group = entry.get("group") or "Música"
    return (
        f'#EXTINF:-1 tvg-id="{entry["tvg_id"]}" tvg-name="{source}" '
        f'group-title="{group}" tvg-logo="{logo}",{name}\n{url}'
    )


def insert_m3u(path: Path, entry: dict, url: str, predecessor: str | None) -> None:
    text = path.read_text(encoding="utf-8-sig")
    lines = text.rstrip("\n").splitlines()
    block = m3u_entry(entry, url).splitlines()
    # Si ya está, reemplaza su URL.
    for index, line in enumerate(lines):
        if line.startswith("#EXTINF") and f'tvg-id="{entry["tvg_id"]}"' in line:
            if index + 1 < len(lines) and lines[index + 1].startswith("http"):
                lines[index + 1] = url
            else:
                lines[index + 1:index + 1] = [url]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return
    # Insertar después del predecesor para conservar el orden de Lista 1.
    if predecessor:
        for index, line in enumerate(lines):
            if line.startswith("#EXTINF") and f'tvg-id="{predecessor}"' in line:
                at = index + 1
                while at < len(lines) and not lines[at].startswith("http"):
                    at += 1
                lines[at + 1:at + 1] = block
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return
    lines.extend(block)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def insert_order(overrides: dict, tvg_id: str, predecessor: str | None) -> None:
    for key in ("1.m3u", "m3u.m3u"):
        order = overrides.setdefault("orders", {}).setdefault(key, [])
        if tvg_id in order:
            order.remove(tvg_id)
        if predecessor and predecessor in order:
            order.insert(order.index(predecessor) + 1, tvg_id)
        else:
            order.append(tvg_id)


def restore(tvg_id: str, url: str, dry_run: bool = False) -> bool:
    layout = read_json(LAYOUT)
    registry = read_json(REGISTRY)
    overrides = read_json(OVERRIDES)

    entry = next(
        (item for item in registry.get("channels", []) if item.get("tvg_id") == tvg_id),
        None,
    )
    if not entry:
        print(f"{tvg_id}: no está en canales-recuperables.json", file=sys.stderr)
        return False
    if "xite-rakuten.amagi.tv" in url or "hardcoremedia" in url:
        print(f"{tvg_id}: URL genérica/con credenciales rechazada", file=sys.stderr)
        return False

    rows = [row for row in layout.get("channels", []) if row.get("state") == "active"]
    row = next(
        (row for row in layout.get("channels", []) if row.get("tvgId") == tvg_id),
        None,
    )
    if not row:
        print(f"{tvg_id}: no tiene fila en el layout", file=sys.stderr)
        return False

    # Predecesor activo en Lista 1, mirando la posición original en el layout.
    predecessor = None
    layout_index = layout["channels"].index(row)
    for previous in reversed(layout["channels"][:layout_index]):
        if previous.get("state") == "active" and previous.get("sourceList") == "1.m3u":
            predecessor = previous.get("tvgId")
            break

    row["state"] = "active"
    row["sourceList"] = "1.m3u"
    if not row.get("number"):
        row["number"] = max((item.get("number") or 0) for item in rows) + 1
    if not row.get("order"):
        row["order"] = max((item.get("order") or 0) for item in rows) + 1

    excluded = layout.setdefault("excludedM3u", [])
    layout["excludedM3u"] = [item for item in excluded if item != tvg_id]
    manifest_excluded = overrides.setdefault("excluded_m3u", [])
    overrides["excluded_m3u"] = [item for item in manifest_excluded if item != tvg_id]
    insert_order(overrides, tvg_id, predecessor)
    stream = read_json(STREAM_OVERRIDES)
    stream.setdefault("channels", {})[tvg_id] = {
        "url": url,
        "reason": "restaurado por búsqueda XITE",
    }

    print(f"{tvg_id}: {entry.get('display_name')} -> {url}")
    if dry_run:
        return True

    registry["channels"] = [
        item for item in registry.get("channels", []) if item.get("tvg_id") != tvg_id
    ]
    registry["updated"] = "2026-12-07"
    write_layout(layout)
    write_overrides(overrides)
    STREAM_OVERRIDES.write_text(
        json.dumps(stream, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    REGISTRY.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    for name in LISTS:
        insert_m3u(ROOT / name, entry, url, predecessor)
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_app_layout.py")],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tvg-id", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return 0 if restore(args.tvg_id, args.url, args.dry_run) else 1


if __name__ == "__main__":
    raise SystemExit(main())
