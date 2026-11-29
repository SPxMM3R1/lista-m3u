"""Busca una segunda fuente de guía para canales de Lista 1 (2026-11-29).

Uso:
    python tools/epg_buscar_respaldo.py <tvg-id> [<tvg-id> ...]
    python tools/epg_buscar_respaldo.py --una-fuente      # todos los de una sola fuente

Descarga el índice completo de EPGShare (ALL_SOURCES, ~200 MB) y las guías FAST de
i.mjh.nz, busca canales con nombre parecido y compara su parrilla con la guía publicada en
`epg.xml` durante las próximas 24 h: inicio a ±5 min y mismo título. Un candidato sirve
como respaldo si coincide en ≥ 90 % de los títulos con al menos 5 programas comparados.

El resultado solo propone: hay que sumar la fuente a `EPG_EXTRA_BACKUP_CHANNELS`
(`update_m3u.py`) o a `"backups"` en `epg-overrides.json`, con el feed regional que la trae
(`EPG_SOURCES`; el sufijo del id indica el país) o la guía FAST (`FAST_EPG_SOURCES`).
Si ningún candidato llega al 90 %, no se agrega nada: nunca inventar ni adivinar la guía.
"""

from __future__ import annotations

import argparse
import gzip
import re
import sys
import tempfile
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FEEDS = {
    "epgshare-all": "https://epgshare01.online/epgshare01/epg_ripper_ALL_SOURCES1.xml.gz",
    "samsung": "https://i.mjh.nz/SamsungTVPlus/all.xml.gz",
    "roku": "https://i.mjh.nz/Roku/all.xml.gz",
    "plex-mjh": "https://i.mjh.nz/Plex/all.xml.gz",
    "pluto": "https://i.mjh.nz/PlutoTV/all.xml.gz",
}
NOISE = re.compile(r"\b(hd|sd|uhd|4k|tv|channel|canal|the|plex|latinoamerica|latin america)\b")
MATCH_SECONDS = 300
MIN_TITLES = 0.9
MIN_PROGRAMMES = 5


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\(.*?\)", " ", text)
    return " ".join(re.findall(r"[a-z0-9]+", NOISE.sub(" ", text)))


def title_key(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def parse_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y%m%d%H%M%S %z")


def download(url: str, folder: Path, name: str) -> Path:
    path = folder / f"{name}.xml.gz"
    request = urllib.request.Request(url, headers={"User-Agent": "lista-m3u epg_buscar_respaldo"})
    with urllib.request.urlopen(request, timeout=600) as response, path.open("wb") as handle:
        while chunk := response.read(1 << 20):
            handle.write(chunk)
    return path


def published(channel_ids: set[str], now: datetime, end: datetime) -> dict[str, list]:
    rows: dict[str, list] = {}
    for _event, element in ET.iterparse(ROOT / "epg.xml"):
        if element.tag == "programme" and element.get("channel") in channel_ids:
            start = parse_time(element.get("start"))
            if now <= start < end:
                rows.setdefault(element.get("channel"), []).append(
                    (start, element.findtext("title") or ""))
            element.clear()
    return rows


def scan(path: Path, keys: dict[str, str], now: datetime, end: datetime) -> dict:
    """{(id del feed, tvg-id): [(inicio, título)]} de los canales con nombre parecido."""
    candidates: dict[str, set[str]] = {}
    found: dict[tuple[str, str], list] = {}
    for _event, element in ET.iterparse(gzip.open(path)):
        if element.tag == "channel":
            names = [d.text or "" for d in element.findall("display-name")] + [element.get("id", "")]
            for target, key in keys.items():
                if any(key and (norm(n) == key or (len(key) >= 5 and key in norm(n)
                                                    and len(norm(n)) - len(key) <= 12))
                       for n in names):
                    candidates.setdefault(element.get("id", ""), set()).add(target)
            element.clear()
        elif element.tag == "programme":
            feed_id = element.get("channel", "")
            if feed_id in candidates:
                try:
                    start = parse_time(element.get("start"))
                except (TypeError, ValueError):
                    element.clear()
                    continue
                if now - timedelta(hours=1) <= start < end:
                    for target in candidates[feed_id]:
                        found.setdefault((feed_id, target), []).append(
                            (start, element.findtext("title") or ""))
            element.clear()
    return found


def score(ours: list, theirs: list) -> tuple[int, int, int]:
    starts = titles = 0
    for start, title in ours:
        near = [t for s, t in theirs if abs((s - start).total_seconds()) <= MATCH_SECONDS]
        if near:
            starts += 1
            titles += any(title_key(t) == title_key(title) for t in near)
    return len(ours), starts, titles


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--una-fuente", action="store_true",
                        help="revisar todos los canales de Lista 1 con una sola fuente")
    args = parser.parse_args()
    import update_m3u  # noqa: PLC0415

    update_m3u.apply_epg_overrides()
    _, main_ids = update_m3u.epg_scope_order()
    ids = list(args.ids)
    if args.una_fuente:
        ids += [channel_id for channel_id, _ in update_m3u.epg_single_source_channels(main_ids)]
    if not ids:
        parser.error("indica uno o más tvg-id, o --una-fuente")
    names = {c.tvg_id: c.name for c in update_m3u.main_playlist_channels() if c.tvg_id}
    keys = {channel_id: norm(names.get(channel_id, channel_id)) for channel_id in ids}
    now = datetime.now(timezone.utc)
    end = now + timedelta(hours=24)
    ours = published(set(ids), now, end)
    results: dict[str, list] = {channel_id: [] for channel_id in ids}
    with tempfile.TemporaryDirectory() as folder:
        for feed, url in FEEDS.items():
            print(f"Descargando {feed}…", file=sys.stderr)
            try:
                path = download(url, Path(folder), feed)
            except Exception as error:  # noqa: BLE001
                print(f"  {feed}: {error}", file=sys.stderr)
                continue
            for (feed_id, target), programmes in scan(path, keys, now, end).items():
                total, starts, titles = score(ours.get(target, []), programmes)
                if total:
                    results[target].append((titles / total, feed, feed_id, total, starts, titles))
            path.unlink()
    for channel_id in ids:
        print(f"\n{channel_id} ({names.get(channel_id, '?')}): "
              f"{len(ours.get(channel_id, []))} programas publicados en 24 h")
        if not ours.get(channel_id):
            print("  Sin guía publicada para comparar: comprobar con fotogramas de la señal.")
        for ratio, feed, feed_id, total, starts, titles in sorted(results[channel_id], reverse=True)[:6]:
            ok = ratio >= MIN_TITLES and total >= MIN_PROGRAMMES
            print(f"  {'SIRVE' if ok else '     '} {feed:13} {feed_id}  inicios {starts}/{total}, "
                  f"títulos {titles}/{total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
