#!/usr/bin/env python3
"""Revisión semanal de servidores: nuevas señales de canales conocidos.

Reúne todas las URLs HTTP(S) de Lista 1, Lista 2, respaldos y papeleras (layout
con `channel-catalog.m3u`, `data/lista2-nuevas*.m3u` y `backups.json`), saca los
servidores ya usados (IPs, más hosts con rutas `/play/…`) y consulta una sola vez
el catálogo público `/playlist.m3u8` de cada uno (endpoint Astra HTTP Play ya
usado por el catálogo; sin escanear puertos, sin credenciales y sin IPs nuevas).

Cada URL del catálogo del servidor que no esté ya en el inventario se compara por
nombre normalizado contra las entidades de canales conocidos. Solo las que
coinciden con un canal nuestro se reportan como posibles señales nuevas / cambios
de URL; las que abren se prueban con ffprobe. No modifica listas, respaldos ni
papelera: deja reporte JSON/Markdown para revisar clones por audio/fotograma.

Uso:
    python scripts/revisar_servidores.py --out-json salida.json --out-md salida.md
    python scripts/revisar_servidores.py --no-probe --timeout 8 --workers 16
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import papelera_entidades as pe  # noqa: E402
import revisar_papelera as rp  # noqa: E402

ATTR = re.compile(r'(\S+?)="([^"]*)"')
PLAY_TOKEN = re.compile(r"_[A-Za-z0-9]{2,12}$")
LEADING_INDEX = re.compile(r"^\s*\d{1,3}\s*[-–:]?\s*")
HD_DIGIT = re.compile(r"\bhd\s*\d+\b", re.IGNORECASE)
MAX_BYTES = 4_000_000
USER_AGENT = "Mozilla/5.0 (compatible; lista-m3u-servidores/1.0)"


def canonical_endpoint(url: str) -> tuple[str, str, str]:
    """Identidad de una URL para comparar (sin esquema; host/path/query)."""
    parts = urlsplit(str(url or "").strip())
    return (parts.netloc.lower(), parts.path or "/", parts.query)


def _entry(source: str, name: str = "", tvg_id: str = "", url: str = "") -> dict | None:
    url = str(url or "").strip()
    if not url.startswith(("http://", "https://")):
        return None
    return {
        "source": source,
        "name": str(name or ""),
        "tvg_id": str(tvg_id or ""),
        "url": url,
    }


def _iter_m3u_file(path: Path, source: str) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for item in rp.parse_m3u(path.read_text(encoding="utf-8-sig")):
        entry = _entry(source, item.get("name", ""), item.get("tvg_id", ""), item.get("url", ""))
        if entry:
            out.append(entry)
    return out


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def collect_inventory(root: Path = ROOT, catalog_path: Path | None = None) -> dict:
    """Todas las URLs conocidas y los servidores candidatos a consultar."""
    root = Path(root)
    catalog_path = catalog_path or root / "channel-catalog.m3u"
    entries: list[dict] = []

    for relative, source in (
        ("m3u.m3u", "Lista 1 (m3u.m3u)"),
        ("2.m3u", "Lista 2 (2.m3u)"),
        ("data/lista2-nuevas.m3u", "Bloque nuevas"),
        ("data/lista2-nuevas-papelera.m3u", "Papelera bloque"),
        ("data/lista2-tvvoo-bloque.m3u", "Bloque TvVoo"),
    ):
        entries.extend(_iter_m3u_file(root / relative, source))

    backups_doc = _read_json(root / "backups.json", {})
    backups = backups_doc.get("channels", {}) if isinstance(backups_doc, dict) else {}
    for owner_id, entry in (backups.items() if isinstance(backups, dict) else []):
        if not isinstance(entry, dict):
            continue
        owner_name = entry.get("display_name") or owner_id
        for field, source in (("backups", "Respaldo (backups.json)"), ("papelera", "Papelera respaldo")):
            for copy in entry.get(field) or []:
                if not isinstance(copy, dict):
                    continue
                added = _entry(
                    source,
                    copy.get("display_name") or owner_name,
                    copy.get("tvg_id") or owner_id,
                    copy.get("url") or "",
                )
                if added:
                    entries.append(added)

    catalog: dict[str, dict] = {}
    if catalog_path.is_file():
        for item in rp.parse_m3u(catalog_path.read_text(encoding="utf-8-sig")):
            if item.get("tvg_id"):
                catalog[item["tvg_id"]] = item
    layout = _read_json(root / "data" / "channel-editor-layout.json", {})
    for row in layout.get("channels", []) if isinstance(layout, dict) else []:
        if not isinstance(row, dict) or row.get("kind") != "m3u":
            continue
        tvg_id = str(row.get("tvgId") or "")
        item = catalog.get(tvg_id)
        if not item:
            continue
        state = row.get("state") or "?"
        source = "Papelera layout (catálogo)" if state == "deleted" else f"Layout {state} (catálogo)"
        added = _entry(
            source,
            row.get("displayName") or row.get("name") or item.get("name", ""),
            tvg_id,
            item.get("url", ""),
        )
        if added:
            entries.append(added)

    known_urls: set[str] = set()
    known_endpoints: set[tuple[str, str, str]] = set()
    hosts_info: dict[str, dict] = {}
    sources: Counter = Counter()
    for entry in entries:
        url = entry["url"]
        endpoint = canonical_endpoint(url)
        known_urls.add(url)
        known_endpoints.add(endpoint)
        sources[entry["source"]] += 1
        parts = urlsplit(url)
        netloc = parts.netloc.lower()
        if parts.scheme not in ("http", "https") or not netloc:
            continue
        info = hosts_info.setdefault(netloc, {
            "schemes": set(), "has_play": False, "endpoints": set(),
        })
        info["schemes"].add(parts.scheme)
        info["endpoints"].add(endpoint)
        if parts.path.startswith("/play/"):
            info["has_play"] = True

    candidate_hosts = []
    for netloc in sorted(hosts_info):
        info = hosts_info[netloc]
        hostname = urlsplit("//" + netloc).hostname or ""
        try:
            is_ip = True
            ipaddress.ip_address(hostname)
        except ValueError:
            is_ip = False
        if not is_ip and not info["has_play"]:
            continue
        scheme = "http" if "http" in info["schemes"] else "https"
        candidate_hosts.append({
            "host": netloc,
            "scheme": scheme,
            "is_ip": is_ip,
            "has_play": info["has_play"],
            "playlist_url": f"{scheme}://{netloc}/playlist.m3u8",
        })
    return {
        "entries": entries,
        "known_urls": known_urls,
        "known_endpoints": known_endpoints,
        "hosts": hosts_info,
        "candidate_hosts": candidate_hosts,
        "sources": dict(sources),
        "urls_distintas": len(known_endpoints),
    }


def fetch_playlist_text(url: str, timeout: float = 10.0) -> dict:
    """Baja una lista pública de servidor (GET único, tamaño acotado)."""
    started = time.monotonic()
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "audio/x-mpegurl, application/x-mpegURL, text/plain, */*",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
            status = getattr(response, "status", 200)
            final_url = response.geturl() or url
    except urllib.error.HTTPError as error:
        return {"ok": False, "status": error.code, "error": f"HTTP {error.code}",
                "seconds": round(time.monotonic() - started, 1)}
    except Exception as error:  # URLError, timeout, SSL, DNS
        return {"ok": False, "status": None, "error": (type(error).__name__ + ": " + str(error))[:180],
                "seconds": round(time.monotonic() - started, 1)}
    if len(raw) > MAX_BYTES:
        return {"ok": False, "status": status, "error": "respuesta demasiado grande",
                "seconds": round(time.monotonic() - started, 1)}
    text = raw.decode("utf-8", errors="replace")
    if "#EXTM3U" not in text[:4000] and "#EXTINF" not in text[:4000]:
        return {"ok": False, "status": status, "error": "no es M3U",
                "seconds": round(time.monotonic() - started, 1)}
    return {
        "ok": True,
        "status": status,
        "text": text,
        "final_url": final_url,
        "bytes": len(raw),
        "seconds": round(time.monotonic() - started, 1),
    }


def parse_server_playlist(text: str, base_url: str) -> list[dict]:
    """Entradas de canal de una lista de servidor, resolviendo URLs relativas."""
    lines = str(text or "").splitlines()
    out: list[dict] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.startswith("#EXTINF"):
            index += 1
            continue
        attrs = dict(ATTR.findall(line.split(",", 1)[0]))
        name = line.rsplit(",", 1)[-1].strip() if "," in line else ""
        index += 1
        while index < len(lines) and lines[index].startswith("#") and not lines[index].startswith("#EXTINF"):
            index += 1
        raw_url = ""
        if index < len(lines):
            raw_url = lines[index].strip()
            index += 1
        if not name or not raw_url or raw_url.startswith("#"):
            continue
        url = urljoin(base_url, raw_url)
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            continue
        # Una lista HLS de un solo canal trae segmentos .ts; no es catálogo de canales.
        if parts.path.lower().endswith((".ts", ".aac", ".mp3", ".m4s", ".mp4")):
            continue
        out.append({
            "name": name,
            "group": attrs.get("group-title", ""),
            "tvg_id": attrs.get("tvg-id", ""),
            "url": url,
        })
    return out


def server_label_keys(label: str) -> list[str]:
    """Claves normalizadas de una etiqueta de servidor (índice, token y HD2)."""
    text = str(label or "").strip()
    if not text:
        return []
    base = PLAY_TOKEN.sub("", text)
    variants: list[str] = []

    def add_variant(value: str) -> None:
        value = " ".join(str(value or "").split())
        if value and value not in variants:
            variants.append(value)

    for candidate in (text, base):
        if not candidate:
            continue
        add_variant(candidate)
        stripped = LEADING_INDEX.sub("", candidate)
        if stripped != candidate:
            add_variant(stripped)
    for value in list(variants):
        cleaned_hd = HD_DIGIT.sub(" ", value)
        if cleaned_hd != value:
            add_variant(cleaned_hd)
    keys: list[str] = []
    for value in variants:
        cleaned = pe._clean_name(value).replace(" - ", " ")
        key = rp.normalize_name(cleaned)
        if key and key not in keys:
            keys.append(key)
    return keys


def build_entity_index(entities: dict[str, dict]) -> tuple[dict[str, dict], dict[str, dict]]:
    key_to_entity: dict[str, dict] = {}
    id_to_entity: dict[str, dict] = {}
    for entity in entities.values():
        id_to_entity[str(entity["id"])] = entity
        for key in entity.get("keys", []):
            key_to_entity.setdefault(str(key), entity)
        name_key = pe._name_key(entity.get("name") or "")
        if name_key:
            key_to_entity.setdefault(name_key, entity)
        for collection in ("active", "trash_layout", "trash_block", "trash_backups"):
            for item in entity.get(collection) or []:
                tvg_id = item.get("tvg_id")
                if tvg_id:
                    id_to_entity.setdefault(str(tvg_id), entity)
        for owner in entity.get("owners") or []:
            owner_id = owner.get("owner_id")
            if owner_id:
                id_to_entity.setdefault(str(owner_id), entity)
    return key_to_entity, id_to_entity


def entity_state(entity: dict) -> str:
    labels = []
    for item in entity.get("active") or []:
        if item.get("kind") == "provider":
            continue
        label = {"1.m3u": "Lista 1", "2.m3u": "Lista 2"}.get(item.get("list") or "", "")
        if label and label not in labels:
            labels.append(label)
    if labels:
        order = {"Lista 1": 0, "Lista 2": 1}
        return " + ".join(sorted(labels, key=lambda value: order.get(value, 9)))
    if entity.get("owners") or entity.get("trash_backups"):
        return "solo respaldo/papelera"
    return "solo papelera"


def is_active_entity(entity: dict) -> bool:
    return entity_state(entity).startswith("Lista ")


def state_endpoint_id(host: str, endpoint: tuple[str, str, str]) -> str:
    """Huella corta de un endpoint (no se guardan rutas HLS crudas en git)."""
    netloc, path, query = endpoint
    prefix = "" if netloc == host else f"//{netloc}"
    raw = prefix + (path or "/") + (("?" + query) if query else "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def normalize_state_endpoint(host: str, value: str) -> str:
    """Acepta huellas nuevas o rutas crudas del estado anterior y las convierte en huella."""
    value = str(value)
    if re.fullmatch(r"[0-9a-f]{16}", value):
        return value
    if value.startswith("//"):
        rest = value[2:]
        netloc, _, tail = rest.partition("/")
        path, _, query = tail.partition("?")
        endpoint = (netloc, "/" + path if path else "/", query)
    else:
        path, _, query = value.partition("?")
        endpoint = (host, path or "/", query)
    return state_endpoint_id(host, endpoint)


def match_entity(label: str, key_to_entity: dict[str, dict]) -> tuple[dict | None, str]:
    for key in server_label_keys(label):
        entity = key_to_entity.get(key)
        if entity is not None:
            return entity, key
    return None, ""


def load_state(path: Path | None) -> dict:
    if path is None or not Path(path).is_file():
        return {"schema": 1, "hosts": {}}
    doc = _read_json(Path(path), {})
    if not isinstance(doc, dict) or not isinstance(doc.get("hosts"), dict):
        return {"schema": 1, "hosts": {}}
    return doc


def write_state(path: Path, doc: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
    try:
        original = path.read_bytes()
        crlf = b"\r\n" in original
    except OSError:
        crlf = False
    if crlf:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))


def analyze_playlists(
    inventory: dict,
    entities: dict[str, dict],
    fetched: dict[str, dict],
    previous_state: dict[str, list[str]] | None = None,
) -> dict:
    """Compara las listas bajadas con el inventario y arma los candidatos.

    Si ``previous_state`` no es None, cada host desconocido entra en línea base
    (se guardan sus endpoints sin reportarlos) y en los hosts ya vistos solo se
    reportan endpoints nuevos para canales activos.
    """
    key_to_entity, id_to_entity = build_entity_index(entities)

    host_entity_endpoints: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    for entry in inventory["entries"]:
        endpoint = canonical_endpoint(entry["url"])
        entity = None
        if entry.get("tvg_id"):
            entity = id_to_entity.get(str(entry["tvg_id"]))
        if entity is None:
            entity, _key = match_entity(entry.get("name") or "", key_to_entity)
        if entity is not None:
            host_entity_endpoints[endpoint[0]][str(entity["id"])].add(endpoint)

    servers: list[dict] = []
    candidates: list[dict] = []
    state_updates: dict[str, list[str]] = {}
    seen_candidate_endpoints: set[tuple[str, str, str]] = set()
    for host_info in inventory["candidate_hosts"]:
        host = host_info["host"]
        result = fetched.get(host) or {"ok": False, "error": "no consultado"}
        server = {
            "host": host,
            "ok": False,
            "status": result.get("status"),
            "error": result.get("error") or "",
            "entries": 0,
            "known": 0,
            "seen": 0,
            "new": 0,
            "baseline": False,
            "new_known_channel": 0,
            "new_other": 0,
        }
        if not result.get("ok"):
            servers.append(server)
            continue
        items = parse_server_playlist(
            result.get("text") or "",
            result.get("final_url") or host_info["playlist_url"],
        )
        if not items:
            server["error"] = "sin entradas de canal"
            servers.append(server)
            continue
        unique_items: list[dict] = []
        unique_endpoints: set[tuple[str, str, str]] = set()
        for item in items:
            endpoint = canonical_endpoint(item["url"])
            if endpoint in unique_endpoints:
                continue
            unique_endpoints.add(endpoint)
            unique_items.append(item)
        server["ok"] = True
        server["entries"] = len(unique_items)
        listed_endpoints = unique_endpoints
        current_keys = sorted(state_endpoint_id(host, endpoint) for endpoint in listed_endpoints)
        if previous_state is not None:
            if host not in previous_state:
                server["baseline"] = True
                prev_keys: set[str] = set()
            else:
                prev_keys = set(previous_state.get(host) or [])
            state_updates[host] = sorted(prev_keys | set(current_keys))
        else:
            prev_keys = set()
            state_updates[host] = current_keys
        for item in unique_items:
            endpoint = canonical_endpoint(item["url"])
            key = state_endpoint_id(host, endpoint)
            if endpoint in inventory["known_endpoints"]:
                server["known"] += 1
                continue
            if server["baseline"] or key in prev_keys:
                server["seen"] += 1
                continue
            server["new"] += 1
            entity, matched_key = match_entity(item["name"], key_to_entity)
            if entity is None or not is_active_entity(entity):
                server["new_other"] += 1
                continue
            if endpoint in seen_candidate_endpoints:
                continue
            seen_candidate_endpoints.add(endpoint)
            existing = host_entity_endpoints.get(endpoint[0], {}).get(str(entity["id"]), set())
            missing = [value for value in existing if value not in listed_endpoints]
            candidates.append({
                "url": item["url"],
                "server": endpoint[0],
                "playlist_server": host,
                "label": item["name"],
                "matched_key": matched_key,
                "channel": entity["name"],
                "channel_id": entity["id"],
                "state": entity_state(entity),
                "existing_on_host": len(existing),
                "missing_on_host": len(missing),
            })
            server["new_known_channel"] += 1
        servers.append(server)

    candidates.sort(key=lambda item: (
        (item.get("channel") or "").casefold(), item.get("server") or "", item.get("url") or "",
    ))
    totals = {
        "servidores_inventario": len(inventory["candidate_hosts"]),
        "servidores_consultados": len(fetched),
        "servidores_con_lista": sum(1 for item in servers if item["ok"]),
        "servidores_error": sum(1 for item in servers if not item["ok"]),
        "baseline_hosts": sum(1 for item in servers if item["baseline"]),
        "entradas_servidores": sum(item["entries"] for item in servers),
        "urls_conocidas": sum(item["known"] for item in servers),
        "urls_ya_vistas": sum(item["seen"] for item in servers),
        "urls_nuevas": sum(item["new"] for item in servers),
        "nuevas_canales_conocidos": len(candidates),
        "nuevas_sin_coincidencia": sum(item["new_other"] for item in servers),
    }
    return {
        "servers": servers,
        "candidates": candidates,
        "totals": totals,
        "state_updates": state_updates,
    }


def _probe_candidates(candidates: list[dict], probe_fn, *, timeout: float, workers: int,
                      per_host: int, max_probe: int) -> list[dict]:
    ordered = sorted(candidates, key=lambda item: (
        (item.get("channel") or "").casefold(), item.get("server") or "", item.get("url") or "",
    ))
    if max_probe and max_probe > 0:
        to_probe, rest = ordered[:max_probe], ordered[max_probe:]
    else:
        to_probe, rest = ordered, []
    if to_probe:
        probed = probe_fn(to_probe, timeout=timeout, workers=workers, per_host=per_host)
    else:
        probed = []
    for item in rest:
        item["result"] = None
    return probed + rest


def run_scan(
    root: Path = ROOT,
    catalog_path: Path | None = None,
    *,
    fetch_fn=None,
    fetch_timeout: float = 10.0,
    fetch_workers: int = 16,
    probe_fn=None,
    probe_enabled: bool = True,
    probe_timeout: float = 12.0,
    probe_workers: int = 24,
    per_host: int = 2,
    max_probe: int = 600,
    state_path: Path | None = None,
    update_state: bool = False,
) -> tuple[dict, str, dict]:
    """Corre inventario, consulta de servidores y sondeo de candidatos."""
    root = Path(root)
    inventory = collect_inventory(root, catalog_path)
    entities = pe.build_entities(root, catalog_path)
    fetch_fn = fetch_fn or fetch_playlist_text

    state_doc = load_state(state_path) if state_path is not None else None
    previous_state = None
    if state_doc is not None:
        previous_state = {
            str(host): sorted(normalize_state_endpoint(str(host), item) for item in entries)
            for host, entries in (state_doc.get("hosts") or {}).items()
            if isinstance(entries, list)
        }

    fetched: dict[str, dict] = {}

    def work(host_info: dict) -> tuple[str, dict]:
        try:
            result = fetch_fn(host_info["playlist_url"], timeout=fetch_timeout)
        except Exception as error:
            result = {"ok": False, "status": None, "error": type(error).__name__}
        return host_info["host"], result

    if inventory["candidate_hosts"]:
        with ThreadPoolExecutor(max_workers=max(1, fetch_workers)) as pool:
            for host, result in pool.map(work, inventory["candidate_hosts"]):
                fetched[host] = result

    analysis = analyze_playlists(inventory, entities, fetched, previous_state)
    candidates = analysis["candidates"]
    pfn = probe_fn or rp.probe_candidates
    if probe_enabled and candidates:
        candidates = _probe_candidates(
            candidates, pfn, timeout=probe_timeout, workers=probe_workers,
            per_host=per_host, max_probe=max_probe,
        )
    else:
        for item in candidates:
            item["result"] = None

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    state_changed = False
    if state_doc is not None and update_state and analysis.get("state_updates"):
        hosts = state_doc.setdefault("hosts", {})
        for host, endpoints in sorted(analysis["state_updates"].items()):
            old = hosts.get(host)
            old_list = sorted(str(item) for item in old) if isinstance(old, list) else None
            new_list = sorted(str(item) for item in endpoints)
            if old_list != new_list:
                hosts[host] = new_list
                state_changed = True
        if state_changed:
            state_doc["schema"] = 1
            state_doc["updated"] = now
            state_doc["hosts"] = dict(sorted(hosts.items()))
            if state_path is not None:
                write_state(Path(state_path), state_doc)

    summary = {
        **analysis["totals"],
        "urls_inventario": inventory["urls_distintas"],
        "fuentes": inventory["sources"],
        "estado_actualizado": state_changed,
        "probados": sum(1 for item in candidates if item.get("result")),
        "abren": sum(1 for item in candidates if (item.get("result") or {}).get("ok")),
        "no_abren": sum(1 for item in candidates
                        if item.get("result") and not (item.get("result") or {}).get("ok")),
        "sin_probar": sum(1 for item in candidates if not item.get("result")),
    }
    report, markdown = build_report(candidates, analysis["servers"], summary, now)
    return report, markdown, inventory


def _cell(value) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ").strip()


def build_report(candidates: list[dict], servers: list[dict], summary: dict,
                 generated_at: str) -> tuple[dict, str]:
    probed = [item for item in candidates if item.get("result")]
    recovered = [item for item in probed if (item.get("result") or {}).get("ok")]
    report = {
        "schema": 1,
        "generated_at": generated_at,
        "summary": summary,
        "servers": servers,
        "candidates": candidates,
    }
    lines = [
        "# Revisión semanal de servidores",
        "",
        f"Generado: `{generated_at}`",
        "",
        f"- Servidores en inventario: **{summary.get('servidores_inventario', 0)}** "
        f"(consultados: **{summary.get('servidores_consultados', 0)}**, "
        f"con lista: **{summary.get('servidores_con_lista', 0)}**, "
        f"error/sin lista: **{summary.get('servidores_error', 0)}**)",
        f"- URLs conocidas en el inventario: **{summary.get('urls_inventario', 0)}**",
        f"- Entradas en listas de servidores: **{summary.get('entradas_servidores', 0)}** · "
        f"ya conocidas: **{summary.get('urls_conocidas', 0)}** · "
        f"ya vistas antes: **{summary.get('urls_ya_vistas', 0)}** · "
        f"URLs nuevas: **{summary.get('urls_nuevas', 0)}**",
        f"- Hosts en línea base (primera lectura): **{summary.get('baseline_hosts', 0)}**",
        f"- Nuevas señales de canales activos conocidos: **{summary.get('nuevas_canales_conocidos', 0)}** · "
        f"abren: **{summary.get('abren', 0)}** · no abren: **{summary.get('no_abren', 0)}**",
        "- Entradas del inventario por fuente: "
        + ", ".join(f"{name}={count}" for name, count in sorted((summary.get("fuentes") or {}).items())),
        "",
    ]
    if not candidates:
        lines.append("No aparecieron URLs nuevas de canales conocidos en los servidores revisados.")
    elif not probed:
        lines.append("Hay URLs nuevas de canales conocidos sin probar en esta corrida.")
    elif not recovered:
        lines.append("Las URLs nuevas de canales conocidos no abrieron en esta revisión.")
    else:
        lines += [
            "## Nuevas señales de canales conocidos (abren)",
            "",
            "| Canal conocido | Estado | Servidor | Etiqueta del servidor | Señal previa en el servidor | Video |",
            "|---|---|---|---|---|---|",
        ]
        for candidate in recovered[:250]:
            result = candidate.get("result") or {}
            existing = int(candidate.get("existing_on_host") or 0)
            missing = int(candidate.get("missing_on_host") or 0)
            if existing:
                previous = (
                    f"Sí; {missing} URL(s) previa(s) ya no aparecen (posible cambio de URL)"
                    if missing else f"Sí; ya tiene {existing} señal(es) en este servidor"
                )
            else:
                previous = "No; servidor nuevo para este canal"
            video = f"{result.get('width')}x{result.get('height')}" + (
                f" {result.get('fps')} fps" if result.get("fps") else ""
            )
            lines.append(
                f"| {_cell(candidate.get('channel'))} | {_cell(candidate.get('state'))} | "
                f"{_cell(candidate.get('server'))} | {_cell(candidate.get('label'))} | "
                f"{_cell(previous)} | {_cell(video)} |"
            )
        if len(recovered) > 250:
            lines.append(f"\n(Se listan 250 de {len(recovered)}; el resto está en el JSON adjunto.)")
        lines += [
            "",
            "Son señales nuevas en las listas públicas de servidores ya usados por el catálogo: "
            "el mismo nombre no garantiza el mismo feed ni que sea clon; confirmar con audio/fotograma "
            "y guía antes de agregar o cambiar a respaldo. No se modificó nada; las URLs candidatas "
            "están en el artefacto JSON `revision-servidores`.",
        ]
    return report, "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--catalog", type=Path, default=None)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--out-md", type=Path)
    parser.add_argument("--state", type=Path, default=None,
                        help="estado semanal por host (por defecto data/servidores-estado.json)")
    parser.add_argument("--no-state", action="store_true",
                        help="ignora el estado y reporta todo lo que no está en el inventario")
    parser.add_argument("--no-probe", action="store_true")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--probe-timeout", type=float, default=12.0)
    parser.add_argument("--probe-workers", type=int, default=24)
    parser.add_argument("--per-host", type=int, default=2)
    parser.add_argument("--max-probe", type=int, default=600)
    args = parser.parse_args()
    state_path = None
    if not args.no_state:
        state_path = args.state or (args.root / "data" / "servidores-estado.json")
    report, markdown, _inventory = run_scan(
        args.root, args.catalog,
        fetch_timeout=args.timeout, fetch_workers=args.workers,
        probe_enabled=not args.no_probe, probe_timeout=args.probe_timeout,
        probe_workers=args.probe_workers, per_host=args.per_host, max_probe=args.max_probe,
        state_path=state_path, update_state=state_path is not None,
    )
    if args.out_json:
        args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.out_md:
        args.out_md.write_text(markdown, encoding="utf-8")
    summary = report["summary"]
    print(
        f"Servidores: inventario={summary.get('servidores_inventario', 0)} "
        f"consultados={summary.get('servidores_consultados', 0)} "
        f"con_lista={summary.get('servidores_con_lista', 0)} "
        f"error={summary.get('servidores_error', 0)}",
        flush=True,
    )
    print(
        f"Entradas={summary.get('entradas_servidores', 0)} conocidas={summary.get('urls_conocidas', 0)} "
        f"vistas_antes={summary.get('urls_ya_vistas', 0)} nuevas={summary.get('urls_nuevas', 0)} "
        f"de_canales_conocidos={summary.get('nuevas_canales_conocidos', 0)} "
        f"abren={summary.get('abren', 0)} no_abren={summary.get('no_abren', 0)} "
        f"estado_cambiado={summary.get('estado_actualizado', False)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
