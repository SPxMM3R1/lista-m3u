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

2026-12-23 (pedido del usuario «Aplica las 3», sobre cómo mejorar la prueba):

- las que compiten por ser la principal se leen STABILITY_LONG_SECONDS; cortes y errores se
  cuentan por cada 30 s para que el puntaje se compare con el de una lectura corta. Desde
  2026-12-30 son la principal, hasta 5 copias cercanas al líder y hasta 2 nuevas prometedoras
  adicionales (`measure_backup_quality.contenders`), no solo las 2 primeras;
- cada corte y error lleva su hora: `discount_shared` no cuenta los que pasaron a la vez en varios
  servidores distintos (fue la red de GitHub, no el canal).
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
STABILITY_LONG_SECONDS = 90
# Margen de reloj sobre los segundos de video pedidos (75 = 30 + 45).
TIMEOUT_MARGIN = STABILITY_TIMEOUT - STABILITY_SECONDS
MAX_PER_HOST = 3
# Corte o error «compartido» (red de GitHub): en SHARED_WINDOW s hubo cortes o errores en al menos
# SHARED_MIN_HOSTS servidores más, y esos son al menos SHARED_SHARE de los servidores que se leían.
SHARED_WINDOW = 5.0
SHARED_MIN_HOSTS = 2
SHARED_SHARE = 0.3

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


def timeout_for(seconds: int) -> int:
    return seconds + TIMEOUT_MARGIN


def score(reached: bool, stalls: int, errors: int, seconds: int = STABILITY_SECONDS) -> int:
    """100 − 25 por corte − 5 por error (máx. 10), contados por cada STABILITY_SECONDS de lectura."""
    if not reached:
        return 0
    per = STABILITY_SECONDS / max(seconds, 1)
    return max(0, round(100 - 25 * stalls * per - 5 * min(errors * per, 10)))


def parse_progress(samples: list[tuple[float, float]]) -> tuple[float, int]:
    reached, stall_times = parse_progress_times(samples)
    return reached, len(stall_times)


def parse_progress_times(samples: list[tuple[float, float]]) -> tuple[float, list[float]]:
    """(segundos de video alcanzados, cortes) simulando un reproductor con los pares
    (reloj, tiempo del video): empieza a reproducir con el primer dato y hay corte cuando lo que
    debería mostrar pasa en más de STALL_SECONDS a lo ya bajado. Los segmentos HLS llegan de a
    saltos (cada 2–10 s): eso no es corte mientras quede colchón."""
    stalls: list[float] = []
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
            stalls.append(wall)
            # Se recarga: sigue desde donde quedó lo bajado.
            offset = wall - reached
        reached = max(reached, media)
    return reached, stalls


def read_live(url: str, seconds: int = STABILITY_SECONDS) -> dict:
    """Lee la señal en vivo `seconds` segundos. Devuelve {"segundos", "cortes", "errores",
    "puntaje"} y, para `discount_shared`, "host", "inicio", "fin", "objetivo" y la hora
    (time.monotonic) de cada corte y error en "cortes_t" / "errores_t"."""
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
               "-user_agent", "Mozilla/5.0", "-rw_timeout", "10000000", "-i", url,
               "-t", str(seconds), "-map", "0", "-c", "copy", "-f", "null", "-",
               "-progress", "pipe:1", "-stats_period", "0.5"]
    host = urlparse(url).netloc
    samples: list[tuple[float, float]] = []
    errors: list[tuple[float, str]] = []

    def read_errors(stream) -> None:
        for line in stream:
            errors.append((time.monotonic(), line))

    with _host_slot(url):
        start = time.monotonic()
        empty = {"segundos": 0.0, "cortes": 0, "errores": 0, "puntaje": 0, "host": host,
                 "inicio": start, "fin": start, "objetivo": seconds, "cortes_t": [], "errores_t": []}
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except OSError:
            return empty
        reader = threading.Thread(target=read_errors, args=(process.stderr,), daemon=True)
        reader.start()
        timer = threading.Timer(timeout_for(seconds), process.kill)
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
        end = time.monotonic()
    reached_seconds, stall_times = parse_progress_times(samples)
    reached = reached_seconds >= seconds - 1
    error_times = [moment for moment, line in errors if is_stream_error(line)]
    return {"segundos": round(reached_seconds, 1), "cortes": len(stall_times), "errores": len(error_times),
            "puntaje": score(reached, len(stall_times), len(error_times), seconds), "host": host,
            "inicio": start, "fin": end, "objetivo": seconds, "alcanzo": reached,
            "cortes_t": [start + wall for wall in stall_times], "errores_t": error_times}


def discount_shared(reads: list[dict]) -> tuple[list[dict], int]:
    """Quita los cortes y errores que pasaron a la vez en varios servidores distintos (la red de
    GitHub, no el canal) y recalcula el puntaje. Devuelve las lecturas limpias ({"segundos",
    "cortes", "errores", "puntaje"}, más "descartados" si quitó alguno) y cuántos quitó."""
    events = [(moment, read.get("host", ""), index)
              for index, read in enumerate(reads)
              for moment in list(read.get("cortes_t") or []) + list(read.get("errores_t") or [])]
    events.sort()

    def shared(moment: float, host: str) -> bool:
        others = {other for when, other, _ in events
                  if other != host and abs(when - moment) <= SHARED_WINDOW}
        if len(others) < SHARED_MIN_HOSTS:
            return False
        active = {read.get("host", "") for read in reads
                  if read.get("host", "") != host
                  and read.get("inicio", 0) - SHARED_WINDOW <= moment <= read.get("fin", 0) + SHARED_WINDOW}
        return len(others) >= SHARED_SHARE * max(len(active), 1)

    cleaned: list[dict] = []
    dropped_total = 0
    for read in reads:
        host = read.get("host", "")
        stalls = [moment for moment in read.get("cortes_t") or [] if not shared(moment, host)]
        errors = [moment for moment in read.get("errores_t") or [] if not shared(moment, host)]
        dropped = (int(read.get("cortes") or 0) - len(stalls)) + (int(read.get("errores") or 0) - len(errors))
        dropped = max(0, dropped)
        seconds = int(read.get("objetivo") or STABILITY_SECONDS)
        reached = read.get("alcanzo", float(read.get("segundos") or 0) >= seconds - 1)
        result = {"segundos": read.get("segundos", 0.0), "cortes": len(stalls), "errores": len(errors),
                  "puntaje": score(bool(reached), len(stalls), len(errors), seconds)
                  if dropped else int(read.get("puntaje") or 0)}
        if seconds != STABILITY_SECONDS:
            result["leido"] = seconds
        if dropped:
            result["descartados"] = dropped
            dropped_total += dropped
        cleaned.append(result)
    return cleaned, dropped_total
