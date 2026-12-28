"""Escanea las playlists públicas de las 5 IPs que sirven señales con audio 5.1.

Lee ``http://<host>/playlist.m3u8`` (sin credenciales), deduplica por URL, omite
entradas de adultos y consulta con ``ffprobe`` **todas** las pistas de audio de
cada señal (no solo la primera). Una señal cuenta como 5.1 si alguna pista
declara 6 o más canales.

Usado el 2026-12-28 en ``docs/scan-ip-51.md``; la evidencia completa está en
``contracts/scan-ip-51-20261228.json``. Sin ``--execute`` no se envía ninguna
petición a la red ni se ejecuta ``ffprobe``: solo se muestra el plan (se
pueden leer playlists locales con ``--playlists-dir``).

Ejemplos::

    # Simulación con las playlists ya descargadas (no sale a la red)
    python tools/probe_ip_51.py --playlists-dir outputs/ip51-playlists

    # Barrido completo: descarga las playlists y sondea todas las entradas
    python tools/probe_ip_51.py --execute --save-playlists outputs/ip51-playlists \\
        --prior-scan C:/ruta/lista1-audio-scan.json --out outputs/scan-ip-51.json

    # Solo un host, para una comprobación rápida
    python tools/probe_ip_51.py --execute --host 181.78.8.199:8000 --limit 10 --out outputs/ip51-prueba.json

    # Completar solo lo que quedó sin sondear en un contrato o resultado previo
    python tools/probe_ip_51.py --execute --missing-from <contrato>.json --out outputs/completion.json

El script espacia las peticiones (150 ms entre inicios, 4 workers como máximo),
reintenta una vez los errores y repite la lectura de toda señal con 5.1 para
confirmarla. No escanea puertos ni prueba rutas de administración, contraseñas
o credenciales.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
HOSTS = (
    "177.234.218.66:8084",
    "181.78.8.199:8000",
    "181.78.106.127:5000",
    "138.59.177.78:9999",
    "181.78.14.26:4000",
)
PLAYLIST_PATH = "/playlist.m3u8"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) lista-m3u-ip51-probe/1.0"
MAX_WORKERS = 4
MIN_DELAY_MS = 100
DEFAULT_DELAY_MS = 150
DEFAULT_TIMEOUT = 18.0
SURROUND_MIN_CHANNELS = 6
ATTR = re.compile(r'(\S+?)="([^"]*)"')

_throttle_lock = threading.Lock()
_next_start = 0.0
_progress_lock = threading.Lock()
_done = 0
_hits = 0


# ---------------------------------------------------------------------------
# Nombres y playlists
# ---------------------------------------------------------------------------

def norm_name(value: str) -> str:
    """Minúsculas sin acentos y con espacios colapsados."""
    text = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text.lower()).strip()


_ADULT_EXACT = {"playboy", "playboy latino", "venus", "sextream"}
_ADULT_TOKENS = {"xxx", "porn", "porno", "erotico", "erotica", "erotic"}


def adult_kind(name: str) -> str | None:
    """Tipo de entrada de adultos: ``block`` (ADULTOS 1..10), ``named`` (Playboy, Venus, SexTream) o None.

    No confunde «Adult Swim», que es un canal normal.
    """
    text = norm_name(name)
    if text.startswith("adultos"):
        return "block"
    tokens = re.findall(r"[a-z0-9]+", text)
    if any(token in _ADULT_TOKENS for token in tokens):
        return "named"
    return "named" if " ".join(tokens) in _ADULT_EXACT else None


def is_adult_name(name: str) -> bool:
    """True para cualquier entrada de adultos (bloque ADULTOS o nombrada)."""
    return adult_kind(name) is not None


def parse_playlist(text: str) -> list[dict]:
    """Entradas ``(name, url)`` de una playlist M3U; ignora comentarios y URLs sin EXTINF."""
    entries: list[dict] = []
    pending = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF"):
            pending = line.rsplit(",", 1)[-1].strip()
        elif line and not line.startswith("#") and pending is not None:
            entries.append({"name": pending, "url": line})
            pending = None
    return entries


def host_of(url: str) -> str:
    match = re.match(r"https?://([^/]+)/", url)
    return match.group(1) if match else ""


def parse_m3u(path: Path) -> list[dict]:
    """Canales de un M3U del repo: nombre, tvg-id, grupo y URL."""
    out: list[dict] = []
    pending: dict | None = None
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF"):
            attrs = dict(ATTR.findall(line.split(",", 1)[0]))
            pending = {
                "name": line.rsplit(",", 1)[-1].strip(),
                "tvg_id": attrs.get("tvg-id", ""),
                "group": attrs.get("group-title", ""),
            }
        elif line and not line.startswith("#") and pending is not None:
            out.append({**pending, "url": line})
            pending = None
    return out


def _suffix_name(value: str) -> str:
    """Nombre del catálogo normalizado para pistas heurísticas por nombre."""
    text = norm_name(value)
    text = re.sub(r"_[a-z0-9]{3,6}$", "", text)  # sufijos de las listas de 138.59.177.78: _a0uq
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9&+]+", " ", text).strip()
    text = re.sub(r"^\d+\s+", "", text)
    text = re.sub(r"^(?:alcatel|zx|mpts \d|@dig -|dig)\s*", "", text)
    text = re.sub(r"^[zx]\s+", "", text)
    tokens = text.split()
    while tokens and tokens[-1] in {
        "hd", "sd", "md", "md1", "md2", "nuevo", "nueva", "enviado", "enviar",
        "principal", "transcodificado", "transcodificar", "interno", "srt", "local",
    }:
        tokens.pop()
    return " ".join(tokens)


# ---------------------------------------------------------------------------
# Catálogo, respaldos y evidencia previa
# ---------------------------------------------------------------------------

def load_known(lista_paths: list[tuple[str, Path]], backups_path: Path | None) -> dict:
    """Índice URL→referencias y nombres del catálogo a partir de listas y backups."""
    known: dict = {"by_url": {}, "names": {}}

    def add_url(url: str, ref: dict) -> None:
        known["by_url"].setdefault(url, []).append(ref)

    def add_name(name: str) -> None:
        key = _suffix_name(name)
        if key:
            bucket = known["names"].setdefault(key, [])
            if name not in bucket:
                bucket.append(name)

    for label, path in lista_paths:
        if not Path(path).is_file():
            continue
        for item in parse_m3u(Path(path)):
            add_url(item["url"], {
                "source": label,
                "channelId": item["tvg_id"] or None,
                "displayName": item["name"],
                "list": label,
                "number": None,
                "kind": "principal",
            })
            add_name(item["name"])

    if backups_path and Path(backups_path).is_file():
        backups = json.loads(Path(backups_path).read_text(encoding="utf-8"))
        for channel_id, channel in (backups.get("channels") or {}).items():
            display_name = channel.get("display_name") or ""
            add_name(display_name)
            for kind, key in (("backup", "backups"), ("papelera", "papelera")):
                for copy in channel.get(key) or []:
                    url = copy.get("url") or ""
                    if not url:
                        continue
                    quality = copy.get("quality") or {}
                    add_url(url, {
                        "source": f"backups.json:{kind}",
                        "channelId": channel_id,
                        "displayName": display_name,
                        "list": channel.get("list"),
                        "number": channel.get("number"),
                        "kind": kind,
                        "tvg_id": copy.get("tvg_id"),
                        "sourceName": copy.get("source_name"),
                        "audioChannels": quality.get("audio_channels"),
                        "audioLangs": quality.get("audio_langs"),
                        "audioCodec": quality.get("audio"),
                    })
    return known


def load_prior_scan(path: Path | None, hosts: set[str]) -> list[dict]:
    """Entradas del scan previo de Lista 1 que caen en estos hosts."""
    if not path or not Path(path).is_file():
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for item in data:
        url = item.get("url") or ""
        if host_of(url) not in hosts:
            continue
        out.append({
            "number": item.get("number"),
            "name": item.get("name"),
            "url": url,
            "error": item.get("error"),
            "tracks": item.get("tracks") or [],
        })
    out.sort(key=lambda item: (item.get("number") is None, item.get("number") or 0))
    return out


def backup_evidence(path: Path | None, hosts: set[str]) -> list[dict]:
    """Copias de backups.json (respaldos y papelera) que caen en estos hosts."""
    if not path or not Path(path).is_file():
        return []
    backups = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for channel_id, channel in (backups.get("channels") or {}).items():
        for kind, key in (("backup", "backups"), ("papelera", "papelera")):
            for copy in channel.get(key) or []:
                url = copy.get("url") or ""
                if host_of(url) not in hosts:
                    continue
                quality = copy.get("quality") or {}
                out.append({
                    "url": url,
                    "channelId": channel_id,
                    "displayName": channel.get("display_name"),
                    "list": channel.get("list"),
                    "number": channel.get("number"),
                    "kind": kind,
                    "tvg_id": copy.get("tvg_id"),
                    "sourceName": copy.get("source_name"),
                    "audioChannels": quality.get("audio_channels"),
                    "audioLangs": quality.get("audio_langs"),
                    "audioCodec": quality.get("audio"),
                })
    out.sort(key=lambda item: (item["displayName"] or "", item["url"]))
    return out


def catalog_name_hints(name: str, known: dict) -> list[str]:
    """Nombres del catálogo que coinciden por nombre normalizado (pista, no prueba)."""
    key = _suffix_name(name)
    if not key:
        return []
    return list(known.get("names", {}).get(key, []))


# ---------------------------------------------------------------------------
# Sondeo con ffprobe
# ---------------------------------------------------------------------------

def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _throttle(delay_s: float) -> None:
    global _next_start
    with _throttle_lock:
        now = time.monotonic()
        wait = max(0.0, _next_start - now)
        _next_start = max(now, _next_start) + delay_s
    if wait:
        time.sleep(wait)


def summarize_tracks(tracks: list[dict]) -> dict:
    """Índices de pistas con 6+ canales y resumen legible."""
    surround = [t.get("i") for t in tracks if int(t.get("ch") or 0) >= SURROUND_MIN_CHANNELS]
    return {"has51": bool(surround), "surround": surround}


def parse_ffprobe_output(text: str) -> tuple[list[dict], str | None]:
    """Convierte la salida JSON de ffprobe en pistas normalizadas."""
    try:
        payload = json.loads(text)
    except (ValueError, TypeError) as exc:
        return [], f"salida JSON inválida: {exc}"
    tracks = []
    for stream in payload.get("streams") or []:
        tags = stream.get("tags") or {}
        tracks.append({
            "i": stream.get("index"),
            "codec": stream.get("codec_name"),
            "ch": stream.get("channels"),
            "layout": stream.get("channel_layout") or "",
            "lang": tags.get("language") or "",
            "title": tags.get("title") or "",
            "bitrate": stream.get("bit_rate"),
        })
    tracks.sort(key=lambda track: (track.get("i") is None, track.get("i") or 0))
    return tracks, None


def probe_once(url: str, timeout: float, ffprobe: str = "ffprobe", delay_s: float = 0.0) -> dict:
    """Una lectura de todas las pistas de audio con ffprobe."""
    if delay_s:
        _throttle(delay_s)
    started = time.monotonic()
    command = [
        ffprobe, "-v", "error",
        "-rw_timeout", str(int(timeout * 1_000_000)),
        "-select_streams", "a",
        "-show_entries", "stream=index,codec_name,channels,channel_layout,bit_rate:stream_tags=language,title",
        "-of", "json", url,
    ]
    try:
        done = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout + 4, stdin=subprocess.DEVNULL,
        )
        elapsed_ms = int((time.monotonic() - started) * 1000)
        if done.returncode != 0:
            lines = [line.strip() for line in (done.stderr or "").splitlines() if line.strip()]
            error = lines[-1] if lines else f"ffprobe salió con código {done.returncode}"
            return {"elapsedMs": elapsed_ms, "error": error[:240], "tracks": []}
        tracks, error = parse_ffprobe_output(done.stdout or "")
        return {"elapsedMs": elapsed_ms, "error": error, "tracks": tracks}
    except subprocess.TimeoutExpired:
        return {"elapsedMs": int((time.monotonic() - started) * 1000), "error": "timeout", "tracks": []}
    except FileNotFoundError:
        return {"elapsedMs": 0, "error": f"no se encontró {ffprobe}", "tracks": []}
    except OSError as exc:
        return {"elapsedMs": int((time.monotonic() - started) * 1000), "error": str(exc)[:240], "tracks": []}


def _has51(tracks: list[dict]) -> bool:
    return summarize_tracks(tracks)["has51"]


def probe_url(
    url: str,
    timeout: float = DEFAULT_TIMEOUT,
    ffprobe: str = "ffprobe",
    delay_s: float = 0.0,
    retry_errors: int = 1,
    confirm_surround: bool = True,
) -> dict:
    """Sondea una URL; reintenta errores y confirma las señales con 5.1.

    Devuelve ``checks`` (cada lectura), ``ok``, ``error``, ``tracks`` (última
    lectura válida), ``has51`` (alguna lectura válida con 6+ canales),
    ``confirmed51`` (dos lecturas válidas con 5.1) y ``attempts``.
    """
    checks = [probe_once(url, timeout, ffprobe, delay_s)]
    errors_left = retry_errors
    confirmations_left = 2 if confirm_surround else 0
    while True:
        valid = [check for check in checks if not check["error"]]
        if checks[-1]["error"] and errors_left > 0:
            errors_left -= 1
            time.sleep(1.5)
            checks.append(probe_once(url, timeout, ffprobe, delay_s))
            continue
        if confirm_surround and valid and _has51(valid[-1]["tracks"]):
            good51 = sum(1 for check in valid if _has51(check["tracks"]))
            if good51 < 2 and confirmations_left > 0:
                confirmations_left -= 1
                time.sleep(0.5)
                checks.append(probe_once(url, timeout, ffprobe, delay_s))
                continue
        break

    valid = [check for check in checks if not check["error"]]
    chosen = valid[-1] if valid else checks[-1]
    tracks = chosen["tracks"]
    has51 = any(_has51(check["tracks"]) for check in valid)
    good51 = sum(1 for check in valid if _has51(check["tracks"]))
    return {
        "attempts": len(checks),
        "ok": bool(valid),
        "error": None if valid else chosen["error"],
        "tracks": tracks,
        "has51": has51,
        "surround": summarize_tracks(tracks)["surround"],
        "confirmed51": has51 and good51 >= 2,
        "checks": checks,
    }


# ---------------------------------------------------------------------------
# Plan y ejecución
# ---------------------------------------------------------------------------

def read_playlists(hosts: list[str], playlists_dir: Path | None) -> dict[str, dict]:
    """Carga las playlists locales de ``playlists_dir`` (sin red)."""
    loaded: dict[str, dict] = {}
    for host in hosts:
        path = Path(playlists_dir) / (host.replace(":", "_") + ".m3u8")
        if not path.is_file():
            raise SystemExit(f"Falta la playlist local {path}")
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        loaded[host] = {
            "host": host,
            "url": f"http://{host}{PLAYLIST_PATH}",
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "text": text,
            "source": f"local:{path.name}",
        }
    return loaded


def download_playlists(hosts: list[str], save_dir: Path | None, timeout: float = 25.0) -> dict[str, dict]:
    """Descarga ``/playlist.m3u8`` de cada host (público, sin credenciales)."""
    loaded: dict[str, dict] = {}
    for host in hosts:
        url = f"http://{host}{PLAYLIST_PATH}"
        request = Request(url, headers={"User-Agent": UA})
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise SystemExit(f"No se pudo descargar {url}: {exc}") from exc
        text = raw.decode("utf-8", errors="replace")
        entry = {
            "host": host,
            "url": url,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "text": text,
            "source": "descarga directa",
        }
        if save_dir:
            save_dir.mkdir(parents=True, exist_ok=True)
            (save_dir / (host.replace(":", "_") + ".m3u8")).write_bytes(raw)
        loaded[host] = entry
    return loaded


def build_entries(
    loaded: dict[str, dict], known: dict, include_named_adult: bool = False,
) -> tuple[list[dict], list[dict], dict]:
    """Entradas no adultas deduplicadas por URL y lista de omitidas por adultos."""
    by_url: dict[str, dict] = {}
    skipped: list[dict] = []
    host_counts: dict[str, dict] = {}
    for host, playlist in loaded.items():
        host_counts[host] = {"entries": 0, "skippedAdult": 0, "uniqueUrls": 0}
        for item in parse_playlist(playlist["text"]):
            host_counts[host]["entries"] += 1
            name = item["name"]
            url = item["url"]
            kind = adult_kind(name)
            # El bloque ADULTOS 1..10 se omite siempre. Las entradas nombradas solo se
            # sondean con --include-named-adult, en la tanda dirigida por decisión del escaneo.
            if kind == "block" or (kind == "named" and not include_named_adult):
                host_counts[host]["skippedAdult"] += 1
                skipped.append({"host": host, "name": name, "url": url, "kind": kind})
                continue
            if url in by_url:
                by_url[url]["aliases"].append(name)
                continue
            refs = known["by_url"].get(url, [])
            entry = {
                "host": host,
                "name": name,
                "adult": kind == "named",
                "aliases": [],
                "url": url,
                "path": re.sub(r"^https?://[^/]+", "", url),
                "catalogRefs": refs,
                "inLista1": any(ref["source"] == "Lista 1" for ref in refs),
                "inLista2": any(ref["source"] == "Lista 2" for ref in refs),
                "backupOf": [
                    ref for ref in refs
                    if ref["source"].startswith("backups.json:")
                ],
                "catalogNameHints": catalog_name_hints(name, known),
            }
            by_url[url] = entry
            host_counts[host]["uniqueUrls"] += 1
    entries = list(by_url.values())
    # Primero lo que ya está en Lista 1 o es copia en backups.json; luego el resto.
    def priority(entry: dict) -> int:
        if entry.get("adult"):
            return 5
        if entry["inLista1"]:
            return 0
        if entry["backupOf"]:
            return 1
        if entry["catalogNameHints"]:
            return 2
        return 3

    entries.sort(key=priority)
    return entries, skipped, host_counts


def missing_entries(entries: list[dict], previous: dict) -> list[dict]:
    """Entradas del plan actual que no se sondearon en un resultado previo (excluye adultos)."""
    done = {item.get("url") for item in previous.get("entries", []) if item.get("probed")}
    return [entry for entry in entries if entry["url"] not in done and not entry.get("adult")]


def _match_prior(entry: dict, prior_by_url: dict[str, dict]) -> dict | None:
    prior = prior_by_url.get(entry["url"])
    if not prior:
        return None
    return {
        "number": prior.get("number"),
        "name": prior.get("name"),
        "error": prior.get("error"),
        "tracks": prior.get("tracks") or [],
        "has51": any(int(track.get("ch") or 0) >= SURROUND_MIN_CHANNELS
                     for track in (prior.get("tracks") or [])),
    }


def _known_reasons(entry: dict, prior: dict | None) -> list[str]:
    reasons = []
    if prior and prior.get("has51"):
        reasons.append("scan de Lista 1 (5.1 en alguna pista)")
    for ref in entry.get("backupOf", []):
        if int(ref.get("audioChannels") or 0) >= SURROUND_MIN_CHANNELS:
            reasons.append(f"backups.json audio_channels={ref['audioChannels']} ({ref.get('sourceName')})")
    return reasons


def summarize(
    results: list[dict],
    skipped: list[dict],
    host_counts: dict[str, dict],
    hosts: list[str],
) -> dict:
    by_host = {
        host: {
            "entries": host_counts.get(host, {}).get("entries", 0),
            "skippedAdult": host_counts.get(host, {}).get("skippedAdult", 0),
            "uniqueUrls": host_counts.get(host, {}).get("uniqueUrls", 0),
            "probed": 0, "ok": 0, "errors": 0, "with51": 0, "new51": 0, "known51": 0,
        }
        for host in hosts
    }
    for result in results:
        row = by_host.get(result["host"])
        if row is None:
            continue
        if not result.get("probed"):
            continue
        row["probed"] += 1
        if result.get("ok"):
            row["ok"] += 1
        else:
            row["errors"] += 1
        if result.get("has51"):
            row["with51"] += 1
            if result.get("alreadyKnown"):
                row["known51"] += 1
            else:
                row["new51"] += 1
    probed = [result for result in results if result.get("probed")]
    with51 = [result for result in probed if result.get("has51")]
    return {
        "totalEntries": sum(row["entries"] for row in by_host.values()),
        "skippedAdult": len(skipped),
        "adultIncluded": sum(1 for result in probed if result.get("adult")),
        "adultWith51": sum(1 for result in probed if result.get("adult") and result.get("has51")),
        "uniqueUrls": len(results),
        "probed": len(probed),
        "notProbed": len(results) - len(probed),
        "ok": sum(1 for result in probed if result.get("ok")),
        "errors": sum(1 for result in probed if not result.get("ok")),
        "with51": len(with51),
        "confirmed51": sum(1 for result in with51 if result.get("confirmed51")),
        "new51": sum(1 for result in with51 if not result.get("alreadyKnown")),
        "known51": sum(1 for result in with51 if result.get("alreadyKnown")),
        "byHost": by_host,
    }


def run(args: argparse.Namespace) -> int:
    global _done, _hits
    hosts = list(dict.fromkeys(args.host or HOSTS))
    hosts_set = set(hosts)
    playlists_dir = Path(args.playlists_dir) if args.playlists_dir else None

    if playlists_dir:
        loaded = read_playlists(hosts, playlists_dir)
    elif args.execute:
        save_dir = Path(args.save_playlists) if args.save_playlists else None
        loaded = download_playlists(hosts, save_dir, timeout=args.playlist_timeout)
    else:
        loaded = None

    lista_paths: list[tuple[str, Path]] = []
    for spec in args.lista:
        if "=" in spec:
            label, path = spec.split("=", 1)
        else:
            label, path = Path(spec).stem, spec
        lista_paths.append((label.strip(), Path(path)))
    backups_path = Path(args.backups) if args.backups else None
    known = load_known(lista_paths, backups_path) if loaded else {"by_url": {}, "names": {}}
    prior_scan = load_prior_scan(Path(args.prior_scan) if args.prior_scan else None, hosts_set)
    prior_by_url = {item["url"]: item for item in prior_scan}
    evidence = backup_evidence(backups_path, hosts_set)

    if loaded is None:
        print(f"Hosts ({len(hosts)}): {', '.join(hosts)}")
        print(f"Se leerían las playlists públicas {', '.join(f'http://{h}{PLAYLIST_PATH}' for h in hosts)}")
        for spec in args.lista:
            print(f"Catálogo: {spec}")
        print("Simulación: sin --execute no se envió ninguna petición a la red ni se ejecutó ffprobe.")
        print("Para simular en seco con playlists ya descargadas: --playlists-dir <carpeta>.")
        return 0

    entries, skipped, host_counts = build_entries(
        loaded, known, include_named_adult=args.include_named_adult,
    )
    planned = entries
    if args.missing_from:
        previous = json.loads(Path(args.missing_from).read_text(encoding="utf-8"))
        planned = missing_entries(planned, previous)
    if args.only_url:
        only = set(args.only_url)
        planned = [entry for entry in planned if entry["url"] in only]
    if not args.missing_from and not args.only_url and args.limit:
        planned = planned[: args.limit]
    host_counts_text = ", ".join(f"{host}={host_counts[host]['uniqueUrls']}" for host in hosts)
    print(
        f"Entradas únicas a evaluar: {len(entries)}; omitidas por adultos: {len(skipped)}; "
        f"a sondear: {len(planned)} ({host_counts_text})",
        flush=True,
    )
    if not args.execute:
        for entry in planned[:10]:
            print(f"  {entry['host']} {entry['name']} -> {entry['url']}")
        print(f"Simulación: {len(planned)} URLs quedarían sondeadas; no se envió nada a la red.")
        return 0
    if not args.out:
        raise SystemExit("--execute exige --out")

    results_by_url: dict[str, dict] = {}
    planned_urls = {entry["url"] for entry in planned}
    for entry in entries:
        if entry["url"] not in planned_urls:
            results_by_url[entry["url"]] = {
                **entry, "probed": False, "ok": None, "error": None,
                "tracks": [], "has51": False, "surround": [], "confirmed51": False,
                "checks": [], "attempts": 0,
                "catalogNameHints": entry["catalogNameHints"],
            }

    started = _utcnow()
    total = len(planned)
    delay_s = args.delay_ms / 1000.0

    def work(entry: dict) -> dict:
        probed = probe_url(
            entry["url"], timeout=args.timeout, ffprobe=args.ffprobe, delay_s=delay_s,
            retry_errors=0 if args.no_retry_errors else 1,
            confirm_surround=not args.no_confirm,
        )
        return {**entry, "probed": True, **probed}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(work, entry): entry for entry in planned}
        for future in as_completed(futures):
            entry = futures[future]
            result = future.result()
            prior = _match_prior(entry, prior_by_url)
            reasons = _known_reasons(entry, prior)
            result["priorScan"] = prior
            result["knownReasons"] = reasons
            result["alreadyKnown"] = bool(reasons)
            result["catalogNameHints"] = entry["catalogNameHints"]
            results_by_url[entry["url"]] = result
            with _progress_lock:
                _done += 1
                if result.get("has51"):
                    _hits += 1
                if _done % 50 == 0 or _done == total:
                    print(f"  {_done}/{total} sondeadas; {_hits} con 5.1", flush=True)

    results = [results_by_url[entry["url"]] for entry in entries]
    finished = _utcnow()
    summary = summarize(results, skipped, host_counts, hosts)

    findings = []
    for result in results:
        if not result.get("has51"):
            continue
        findings.append({
            "host": result["host"],
            "name": result["name"],
            "adult": result.get("adult", False),
            "aliases": result["aliases"],
            "url": result["url"],
            "path": result["path"],
            "alreadyKnown": result["alreadyKnown"],
            "knownReasons": result["knownReasons"],
            "inLista1": result["inLista1"],
            "inLista2": result["inLista2"],
            "catalogRefs": result["catalogRefs"],
            "priorScan": result["priorScan"],
            "catalogNameHints": result["catalogNameHints"],
            "tracks": result["tracks"],
            "surroundTracks": result["surround"],
            "confirmed": result["confirmed51"],
            "attempts": result["attempts"],
        })
    findings.sort(key=lambda item: (
        1 if item["alreadyKnown"] else 0, item["host"], item["name"],
    ))

    limitations = [
        "Solo se sondearon URLs presentes en las playlists públicas descargadas el "
        f"{finished}; si una señal no está en la playlist, no se probó.",
        "La detección es de pistas de audio declaradas/leídas por ffprobe (channels >= 6), "
        "no de contenido 5.1 verificado a oído ni de que el audio sea realmente multicanal distinto.",
        "Cada URL se leyó una vez y las que dieron 5.1 se repitieron para confirmar; los errores "
        "se reintentaron una vez. Una lectura corresponde al instante del sondeo.",
        "No se escanearon puertos, no se probaron rutas de administración, contraseñas ni "
        "credenciales, y no se salió de las playlists públicas de estas 5 IPs.",
        (
            "Se sondearon las entradas adultas nombradas (Playboy, Venus, SexTream) en la tanda "
            "dirigida por decisión del escaneo; no dieron 5.1 y quedan marcadas adult=true solo "
            "para identificarlas. Las 10 entradas ADULTOS 1..10 se omitieron."
            if args.include_named_adult
            else "Se omitieron por nombre las entradas de adultos (incluidas ADULTOS 1..10); no se intentó abrirlas."
        ),
        "No se verificó audio en español, clonado, video, EPG ni calidad de imagen.",
    ]
    if skipped:
        limitations.append(
            "Entradas omitidas por adultos: "
            + ", ".join(f"{item['host']} {item['name']}" for item in skipped[:20])
            + ("..." if len(skipped) > 20 else "")
        )
    if summary["notProbed"]:
        limitations.append(f"Quedaron {summary['notProbed']} URLs sin sondear por --limit.")

    payload = {
        "schemaVersion": 1,
        "at": finished,
        "startedAt": started,
        "scope": "Playlists públicas /playlist.m3u8 de las 5 IPs que sirven señales con 5.1 (2026-12-28)",
        "method": {
            "playlistEndpoint": PLAYLIST_PATH,
            "audioProbe": "ffprobe -select_streams a; cualquier pista con channels >= 6 cuenta como 5.1",
            "surroundMinChannels": SURROUND_MIN_CHANNELS,
            "workers": args.workers,
            "delayMs": args.delay_ms,
            "timeoutSeconds": args.timeout,
            "retryErrors": 0 if args.no_retry_errors else 1,
            "confirmSurround": not args.no_confirm,
            "adultFilter": (
                "ADULTOS* se omite siempre; Playboy, Playboy Latino, Venus y SexTream se "
                f"{'incluyeron en la tanda dirigida por decisión del escaneo (marcadas adult=true)' if args.include_named_adult else 'omitieron'}; "
                "Adult Swim se conserva"
            ),
            "dedupe": "por URL; los alias de una misma URL quedan en aliases",
        },
        "playlists": [
            {
                "host": host,
                "url": loaded[host]["url"],
                "sha256": loaded[host]["sha256"],
                "bytes": loaded[host]["bytes"],
                "entries": host_counts[host]["entries"],
                "skippedAdult": host_counts[host]["skippedAdult"],
                "uniqueUrls": host_counts[host]["uniqueUrls"],
                "source": loaded[host]["source"],
            }
            for host in hosts
        ],
        "summary": summary,
        "findings51": findings,
        "baseline": {
            "priorScan": {
                "file": Path(args.prior_scan).name if args.prior_scan else None,
                "entries": prior_scan,
            },
            "backupCopiesOnHosts": evidence,
        },
        "skippedAdult": skipped,
        "entries": results,
        "limitations": limitations,
        "conclusion": (
            f"{summary['with51']} URLs con 5.1 detectado ({summary['confirmed51']} confirmadas en dos "
            f"lecturas; {summary['new51']} no estaban en la evidencia previa); "
            f"{summary['probed']} sondeadas, {summary['errors']} con error, "
            f"{summary['notProbed']} sin sondear."
        ),
        "reproduction": [
            "python tools/probe_ip_51.py --execute --save-playlists outputs/ip51-playlists "
            "--prior-scan <ruta>/lista1-audio-scan.json --include-named-adult --out outputs/scan-ip-51.json",
            "python tools/probe_ip_51.py --playlists-dir outputs/ip51-playlists --prior-scan <ruta>/lista1-audio-scan.json",
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(
        f"Listo: {summary['probed']} sondeadas, {summary['ok']} ok, {summary['errors']} error, "
        f"{summary['with51']} con 5.1 ({summary['new51']} nuevas). Guardado en {out}",
        flush=True,
    )
    for finding in findings:
        flag = "CONOCIDA" if finding["alreadyKnown"] else "NUEVA"
        print(f"  {flag} {finding['host']} {finding['name']} -> {finding['url']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--execute", action="store_true", help="Descargar playlists y ejecutar ffprobe")
    parser.add_argument("--out", help="JSON de salida (obligatorio con --execute)")
    parser.add_argument("--playlists-dir", help="Leer playlists locales <ip>_<puerto>.m3u8 en vez de descargarlas")
    parser.add_argument("--save-playlists", help="Carpeta donde guardar las playlists descargadas")
    parser.add_argument("--host", action="append", help="Host a sondear (repetible; por defecto las 5 IPs)")
    parser.add_argument("--lista", action="append", default=None,
                        help="Lista del catálogo como etiqueta=ruta (por defecto Lista 1=1.m3u y Lista 2=2.m3u)")
    parser.add_argument("--backups", default=str(ROOT / "backups.json"), help="backups.json para cruzar copias")
    parser.add_argument("--prior-scan", default=None, help="JSON del scan previo de audio de Lista 1")
    parser.add_argument("--workers", type=int, default=MAX_WORKERS)
    parser.add_argument("--delay-ms", type=int, default=DEFAULT_DELAY_MS)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Segundos por lectura de ffprobe")
    parser.add_argument("--playlist-timeout", type=float, default=25.0, help="Segundos para descargar cada playlist")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--limit", type=int, default=0, help="Sondear solo las primeras N URLs del plan")
    parser.add_argument("--only-url", action="append", help="Sondear solo esta URL (repetible; para comprobaciones dirigidas)")
    parser.add_argument("--missing-from",
                        help="JSON previo (contrato o resultado): sondear solo sus URLs con probed=false, sin adultos")
    parser.add_argument("--no-retry-errors", action="store_true", help="No reintentar errores")
    parser.add_argument("--no-confirm", action="store_true", help="No repetir las señales con 5.1")
    parser.add_argument("--include-named-adult", action="store_true",
                        help="Sondear también Playboy, Playboy Latino, Venus y SexTream (ADULTOS* sigue omitido)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.lista is None:
        args.lista = [f"Lista 1={ROOT / '1.m3u'}", f"Lista 2={ROOT / '2.m3u'}"]
    if not 1 <= args.workers <= MAX_WORKERS:
        parser.error(f"--workers debe estar entre 1 y {MAX_WORKERS}")
    if args.delay_ms < MIN_DELAY_MS:
        parser.error(f"--delay-ms debe ser >= {MIN_DELAY_MS} (cortesía con el servidor)")
    if args.limit < 0:
        parser.error("--limit no puede ser negativo")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
