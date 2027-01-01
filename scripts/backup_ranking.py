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
  sin probe visual, 40% alto + 60% Mbps; lo que no abre va al final. Un video HEVC/H.265
  multiplica la calidad por 1,05 (tope 100; 2027-01-01) y el desenfoque penaliza más
  (`tools/probe_visual_quality.py`). La calidad se promedia en
  las últimas 4 mediciones buenas por fecha (`calidad` en cada medición), con más peso a lo
  reciente (50 % promedio de los últimos 2 días + 50 % ventana de 4) y un empujón al último día
  si cae 15+ puntos (2026-12-30; ver abajo),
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
- la principal cambie solo cuando la mejor copia le gana por el **margen de evidencia** de sus
  muestras (2026-12-30; se acabaron el margen fijo de 10 y el veto «estable primero»); si la
  diferencia es chica se remide cara a cara en la misma corrida. Una copia con estabilidad < 60
  no puede aspirar a principal. Si la principal no abre una vez se la respeta (puede ser bloqueo
  desde EE. UU.), pero con dos fallas seguidas sí se la puede reemplazar por quien le gane a su
  última medición buena;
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

Estabilidad reciente (2026-12-28, «Hazlo»): el puntaje de estabilidad pondera 50 % las últimas
5 muestras y 50 % la ventana de 21, conservando el prior de 65 con menos de 3 muestras, la
mezcla con la TV y el tope de 40 sin audio; `candidata` queda como campo legado que se limpia
al ordenar.

Principal siempre la mejor (2026-12-30, pedido del usuario «que el principal siempre sea el
mejor»): el puntaje esperado manda y la evidencia decide cuándo la diferencia es real.

- El margen para cambiar ya no es 10 fijo: `evidence_margin` suma la incertidumbre de las
  muestras de ambas señales (dispersión y cantidad de días de calidad, de muestras de
  estabilidad y de la TV). La copia debe superar `score(principal) + margen`; una copia nueva o
  con muestras dispares necesita más ventaja, una con historial consistente necesita menos.
- «Estable primero» deja de ser veto: la estabilidad pesa la mitad del puntaje y una copia con
  `stability_points < 60` no puede ser principal, pero una copia de 60–89 con mejor puntaje
  esperado sí puede reemplazar a una de 90+. Una principal inestable no es desalojada por una
  copia de menor puntaje.
- Si la diferencia cae a ≤3 puntos del margen, `recheck_ids` marca principal y mejor copia y
  `measure_backup_quality.py` vuelve a medirlas cara a cara con lectura de 90 s en la misma
  corrida; solo se cambia si la segunda medición confirma.
- El artefacto de medición lleva un manifiesto `tvg-id → URL`; `apply` no toca un canal cuya
  principal o copia cambió mientras se medía y `order_all` lo saltea. `audit_principals` (y
  `scripts/verify_backup_principals.py`, antes y después de publicar) comprueba que ninguna
  copia elegible gane por evidencia sin promoverse, que la principal publicada sea una URL
  medida y que `stream-overrides.json` coincida con la lista. Las excepciones (pin manual,
  `orden_fijo`, sin URL fija, regla ESPN, falla única) se informan como tales.

Informe de la TV (VibeM3U 0.7.04, 2026-12-13, «Haz solo la primera»): `tv` en cada copia y
`principal_tv` en el canal (cargados al vuelo desde el resumen cifrado, `scripts/apply_tv_reports.py`) cuentan por día cuántas veces abrió y
falló cada versión en la casa. Lo que abrió en la TV en esos días no va a la papelera ni al final
aunque GitHub no lo abra; lo que en la TV solo falló (2 o más, ninguna apertura) pierde 25 puntos;
el tiempo hasta la imagen medido en la TV reemplaza al de GitHub.
"""

from __future__ import annotations

import math
import statistics
from datetime import date
from urllib.parse import urlparse

AC3_CODECS = {"ac3", "eac3"}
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


# Evidencia (2026-12-30, pedido del usuario «que el principal siempre sea el mejor»): se acabó
# el margen fijo de 10 y el veto «estable primero». Gana quien tiene mejor puntaje esperado y,
# además, supera al principal por el margen que corresponde a la incertidumbre de sus muestras.
# Si la diferencia cae dentro de esa banda, la corrida hace una segunda medición cara a cara.
# La estabilidad sigue valiendo la mitad del puntaje y una copia con estabilidad < REGULAR (60)
# no puede aspirar a principal; no se promueve una señal inestable por nítida que sea.
EVIDENCE_Z = 1.5
RECHECK_BAND = 3.0
QUALITY_RECENT_DAYS = 2
QUALITY_RECENT_WEIGHT = 0.5
QUALITY_DROP_POINTS = 15.0
QUALITY_DROP_WEIGHT = 0.5
QUALITY_NOISE_FLOOR = 2.0
QUALITY_SINGLE_SPREAD = 8.0
QUALITY_UNKNOWN_SPREAD = 10.0
STABILITY_NOISE_FLOOR = 2.0
STABILITY_SINGLE_SPREAD = 20.0
STABILITY_PRIOR_SPREAD = 10.0
STABILITY_UNKNOWN_SPREAD = 12.0
TV_STABILITY_NOISE = 6.0
# Muestras de estabilidad de la ventana: 3 mediciones al día ≈ 7 días (2026-12-13).
STABILITY_SAMPLES = 21
STABILITY_DAYS = STABILITY_SAMPLES
# Más peso a lo reciente (2026-12-28): 50 % de las últimas 5 muestras + 50 % de la ventana
# completa. Con ≤5 muestras coincide con el promedio simple.
STABILITY_RECENT_SAMPLES = 5
STABILITY_RECENT_WEIGHT = 0.5
QUALITY_DAYS = 4
STABLE, REGULAR = 90, 60
MIN_STABILITY = REGULAR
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
# HEVC/H.265 (2027-01-01): multiplicador del puntaje de calidad, con tope 100.
HEVC_CODECS = {"hevc", "h265", "h.265"}
HEVC_QUALITY_MULTIPLIER = 1.05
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


def stability_sample_count(quality: dict | None) -> int:
    """Cantidad de muestras de estabilidad reales (sin contar el prior)."""
    return len(_stability_samples(quality))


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


def is_hevc(value: dict) -> bool:
    """¿El video medido es HEVC/H.265? (`video_codec` viene de `probe_bitrate`)."""
    return str((value or {}).get("video_codec") or "").strip().casefold() in HEVC_CODECS


def _quality_days(value: dict) -> list[float]:
    """Días de calidad ya ajustados por la regla de entrelazado (sin tocar el JSON guardado)."""
    averaged = value.get("calidad") or {}
    days = [float(p) for p in averaged.get("dias") or [] if isinstance(p, (int, float))]
    if days and averaged.get("v") != QUALITY_VERSION:
        # 2026-12-28: un historial viejo de un entrelazado bajo 1080 no trae el castigo.
        gap = _legacy_interlaced_gap(value)
        if gap:
            days = [max(0.0, day - gap) for day in days]
    return days


def _recent_quality(days: list[float]) -> float:
    """Calidad con peso reciente y caída rápida (2026-12-30).

    Mitad promedio de los últimos QUALITY_RECENT_DAYS días + mitad promedio de la ventana de
    QUALITY_DAYS. Así un cambio de dos días pesa más que una medición vieja, sin que un solo
    probe ruidoso decida. Si el último día cae QUALITY_DROP_POINTS o más respecto del promedio
    anterior, se da otro 50 % al último valor: una caída fuerte se nota en la misma corrida.
    """
    if not days:
        return 0.0
    if len(days) == 1:
        return days[0]
    recent = days[-QUALITY_RECENT_DAYS:]
    weighted = (QUALITY_RECENT_WEIGHT * (sum(recent) / len(recent))
                + (1 - QUALITY_RECENT_WEIGHT) * (sum(days) / len(days)))
    previous = sum(days[:-1]) / (len(days) - 1)
    if previous - days[-1] >= QUALITY_DROP_POINTS:
        weighted = ((1 - QUALITY_DROP_WEIGHT) * weighted
                    + QUALITY_DROP_WEIGHT * days[-1])
    return weighted


def quality_points(quality: dict | None) -> float:
    """Calidad con la que se ordena, con más peso a lo reciente (`calidad.dias`).

    `calidad.puntaje` sigue siendo el promedio simple guardado para mostrar; para ordenar se
    recalcula desde los días con `_recent_quality`. Sin historial (mediciones viejas o de
    prueba) se usa la fórmula del día. Si el video es HEVC/H.265, el resultado se multiplica
    por `HEVC_QUALITY_MULTIPLIER` y se limita a 100.
    """
    value = effective(quality)
    if not value:
        return 0.0
    days = _quality_days(value)
    if days:
        points = _recent_quality(days)
    else:
        averaged = (value.get("calidad") or {}).get("puntaje")
        if isinstance(averaged, (int, float)):
            points = float(averaged)
            if (value.get("calidad") or {}).get("v") != QUALITY_VERSION:
                points = max(0.0, points - _legacy_interlaced_gap(value))
        else:
            points = _quality_points_base(value)
    if is_hevc(value):
        points = min(100.0, points * HEVC_QUALITY_MULTIPLIER)
    return points


def quality_uncertainty(quality: dict | None) -> float:
    """Incertidumbre de la calidad (puntos 0–100): error estándar de los días medidos.

    Con un solo día o sin historial no hay dispersión estimable y se usa una banda amplia; con
    dos o más se usa el error estándar, con un piso por el ruido del probe.
    """
    value = effective(quality)
    if not value:
        return 0.0
    days = _quality_days(value)
    if len(days) >= 2:
        return max(QUALITY_NOISE_FLOOR, statistics.stdev(days) / math.sqrt(len(days)))
    if len(days) == 1:
        return QUALITY_SINGLE_SPREAD
    return QUALITY_UNKNOWN_SPREAD


def stability_uncertainty(quality: dict | None, tv: dict | None = None) -> float:
    """Incertidumbre de la estabilidad, con el mismo prior y la misma TV que `stability_points`."""
    value = effective(quality) or quality or {}
    if "audio" in value and not value.get("audio"):
        return 0.0
    samples = _stability_samples(quality)
    count = len(samples)
    prior_weight = STABILITY_PRIOR_WEIGHT if count < STABILITY_TRUSTED else 0
    if count == 0:
        measured = STABILITY_UNKNOWN_SPREAD
    elif count == 1:
        measured = (math.sqrt(STABILITY_SINGLE_SPREAD ** 2
                              + prior_weight * STABILITY_PRIOR_SPREAD ** 2)
                    / (count + prior_weight))
    elif count == 2:
        measured = (math.sqrt(2 * statistics.variance(samples)
                              + prior_weight * STABILITY_PRIOR_SPREAD ** 2)
                    / (count + prior_weight))
    else:
        measured = max(STABILITY_NOISE_FLOOR, statistics.stdev(samples) / math.sqrt(count))
    home = tv_stability(tv)
    if home:
        weight = home[1]
        measured = math.sqrt(((1 - weight) * measured) ** 2
                             + (weight * TV_STABILITY_NOISE) ** 2)
    return measured


def score_uncertainty(quality: dict | None, url: str | None = None,
                      hosts: frozenset[str] = frozenset(), sports: bool = False,
                      tv: dict | None = None) -> float:
    """Incertidumbre del puntaje total (misma escala que `score`)."""
    value = effective(quality)
    if not value:
        return 0.0
    if "audio" in value and not value.get("audio"):
        return 0.0
    return 0.5 * math.sqrt(quality_uncertainty(quality) ** 2
                           + stability_uncertainty(quality, tv) ** 2)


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


def ac3_hosts_for(backups: dict, principal_urls: dict[str, str]) -> frozenset[str]:
    """Servidores AC3 considerando las principales publicadas y todas las copias/papelera."""
    channels = backups.get("channels", {})
    return ac3_hosts([(principal_urls.get(key), entry.get("principal_quality"))
                      for key, entry in channels.items()]
                     + [(copy.get("url"), copy.get("quality")) for entry in channels.values()
                        for copy in entry.get("backups", []) + entry.get("papelera", [])])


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


def beats(challenger: float | None, principal: float | None, margin: float = 0.0) -> bool:
    """El aspirante supera al principal por el margen de evidencia de esta comparación."""
    if challenger is None:
        return False
    return principal is None or challenger >= principal + margin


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


def pin_active(entry: dict, principal_url: str | None) -> bool:
    """Principal fijada en la app, vigente (sin mutar la entrada)."""
    pin = entry.get("principal_manual")
    if not isinstance(pin, dict) or not pin or pin.get("url") != principal_url:
        return False
    return int((entry.get("principal_quality") or {}).get("fails") or 0) < MANUAL_FAILS_TO_RELEASE


def manual_pin(entry: dict, principal_url: str | None) -> bool:
    """Principal elegida en la app: manda mientras abra; se suelta con 2 fallas seguidas o si cambió."""
    if not entry.get("principal_manual"):
        return False
    if pin_active(entry, principal_url):
        return True
    entry.pop("principal_manual", None)
    return False


def eligible_copies(entry: dict, hosts: frozenset[str]) -> list[dict]:
    """Copias que pueden aspirar a la principal: abren, URL fija, regla ESPN y estabilidad ≥60."""
    return [copy for copy in entry.get("backups", [])
            if (copy.get("quality") or {}).get("ok")
            and is_persistable_url(copy.get("url"))
            and allowed(entry, copy.get("quality"))
            and stability_points(copy.get("quality"), copy.get("tv")) >= MIN_STABILITY]


def _principal_reference(entry: dict) -> tuple[dict | None, str | None]:
    """Medición contra la que compite una copia: la de hoy o la última buena, con la
    estabilidad de hoy encima si la principal ya lleva dos fallas."""
    quality = entry.get("principal_quality") or {}
    if not quality:
        return None, "principal sin medición"
    if quality.get("ok"):
        return quality, None
    if int(quality.get("fails") or 0) < FAILS_TO_DROP:
        return None, "principal con una sola falla"
    reference = {**(quality.get("last_ok") or {}),
                 "estabilidad": quality.get("estabilidad")}
    if not reference.get("height"):
        return None, "principal sin última medición buena"
    return reference, None


def evidence_margin(principal_quality: dict, principal_url: str | None,
                    challenger_quality: dict, challenger_url: str | None,
                    hosts: frozenset[str] = frozenset(), sports: bool = False,
                    principal_tv: dict | None = None, challenger_tv: dict | None = None) -> float:
    """Cuánto tiene que ganar el aspirante para que la diferencia no sea ruido de las muestras."""
    principal = score_uncertainty(principal_quality, principal_url, hosts, sports, principal_tv)
    challenger = score_uncertainty(challenger_quality, challenger_url, hosts, sports, challenger_tv)
    return EVIDENCE_Z * math.sqrt(principal ** 2 + challenger ** 2)


def assess_principal(entry: dict, principal_url: str | None,
                     hosts: frozenset[str] = frozenset()) -> dict:
    """Decide sin mutar si una copia debe reemplazar a la principal (2026-12-30).

    `tipo` puede ser:
    - ``candidato``: hay comparación por puntaje esperado; ``promote`` y ``revisar`` dicen si gana
      por la evidencia y si la diferencia es tan chica que conviene una medición cara a cara.
    - ``espn``: la principal no cumple la regla 720p60 y hay una copia que sí.
    - ``excluido``: `orden_fijo`, sin URL fija, pin manual, falla única, etc. (``motivo``).

    La estabilidad mínima ya se aplicó al armar las copias elegibles; una copia inestable no
    reemplaza a nadie aunque su calidad sea mejor. Una principal inestable no es desalojada por
    una copia de menor puntaje: eso habría sido volver a «estable primero» por encima del puntaje.
    """
    if entry.get("orden_fijo"):
        return {"tipo": "excluido", "motivo": "orden_fijo", "promote": False, "revisar": False}
    if not principal_url or not is_persistable_url(principal_url):
        return {"tipo": "excluido", "motivo": "sin URL fija", "promote": False, "revisar": False}
    if not allowed(entry, entry.get("principal_quality")):
        # Regla ESPN: en la misma medición; si ninguna copia cumple, la principal se queda.
        best = max((copy for copy in entry.get("backups", [])
                    if (copy.get("quality") or {}).get("ok")
                    and meets_espn_rule(copy["quality"]) and is_persistable_url(copy.get("url"))),
                   key=copy_key(hosts, is_sports(entry)), default=None)
        if best:
            return {"tipo": "espn", "best": best, "motivo": TRASH_ESPN,
                    "promote": True, "revisar": False}
        return {"tipo": "excluido", "motivo": "regla ESPN sin copia válida",
                "promote": False, "revisar": False}
    if pin_active(entry, principal_url):
        return {"tipo": "excluido", "motivo": "principal elegida en la app",
                "promote": False, "revisar": False}
    reference, issue = _principal_reference(entry)
    if reference is None:
        return {"tipo": "excluido", "motivo": issue, "promote": False, "revisar": False}

    sports = is_sports(entry)
    principal_score = score(reference, principal_url, hosts, sports, entry.get("principal_tv"))
    best = max(eligible_copies(entry, hosts), key=copy_key(hosts, sports), default=None)
    result = {
        "tipo": "candidato", "reference": reference, "best": best,
        "principal_score": principal_score, "challenger_score": None,
        "margin": None, "gap": None, "promote": False, "revisar": False,
    }
    if best is None or principal_score is None:
        return result
    challenger_score = score(best.get("quality"), best.get("url"), hosts, sports, best.get("tv"))
    margin = evidence_margin(reference, principal_url, best["quality"], best["url"], hosts,
                             sports, entry.get("principal_tv"), best.get("tv"))
    result.update({"challenger_score": challenger_score, "margin": margin})
    if challenger_score is None:
        return result
    gap = challenger_score - principal_score
    promote = beats(challenger_score, principal_score, margin)
    revisar = False
    if promote:
        revisar = gap - margin <= RECHECK_BAND
    elif gap > 0:
        revisar = margin - gap <= RECHECK_BAND
    result.update({"gap": gap, "promote": promote, "revisar": revisar})
    return result


def recheck_ids(backups: dict, principal_urls: dict[str, str],
                hosts: frozenset[str] | None = None) -> set[str]:
    """tvg-id que necesitan una segunda medición cara a cara en esta corrida.

    Se revisan solo los canales con una decisión regular (no pines, `orden_fijo`, fallas ni
    regla ESPN) donde el aspirante gana o queda cerca del margen de evidencia. La idea es que
    una diferencia chica no cambie la principal con una sola lectura; se vuelve a medir a ambos
    y solo queda el que confirma. El resultado incluye a la principal y a la mejor copia.
    """
    channels = backups.get("channels", {})
    if hosts is None:
        hosts = ac3_hosts_for(backups, principal_urls)
    ids: set[str] = set()
    for key, entry in channels.items():
        principal_url = principal_urls.get(key)
        if not principal_url:
            continue
        decision = assess_principal(entry, principal_url, hosts)
        if decision.get("tipo") == "candidato" and decision.get("revisar") and decision.get("best"):
            ids.add(key)
            ids.add(decision["best"]["tvg_id"])
    return ids


def order_channel(entry: dict, principal_url: str | None, measured_at: str,
                  hosts: frozenset[str] = frozenset()) -> dict | None:
    """Ordena las copias y, si toca, cambia la principal. Devuelve el cambio o None.

    `principal_url` es la URL publicada de la principal (Lista 1 o Lista 2); None si no
    se puede cambiar (resolutor, sin URL fija o canal fuera de las listas).
    """
    # Orden estable: a igual medición se respeta el orden actual; luego, repartido por servidor.
    sort_copies(entry, principal_url, hosts)
    # `candidata` es campo legado y se limpia siempre.
    entry.pop("candidata", None)
    if entry.get("orden_fijo") or not principal_url or not is_persistable_url(principal_url):
        return None
    if not allowed(entry, entry.get("principal_quality")):
        # Regla ESPN: en la misma medición; si ninguna copia cumple, la principal se queda.
        best = max((copy for copy in entry.get("backups", [])
                    if (copy.get("quality") or {}).get("ok")
                    and meets_espn_rule(copy["quality"]) and is_persistable_url(copy.get("url"))),
                   key=copy_key(hosts, is_sports(entry)), default=None)
        return _swap(entry, best, principal_url, TRASH_ESPN, hosts) if best else None
    if manual_pin(entry, principal_url):
        return None
    decision = assess_principal(entry, principal_url, hosts)
    if decision.get("tipo") == "candidato" and decision.get("promote"):
        return _swap(entry, decision["best"], principal_url, "mejor versión medida", hosts)
    return None


def _swap(entry: dict, best: dict, principal_url: str, why: str, hosts: frozenset[str]) -> dict:
    copies = entry["backups"]
    entry.pop("candidata", None)
    # Los datos de TV viajan con la URL, no con el objeto que ocupaba el puesto. Se cargan al
    # vuelo antes de ordenar y se quitan antes de guardar; si no se intercambian, la auditoría
    # y cualquier cálculo posterior mirarían la TV de la señal equivocada.
    principal_tv = entry.pop("principal_tv", None)
    best_tv = best.pop("tv", None)
    new_url = best["url"]
    best["url"] = principal_url
    best["quality"], entry["principal_quality"] = entry["principal_quality"], best["quality"]
    if "source_name" in entry and "source_name" in best:
        best["source_name"], entry["source_name"] = entry["source_name"], best["source_name"]
    if best_tv is not None:
        entry["principal_tv"] = best_tv
    if principal_tv is not None:
        best["tv"] = principal_tv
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


def audit_principals(backups: dict, principal_urls: dict[str, str], manifest: dict | None = None,
                     skipped: set[str] | frozenset[str] = frozenset()) -> dict:
    """Audita que cada principal publicada sea la mejor con la evidencia disponible (2026-12-30).

    No muta nada. Devuelve listas de ``violaciones`` (hay una copia que gana por evidencia y no
    se promovió), ``excepciones`` declaradas (pin manual, `orden_fijo`, sin URL fija, falla única,
    regla ESPN sin copia, principal sin medición) y ``cerca`` (una copia tiene mejor puntaje pero
    la diferencia aún no alcanza el margen de evidencia). Con `manifest` de la corrida también
    verifica que la URL publicada como principal sea una de las URLs medidas para ese canal.
    """
    channels = backups.get("channels", {})
    skipped = set(skipped or ())
    manifests = None if manifest is None else (manifest.get("channels") or {})
    hosts = ac3_hosts_for(backups, principal_urls)
    report: dict = {"revisados": 0, "violaciones": [], "excepciones": [], "cerca": []}

    def exception(key: str, entry: dict, motivo: str, **extra) -> None:
        report["excepciones"].append(
            {"canal": key, "nombre": entry.get("display_name", key), "motivo": motivo, **extra})

    def violation(key: str, entry: dict, motivo: str, **extra) -> None:
        report["violaciones"].append(
            {"canal": key, "nombre": entry.get("display_name", key), "motivo": motivo, **extra})

    for key, entry in channels.items():
        if key in skipped:
            exception(key, entry, "medición desactualizada; no se ordenó en esta corrida")
            continue
        principal_url = principal_urls.get(key)
        if not principal_url:
            exception(key, entry, "sin URL directa (resolutor, TvVoo, Highfly o fuera de listas)")
            continue
        if entry.get("orden_fijo"):
            exception(key, entry, "orden_fijo")
            continue
        if not is_persistable_url(principal_url):
            exception(key, entry, "URL principal no fija (token, resolutor o similar)")
            continue
        if manifests is not None:
            measured = manifests.get(key)
            measured_urls = set()
            if isinstance(measured, dict):
                if measured.get("principal"):
                    measured_urls.add(measured["principal"])
                measured_urls.update(url for url in (measured.get("copies") or {}).values() if url)
            if not measured_urls:
                violation(key, entry, "la principal no se midió en esta corrida")
                continue
            if principal_url not in measured_urls:
                violation(key, entry, "la URL publicada como principal no es una de las medidas "
                                      "para este canal en esta corrida",
                          publicada=principal_url)
                continue
            unmeasured_copies = sorted({
                copy.get("url") or ""
                for copy in entry.get("backups", []) + entry.get("papelera", [])
                if copy.get("quality") and copy.get("url") not in measured_urls
            })
            if unmeasured_copies:
                violation(key, entry, "copias con calidad cuya URL no se midió para este canal "
                                      "en esta corrida", urls=unmeasured_copies)
                continue
        quality = entry.get("principal_quality") or {}
        if not quality:
            exception(key, entry, "principal sin medición")
            continue
        if not allowed(entry, quality):
            best = max((copy for copy in entry.get("backups", [])
                        if (copy.get("quality") or {}).get("ok")
                        and meets_espn_rule(copy["quality"]) and is_persistable_url(copy.get("url"))),
                       key=copy_key(hosts, is_sports(entry)), default=None)
            if best:
                violation(key, entry, "principal fuera de regla ESPN y hay copia que cumple",
                          copia=best["tvg_id"], url=best["url"])
            else:
                exception(key, entry, "regla ESPN sin copia que cumpla")
            continue
        if pin_active(entry, principal_url):
            exception(key, entry, "principal elegida en la app")
            continue
        reference, issue = _principal_reference(entry)
        if reference is None:
            exception(key, entry, issue or "principal sin medición")
            continue
        sports = is_sports(entry)
        principal_score = score(reference, principal_url, hosts, sports, entry.get("principal_tv"))
        if principal_score is None:
            exception(key, entry, "principal sin puntaje")
            continue
        report["revisados"] += 1
        eligible = eligible_copies(entry, hosts)
        best = max(eligible, key=copy_key(hosts, sports), default=None) if eligible else None
        if best is None:
            continue
        challenger_score = score(best.get("quality"), best.get("url"), hosts, sports, best.get("tv"))
        if challenger_score is None:
            continue
        margin = evidence_margin(reference, principal_url, best["quality"], best["url"], hosts,
                                 sports, entry.get("principal_tv"), best.get("tv"))
        gap = challenger_score - principal_score
        if gap <= 0:
            continue
        item = {"canal": key, "nombre": entry.get("display_name", key),
                "principal": round(principal_score, 1), "copia": round(challenger_score, 1),
                "diferencia": round(gap, 1), "margen": round(margin, 1),
                "copia_tvg_id": best["tvg_id"], "copia_url": best["url"]}
        if beats(challenger_score, principal_score, margin):
            report["violaciones"].append({**item, "motivo": "una copia gana por evidencia y no se promovió"})
        else:
            report["cerca"].append(item)
    return report


def order_all(backups: dict, principal_urls: dict[str, str], streams: dict, measured_at: str,
              skip: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Ordena todos los canales; fija en `streams` (stream-overrides.json) las principales nuevas.

    `skip` excluye canales cuya medición quedó desactualizada (cambió su URL mientras se medía):
    no se ordenan ni se mueven copias hasta la próxima corrida.
    """
    changed = []
    day = measured_at[:10]
    channels = backups.get("channels", {})
    hosts = ac3_hosts_for(backups, principal_urls)
    for key, entry in channels.items():
        if key in skip:
            continue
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
