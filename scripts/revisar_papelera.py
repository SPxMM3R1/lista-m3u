#!/usr/bin/env python3
"""Revisión semanal de la papelera: busca clones candidatos que recuperaron salud.

Revisa todas las papeleras del repo:
  - ``backups.json`` → ``channels[*].papelera`` (copias que salieron de los respaldos).
  - ``data/lista2-nuevas-papelera.m3u`` (canales sacados del bloque de nuevas).
  - filas ``state == "deleted"`` del layout, resolviendo su URL en ``channel-catalog.m3u``.
  - ``data/lista2-tvvoo-papelera.json`` (se cuenta, hoy sin URLs).

Empareja por nombre normalizado (sin tildes, signos, calidades ni coletillas) contra los
canales activos de Lista 1/2 y los dueños de respaldos de ``backups.json``. Descarta URLs
que ya están activas o ya son respaldo vigente, deduplica por URL y prueba cada candidato
con ffprobe (unos 2 s decodificados: «abre» = recuperó salud). Respeta un máximo de
conexiones por servidor. No restaura nada: entrega un reporte para revisar clones.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]

QUALITY_WORDS = re.compile(
    r"\b(hd|fhd|sd|uhd|4k|8k|1080p?|720p?|576p?|480p?|hevc|h265|h264|ac3|backup|"
    r"señal|senal|principal|opcion|opción)\b"
)
ATTR = re.compile(r'(\S+?)="([^"]*)"')


def normalize_name(text: str) -> str:
    """Clave corta para emparejar nombres de canal (sin tildes, signos ni calidades).

    Conserva los paréntesis de país/feed («Cartoon Network (Turkiye)» no es el canal
    latino); solo se quitan las palabras de calidad/estado y los corchetes de origen.
    """
    value = unicodedata.normalize("NFD", str(text or ""))
    value = "".join(char for char in value if not unicodedata.combining(char)).casefold()
    value = re.split(r"\s*\[ip|\s*\[geo|\s*\||\s*·|\s+-\s+", value)[0]
    value = QUALITY_WORDS.sub(" ", value)
    return re.sub(r"[^a-z0-9]+", "", value)


def parse_m3u(text: str) -> list[dict]:
    lines = text.splitlines()
    out: list[dict] = []
    for index, line in enumerate(lines):
        if not line.startswith("#EXTINF"):
            continue
        attrs = dict(ATTR.findall(line.split(",", 1)[0]))
        out.append({
            "name": line.rsplit(",", 1)[-1].strip(),
            "tvg_id": attrs.get("tvg-id", ""),
            "group": attrs.get("group-title", ""),
            "url": lines[index + 1].strip() if index + 1 < len(lines) else "",
        })
    return out


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def active_index(root: Path) -> tuple[dict[str, list[dict]], set[str], dict[str, list[str]]]:
    """Nombre normalizado → canales activos; URLs activas; dueños de respaldos."""
    names: dict[str, list[dict]] = defaultdict(list)
    urls: set[str] = set()
    for source in ("m3u.m3u", "2.m3u"):
        path = root / source
        if not path.is_file():
            continue
        for item in parse_m3u(path.read_text(encoding="utf-8")):
            names[normalize_name(item["name"])].append({
                "list": "Lista 1" if source == "m3u.m3u" else "Lista 2",
                "name": item["name"],
                "tvg_id": item["tvg_id"],
                "group": item["group"],
            })
            if item["url"]:
                urls.add(item["url"])
    backup_owners: dict[str, list[str]] = defaultdict(list)
    backups = load_json(root / "backups.json", {}).get("channels", {})
    for owner_id, entry in (backups.items() if isinstance(backups, dict) else []):
        if not isinstance(entry, dict):
            continue
        backup_owners[normalize_name(entry.get("display_name") or owner_id)].append(
            entry.get("display_name") or owner_id
        )
        for copy in entry.get("backups") or []:
            if isinstance(copy, dict) and copy.get("url"):
                urls.add(copy["url"])
    return names, urls, backup_owners


def collect_trash(root: Path, catalog_path: Path) -> tuple[list[dict], dict]:
    """Todas las entradas en papelera, con su origen y URL si existe."""
    entries: list[dict] = []
    counts: Counter = Counter()

    # 1) backups.json → papelera de cada canal (copias que alguna vez fueron respaldo).
    backups = load_json(root / "backups.json", {}).get("channels", {})
    for owner_id, entry in (backups.items() if isinstance(backups, dict) else []):
        if not isinstance(entry, dict):
            continue
        owner = entry.get("display_name") or owner_id
        for copy in entry.get("papelera") or []:
            if not isinstance(copy, dict):
                continue
            quality = copy.get("quality") if isinstance(copy.get("quality"), dict) else {}
            entries.append({
                "source": "backups.json",
                "owner": owner,
                "owner_id": owner_id,
                "name": copy.get("display_name") or owner,
                "url": copy.get("url") or "",
                "tvg_id": copy.get("tvg_id") or "",
                "motivo": copy.get("papelera_motivo") or "",
                "prior_ok": bool(quality.get("ok")),
                "prior_height": quality.get("height"),
            })
            counts["backups.json"] += 1

    # 2) bloque de nuevas en papelera.
    path = root / "data" / "lista2-nuevas-papelera.m3u"
    if path.is_file():
        for item in parse_m3u(path.read_text(encoding="utf-8")):
            entries.append({
                "source": "lista2-nuevas-papelera",
                "name": item["name"],
                "url": item["url"],
                "tvg_id": item["tvg_id"],
                "group": item["group"],
            })
            counts["lista2-nuevas-papelera"] += 1

    # 3) filas borradas del layout (URL en el catálogo canónico).
    catalog: dict[str, dict] = {}
    if catalog_path.is_file():
        catalog = {item["tvg_id"]: item for item in parse_m3u(catalog_path.read_text(encoding="utf-8"))
                   if item["tvg_id"]}
    layout = load_json(root / "data" / "channel-editor-layout.json", {})
    for row in layout.get("channels", []) if isinstance(layout, dict) else []:
        if not isinstance(row, dict) or row.get("state") != "deleted" or row.get("kind") != "m3u":
            continue
        tvg_id = row.get("tvgId") or ""
        item = catalog.get(tvg_id)
        if not item:
            continue
        entries.append({
            "source": f"layout-{row.get('sourceList') or '?'}",
            "name": row.get("displayName") or row.get("name") or item["name"],
            "url": item["url"],
            "tvg_id": tvg_id,
            "group": row.get("group") or item.get("group", ""),
        })
        counts["layout-deleted"] += 1

    # 4) papelera TvVoo de Lista 2 (hoy sin entradas con URL; se cuenta si aparece).
    tvvoo = root / "data" / "lista2-tvvoo-papelera.json"
    if tvvoo.is_file():
        payload = load_json(tvvoo, {})
        for item in payload.get("canales", []) if isinstance(payload, dict) else []:
            if isinstance(item, dict):
                counts["tvvoo-papelera"] += 1
                entries.append({
                    "source": "tvvoo-papelera",
                    "name": item.get("name") or item.get("displayName") or "",
                    "url": item.get("url") or "",
                    "tvg_id": item.get("tvgId") or item.get("catalogKey") or "",
                    "group": item.get("group") or "",
                })
    return entries, dict(counts)


def collect_candidates(root: Path, catalog_path: Path | None = None) -> tuple[list[dict], dict]:
    """Candidatos únicos (por URL) que por nombre coinciden con activos o respaldos."""
    catalog_path = catalog_path or root / "channel-catalog.m3u"
    entries, counts = collect_trash(root, catalog_path)
    active_names, used_urls, backup_owners = active_index(root)
    candidates: dict[str, dict] = {}
    skipped_no_url = 0
    for entry in entries:
        url = entry.get("url") or ""
        if not url.startswith(("http://", "https://")):
            skipped_no_url += 1
            continue
        if url in used_urls:
            continue
        key = normalize_name(entry["name"])
        matches: list[dict] = []
        if entry.get("source") == "backups.json":
            matches.append({"kind": "respaldo", "channel": entry.get("owner"),
                            "detail": f"Respaldo de {entry.get('owner')}"})
        for active in active_names.get(key, []):
            matches.append({"kind": "activo", "channel": active["name"],
                            "detail": f"{active['list']} · {active['name']}"})
        for owner in backup_owners.get(key, []):
            matches.append({"kind": "respaldo", "channel": owner,
                            "detail": f"Respaldo de {owner}"})
        if not matches:
            continue
        candidate = candidates.setdefault(url, {
            "url": url,
            "names": [],
            "sources": [],
            "motivos": [],
            "matches": [],
            "prior_ok": entry.get("prior_ok"),
            "prior_height": entry.get("prior_height"),
            "tvg_ids": [],
        })
        if entry["name"] not in candidate["names"]:
            candidate["names"].append(entry["name"])
        if entry["source"] not in candidate["sources"]:
            candidate["sources"].append(entry["source"])
        if entry.get("motivo") and entry["motivo"] not in candidate["motivos"]:
            candidate["motivos"].append(entry["motivo"])
        if entry.get("tvg_id") and entry["tvg_id"] not in candidate["tvg_ids"]:
            candidate["tvg_ids"].append(entry["tvg_id"])
        seen = {(m["kind"], m["channel"]) for m in candidate["matches"]}
        for match in matches:
            if (match["kind"], match["channel"]) not in seen:
                candidate["matches"].append(match)
                seen.add((match["kind"], match["channel"]))
    result = sorted(candidates.values(), key=lambda c: (c["matches"][0]["channel"].casefold(), c["url"]))
    summary = {
        "papeleras": counts,
        "entradas_totales": len(entries),
        "sin_url": skipped_no_url,
        "urls_ya_en_uso": sum(1 for e in entries if (e.get("url") or "").startswith(("http://", "https://"))
                              and e["url"] in used_urls),
        "candidatos": len(result),
    }
    return result, summary


def probe_url(url: str, timeout: float = 12.0) -> dict:
    """Abre la señal con ffprobe y decodifica ~1,5 s de video. «ok» = recuperó salud."""
    rw_timeout = max(1, int(min(timeout, 8) * 1_000_000))
    command = [
        "ffprobe", "-v", "error", "-user_agent", "Mozilla/5.0",
        "-rw_timeout", str(rw_timeout), "-select_streams", "v:0",
        "-read_intervals", "%+1.5",
        "-show_entries", "stream=width,height,avg_frame_rate:frame=pts_time",
        "-of", "json", url,
    ]
    started = time.monotonic()
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout + 3)
        payload = json.loads(completed.stdout or "{}")
    except (subprocess.TimeoutExpired, OSError, ValueError) as error:
        return {"ok": False, "error": type(error).__name__, "seconds": round(time.monotonic() - started, 1)}
    stream = next((item for item in payload.get("streams") or [] if isinstance(item, dict)), {})
    frames = payload.get("frames") or []
    fps = None
    if stream.get("avg_frame_rate") and stream["avg_frame_rate"] != "0/0":
        num, _, den = str(stream["avg_frame_rate"]).partition("/")
        try:
            fps = round(float(num) / float(den or 1), 2)
        except (ValueError, ZeroDivisionError):
            fps = None
    ok = bool(stream and len(frames) > 0)
    return {
        "ok": ok,
        "width": stream.get("width"),
        "height": stream.get("height"),
        "fps": fps,
        "frames": len(frames),
        "seconds": round(time.monotonic() - started, 1),
    }


def probe_candidates(candidates: list[dict], *, timeout: float = 12.0, workers: int = 24,
                     per_host: int = 2) -> list[dict]:
    """Prueba cada URL respetando un máximo de conexiones simultáneas por servidor."""
    semaphores: dict[str, threading.Semaphore] = {}
    lock = threading.Lock()

    def semaphore_for(host: str) -> threading.Semaphore:
        with lock:
            if host not in semaphores:
                semaphores[host] = threading.Semaphore(per_host)
            return semaphores[host]

    def work(candidate: dict) -> dict:
        host = urlparse(candidate["url"]).netloc
        with semaphore_for(host):
            result = probe_url(candidate["url"], timeout)
        return {**candidate, "host": host, "result": result}

    # Intercalar por servidor: si van agrupados por canal, los hilos se quedan
    # esperando el cupo de un mismo host mientras otros no se usan.
    queues: dict[str, list[dict]] = {}
    for candidate in candidates:
        queues.setdefault(urlparse(candidate["url"]).netloc, []).append(candidate)
    ordered: list[dict] = []
    while queues:
        for host in list(queues):
            ordered.append(queues[host].pop(0))
            if not queues[host]:
                del queues[host]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return list(pool.map(work, ordered))


def build_report(candidates: list[dict], summary: dict, generated_at: str) -> tuple[dict, str]:
    probed = [c for c in candidates if c.get("result")]
    recovered = [c for c in probed if (c.get("result") or {}).get("ok")]
    counts = Counter("abre" if (c.get("result") or {}).get("ok") else "no_abre" for c in probed)
    report = {
        "schema": 1,
        "generated_at": generated_at,
        "summary": {
            **summary,
            "probados": len(probed),
            "abren": counts["abre"],
            "no_abren": counts["no_abre"],
        },
        "candidates": probed,
    }
    lines = [
        "# Revisión de papelera",
        "",
        f"Generado: `{generated_at}`",
        "",
        f"- Candidatos por nombre: **{summary['candidatos']}**",
        f"- Probados: **{len(probed)}** · abren: **{counts['abre']}** · no abren: **{counts['no_abre']}**",
        "- Entradas por papelera: " + ", ".join(f"{k}={v}" for k, v in sorted(summary.get("papeleras", {}).items())),
        "",
    ]
    if not recovered:
        lines.append("Ningún candidato de la papelera abrió en esta revisión.")
    else:
        lines += [
            "## Candidatos con señal (posible clon recuperado)",
            "",
            "| Coincide con | Candidato | Papelera | Motivo | Servidor | Video |",
            "|---|---|---|---|---|---|",
        ]
        for candidate in recovered[:250]:
            result = candidate["result"]
            details = " · ".join(
                f"{match['detail']}" for match in candidate["matches"][:2]
            )
            source = ", ".join(candidate["sources"])
            motivo = ", ".join(candidate.get("motivos") or [])
            video = f"{result.get('width')}x{result.get('height')}" + (
                f" {result.get('fps')} fps" if result.get("fps") else ""
            )
            lines.append(
                f"| {details} | {', '.join(candidate['names'])} | {source} | {motivo} | "
                f"{candidate.get('host') or urlparse(candidate['url']).netloc} | {video} |"
            )
        if len(recovered) > 250:
            lines.append(f"\n(Se listan 250 de {len(recovered)}; el resto está en el JSON adjunto.)")
        lines += [
            "",
            "Son candidatos por nombre y señal: antes de restaurar hay que confirmar que son clones "
            "del mismo feed (audio/fotograma) y revisar que no estén en papelera por una decisión explícita. "
            "Para agrupar por entidad y restaurar todos los clones juntos: "
            "`python scripts/papelera_entidades.py list` / `restore \"canal\" --apply`.",
        ]
    return report, "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--catalog", type=Path, default=None)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--out-md", type=Path)
    parser.add_argument("--no-probe", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--per-host", type=int, default=2)
    args = parser.parse_args()
    candidates, summary = collect_candidates(args.root, args.catalog)
    print(f"Papeleras: {summary['papeleras']} · candidatos por nombre: {summary['candidatos']}", flush=True)
    if args.limit:
        candidates = candidates[: args.limit]
    if not args.no_probe:
        candidates = probe_candidates(candidates, timeout=args.timeout, workers=args.workers,
                                      per_host=args.per_host)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    report, markdown = build_report(candidates, summary, now)
    if args.out_json:
        args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.out_md:
        args.out_md.write_text(markdown, encoding="utf-8")
    print(markdown[:4000], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
