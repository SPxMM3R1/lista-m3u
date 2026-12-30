#!/usr/bin/env python3
"""Verifica que la principal publicada sea la mejor medida y que todo esté alineado (2026-12-30).

Se corre antes de publicar (con el artefacto de medición de la corrida) y después de publicar
(sobre una copia de los archivos de ``origin/main``). Comprueba:

- que ninguna copia elegible supere a la principal por el margen de evidencia de
  ``scripts/backup_ranking.py`` (con las excepciones declaradas: pin manual, ``orden_fijo``,
  regla ESPN, falla única, principal sin medición o sin URL directa);
- que la URL publicada como principal sea una de las medidas para ese canal en esta corrida
  (manifiesto de ``calidad.json``), si se entrega el artefacto;
- que ``stream-overrides.json`` y la lista publicada coincidan en la URL principal: si el
  ``targeted_update.py`` de la publicación falló, esto lo detecta;
- que no haya quedado sin ordenar un canal cuya medición quedó desactualizada (se declara con
  ``--stale`` y queda como excepción visible).

Uso: python scripts/verify_backup_principals.py --artifact "$RUNNER_TEMP/calidad.json" \
        --stale "$RUNNER_TEMP/estancados.txt"
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import backup_ranking  # noqa: E402
import measure_backup_quality  # noqa: E402


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verify(root: Path = ROOT, artifact: Path | None = None, stale_file: Path | None = None,
           *, use_tv: bool = True) -> dict:
    """Devuelve el informe de auditoría; ``violaciones`` vacía significa que está todo bien."""
    root = Path(root)
    backups = _read_json(root / "backups.json")
    streams = _read_json(root / "stream-overrides.json")
    listed = measure_backup_quality.published_principal_urls(
        (root / "m3u.m3u", root / "m3u-externa.m3u"))
    effective = measure_backup_quality.published_principal_urls(
        (root / "m3u.m3u", root / "m3u-externa.m3u"), streams=streams)

    manifest = None
    if artifact is not None:
        saved = _read_json(Path(artifact))
        manifest = saved.get("manifest")
        if not manifest:
            return {"revisados": 0, "cerca": [], "excepciones": [],
                    "violaciones": [{"canal": "", "nombre": "",
                                     "motivo": "el artefacto de medición no trae manifiesto de URLs"}],
                    "tv": 0}

    skipped: set[str] = set()
    if stale_file is not None and Path(stale_file).is_file():
        skipped = {line.strip() for line in Path(stale_file).read_text(encoding="utf-8").splitlines()
                   if line.strip()}

    tv_loaded = 0
    if use_tv:
        try:
            import apply_tv_reports
            tv_loaded = apply_tv_reports.load_tv_into(
                backups, effective, stats_path=root / "data" / "tv-stats.enc.json")
        except Exception as error:  # noqa: BLE001 - sin TV se puede auditar igual
            print(f"Aviso: no se cargó el informe de la TV ({type(error).__name__}); "
                  "se audita sin los datos de la casa", flush=True)

    report = backup_ranking.audit_principals(
        backups, effective, manifest=manifest, skipped=skipped)
    report["tv"] = tv_loaded
    # La lista publicada y stream-overrides.json tienen que decir lo mismo. Si targeted_update.py
    # no actualizó las listas, `effective` tendría la URL nueva pero la lista la vieja.
    for key, url in effective.items():
        if listed.get(key) != url:
            report["violaciones"].append({
                "canal": key,
                "nombre": (backups.get("channels", {}).get(key) or {}).get("display_name", key),
                "motivo": "stream-overrides.json no coincide con la lista publicada",
                "lista": listed.get(key), "override": url,
            })
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=str(ROOT),
                        help="carpeta con backups.json, stream-overrides.json y las listas")
    parser.add_argument("--artifact", help="calidad.json de la corrida (con el manifiesto de URLs)")
    parser.add_argument("--stale", help="archivo con los tvg-id no ordenados por medición desactualizada")
    parser.add_argument("--no-tv", action="store_true", help="no cargar el informe cifrado de la TV")
    args = parser.parse_args()
    report = verify(Path(args.root), Path(args.artifact) if args.artifact else None,
                    Path(args.stale) if args.stale else None, use_tv=not args.no_tv)
    reasons = Counter(item["motivo"] for item in report["excepciones"])
    print(f"Auditoría de principales: {report['revisados']} revisadas, "
          f"{len(report['violaciones'])} violación(es), {len(report['cerca'])} diferencia(s) "
          f"chica(s) sin cambiar, {len(report['excepciones'])} excepción(es)"
          + (f" (TV: {report['tv']} señales)" if report.get("tv") else ""), flush=True)
    for reason, count in sorted(reasons.items()):
        print(f"  excepción: {reason} ({count})", flush=True)
    for item in report["cerca"]:
        print(f"  cerca: {item['nombre']} — copia {item['copia_tvg_id']} "
              f"({item['copia']} vs {item['principal']}, margen {item['margen']})", flush=True)
    for item in report["violaciones"]:
        print(f"VIOLACIÓN: {item.get('nombre')} ({item.get('canal')}): {item['motivo']}", flush=True)
        extras = [f"{key}={value}" for key, value in item.items()
                  if key not in {"nombre", "canal", "motivo"}]
        if extras:
            print("  " + "; ".join(extras), flush=True)
    return 1 if report["violaciones"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
