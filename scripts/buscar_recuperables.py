#!/usr/bin/env python3
"""Busca feeds propios de canales recuperables, los valida y restaura.

El workflow lo corre a diario. Publica en GitHub una consulta por cada canal
caído, baja los archivos que las mencionan, prueba las URLs dos veces y llama a
`restaurar_xite.py` con la primera que abra.

Solo restaura canales que sigan en `data/canales-recuperables.json`; nunca inventa
canales ni toca Lista 2.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import restaurar_canal  # noqa: E402

REGISTRY = ROOT / "data" / "canales-recuperables.json"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
SLEEP_SECONDS = 25
MAX_FILES = 10
MAX_CANDIDATES = 3


def api(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "lista-m3u-xite",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def raw(repo: str, path: str) -> str:
    url = f"https://raw.githubusercontent.com/{repo}/HEAD/{urllib.parse.quote(path, safe='/')}"
    request = urllib.request.Request(url, headers={"User-Agent": "lista-m3u-xite"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read(4_000_000).decode("utf-8", errors="replace")


def candidates_for(name: str, query: str | None = None) -> list[str]:
    if not TOKEN:
        print("Sin GITHUB_TOKEN; no se puede buscar.", file=sys.stderr)
        return []
    query = query or f'"{name}" m3u8'
    try:
        result = api(
            "https://api.github.com/search/code?"
            + urllib.parse.urlencode({"q": query, "per_page": MAX_FILES})
        )
    except urllib.error.HTTPError as error:
        print(f"Búsqueda {name}: HTTP {error.code}", file=sys.stderr)
        return []

    found: list[str] = []
    for item in result.get("items", []):
        repo = item.get("repository", {}).get("full_name", "")
        if repo == "SPxMM3R1/lista-m3u":
            continue
        try:
            text = raw(repo, item["path"])
        except Exception as error:
            print(f"  no se pudo leer {repo}/{item['path']}: {error}", file=sys.stderr)
            continue
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if not line.startswith("#EXTINF") or name.lower() not in line.lower():
                continue
            if index + 1 >= len(lines):
                continue
            url = lines[index + 1].strip()
            if not url.startswith("http") or "xite-rakuten.amagi.tv" in url:
                continue
            if "hardcoremedia" in url:
                continue
            if url not in found:
                found.append(url)
    return found


def opens(url: str) -> bool:
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-user_agent",
        "Mozilla/5.0",
        "-rw_timeout",
        "15000000",
        "-i",
        url,
        "-t",
        "3",
        "-f",
        "null",
        "-",
    ]
    for _ in range(2):
        try:
            result = subprocess.run(command, capture_output=True, timeout=25)
        except Exception:
            return False
        if result.returncode != 0:
            return False
        time.sleep(2)
    return True


def main() -> int:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    current = (ROOT / "m3u.m3u").read_text(encoding="utf-8-sig")
    stream = json.loads((ROOT / "stream-overrides.json").read_text(encoding="utf-8"))
    used = {item.get("url", "") for item in stream.get("channels", {}).values()}
    restored = 0
    for entry in registry.get("channels", []):
        name = entry.get("display_name") or entry.get("source_name") or ""
        if not name:
            continue
        print(f"Buscando {name}...")
        search = entry.get("search") or [f'"{name}" m3u8']
        candidates = candidates_for(name, search[0])
        if not candidates:
            print("  sin candidatos")
            continue
        for url in candidates[:MAX_CANDIDATES]:
            if url in current or url in used:
                print("  ya está en uso; se descarta")
                continue
            print(f"  probando {url[:100]}")
            if opens(url):
                print(f"  abre: {url}")
                if restaurar_canal.restore(entry["tvg_id"], url):
                    restored += 1
                    used.add(url)
                break
            print("  no abre")
        time.sleep(SLEEP_SECONDS)
    print(f"Restaurados: {restored}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
