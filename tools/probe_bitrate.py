"""Mide el bitrate real de los canales directos de Lista 2 (m3u-externa.m3u).

Se corría en GitHub Actions por fragmentos; hoy se lanza a mano con ``--playlist`` (sirve con cualquier M3U).
Por canal: resolución, FPS y bitrate de video+audio medido con los paquetes de los primeros
SECONDS segundos (bytes / duración). Canales con x-resolver se omiten (dependen del resolutor).

Si la variante de video no trae audio (HLS lo publica como `EXT-X-MEDIA` aparte, p. ej. Mega),
las pistas se leen de la lista maestra antes de concluir que no hay audio (2026-12-28).

Desde 2026-12-28 también expone todas las pistas de audio: `audio_channels_all` (canales de cada
pista, 0 si ffprobe no los declara) y `audio_51` (alguna pista con 6+ canales), incluidas las que
`complete_separate_audio` agrega desde la maestra. `audio_codec` y `audio_channels` siguen siendo
los de la primera pista.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

SECONDS = 8
# Cuadros decodificados para medir los fps reales (decodificar es más caro que leer paquetes).
FRAME_SECONDS = 3
TIMEOUT = 25
# Tope de tiempo por señal (2026-12-13, pedido del usuario: «que el tiempo se mida por señal y no
# por el proceso total»): las tres lecturas de una señal comparten SIGNAL_BUDGET segundos; una
# señal lenta o muerta se corta sola sin alargar la medición entera.
SIGNAL_BUDGET = 60
ATTR = re.compile(r'(\S+?)="([^"]*)"')
# Audio 5.1 o más canales (2026-12-28): cualquier pista cuenta para el bono del ranking.
SURROUND_MIN_CHANNELS = 6


def entries(path: Path):
    """(tvg_id, nombre, url) de cada canal directo; sin resolutor."""
    pending = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            attrs = dict(ATTR.findall(line.split(",", 1)[0]))
            pending = (attrs.get("tvg-id", ""), line.rsplit(",", 1)[-1].strip(), "x-resolver" in attrs)
        elif line and not line.startswith("#") and pending:
            tvg_id, name, resolver = pending
            if not resolver:
                yield tvg_id, name, line
            pending = None


def run(args: list[str], deadline: float | None = None) -> str:
    timeout = TIMEOUT
    if deadline is not None:
        timeout = min(TIMEOUT, deadline - time.monotonic())
        if timeout <= 0:
            raise subprocess.TimeoutExpired(args, 0)
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout


STREAM_INF = re.compile(r"#EXT-X-STREAM-INF:([^\n]*)\n\s*([^#\s][^\n]*)")


def best_variant(url: str) -> tuple[str, int]:
    """Variante mayor de una lista maestra HLS (2026-10-31): ffprobe sobre la maestra toma
    la primera variante como video y suma al bitrate los paquetes de todas. Devuelve la URL
    de la variante con más resolución (y luego más BANDWIDTH) y cuántas variantes hay."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            text = response.read(300_000).decode("utf-8", "replace")
            base = response.geturl()
    except (OSError, ValueError):
        return url, 0
    best, count = None, 0
    for attributes, target in STREAM_INF.findall(text.replace("\r", "")):
        count += 1
        resolution = re.search(r"RESOLUTION=(\d+)x(\d+)", attributes)
        bandwidth = re.search(r"(?<![-A-Z])BANDWIDTH=(\d+)", attributes)
        key = (int(resolution.group(2)) if resolution else 0, int(bandwidth.group(1)) if bandwidth else 0)
        if best is None or key > best[0]:
            best = (key, urljoin(base, target.strip()))
    return (best[1], count) if best and count > 1 else (url, count)


def read_streams(url: str, deadline: float, audio_only: bool = False) -> dict:
    """`ffprobe -show_streams` de una URL; con audio_only pide solo las pistas de audio."""
    command = ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams",
               "-analyzeduration", "4000000", "-probesize", "2000000"]
    if audio_only:
        command += ["-select_streams", "a"]
    command.append(url)
    return json.loads(run(command, deadline) or "{}")


def complete_separate_audio(info: dict, master_url: str, variant_url: str, deadline: float) -> bool:
    """HLS con audio aparte: completa `info["streams"]` desde la lista maestra si la variante
    elegida (solo video) no trae pistas de audio (2026-12-28, Mega)."""
    streams = info.setdefault("streams", [])
    if master_url == variant_url or any(s.get("codec_type") == "audio" for s in streams):
        return False
    try:
        extra = read_streams(master_url, deadline, audio_only=True).get("streams", [])
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError):
        return False
    audio = [stream for stream in extra if stream.get("codec_type") == "audio"]
    if not audio:
        return False
    streams.extend(audio)
    return True


def audio_streams(info: dict) -> list[dict]:
    """Todas las pistas de audio de `info`, incluidas las agregadas desde la maestra."""
    return [stream for stream in info.get("streams", []) if stream.get("codec_type") == "audio"]


def channel_count(stream: dict) -> int:
    """Canales declarados de una pista de audio; 0 si ffprobe no los trae."""
    try:
        return int(stream.get("channels") or 0)
    except (TypeError, ValueError):
        return 0


def audio_track_info(streams: list[dict]) -> dict:
    """Canales de todas las pistas y si alguna trae 5.1 (2026-12-28)."""
    channels = [channel_count(stream) for stream in streams]
    return {
        "audio_channels_all": channels,
        "audio_51": any(count >= SURROUND_MIN_CHANNELS for count in channels),
    }


def probe(item):
    tvg_id, name, url = item
    result = {"tvg_id": tvg_id, "name": name, "url": url, "ok": False}
    started = time.monotonic()
    deadline = started + SIGNAL_BUDGET
    try:
        master_url = url
        url, result["variantes"] = best_variant(url)
        result["variant_url"] = url
        info = read_streams(url, deadline)
        video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
        # 2026-12-13: lo que tardó en abrir (lista maestra + primera lectura) para el ranking.
        result["abre_ms"] = round((time.monotonic() - started) * 1000)
        if not info.get("streams"):
            # No abrió: no se gastan dos lecturas más en una señal muerta.
            result["error"] = "no abre"
            return result
        complete_separate_audio(info, master_url, url, deadline)
        audio = audio_streams(info)
        first_audio = audio[0] if audio else None
        if video:
            result.update(width=video.get("width"), height=video.get("height"),
                          fps=video.get("avg_frame_rate"), video_codec=video.get("codec_name"))
        if first_audio:
            result.update(audio_codec=first_audio.get("codec_name"),
                          audio_channels=first_audio.get("channels"))
        # 2026-12-28: todas las pistas de audio (también las que vienen de la maestra) para el
        # bono de 5.1 del ranking; `audio_channels` sigue siendo solo la de la primera pista.
        result.update(audio_track_info(audio))
        # 2026-12-13: idioma de cada pista de audio (el ranking castiga si ninguna es español).
        result["audio_langs"] = [str((s.get("tags") or {}).get("language") or "").lower()
                                 for s in audio]
        # 2026-12-07: todas las pistas de audio (una versión con AC3 va primero en backups.json).
        result["audio_codecs"] = sorted({s.get("codec_name") for s in audio if s.get("codec_name")})
        packets = json.loads(run(["ffprobe", "-v", "error", "-read_intervals", f"%+{SECONDS}",
                                  "-show_entries", "packet=size,pts_time",
                                  "-of", "json", url], deadline) or "{}").get("packets", [])
        sizes, times = [], []
        # Algunas filas traen pts N/A: se descartan.
        for packet in packets:
            try:
                moment = float(packet.get("pts_time"))
                size = int(packet.get("size"))
            except (TypeError, ValueError):
                continue
            times.append(moment)
            sizes.append(size)
        if len(times) > 10 and max(times) - min(times) > 1:
            # Ventana de SECONDS segundos: si el canal da más, solo cuentan los paquetes de esa ventana.
            duration = max(times) - min(times)
            result["kbps"] = round(sum(sizes) * 8 / duration / 1000)
            result["ok"] = True
        frames = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals",
                                 f"%+{FRAME_SECONDS}", "-show_entries", "frame=pts_time,interlaced_frame", "-of", "json",
                                 url], deadline) or "{}").get("frames", [])
        frame_times = []
        # Entrelazada (2026-11-02, VibeM3U 0.6.55 muestra «1080i»): la mayoría de los cuadros
        # decodificados vienen marcados interlaced_frame = 1.
        if frames:
            result["interlaced"] = sum(1 for f in frames if str(f.get("interlaced_frame")) == "1") * 2 > len(frames)
        for frame in frames:
            try:
                frame_times.append(float(frame.get("pts_time")))
            except (TypeError, ValueError):
                continue
        if len(frame_times) > 10 and max(frame_times) - min(frame_times) > 1:
            # Cuadros reales por segundo (2026-11-01): en 1080i ffprobe declara 59,94 (campos)
            # y cada campo llega como paquete aparte, pero se decodifican 29,97 cuadros, que es
            # lo que muestra el OSD de la app.
            span = max(frame_times) - min(frame_times)
            result["fps_measured"] = round((len(frame_times) - 1) / span, 2)
        result["mide_s"] = round(duration, 1) if result["ok"] else None
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as error:
        result["error"] = type(error).__name__
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--playlist", default="m3u-externa.m3u")
    parser.add_argument("--shard", type=int, required=True)
    parser.add_argument("--shards", type=int, required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    items = [item for index, item in enumerate(entries(Path(args.playlist)))
             if index % args.shards == args.shard]
    with ThreadPoolExecutor(max_workers=12) as pool:
        rows = list(pool.map(probe, items))
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for row in rows if row["ok"])
    print(f"fragmento {args.shard}: {ok}/{len(rows)} medidos")


if __name__ == "__main__":
    main()
