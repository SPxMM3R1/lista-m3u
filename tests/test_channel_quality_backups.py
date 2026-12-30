import json
import unittest
from pathlib import Path

import update_m3u as runner


ROOT = Path(__file__).resolve().parents[1]
CANAL13_DIRECT_BACKUPS = [
    # 11c6a7ff…, 12d30345…, 2be18242… y 711575de… pasaron a backups.json el 2026-10-25
    # (audio dudoso 0,48; respaldo por decisión del usuario).
    # 79f8514f… (Canal 13 HD, 135 de Lista 2) pasó a backups.json el 2026-10-25 por pedido
    # del usuario; ya no es canal independiente.
    # PublicDirect.8baa0cba… (Canal 13 HD 190.108.91.206) pasó a backups.json el 2026-10-25:
    # segunda búsqueda de clones, misma señal por audio (0.988).
]
class ExplicitDirectBackupLinksTest(unittest.TestCase):
    MOVED_TO_LISTA1_20261206 = {"PublicDirect.5c8f98d3876cb07b0c0884f6"}
    EXPECTED = {
        "0107": CANAL13_DIRECT_BACKUPS,
        # A&E (PublicDirect.d9973a3b… y su ex respaldo 19fbfbd8…) salió el 2026-10-29: el usuario
        # pidió «elimina todos los a&e».
        "PublicDirect.8918c13cf06dc2f7416879f2": [
            "AMC.co@Direct181",
            "PublicDirect.5c8f98d3876cb07b0c0884f6",
        ],
        "PublicDirect.e6a2bc5a013c1c5b9656d441": [
            "PublicDirect.21d595905b477139407f7250",
        ],
        # AXN 842 (PublicDirect.1162bcbc…) salió de esta lista el 2026-10-25: el usuario lo pasó a
        # backups.json como respaldo del AXN de Lista 1. Su antiguo respaldo (AXN 210) sigue activo.
        "PublicDirect.9840c70e010eb35fb900c6b4": [
            "Cinecanal.co@Direct181",
        ],
    }

    def test_former_direct_backups_are_independent_list_2_channels(self):
        # 2026-10-22, pedido del usuario: «Pasa todos los respaldos directos a la lista 2. Deja
        # solo los respaldos que sean de TvVoo» / «pásalos como canales independientes».
        # 2026-12-11, pedido del usuario («los clones sean backups, no eliminarlos»): excepción
        # acotada — los pares espejo confirmados ESPN 4HD/6HD/7HD (contracts/
        # clones-a-respaldo-esphd-20261211.json) sí llevan backupm3u; ningún otro activo puede.
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = {row["tvgId"]: row for row in layout["channels"] if row.get("tvgId")}
        active = [row for row in layout["channels"] if row.get("state") == "active"]
        # 2026-12-13 (pedido del usuario «Los 83 pasalos a clones»): los espejos ESPN 4HD/6HD/7HD
        # confirmados por audio contra Lista 1 pasaron a backups.json; ya no queda ningún par.
        self.assertEqual(
            {},
            {row["tvgId"]: row["backupm3u"] for row in active if row.get("backupm3u")},
        )
        self.assertFalse([row["tvgId"] for row in active if row.get("preferredM3u")])
        main_ids = {channel.tvg_id for channel in runner.parse_channels(
            (ROOT / "m3u.m3u").read_text(encoding="utf-8").splitlines())}
        external_ids = {channel.tvg_id for channel in runner.parse_channels(
            (ROOT / "m3u-externa.m3u").read_text(encoding="utf-8").splitlines())}
        # Una fila «deleted» es una baja del usuario desde la app (2026-10-30: FX, AMC…): se omite.
        for primary_id, former in self.EXPECTED.items():
            with self.subTest(primary=primary_id):
                if rows[primary_id]["state"] == "deleted":
                    continue
                self.assertEqual("active", rows[primary_id]["state"])
                for backup_id in former:
                    backup = rows[backup_id]
                    if backup["state"] == "deleted":
                        continue
                    self.assertEqual("active", backup["state"])
                    if backup_id in self.MOVED_TO_LISTA1_20261206:
                        # 2026-12-06: pasó a Lista 1 tras su canal (pedido del usuario «Los que
                        # dice ixp también»); sigue siendo canal independiente, no respaldo.
                        self.assertEqual("1.m3u", backup["sourceList"])
                        continue
                    self.assertEqual("2.m3u", backup["sourceList"])
                    self.assertIn(backup_id, external_ids)
                    self.assertNotIn(backup_id, main_ids)


class EspnChilePlacementTest(unittest.TestCase):
    TARGET_ID = "ESPN.co@Direct181"

    def test_espn_opens_sports_at_21(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = [row for row in layout["channels"] if row.get("state") == "active"]
        target = next(row for row in rows if row.get("tvgId") == self.TARGET_ID)
        tnt4 = next(row for row in rows if row.get("kind") == "provider" and row.get("displayName") == "TNT Sports 4")
        ordered = sorted(rows, key=lambda row: row["order"])
        # 2026-10-25: TNT Sports Premium (Chile) quedó en 30 (Lista 1).
        # 2026-11-04: corrido +1 por CNN en Lista 1 (18).
        # 2026-11-08: Lista 2 corrida +2 por Music Box Hits y Classic en Lista 1 (57-58).
        # 2026-11-14: corrido +1 por Star TVE en Lista 1 (20).
        # 2026-11-22: reorden aprobado; Deportes abre con ESPN (21), justo después de Star TVE.
        # 2026-11-23: TNT Sports 4 queda en 39 tras el reorden de Lista 1.
        # 2026-12-01: ESPN 8 The Ocho entra a Lista 1 tras ESPN 7 (28); TNT Sports 4 pasa a 40.
        # 2026-12-13: CNN en Español (13), ESPN Norte, ESPN B y ESPN 2 D entran a Lista 1 (pedido del
        # usuario «Si, deja todo listo para probar en tv»).
        # 2026-12-13: toda la Lista 2 pasa a Lista 1, ordenada por grupo (pedido del usuario «Pasa toda
        # la lista 2 a la lista 1, ordena»): CGTN y 3 internacionales entran antes de Deportes.
        # 2026-12-15: papelera desde la app de ESPN B, ESPN C, ESPN Norte y ESPN 3 B (commits
        # 3475a923 y c147faf8): Deportes abre con ESPN en 23, ESPN 2 en 24, ESPN 3 en 25,
        # ESPN 4 en 26 y TNT Sports 4 en 42.
        self.assertEqual(26, target["number"])
        # 2026-12-02: Sky Sports Main Event UHD Reino Unido salió de Lista 1 por papelera desde la app,
        # así que TNT Sports 4 queda en 39.
        # 2026-12-06: ESPN IXP, ESPN 5 IXP y ESPN 6 IXP entran tras su canal (pedido del usuario):
        # TNT Sports 4 pasa a 42.
        # 2026-12-08: el editor numera Lista 1 sin huecos (1..102) al aplicar la papelera de la
        # app y vuelven los 5 TvVoo: TNT Sports 4 queda en 39.
        # 2026-12-13: entran ESPN 2 B, ESPN 2 C y ESPN 2 EE. UU. tras ESPN 2: TNT Sports 4 en 42.
        # 2026-12-13: CNN en Español, ESPN Norte, ESPN B y ESPN 2 D entran a Lista 1: TNT Sports 4 en 46.
        # 2026-12-13: «ESPN B» a la papelera (app) y ESPN 2 B/C/D a respaldo de ESPN 2 (pedido del
        # usuario «esos ya los revisé, pásalos a backup del principal»); Lista 1 renumerada sin huecos.
        # 2026-12-13: «ESPN 2 EE. UU.» a la papelera desde la app; los Dual (AXN y Sony Channel) pasan a
        # respaldo de su canal (pedido del usuario). Lista 1 renumerada sin huecos.
        # 2026-12-13: toda la Lista 2 pasa a Lista 1, ordenada por grupo (pedido del usuario «Pasa toda
        # la lista 2 a la lista 1, ordena»): CGTN y 3 internacionales entran antes de Deportes.
        # 2026-12-15: papelera desde la app de ESPN B, ESPN C, ESPN Norte y ESPN 3 B: TNT Sports 4
        # queda en 42.
        # 2026-12-20: papelera desde la app antes de Deportes (layout renumerado): TNT Sports 4 en 41.
        # 2026-12-24: ESPN por feed («Agrega ambos, con nombre del feed»): entran ESPN Colombia, ESPN Norte,
        # ESPN 2 Colombia, ESPN 2 Norte y ESPN 5 Norte: TNT Sports 4 en 46.
        # 2026-12-25: entran ESPN 3 Norte y ESPN 4 Norte (canal por feed): TNT Sports 4 en 48.
        # 2026-12-26: ESPN Norte (480i) a la papelera («Todo lo confirmado sub mándalo a papelera»): TNT Sports 4 en 47.
        # 2026-12-26: entra ESPN 5 Sudamérica (canal por feed; hoy «ESPN 5 América Latina»): TNT Sports 4 en 48.
        # 2026-12-28: entra ESPN 2 Sur (canal por feed) en 31: TNT Sports 4 en 52.
        # 2026-12-28: entra ESPN 3 Sur 2 (canal aparte en prueba) en 33: TNT Sports 4 en 53.
        self.assertEqual(53, tnt4["number"])
        # 2026-12-05: Lista 1 sin coletilla de feed; desde 2026-12-24 los ESPN con más de un feed lo llevan.
        self.assertEqual("ESPN Chile", target["displayName"])
        self.assertEqual("Star TVE", ordered[ordered.index(target) - 1].get("displayName"))
        self.assertEqual(len(rows), len({row["number"] for row in rows}))

        presentation = json.loads((ROOT / "presentation-overrides.json").read_text(encoding="utf-8"))
        self.assertEqual("ESPN Chile", presentation["names"][self.TARGET_ID])
        for playlist_name in ("1.m3u", "m3u.m3u", "channel-catalog.m3u"):
            order = presentation["orders"][playlist_name]
            target_index = order.index(self.TARGET_ID)
            if playlist_name != "channel-catalog.m3u":
                # 2026-11-07: el ESPN 2 de Lista 1 pasa a ser la señal 45.173.231.22 (intercambio pedido por el usuario).
                # 2026-12-07: ESPN IXP pasó a respaldo («1 y 5»); ESPN 2 vuelve a ir después de ESPN.
                # 2026-12-15: ESPN B, ESPN C y ESPN Norte pasaron a la papelera desde la app;
                # ESPN 2 queda inmediatamente después de ESPN.
                # 2026-12-24: ESPN por feed: tras ESPN (Chile) van ESPN Colombia, ESPN Norte y ESPN 2.
                self.assertEqual(["PublicDirect.cb15627abb48f22217500563", "PublicDirect.42095e66e7aa9b52a50125ae"],
                                 order[target_index + 1:target_index + 3])
            if playlist_name == "channel-catalog.m3u":
                # El catálogo vive en el release y el runner le aplica `names` después de las
                # pruebas: un cambio de nombre no puede exigirlo antes de regenerarlo (2026-12-05).
                continue
            channels = runner.parse_channels((ROOT / playlist_name).read_text(encoding="utf-8").splitlines())
            self.assertEqual("ESPN Chile", next(channel.name for channel in channels if channel.tvg_id == self.TARGET_ID))


class Espn2PlacementTest(unittest.TestCase):
    # 2026-11-07 (pedido del usuario «intercambiar el espn2 que está en lista 1 con el 094… con backups y todo»):
    # la señal 45.173.231.22 (antes Lista 2 #97) ocupa el 35 con su respaldo; la 181.224.200.5 pasó al 97 de Lista 2.
    TARGET_ID = "PublicDirect.42095e66e7aa9b52a50125ae"
    OLD_ID = "PublicDirect.d6cca6d4aa23a69d50439c22"
    ESPN_ID = "ESPN.co@Direct181"

    def test_espn_2_is_at_22_and_old_list_2_feed_is_trashed(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = [row for row in layout["channels"] if row.get("state") == "active"]
        target = next(row for row in rows if row.get("tvgId") == self.TARGET_ID)
        espn = next(row for row in rows if row.get("tvgId") == self.ESPN_ID)
        ordered = sorted(rows, key=lambda row: row["order"])
        # 2026-10-25: TNT Sports Premium (Chile) y el 135 movidos; ESPN 2 bajó a 34 y ESPN a 33.
        # 2026-11-04: corrido +1 por CNN en Lista 1 (18).
        # 2026-11-14: corrido +1 por Star TVE en Lista 1 (20).
        # 2026-11-22: reorden aprobado (Deportes abre con ESPN 1–7).
        # 2026-12-07: ESPN IXP pasó a respaldo («1 y 5»); ESPN 2 queda justo después de ESPN.
        # 2026-12-08: numeración sin huecos (editor): ESPN 2 es el 22.
        # 2026-12-13: CNN en Español (13), ESPN Norte, ESPN B y ESPN 2 D entran a Lista 1 (pedido del
        # usuario «Si, deja todo listo para probar en tv»).
        # 2026-12-13: «ESPN B» a la papelera (app) y ESPN 2 B/C/D a respaldo de ESPN 2 (pedido del
        # usuario «esos ya los revisé, pásalos a backup del principal»); Lista 1 renumerada sin huecos.
        # 2026-12-13: toda la Lista 2 pasa a Lista 1, ordenada por grupo (pedido del usuario «Pasa toda
        # la lista 2 a la lista 1, ordena»): CGTN y 3 internacionales entran antes de Deportes.
        # 2026-12-15: papelera desde la app de ESPN B, ESPN C, ESPN Norte y ESPN 3 B: ESPN queda
        # en 23 y ESPN 2 en 24.
        # 2026-12-24: ESPN por feed («Agrega ambos, con nombre del feed»): ESPN Colombia y ESPN Norte van entre
        # ESPN y ESPN 2, que pasa al 26 como «ESPN 2 Chile».
        # 2026-12-26: ESPN Norte (480i) a la papelera («Todo lo confirmado sub mándalo a papelera»): ESPN 2 en 25.
        self.assertEqual(28, target["number"])
        self.assertEqual(26, espn["number"])
        self.assertEqual("ESPN 2 Chile", target["displayName"])
        # 2026-10-22: sin respaldos directos (pasaron a Lista 2 como canales independientes).
        self.assertFalse(target.get("backupm3u"))
        # Cada señal se llevó sus respaldos: ESPN2.co@Direct181 sigue con la 45.173.231.22 (ahora en Lista 1)
        # y la señal anterior conserva los suyos en Lista 2. 2026-11-13: el número de Lista 2 se
        # compacta con cada baja desde la app (Lista 2 quedó en 52 publicados), así que se compara
        # contra el layout y la lista publicada en vez de fijar un número.
        backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        # 2026-12-24: esa copia es feed Colombia y quedó con «ESPN 2 Colombia».
        self.assertIn("ESPN2.co@Direct181", [copy["tvg_id"] for copy in backups["PublicDirect.ffc0253de60974af959e3220"]["backups"]])
        self.assertEqual("Lista 1", backups[self.TARGET_ID]["list"])
        # 2026-11-22: la señal anterior (Lista 2) fue a la papelera por pedido del usuario
        # («El ESPN 2 que está en la lista 2, mándala a papelera»).
        # 2026-12-02: volvió desde la papelera con la regla de feeds de canales de Lista 1 que miden
        # 1280x720 (contracts/lista2-devueltos-desde-papelera-20261202.json). Es la decisión vigente.
        old = next(row for row in layout["channels"] if row.get("tvgId") == self.OLD_ID)
        # 2026-12-13: como «ESPN 2 B» pasó a respaldo de ESPN 2 con sus copias (pedido del usuario
        # «esos ya los revisé, pásalos a backup del principal»).
        self.assertEqual("deleted", old["state"])
        # 2026-12-24: es feed Colombia: sigue de respaldo, ahora de «ESPN 2 Colombia».
        self.assertIn(self.OLD_ID, [copy["tvg_id"] for copy in backups["PublicDirect.ffc0253de60974af959e3220"]["backups"]])
        self.assertFalse(any("ESPN2.co@Direct181" in row.get("backupm3u", []) for row in rows))
        # 2026-12-07: sin ESPN IXP, ESPN 2 queda inmediatamente después de ESPN.
        # 2026-12-13: ESPN Norte y ESPN B (otros feeds) van tras ESPN y antes de ESPN 2 (pedido del
        # usuario «Pasa los que no son a la lista 1, al lado de los originales»).
        between = ordered[ordered.index(espn) + 1:ordered.index(target)]
        # (reemplazado el 2026-12-24, ver abajo)
        # ninguno entre ESPN y ESPN 2.
        # 2026-12-24: ESPN por feed («Agrega ambos, con nombre del feed»): ESPN Colombia y ESPN Norte.
        self.assertEqual(["ESPN Colombia"], [row["displayName"] for row in between])
        self.assertEqual(len(rows), len({row["number"] for row in rows}))

        presentation = json.loads((ROOT / "presentation-overrides.json").read_text(encoding="utf-8"))
        self.assertEqual("ESPN 2 Chile", presentation["names"][self.TARGET_ID])
        for playlist_name in ("1.m3u", "m3u.m3u", "channel-catalog.m3u"):
            order = presentation["orders"][playlist_name]
            target_index = order.index(self.TARGET_ID)
            if playlist_name != "channel-catalog.m3u":
                # 2026-12-07: sin ESPN IXP, ESPN 2 queda inmediatamente después de ESPN.
                # 2026-12-15: ESPN B, ESPN C y ESPN Norte pasaron a la papelera desde la app.
                # 2026-12-24: ESPN Colombia y ESPN Norte van entre ESPN y ESPN 2.
                self.assertEqual(self.ESPN_ID, order[target_index - 2])
            if playlist_name == "channel-catalog.m3u":
                # El catálogo vive en el release y el runner le aplica `names` después de las
                # pruebas: un cambio de nombre no puede exigirlo antes de regenerarlo (2026-12-05).
                continue
            channels = runner.parse_channels((ROOT / playlist_name).read_text(encoding="utf-8").splitlines())
            self.assertEqual("ESPN 2 Chile", next(channel.name for channel in channels if channel.tvg_id == self.TARGET_ID))


class Espn4PlacementTest(unittest.TestCase):
    TARGET_ID = "ESPN4.co@Direct181"
    ESPN3_ID = "WinSports.co@Direct181"

    def test_espn4_is_after_espn3_sur_at_number_24(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = [row for row in layout["channels"] if row.get("state") == "active"]
        target = next(row for row in rows if row.get("tvgId") == self.TARGET_ID)
        espn3 = next(row for row in rows if row.get("tvgId") == self.ESPN3_ID)
        ordered = sorted(rows, key=lambda row: row["order"])
        # Renumeración sin huecos (2026-10-18): el hueco del 37 desapareció.
        # 2026-10-25: corrido +1 por TNT Sports Premium (Chile) en Lista 1.
        # 2026-11-04: corrido +1 por CNN en Lista 1 (18).
        # 2026-11-14: corrido +1 por Star TVE en Lista 1 (20).
        # 2026-11-22: reorden aprobado.
        # 2026-12-06: corrido +1 por ESPN IXP tras ESPN (pedido del usuario).
        # 2026-12-08: numeración sin huecos (editor): ESPN 3 es el 23 y ESPN 4 el 24.
        # 2026-12-13: ESPN 2 B, ESPN 2 C y ESPN 2 EE. UU. entran tras ESPN 2 (pedido del usuario
        # «Pasa los que no son a la lista 1, al lado de los originales»): ESPN 3 26, ESPN 4 27.
        # 2026-12-13: CNN en Español (13), ESPN Norte, ESPN B y ESPN 2 D entran a Lista 1 (pedido del
        # usuario «Si, deja todo listo para probar en tv»).
        # 2026-12-13: «ESPN B» a la papelera (app) y ESPN 2 B/C/D a respaldo de ESPN 2 (pedido del
        # usuario «esos ya los revisé, pásalos a backup del principal»); Lista 1 renumerada sin huecos.
        # 2026-12-13: «ESPN 2 EE. UU.» a la papelera desde la app; los Dual (AXN y Sony Channel) pasan a
        # respaldo de su canal (pedido del usuario). Lista 1 renumerada sin huecos.
        # 2026-12-13: toda la Lista 2 pasa a Lista 1, ordenada por grupo (pedido del usuario «Pasa toda
        # la lista 2 a la lista 1, ordena»): CGTN y 3 internacionales entran antes de Deportes.
        # 2026-12-15: papelera desde la app de ESPN B, ESPN C, ESPN Norte y ESPN 3 B: ESPN 3 queda
        # en 25 y ESPN 4 en 26, inmediatamente después.
        # 2026-12-24: ESPN por feed («Agrega ambos, con nombre del feed»): ESPN 3 en 29 y ESPN 4 en 30.
        # 2026-12-25: ESPN 3 Norte entra tras ESPN 3 Chile (canal por feed): ESPN 4 Chile en 31.
        # 2026-12-26: ESPN Norte (480i) a la papelera («Todo lo confirmado sub mándalo a papelera»): ESPN 3 en 28 y ESPN 4 en 30.
        # 2026-12-28: entra ESPN 2 Sur en 31: ESPN 3 Sur en 32 y ESPN 4 América Latina en 34.
        # 2026-12-28: entra ESPN 3 Sur 2 (canal aparte en prueba) en 33: ESPN 4 América Latina en 35.
        self.assertEqual(35, target["number"])
        self.assertEqual(32, espn3["number"])
        self.assertEqual("ESPN 4 América Latina", target["displayName"])
        self.assertEqual("ESPN 3 Sur 2", ordered[ordered.index(espn3) + 1]["displayName"])
        self.assertEqual("ESPN 3 Norte", ordered[ordered.index(espn3) + 2]["displayName"])
        self.assertEqual(target, ordered[ordered.index(espn3) + 3])
        self.assertEqual(len(rows), len({row["number"] for row in rows}))

        presentation = json.loads((ROOT / "presentation-overrides.json").read_text(encoding="utf-8"))
        for playlist_name in ("1.m3u", "m3u.m3u"):
            order = presentation["orders"][playlist_name]
            target_index = order.index(self.TARGET_ID)
            self.assertEqual(self.ESPN3_ID, order[target_index - 3])
            self.assertEqual("IPTVOrg.ESPN3LatinAmerica.us-South", order[target_index - 2])
            channels = runner.parse_channels((ROOT / playlist_name).read_text(encoding="utf-8").splitlines())
            self.assertEqual("ESPN 4 América Latina", next(channel.name for channel in channels if channel.tvg_id == self.TARGET_ID))


class Espn2SurPlacementTest(unittest.TestCase):
    """2026-12-28: alta de ESPN 2 Sur como canal nuevo de Lista 1 (pedido «Agregalas a lista 1 esas 2»)."""

    TARGET_ID = "PublicDirect.2f94f68563ee3b5cf130751e"
    NORTE_ID = "PublicDirect.0582fb453d77a1c7253c2c25"
    ESPN3_ID = "WinSports.co@Direct181"
    URL = "http://181.78.106.127:5000/play/a00i/index.m3u8"

    def test_espn_2_sur_is_after_espn_2_norte_in_trial_with_the_new_feed(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = [row for row in layout["channels"] if row.get("state") == "active"]
        target = next(row for row in rows if row.get("tvgId") == self.TARGET_ID)
        ordered = sorted(rows, key=lambda row: row["order"])
        self.assertEqual((31, "ESPN 2 Sur", "Deportes", "1.m3u"),
                         (target["number"], target["displayName"], target["group"], target["sourceList"]))
        self.assertEqual("logos/espn-2.png", target["logoPath"])
        self.assertIs(True, target.get("trial"))
        self.assertEqual(self.NORTE_ID, ordered[ordered.index(target) - 1]["tvgId"])
        self.assertEqual(self.ESPN3_ID, ordered[ordered.index(target) + 1]["tvgId"])

        presentation = json.loads((ROOT / "presentation-overrides.json").read_text(encoding="utf-8"))
        self.assertIn(self.TARGET_ID, presentation["trial_m3u"])
        self.assertNotIn(self.TARGET_ID, presentation["excluded_m3u"])
        self.assertIn("logos/espn-2.png", presentation["info_lines"][self.TARGET_ID])
        for playlist_name in ("1.m3u", "m3u.m3u"):
            order = presentation["orders"][playlist_name]
            self.assertEqual(self.NORTE_ID, order[order.index(self.TARGET_ID) - 1])
            channels = runner.parse_channels((ROOT / playlist_name).read_text(encoding="utf-8").splitlines())
            channel = next(channel for channel in channels if channel.tvg_id == self.TARGET_ID)
            self.assertEqual("ESPN 2 Sur", channel.name)
            self.assertEqual(self.URL, channel.url)

        stream = json.loads((ROOT / "stream-overrides.json").read_text(encoding="utf-8"))
        self.assertEqual(self.URL, stream["channels"][self.TARGET_ID]["url"])
        backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        self.assertEqual([], backups[self.TARGET_ID]["backups"])
        self.assertIs(False, backups[self.TARGET_ID].get("regla_espn"))
        # Sin guía verificada con fotograma: queda en prueba y sin override de EPG.
        epg = json.loads((ROOT / "epg-overrides.json").read_text(encoding="utf-8"))
        self.assertNotIn(self.TARGET_ID, epg["channels"])


class Espn3Sur2PlacementTest(unittest.TestCase):
    """2026-12-28: ESPN 3 Sur 2, canal aparte en prueba al lado de ESPN 3 Sur (pedido «Pero agregala igual al lado y yo veo»)."""

    TARGET_ID = "IPTVOrg.ESPN3LatinAmerica.us-South"
    SUR_ID = "WinSports.co@Direct181"
    NORTE_ID = "PublicDirect.d6233fd95453dbb92a04ac58"
    URL = "http://181.78.106.127:5000/play/a00g/index.m3u8"

    def test_espn_3_sur_2_is_next_to_espn_3_sur_in_trial(self):
        layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
        rows = [row for row in layout["channels"] if row.get("state") == "active"]
        target = next(row for row in rows if row.get("tvgId") == self.TARGET_ID)
        ordered = sorted(rows, key=lambda row: row["order"])
        self.assertEqual((33, 33, "ESPN 3 Sur 2", "ESPN 3 SUR [IP 181.78.106.127]", "Deportes", "1.m3u"),
                         (target["number"], target["order"], target["displayName"], target["name"],
                          target["group"], target["sourceList"]))
        self.assertEqual("logos/espn-3.png", target["logoPath"])
        self.assertEqual("logos/espn-3.png", target["logoOverride"])
        self.assertIs(True, target.get("trial"))
        self.assertEqual(self.SUR_ID, ordered[ordered.index(target) - 1]["tvgId"])
        self.assertEqual(self.NORTE_ID, ordered[ordered.index(target) + 1]["tvgId"])
        # Tras fusionar Sony Channel y Universal TV, pasar Pluto TV Shows a respaldo de Qello
        # y sumar seis adultos ocultos al bloque de Lista 2 (2026-12-30), Lista 1 conserva
        # 124 filas y hay 131 activas (7 en Lista 2).
        self.assertEqual(131, len(rows))
        self.assertEqual(list(range(1, 132)), sorted(row["number"] for row in rows))
        # La fila de ESPN 3 Sur no se movió ni perdió sus respaldos.
        sur = next(row for row in rows if row.get("tvgId") == self.SUR_ID)
        self.assertEqual((32, "ESPN 3 Sur"), (sur["number"], sur["displayName"]))

        presentation = json.loads((ROOT / "presentation-overrides.json").read_text(encoding="utf-8"))
        self.assertIn(self.TARGET_ID, presentation["trial_m3u"])
        self.assertNotIn(self.TARGET_ID, presentation["excluded_m3u"])
        self.assertIn("logos/espn-3.png", presentation["info_lines"][self.TARGET_ID])
        self.assertIn("ESPN 3 Sur 2", presentation["info_lines"][self.TARGET_ID])
        for playlist_name in ("1.m3u", "m3u.m3u"):
            order = presentation["orders"][playlist_name]
            self.assertEqual(self.SUR_ID, order[order.index(self.TARGET_ID) - 1])
            self.assertEqual(self.NORTE_ID, order[order.index(self.TARGET_ID) + 1])
            lines = (ROOT / playlist_name).read_text(encoding="utf-8").splitlines()
            self.assertEqual(124, sum(1 for line in lines if line.startswith("#EXTINF")))
            channels = runner.parse_channels(lines)
            channel = next(channel for channel in channels if channel.tvg_id == self.TARGET_ID)
            self.assertEqual("ESPN 3 Sur 2", channel.name)
            self.assertEqual(self.URL, channel.url)
        self.assertEqual((ROOT / "1.m3u").read_bytes(), (ROOT / "m3u.m3u").read_bytes())

        stream = json.loads((ROOT / "stream-overrides.json").read_text(encoding="utf-8"))
        self.assertEqual(self.URL, stream["channels"][self.TARGET_ID]["url"])
        backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        entry = backups[self.TARGET_ID]
        self.assertEqual(("ESPN 3 Sur 2", "Lista 1", 33, "Deportes", []),
                         (entry["display_name"], entry["list"], entry["number"], entry["group"], entry["backups"]))
        self.assertEqual({"source": "", "source_id": ""}, entry["guide"])
        self.assertNotIn("quality", entry)
        # Sin regla_espn, igual que WinSports.co@Direct181 y ESPN 4: rige la regla ESPN estricta.
        self.assertNotIn("regla_espn", entry)
        self.assertNotIn("regla_espn", backups[self.SUR_ID])
        self.assertEqual(10, len(backups[self.SUR_ID]["backups"]))
        # Canal en prueba, sin EPG.
        epg = json.loads((ROOT / "epg-overrides.json").read_text(encoding="utf-8"))
        self.assertNotIn(self.TARGET_ID, epg["channels"])


if __name__ == "__main__":
    unittest.main()
