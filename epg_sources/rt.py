"""RT en Español: parrilla oficial de la página «En vivo» (2026-12-26).

``/schedulejson/<DD-MM-AAAA>`` entrega el día en UTC (``time`` en milisegundos) con el inicio y el
nombre de cada programa; el fin es el inicio del siguiente. RT publica hoy y mañana. El sitio
corta conexiones a ratos, por eso cada día se pide en sus dos dominios.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from update_m3u import (
    BROWSER_USER_AGENT,
    Channel,
    RT_SPANISH_CHANNEL_ID,
    fetch_bytes,
    xmltv_format,
)

__all__ = ["fetch_rt_spanish_epg", "rt_schedule_starts"]

RT_SCHEDULE_URLS = (
    "https://esrt.site/schedulejson/{day:%d-%m-%Y}",
    "https://actualidad.rt.com/schedulejson/{day:%d-%m-%Y}",
)
RT_DAYS = 4
# Un hueco mayor es un día que falta, no un programa.
RT_MAX_PROGRAMME = timedelta(hours=4)


def rt_schedule_starts(payload: object) -> dict[datetime, tuple[str, str]]:
    """Inicios de un día: hora UTC → (título, descripción)."""
    if not isinstance(payload, list):
        raise ValueError("RT no publicó una lista de programas")
    starts: dict[datetime, tuple[str, str]] = {}
    for item in payload:
        if not isinstance(item, dict) or not isinstance(item.get("time"), (int, float)):
            continue
        title = re.sub(r"\s+", " ", str(item.get("name") or "")).strip()
        if title:
            start = datetime.fromtimestamp(item["time"] / 1000, timezone.utc)
            description = re.sub(r"\s+", " ", str(item.get("description") or "")).strip()
            starts[start] = (title, description)
    return starts


def fetch_rt_spanish_epg(
    channels: list[Channel], now: datetime
) -> tuple[bytes | None, str | None]:
    if not any(channel.tvg_id == RT_SPANISH_CHANNEL_ID for channel in channels):
        return None, None
    headers = {"User-Agent": BROWSER_USER_AGENT, "Accept": "application/json,*/*;q=0.8"}
    today = now.astimezone(timezone.utc).date()
    starts: dict[datetime, tuple[str, str]] = {}
    errors: list[str] = []
    for offset in range(RT_DAYS):
        day = today + timedelta(days=offset)
        day_error = ""
        for template in RT_SCHEDULE_URLS:
            try:
                status, body, _ = fetch_bytes(
                    template.format(day=day), headers, timeout=20, limit=1_000_000)
                if status != 200:
                    raise ValueError(f"HTTP {status}")
                starts.update(rt_schedule_starts(json.loads(body.decode("utf-8"))))
                day_error = ""
                break
            except Exception as error:  # noqa: BLE001 - una fuente caída no frena la guía
                day_error = f"{day}: {error}"
        if day_error:
            errors.append(day_error)
            break  # los días siguientes todavía no están publicados
    root = ET.Element("tv", {
        "generator-info-name": "lista-m3u RT importer",
        "source-info-name": "https://actualidad.rt.com/en_vivo",
    })
    ordered = sorted(starts)
    for start, stop in zip(ordered, ordered[1:]):
        if stop - start > RT_MAX_PROGRAMME:
            continue
        title, description = starts[start]
        programme = ET.SubElement(root, "programme", {
            "start": xmltv_format(start),
            "stop": xmltv_format(stop),
            "channel": RT_SPANISH_CHANNEL_ID,
        })
        ET.SubElement(programme, "title", {"lang": "es"}).text = title
        if description:
            ET.SubElement(programme, "desc", {"lang": "es"}).text = description
    if len(root) < 5 or ordered[-1] <= now:
        return None, "ValueError: RT publicó una parrilla demasiado corta " + "; ".join(errors)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), None
