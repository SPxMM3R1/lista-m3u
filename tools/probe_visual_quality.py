"""Calidad visual estimada de una señal en vivo (2026-12-10).

No hay referencia (no existe el máster), así que no se puede VMAF/SSIM absoluto. Se miden
artefactos sin referencia sobre 5 s decodificados:

- ``bpp``: bits por píxel y cuadro, calculado con el bitrate/resolución/fps ya medidos;
- ``block``: media de ``blockdetect`` (más alto = más bloqueo);
- ``blur``: media de ``blurdetect`` (más alto = más desenfoque).

El puntaje 0–100 combina 50% bpp, 25% bloqueo y 25% desenfoque. Es una estimación: el contenido
(movimiento, textura) cambia los valores absolutos, por eso el ranking solo lo usa cuando existe
y cae al criterio resolución/bitrate cuando no.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import probe_stability  # noqa: E402

SECONDS = 5
TIMEOUT = 35
BPP_TARGET = 0.10
BLOCK_FLOOR = 1.5
BLOCK_STEP = 20.0
BLUR_FLOOR = 4.0
BLUR_STEP = 8.0
NUMBER = re.compile(r"^lavfi\.(block|blur)=([0-9.]+)$")


def clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def visual_score(block: float, blur: float, bpp: float) -> float:
    """Puntaje 0–100; más alto es mejor. Fórmula documentada y usada por el ranking."""
    block_score = clamp(100.0 - max(0.0, block - BLOCK_FLOOR) * BLOCK_STEP)
    blur_score = clamp(100.0 - max(0.0, blur - BLUR_FLOOR) * BLUR_STEP)
    bpp_score = clamp(100.0 * bpp / BPP_TARGET)
    return round(0.50 * bpp_score + 0.25 * block_score + 0.25 * blur_score, 1)


def parse_metrics(text: str) -> tuple[float | None, float | None]:
    blocks: list[float] = []
    blurs: list[float] = []
    for line in text.splitlines():
        match = NUMBER.match(line.strip())
        if not match:
            continue
        value = float(match.group(2))
        (blocks if match.group(1) == "block" else blurs).append(value)
    block = sum(blocks) / len(blocks) if blocks else None
    blur = sum(blurs) / len(blurs) if blurs else None
    return block, blur


def bpp_of(quality: dict) -> float:
    try:
        width = int(quality.get("width") or 0)
        height = int(quality.get("height") or 0)
        kbps = int(quality.get("kbps") or 0)
        fps = float(quality.get("fps") or 0)
    except (TypeError, ValueError):
        return 0.0
    if min(width, height, kbps, fps) <= 0:
        return 0.0
    return kbps * 1000.0 / (width * height * fps)


def read_visual(url: str, quality: dict) -> dict | None:
    """Lee 5 s y devuelve bpp/block/blur/puntaje; None si no se pudo medir."""
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "info",
        "-user_agent", "Mozilla/5.0", "-rw_timeout", "10000000",
        "-i", url, "-t", str(SECONDS), "-map", "0:v:0", "-an",
        "-vf", "blockdetect,blurdetect,metadata=mode=print:file=-",
        "-f", "null", "-",
    ]
    try:
        with probe_stability._host_slot(url):
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=TIMEOUT,
                encoding="utf-8", errors="replace",
            )
    except (OSError, subprocess.TimeoutExpired):
        return None
    block, blur = parse_metrics(result.stdout + "\n" + result.stderr)
    if block is None or blur is None:
        return None
    bpp = bpp_of(quality)
    if bpp <= 0:
        return None
    return {
        "bpp": round(bpp, 5),
        "block": round(block, 3),
        "blur": round(blur, 3),
        "score": visual_score(block, blur, bpp),
    }
