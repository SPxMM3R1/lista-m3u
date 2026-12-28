"""Orden de las versiones de cada canal según la medición diaria (2026-12-07).

Pedido del usuario: «que la app siempre elija la mejor versión de canal», con los respaldos ordenados
por calidad. Se acordó que ordene la medición diaria (`backup-quality.yml`), no la app, y que:

- el orden sea un puntaje donde estabilidad y calidad pesan igual (2026-12-08, «necesito que la
  estabilidad y la calidad (resolución y bitrate) tengan la misma jerarquía, no me sirve buena
  estabilidad si se ve horrendo»): puntaje = (estabilidad + calidad) / 2, con estabilidad = 50 %
  promedio de las últimas 5 muestras + 50 % promedio de la ventana de 21 (≈7 días) de 30 s en
  vivo (`tools/probe_stability.py`; sin medir = 65; sin audio confirmado = 0 puntos totales, con
  estabilidad máx. 40; 2026-12-28, más peso a lo reciente) y
  calidad = 25% alto + 25% Mbps + 50% probe visual (bpp/bloqueo/desenfoque) cuando existe;
  sin probe visual, 40% alto + 60% Mbps; lo que no abre va al final. La calidad se promedia en
  las últimas 4 mediciones buenas por fecha (`calidad` en cada medición): una sola ventana de
  8 s y un probe de 5 s saltan mucho entre días (2026-12-11: 5 de 42 principales se movieron
  20+ puntos de calidad en un día, contra mediana 4,4; la estabilidad se pondera reciente),
- se prefieran las versiones con AC3 y sus servidores (2026-12-08, «las señales que vengan de la
  misma IP que viene Cartoon Network ahora con AC3, dales preferencia, y en general a las IP con
  AC3»): +5 puntos a una versión con AC3 y +10 a toda versión de un servidor «AC3» (≥80 % de sus
  versiones que abren traen AC3, con 3 o más; hoy el de Cartoon Network, 177.234.218.66); la regla
  ESPN manda igual;
- los ESPN tengan regla fija (2026-12-08, «para los ESPN hay una regla especial, máx. 1280 y sí o sí
  progresivo a 60 FPS, lo demás a papelera»): solo 1280×720 o menos, progresivo y ≥59 fps; el resto
  va a `papelera` (motivo «regla ESPN») y una principal que no cumple se cambia en el acto por la
  mejor copia que sí cumple;
- una versión que no abre una vez conserve su lugar con su última medición buena; desde la segunda
  falla seguida baja al final (GitHub mide desde EE. UU. y a veces no abre lo que en Chile sí);
- la principal cambie solo cuando la misma versión le gana claro (10 puntos o más) en una
  medición (2026-12-28; antes hacían falta dos fechas distintas); si la principal no abre una vez
  se la respeta (puede ser bloqueo desde EE. UU.), pero con dos fallas seguidas sí se la puede
  reemplazar por quien le gane a su última medición buena;
- el canal conserve su tvg-id (guía, logo, número): la URL ganadora se fija en
  `stream-overrides.json`, como el «promover respaldo» de la app, y la URL anterior pasa al lugar de
  la copia que ganó;
- una copia que no abre en 7 días seguidos pase a `papelera` del canal (2026-12-08, «mándala a una
  papelera especial donde se probarán 1 vez al día; si recuperan señal vuelven»): la app no la
  prueba, la medición diaria sí, y vuelve a `backups` el día que abre. Solo si alguna vez abrió
  desde GitHub (`last_ok`): una que nunca abrió desde EE. UU. puede ser solo bloqueo por país
  (2026-12-13, «evita que se caigan si no abren solo desde GitHub»), así que se queda en
  `backups`, al final;
- una principal elegida a mano en la app (2026-12-08, «promover a principal»; `principal_manual` en
  backups.json, la escribe scripts/apply_app_requests.mjs) no se cambie por puntaje; la marca se
  suelta si la principal falla 2 mediciones seguidas o si su URL ya no es la publicada, y la regla
  ESPN manda igual;
- no se toquen las principales TvVoo/Highfly (no se miden), las URL con token ni un canal con
  `"orden_fijo": true` en backups.json.

Mejoras del 2026-12-13 (pedido del usuario «Sí, aplica las propuestas»):

- respaldos repartidos por servidor: el primer respaldo es el mejor de otro servidor que la
  principal, y cada copia siguiente evita el servidor de la anterior; si se cae un servidor la
  app no prueba seguidas varias copias del mismo (`diversify`);
- tres mediciones al día, dos en la noche de Chile, y la estabilidad usa las últimas 21
  (`STABILITY_SAMPLES`) con 50 % de peso para las últimas 5 (`STABILITY_RECENT_SAMPLES`);
- lo que tarda en abrir cuenta: −3 / −6 / −10 puntos sobre 3 / 6 / 10 s (`abre_ms`);
- un 1080i vale 88 puntos de alto (entre 720p y 1080p) y en Deportes los 50/60 fps suman 10
  puntos de alto y menos de 30 fps restan 10;
- la estabilidad se fía de a poco: sin medir vale 65 y cada muestra la acerca a lo medido
  (con menos de 3 muestras se promedia con 2 muestras ficticias de 65), así una copia nueva
  no salta sobre una medida;
- audio: si las pistas traen idioma y ninguna es español, −15 puntos (`audio_langs`).
- audio 5.1 (2026-12-27; cualquier pista desde 2026-12-28, «Hazlo»): +5 puntos si alguna pista
  de audio trae 6 o más canales (`audio_51`), en cualquier idioma; `audio_channels` sigue siendo
  solo el de la primera pista y las mediciones viejas sin `audio_51` caen a `audio_channels` ≥ 6.
  El castigo por falta de español sigue aparte.
- sin audio confirmado (2026-12-28, «si algo no tiene audio (confirmado) obtenga 0 puntos
  totales»): una medición buena con `audio` vacío (el probe revisa también la maestra si el audio
  va aparte; mide pista presente, no volumen ni códecs) puntúa 0 total, aunque tenga AC3, 5.1, fps
  o estabilidad altos; las mediciones anteriores sin el campo `audio` no se castigan.

Progresivo antes que entrelazado (2026-12-28, «a igual bitrate y resolución dé más puntaje a un
progresivo»): todo entrelazado vale 88 % de los puntos de su alto (el 1080i sigue en 88), así que a
igual resolución, bitrate, visual y estabilidad un progresivo queda estrictamente arriba. En
Deportes/ESPN el bono de 50/60 fps y el castigo de <30 fps se cuentan en cuadros y el bono es de
progresivo: un entrelazado que declara 50/59,94/60 campos se normaliza a 25/29,97/30 cuadros y no
recibe el bono, así que un 1080i a 59,94 no gana por fps a un 1080p a 29,97. El historial de
calidad anterior a esta regla se ajusta al leerlo (marca `v` al recalcularlo) y
`measure_backup_quality.summary` normaliza la tasa declarada de campos si falta `fps_measured`.

Estabilidad reciente y una fecha (2026-12-28, «Hazlo»): el puntaje de estabilidad pondera 50 %
las últimas 5 muestras y 50 % la ventana de 21, conservando el prior de 65 con menos de 3
muestras, la mezcla con la TV y el tope de 40 sin audio; la principal cambia con una sola
medición si una copia le gana por 10 puntos o más (o por «estable primero»), y `candidata` queda
como campo legado que se limpia al ordenar.

Informe de la TV (VibeM3U 0.7.04, 2026-12-13, «Haz solo la primera»): `tv` en cada copia y
`principal_tv` en el canal (cargados al vuelo desde el resumen cifrado, `scripts/apply_tv_reports.py`) cuentan por día cuántas veces abrió y
falló cada versión en la casa. Lo que abrió en la TV en esos días no va a la papelera ni al final
aunque GitHub no lo abra; lo que en la TV solo falló (2 o más, ninguna apertura) pierde 25 puntos;
el tiempo hasta la imagen medido en la TV reemplaza al de GitHub.
"""

from __future__ import annotations

from datetime import date
from urllib.parse import urlparse

AC3_CODECS = {"ac3", "eac3"}
# Mínimo de mediciones para cambiar por puntaje: desde 2026-12-28 basta una (la calidad y la
# estabilidad ya promedian varios días). `candidata` quedó como campo legado.
RUNS_TO_SWAP = 1
FAILS_TO_DROP = 2
MANUAL_FAILS_TO_RELEASE = 2
# Días seguidos sin abrir para pasar a la papelera: del 1.º al 7.º día de falla hay 6 días.
DEAD_DAYS = 6


def is_persistable_url(url: str) -> bool:
    """Misma regla que `update_m3u.is_persistable_stream_override_url`."""
    url = str(url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    if parsed.query or parsed.fragment:
        return False
    lowered = url.casefold()
    return not any(marker in lowered for marker in (
        "/sunshine/", "access_token=", "token=", "serverkey", "sig=", "signature=", "hdnts=", "expires=",
    ))


def effective(quality: dict | None) -> dict | None:
    """Medición con la que se ordena: la de hoy, o la última buena tras una sola falla."""
    if not quality:
        return None
    if quality.get("ok"):
        return quality
    if int(quality.get("fails") or 0) < FAILS_TO_DROP and quality.get("last_ok"):
        return quality["last_ok"]
    return None


SWAP_MARGIN = 10
# Muestras de estabilidad de la ventana: 3 mediciones al día ≈ 7 días (2026-12-13).
STABILITY_SAMPLES = 21
STABILITY_DAYS = STABILITY_SAMPLES
# Más peso a lo reciente (2026-12-28): 50 % de las últimas 5 muestras + 50 % de la ventana
# completa. Con ≤5 muestras coincide con el promedio simple.
STABILITY_RECENT_SAMPLES = 5
STABILITY_RECENT_WEIGHT = 0.5
QUALITY_DAYS = 4
STABLE, REGULAR = 90, 60
STABILITY_VERSION = 2
# Sin medir vale 65 y cada muestra acerca a lo medido: media con STABILITY_PRIOR_WEIGHT muestras
# ficticias de STABILITY_PRIOR (2026-12-13). Antes «sin medir = 75» dejaba a una copia nueva
# sobre otra medida varios días en 70.
STABILITY_PRIOR = 65
STABILITY_PRIOR_WEIGHT = 2
STABILITY_TRUSTED = 3
UNMEASURED_STABILITY = STABILITY_PRIOR
NO_AUDIO_STABILITY = 40
# Puntos por alto y Mbps con los que ese alto se ve bien (100 puntos de bitrate).
HEIGHT_POINTS = ((1080, 100), (720, 80), (576, 60), (480, 50), (360, 35), (1, 20))
# 1080i: en movimiento se ve más cerca de un 720p que de un 1080p (2026-12-13). Desde 2026-12-28
# todo entrelazado vale 88 % de su alto: 1080i = 88, 720i = 70,4, 480i = 44.
INTERLACED_1080_POINTS = 88
INTERLACED_HEIGHT_FACTOR = INTERLACED_1080_POINTS / 100
# Deportes: los 50/60 fps suman y menos de 30 resta, en puntos de alto (2026-12-13).
# Un entrelazado que declara campos (50/59,94/60) se normaliza a cuadros y no recibe el bono
# (2026-12-28).
SPORTS_FPS_BONUS, SPORTS_LOW_FPS_PENALTY = 10, 10
INTERLACED_FIELD_FPS_MIN = 40
# Historial de calidad anterior al castigo de entrelazado bajo 1080 (2026-12-28): se ajusta una
# vez al leerlo y se marca con `v` al recalcularlo, sin reescribir backups.json.
QUALITY_VERSION = 2
# Lo que tarda en abrir (ms, desde GitHub) resta puntos: cambiar de canal se siente.
OPEN_PENALTIES = ((10_000, 10), (6_000, 6), (3_000, 3))
# Pistas con idioma y ninguna en español (2026-12-13).
NO_SPANISH_PENALTY = 15
# Informe de la TV: falló al menos esto sin abrir ninguna vez → «no abre en Chile».
TV_FAILS_TO_PENALIZE, TV_FAIL_PENALTY = 2, 25
# Estabilidad vista en la TV (2026-12-23, «Aplica las 3»): con el tiempo visto que informa la app
# (`visto`, s) los cortes se cuentan por hora: 100 − TV_CUT_PENALTY por corte por hora. Desde
# TV_MIN_WATCH s pesa en la estabilidad en proporción al tiempo visto y desde TV_FULL_WATCH manda sola.
TV_MIN_WATCH, TV_FULL_WATCH = 5 * 60, 60 * 60
TV_CUT_PENALTY = 10
SPANISH_LANGS = {"spa", "es", "esp", "spanish", "español", "espanol", "cas", "lat"}
GOOD_KBPS = ((1080, 6000), (720, 4000), (1, 2500))
ESPN_MAX_WIDTH, ESPN_MAX_HEIGHT, ESPN_MIN_FPS = 1280, 720, 59
AC3_BONUS, AC3_HOST_BONUS = 5, 10
AC3_HOST_SHARE, AC3_HOST_MIN = 0.8, 3
# Audio 5.1 (o más canales, 2026-12-27; cualquier pista, 2026-12-28): empujón de +5 puntos, igual
# que AC3. `audio_51` resume todas las pistas; `audio_channels` sigue siendo solo la 1.ª.
SURROUND_BONUS, SURROUND_MIN_CHANNELS = 5, 6
TRASH_NO_SIGNAL, TRASH_ESPN = "sin señal 7 días", "regla ESPN"
# Quitado a mano desde la app (scripts/apply_app_requests.mjs, «trash-backup»): no vuelve solo.
TRASH_MANUAL = "quitado en la app"
# ESPN de otro feed (Norte/Sur), sacado a mano (2026-12-23, «deja todo en chile»): no vuelve solo.
TRASH_FEED = "feed no Chile"
# Bajo 720p, sacado por pedido (2026-12-26, «Todo lo confirmado sub mándalo a papelera»): no vuelve solo.
TRASH_SD = "bajo 720p"
TRASH_STAYS = {TRASH_MANUAL, TRASH_FEED, TRASH_SD}


def _stability_samples(quality: dict | None) -> list[float]:
    measured = (quality or {}).get("estabilidad") or {}
    samples = [float(p) for p in measured.get("dias") or [] if isinstance(p, (int, float))]
    if not samples and "puntaje" in measured:
        samples = [float(measured["puntaje"])]
    return samples


def _recent_stability(samples: list[float]) -> float:
    """Promedio con más peso a lo reciente: 50 % últimas 5 muestras + 50 % ventana completa.
    Sin muestras devuelve el prior; con menos de STABILITY_TRUSTED, promedio simple (el prior se
    aplica en `stability_points`)."""
    if not samples:
        return float(STABILITY_PRIOR)
    full = sum(samples) / len(samples)
    if len(samples) < STABILITY_TRUSTED:
        return full
    recent = samples[-STABILITY_RECENT_SAMPLES:]
    recent_average = sum(recent) / len(recent)
    return STABILITY_RECENT_WEIGHT * recent_average + (1 - STABILITY_RECENT_WEIGHT) * full


def stability_band(quality: dict | None) -> int:
    """2 estable, 1 regular (o sin medir todavía), 0 inestable. Solo informativo; usa la misma
    ponderación reciente que `stability_points` (sin prior, TV ni tope de audio)."""
    value = (quality or {}).get("estabilidad") or {}
    if "puntaje" not in value and not value.get("dias"):
        return 1
    samples = _stability_samples(quality)
    if not samples:
        return 1
    points = _recent_stability(samples)
    return 2 if points >= STABLE else 1 if points >= REGULAR else 0


def _table(height: int, table: tuple) -> int:
    return next((points for floor, points in table if height >= floor), 0)


def _height_weight(value: dict) -> float:
    """Peso del alto en la calidad: 25 % con probe visual y 40 % sin él."""
    visual = (value.get("visual") or {}).get("score")
    return 0.25 if isinstance(visual, (int, float)) and 0 <= visual <= 100 else 0.4


def _legacy_interlaced_gap(value: dict) -> float:
    """Puntos de calidad que falta descontar a un historial anterior al 2026-12-28: el 1080i ya
    tenía 88, pero bajo 1080 no había castigo por entrelazado."""
    height = int(value.get("height") or 0)
    if not value.get("interlaced") or height >= 1080:
        return 0.0
    raw = _table(height, HEIGHT_POINTS)
    return (raw - round(raw * INTERLACED_HEIGHT_FACTOR, 1)) * _height_weight(value)


def tv_stability(tv: dict | None) -> tuple[float, float] | None:
    """(puntaje 0–100, peso 0–1) de la estabilidad vista en la TV; None si se vio poco o la app no
    informa el tiempo visto. Solo cuenta los días que traen `visto` (los cortes de días sin tiempo
    no tienen con qué dividirse)."""
    watched = cuts = 0
    for value in ((tv or {}).get("dias") or {}).values():
        if "visto" not in value:
            continue
        watched += int(value.get("visto") or 0)
        cuts += int(value.get("cortes") or 0)
    if watched < TV_MIN_WATCH:
        return None
    points = max(0.0, 100.0 - TV_CUT_PENALTY * cuts * 3600 / watched)
    return points, min(1.0, watched / TV_FULL_WATCH)


def stability_points(quality: dict | None, tv: dict | None = None) -> float:
    value = effective(quality) or {}
    samples = _stability_samples(quality)
    # Con pocas muestras se acerca de a poco; desde STABILITY_TRUSTED manda lo medido, con más
    # peso a las últimas STABILITY_RECENT_SAMPLES (2026-12-28).
    if len(samples) < STABILITY_TRUSTED:
        prior = STABILITY_PRIOR_WEIGHT
        points = (sum(samples) + STABILITY_PRIOR * prior) / (len(samples) + prior)
    else:
        points = _recent_stability(samples)
    # Lo visto en la casa pesa según el tiempo visto (desde 1 h manda solo).
    home = tv_stability(tv)
    if home:
        points = home[1] * home[0] + (1 - home[1]) * points
    # Sin el campo «audio» (mediciones anteriores a 2026-12-07) no se castiga.
    if "audio" in value and not value.get("audio"):
        points = min(points, NO_AUDIO_STABILITY)
    return points


def _quality_points_base(value: dict) -> float:
    """Puntaje de calidad de una sola medición: 40/60 resolución/bitrate; con probe visual, 25/25/50."""
    height = int(value.get("height") or 0)
    kbps = int(value.get("kbps") or 0)
    bitrate = min(100.0, 100.0 * kbps / _table(height, GOOD_KBPS)) if height else 0.0
    height_points = _table(height, HEIGHT_POINTS)
    if value.get("interlaced"):
        height_points = round(height_points * INTERLACED_HEIGHT_FACTOR, 1)
    visual = (value.get("visual") or {}).get("score")
    if isinstance(visual, (int, float)) and 0 <= visual <= 100:
        # El probe visual ya incluye bpp, bloqueo y desenfoque.
        return height_points * 0.25 + bitrate * 0.25 + float(visual) * 0.5
    return height_points * 0.4 + bitrate * 0.6


def quality_points(quality: dict | None) -> float:
    """Calidad con la que se ordena: promedio de las últimas mediciones buenas (`calidad`).

    Una ventana de 8 s y un probe de 5 s saltan mucho entre días; promediar 4 como la
    estabilidad promedia 7 evita que el ruido del día fabrique o borre un «gana por 10».
    Sin historial (mediciones viejas o de prueba) se usa la fórmula del día.
    """
    value = effective(quality)
    if not value:
        return 0.0
    averaged = (value.get("calidad") or {}).get("puntaje")
    if isinstance(averaged, (int, float)):
        points = float(averaged)
        if (value.get("calidad") or {}).get("v") != QUALITY_VERSION:
            # 2026-12-28: un historial viejo de un entrelazado bajo 1080 no trae el castigo.
            points = max(0.0, points - _legacy_interlaced_gap(value))
        return points
    return _quality_points_base(value)


def host_of(url: str | None) -> str:
    return (urlparse(str(url or "")).hostname or "").casefold()


def ac3_hosts(versions) -> frozenset[str]:
    """Servidores «AC3»: de sus versiones que abren, ≥80 % traen AC3 (mínimo 3 versiones).
    `versions` son pares (url, quality)."""
    counts: dict[str, list[int]] = {}
    for url, quality in versions:
        value = effective(quality)
        host = host_of(url)
        if not value or not host:
            continue
        seen = counts.setdefault(host, [0, 0])
        seen[0] += 1
        seen[1] += bool(value.get("ac3"))
    return frozenset(host for host, (total, ac3) in counts.items()
                     if total >= AC3_HOST_MIN and ac3 >= AC3_HOST_SHARE * total)


def frame_fps(fps, interlaced: bool = False) -> float:
    """FPS en cuadros: si un entrelazado declara campos (≥ 40: 50/59,94/60), se divide por 2."""
    value = float(fps or 0)
    if interlaced and value >= INTERLACED_FIELD_FPS_MIN:
        return value / 2
    return value


def sports_points(value: dict) -> float:
    """Ajuste de Deportes en puntos de alto (pesa como el alto dentro de la calidad). El bono de
    50/60 fps es para progresivo: un entrelazado a 59,94 cuenta 29,97 cuadros (2026-12-28)."""
    fps = frame_fps(value.get("fps"), bool(value.get("interlaced")))
    if fps >= 49:
        return SPORTS_FPS_BONUS
    if 0 < fps < 29:
        return -SPORTS_LOW_FPS_PENALTY
    return 0.0


def tv_stats(tv: dict | None) -> tuple[int, int, int | None]:
    """(aperturas, fallas, ms promedio hasta la imagen) de los días guardados del informe de la TV."""
    opened = failed = ms_total = 0
    for value in ((tv or {}).get("dias") or {}).values():
        count = int(value.get("abre") or 0)
        opened += count
        failed += int(value.get("falla") or 0)
        ms_total += int(value.get("ms") or 0) * count
    return opened, failed, (round(ms_total / opened) if opened else None)


def opens_on_tv(tv: dict | None) -> bool:
    return tv_stats(tv)[0] > 0


def fails_on_tv(tv: dict | None) -> bool:
    opened, failed, _ = tv_stats(tv)
    return opened == 0 and failed >= TV_FAILS_TO_PENALIZE


def open_penalty(value: dict, tv: dict | None = None) -> float:
    tv_ms = tv_stats(tv)[2]
    opening = tv_ms if tv_ms is not None else value.get("abre_ms")
    if not isinstance(opening, (int, float)):
        return 0.0
    return next((points for limit, points in OPEN_PENALTIES if opening > limit), 0.0)


def is_surround(value: dict) -> bool:
    """Alguna pista de audio trae 5.1 o más canales (6+), en cualquier idioma.

    Desde 2026-12-28 manda ``audio_51`` (medido sobre todas las pistas; ``audio_channels``
    sigue siendo solo la primera). Las mediciones viejas sin ``audio_51`` caen a
    ``audio_channels`` ≥ 6; sin pistas o sin datos es False.
    """
    if isinstance(value.get("audio_51"), bool):
        return value["audio_51"]
    try:
        return int(value.get("audio_channels") or 0) >= SURROUND_MIN_CHANNELS
    except (TypeError, ValueError):
        return False


def lacks_spanish(value: dict) -> bool:
    """Las pistas traen idioma y ninguna es español (sin etiquetas no se juzga)."""
    langs = [str(lang).strip().casefold() for lang in value.get("audio_langs") or []]
    known = [lang for lang in langs if lang and lang not in {"und", "unknown", "mis"}]
    return bool(known) and not any(lang in SPANISH_LANGS for lang in known)


def score(quality: dict | None, url: str | None = None, hosts: frozenset[str] = frozenset(),
          sports: bool = False, tv: dict | None = None) -> float | None:
    """Estabilidad y calidad con el mismo peso, más AC3, 5.1 de cualquier pista y los ajustes
    de 2026-12-13 (Deportes, apertura, audio sin español); None si no hay medición útil."""
    value = effective(quality)
    if not value:
        return None
    if "audio" in value and not value.get("audio"):
        # 2026-12-28: sin audio confirmado no puntúa nada, aunque el resto sea bueno.
        return 0.0
    quality_part = quality_points(quality)
    if sports:
        # El alto pesa 25 % de la calidad con probe visual y 40 % sin él.
        weight = _height_weight(value)
        quality_part = max(0.0, min(100.0, quality_part + weight * sports_points(value)))
    points = (stability_points(quality, tv) + quality_part) / 2
    points -= open_penalty(value, tv)
    if fails_on_tv(tv):
        points -= TV_FAIL_PENALTY
    if lacks_spanish(value):
        points -= NO_SPANISH_PENALTY
    if value.get("ac3"):
        points += AC3_BONUS
    if is_surround(value):
        points += SURROUND_BONUS
    if url and host_of(url) in hosts:
        points += AC3_HOST_BONUS
    return round(points, 1)


def rank_key(quality: dict | None, url: str | None = None, hosts: frozenset[str] = frozenset(),
             sports: bool = False, tv: dict | None = None) -> tuple:
    """Orden de las copias: puntaje; lo que GitHub no abre pero sí la TV, después; lo que no abre
    en ninguna parte (dos veces seguidas en GitHub), al final."""
    points = score(quality, url, hosts, sports, tv)
    if points is not None:
        return (1, points)
    return (0.5, tv_stats(tv)[0]) if opens_on_tv(tv) else (0,)


def copy_key(hosts: frozenset[str], sports: bool = False):
    return lambda copy: rank_key(copy.get("quality"), copy.get("url"), hosts, sports, copy.get("tv"))


def usable(copy: dict) -> bool:
    """Abre en GitHub (o abrió hace poco) o en la TV."""
    return bool(effective(copy.get("quality"))) or opens_on_tv(copy.get("tv"))


def is_sports(entry: dict) -> bool:
    return str(entry.get("group") or "").casefold() == "deportes" or is_espn(entry)


def diversify(copies: list, avoid_host: str = "") -> list:
    """Reparte por servidor las copias que abren, ya ordenadas por puntaje: cada una es la mejor
    que queda en otro servidor que la anterior (la primera, distinto de la principal). Si solo
    quedan del mismo servidor, siguen en su orden. Las que no abren quedan al final como estaban."""
    working = [copy for copy in copies if usable(copy)]
    rest = [copy for copy in copies if not usable(copy)]
    ordered, last = [], (avoid_host or "").casefold()
    while working:
        pick = next((copy for copy in working if host_of(copy.get("url")) != last), working[0])
        working.remove(pick)
        ordered.append(pick)
        last = host_of(pick.get("url"))
    return ordered + rest


def sort_copies(entry: dict, principal_url: str | None, hosts: frozenset[str]) -> None:
    copies = entry.get("backups", [])
    copies.sort(key=copy_key(hosts, is_sports(entry)), reverse=True)
    entry["backups"] = diversify(copies, host_of(principal_url))


def beats(challenger: float | None, principal: float | None) -> bool:
    """Gana claro: 10 puntos más (puntajes de `score`). Diferencias chicas solo ordenan respaldos."""
    if challenger is None:
        return False
    return principal is None or challenger >= principal + SWAP_MARGIN


def is_espn(entry: dict) -> bool:
    """ESPN con la regla 720p60. `"regla_espn": false` la quita (2026-12-24, feeds aparte como
    «ESPN 2 Chile» con copias 480i: «Agrega ambos, con nombre del feed, los 480p igual»)."""
    return "ESPN" in str(entry.get("display_name") or "").upper() and entry.get("regla_espn") is not False


def meets_espn_rule(quality: dict | None) -> bool | None:
    """Máx. 1280×720, progresivo, ≥59 fps. None si no hay medición útil (no se juzga)."""
    value = effective(quality)
    if not value:
        return None
    height, width = int(value.get("height") or 0), int(value.get("width") or 0)
    return (0 < height <= ESPN_MAX_HEIGHT and width <= ESPN_MAX_WIDTH and not value.get("interlaced")
            and float(value.get("fps") or 0) >= ESPN_MIN_FPS)


def allowed(entry: dict, quality: dict | None) -> bool:
    return not is_espn(entry) or meets_espn_rule(quality) is not False


def carry_quality(previous: dict | None, current: dict, measured_at: str = "") -> dict:
    """La medición de hoy con su falla seguida (carry_failures), desde cuándo no abre, la
    estabilidad de 7 días y el promedio de calidad de las últimas QUALITY_DAYS mediciones
    buenas (una por fecha: dos corridas el mismo día reemplazan la del día, no suman)."""
    current = dict(current)
    today = current.pop("estabilidad_hoy", None)
    result = carry_failures(previous, current)
    if not current.get("ok") and measured_at:
        since = (previous or {}).get("sin_senal_desde") if not (previous or {}).get("ok") else None
        result["sin_senal_desde"] = since or measured_at[:10]
    if current.get("ok"):
        points = _quality_points_base(current)
        # Tras una falla el historial vive en last_ok, no en el dict del día.
        history = (previous or {}).get("calidad") or ((previous or {}).get("last_ok") or {}).get("calidad") or {}
        days = list(history.get("dias") or [])
        if history.get("v") != QUALITY_VERSION:
            gap = _legacy_interlaced_gap(current)
            if gap:
                days = [max(0.0, float(day) - gap) for day in days]
        day = measured_at[:10]
        if day and history.get("hasta") == day and days:
            days[-1] = points
        else:
            days.append(points)
        days = days[-QUALITY_DAYS:]
        result["calidad"] = {"dias": [round(p, 1) for p in days],
                              "puntaje": round(sum(days) / len(days), 1),
                              "hasta": day or history.get("hasta", "")}
        if (history.get("v") == QUALITY_VERSION
                or (current.get("interlaced") and int(current.get("height") or 0) < 1080)):
            result["calidad"]["v"] = QUALITY_VERSION
    earlier = (previous or {}).get("estabilidad") or {}
    # La 1.ª medición (2026-12-08 05:09 UTC) contó avisos del decodificador como errores: sus
    # muestras no llevan "v" y no se usan.
    days = list(earlier.get("dias") or []) if earlier.get("v") == STABILITY_VERSION else []
    if not current.get("ok"):
        today = {"segundos": 0.0, "cortes": 0, "errores": 0, "puntaje": 0}
    elif not today:
        # Abrió pero no se leyó en vivo (medición sin estabilidad): no suma un día.
        if days:
            result["estabilidad"] = earlier
        return result
    days = (days + [int(today["puntaje"])])[-STABILITY_DAYS:]
    result["estabilidad"] = {"v": STABILITY_VERSION, "dias": days, "puntaje": round(sum(days) / len(days)),
                             "cortes": int(today.get("cortes") or 0), "errores": int(today.get("errores") or 0)}
    return result


def carry_failures(previous: dict | None, current: dict) -> dict:
    """Suma fallas seguidas y guarda la última medición buena para no bajar por una sola falla."""
    if current.get("ok"):
        return current
    previous = previous or {}
    current = dict(current)
    current["fails"] = int(previous.get("fails") or 0) + 1 if not previous.get("ok") else 1
    last_ok = {k: v for k, v in previous.items() if k not in {"fails", "last_ok", "estabilidad"}} if previous.get("ok") \
        else previous.get("last_ok")
    if last_ok:
        current["last_ok"] = last_ok
    return current


def manual_pin(entry: dict, principal_url: str | None) -> bool:
    """Principal elegida en la app: manda mientras abra; se suelta con 2 fallas seguidas o si cambió."""
    pin = entry.get("principal_manual")
    if not pin:
        return False
    fails = int((entry.get("principal_quality") or {}).get("fails") or 0)
    if not isinstance(pin, dict) or pin.get("url") != principal_url or fails >= MANUAL_FAILS_TO_RELEASE:
        entry.pop("principal_manual", None)
        return False
    return True


def order_channel(entry: dict, principal_url: str | None, measured_at: str,
                  hosts: frozenset[str] = frozenset()) -> dict | None:
    """Ordena las copias y, si toca, cambia la principal. Devuelve el cambio o None.

    `principal_url` es la URL publicada de la principal (Lista 1 o Lista 2); None si no
    se puede cambiar (resolutor, sin URL fija o canal fuera de las listas).
    """
    # Orden estable: a igual medición se respeta el orden actual; luego, repartido por servidor.
    sort_copies(entry, principal_url, hosts)
    # 2026-12-28: una sola medición basta; `candidata` es campo legado y se limpia siempre.
    entry.pop("candidata", None)
    copies = entry.get("backups", [])
    if entry.get("orden_fijo") or not principal_url or not is_persistable_url(principal_url):
        return None
    if not allowed(entry, entry.get("principal_quality")):
        # Regla ESPN: en la misma medición; si ninguna copia cumple, la principal se queda.
        best = max((copy for copy in copies if (copy.get("quality") or {}).get("ok")
                    and meets_espn_rule(copy["quality"]) and is_persistable_url(copy.get("url"))),
                   key=copy_key(hosts, is_sports(entry)), default=None)
        return _swap(entry, best, principal_url, TRASH_ESPN, hosts) if best else None
    principal_quality = entry.get("principal_quality") or {}
    if manual_pin(entry, principal_url):
        return None
    if not principal_quality.get("ok") and int(principal_quality.get("fails") or 0) < FAILS_TO_DROP:
        # Una sola falla: puede ser bloqueo de país desde EE. UU.; se respeta su lugar.
        return None
    # Referencia para ganarle el puesto: la principal de hoy, o su última medición buena si
    # ya falló dos veces seguidas (con la estabilidad que trae hoy puesta encima).
    reference = principal_quality
    if not principal_quality.get("ok"):
        reference = {**(principal_quality.get("last_ok") or {}),
                     "estabilidad": principal_quality.get("estabilidad")}
        if not reference.get("height"):
            return None

    sports = is_sports(entry)
    # El ganador se elige por puntaje, no por el orden repartido por servidor.
    eligible = [copy for copy in copies
                if (copy.get("quality") or {}).get("ok") and is_persistable_url(copy.get("url"))]
    # Estable primero (2026-12-24, «Los canales que está eligiendo la lista por calidades se están
    # pegando»): si alguna copia es estable, solo compiten las estables; una principal inestable
    # cede ante una estable sin el margen de 10 puntos.
    stable = [copy for copy in eligible if stability_points(copy.get("quality"), copy.get("tv")) >= STABLE]
    principal_stable = stability_points(reference, entry.get("principal_tv")) >= STABLE
    # Una principal estable solo la reemplaza otra estable.
    best = max(stable if stable or principal_stable else eligible, key=copy_key(hosts, sports), default=None)
    unstable_out = bool(stable) and not principal_stable
    if not best or not (unstable_out or beats(score(best["quality"], best["url"], hosts, sports, best.get("tv")),
                                              score(reference, principal_url, hosts, sports,
                                                    entry.get("principal_tv")))):
        return None
    if unstable_out:
        # Estable primero manda sin margen ni espera: la estabilidad ya promedia varios días.
        return _swap(entry, best, principal_url, "estable primero", hosts)

    return _swap(entry, best, principal_url, "mejor versión medida", hosts)


def _swap(entry: dict, best: dict, principal_url: str, why: str, hosts: frozenset[str]) -> dict:
    copies = entry["backups"]
    entry.pop("candidata", None)
    new_url = best["url"]
    best["url"] = principal_url
    best["quality"], entry["principal_quality"] = entry["principal_quality"], best["quality"]
    if "source_name" in entry and "source_name" in best:
        best["source_name"], entry["source_name"] = entry["source_name"], best["source_name"]
    sort_copies(entry, new_url, hosts)
    entry.pop("principal_manual", None)
    return {"url": new_url, "slot": best["tvg_id"], "old_url": principal_url, "why": why}


def days_without_signal(quality: dict | None, measured_at: str) -> int:
    since = (quality or {}).get("sin_senal_desde")
    if (quality or {}).get("ok") or not since:
        return 0
    try:
        return (date.fromisoformat(measured_at[:10]) - date.fromisoformat(since)).days
    except ValueError:
        return 0


def opened_from_here(quality: dict | None) -> bool:
    """¿Abrió alguna vez desde GitHub? Sin `last_ok` nunca abrió en esta medición: puede ser una
    señal que solo funciona desde Chile, y no se la manda a la papelera por no abrir."""
    return bool((quality or {}).get("last_ok"))


def move_dead_copies(entry: dict, measured_at: str) -> tuple[int, int]:
    """Copias sin señal 7 días que alguna vez abrieron desde GitHub, o ESPN fuera de regla →
    `papelera` (con `papelera_motivo`); las de la papelera que abren (y, en un ESPN, cumplen la
    regla) → `backups`. Devuelve (a la papelera, de vuelta)."""
    copies = entry.get("backups", [])
    trash = entry.get("papelera", [])
    out = []
    for copy in copies:
        if (days_without_signal(copy.get("quality"), measured_at) >= DEAD_DAYS
                and opened_from_here(copy.get("quality")) and not opens_on_tv(copy.get("tv"))):
            out.append((copy, TRASH_NO_SIGNAL))
        elif not allowed(entry, copy.get("quality")):
            out.append((copy, TRASH_ESPN))
    back = [copy for copy in trash
            if copy.get("papelera_motivo") not in TRASH_STAYS
            and (copy.get("quality") or {}).get("ok") and allowed(entry, copy.get("quality"))]
    if not out and not back:
        return 0, 0
    for copy in back:
        copy.pop("papelera_desde", None)
        copy.pop("papelera_motivo", None)
    for copy, why in out:
        copy["papelera_desde"] = measured_at[:10]
        copy["papelera_motivo"] = why
    out_ids, back_ids = {id(copy) for copy, _ in out}, {id(copy) for copy in back}
    entry["backups"] = [copy for copy in copies if id(copy) not in out_ids] + back
    trash = [copy for copy in trash if id(copy) not in back_ids] + [copy for copy, _ in out]
    if trash:
        entry["papelera"] = trash
    else:
        entry.pop("papelera", None)
    return len(out), len(back)


def order_all(backups: dict, principal_urls: dict[str, str], streams: dict, measured_at: str) -> list[str]:
    """Ordena todos los canales; fija en `streams` (stream-overrides.json) las principales nuevas."""
    changed = []
    day = measured_at[:10]
    channels = backups.get("channels", {})
    hosts = ac3_hosts([(principal_urls.get(key), entry.get("principal_quality")) for key, entry in channels.items()]
                      + [(copy.get("url"), copy.get("quality")) for entry in channels.values()
                         for copy in entry.get("backups", []) + entry.get("papelera", [])])
    for key, entry in channels.items():
        move_dead_copies(entry, measured_at)
        swap = order_channel(entry, principal_urls.get(key), measured_at, hosts)
        if swap:
            # La principal anterior queda como copia: si es un ESPN fuera de regla, a la papelera.
            move_dead_copies(entry, measured_at)
            streams.setdefault("channels", {})[key] = {
                "url": swap["url"],
                "reason": f"{swap['why']} {day} (antes en {swap['slot']})",
            }
            changed.append(key)
    return changed
