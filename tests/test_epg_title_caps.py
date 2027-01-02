import unittest
import xml.etree.ElementTree as ET

import update_m3u

CINE_CHANNEL = "PublicDirect.ef0023b214fe77f7918ee36f"  # TNT (Cine)


class EpgTitleCapsTest(unittest.TestCase):
    """2026-12-30, pedido del usuario: «Haz que la guía siempre se escriba así Xxx Xxx Xxx»;
    siglas como CSI, ADN, FBI o A3D van en mayúscula total."""

    def test_short_codes_keep_uppercase(self) -> None:
        self.assertEqual("Antena A3D", update_m3u.normalize_epg_title("ANTENA A3D"))
        self.assertEqual("Fútbol 4K En Vivo", update_m3u.normalize_epg_title("FÚTBOL 4K EN VIVO"))
        self.assertEqual("Fútbol 4K En Vivo", update_m3u.normalize_epg_title("Fútbol 4K EN VIVO"))
        self.assertEqual("A3D En Acción", update_m3u.normalize_epg_title("A3d en acción"))
        self.assertEqual("A3CINE: La Película", update_m3u.normalize_epg_title("A3CINE: LA PELÍCULA"))

    def test_sports_acronyms_keep_uppercase(self) -> None:
        self.assertEqual("NFL: Partido Del Día", update_m3u.normalize_epg_title("NFL: PARTIDO DEL DÍA"))
        self.assertEqual("Previa ESPN", update_m3u.normalize_epg_title("Previa Espn"))
        self.assertEqual("La NBA Y La NFL", update_m3u.normalize_epg_title("la nba y la nfl"))

    def test_known_acronyms_uppercase_in_mixed_titles(self) -> None:
        cases = {
            "Csi: Miami": "CSI: Miami",
            "csi": "CSI",
            "Ncis: Los Ángeles": "NCIS: Los Ángeles",
            "Fbi: Most Wanted": "FBI: Most Wanted",
            "Adn Mecánico": "ADN Mecánico",
            "El adn de Jesús": "El ADN De Jesús",
            "El arn del virus": "El ARN Del Virus",
            "La Onu y la Otan": "La ONU Y La OTAN",
            "Documenta Rtve": "Documenta RTVE",
            "Cgtn Noticias": "CGTN Noticias",
            "Ovni: el regreso": "OVNI: El Regreso",
            "El sida y la investigación": "El SIDA Y La Investigación",
            "Fútbol americano de la NCAAF": "Fútbol Americano De La NCAAF",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(expected, update_m3u.normalize_epg_title(source))

    def test_all_words_are_title_case(self) -> None:
        cases = {
            "La ley y el orden": "La Ley Y El Orden",
            "Ella usa el auto": "Ella Usa El Auto",
            "Partido 20:30 en vivo": "Partido 20:30 En Vivo",
            "El vengador del futuro": "El Vengador Del Futuro",
            "Alajuelense vs. Cartaginés": "Alajuelense Vs. Cartaginés",
            "Aston Villa v Liverpool": "Aston Villa V Liverpool",
            "ABC of... Skateboarding": "ABC Of... Skateboarding",
            "El señor de los anillos: las dos torres": "El Señor De Los Anillos: Las Dos Torres",
            "Betty la fea": "Betty La Fea",
            "¿Llamó el asesino?": "¿Llamó El Asesino?",
            "Semi-final de la Copa": "Semi-Final De La Copa",
            "La Natividad-La Dolfina vs. La Hache, Final":
                "La Natividad-La Dolfina Vs. La Hache, Final",
            "Miami America NOW": "Miami America Now",
            "I AM LEGEND": "I Am Legend",
            "THE LAST OF US": "The Last Of Us",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(expected, update_m3u.normalize_epg_title(source))

    def test_letter_after_colon_is_uppercase(self) -> None:
        self.assertEqual("Noticias: La Final", update_m3u.normalize_epg_title("Noticias: la final"))
        self.assertEqual("Noticias: Edición Central", update_m3u.normalize_epg_title("NOTICIAS: EDICIÓN CENTRAL"))

    def test_brands_and_names_keep_internal_caps(self) -> None:
        cases = {
            "TyC Sports": "TyC Sports",
            "MotoGP: lo mejor": "MotoGP: Lo Mejor",
            "Adele - iTunes Festival: Live in London": "Adele - iTunes Festival: Live In London",
            "McCartney: live": "McCartney: Live",
            "PlayStation y YouTube": "PlayStation Y YouTube",
            "iPhone y iPad": "iPhone Y iPad",
            "IPHONE Y ITUNES": "iPhone Y iTunes",
            "iphone y ipad": "iPhone Y iPad",
            "O'Connor y compañía": "O'Connor Y Compañía",
            "Don't stop": "Don't Stop",
            "2Cellos - Live in London 2011": "2Cellos - Live In London 2011",
            "AC/DC: live": "AC/DC: Live",
            "SportsCenter: lo mejor": "Sportscenter: Lo Mejor",
            "The Beatles: let it be": "The Beatles: Let It Be",
            "O'CONNOR Y COMPAÑÍA": "O'Connor Y Compañía",
            "DON'T STOP": "Don't Stop",
            "10.000 A.C.": "10.000 A.C.",
            "EE. UU. y Chile": "EE. UU. Y Chile",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(expected, update_m3u.normalize_epg_title(source))

    def test_sportscenter_siempre_es_sportscenter(self) -> None:
        cases = {
            "SportsCenter: lo mejor": "Sportscenter: Lo Mejor",
            "SPORTSCENTER": "Sportscenter",
            "sportscenter": "Sportscenter",
            "ESPN SportsCenter": "ESPN Sportscenter",
            "SportsCenter Anuario Not Top Ten": "Sportscenter Anuario Not Top Ten",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(expected, update_m3u.normalize_epg_title(source))

    def test_sportscenter_en_subtitulos_y_sinopsis(self) -> None:
        data = (
            "<?xml version='1.0' encoding='utf-8'?>"
            "<tv><programme channel='ESPNChile.cl'><title>SportsCenter</title>"
            "<sub-title>SPORTSCENTER: lo mejor</sub-title>"
            "<desc>SportsCenter es un noticiero; sportscenter muestra jugadas.</desc>"
            "</programme></tv>"
        ).encode("utf-8")
        root = ET.fromstring(update_m3u.normalize_styled_caps_in_epg(data))
        programme = root.find("programme")
        self.assertEqual("Sportscenter", programme.findtext("title"))
        self.assertEqual("Sportscenter: Lo Mejor", programme.findtext("sub-title"))
        self.assertEqual(
            "Sportscenter es un noticiero; Sportscenter muestra jugadas.",
            programme.findtext("desc"),
        )

    def test_numbers_codes_and_roman_numerals(self) -> None:
        cases = {
            "Partido 20:30 en vivo": "Partido 20:30 En Vivo",
            "F1: previa": "F1: Previa",
            "Moto2 y Moto3": "Moto2 Y Moto3",
            "3x3": "3x3",
            "5min. de fama": "5min. De Fama",
            "70th aniversario": "70th Aniversario",
            "50% de descuento": "50% De Descuento",
            "Rocky ii": "Rocky II",
            "Rocky iii: el regreso": "Rocky III: El Regreso",
            "Parque Jurásico III": "Parque Jurásico III",
            "US OPEN de tenis": "US Open De Tenis",
            "2024 USA Dodgeball All-Star Showcase": "2024 USA Dodgeball All-Star Showcase",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(expected, update_m3u.normalize_epg_title(source))

    def test_category_prefixes_are_removed(self) -> None:
        # 2026-10-31, pedido del usuario: el partido «directamente», sin la liga delante.
        cases = {
            "Fútbol Chileno Primera División : Coquimbo Unido vs. CD Unión La Calera":
                "Coquimbo Unido Vs. CD Unión La Calera",
            "Baloncesto NBA : Portland Trail Blazers vs. Los Angeles Lakers":
                "Portland Trail Blazers Vs. Los Angeles Lakers",
            "Fútbol: Previa : Liga de Primera 2026": "Previa: Liga De Primera 2026",
            "Live: WTA Tokyo Final": "WTA Tokyo Final",
            "Live PL: Liverpool v Arsenal": "Liverpool V Arsenal",
            "Live NBA: Thunder @ Cavaliers": "Thunder @ Cavaliers",
            "SNF: Aston Villa v Fulham Hlts": "Aston Villa V Fulham Hlts",
            "Replay : Históricos clásicos universitarios": "Replay: Históricos Clásicos Universitarios",
        }
        for source, expected in cases.items():
            self.assertEqual(expected, update_m3u.normalize_epg_title(source), source)

    def test_names_that_belong_to_the_title_stay(self) -> None:
        cases = {
            "Live": "Live",
            "UFC 333: Volkanovski vs Evloev": "UFC 333: Volkanovski Vs Evloev",
            "Duelo de parrillas: Flay vs. Symon": "Duelo De Parrillas: Flay Vs. Symon",
            "Maze Runner: La cura mortal": "Maze Runner: La Cura Mortal",
            "Fútbol Chileno Primera División": "Fútbol Chileno Primera División",
            "CSI: Miami": "CSI: Miami",
        }
        for source, expected in cases.items():
            self.assertEqual(expected, update_m3u.normalize_epg_title(source), source)

    def test_normalization_is_idempotent(self) -> None:
        samples = (
            "La ley y el orden",
            "Noticias: la final",
            "Adn Mecánico",
            "Fútbol 4K EN VIVO",
            "Rocky iii: el regreso",
            "Adele - iTunes Festival: Live in London",
            "Maze Runner: La cura mortal",
            "TyC Sports",
            "F1: previa",
            "O'Connor y compañía",
            "P.P",
            "10.000 A.C.",
            "DON'T STOP",
            "The Last of Us",
            "IPHONE Y ITUNES",
        )
        for sample in samples:
            once = update_m3u.normalize_epg_title(sample)
            with self.subTest(sample=sample):
                self.assertEqual(once, update_m3u.normalize_epg_title(once))


class EpgRootNormalizationTest(unittest.TestCase):
    def test_assembly_normalization_applies_title_case_to_titles_and_subtitles(self) -> None:
        root = ET.fromstring(
            "<tv>"
            "<programme channel='x'><title>la ley y el orden</title>"
            "<sub-title>temporada 1: capítulo 2</sub-title></programme>"
            "<programme channel='x'><title>Adn Mecánico</title></programme>"
            "</tv>"
        )
        changed = update_m3u.normalize_caps_in_epg_root(root)
        self.assertEqual(3, changed)
        self.assertEqual(
            ["La Ley Y El Orden", "ADN Mecánico"],
            [programme.findtext("title") for programme in root.findall("programme")],
        )
        self.assertEqual(
            ["Temporada 1: Capítulo 2", None],
            [programme.findtext("sub-title") for programme in root.findall("programme")],
        )
        self.assertEqual(0, update_m3u.normalize_caps_in_epg_root(root))

    def test_fragment_assembly_normalizer_rewrites_old_mixed_titles(self) -> None:
        data = (
            "<?xml version='1.0' encoding='utf-8'?>"
            f"<tv><programme channel='{CINE_CHANNEL}'><title>el vengador del futuro</title></programme>"
            f"<programme channel='{CINE_CHANNEL}'><title>Adn Mecánico</title></programme></tv>"
        ).encode("utf-8")
        output = update_m3u.normalize_styled_caps_in_epg(data)
        root = ET.fromstring(output)
        self.assertEqual(
            ["El Vengador Del Futuro", "ADN Mecánico"],
            [programme.findtext("title") for programme in root.findall("programme")],
        )


class StyledCapsChannelsTest(unittest.TestCase):
    def test_nhk_and_al_jazeera_words_in_caps_become_readable(self) -> None:
        # 2026-11-22, pedido del usuario: «mayúsculas en la epg, como NEWS».
        cases = {
            "RICE in JAPAN": "Rice In Japan",
            "NEWSHOUR: The World Now": "Newshour: The World Now",
            "NHK WORLD Selection": "NHK World Selection",
            "JAPAN DELISH 5min.": "Japan Delish 5min.",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(expected, update_m3u.normalize_styled_caps(update_m3u.normalize_epg_title(raw)))

    def test_only_those_channels_are_listed(self) -> None:
        # En otros canales PSG, UCL o LASK son siglas reales.
        self.assertEqual({"NHKWorldJapan.jp", "AlJazeera.qa"}, set(update_m3u.EPG_STYLED_CAPS_CHANNELS))


class CapsWordsEverywhereTest(unittest.TestCase):
    """2026-11-22: «haz que no vuelva a pasar» — vale para todos los canales."""

    vocabulary = {"rice", "japan", "grand", "sumo", "love", "island", "news", "friends", "hokkaido"}

    def test_words_written_normally_elsewhere_are_fixed(self) -> None:
        cases = {
            "RICE in JAPAN": "Rice in Japan",
            "LOVE ISLAND S4 Ep22": "Love Island S4 Ep22",
            "NEWS Live": "News Live",
            "HOKKAIDO Part 3": "Hokkaido Part 3",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(expected, update_m3u.normalize_caps_words(raw, self.vocabulary))

    def test_acronyms_and_numerals_are_kept(self) -> None:
        for title in ("Bodo/Glimt v LASK", "FC Twente vs. Ajax - KNVB", "Lo Mejor de DSPORTS Fight",
                      "Sterling and Lolo Wood CLXIV", "NWSL Final: Washington v Kansas", "El ADN de Jesús"):
            with self.subTest(title=title):
                self.assertEqual(title, update_m3u.normalize_caps_words(title, self.vocabulary | {"nwsl", "lask"}))

    def test_published_guide_has_no_styled_caps_left(self) -> None:
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "epg.xml"
        if not path.is_file():
            self.skipTest("sin epg.xml")
        root = ET.parse(path).getroot()
        self.assertEqual(0, update_m3u.normalize_caps_in_epg_root(root),
                         "epg.xml trae palabras en mayúsculas de estilo: revisar normalize_caps_in_epg_root")


if __name__ == "__main__":
    unittest.main()
