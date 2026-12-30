#!/usr/bin/env python3
"""Suma los informes cifrados de la TV al resumen cifrado (VibeM3U 0.7.04, 2026-12-13).

Pedidos del usuario: «Haz solo la primera» (que la tele mida) y «Haz que la info vaya
encriptada». La TV cuenta por día y por URL cuántas veces abrió cada versión, cuántas falló, ms
hasta la imagen y cortes; cifra el día cerrado con la llave pública y lo sube a
``data/tv-reports/<al azar>.json``. Este script (en Actions, con ``TV_REPORTS_PRIVATE_KEY``):

- descifra los informes y el resumen ``data/tv-stats.enc.json``;
- suma por URL (``{"urls": {url: {"dias": {fecha: {abre, falla, ms, cortes, visto}}}}}``; ``visto`` =
  segundos vistos, desde la app que lo informa, 2026-12-23), deja las
  últimas ``TV_DAYS`` fechas y solo URL de ``backups.json`` (principal publicada o copia);
- vuelve a cifrar el resumen y borra los informes procesados.

Nada de esto queda en claro en el repo público: ``backups.json`` no lleva datos de la TV y el
ranking los carga al vuelo (``load_tv_into``) en la medición diaria.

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

import tv_crypto  # noqa: E402

REPORTS_DIR = ROOT / "data" / "tv-reports"
STATS_PATH = ROOT / "data" / "tv-stats.enc.json"
BACKUPS_PATH = ROOT / "backups.json"
STREAMS_PATH = ROOT / "stream-overrides.json"
TV_DAYS = 7
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def known_urls(backups: dict, principal_urls: dict[str, str]) -> set[str]:
    urls = {url for key, url in principal_urls.items() if key in backups.get("channels", {}) and url}
    for entry in backups.get("channels", {}).values():
        for copy in entry.get("backups", []) + entry.get("papelera", []):
            if copy.get("url"):
                urls.add(copy["url"])
    return urls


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
    # 2026-12-23: segundos vistos (app nueva); sin ellos los cortes no se pueden pasar a «por hora».
    if "visto" in previous or "visto" in value:
        merged["visto"] = int(previous.get("visto") or 0) + int(value.get("visto") or 0)
    if opened:
        merged["ms"] = round(ms_total / opened)
    days[day] = merged
    for old in sorted(days)[:-TV_DAYS]:
        del days[old]


def apply(stats: dict, reports: list[dict], urls: set[str]) -> int:
    """Suma los informes (ya descifrados) al resumen; devuelve cuántas señales sumó."""
    table = stats.setdefault("urls", {})
    matched = 0
    for report in reports:
        day = str(report.get("fecha") or "")
        if not DAY.match(day):
            continue
        for url, value in (report.get("senales") or {}).items():
            if isinstance(value, dict) and url in urls:
                merge_day(table.setdefault(url, {}), day, value)
                matched += 1
    # Lo que ya no es de ningún canal con respaldos se olvida.
    for url in [url for url in table if url not in urls]:
        del table[url]
    return matched


def load_stats(private_pem: bytes, stats_path: Path | None = None) -> dict:
    path = Path(stats_path) if stats_path is not None else STATS_PATH
    if not path.is_file():
        return {"urls": {}}
    return tv_crypto.decrypt(read_json(path), private_pem)


def load_tv_into(backups: dict, principal_urls: dict[str, str],
                 private_pem: bytes | None = None, stats_path: Path | None = None) -> int:
    """Pone al vuelo `principal_tv` / `tv` en las entradas para el ranking (no se guardan:
    `strip_tv` los quita antes de escribir backups.json). Sin llave o sin resumen, nada."""
    private_pem = private_pem or tv_crypto.private_key_from_env()
    path = Path(stats_path) if stats_path is not None else STATS_PATH
    if not private_pem or not path.is_file() or not tv_crypto.available():
        return 0
    table = load_stats(private_pem, path).get("urls", {})
    count = 0
    for key, entry in backups.get("channels", {}).items():
        if principal_urls.get(key) in table:
            entry["principal_tv"] = table[principal_urls[key]]
            count += 1
        for copy in entry.get("backups", []) + entry.get("papelera", []):
            if copy.get("url") in table:
                copy["tv"] = table[copy["url"]]
                count += 1
    return count


def strip_tv(backups: dict) -> None:
    for entry in backups.get("channels", {}).values():
        entry.pop("principal_tv", None)
        for copy in entry.get("backups", []) + entry.get("papelera", []):
            copy.pop("tv", None)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", action="store_true", help="no borrar los informes procesados")
    args = parser.parse_args()
    files = sorted(REPORTS_DIR.glob("*.json")) if REPORTS_DIR.is_dir() else []
    if not files:
        print("Sin informes de la TV.")
        return 0
    private_pem = tv_crypto.private_key_from_env()
    if not private_pem:
        print(f"Falta el secreto {tv_crypto.SECRET_ENV}: los informes esperan.")
        return 1
    import measure_backup_quality  # noqa: E402 (solo aquí: trae los medidores)
    reports = []
    for path in files:
        try:
            reports.append(tv_crypto.decrypt(read_json(path), private_pem))
        except Exception as error:  # noqa: BLE001 - un informe roto no frena los demás
            print(f"  [--] {path.name}: no se pudo descifrar ({type(error).__name__}); se descarta")
    backups = read_json(BACKUPS_PATH)
    streams = read_json(STREAMS_PATH) if STREAMS_PATH.is_file() else {}
    urls = known_urls(backups, measure_backup_quality.published_principal_urls(streams=streams))
    stats = load_stats(private_pem)
    matched = apply(stats, reports, urls)
    STATS_PATH.write_text(json.dumps(tv_crypto.encrypt(stats), indent=1) + "\n", encoding="utf-8")
    if not args.keep:
        for path in files:
            path.unlink()
    print(f"Informes de la TV: {len(files)} archivos, {matched} señales sumadas (resumen cifrado)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
