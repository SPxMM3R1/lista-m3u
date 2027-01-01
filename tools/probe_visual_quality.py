"""Calidad visual estimada de una señal en vivo (2026-12-10; motion blur 2026-12-27; blur reforzado 2027-01-01).

No hay referencia (no existe el máster), así que no se puede VMAF/SSIM absoluto. Se miden
artefactos sin referencia sobre 5 s decodificados:

- ``bpp``: bits por píxel y cuadro, calculado con el bitrate/resolución/fps ya medidos;
- ``block``: media de ``blockdetect`` (más alto = más bloqueo);
- ``blur``: media de ``blurdetect`` (más alto = más desenfoque);
- ``motion_blur``: 0–100 (más alto = peor), producto del exceso de ``blur`` y la intensidad de
  movimiento de ``vmafmotion`` por cuadro (se descarta el 5 % más alto para cortes de escena).
  Si el ffmpeg no trae ``vmafmotion``, el probe sigue con bloqueo/desenfoque y sin este campo.

El puntaje 0–100 combina 50% bpp, 25% bloqueo y 25% desenfoque. Desde 2027-01-01 el
desenfoque estático pesa más (``BLUR_STEP`` = 12, antes 8) y la resta por ``motion_blur`` llega
hasta ``MOTION_BLUR_MAX_PENALTY`` (25 puntos visuales, antes 15). Es una estimación: el contenido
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
BLUR_STEP = 12.0  # 2027-01-01: más penalización al desenfoque (antes 8).
# Motion blur (2026-12-27; más penalización 2027-01-01): más alto = peor; resta hasta 25 puntos.
MOTION_REF = 8.0
MOTION_BLUR_SPAN = 6.0
MOTION_BLUR_MAX_PENALTY = 25.0
NUMBER = re.compile(r"^lavfi\.(block|blur)=([0-9.]+)$")
VALUE_LINE = re.compile(r"^lavfi\.(block|blur|vmafmotion\.score)=([0-9.]+)$")
FRAME_LINE = re.compile(r"^frame:(\d+)\b")


def clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def visual_score(block: float, blur: float, bpp: float, motion_blur: float = 0.0) -> float:
    """Puntaje 0–100; más alto es mejor. Fórmula documentada y usada por el ranking."""
    block_score = clamp(100.0 - max(0.0, block - BLOCK_FLOOR) * BLOCK_STEP)
    blur_score = clamp(100.0 - max(0.0, blur - BLUR_FLOOR) * BLUR_STEP)
    bpp_score = clamp(100.0 * bpp / BPP_TARGET)
    base = 0.50 * bpp_score + 0.25 * block_score + 0.25 * blur_score
    penalty = MOTION_BLUR_MAX_PENALTY * clamp(float(motion_blur or 0.0)) / 100.0
    return round(max(0.0, base - penalty), 1)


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


def parse_motion_blur(text: str) -> float | None:
    """0–100 a partir de los cuadros con ``blur`` y ``vmafmotion.score``; None si no vinieron."""
    frames: dict[int, dict[str, float]] = {}
    current = 0
    for raw in text.splitlines():
        line = raw.strip()
        frame_match = FRAME_LINE.match(line)
        if frame_match:
            current = int(frame_match.group(1))
            frames.setdefault(current, {})
            continue
        match = VALUE_LINE.match(line)
        if not match:
            continue
        frames.setdefault(current, {})[match.group(1)] = float(match.group(2))
    products: list[float] = []
    for values in frames.values():
        blur = values.get("blur")
        motion = values.get("vmafmotion.score")
        if blur is None or motion is None:
            continue
        blur_part = clamp((blur - BLUR_FLOOR) / MOTION_BLUR_SPAN)
        motion_part = clamp(motion / MOTION_REF)
        products.append(blur_part * motion_part)
    if not products:
        return None
    products.sort()
    trim = len(products) // 20  # el 5 % más alto son cortes de escena, no motion blur
    kept = products[: len(products) - trim] if trim else products
    return round(100.0 * sum(kept) / len(kept), 1)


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


def _run_visual_filters(url: str, filters: str) -> str:
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "info",
        "-user_agent", "Mozilla/5.0", "-rw_timeout", "10000000",
        "-i", url, "-t", str(SECONDS), "-map", "0:v:0", "-an",
        "-vf", filters,
        "-f", "null", "-",
    ]
    try:
        with probe_stability._host_slot(url):
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=TIMEOUT,
                encoding="utf-8", errors="replace",
            )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout + "\n" + result.stderr


def read_visual(url: str, quality: dict) -> dict | None:
    """Lee 5 s y devuelve bpp/block/blur/motion_blur/puntaje; None si no se pudo medir."""
    text = _run_visual_filters(
        url, "blockdetect,blurdetect,vmafmotion,metadata=mode=print:file=-"
    )
    block, blur = parse_metrics(text)
    motion_blur = parse_motion_blur(text)
    if block is None or blur is None:
        # ffmpeg sin vmafmotion (o fallo del filtro): sigue con el probe anterior.
        text = _run_visual_filters(url, "blockdetect,blurdetect,metadata=mode=print:file=-")
        block, blur = parse_metrics(text)
        motion_blur = None
    if block is None or blur is None:
        return None
    bpp = bpp_of(quality)
    if bpp <= 0:
        return None
    result = {
        "bpp": round(bpp, 5),
        "block": round(block, 3),
        "blur": round(blur, 3),
    }
    if motion_blur is not None:
        result["motion_blur"] = motion_blur
    result["score"] = visual_score(block, blur, bpp, motion_blur or 0.0)
    return result
