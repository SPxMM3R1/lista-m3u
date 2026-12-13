#!/usr/bin/env python3
"""Suma a backups.json los informes de señales que sube la TV (VibeM3U 0.7.04, 2026-12-13).

Pedido del usuario: «Haz solo la primera» (que la tele mida). GitHub mide los respaldos desde
EE. UU. y muchos paneles solo abren desde Chile; la TV cuenta por día y por URL cuántas veces abrió
cada versión, cuántas falló, cuánto tardó hasta la imagen y los cortes, y sube cada día cerrado a
``data/tv-reports/<día>-<sufijo>.json``. Este script:

- empareja cada URL con la principal publicada o con una copia (``backups`` o ``papelera``) de
  ``backups.json``; las que no son de ningún canal con respaldos se ignoran;
- guarda en la principal ``principal_tv`` y en la copia ``tv``: ``{"dias": {fecha: {abre, falla,
  ms, cortes}}}`` con las últimas ``TV_DAYS`` fechas (dos TV o dos informes del mismo día se suman);
- borra los informes procesados (``--keep`` los deja, para pruebas).

``tv`` vive fuera de ``quality`` porque la medición diaria reescribe ``quality`` entera. El
ranking (``scripts/backup_ranking.py``) lo usa: lo que abre en la TV no va a la papelera aunque
GitHub no lo abra, y lo que solo falla en la TV pierde puntos.

Uso: python scripts/apply_tv_reports.py [--keep]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import measure_backup_quality  # noqa: E402

REPORTS_DIR = ROOT / "data" / "tv-reports"
BACKUPS_PATH = ROOT / "backups.json"
STREAMS_PATH = ROOT / "stream-overrides.json"
TV_DAYS = 7
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def url_index(backups: dict, principal_urls: dict[str, str]) -> dict[str, tuple[str, dict | None]]:
    """URL → (clave del canal, copia o None si es la principal)."""
    index: dict[str, tuple[str, dict | None]] = {}
    for key, entry in backups.get("channels", {}).items():
        if principal_urls.get(key):
            index.setdefault(principal_urls[key], (key, None))
        for copy in entry.get("backups", []) + entry.get("papelera", []):
            if copy.get("url"):
                index.setdefault(copy["url"], (key, copy))
    return index


def merge_day(target: dict, day: str, value: dict) -> None:
    days = target.setdefault("dias", {})
    previous = days.get(day) or {}
    opened = int(previous.get("abre") or 0) + int(value.get("abre") or 0)
    ms_total = (int(previous.get("ms") or 0) * int(previous.get("abre") or 0)
                + int(value.get("ms") or 0) * int(value.get("abre") or 0))
    merged = {
        "abre": opened,
        "falla": int(previous.get("falla") or 0) + int(value.get("falla") or 0),
        "cortes": int(previous.get("cortes") or 0) + int(value.get("cortes") or 0),
    }
    if opened:
        merged["ms"] = round(ms_total / opened)
    days[day] = merged
    for old in sorted(days)[:-TV_DAYS]:
        del days[old]


def apply(backups: dict, reports: list[dict], principal_urls: dict[str, str]) -> int:
    """Suma los informes; devuelve cuántas señales se emparejaron."""
    index = url_index(backups, principal_urls)
    matched = 0
    for report in reports:
        day = str(report.get("fecha") or "")
        if not DAY.match(day):
            continue
        for url, value in (report.get("senales") or {}).items():
            if not isinstance(value, dict) or url not in index:
                continue
            key, copy = index[url]
            entry = backups["channels"][key]
            target = copy.setdefault("tv", {}) if copy is not None else entry.setdefault("principal_tv", {})
            merge_day(target, day, value)
            matched += 1
    return matched


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", action="store_true", help="no borrar los informes procesados")
    args = parser.parse_args()
    files = sorted(REPORTS_DIR.glob("*.json")) if REPORTS_DIR.is_dir() else []
    if not files:
        print("Sin informes de la TV.")
        return 0
    reports = []
    for path in files:
        try:
            reports.append(read_json(path))
        except (OSError, ValueError):
            print(f"  [--] {path.name}: no es JSON; se descarta")
    backups = read_json(BACKUPS_PATH)
    streams = read_json(STREAMS_PATH) if STREAMS_PATH.is_file() else {}
    urls = measure_backup_quality.published_principal_urls(streams=streams)
    matched = apply(backups, reports, urls)
    backups.setdefault("fields", {})["principal_tv / backups[].tv"] = (
        "Informe de la TV (VibeM3U 0.7.04, scripts/apply_tv_reports.py): por fecha, cuántas veces abrió "
        "(abre) y falló (falla) esa versión en la TV del usuario, ms promedio hasta la imagen y cortes; "
        "últimas 7 fechas. Lo que abre en la TV no va a la papelera; lo que solo falla en la TV baja.")
    measure_backup_quality.write(backups)
    if not args.keep:
        for path in files:
            path.unlink()
    print(f"Informes de la TV: {len(files)} archivos, {matched} señales sumadas a backups.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
