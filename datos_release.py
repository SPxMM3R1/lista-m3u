#!/usr/bin/env python3
"""Archivos generados que viven en un release fijo, no en git (2026-12-04).

El EPG (epg.xml, epg-2.xml), el catálogo (channel-catalog.m3u), el estado de la guía (epg/ sin
epg/manual/, empaquetado en epg-estado.tar.gz) y los dos estados de EPG cambian en cada corrida.
Commitearlos hacía crecer el repositorio en varios MB por publicación. Ahora cada corrida:

- ``pull``: baja los archivos del release antes de usarlos. Guarda copias de lo publicado en
  ``publicado/`` (para decidir si una corrida solo quitó programas terminados).
- ``push``: sube los archivos cambiados al mismo release (``--clobber``), sin commit.

La app no depende del tag: su guía llega por el ``x-tvg-url`` de cada M3U (URL del release).
Si el release aún no existe, ``pull`` deja que se use la copia de git (solo durante la transición).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "SPxMM3R1/lista-m3u")
TAG = os.environ.get("DATOS_RELEASE", "datos")
PUBLIC_BASE = f"https://github.com/{REPO}/releases/download/{TAG}"
PUBLISHED_DIR = Path("publicado")
PACK = "epg-estado.tar.gz"
# Archivo suelto en el release -> ruta local que lo usa el runner.
LOOSE = ("epg.xml", "epg-2.xml", "channel-catalog.m3u", "epg-run-state.json", "epg-pending.json")
ALL_ASSETS = LOOSE + (PACK,)


def _gh(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True)


def public_url(name: str) -> str:
    return f"{PUBLIC_BASE}/{name}"


def pack_state(root: Path = Path(".")) -> Path:
    """Empaqueta epg/ sin epg/manual/ (las correcciones manuales siguen en git)."""
    out = root / PACK
    with tarfile.open(out, "w:gz") as tar:
        for path in sorted((root / "epg").rglob("*")):
            rel = path.relative_to(root)
            if rel.parts[:2] == ("epg", "manual") or not path.is_file():
                continue
            tar.add(path, arcname=str(rel))
    return out


def _extract_state(archive: Path, root: Path = Path(".")) -> None:
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile() or not member.name.startswith("epg/"):
                continue
            if member.name.startswith("epg/manual/"):
                continue
            tar.extract(member, path=root, filter="data")


def _download(name: str, target: Path) -> bool:
    """Descarga público (sin token): el release es público; sigue las redirecciones."""
    try:
        with urllib.request.urlopen(public_url(name), timeout=120) as response, open(target, "wb") as out:
            shutil.copyfileobj(response, out)
        return target.is_file() and target.stat().st_size > 0
    except (urllib.error.URLError, OSError):
        return False


def pull(root: Path = Path(".")) -> list[str]:
    """Baja los archivos del release. Devuelve los que faltaron (se usa la copia de git)."""
    missing: list[str] = []
    downloads = root / ".datos-descarga"
    shutil.rmtree(downloads, ignore_errors=True)
    downloads.mkdir(parents=True)
    for name in ALL_ASSETS:
        target = downloads / name
        if not _download(name, target):
            missing.append(name)
            continue
        if name == PACK:
            _extract_state(target, root)
        else:
            shutil.copyfile(target, root / name)
    PUBLISHED_DIR.mkdir(exist_ok=True)
    for name in ("epg.xml", "epg-2.xml"):
        if (root / name).is_file():
            shutil.copyfile(root / name, PUBLISHED_DIR / name)
    if (root / "epg" / "indice.json").is_file():
        shutil.copyfile(root / "epg" / "indice.json", PUBLISHED_DIR / "indice.json")
    shutil.rmtree(downloads, ignore_errors=True)
    if missing:
        print("datos_release: sin release para", ", ".join(missing), "(se usa la copia de git)")
    return missing


def changed(root: Path = Path(".")) -> list[str]:
    """Archivos sueltos que cambiaron desde el último pull (contra publicado/)."""
    out = []
    for name in LOOSE:
        current = root / name
        if not current.is_file():
            continue
        published = PUBLISHED_DIR / name
        if not published.is_file() or published.read_bytes() != current.read_bytes():
            out.append(name)
    return out


def push_changed(root: Path = Path(".")) -> list[str]:
    """Sube al release lo que cambió. Si algo cambió, el paquete de la guía también sube."""
    names = changed(root)
    if not names:
        return []
    upload = list(names)
    if any(n in names for n in ("epg.xml", "epg-2.xml", "epg-run-state.json", "epg-pending.json")) \
            or (root / PACK).exists():
        upload.append(PACK)
    push(upload, root)
    return upload


def push(names: list[str] | tuple[str, ...], root: Path = Path(".")) -> None:
    """Sube los archivos al release. Crea el release si no existe."""
    files = []
    for name in names:
        if name == PACK:
            files.append(str(pack_state(root)))
        else:
            files.append(str(root / name))
    view = _gh("release", "view", TAG, "--repo", REPO, check=False)
    if view.returncode != 0:
        _gh("release", "create", TAG, "--repo", REPO, "--prerelease",
            "--title", f"Datos generados ({TAG})",
            "--notes", "Archivos generados de lista-m3u. Se actualizan en cada corrida; no editar a mano.")
    _gh("release", "upload", TAG, "--repo", REPO, "--clobber", *files)


if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 2 and sys.argv[1] == "pull":
        pull()
    elif len(sys.argv) >= 2 and sys.argv[1] == "push":
        push(sys.argv[2:] or list(ALL_ASSETS))
    elif len(sys.argv) >= 2 and sys.argv[1] == "push-changed":
        print("subido:", ", ".join(push_changed()) or "nada")
    else:
        raise SystemExit("uso: datos_release.py pull | push [archivo...] | push-changed")
