"""Estabilidad de una señal en vivo (2026-12-08, pedido del usuario).

«Lo principal será estabilidad, después resolución y bitrate.» Se lee la señal STABILITY_SECONDS
segundos en vivo con ffmpeg (sin decodificar: copia a null), como si se estuviera viendo, y se
cuentan:

- cortes: más de STALL_SECONDS de reloj sin que avance el tiempo del video;
- errores: líneas de ffmpeg de red o de transporte (segmento o lista que no baja, HTTP, conexión,
  datos inválidos, pérdida de paquetes TS). Los avisos del decodificador al entrar a mitad de un
  GOP («non-existing PPS 0 referenced», «no frame!») no cuentan: salen en casi todas las señales
  (diagnóstico del 2026-12-08 en Actions) y no son cortes;
- si llegó a los STABILITY_SECONDS de video antes de STABILITY_TIMEOUT.

Puntaje del día: 100 − 25 por corte − 5 por error (máx. 10), 0 si no llegó. La medición diaria
(`scripts/measure_backup_quality.py`) promedia los últimos 7 días (`scripts/backup_ranking.py`).
"""
from __future__ import annotations

import re
import subprocess
import threading
import time
from collections import defaultdict
from urllib.parse import urlparse

STABILITY_SECONDS = 30
STALL_SECONDS = 3.0
STABILITY_TIMEOUT = 75
MAX_PER_HOST = 3

# Solo errores de red o de transporte; nunca los avisos de los decodificadores ([h264 @ …]).
NETWORK_ERROR = re.compile(r"segment|playlist|HTTP|Connection|timed out|reset by peer|Invalid data|"
                           r"I/O error|reconnect|Continuity check|Packet corrupt|PES packet size", re.I)
DECODER_PREFIX = re.compile(r"^\[(h264|hevc|NULL|aac|mp2|mp3|ac3|eac3|mpeg2video) @")


def is_stream_error(line: str) -> bool:
    line = line.strip()
    return bool(line) and not DECODER_PREFIX.match(line) and bool(NETWORK_ERROR.search(line))


_host_limits: dict[str, threading.Semaphore] = defaultdict(lambda: threading.Semaphore(MAX_PER_HOST))
_host_lock = threading.Lock()


def _host_slot(url: str) -> threading.Semaphore:
    """Como mucho MAX_PER_HOST lecturas a la vez por servidor (181.78.12.119 cortó conexiones)."""
    with _host_lock:
        return _host_limits[urlparse(url).netloc]


def score(reached: bool, stalls: int, errors: int) -> int:
    if not reached:
        return 0
    return max(0, 100 - 25 * stalls - 5 * min(errors, 10))


def parse_progress(samples: list[tuple[float, float]]) -> tuple[float, int]:
    """(segundos de video alcanzados, cortes) simulando un reproductor con los pares
    (reloj, tiempo del video): empieza a reproducir con el primer dato y hay corte cuando lo que
    debería mostrar pasa en más de STALL_SECONDS a lo ya bajado. Los segmentos HLS llegan de a
    saltos (cada 2–10 s): eso no es corte mientras quede colchón."""
    stalls = 0
    reached = 0.0
    offset = None
    for wall, media in samples:
        if offset is None:
            if media <= 0:
                continue
            offset = wall - media
            reached = media
            continue
        playhead = wall - offset
        if playhead > reached + STALL_SECONDS:
            stalls += 1
            # Se recarga: sigue desde donde quedó lo bajado.
            offset = wall - reached
        reached = max(reached, media)
    return reached, stalls


def read_live(url: str) -> dict:
    """Lee la señal en vivo y devuelve {"segundos", "cortes", "errores", "puntaje"}."""
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
               "-user_agent", "Mozilla/5.0", "-rw_timeout", "10000000", "-i", url,
               "-t", str(STABILITY_SECONDS), "-map", "0", "-c", "copy", "-f", "null", "-",
               "-progress", "pipe:1", "-stats_period", "0.5"]
    samples: list[tuple[float, float]] = []
    errors: list[str] = []
    with _host_slot(url):
        start = time.monotonic()
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except OSError:
            return {"segundos": 0.0, "cortes": 0, "errores": 0, "puntaje": 0}
        reader = threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True)
        reader.start()
        timer = threading.Timer(STABILITY_TIMEOUT, process.kill)
        timer.start()
        try:
            for line in process.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us":
                    try:
                        samples.append((time.monotonic() - start, int(value) / 1_000_000))
                    except ValueError:
                        pass
            process.wait()
        finally:
            timer.cancel()
        reader.join(timeout=2)
    seconds, stalls = parse_progress(samples)
    reached = seconds >= STABILITY_SECONDS - 1
    error_count = sum(1 for line in errors if is_stream_error(line))
    return {"segundos": round(seconds, 1), "cortes": stalls, "errores": error_count,
            "puntaje": score(reached, stalls, error_count)}
