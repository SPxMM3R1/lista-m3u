"""Orden de las versiones de cada canal según la medición diaria (2026-12-07).

Pedido del usuario: «que la app siempre elija la mejor versión de canal», con los respaldos ordenados
por calidad y una versión con audio AC3 de principal o, si hay otra, de primer respaldo. Se acordó
que ordene la medición diaria (`backup-quality.yml`), no la app, y que:

- el orden sea: abre > tiene audio > AC3/E-AC3 con 720p o más > alto > fps (en Deportes fps antes
  que alto) > cuadros parejos > progresivo > Mbps;
- una versión que no abre una vez conserve su lugar con su última medición buena; desde la segunda
  falla seguida baja al final (GitHub mide desde EE. UU. y a veces no abre lo que en Chile sí);
- la principal cambie solo cuando la misma versión le gana claro (mejor nivel, o 1,5 veces el
  bitrate con el mismo nivel) dos mediciones seguidas y la principal
  abrió en esta medición (si no abre desde EE. UU. puede ser bloqueo por país: no se cambia);
- el canal conserve su tvg-id (guía, logo, número): la URL ganadora se fija en
  `stream-overrides.json`, como el «promover respaldo» de la app, y la URL anterior pasa al lugar de
  la copia que ganó;
- no se toquen las principales TvVoo/Highfly (no se miden), las URL con token ni un canal con
  `"orden_fijo": true` en backups.json.
"""

from __future__ import annotations

from urllib.parse import urlparse

AC3_CODECS = {"ac3", "eac3"}
RUNS_TO_SWAP = 2
FAILS_TO_DROP = 2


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


STANDARD_FPS = (23.976, 24.0, 25.0, 29.97, 30.0, 50.0, 59.94, 60.0)
BITRATE_GAIN_TO_SWAP = 1.5


def is_smooth(fps: float) -> bool:
    """Cuadros reales cerca de una tasa estándar (27,2 en vez de 29,97 = pierde cuadros)."""
    return any(abs(fps - rate) <= rate * 0.04 for rate in STANDARD_FPS)


def tier_key(quality: dict | None, sports: bool = False) -> tuple:
    """Lo que cuenta para cambiar la principal. Mayor es mejor; sin medición útil, (0,)."""
    value = effective(quality)
    if not value:
        return (0,)
    height = int(value.get("height") or 0)
    # Sin el campo «audio» (mediciones anteriores a 2026-12-07) no se castiga.
    has_audio = 1 if "audio" not in value or value.get("audio") else 0
    ac3 = 1 if value.get("ac3") and height >= 720 else 0
    fps = float(value.get("fps") or 0)
    fps_band = 2 if fps >= 47 else 1 if fps >= 23 else 0
    # Deportes: 720p a 60 cuadros vale más que 1080 a 30 (regla de respaldos ESPN).
    picture = (fps_band, height) if sports else (height, fps_band)
    return (1, has_audio, ac3, *picture, 1 if is_smooth(fps) else 0)


def rank_key(quality: dict | None, sports: bool = False) -> tuple:
    """Orden completo de las copias: el nivel, luego progresivo y Mbps."""
    tier = tier_key(quality, sports)
    if tier == (0,):
        return tier
    value = effective(quality)
    progressive = 0 if value.get("interlaced") else 1
    return (*tier, progressive, int(value.get("kbps") or 0) // 1000)


def beats(challenger: dict, principal: dict, sports: bool = False) -> bool:
    """Gana claro: mejor nivel, o mismo nivel con 1,5 veces el bitrate. Progresivo o unos pocos
    Mbps más solo ordenan respaldos: no cambian la principal."""
    mine, theirs = tier_key(challenger, sports), tier_key(principal, sports)
    if mine != theirs:
        return mine > theirs
    return int(challenger.get("kbps") or 0) >= BITRATE_GAIN_TO_SWAP * int(principal.get("kbps") or 0) > 0


def carry_failures(previous: dict | None, current: dict) -> dict:
    """Suma fallas seguidas y guarda la última medición buena para no bajar por una sola falla."""
    if current.get("ok"):
        return current
    previous = previous or {}
    current = dict(current)
    current["fails"] = int(previous.get("fails") or 0) + 1 if not previous.get("ok") else 1
    last_ok = {k: v for k, v in previous.items() if k not in {"fails", "last_ok"}} if previous.get("ok") \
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
    sports = entry.get("group") == "Deportes"
    # Orden estable: a igual medición se respeta el orden actual.
    copies.sort(key=lambda copy: rank_key(copy.get("quality"), sports), reverse=True)
    if (entry.get("orden_fijo") or not principal_url or not is_persistable_url(principal_url)
            or not (entry.get("principal_quality") or {}).get("ok")):
        entry.pop("candidata", None)
        return None

    best = next((copy for copy in copies
                 if (copy.get("quality") or {}).get("ok") and is_persistable_url(copy.get("url"))), None)
    if not best or not beats(best["quality"], entry["principal_quality"], sports):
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
    copies.sort(key=lambda copy: rank_key(copy.get("quality"), sports), reverse=True)
    return {"url": new_url, "slot": best["tvg_id"], "old_url": principal_url}


def order_all(backups: dict, principal_urls: dict[str, str], streams: dict, measured_at: str) -> list[str]:
    """Ordena todos los canales; fija en `streams` (stream-overrides.json) las principales nuevas."""
    changed = []
    day = measured_at[:10]
    for key, entry in backups.get("channels", {}).items():
        swap = order_channel(entry, principal_urls.get(key), measured_at)
        if swap:
            streams.setdefault("channels", {})[key] = {
                "url": swap["url"],
                "reason": f"mejor versión medida {day} (antes en {swap['slot']})",
            }
            changed.append(key)
    return changed
