"""Orden de Lista 2: por grupos en el mismo orden de Lista 1, A-Z dentro de cada grupo
(pedido del usuario, 2026-12-27; reemplaza el bloque único A-Z del 2026-11-09). Los grupos
fuera de la lista de Lista 1 (Relajación, países del bloque TvVoo) van al final en su orden
relativo. El bloque de nuevas ya no publica religiosos, latinos de EE. UU. ni infantiles."""
import re
import unicodedata
import unittest
from pathlib import Path

import update_m3u

ROOT = Path(__file__).resolve().parents[1]
BLOCK_PATH = ROOT / "data/lista2-nuevas.m3u"
GROUP_ORDER = list(update_m3u.LISTA2_GROUP_ORDER)

REMOVED_NAMES = {
    # Religiosos
    "CRISTOVISION", "ENLACE", "EWTN", "TELEAMIGA",
    # Infantiles
    "Discovery Kids HD", "Discoverykids", "Nick HD", "NICKJR", "CINE INFANTIL",
    # Latinos de EE. UU.
    "UNIVISION", "UNIVISION (PRINCIPAL)", "Univision HD", "UNIMAS",
    "telemundo", "TELEMUNDO", "Telemundo HD",
    # NTN 24 y el grupo Internacional (pedido del usuario, 2026-12-27)
    "NTN 24", "Canal Claro HD", "CANAL DE LAS ESTRELLAS", "CANALESTRELLAS", "CARACOL",
    "CARACOL (PRINCIPAL)", "ESTRELLAS (PRINCIPAL)", "HOLA TV HD", "HOLA! TV HD", "IVC",
    "NUESTRATELE", "SUN CHANNEL", "TELEISLAS", "Unicanal HD", "TVAGRO",
}


def fold(text):
    text = unicodedata.normalize("NFD", str(text or ""))
    return "".join(char for char in text if not unicodedata.combining(char)).casefold().lstrip("@#*-_. ")


def rank(group):
    return GROUP_ORDER.index(group) if group in GROUP_ORDER else len(GROUP_ORDER)


def entries_from_lines(lines):
    entries = []
    for line in lines:
        if line.startswith("#EXTINF"):
            group_match = re.search(r'\bgroup-title="([^"]*)"', line)
            entries.append({
                "group": group_match.group(1) if group_match else "",
                "name": line.rsplit(",", 1)[-1].strip(),
            })
    return entries


def block_entries():
    return entries_from_lines(BLOCK_PATH.read_text(encoding="utf-8-sig").splitlines())


class Lista2OrderTest(unittest.TestCase):
    def test_block_has_no_removed_categories(self):
        names = {entry["name"] for entry in block_entries()}
        self.assertTrue(REMOVED_NAMES.isdisjoint(names), REMOVED_NAMES & names)

    def test_block_follows_lista1_group_order(self):
        entries = block_entries()
        # El bloque puede quedar vacío (solo #EXTM3U) si la app manda a la papelera
        # su última señal; en ese caso no hay orden que comprobar.
        if not entries:
            return
        self.assertNotIn("Nuevas", {entry["group"] for entry in entries})
        ranks = [rank(entry["group"]) for entry in entries]
        self.assertEqual(ranks, sorted(ranks))
        for group in GROUP_ORDER:
            names = [fold(entry["name"]) for entry in entries if entry["group"] == group]
            self.assertEqual(names, sorted(names), group)

    def test_published_merge_interleaves_stingray_by_group(self):
        base = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="s1" group-title="Relajación",ZenLIFE by Stingray',
            "http://example.invalid/zen.m3u8",
            '#EXTINF:-1 tvg-id="s2" group-title="Música",Pluto TV Shows por Stingray',
            "http://example.invalid/pluto.m3u8",
            '#EXTINF:-1 tvg-id="s3" group-title="Música",Movie Music by Stingray',
            "http://example.invalid/movie.m3u8",
            '#EXTINF:-1 tvg-id="s4" group-title="Reino Unido",Aunque Sea Reino Unido',
            "http://example.invalid/uk.m3u8",
        ]
        merged = entries_from_lines(update_m3u.with_lista2_new_block(base))
        ranks = [rank(entry["group"]) for entry in merged]
        self.assertEqual(ranks, sorted(ranks))
        musica = [fold(entry["name"]) for entry in merged if entry["group"] == "Música"]
        self.assertEqual(musica, sorted(musica))
        # Los grupos no conocidos quedan al final, en su orden relativo (ZenLIFE, luego el sintético).
        self.assertEqual([entry["name"] for entry in merged[-2:]],
                         ["ZenLIFE by Stingray", "Aunque Sea Reino Unido"])


if __name__ == "__main__":
    unittest.main()
