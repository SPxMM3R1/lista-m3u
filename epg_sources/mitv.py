"""mi.tv: guía pública por canal (2026-12-20, Atrescine; 2026-12-30, Space).

La página ``mi.tv/<país>/canales/<canal>`` arma la parrilla con
``/<país>/async/channel/<canal>/<AAAA-MM-DD>/<desfase en minutos>``. Con desfase 0 las horas
vienen en UTC. Cada día de mi.tv va de ~05:00 a ~05:00 UTC (02:00 de Argentina), así que las
horas dan la vuelta a medianoche: cuando una hora es menor que la anterior, pasa al día
siguiente. La página solo trae el inicio; el fin es el inicio del programa siguiente. Los
programas salen con canal ``mitv:<país>/<canal>``.

Space (2026-12-30) usa además el título original de las películas: mi.tv lo trae en el
primer ``<span class="sub-title">`` (p. ej. «Total Recall» para «El vengador del futuro»)
y las películas llevan el icono ``class="peli"`` en el ``<h2>``. Los subtítulos de episodio
(«Episodio 45») no se usan. Solo se aplica a las claves de ``MITV_ORIGINAL_TITLE_KEYS``.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

from update_m3u import (
    BROWSER_USER_AGENT,
    MITV_CHANNELS,
    MITV_ID_PREFIX,
    MITV_ORIGINAL_TITLE_KEYS,
    Channel,
    fetch_bytes,
    xmltv_format_chile,
)

__all__ = [
    "fetch_mitv_epg",
    "mitv_programmes",
]

MITV_URL = "https://mi.tv/{country}/async/channel/{slug}/{day:%Y-%m-%d}/0"
MITV_DAYS = 4
# Un programa no dura más que esto: si el siguiente no llega, el último del tramo se descarta.
MITV_MAX_PROGRAMME = timedelta(hours=6)
# Las fichas de mi.tv pueden traer horas de 24 h («14:46») o de 12 h («5:28am»).
_ITEM = re.compile(
    r'<span class="time">\s*(\d{1,2}):(\d\d)\s*(am|pm|AM|PM)?\s*</span>\s*<h2>(.*?)</h2>'
    r'(.*?)(?=<li\b|\Z)', re.S)
_SYNOPSIS = re.compile(r'<p class="synopsis">(.*?)</p>', re.S)
_SUBTITLE = re.compile(r'<span class="sub-title">(.*?)</span>', re.S)
_MOVIE_MARK = 'class="peli"'


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def mitv_programmes(
    page: str, day: date, *, prefer_original: bool = False
) -> list[tuple[datetime, str, str]]:
    """Inicios de una página de mi.tv pedida con desfase 0: (inicio UTC, título, sinopsis).

    Acepta horas de 24 h y de 12 h (``5:28am``), como la ficha ``co/golden-premier-hd``.
    Con ``prefer_original`` se usa el título original de las películas (primer subtítulo);
    las series conservan el nombre del programa y no toman «Episodio NN» como título.
    """
    result: list[tuple[datetime, str, str]] = []
    current = day
    previous: datetime | None = None
    for hour_text, minute_text, meridiem, raw_title, rest in _ITEM.findall(page):
        title = _clean(raw_title)
        if not title:
            continue
        if prefer_original and _MOVIE_MARK in raw_title:
            subtitles = [_clean(item) for item in _SUBTITLE.findall(rest)]
            if len(subtitles) >= 2 and subtitles[0]:
                title = subtitles[0]
        hour = int(hour_text)
        if meridiem:
            hour = hour % 12 + (12 if meridiem.lower() == "pm" else 0)
        start = datetime(current.year, current.month, current.day, hour, int(minute_text),
                         tzinfo=timezone.utc)
        if previous is not None and start < previous:
            current += timedelta(days=1)  # cruza la medianoche UTC
            start += timedelta(days=1)
        previous = start
        synopsis_match = _SYNOPSIS.search(rest)
        synopsis = _clean(synopsis_match.group(1)) if synopsis_match else ""
        if len(synopsis) < 25 or synopsis.casefold() == title.casefold():
            synopsis = ""
        result.append((start, title, synopsis))
    return result


def fetch_mitv_epg(
    channels: list[Channel], now: datetime
) -> tuple[bytes | None, dict[str, str]]:
    keys = sorted({MITV_CHANNELS[channel.tvg_id] for channel in channels
                   if channel.tvg_id in MITV_CHANNELS})
    if not keys:
        return None, {}
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "text/html,*/*;q=0.8",
        "X-Requested-With": "XMLHttpRequest",
    }
    root = ET.Element("tv", {
        "generator-info-name": "lista-m3u mi.tv importer",
        "source-info-name": "mi.tv",
    })
    errors: dict[str, str] = {}
    first_day = (now.astimezone(timezone.utc) - timedelta(hours=12)).date()
    for key in keys:
        country, _, slug = key.partition("/")
        starts: dict[datetime, tuple[str, str]] = {}
        for offset in range(MITV_DAYS):
            day = first_day + timedelta(days=offset)
            try:
                status, body, _ = fetch_bytes(
                    MITV_URL.format(country=country, slug=slug, day=day),
                    {**headers, "Referer": f"https://mi.tv/{country}/canales/{slug}"},
                    timeout=45, limit=2_000_000)
                if status != 200:
                    raise ValueError(f"HTTP {status}")
                items = mitv_programmes(
                    body.decode("utf-8", errors="replace"),
                    day,
                    prefer_original=key in MITV_ORIGINAL_TITLE_KEYS,
                )
                if not items:
                    raise ValueError("página sin programas")
            except Exception as error:  # un día caído no borra los demás
                errors[f"{key}:{day}"] = f"{type(error).__name__}: {error}"
                continue
            for start, title, synopsis in items:
                starts.setdefault(start, (title, synopsis))
        ordered = sorted(starts)
        for start, stop in zip(ordered, ordered[1:]):
            if stop - start > MITV_MAX_PROGRAMME:
                continue  # falta el día siguiente: no se inventa el fin
            title, synopsis = starts[start]
            programme = ET.SubElement(root, "programme", {
                "start": xmltv_format_chile(start),
                "stop": xmltv_format_chile(stop),
                "channel": MITV_ID_PREFIX + key,
            })
            ET.SubElement(programme, "title", {"lang": "es"}).text = title
            if synopsis:
                ET.SubElement(programme, "desc", {"lang": "es"}).text = synopsis
        if len(ordered) < 2:
            errors.setdefault(key, "mi.tv sin programas")
    if not len(root):
        return None, errors
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), errors
