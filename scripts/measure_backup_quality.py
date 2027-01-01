"""Mide la calidad de cada canal con respaldos y de sus copias en backups.json (2026-10-31).

Pedido del usuario: el selector de respaldos de la app (VibeM3U 0.6.48, mockup «V2 · Pulso»)
dibuja una barra por señal cuyo alto es su bitrate. Este script mide el principal (su URL en
``m3u.m3u`` o ``m3u-externa.m3u``, si no depende de un resolutor) y cada copia con
``tools/probe_bitrate.probe`` (variante HLS mayor) y guarda en backups.json:

- ``principal_quality`` en cada canal y ``quality`` en cada copia:
  ``{"height", "width", "fps", "kbps", "video_codec", "ok"}`` (``ok`` = abrió y se pudo medir;
  ``video_codec`` es el códec de video que devuelve ``probe_bitrate``, p. ej. ``h264`` o ``hevc``);
- ``quality_measured``: fecha y hora UTC de la medición.

Desde 2026-12-07 también guarda el audio (``audio``: códec de la primera pista; ``audio_channels``:
canales de la primera pista; ``audio_51``: alguna pista con 6+ canales —desde 2026-12-28, también
las secundarias—; ``ac3``: alguna pista AC3/E-AC3, que solo muestra la app); desde 2026-12-08 lee
cada versión que abre 30 s en vivo (90 s la principal y, desde 2026-12-30, hasta 5 copias que
quedan cerca del líder o son nuevas y prometedoras)
(``tools/probe_stability.py``) y guarda su estabilidad; después de medir, ordena las versiones de cada canal por calidad y cambia la
principal cuando corresponde (``scripts/backup_ranking.py``; la URL nueva va a
``stream-overrides.json`` y los tvg-id cambiados a ``--changed``).

Desde 2026-12-28 los canales activos directos de Lista 2 también tienen entrada en
``backups.json`` aunque no tengan copias (las tres Stingray), para que se mida su principal.

El ``fps`` guardado cuenta cuadros: se prefiere ``fps_measured`` y, si falta en un entrelazado,
la tasa declarada de campos (50/59,94/60) se divide por 2 (2026-12-28).

Uso: ``python scripts/measure_backup_quality.py`` (mide y escribe) o
``--save resultados.json`` / ``--apply resultados.json`` para volver a escribir una medición
ya hecha. El artefacto guarda un manifiesto de URLs medidas; ``--apply`` no toca canales cuya
principal o copia cambió mientras se medía (los informa en ``--stale``) y, si la diferencia entre
principal y aspirante es chica, la corrida hace una segunda medición cara a cara antes de
guardar. Antes de escribir corre la auditoría de ``backup_ranking.audit_principals``.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import probe_bitrate  # noqa: E402
import probe_stability  # noqa: E402
import probe_visual_quality  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import backup_ranking  # noqa: E402

BACKUPS_PATH = ROOT / "backups.json"
PLAYLIST_PATH = ROOT / "m3u.m3u"
EXTERNAL_PLAYLIST_PATH = ROOT / "m3u-externa.m3u"
PLAYLIST_PATHS = (PLAYLIST_PATH, EXTERNAL_PLAYLIST_PATH)
STREAMS_PATH = ROOT / "stream-overrides.json"
ATTR = re.compile(r'(\S+?)="([^"]*)"')
# 2026-12-30: la lectura larga de 90 s ya no es solo para las 2 primeras copias. Se da a la
# principal y a las copias que quedan cerca del líder por puntaje (hasta 5), más las copias
# nuevas o con pocas muestras cuya calidad está cerca de la principal (hasta 2 adicionales).
# El resto se criba con 30 s.
CONTENDER_COPIES = 5
CONTENDER_PROMISING = 2
CONTENDER_SCORE_MARGIN = 10.0
CONTENDER_QUALITY_MARGIN = 10.0


def principal_urls(path: Path) -> dict[str, str]:
    """tvg-id → URL directa de una lista M3U (sin los canales que dependen de un resolutor)."""
    urls: dict[str, str] = {}
    pending = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            attrs = dict(ATTR.findall(line.split(",", 1)[0]))
            pending = None if "x-resolver" in attrs else attrs.get("tvg-id", "")
        elif line and not line.startswith("#") and pending:
            if line.startswith(("http://", "https://")):
                urls.setdefault(pending, line)
            pending = None
    return urls


def published_principal_urls(
    path: Path | tuple[Path, ...] | list[Path] | None = None,
    streams: dict | None = None,
) -> dict[str, str]:
    """URL de cada principal directa de Lista 1 y Lista 2: la fijada en stream-overrides.json
    manda sobre la de la lista (el runner la aplica en la corrida siguiente)."""
    if path is None:
        paths = PLAYLIST_PATHS
    elif isinstance(path, (tuple, list)):
        paths = tuple(path)
    else:
        paths = (path,)
    urls: dict[str, str] = {}
    for playlist in paths:
        for key, url in principal_urls(playlist).items():
            urls.setdefault(key, url)
    fixed = (streams or {}).get("channels", {})
    for key in urls:
        if isinstance(fixed.get(key), dict) and fixed[key].get("url"):
            urls[key] = fixed[key]["url"]
    return urls


def channel_count(value) -> int:
    """Canales de una pista (0 si falta o no es un entero)."""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def has_surround_audio(result: dict) -> bool:
    """¿Alguna pista de audio trae 6 o más canales? (2026-12-28)

    ``audio_51`` manda si viene del probe; si el resultado trae ``audio_channels_all`` se deriva
    de todas las pistas; un resultado viejo que solo trae ``audio_channels`` se deriva de la
    primera pista. Sin pistas o sin datos es ``False`` (no hay 5.1 que bonificar).
    """
    if isinstance(result.get("audio_51"), bool):
        return result["audio_51"]
    channels_all = result.get("audio_channels_all")
    if isinstance(channels_all, list):
        return any(channel_count(value) >= backup_ranking.SURROUND_MIN_CHANNELS for value in channels_all)
    return channel_count(result.get("audio_channels")) >= backup_ranking.SURROUND_MIN_CHANNELS


def audio_fields(result: dict) -> dict:
    codecs = [str(codec).lower() for codec in result.get("audio_codecs") or [] if codec]
    first = str(result.get("audio_codec") or (codecs[0] if codecs else "")).lower()
    fields = {"audio": first, "ac3": any(codec in backup_ranking.AC3_CODECS for codec in codecs + [first])}
    # 2026-12-13: idiomas de las pistas (solo si alguna trae etiqueta) y tiempo de apertura.
    langs = [str(lang).lower() for lang in result.get("audio_langs") or []]
    if any(langs):
        fields["audio_langs"] = langs
    if isinstance(result.get("abre_ms"), (int, float)):
        fields["abre_ms"] = int(result["abre_ms"])
    # 2026-12-27: canales de la primera pista de audio (6 = 5.1). 2026-12-28: `audio_channels`
    # sigue siendo solo la 1.ª pista; `audio_51` mira todas y es lo que bonifica backup_ranking.
    channels = result.get("audio_channels")
    if isinstance(channels, int) and channels > 0:
        fields["audio_channels"] = channels
    fields["audio_51"] = has_surround_audio(result)
    return fields


def video_codec_field(result: dict) -> dict:
    """Códec de video de la variante medida, si `probe_bitrate` lo informó."""
    codec = str(result.get("video_codec") or "").strip().lower()
    return {"video_codec": codec} if codec else {}


def summary(result: dict) -> dict:
    """Lo que lee la app: alto, ancho, fps, kbps y si abrió."""
    # Cuadros reales medidos (paquetes de video por segundo); si no, lo que declara ffprobe.
    if result.get("fps_measured"):
        return {
            "height": int(result.get("height") or 0),
            "width": int(result.get("width") or 0),
            "fps": round(float(result["fps_measured"]), 2),
            "kbps": int(result.get("kbps") or 0),
            "ok": bool(result.get("ok") and result.get("height")),
            "interlaced": bool(result.get("interlaced")),
            **video_codec_field(result),
            **audio_fields(result),
        }
    fps = 0.0
    text = str(result.get("fps") or "0")
    if text and not text.endswith("/0"):
        try:
            fps = round(float(Fraction(text)), 2)
        except (ValueError, ZeroDivisionError):
            fps = 0.0
    # 2026-12-28: sin fps_measured, un 1080i declara 59,94 (campos) y no 29,97 cuadros.
    fps = round(backup_ranking.frame_fps(fps, bool(result.get("interlaced"))), 2)
    ok = bool(result.get("ok") and result.get("height"))
    return {
        "height": int(result.get("height") or 0),
        "width": int(result.get("width") or 0),
        "fps": fps,
        "kbps": int(result.get("kbps") or 0),
        "ok": ok,
        "interlaced": bool(result.get("interlaced")),
        **video_codec_field(result),
        **audio_fields(result),
    }


def targets(backups: dict, urls: dict[str, str]) -> list[tuple[str, str, str]]:
    items = []
    for key, entry in backups.get("channels", {}).items():
        if key in urls:
            items.append((key, entry.get("display_name", key), urls[key]))
        # La papelera (sin señal 7 días) también se prueba una vez al día para devolverla.
        for copy in entry.get("backups", []) + entry.get("papelera", []):
            items.append((copy["tvg_id"], copy.get("display_name", ""), copy["url"]))
    return items


def measurement_manifest(backups: dict, urls: dict[str, str]) -> dict:
    """tvg-id → URL medida (principal y copias) para validar el artefacto antes de aplicarlo.

    El job que mide y el que publica son distintos: entre medio puede cambiar una principal o
    una copia (un pedido de la app, otro publicador). El manifiesto viaja con ``calidad.json`` y
    `apply` no toca ningún canal cuya URL actual no sea la que se midió. ``principal`` es None en
    canales sin URL directa (resolutores, TvVoo, Highfly o fuera de las listas).
    """
    channels = {}
    for key, entry in backups.get("channels", {}).items():
        principal = urls.get(key)
        copies = {copy["tvg_id"]: copy["url"]
                  for copy in entry.get("backups", []) + entry.get("papelera", [])}
        if principal is None and not copies:
            continue
        channels[key] = {"principal": principal, "copies": copies}
    return {"channels": channels}


def contenders(backups: dict, urls: dict[str, str]) -> set[str]:
    """tvg-id que se leen STABILITY_LONG_SECONDS en esta corrida (2026-12-30).

    Además de la principal, se leen 90 s las copias que en la última medición quedaron a ≤10
    puntos del líder (hasta 5), y hasta 2 copias nuevas o con menos de 3 muestras de estabilidad
    cuya calidad está a ≤10 puntos de la principal que no entren en esas 5: una copia prometedora
    no queda condenada a la criba de 30 s por estar fuera del top 2. El resto se mide con 30 s,
    como antes.
    """
    chosen: set[str] = set()
    hosts = backup_ranking.ac3_hosts_for(backups, urls)
    for key, entry in backups.get("channels", {}).items():
        if key in urls:
            chosen.add(key)
        sports = backup_ranking.is_sports(entry)
        principal = entry.get("principal_quality")
        valid_principal = bool(backup_ranking.effective(principal))
        principal_score = (backup_ranking.score(principal, urls.get(key), hosts, sports)
                           if valid_principal else None)
        principal_quality = (backup_ranking.quality_points(principal)
                             if valid_principal else None)
        candidates = []
        for copy in entry.get("backups", []):
            quality = copy.get("quality")
            if not backup_ranking.effective(quality):
                continue
            points = backup_ranking.score(quality, copy.get("url"), hosts, sports, copy.get("tv"))
            if points is None:
                continue
            candidates.append((points, copy, backup_ranking.quality_points(quality),
                               backup_ranking.stability_sample_count(quality)))
        if not candidates:
            continue
        leader = max([points for points, *_ in candidates]
                     + ([principal_score] if principal_score is not None else []))
        picks = []
        promising = []
        for points, copy, quality_points, samples in candidates:
            close = points >= leader - CONTENDER_SCORE_MARGIN
            is_promising = (samples < backup_ranking.STABILITY_TRUSTED
                            and principal_quality is not None
                            and quality_points >= principal_quality - CONTENDER_QUALITY_MARGIN)
            if close:
                picks.append((points, copy))
            if is_promising:
                promising.append((points, copy))
        picks.sort(key=lambda row: row[0], reverse=True)
        selected = picks[:CONTENDER_COPIES]
        selected_ids = {copy["tvg_id"] for _, copy in selected}
        extra = []
        for points, copy in sorted(promising, key=lambda row: row[0], reverse=True):
            if copy["tvg_id"] in selected_ids or any(copy["tvg_id"] == item["tvg_id"] for _, item in extra):
                continue
            extra.append((points, copy))
            if len(extra) >= CONTENDER_PROMISING:
                break
        # Los cupos prometedores son adicionales a los 5 cercanos, no reemplazan a los cercanos.
        chosen.update(copy["tvg_id"] for _, copy in selected + extra)
    return chosen


def by_host_turns(rows: list[dict]) -> list[dict]:
    """Intercala las señales por servidor (una de cada uno por vuelta). Cada servidor acepta pocas
    lecturas a la vez (`probe_stability.MAX_PER_HOST`): en orden de backups.json, 40 copias seguidas
    del mismo servidor dejaban a casi todos los hilos esperando turno y la medición rozaba la hora
    (2026-12-13)."""
    queues: dict[str, list[dict]] = {}
    for row in rows:
        queues.setdefault(urlparse(row.get("variant_url") or row["url"]).netloc, []).append(row)
    ordered = []
    while queues:
        for host in list(queues):
            ordered.append(queues[host].pop(0))
            if not queues[host]:
                del queues[host]
    return ordered


def measure(items: list[tuple[str, str, str]], long_ids: set[str] | None = None) -> dict[str, dict]:
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=12) as pool:
        rows = list(pool.map(probe_bitrate.probe, items))
    results = {row["tvg_id"]: summary(row) for row in rows}
    print(f"Apertura: {len(rows)} señales en {time.monotonic() - started:.0f} s "
          f"(tope {probe_bitrate.SIGNAL_BUDGET} s por señal)", flush=True)
    # 2026-12-08: estabilidad (30 s en vivo) solo de las que abrieron; las demás puntúan 0.
    # 2026-12-23: las que compiten por la principal, STABILITY_LONG_SECONDS y primero (son las largas).
    long_ids = long_ids or set()

    def seconds_for(row: dict) -> int:
        return probe_stability.STABILITY_LONG_SECONDS if row["tvg_id"] in long_ids else probe_stability.STABILITY_SECONDS

    opened = sorted((row for row in rows if results[row["tvg_id"]]["ok"]), key=lambda row: -seconds_for(row))
    readable = by_host_turns(opened)
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=16) as pool:
        reads = list(pool.map(lambda row: probe_stability.read_live(row.get("variant_url") or row["url"],
                                                                    seconds_for(row)), readable))
    # Cortes y errores a la vez en varios servidores = red de GitHub: no cuentan.
    cleaned, dropped = probe_stability.discount_shared(reads)
    for row, read in zip(readable, cleaned):
        results[row["tvg_id"]]["estabilidad_hoy"] = read
    longs = sum(1 for row in readable if seconds_for(row) != probe_stability.STABILITY_SECONDS)
    print(f"Estabilidad: {len(readable)} señales ({longs} de {probe_stability.STABILITY_LONG_SECONDS} s) en "
          f"{time.monotonic() - started:.0f} s; {dropped} cortes/errores descartados por ser de GitHub "
          f"(a la vez en varios servidores)", flush=True)
    # Calidad visual sin referencia: 5 s decodificados; si falla, el ranking usa el fallback.
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=8) as pool:
        visuals = list(pool.map(
            lambda row: probe_visual_quality.read_visual(
                row.get("variant_url") or row["url"], results[row["tvg_id"]]),
            readable,
        ))
    for row, visual in zip(readable, visuals):
        if visual:
            results[row["tvg_id"]]["visual"] = visual
    print(f"Calidad visual: {len(readable)} señales en {time.monotonic() - started:.0f} s "
          f"(tope {probe_visual_quality.TIMEOUT} s por señal)", flush=True)
    return results


def apply(backups: dict, results: dict[str, dict], measured_at: str, *,
          urls: dict[str, str] | None = None, manifest: dict | None = None,
          stale: list[str] | None = None) -> int:
    """Escribe las mediciones en backups.json; devuelve cuántas señales quedaron medidas.

    Con `manifest` (el que viaja en ``calidad.json``) valida que la principal y cada copia
    actuales sean las mismas URLs que se midieron. Si un canal cambió mientras se medía, se
    omite entero y su clave queda en `stale`: no se le asigna una calidad de otra URL y tampoco
    se ordena en esta corrida. Así `medir` y `publicar` no se desalinean si otro commit cambia
    una principal entre medio.
    """
    written = 0
    validating = manifest is not None
    measured_channels = (manifest or {}).get("channels") or {}
    stale = stale if stale is not None else []
    measured_urls_by_channel: dict[str, set[str]] = {}
    measured_urls_by_id: dict[str, set[str]] = {}
    if validating:
        for channel_id, measured in measured_channels.items():
            if not isinstance(measured, dict):
                continue
            urls_here: set[str] = set()
            principal = measured.get("principal")
            if principal:
                urls_here.add(principal)
                measured_urls_by_id.setdefault(channel_id, set()).add(principal)
            for tvg_id, url in (measured.get("copies") or {}).items():
                if url:
                    urls_here.add(url)
                    measured_urls_by_id.setdefault(tvg_id, set()).add(url)
            measured_urls_by_channel[channel_id] = urls_here

    for key, entry in backups.get("channels", {}).items():
        measured = measured_channels.get(key) if validating else None
        measured = measured if isinstance(measured, dict) else {}
        if validating:
            current_principal = (urls or {}).get(key)
            measured_principal = measured.get("principal")
            if current_principal != measured_principal:
                if key not in stale:
                    stale.append(key)
                continue
            if current_principal is not None and measured_urls_by_id.get(key) != {current_principal}:
                # La misma identidad se midió con otra URL en otro canal: el resultado por
                # tvg-id sería ambiguo, así que no se usa para la principal.
                if key not in stale:
                    stale.append(key)
                continue
            channel_urls = measured_urls_by_channel.get(key, set())
            invalid_copy = False
            for copy in entry.get("backups", []) + entry.get("papelera", []):
                copy_url = copy.get("url")
                measured_for_id = measured_urls_by_id.get(copy["tvg_id"])
                if measured_for_id is not None:
                    # También cubre una copia que se mudó de canal mientras se medía: su
                    # tvg-id puede no estar en este manifiesto, pero se conoce su URL medida.
                    if measured_for_id != {copy_url} or copy_url not in channel_urls:
                        invalid_copy = True
                        break
                elif copy.get("quality"):
                    # Copia agregada después de medir con una calidad vieja; no se mezcla.
                    invalid_copy = True
                    break
            if invalid_copy:
                if key not in stale:
                    stale.append(key)
                continue
            if measured_principal is not None and key not in results:
                if key not in stale:
                    stale.append(key)
                continue

        if validating:
            if measured.get("principal") is not None and key in results:
                entry["principal_quality"] = backup_ranking.carry_quality(
                    entry.get("principal_quality"), results[key], measured_at)
                written += 1
            # Sin principal medida (canal sin URL directa, o tvg-id compartido con una copia
            # de otro canal) no se toca principal_quality: no se le asigna la calidad de otra
            # URL. El canal no se ordena en cualquier caso si no tiene URL directa.
        elif key in results:
            entry["principal_quality"] = backup_ranking.carry_quality(
                entry.get("principal_quality"), results[key], measured_at)
            written += 1
        else:
            entry.pop("principal_quality", None)
        for copy in entry.get("backups", []) + entry.get("papelera", []):
            if copy["tvg_id"] in results:
                if validating:
                    measured_for_id = measured_urls_by_id.get(copy["tvg_id"])
                    if (measured_for_id != {copy.get("url")}
                            or copy.get("url") not in measured_urls_by_channel.get(key, set())):
                        continue
                copy["quality"] = backup_ranking.carry_quality(copy.get("quality"), results[copy["tvg_id"]],
                                                               measured_at)
                written += 1
    if written or not validating:
        backups["quality_measured"] = measured_at
    fields = backups.setdefault("fields", {})
    fields["principal_quality / backups[].quality"] = (
        "Medición de la señal (variante HLS mayor): height, width, fps (cuadros; en entrelazado, "
        "los campos declarados se dividen por 2), kbps, video_codec (códec de video de la "
        "variante medida; HEVC/H.265 multiplica la calidad por 1,05 en el ranking), ok (abrió y se "
        "midió), audio (códec de la primera pista; vacío = sin pista tras revisar la variante y la "
        "maestra), audio_channels (canales de la primera pista), audio_51 (alguna pista de audio "
        "con 6+ canales; false si no hay pistas; desde 2026-12-28 mira todas las pistas y da el "
        "+5 de 5.1 en cualquier idioma; las mediciones viejas sin audio_51 caen a audio_channels "
        "≥ 6), audio_langs (idioma de cada pista), ac3 (alguna pista AC3/E-AC3; solo la muestra la "
        "app), estabilidad (dias: hasta 21 muestras de 30 s en vivo ≈7 días; puntaje: su promedio "
        "simple; el ranking pondera 50 % las últimas 5 muestras y 50 % la ventana, con prior/TV/"
        "tope sin audio; cortes y errores de hoy); calidad (dias: puntaje de calidad de las últimas "
        "4 mediciones buenas, una por fecha; puntaje: su promedio simple; el ranking pondera 50 % "
        "el promedio de los últimos 2 días + 50 % la ventana de 4 y acelera una caída de 15+ puntos); "
        "si no abrió, fails (fallas seguidas), sin_senal_desde "
        "(fecha) y last_ok (última medición buena). La app VibeM3U dibuja con esto las barras del selector de respaldos."
    )
    fields["backups[] (orden)"] = (
        "La medición diaria ordena las copias (scripts/backup_ranking.py) por puntaje = (estabilidad + "
        "calidad) / 2; calidad = 25% alto + 25% Mbps + 50% visual (bpp/bloqueo/desenfoque) cuando hay "
        "probe visual; si no, 40% alto + 60% Mbps; con historial manda la calidad ponderada hacia "
        "lo reciente. La copia debe tener estabilidad ≥60 y superar a la principal por el margen "
        "de evidencia (incertidumbre de las muestras); si la diferencia es chica se revisa cara a "
        "cara en la misma corrida. Sin audio confirmado = 0 puntos totales (estabilidad máx. 40); si no abre, al "
        "final; +5 con AC3 y +10 en un servidor donde casi todo trae AC3; +5 si alguna pista de "
        "audio es 5.1 (6+ canales, audio_51, en cualquier idioma). El video HEVC/H.265 multiplica "
        "la calidad por 1,05 (tope 100) y el desenfoque/motion blur penalizan más que antes. "
        "ESPN: solo ≤1280×720 progresivo ≥59 fps."
    )
    fields["papelera"] = (
        "Copias que no abrieron 7 días seguidos o ESPN fuera de regla (papelera_desde = fecha, "
        "papelera_motivo). La app no las prueba; la medición diaria sí, y vuelven a backups[] el día "
        "que abren (y, en un ESPN, cumplen la regla)."
    )
    fields["candidata"] = (
        "Campo legado: copia que había ganado en la medición anterior. Desde 2026-12-30 la "
        "principal cambia en la misma medición si la copia supera a la principal por el margen "
        "de evidencia (estabilidad ≥60 y puntaje esperado; ver docs/respaldos.md); "
        "scripts/backup_ranking.py limpia este campo."
    )
    fields["quality_measured"] = "Fecha y hora UTC de la última medición (scripts/measure_backup_quality.py)."
    return written


def write(backups: dict) -> None:
    text = json.dumps(backups, ensure_ascii=False, indent=2) + "\n"
    BACKUPS_PATH.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


def write_streams(streams: dict) -> None:
    STREAMS_PATH.write_text(json.dumps(streams, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8", newline="\n")


def recheck_signals(backups: dict, urls: dict[str, str], results: dict[str, dict],
                    measured_at: str, manifest: dict | None = None, *,
                    use_tv: bool = True) -> set[str]:
    """Señales que necesitan una segunda medición cara a cara en esta corrida.

    Se aplica una copia provisional de los resultados (con el informe de la TV si está
    disponible) y se evalúa la regla de promoción. Solo se revisan las diferencias chicas:
    el aspirante que gana cerca del margen o el que aún no lo alcanza por ≤3 puntos.
    """
    provisional = copy.deepcopy(backups)
    apply(provisional, results, measured_at, urls=urls, manifest=manifest)
    if use_tv:
        try:
            import apply_tv_reports
            apply_tv_reports.load_tv_into(provisional, urls)
        except Exception as error:  # noqa: BLE001 - un informe ausente no impide medir
            print(f"Revisión cara a cara sin informe de TV: {type(error).__name__}", flush=True)
    return backup_ranking.recheck_ids(provisional, urls)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", help="guarda también los resultados en este archivo")
    parser.add_argument("--apply", help="no mide: escribe los resultados de este archivo")
    parser.add_argument("--changed", help="escribe aquí los tvg-id cuya principal cambió (uno por línea)")
    parser.add_argument("--stale", help="escribe aquí los tvg-id cuya medición quedó desactualizada")
    args = parser.parse_args()
    backups = json.loads(BACKUPS_PATH.read_text(encoding="utf-8"))
    streams = json.loads(STREAMS_PATH.read_text(encoding="utf-8"))
    urls = published_principal_urls(streams=streams)
    stale: list[str] = []
    if args.apply:
        saved = json.loads(Path(args.apply).read_text(encoding="utf-8"))
        results, measured_at = saved["results"], saved["measured_at"]
        manifest = saved.get("manifest")
        if manifest is None:
            raise SystemExit("El artefacto de medición no trae manifiesto de URLs; no se aplica.")
    else:
        manifest = measurement_manifest(backups, urls)
        items = targets(backups, urls)
        results = measure(items, contenders(backups, urls))
        measured_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        recheck = recheck_signals(backups, urls, results, measured_at, manifest)
        if recheck:
            channels = len(recheck) // 2
            print(f"Revisión cara a cara: {len(recheck)} señales en {channels} "
                  f"{'canal' if channels == 1 else 'canales'} "
                  f"({', '.join(sorted(recheck))})", flush=True)
            second = measure([item for item in items if item[0] in recheck], recheck)
            results.update(second)
        if args.save:
            Path(args.save).write_text(
                json.dumps({"measured_at": measured_at, "manifest": manifest, "results": results},
                           ensure_ascii=False),
                encoding="utf-8",
            )
    written = apply(backups, results, measured_at, urls=urls, manifest=manifest, stale=stale)
    if stale:
        print(f"Medición desactualizada por cambios de URL: {', '.join(stale)} (no se ordenan)",
              flush=True)
    # Informe de la TV (cifrado): se carga al vuelo para el ranking y no se guarda en claro.
    import apply_tv_reports
    loaded = apply_tv_reports.load_tv_into(backups, urls)
    if loaded:
        print(f"Informe de la TV: {loaded} señales con datos de la casa")
    changed = backup_ranking.order_all(backups, urls, streams, measured_at, skip=stale)
    # Auditoría previa a escribir: ninguna principal debe quedar por debajo de una copia que
    # gana por evidencia, y la URL publicada debe ser una de las medidas en esta corrida.
    audit_urls = dict(urls)
    for key, value in (streams.get("channels") or {}).items():
        if key in audit_urls and isinstance(value, dict) and value.get("url"):
            audit_urls[key] = value["url"]
    report = backup_ranking.audit_principals(backups, audit_urls, manifest=manifest, skipped=stale)
    if report["violaciones"]:
        print(f"AUDITORÍA: {len(report['violaciones'])} violación(es) de la regla de principales; "
              "no se publica.", flush=True)
        for item in report["violaciones"][:12]:
            print(f"  - {item.get('nombre')} ({item.get('canal')}): {item.get('motivo')}", flush=True)
        return 1
    print(f"Auditoría: {report['revisados']} principales revisadas, "
          f"{len(report['excepciones'])} excepciones declaradas, "
          f"{len(report['cerca'])} diferencias chicas sin cambiar", flush=True)
    apply_tv_reports.strip_tv(backups)
    write(backups)
    if changed:
        write_streams(streams)
    if args.changed:
        Path(args.changed).write_text("".join(f"{key}\n" for key in changed), encoding="utf-8")
    if args.stale:
        Path(args.stale).write_text("".join(f"{key}\n" for key in stale), encoding="utf-8")
    ok = sum(1 for value in results.values() if value["ok"])
    print(f"backups.json: {written} señales con medición ({ok} abrieron), {measured_at}")
    print(f"Principal cambiada por mejor versión: {', '.join(changed) or 'ninguna'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
