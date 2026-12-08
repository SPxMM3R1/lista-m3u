"""Orden de las versiones de cada canal según la medición diaria (2026-12-07).

Pedido del usuario: «que la app siempre elija la mejor versión de canal», con los respaldos ordenados
por calidad. Se acordó que ordene la medición diaria (`backup-quality.yml`), no la app, y que:

- el orden sea (2026-12-08, «el parámetro ac3 sácalo; lo principal será estabilidad, después
  resolución y bitrate»; «la primera debería ser la más estable»): estabilidad (promedio de 7 días
  de 30 s en vivo, `tools/probe_stability.py`; estable ≥90, regular ≥60, inestable; sin audio
  cuenta como inestable y lo que no abre va al final) > alto > Mbps;
- una versión que no abre una vez conserve su lugar con su última medición buena; desde la segunda
  falla seguida baja al final (GitHub mide desde EE. UU. y a veces no abre lo que en Chile sí);
- la principal cambie solo cuando la misma versión le gana claro (mejor nivel, o 1,5 veces el
  bitrate con el mismo nivel) dos mediciones seguidas y la principal
  abrió en esta medición (si no abre desde EE. UU. puede ser bloqueo por país: no se cambia);
- el canal conserve su tvg-id (guía, logo, número): la URL ganadora se fija en
  `stream-overrides.json`, como el «promover respaldo» de la app, y la URL anterior pasa al lugar de
  la copia que ganó;
- una copia que no abre en 7 días seguidos pase a `papelera` del canal (2026-12-08, «mándala a una
  papelera especial donde se probarán 1 vez al día; si recuperan señal vuelven»): la app no la
  prueba, la medición diaria sí, y vuelve a `backups` el día que abre;
- no se toquen las principales TvVoo/Highfly (no se miden), las URL con token ni un canal con
  `"orden_fijo": true` en backups.json.
"""

from __future__ import annotations

from datetime import date
from urllib.parse import urlparse

AC3_CODECS = {"ac3", "eac3"}
RUNS_TO_SWAP = 2
FAILS_TO_DROP = 2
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


BITRATE_GAIN_TO_SWAP = 1.5
STABILITY_DAYS = 7
STABLE, REGULAR = 90, 60
STABILITY_VERSION = 2


def stability_band(quality: dict | None) -> int:
    """2 estable, 1 regular (o sin medir todavía), 0 inestable."""
    value = (quality or {}).get("estabilidad") or {}
    if "puntaje" not in value:
        return 1
    points = float(value["puntaje"])
    return 2 if points >= STABLE else 1 if points >= REGULAR else 0


def tier_key(quality: dict | None) -> tuple:
    """Lo que cuenta para cambiar la principal: estabilidad primero, después el alto.

    Sin medición útil (no abre dos veces seguidas) queda (0,), al final de todo. Una versión sin
    audio cuenta como inestable: se corta el sonido aunque el video siga (2026-12-08, «la primera
    debería ser la más estable»)."""
    value = effective(quality)
    if not value:
        return (0,)
    # Sin el campo «audio» (mediciones anteriores a 2026-12-07) no se castiga.
    has_audio = "audio" not in value or bool(value.get("audio"))
    band = stability_band(quality) if has_audio else 0
    return (1 + band, int(value.get("height") or 0))


def rank_key(quality: dict | None) -> tuple:
    """Orden completo de las copias: el nivel y luego los Mbps."""
    tier = tier_key(quality)
    if tier == (0,):
        return tier
    return (*tier, int(effective(quality).get("kbps") or 0) // 1000)


def beats(challenger: dict, principal: dict) -> bool:
    """Gana claro: mejor nivel, o mismo nivel con 1,5 veces el bitrate. Unos pocos Mbps más solo
    ordenan respaldos: no cambian la principal."""
    mine, theirs = tier_key(challenger), tier_key(principal)
    if mine != theirs:
        return mine > theirs
    return int(challenger.get("kbps") or 0) >= BITRATE_GAIN_TO_SWAP * int(principal.get("kbps") or 0) > 0


def carry_quality(previous: dict | None, current: dict, measured_at: str = "") -> dict:
    """La medición de hoy con su falla seguida (carry_failures), desde cuándo no abre y la
    estabilidad de 7 días."""
    current = dict(current)
    today = current.pop("estabilidad_hoy", None)
    result = carry_failures(previous, current)
    if not current.get("ok") and measured_at:
        since = (previous or {}).get("sin_senal_desde") if not (previous or {}).get("ok") else None
        result["sin_senal_desde"] = since or measured_at[:10]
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


def order_channel(entry: dict, principal_url: str | None, measured_at: str) -> dict | None:
    """Ordena las copias y, si toca, cambia la principal. Devuelve el cambio o None.

    `principal_url` es la URL publicada de la principal; None si no se puede cambiar
    (resolutor, Lista 2, sin URL fija).
    """
    copies = entry.get("backups", [])
    # Orden estable: a igual medición se respeta el orden actual.
    copies.sort(key=lambda copy: rank_key(copy.get("quality")), reverse=True)
    if (entry.get("orden_fijo") or not principal_url or not is_persistable_url(principal_url)
            or not (entry.get("principal_quality") or {}).get("ok")):
        entry.pop("candidata", None)
        return None

    best = next((copy for copy in copies
                 if (copy.get("quality") or {}).get("ok") and is_persistable_url(copy.get("url"))), None)
    if not best or not beats(best["quality"], entry["principal_quality"]):
        entry.pop("candidata", None)
        return None

    state = entry.get("candidata") or {}
    if state.get("url") == best["url"]:
        runs = int(state.get("mediciones") or 1)
        if state.get("ultima") != measured_at:
            runs += 1
    else:
        runs = 1
    if runs < RUNS_TO_SWAP:
        entry["candidata"] = {"url": best["url"], "tvg_id": best["tvg_id"], "mediciones": runs,
                              "ultima": measured_at}
        return None

    entry.pop("candidata", None)
    new_url = best["url"]
    best["url"] = principal_url
    best["quality"], entry["principal_quality"] = entry["principal_quality"], best["quality"]
    if "source_name" in entry and "source_name" in best:
        best["source_name"], entry["source_name"] = entry["source_name"], best["source_name"]
    copies.sort(key=lambda copy: rank_key(copy.get("quality")), reverse=True)
    return {"url": new_url, "slot": best["tvg_id"], "old_url": principal_url}


def days_without_signal(quality: dict | None, measured_at: str) -> int:
    since = (quality or {}).get("sin_senal_desde")
    if (quality or {}).get("ok") or not since:
        return 0
    try:
        return (date.fromisoformat(measured_at[:10]) - date.fromisoformat(since)).days
    except ValueError:
        return 0


def move_dead_copies(entry: dict, measured_at: str) -> tuple[int, int]:
    """Copias sin señal 7 días → `papelera`; las de la papelera que abrieron → `backups`.
    Devuelve (a la papelera, de vuelta)."""
    copies = entry.get("backups", [])
    trash = entry.get("papelera", [])
    dead = [copy for copy in copies if days_without_signal(copy.get("quality"), measured_at) >= DEAD_DAYS]
    back = [copy for copy in trash if (copy.get("quality") or {}).get("ok")]
    if not dead and not back:
        return 0, 0
    for copy in back:
        copy.pop("papelera_desde", None)
    for copy in dead:
        copy["papelera_desde"] = measured_at[:10]
    dead_ids, back_ids = {id(copy) for copy in dead}, {id(copy) for copy in back}
    entry["backups"] = [copy for copy in copies if id(copy) not in dead_ids] + back
    trash = [copy for copy in trash if id(copy) not in back_ids] + dead
    if trash:
        entry["papelera"] = trash
    else:
        entry.pop("papelera", None)
    return len(dead), len(back)


def order_all(backups: dict, principal_urls: dict[str, str], streams: dict, measured_at: str) -> list[str]:
    """Ordena todos los canales; fija en `streams` (stream-overrides.json) las principales nuevas."""
    changed = []
    day = measured_at[:10]
    for key, entry in backups.get("channels", {}).items():
        move_dead_copies(entry, measured_at)
        swap = order_channel(entry, principal_urls.get(key), measured_at)
        if swap:
            streams.setdefault("channels", {})[key] = {
                "url": swap["url"],
                "reason": f"mejor versión medida {day} (antes en {swap['slot']})",
            }
            changed.append(key)
    return changed
