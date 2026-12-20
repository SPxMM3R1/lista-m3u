"""Guía de TVN3 desde la parrilla que muestra en pantalla de madrugada (2026-12-20).

Pedido del usuario: «Para tvn haz lo que te pedí de OCR a las 3:00 am, pero asegúrate que sea a
esa hora». TVN3 solo tiene Zapping `nowplaying` (~2–5 h) y Claro Chile llega vacío a GitHub.
`tvn3-parrilla.yml` graba la señal alrededor de las 03:00 de Chile y corre tesseract en cada
cuadro; este script junta las líneas «HH:MM Programa» de todos los cuadros y, si la parrilla
es coherente, escribe `epg/manual/1437.xml` (las correcciones manuales reemplazan solo su
tramo; Zapping sigue cubriendo lo demás).

Uso:
    python scripts/tvn3_parrilla_ocr.py <carpeta con .txt de OCR> <AAAA-MM-DD Chile> [salida]

Sale con 0 si escribió la guía y con 3 si la parrilla no pasó los controles (no toca nada).
Nunca inventa: sin al menos MIN_PROGRAMMES horas seguidas y crecientes, no publica.
"""

from __future__ import annotations

import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

CHILE = ZoneInfo("America/Santiago")
CHANNEL_ID = "1437"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "epg" / "manual" / "1437.xml"
MIN_PROGRAMMES = 8
MIN_SPAN = timedelta(hours=10)
MAX_PROGRAMME = timedelta(hours=4)
# Una línea de parrilla: hora (07:00, 7:00, 07.00, 07 00) y el nombre del programa.
LINE = re.compile(r"(?<!\d)([01]?\d|2[0-3])\s?[:.;,]\s?([0-5]\d)(?!\d)\s*(?:hrs?\.?|h\b)?\s*[-–|:·.]*\s*(.+)")
TITLE_CHARS = re.compile(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü0-9¿?¡!'’&,.\- ]+")


def clean_title(raw: str) -> str:
    """Limpia la basura típica del OCR alrededor del título; vacío si no parece título."""
    text = unicodedata.normalize("NFC", raw).strip()
    text = re.sub(r"\s{2,}.*$", "", text)  # otra columna pegada a la derecha
    parts = TITLE_CHARS.findall(text)
    text = parts[0].strip(" -.,'’") if parts else ""
    letters = sum(char.isalpha() for char in text)
    if letters < 3 or letters < len(text.replace(" ", "")) * 0.6:
        return ""
    return text.upper() if text.isupper() else text


def read_lines_from_text(text: str) -> list[tuple[int, str]]:
    """(minuto del día, título) de cada línea con hora de un cuadro."""
    found: list[tuple[int, str]] = []
    for line in text.splitlines():
        match = LINE.search(line)
        if not match:
            continue
        title = clean_title(match.group(3))
        if title:
            found.append((int(match.group(1)) * 60 + int(match.group(2)), title))
    return found


def read_lines(folder: Path) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for path in sorted(folder.glob("*.txt")):
        found += read_lines_from_text(path.read_text(encoding="utf-8", errors="replace"))
    return found


def grid_from_lines(found: list[tuple[int, str]], min_votes: int = 2) -> list[tuple[int, str]]:
    """Una entrada por hora: el título más repetido entre cuadros (la parrilla queda varios
    segundos en pantalla, así que una lectura buena aparece en varios cuadros)."""
    by_minute: dict[int, Counter] = defaultdict(Counter)
    for minute, title in found:
        by_minute[minute][title.casefold()] += 1
    originals: dict[str, str] = {}
    for _, title in found:
        originals.setdefault(title.casefold(), title)
    grid = []
    for minute, votes in sorted(by_minute.items()):
        best, count = votes.most_common(1)[0]
        if count >= min_votes:
            grid.append((minute, originals[best]))
    return grid


def schedule(grid: list[tuple[int, str]], day: date) -> list[tuple[datetime, datetime, str]]:
    """Ordena la parrilla del día de Chile: empieza en la primera hora ≥ 05:00 y lo que viene
    después de medianoche pasa al día siguiente. Cada programa termina donde empieza el otro."""
    if not grid:
        return []
    morning = [entry for entry in grid if entry[0] >= 5 * 60]
    night = [entry for entry in grid if entry[0] < 5 * 60]
    ordered = [(day, minute, title) for minute, title in morning]
    ordered += [(day + timedelta(days=1), minute, title) for minute, title in night]
    starts = [
        (datetime(d.year, d.month, d.day, minute // 60, minute % 60, tzinfo=CHILE), title)
        for d, minute, title in ordered
    ]
    result = []
    for (start, title), (stop, _) in zip(starts, starts[1:]):
        if stop <= start or stop - start > MAX_PROGRAMME:
            continue
        result.append((start.astimezone(timezone.utc), stop.astimezone(timezone.utc), title))
    return result


def check(programmes: list[tuple[datetime, datetime, str]]) -> str | None:
    """Motivo para no publicar, o None si la parrilla es coherente."""
    if len(programmes) < MIN_PROGRAMMES:
        return f"solo {len(programmes)} programas legibles (mínimo {MIN_PROGRAMMES})"
    span = programmes[-1][1] - programmes[0][0]
    if span < MIN_SPAN:
        return f"la parrilla cubre {span} (mínimo {MIN_SPAN})"
    covered = sum(((stop - start) for start, stop, _ in programmes), timedelta())
    if covered < span * 0.8:
        return f"huecos: cubre {covered} de {span}"
    return None


def xmltv(programmes: list[tuple[datetime, datetime, str]], day: date) -> bytes:
    root = ET.Element("tv")
    root.append(ET.Comment(
        f" {day}: parrilla de TVN3 leída por OCR de la señal (tvn3-parrilla.yml). "))
    for start, stop, title in programmes:
        programme = ET.SubElement(root, "programme", {
            "start": start.strftime("%Y%m%d%H%M%S +0000"),
            "stop": stop.strftime("%Y%m%d%H%M%S +0000"),
            "channel": CHANNEL_ID,
        })
        ET.SubElement(programme, "title", {"lang": "es"}).text = title
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(__doc__, file=sys.stderr)
        return 2
    folder, day = Path(argv[1]), date.fromisoformat(argv[2])
    output = Path(argv[3]) if len(argv) == 4 else DEFAULT_OUTPUT
    found = read_lines(folder)
    grid = grid_from_lines(found)
    programmes = schedule(grid, day)
    print(f"Líneas con hora: {len(found)}; horas con lectura repetida: {len(grid)}")
    for start, stop, title in programmes:
        print(f"  {start.astimezone(CHILE):%d %H:%M}–{stop.astimezone(CHILE):%H:%M}  {title}")
    problem = check(programmes)
    if problem:
        print(f"No se publica: {problem}")
        return 3
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(xmltv(programmes, day))
    print(f"Escrita {output} con {len(programmes)} programas")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
