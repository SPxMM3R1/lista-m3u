#!/usr/bin/env python3
"""Verify the published playlist and refresh expiring live stream links."""

from __future__ import annotations

import argparse
import base64
import copy
import gzip
import hashlib
import html
import json
import os
import re
import ssl
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import epg_fragments
import vibem3u_selection

if __name__ == "__main__":
    # epg_sources importa desde update_m3u: al ejecutarse como script debe
    # recibir este mismo módulo y no una segunda copia.
    sys.modules.setdefault("update_m3u", sys.modules[__name__])


DEFAULT_PLAYLIST = Path(__file__).with_name("m3u.m3u")
EXTERNAL_PLAYLIST = Path(__file__).with_name("m3u-externa.m3u")
# Alias oficiales de una sola letra para reproductores con límite de longitud.
# Son copias generadas de las salidas canónicas, no un acortador externo.
SHORT_DIRECT_PLAYLIST = Path(__file__).with_name("1.m3u")
SHORT_EXTERNAL_PLAYLIST = Path(__file__).with_name("2.m3u")
# Catálogo completo de Vavoo al final de Lista 2 (2026-11-17, pedido del usuario). Va en un
# M3U aparte, no en el layout: con 8.000 filas en el layout la memoria de VibeM3U crecía sin
# parar. Lo genera tools/build_lista2_tvvoo_block.py; se pega al escribir la Lista 2 y las
# validaciones de la partición lo ignoran (no es parte del catálogo canónico).
TVVOO_CATALOG_BLOCK_PATH = Path(__file__).with_name("data") / "lista2-tvvoo-bloque.m3u"
TVVOO_CATALOG_BLOCK_ATTRIBUTE = "x-vibem3u-block"
LISTA2_NEW_BLOCK_PATH = Path(__file__).with_name("data") / "lista2-nuevas.m3u"
LISTA2_NEW_BLOCK_ATTRIBUTE = "x-vibem3u-block"
# Orden de grupos de Lista 2 = el de Lista 1 (pedido del usuario, 2026-12-27): reemplaza el
# bloque único A-Z del 2026-11-09. Un grupo fuera de esta lista (Relajación, los países del
# bloque TvVoo) queda al final en su orden relativo actual.
LISTA2_GROUP_ORDER = (
    "Nacionales",
    "Noticias nacionales",
    "Noticias internacionales",
    "Internacional",
    "Deportes",
    "Cine",
    "Series",
    "Documentales",
    "Infantil",
    "Música",
    "Adultos",
)
# 2026-11-19: pedido del usuario «Elimina todos los vavoo en lista 2 por ahora». Con esto en
# False la Lista 2 se publica sin el bloque (las filas ya publicadas se quitan al escribirla);
# el archivo del bloque se conserva generado para reactivarlo poniendo True, sin más cambios.
TVVOO_CATALOG_BLOCK_ENABLED = False
SHORT_PLAYLIST_ALIASES = (
    (DEFAULT_PLAYLIST, SHORT_DIRECT_PLAYLIST),
    (EXTERNAL_PLAYLIST, SHORT_EXTERNAL_PLAYLIST),
)
CHANNEL_CATALOG_PATH = Path(__file__).with_name("channel-catalog.m3u")
CHANNEL_EDITOR_LAYOUT_PATH = Path(__file__).with_name("data") / "channel-editor-layout.json"
VIBEM3U_SELECTION_PATH = Path(__file__).with_name("data") / "vibem3u-selection.json"
# Highfly solo resuelve canales que ya pertenecen manualmente a las listas
# publicas. Su catalogo se consulta para renovar slugs en memoria; nunca
# modifica la membresia ni genera una tercera lista.
HIGHFLY_PUBLIC_CATALOG_URL = (
    "https://sports.highfly.to/catalog/sport/sports_live.json"
)
HIGHFLY_STREAM_ALLOWED_HOSTS = frozenset({"papacito.cfd"})
HIGHFLY_LEAF_ID_PATTERN = re.compile(
    r"^leaf:(?P<slug>[a-z0-9][a-z0-9_-]{1,127})$", re.IGNORECASE
)
HIGHFLY_BITRATE_PATTERN = re.compile(
    r"(?<![\d.,])(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>gbps|gbit/s|mbps|mbit/s|kbps|kbit/s|bps)(?!\w)",
    re.IGNORECASE,
)
EPG_PATH = Path(__file__).with_name("epg.xml")
# Guía separada por lista (2026-10-21, pedido del usuario): epg.xml lleva Lista 1 y la
# selección gestionada; epg-2.xml lleva solo las guías de Lista 2. La app descarga la guía
# del x-tvg-url de cada lista activa, así que epg-2.xml solo se baja con Lista 2 encendida.
EPG2_PATH = Path(__file__).with_name("epg-2.xml")
# 2026-10-21: la app publicada (0.6.24) todavía no expande data-guide-of.
# Mantener epg-2.xml completo; activar la compresión cuando exista VibeM3U >=0.6.27.
EPG2_SHARED_GUIDES = True
# Guía por canal (2026-10-12): fragmentos automáticos y correcciones manuales por canal.
EPG_DATA_DIR = Path(__file__).with_name("epg")
EPG_FRAGMENTS_DIR = EPG_DATA_DIR / epg_fragments.FRAGMENTS_DIRNAME
EPG_MANUAL_DIR = EPG_DATA_DIR / epg_fragments.MANUAL_DIRNAME
EPG_ROOT_META_PATH = EPG_DATA_DIR / "raiz.json"
# Índice para el editor web: canal de la guía → archivo, nombre y claves de fila del editor.
EPG_INDEX_PATH = EPG_DATA_DIR / "indice.json"
EPG_OVERRIDES_PATH = Path(__file__).with_name("epg-overrides.json")
EPG_MANUAL_OVERRIDES_PATH = Path(__file__).with_name("epg-manual-overrides.xml")
STREAM_OVERRIDES_PATH = Path(__file__).with_name("stream-overrides.json")
PRESENTATION_OVERRIDES_PATH = Path(__file__).with_name(
    "presentation-overrides.json"
)
DISPLAY_NAME_UNSAFE_PATTERN = re.compile(
    r"https?://|\.m3u8?(?:\b|\?)|\.mpd(?:\b|\?)|access_token=|token=|signature=|hdnts=|[\r\n]",
    re.I,
)
REPORT_PATH = Path(__file__).with_name("channel-status.json")
HEALTH_STATE_PATH = Path(__file__).with_name("channel-health-state.json")
# Auditoría 2026-10-15: cada corrida reescribía las ~290 horas de revisión aunque ningún canal
# cambiara de estado, y ese commit de solo horas (0,9 MB) se repetía ~7 veces al día. Si solo
# cambian estas horas, el archivo se conserva; se renuevan al menos una vez cada 24 h.
HEALTH_TIMESTAMP_FIELDS = frozenset({"last_checked_at", "last_ok_at", "last_resolver_validated_at"})
HEALTH_TIMESTAMP_REFRESH = timedelta(hours=24)
RESOLVER_CATALOG_PATH = Path(__file__).with_name("resolver-catalog.json")
EPG_PENDING_PATH = Path(__file__).with_name("epg-pending.json")
EPG_L2_MAP_PATH = Path(__file__).with_name("epg-l2-map.json")
ORIGINAL_MOVIE_TITLES_PATH = Path(__file__).with_name("data") / "titulos-originales.json"
# Alcance del mantenimiento de canales. Con ``main`` la validacion, renovacion,
# reparacion, salud y logos corren solo sobre la lista principal; Lista 2 se
# conserva como se publico y el catalogo igual recibe la reconciliacion
# editorial y de resolutores.
MAINTENANCE_SCOPE = os.environ.get("M3U_MAINTENANCE_SCOPE", "").strip().casefold()
MAINTENANCE_MAIN_ONLY = MAINTENANCE_SCOPE in {"main", "lista1", "list1", "1"}


def restrict_channels_to_scope(
    channels: list, scope: set | frozenset | None
) -> list:
    """Return only the channels inside an optional maintenance scope."""
    if scope is None:
        return channels
    return [channel for channel in channels if channel.tvg_id in scope]


PUBLIC_RAW_BASE = "https://raw.githubusercontent.com/SPxMM3R1/lista-m3u/main"
# La guía vive en un release fijo (2026-12-04, ver datos_release.py): la cabecera x-tvg-url de
# las M3U apunta ahí; la app la lee de cada lista y no tiene la URL fija.
EPG_PUBLIC_URL = "https://github.com/SPxMM3R1/lista-m3u/releases/download/datos/epg.xml"
EPG2_PUBLIC_URL = "https://github.com/SPxMM3R1/lista-m3u/releases/download/datos/epg-2.xml"
LOCAL_LOGOS_PUBLIC_BASE = f"{PUBLIC_RAW_BASE}/logos"
RESOLVER_SCHEMA_VERSION = 1
# This is the base version of the checked-in resolver rules. The writer keeps
# the patch component monotonic when the checked-in alias map changes.
RESOLVER_CATALOG_VERSION = "2026.12.28.1"
ALLOWED_RESOLVER_ENGINES = {"tvn", "meganoticias", "tvvoo", "highfly"}
TVVOO_RECIPE_ID = "bounded-payload-v1"
TVVOO_VALIDATION_MODE = "media-signature-v1"
MAIN_PLAYLIST_RESOLVERS = frozenset({"direct", "tvn", "meganoticias"})
EXTERNAL_PLAYLIST_RESOLVERS = frozenset({"tvvoo", "highfly"})
# TvVoo and Highfly are app-only playback sources.  Their identities remain in
# the catalogue and in the token-free VibeM3U selection manifest, but a runner
# execution must never promote either resolver family into m3u.m3u/1.m3u.
APP_ONLY_RESOLVER_ENGINES = frozenset({"tvvoo", "highfly"})
# La lista 2 conserva todas las fuentes directas y los resolutores que no son
# TvVoo. Para TvVoo solo se publican las familias solicitadas para pruebas:
# Sky deportivo, Fox Sports, Eurosport, ESPN y TNT Sports. El grupo ``ar`` queda fuera de
# la salida publica aunque sus identidades se mantengan en el catalogo interno
# para reintentos o una futura seleccion manual. El filtro usa el ID y el
# nombre porque los aliases de Vavoo pueden cambiar de idioma o de pais sin
# cambiar la senal logica.
SKY_SPORTS_BRAND_PATTERN = re.compile(
    r"(?<![a-z])sky[\s._-]*(?:sports?|super[\s._-]*tennis|"
    r"f1|formula[\s._-]*1|motogp|calcio|football|golf|nba|cricket|"
    r"racing|premier[\s._-]*league|bundesliga)",
    re.IGNORECASE,
)
EXTERNAL_VAVOO_ALLOWED_BRAND_PATTERNS = (
    SKY_SPORTS_BRAND_PATTERN,
    re.compile(r"(?<![a-z])fox[\s._-]*sports?", re.IGNORECASE),
    re.compile(r"(?<![a-z])eurosport", re.IGNORECASE),
    re.compile(r"(?<![a-z])espn", re.IGNORECASE),
    re.compile(r"(?<![a-z])tnt[\s._-]*sports", re.IGNORECASE),
)
# Exclusiones manuales de la lista 2. Se conservan en ``channel-catalog.m3u``
# para que la EPG y el reparador puedan seguir conociendo sus identidades, pero
# no se vuelven a publicar automáticamente en ``m3u-externa.m3u``/``2.m3u``.
EXTERNAL_MANUAL_EXCLUDED_CHANNEL_IDS = frozenset(
    {
        "13Kids.cl",
        "TVChile.cl",
        "EuronewsSpanish.fr",
        "1763",
        "AztecaDeportesNetwork.mx@SD",
        "SkySportsNews.uk@TvVoo",
        "SkySportGolf.de@TvVoo",
        "SkySportMotoGP.it@TvVoo",
        "Vavoo.it.SKYSPORTSERIEA@TvVoo",
        "Vavoo.de.SKYSPORT1@TvVoo",
        "Vavoo.pt.EUROSPORT1@TvVoo",
        "Eurosport2.de@TvVoo",
        "Vavoo.pl.EUROSPORT3@TvVoo",
        "TyCSports.ar",
        "BeINSportsXtra.us@Direct",
        "BeINSportsXtra.us@Spanish",
        "Vavoo.nl.ESPN1@TvVoo",
        "Vavoo.uk.TNTSPORTS4@TvVoo",
        "SkySportsAction.uk@TvVoo",
        "SkySportsCricket.uk@TvVoo",
        "Vavoo.tr.EUROSPORT1@TvVoo",
        "Vavoo.bk.EUROSPORT1@TvVoo",
        "Vavoo.nl.ESPN2@TvVoo",
        "Vavoo.it.SKYSPORT24LIVEDURINGEVENTSONLY@TvVoo",
        "Vavoo.pt.EUROSPORT2@TvVoo",
        "Vavoo.uk.EUROSPORT@TvVoo",
        "History2LatinAmerica.us@Panregional",
        "BBCEarth.uk",
    }
)
# Las 17 filas TvVoo del complemento con falla repetida en el sondeo del
# 2026-10-19 (registro: contracts/lista2-ocultos-sondeo-20261019.json). No tienen
# fila en el layout, asi que no se pueden ocultar desde el editor; a pedido del
# usuario el runner ya no las agrega a Lista 2. Siguen en ``channel-catalog.m3u``
# como inventario de reintento. No es un tombstone del editor: no se toca
# ``layout.excludedM3u`` ni ``presentation.excluded_m3u``.
# No ampliar ni reducir este bloque sin pedido explicito. 2026-10-20: a pedido del usuario
# («2») se bloquearon las 23 entradas TvVoo del complemento que no tenían fila en el editor.
EXTERNAL_TVVOO_COMPLEMENT_BLOCK_IDS = frozenset(
    {
        "Eurosport1.fr@TvVoo",
        "SkySportNBA.it@TvVoo",
        "SkySportPremierLeague.de@TvVoo",
        "SkySportUno.it@TvVoo",
        "SkySportsArena.uk@TvVoo",
        "SkySportsMix.uk@TvVoo",
        "Vavoo.de.SKYSPORT2@TvVoo",
        "Vavoo.it.EUROSPORT1@TvVoo",
        "Vavoo.it.EUROSPORT4TIMVISION@TvVoo",
        "Vavoo.it.SKYSPORTF1@TvVoo",
        "Vavoo.it.SKYSUPERTENNIS@TvVoo",
        "Vavoo.nl.FOXSPORT4@TvVoo",
        "Vavoo.nl.FOXSPORTS1@TvVoo",
        "Vavoo.pl.EUROSPORT4@TvVoo",
        "Vavoo.uk.SKYSPORTGOLF@TvVoo",
        "Vavoo.uk.TNTSPORTESPN@TvVoo",
        "Vavoo.uk.TNTSPORTS5@TvVoo",
        "Eurosport1.de@TvVoo",
        "Eurosport2.it@TvVoo",
        "Eurosport2.uk@TvVoo",
        "SkySport24.it@TvVoo",
        "SkySportCalcio.it@TvVoo",
        "SkySportF1.de@TvVoo",
        "SkySportMax.it@TvVoo",
        "SkySportTennis.de@TvVoo",
        "SkySportsFootball.uk@TvVoo",
        "SkySportsNFL.uk@TvVoo",
        "Vavoo.de.SKYSPORT10@TvVoo",
        "Vavoo.de.SKYSPORT3@TvVoo",
        "Vavoo.de.SKYSPORT4@TvVoo",
        "Vavoo.de.SKYSPORT5@TvVoo",
        "Vavoo.de.SKYSPORT6@TvVoo",
        "Vavoo.de.SKYSPORT7@TvVoo",
        "Vavoo.de.SKYSPORT8@TvVoo",
        "Vavoo.de.SKYSPORT9@TvVoo",
        "Vavoo.it.SKYSPORTFOOTBALLLIVEDURINGEVENTSONLY@TvVoo",
        "Vavoo.it.SKYSPORTGOLF@TvVoo",
        "Vavoo.it.SKYSPORTTENNIS@TvVoo",
        "Vavoo.uk.SKYSPORTSF1@TvVoo",
        "Vavoo.uk.SKYSPORTSPREMIERLEAGUE@TvVoo",
    }
)
# Estas senales dinamicas conservan su resolutor para renovar la fuente justo
# antes de reproducir. El orden visual solicitado para la lista principal es:
# Sky Sports F1, Sky Sports Tennis, Sky Sports Premier League, ESPN y ESPN 2.
# Despues se mantienen juntas
# las demas variantes Sky, Eurosport y DAZN. La lista publica final no se decide por
# salud:
# ``m3u.m3u`` conserva una membresia manual persistente y
# ``m3u-externa.m3u`` contiene el complemento del catalogo.
F1_CHANNEL_ORDER = (
    "SkySportsF1.uk",
    "DAZNF1.es@TvVoo",
    "SkySportF1.de@TvVoo",
    "Vavoo.uk.SKYSPORTSF1@TvVoo",
    "Vavoo.it.SKYSPORTF1@TvVoo",
)
F1_CHANNEL_IDS = frozenset(F1_CHANNEL_ORDER)
SKY_SPORTS_CHANNEL_ORDER = (
    # Orden principal solicitado por el usuario.
    "SkySportsF1.uk",
    "SkySportsTennis.uk",
    "SkySportsPremierLeague.uk",
    "SkySportsMainEvent.uk@TvVoo",
    "TNTSports1.uk@TvVoo",
    "TNTSports3.uk@TvVoo",
    "FoxSports1.us@Direct",
    "ESPN.us@Direct181",
    "ESPN4.br@Direct181",
    "FoxDeportes.us@Direct23",
    # Despues de las cinco senales principales, el resto de variantes.
    "DAZNF1.es@TvVoo",
    "SkySportF1.de@TvVoo",
    "Vavoo.uk.SKYSPORTSF1@TvVoo",
    "Vavoo.it.SKYSPORTF1@TvVoo",
    "SkySportTennis.de@TvVoo",
    "Vavoo.it.SKYSPORTTENNIS@TvVoo",
    "Vavoo.uk.SKYSPORTSPREMIERLEAGUE@TvVoo",
    "SkySportsArena.uk@TvVoo",
    "SkySportsFootball.uk@TvVoo",
    "SkySportsMix.uk@TvVoo",
    "SkySportsNews.uk@TvVoo",
    "SkySportsNFL.uk@TvVoo",
    "SkySportGolf.de@TvVoo",
    "SkySportPremierLeague.de@TvVoo",
    "SkySport24.it@TvVoo",
    "SkySportCalcio.it@TvVoo",
    "SkySportMax.it@TvVoo",
    "SkySportMotoGP.it@TvVoo",
    "SkySportNBA.it@TvVoo",
    "SkySportUno.it@TvVoo",
    "Vavoo.it.SKYSPORTSERIEA@TvVoo",
    "Vavoo.it.SKYSUPERTENNIS@TvVoo",
    "Vavoo.de.SKYSPORT1@TvVoo",
)
EUROSPORT_CHANNEL_ORDER = (
    "Eurosport1.fr@TvVoo",
    "Eurosport1.de@TvVoo",
    "Vavoo.it.EUROSPORT1@TvVoo",
    "Vavoo.pt.EUROSPORT1@TvVoo",
    "Vavoo.es.EUROSPORT1@TvVoo",
    "Eurosport2.uk@TvVoo",
    "Eurosport2.de@TvVoo",
    "Eurosport2.it@TvVoo",
    "Eurosport2.es@TvVoo",
    "Vavoo.pl.EUROSPORT2@TvVoo",
    "Vavoo.pl.EUROSPORT3@TvVoo",
    "Vavoo.it.EUROSPORT4TIMVISION@TvVoo",
)
DAZN_CHANNEL_ORDER = (
    # DAZN F1 se conserva dentro del bloque F1 anterior.
    "DAZNLigue1Live1.fr@TvVoo",
    "DAZNLigue1Live2.fr@TvVoo",
    "DAZNLigue1Live3.fr@TvVoo",
    "DAZNLigue1Live4.fr@TvVoo",
    "DAZN3.es@TvVoo",
    "DAZNLaliga1.es@TvVoo",
    "DAZNLaliga2.es@TvVoo",
    "DAZN2.es@TvVoo",
    "Vavoo.es.DAZN4@TvVoo",
    "DAZN1.pt@TvVoo",
    "DAZN2.pt@TvVoo",
    "DAZN3.pt@TvVoo",
    "DAZN4.pt@TvVoo",
    "DAZN5.pt@TvVoo",
    "DAZN6.pt@TvVoo",
    "DAZN1.it@TvVoo",
)
SPORTS_CHANNEL_ORDER = SKY_SPORTS_CHANNEL_ORDER + EUROSPORT_CHANNEL_ORDER + DAZN_CHANNEL_ORDER
SPORTS_CHANNEL_IDS = frozenset(SPORTS_CHANNEL_ORDER)
SPORTS_CHANNEL_INDEX = {
    channel_id: index for index, channel_id in enumerate(SPORTS_CHANNEL_ORDER)
}
MAIN_PLAYLIST_CHANNEL_IDS = SPORTS_CHANNEL_IDS
# Las rutas publicas nuevas se conservan como sondas de verificacion manual.
# No forman parte de la membresia manual de la lista 1 y no cuentan para la
# compuerta sistemica de fuentes directas; aun asi deben pasar playlist,
# variante y primer segmento en cada corrida.
DIRECT_PROBE_CHANNEL_IDS = frozenset(
    {
        "FoxSports1.us@Direct",
        "FoxSports2.us@Direct",
        "Eurosport4KCzechia.cz@Direct",
        "ESPNU.us@Direct85",
        "ArenaSport1.sk@Direct88",
        "ArenaSport2.sk@Direct88",
        "CTSport.cz@Direct88",
        "M4Sport.hu@Direct88",
        "RealMadridTVEnglish.es@Direct88",
        "Spiler1.hu@Direct88",
        "Spiler2.hu@Direct88",
        "Sport1.cz@Direct88",
        "Sport1.hu@Direct88",
        "Sport2.cz@Direct88",
        "Sport2.hu@Direct88",
        "AMCEurope.uk@CzechDirect88",
        "AMCEurope.uk@HungaryDirect88",
        "BBCEarth.uk@HungaryDirect88",
        "Film4.hu@Direct88",
        "History.cz@Direct88",
        "History.hu@Direct88",
        "History2.cz@Direct88",
        "NickJr.cz@Direct88",
        "NickJr.hu@Direct88",
        "Nickelodeon.cz@Direct88",
        "Nickelodeon.hu@Direct88",
        "Nicktoons.cz@Direct88",
        "Nicktoons.hu@Direct88",
        "PrimaStar.cz@Direct88",
        "AssamTalks.in@DirectTVSEN7",
        "HBOHits.us@EastDirectTVSEN7",
        "Laff.us@DirectTVSEN7",
        "MadaniChannelEnglish.pk@DirectTVSEN7",
        "Nickelodeon.uk@DirectTVSEN7",
        "StarSportsSelect2.in@DirectTVSEN7",
        "TeenNick.us@EastDirectTVSEN7",
        "FoxSports1.us@DirectTVSEN7",
        "FoxSports.ar@Direct179",
        "ESPN.us@Direct181",
        "ESPN4.br@Direct181",
        "FoxSports1.us@Direct190",
        "FoxDeportes.us@Direct23",
        "FoxSports.us@Cloudfront",
        "ESPN8TheOcho.us@Cloudfront",
        "ESPNews.us@Direct41",
        # Candidatos deportivos públicos comprobados durante la investigación
        # 2026-09-13. Se publican en la lista 2 como sondas manuales; no se
        # convierten en fuentes oficiales ni en identidad del canal.
        "FTFSports.us@DirectCDN77",
        "FTFSports.us@DirectLinear",
        "FuboSportsNetwork.us@DirectTubi",
        "BandSports.br@Direct45",
        "BandSports.br@Direct170",
        "RedBullTV.int@DirectFreeCast",
        "FIFAPlusEnglish.int@DirectFreeCast",
        "FIFAPlusWomen.int@DirectFreeCast",
        "Esport3.es@DirectFreeCast",
        "Belarus5.by@DirectFreeCast",
        "TJKTV.tj@DirectFreeCast",
        "Stadium.us@DirectFreeCast",
        "SportsGrid.us@DirectFreeCast",
        "FUELTV.int@DirectFreeCast",
        "WorldOfFreesports.int@DirectFreeCast",
        "TraceSportStars.int@DirectFreeCast",
    }
)
# Las entradas DASH se validan con el mismo criterio de prueba manual que las
# HLS directas, pero con un parser MPD separado. El conjunto es deliberado:
# un MPD no entra al catalogo publicado solo por devolver HTTP 200.
DASH_PROBE_CHANNEL_IDS = frozenset({"MNBSport.mn@DirectDASH"})
# Bloque DASH al final de la lista 2: el formato se distingue a simple vista. Las sondas
# deportivas de 2026-09-13 ya no van al final (2026-10-31, pedido del usuario): se ordenan
# por nombre y calidad como el resto de Lista 2.
EXTERNAL_DASH_TAIL_CHANNEL_IDS = frozenset({"MNBSport.mn@DirectDASH"})
# TVN y Meganoticias son resolutores gestionados por la aplicacion: la lista
# conserva sus masters oficiales y VibeM3U obtiene la autorizacion al abrir el
# canal. Solo TvVoo y Highfly se renuevan desde Actions porque entregan fuentes
# efimeras para reproductores externos.
DYNAMIC_RESOLVER_ENGINES = frozenset({"tvvoo", "highfly"})
# Los enlaces resueltos de TvVoo/Highfly son efimeros o pueden cambiar de
# nodo. Esta ventana solo evita repetir una renovacion si se lanza otra corrida
# poco despues de una validacion correcta; no sustituye la renovacion normal de
# las ventanas de seis horas.
RESOLVER_VALIDATION_TTL = {
    "tvvoo": timedelta(minutes=30),
    "highfly": timedelta(minutes=30),
}
RESOLVER_ATTRIBUTE_NAMES = (
    "x-resolver",
    "x-resolver-endpoint",
    "x-resolver-ids",
    "x-resolver-id",
    "x-resolver-manifest",
    "x-resolver-refresh",
    "x-resolver-recipe",
)
# 2026-11-06: el addon gratis de Highfly exige un código por dispositivo (se saca una vez en
# /configure; sin él responde «Please reinstall the addon»). El usuario decidió publicarlo en la
# lista («es de la instancia free, no veo la necesidad de dejarlo como secreto») para que ninguna
# TV tenga que pegarlo. Si Highfly lo bloquea, se saca otro en /configure y se cambia aquí.
# 2026-12-05: el usuario pasó un código nuevo (también en las M3U, overrides y resolver-catalog).
# 2026-12-13: Highfly bloqueó ese código (papacito entrega en bucle el video «This stream could
# not be verified»), muy probablemente porque el runner lo usaba cada 30 min desde IP de GitHub y
# además se publicaban URL firmadas con él. Código nuevo SOLO para las TV.
HIGHFLY_MANIFEST_URL = (
    "https://sports.highfly.to/"
    "5f7381e4-5b0f-428a-83a9-7763f625e321.58af5eec92638265/manifest.json"
)
# El runner NUNCA pregunta con el código de las TV. Desde 2026-12-13 tampoco consulta la señal
# (la app lo hace al reproducir); este código viejo ya bloqueado queda solo para herramientas.
HIGHFLY_RUNNER_MANIFEST_URL = (
    "https://sports.highfly.to/"
    "2b4b3dc8-18d2-422f-a9f4-844792cb8017.654e49a7cde18e6d/manifest.json"
)
# Señal de cada hoja, preguntada con un código (2026-12-05): la API pública
# (sin código) responde «Please reinstall the addon» y hacía ver todo «sin señal».
HIGHFLY_STREAM_API_TEMPLATE = (
    HIGHFLY_RUNNER_MANIFEST_URL.rsplit("/", 1)[0] + "/stream/sport/leaf:{slug}.json"
)
# El manifiesto público sigue respondiendo y sirve solo para saber si el servicio está arriba.
HIGHFLY_PUBLIC_MANIFEST_URL = "https://sports.highfly.to/manifest.json"
HIGHFLY_RESOLVER_CHANNELS = {
    # Fallbacks de hoja publicados por el catalogo actual. El mapa se
    # refresca desde sports_live.json cuando hay red, pero estos valores
    # permiten resolver aun si el catalogo publico esta caido. Sky Sports F1
    # es Highfly; sus alias TvVoo viven aparte en x-tvvoo-aliases para que una
    # seleccion TvVoo de F1 encuentre la misma fila sin mezclar resolutores.
    # Actualizados 2026-10-15 (Highfly renombró las hojas); highfly_live.py los mantiene
    # al día en el layout en cada corrida.
    "SkySportsF1.uk": "now-344343",
    # 4K de Highfly: canal propio (Premium); su respaldo gratuito es la hoja FHD.
    "SkySportsF1UHD.uk": "now-4344344",
    "SkySportsMainEventUHD.uk": "now-sky-sports-main-event",
    "SkySportsPremierLeague.uk": "now-4994949494",
    "SkySportsTennis.uk": "now-s34434",
    # TNT Sports 1 y 2 en Highfly (2026-10-24, pedido del usuario: Highfly principal y su
    # TvVoo de respaldo).
    "TNTSports1.uk": "uk434344",
    "TNTSports2.uk": "uk-tnt4343443",
}


# Highfly cambia los slugs de las hojas cuando rota su catalogo. Esta memoria
# vive solo durante la corrida: el identificador canonico del canal no cambia
# y nunca se escribe una URL de sesion dentro del catalogo de resolutores.
HIGHFLY_RUNTIME_RESOLVER_CHANNELS: dict[str, str] = {}
# Varias hojas pueden describir el mismo canal con distinta calidad. Este mapa
# solo agrupa candidatos por nombre normalizado para renovar una hoja caida;
# nunca crea identidad, EPG ni logo.
HIGHFLY_RUNTIME_VARIANTS: dict[str, list[str]] = {}

TEST_GROUP_PREFIX = "PRUEBA - "
# Nombre corto mostrado por el reproductor -> nombre canonico que usa el
# actualizador. El tvg-id y la fuente de XITE no cambian.
DISPLAY_NAME_ALIASES = {
    "XITE Hits": "XITE Hits Germany",
}

# Exclusiones permanentes solicitadas para no volver a publicar señales que ya
# no forman parte de la selección. Las reglas por nombre también cubren una
# futura entrada equivalente aunque cambie su tvg-id.
PERMANENTLY_REMOVED_CHANNEL_NAME_PATTERNS = (
    re.compile(r"\bbloomberg\s+tv\b", re.IGNORECASE),
    re.compile(r"\bcnn\s+polonia\b", re.IGNORECASE),
    re.compile(r"\btrt\b", re.IGNORECASE),
    re.compile(r"\bdazn\s+fast\b", re.IGNORECASE),
    re.compile(r"\brmc\b", re.IGNORECASE),
    re.compile(r"\breuters\b", re.IGNORECASE),
    re.compile(r"\bstingray\s+(?:d)?jazz\b", re.IGNORECASE),
    re.compile(r"\bsky\s+sport(?:s)?\b.*\bdirecto\b", re.IGNORECASE),
    re.compile(r"\bturqu(?:ía|ia)\b", re.IGNORECASE),
    re.compile(r"\bbalcanes\b", re.IGNORECASE),
)
PERMANENTLY_REMOVED_CHANNEL_IDS = frozenset(
    {
        "BloombergTV.us",
        "TRTWorld.tr",
        "Vavoo.it.BLOOMBERGTV@TvVoo",
        "Vavoo.pl.CNN@TvVoo",
        "Vavoo.tr.TRTWORLD@TvVoo",
        "DAZNFastPlus.de@TvVoo",
        "Vavoo.fr.RMCSPORT3@TvVoo",
        "ReutersTV.us",
        "StingrayDJAZZ.ca",
        "Vavoo.nl.STINGRAYDJAZZ@TvVoo",
        "MTVClassic.us",
        "SkySportsF1.uk@Direct",
        "SkySportF1.it@Direct",
        "SkySportsAction.uk@Direct",
        "SkySportsCricket.uk@Direct",
        "SkySportsFootball.ie@Direct",
        "SkySportsMainEvent.ie@Direct",
        "SkySportsNews.uk@Direct",
        "SkySportsNFL.uk@Direct",
        "SkySportAustria1.at@Direct",
        "SkySportBasket.it@Direct",
        "SkySportTopEvent.de@Direct",
        "Vavoo.tr.EUROSPORT1@TvVoo",
        "Vavoo.tr.BEINSPORTS1@TvVoo",
        "Vavoo.tr.NBATV@TvVoo",
        "Vavoo.bk.ARENASPORT1@TvVoo",
        "Vavoo.bk.EUROSPORT1@TvVoo",
        "RumbaTV.co@SD",
        "AMCLatinAmerica.us@Panregional",
        "Cinecanal.us@South",
        "FXLatinAmerica.us@Panregional",
        "PasionesLatinAmerica.us@SD",
        "StarChannelLatinAmerica.us@Panregional",
        "StudioUniversalLatinAmerica.us@Panregional",
        "AELatinAmerica.us@Panregional",
        "DePeliculaLatinAmerica.mx@SD",
        "TNTNovelas.us@Panregional",
        "AMCenEspanol.us@SD",
        "ComedyCentralenEspanol.us@SD",
        "ComedyCentralLatinAmerica.us@Panregional",
        "DisneyChannelLatinAmerica.ar@Panregional",
        "LasEstrellasLatinAmerica.mx@SD",
        "LifetimeLatinAmerica.us@Panregional",
        "UnivisionLatinAmerica.mx@Panregional",
        "UniversalTVLatinAmerica.us@Panregional",
        "PlutoTVNovelas.us@LatAm",
        "AztecaInternacional.mx@SD",
        "CanalRCN.co@SD",
        "CaracolTV.co@SD",
        "HistoriaYVida.es@SD",
        "NationalGeographic.mx@SD",
        "NickelodeonLatinAmerica.us@Panregional",
        "TelefeInternacional.ar@SD",
        "TelemundoInternacional.us@South",
        "PlutoTVDocumentales.us@LatAm",
        "Docu.cl@SD",
        "ARTV.cl@SD",
        "NationalGeographicLatinAmerica.us@Panregional",
        "HistoryLatinAmerica.us@Panregional",
        "ZonaLatina.cl@SD",
        "Canal13.cl@Direct187",
        "T13EnVivo.cl@DPS",
        "TVN.cl@Direct38b",
        "TVN.cl@Direct45",
    }
)

# Estas entradas fueron retiradas del catalogo activo, pero se restauran como
# candidatos de investigacion exclusivamente en la lista externa (catalogo
# 2). No forman parte de la membresia manual de ``m3u.m3u``. La excepcion es
# deliberada: sin ella, el saneamiento de exclusiones permanentes las
# volveria a borrar en el siguiente run.
RESTORED_EXTERNAL_CHANNEL_NAMES = frozenset(
    {
        "Al Jazeera English MENA",
        "Arena Sport 1 Albania",
        "Arena Sport 1 Balcanes",
        "Bloomberg TV Italia",
        "CNN Polonia",
        "DAZN 1 France",
        "DAZN 1 Germany",
        "DAZN 2",
        "DAZN FAST+",
        "ESPN 3",
        "Eleven Sports 1",
        "Eleven Sports 2",
        "Eurosport 1 Balcanes",
        "Eurosport 1 Turquía",
        "MTV 00s MENA",
        "NBA TV Turquía",
        "RMC Sport 1",
        "RMC Sport 2",
        "RMC Sport 3 Francia",
        "RT France",
        "Sky Sports Action",
        "Sky Sports Cricket",
        "Sky Sports Racing",
        "Stingray DJAZZ Países Bajos",
        "TRT World Turquía",
        "beIN Sports 1 Turquía",
    }
)
RESTORED_EXTERNAL_CHANNEL_IDS = frozenset(
    {
        "Vavoo.ar.ALJAZEERAEN@TvVoo",
        "Vavoo.al.ARENASPORT1@TvVoo",
        "Vavoo.bk.ARENASPORT1@TvVoo",
        "Vavoo.it.BLOOMBERGTV@TvVoo",
        "Vavoo.pl.CNN@TvVoo",
        "DAZN1.fr@TvVoo",
        "DAZN1.de@TvVoo",
        "DAZN2.de@TvVoo",
        "DAZNFastPlus.de@TvVoo",
        "ESPN3.ar@TvVoo",
        "ElevenSports1.pt@TvVoo",
        "ElevenSports2.pt@TvVoo",
        "Vavoo.bk.EUROSPORT1@TvVoo",
        "Vavoo.tr.EUROSPORT1@TvVoo",
        "Vavoo.ar.MTV00S@TvVoo",
        "Vavoo.tr.NBATV@TvVoo",
        "RMCSport1.fr@TvVoo",
        "RMCSport2.fr@TvVoo",
        "Vavoo.fr.RMCSPORT3@TvVoo",
        "RTFrance.fr@TvVoo",
        "SkySportsAction.uk@TvVoo",
        "SkySportsCricket.uk@TvVoo",
        "SkySportsRacing.uk",
        "Vavoo.nl.STINGRAYDJAZZ@TvVoo",
        "Vavoo.tr.TRTWORLD@TvVoo",
        "Vavoo.tr.BEINSPORTS1@TvVoo",
    }
)

# TvVoo responde para estas dos senales, pero no se encontro una parrilla
# XMLTV propia ni una fuente de terceros que identifique el canal exacto.
# Se publican en la lista principal sin inventar programas de continuidad.
NO_EPG_CHANNEL_IDS = {
    "DAZNFastPlus.de@TvVoo",
    # Canales recuperados con HLS verificable, pero sin una fuente XMLTV que
    # identifique exactamente la senal. Se publican sin inventar continuidad.
    "1763",
    "ReutersTV.us",
    "Eurosport2.uk@TvVoo",
    "DAZNLigue1Live1.fr@TvVoo",
    "DAZNLigue1Live2.fr@TvVoo",
    "DAZNLigue1Live3.fr@TvVoo",
    "DAZNLigue1Live4.fr@TvVoo",
    "DAZN6.pt@TvVoo",
    # EPGShare conserva la identidad MCM.fr, pero actualmente no publica
    # bloques vigentes para la señal. No se inventa continuidad.
    "MCM.fr@TvVoo",
}
# Estas señales nuevas se publican como pruebas por región. La fuente no
# entregó una asociación XMLTV exacta y no se inventa una parrilla genérica.
NO_EPG_CHANNEL_IDS.update({
    "Vavoo.uk.BBCTWO@TvVoo",
    "Vavoo.uk.BBCFOUR@TvVoo",
    "Vavoo.uk.BBCWORLDNEWS@TvVoo",
    "Vavoo.uk.SKYSPORTSF1@TvVoo",
    "Vavoo.uk.TNTSPORTS2@TvVoo",
    "Vavoo.uk.4MUSIC@TvVoo",
    "Vavoo.it.BLOOMBERGTV@TvVoo",
    "Vavoo.it.EUROSPORT1@TvVoo",
    "Vavoo.it.SKYSPORTF1@TvVoo",
    "Vavoo.it.SKYSPORTTENNIS@TvVoo",
    "Vavoo.fr.MEZZOLIVE@TvVoo",
    "Vavoo.fr.STINGRAYCLASSICA@TvVoo",
    "Vavoo.fr.TRACEAFRICA@TvVoo",
    "Vavoo.fr.RMCSPORT3@TvVoo",
    "Vavoo.de.RTDE@TvVoo",
    "Vavoo.de.XITE@TvVoo",
    "Vavoo.pt.SPORTTV3@TvVoo",
    "Vavoo.pt.ELEVENSPORT3@TvVoo",
    "Vavoo.pt.EUROSPORT1@TvVoo",
    "Vavoo.pt.MTVPORTUGAL@TvVoo",
    "Vavoo.pt.STINGRAYICONCERTS@TvVoo",
    "Vavoo.es.DAZN4@TvVoo",
    "Vavoo.es.EUROSPORT1@TvVoo",
    "Vavoo.pl.BBCEARTH@TvVoo",
    "Vavoo.pl.CNN@TvVoo",
    "Vavoo.pl.EUROSPORT3@TvVoo",
    "Vavoo.nl.ESPN1@TvVoo",
    "Vavoo.nl.FOXSPORTS1@TvVoo",
    "Vavoo.nl.XITEROCK@TvVoo",
    "Vavoo.nl.STINGRAYDJAZZ@TvVoo",
    "Vavoo.tr.EUROSPORT1@TvVoo",
    "Vavoo.tr.TRTWORLD@TvVoo",
    "Vavoo.tr.BEINSPORTS1@TvVoo",
    "Vavoo.tr.NBATV@TvVoo",
    "Vavoo.bk.ARENASPORT1@TvVoo",
    "Vavoo.bk.EUROSPORT1@TvVoo",
    "Vavoo.ru.RTDOCUMENTARY@TvVoo",
    "Vavoo.ro.DIGISPORT1@TvVoo",
    "Vavoo.bg.MAXSPORT1@TvVoo",
    "Vavoo.bg.STINGRAYICONCERTS@TvVoo",
    "Vavoo.al.SUPERSPORT1@TvVoo",
    "Vavoo.ar.BEINSPORTS1@TvVoo",
})
NO_EPG_CHANNEL_IDS.difference_update(PERMANENTLY_REMOVED_CHANNEL_IDS)
# Estas señales sí tienen fuentes de programación preferidas, pero pueden
# quedar temporalmente sin bloques. En ese caso se publica "sin guía" en vez
# de inventar continuidad o bloquear toda la actualización. Se vuelven a
# consultar normalmente en cada ejecución.
OPTIONAL_EPG_CHANNEL_IDS: set[str] = set()
# Canales cuya parrilla de Claro Video coincide en horario con la fuente principal y
# se usa como respaldo de horario (no solo sinopsis). TVN3 (2026-10-13): Zapping solo
# publica el programa actual y los siguientes; Claro trae la semana con los mismos
# horarios (verificado: Aquelarre 19:00, ¿Dónde está Elisa? 20:00, Mea Culpa 21:00).
# TVN3 deja de ser opcional: si se queda sin guía, se informa como pendiente.
# Excepción cerrada: TVN3 (2026-10-13, respaldo tras Zapping), ETC TV
# (2026-10-18, fuente principal verificada con fotogramas del stream) y Sony
# Movies #55 (2026-10-21, Claro Argentina; ver CLARO_REGION_CHANNELS).
CLARO_SCHEDULE_FALLBACK_IDS = frozenset({
    "1437",
    "PublicDirect.3ba5922c6040fadb816835b1",
    "PublicDirect.376c74e4d0452f743fd2c811",
})
NHK_MASTER_URL = "https://masterpl.hls.nhkworld.jp/hls/w/live/smarttv.m3u8"
# EPGShare01 no entregó una parrilla actual para estas pruebas; se mantienen
# sin guía en vez de rellenarlas con continuidad genérica.
NO_EPG_CHANNEL_IDS.difference_update({
    "Vavoo.uk.BBCTWO@TvVoo",
    "Vavoo.uk.BBCFOUR@TvVoo",
    "Vavoo.uk.TNTSPORTS2@TvVoo",
    "Vavoo.it.BLOOMBERGTV@TvVoo",
    "Vavoo.it.EUROSPORT1@TvVoo",
    "Vavoo.it.SKYSPORTF1@TvVoo",
    "Vavoo.it.SKYSPORTTENNIS@TvVoo",
    "Vavoo.it.SKYSPORTGOLF@TvVoo",
    "Vavoo.fr.MEZZOLIVE@TvVoo",
    "Vavoo.fr.RMCSPORT3@TvVoo",
    "Vavoo.pt.SPORTTV3@TvVoo",
    "Vavoo.pt.ELEVENSPORT3@TvVoo",
    "Vavoo.pt.EUROSPORT1@TvVoo",
    "Vavoo.pt.MTVPORTUGAL@TvVoo",
    "Vavoo.pt.STINGRAYICONCERTS@TvVoo",
    "Vavoo.es.DAZN4@TvVoo",
    "Vavoo.es.EUROSPORT1@TvVoo",
    "Vavoo.pl.BBCEARTH@TvVoo",
    "Vavoo.pl.CNN@TvVoo",
    "Vavoo.pl.MTVPOLSKA@TvVoo",
    "Vavoo.nl.ESPN1@TvVoo",
    "Vavoo.nl.STINGRAYDJAZZ@TvVoo",
    "Vavoo.tr.EUROSPORT1@TvVoo",
})
EPG_ALLOWED_EMPTY_IDS = NO_EPG_CHANNEL_IDS | OPTIONAL_EPG_CHANNEL_IDS
NHK_WORLD_LIVE_PAGE = "https://www3.nhk.or.jp/nhkworld/en/live_tv/"
NHK_WORLD_EPG_BASE_URL = "https://masterpl.hls.nhkworld.jp/epg/w"
NHK_OFFICIAL_EPG_SOURCE = "nhk-world-oficial"
RT_SPANISH_OFFICIAL_EPG_SOURCE = "rt-espanol-oficial"
RT_SPANISH_CHANNEL_ID = "PublicDirect.7ccea0e282204a1c47420f10"
FRANCE24_ES_1080_URL = (
    "https://live.france24.com/hls/live/2037220/F24_ES_HI_HLS/master_5000.m3u8"
)
# EPGShare es un agregador de respaldo. Se usa el feed FreeEPG de Guatemala
# solo para las cinco identidades GUA confirmadas. Las fuentes oficiales
# especificas se incorporan en refresh_epg y tienen prioridad.
EPG_SOURCES = {
    "cl": "https://epgshare01.online/epgshare01/epg_ripper_CL1.xml.gz",
    "es": "https://epgshare01.online/epgshare01/epg_ripper_ES1.xml.gz",
    "mx1": "https://epgshare01.online/epgshare01/epg_ripper_MX1.xml.gz",
    "fr": "https://epgshare01.online/epgshare01/epg_ripper_FR1.xml.gz",
    "de": "https://epgshare01.online/epgshare01/epg_ripper_DE1.xml.gz",
    "uk1": "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
    "ar1": "https://epgshare01.online/epgshare01/epg_ripper_AR1.xml.gz",
    "uy1": "https://epgshare01.online/epgshare01/epg_ripper_UY1.xml.gz",
    # DSports andino (Colombia): coincide con las señales 118 y 120 (cuadros 2026-10-06).
    "co1": "https://epgshare01.online/epgshare01/epg_ripper_CO1.xml.gz",
    # ESPN 4 del feed Norte (México/Centroamérica): coincide con el 69 (cuadros 2026-10-06).
    "pa1": "https://epgshare01.online/epgshare01/epg_ripper_PA1.xml.gz",
    # Warner Venezuela (2026-12-25): el horario medido en pantalla solo aparece en SV1.
    "sv1": "https://epgshare01.online/epgshare01/epg_ripper_SV1.xml.gz",
    # FreeEPG Guatemala: solo se mapean identidades con sufijo GUA confirmado.
    "gt": "https://free-epg.de/api/epg/gt.xml.gz",
    "pt1": "https://epgshare01.online/epgshare01/epg_ripper_PT1.xml.gz",
    "nz1": "https://epgshare01.online/epgshare01/epg_ripper_NZ1.xml.gz",
    "us2": "https://epgshare01.online/epgshare01/epg_ripper_US2.xml.gz",
    "pl": "https://epgshare01.online/epgshare01/epg_ripper_PL1.xml.gz",
    "lv": "https://epgshare01.online/epgshare01/epg_ripper_LV1.xml.gz",
    "nl": "https://epgshare01.online/epgshare01/epg_ripper_NL1.xml.gz",
    # PLEX1 cubre los canales FAST de BBC, Bloomberg, CBS, Qello, Stingray y
    # XITE. Las fuentes por pais completan noticias internacionales que no
    # aparecen en PLEX1, sin descargar el ALL_SOURCES de mas de 200 MB.
    "plex1": "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
    "tr1": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "it1": "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
    # Music Box Hits y Classic de Lista 1 (2026-11-08): EPGShare CZ1 trae su parrilla.
    "cz1": "https://epgshare01.online/epgshare01/epg_ripper_CZ1.xml.gz",
    # RT News y RT Documentary (2026-12-26): la parrilla en inglés solo viene completa en RS1.
    "rs1": "https://epgshare01.online/epgshare01/epg_ripper_RS1.xml.gz",
    # PlutoTV es la fuente de parrilla real para los canales lineales Pluto
    # usados por MTV. No se generan bloques de continuidad para esos IDs.
    "pluto": "https://i.mjh.nz/PlutoTV/all.xml.gz",
    # Segundas fuentes comprobadas (2026-11-29): misma parrilla que la principal en las 24 h
    # comparadas (inicios ±5 min y títulos). Ver EPG_EXTRA_BACKUP_CHANNELS.
    "tr3": "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
    "kr1": "https://epgshare01.online/epgshare01/epg_ripper_KR1.xml.gz",
    "gr1": "https://epgshare01.online/epgshare01/epg_ripper_GR1.xml.gz",
}
# Guías FAST de i.mjh.nz (parte «fast», cada 2 h: Samsung TV Plus publica ~7 h hacia
# adelante). Van aparte de EPGShare para que una caída de uno no deje sin guía al otro.
FAST_EPG_PART = "fast"
FAST_EPG_SOURCES = {
    "samsung": "https://i.mjh.nz/SamsungTVPlus/all.xml.gz",
    "roku": "https://i.mjh.nz/Roku/all.xml.gz",
    "plex-mjh": "https://i.mjh.nz/Plex/all.xml.gz",
}
CANAL13_MAIN_EPG_SOURCE = "canal13-abierto-oficial"
CANAL13_MAIN_EPG_URL = (
    "https://www.13.cl/sites/default/files/tools/epg-canal13.json"
)
CANAL13_13GO_EPG_SOURCE = "canal13-13go-oficial"
CANAL13_13GO_EPG_URLS = {
    "13Cultura.cl@DPS": "https://cdn.rudo.video/assets/canal-13/playlists/13cultura/epg.json",
    "13Kids.cl": "https://cdn.rudo.video/assets/canal-13/playlists/13kids/epg.json",
}
SKY_OFFICIAL_EPG_SOURCE = "sky-oficial"
SKY_OFFICIAL_EPG_SCHEDULE_URL = "https://awk.epgsky.com/hawk/linear/schedule"
SKY_OFFICIAL_EPG_CHANNELS = {
    "SkySportsMix.uk@TvVoo": "4091",
    "SkySportsNews.uk@TvVoo": "1340",
    # 2026-10-24: EPGShare UK1 dejó de traer futuro. Guía oficial de Sky UK (sid de
    # /hawk/linear/services/4101/1). Los UHD de Highfly son la misma señal que el HD.
    "SkySportsMainEvent.uk@TvVoo": "4002",
    "SkySportsMainEventUHD.uk": "4002",
    "SkySportsPremierLeague.uk": "4010",
    "SkySportsF1.uk": "3835",
    "SkySportsF1UHD.uk": "3835",
    "SkySportsTennis.uk": "1284",
    "TNTSports1.uk": "3625",
    "TNTSports2.uk": "3627",
    "TNTSports3.uk@TvVoo": "3629",
    "Vavoo.uk.TNTSPORTS4@TvVoo": "4040",
    "SkySportsRacing.uk": "4032",
    # FRANCE 24 HD de Sky UK es la señal en inglés.
    "France24.fr@English": "1121",
}
AUTENTIC_HISTORY_EPG_SOURCE = "autentic-history-oficial"
AUTENTIC_HISTORY_PAGE = "https://watch.whaletvplus.com/"
AUTENTIC_HISTORY_CHANNEL_ID = "931186243466302968"
FRANCE24_ENGLISH_EPG_CHANNEL_ID = "France24.fr@English"
FRANCE24_ENGLISH_MARKER = re.compile(r"\s*\(\s*EN\s*\)\s*", re.IGNORECASE)
EPG_PROGRAMME_SOURCES = {
    "0104": ("cl", "Canal.TVN.(Chile).cl"),
    "0105": ("cl", "Canal.Mega.(Chile).cl"),
    "0106": ("cl", "Canal.Chilevisi\u00f3n.(CHV).cl"),
    "0107": ("cl", "Canal.13.de.Chile.cl"),
    "0201": ("cl", "Canal.24.Horas.(Chile).cl"),
    "France24.fr": ("fr", "France.24.Espanol.fr"),
    "EuronewsSpanish.fr": ("es", "Euronews.es"),
    "AlJazeera.qa": ("es", "Al.Jazeera.English.es"),
    "TelehitMusica.mx@SD": ("mx1", "Canal.Telehit.Música.mx"),
    "TVChile.cl": ("cl", "TV.Chile.cl"),
    "ArirangTV.kr": ("pl", "Arirang.TV.pl"),
    "XITEHits.nl@Germany": ("plex1", "plex.tv.XITE.Hits.plex"),
    # LV solo publica bloques "TV programma nav pieejama". Se conserva una
    # parrilla real DW-TV como respaldo; la página oficial de DW tiene
    # prioridad durante cada actualización.
    "DWEnglish.de": ("fr", "DW-TV.fr"),
    "France24.fr@English": ("fr", "France.24.Anglais.fr"),
    # Feed andino de DSports: comparado con cuadros de la señal el 2026-10-06 20:34
    # («Messi en la selección argentina» y «Supercopa 2023: River vs. Talleres»).
    "DSports.us@Direct15": ("co1", "DSPORTS.(COL).(DTSC).co"),
    "DSports2.us@Direct187": ("co1", "DSPORTS.2.HD(DTV2HD).co"),
    # El 69 es ESPN 4 Norte (barra con horarios MÉX/PAN). Comparado con dos cuadros el
    # 2026-10-06: NFL a las 20:45 y «Southern Miss vs. Troy» a las 21:09, igual que la guía.
    "ESPN4.br@Direct181": ("pa1", "Canal.ESPN.4.(Panamá).pa"),
    "TyCSports.ar": ("ar1", "Canal.TyC.Sports.ar"),
    "SkySportsF1.uk": ("uk1", "SkySp.F1.HD.uk"),
    "SkySportsF1UHD.uk": ("uk1", "SkySp.F1.HD.uk"),
    "SkySportsMainEventUHD.uk": ("uk1", "SkySpMainEvHD.uk"),
    "SkySportsPremierLeague.uk": ("uk1", "SkySp.PL.HD.uk"),
    "SkySportsTennis.uk": ("uk1", "SkySp.Tennis.HD.uk"),
    "TNTSports1.uk": ("uk1", "TNT.Sports.1.HD.uk"),
    "TNTSports2.uk": ("uk1", "TNT.Sports.2.HD.uk"),
    "SkySportsMix.uk@TvVoo": (SKY_OFFICIAL_EPG_SOURCE, "4091"),
    "SkySportsNews.uk@TvVoo": (SKY_OFFICIAL_EPG_SOURCE, "1340"),
    "PremierSports1.ie": ("uk1", "Premier.Sports.1.HD.uk"),
    "PremierSports2.ie": ("uk1", "Premier.Sports.2.HD.uk"),
    "RealWild.us": ("plex1", "plex.tv.Real.Wild.plex"),
    "XITENuevoLatino.us": ("plex1", "plex.tv.XITE.Nuevo.Latino.plex"),
    "XITESiempreLatino.us": ("plex1", "plex.tv.XITE.Siempre.Latino.plex"),
    "MTVBiggestPop.us": ("pluto", "6047fabfce6e8e00070bcc9f"),
    "MTVSpankinNew.us": ("pluto", "6541010f770cf1000866be98"),
    "MTVFlowLatino.us": ("pluto", "62b218fc511d4b00070ddc0c"),
    "SkySportsMainEvent.uk@TvVoo": ("uk1", "SkySpMainEvHD.uk"),
    "SkySportsArena.uk@TvVoo": ("uk1", "SkySp+.uk"),
    "TNTSports3.uk@TvVoo": ("uk1", "TNT.Sports.3.HD.uk"),
    "CNN.us@TvVoo": ("uk1", "CNN.HD.uk"),
    "Eurosport1.fr@TvVoo": ("fr", "Eurosport.1.fr"),
    "MTVHits.fr@TvVoo": ("nz1", "MTV.Hits.nz"),
    "M6Music.fr@TvVoo": ("fr", "M6.Music.fr"),
    "TraceUrban.fr@TvVoo": ("fr", "Trace.Urban.fr"),
    "SportTV1.pt@TvVoo": ("pt1", "SPORT.TV1.HD.pt"),
    "SportTV2.pt@TvVoo": ("pt1", "SPORT.TV2.HD.pt"),
    "SkySportsFootball.uk@TvVoo": ("uk1", "Sky.Sports.Football.HD.uk"),
    "SkySportsNFL.uk@TvVoo": ("uk1", "Sky.Sports.NFL.uk"),
    "Eurosport2.es@TvVoo": ("es", "Eurosport.2.es"),
    "DAZN2.es@TvVoo": ("es", "DAZN.2.es"),
    "Eurosport2.de@TvVoo": ("de", "Eurosport.2.de"),
    "DAZN3.es@TvVoo": ("es", "DAZN.3.es"),
    "DAZNLaliga1.es@TvVoo": ("es", "DAZN.LaLiga.es"),
    "DAZNLaliga2.es@TvVoo": ("es", "DAZN.LaLiga.2.es"),
    "DAZN1.pt@TvVoo": ("pt1", "DAZN.1.pt"),
    "DAZN2.pt@TvVoo": ("pt1", "DAZN.2.pt"),
    "DAZN3.pt@TvVoo": ("pt1", "DAZN.3.pt"),
    "DAZN4.pt@TvVoo": ("pt1", "DAZN.4.pt"),
    "DAZN5.pt@TvVoo": ("pt1", "DAZN.5.pt"),
    "DAZN1.it@TvVoo": ("it1", "DAZN.1.it.it"),
    "Eurosport2.it@TvVoo": ("it1", "Eurosport.2.Italia.it"),
    "SkySport24.it@TvVoo": ("it1", "Sky.Sport.24.it"),
    "SkySportCalcio.it@TvVoo": ("it1", "Sky.Sport.Calcio.it"),
    "SkySportMax.it@TvVoo": ("it1", "Sky.Sport.Max.it"),
    "SkySportMotoGP.it@TvVoo": ("it1", "Sky.Sport.MotoGP.it"),
    "SkySportNBA.it@TvVoo": ("it1", "Sky.Sport.NBA.it"),
    "SkySportUno.it@TvVoo": ("it1", "Sky.Sport.Uno.it"),
    "TNTSports1.uk@TvVoo": ("uk1", "TNT.Sports.1.HD.uk"),
    "NRJHits.fr@TvVoo": ("fr", "NRJ.Hits.fr"),
    "MCM.fr@TvVoo": ("fr", "MCM.fr"),
    "DAZNF1.es@TvVoo": ("es", "DAZN.F1.es"),
    "SportTV4.pt@TvVoo": ("pt1", "SPORT.TV4.HD.pt"),
    "SportTV5.pt@TvVoo": ("pt1", "SPORT.TV5.HD.pt"),
    "SkySportF1.de@TvVoo": ("de", "Sky.Sport.F1.de"),
    "SkySportGolf.de@TvVoo": ("de", "Sky.Sport.Golf.de"),
    "SkySportTennis.de@TvVoo": ("de", "Sky.Sport.Tennis.de"),
    "SkySportPremierLeague.de@TvVoo": (
        "de",
        "Sky.Sport.Premier.League.de",
    ),
    "Eurosport1.de@TvVoo": ("de", "Eurosport.1.de"),
    "13Cultura.cl@DPS": (CANAL13_13GO_EPG_SOURCE, "13cultura"),
    "13Kids.cl": (CANAL13_13GO_EPG_SOURCE, "13kids"),
    "AutenticHistory.de": (
        AUTENTIC_HISTORY_EPG_SOURCE,
        AUTENTIC_HISTORY_CHANNEL_ID,
    ),
    # Canales directos internacionales en español descubiertos en IPTV-org.
    # Se usa la asociación chilena de EPGShare cuando existe; si una fuente
    # no entrega bloques para el ID exacto, build_epg conserva continuidad
    # técnica sin bloquear la publicación del catálogo completo.
    "Cinecanal.us@South": ("cl", "Canal.Cinecanal.(Chile).cl"),
    "FXLatinAmerica.us@Panregional": ("cl", "Canal.FX.(Chile).cl"),
    "NationalGeographicLatinAmerica.us@Panregional": (
        "cl",
        "Canal.National.Geographic.(Chile).cl",
    ),
    "PasionesLatinAmerica.us@SD": (
        "cl",
        "Canal.Pasiones.(Latinoamérica).cl",
    ),
    "StarChannelLatinAmerica.us@Panregional": (
        "cl",
        "Canal.Star.Channel.(Chile).cl",
    ),
    "HistoryLatinAmerica.us@Panregional": (
        "cl",
        "Canal.History.(Chile).cl",
    ),
    "History2LatinAmerica.us@Panregional": (
        "cl",
        "Canal.History.2.(Chile).cl",
    ),
    "ZonaLatina.cl@SD": ("cl", "Canal.Zona.Latina.cl"),
    "TNTNovelas.us@Panregional": (
        "cl",
        "Canal.TNT.Novelas.(Chile).cl",
    ),
    "AELatinAmerica.us@Panregional": ("cl", "Canal.A&E.(Chile).cl"),
    "DePeliculaLatinAmerica.mx@SD": ("us2", "De.Pelicula.us2"),
    # 2026-12-02: ESPN 8 The Ocho (EE. UU.) en EPGShare US2; comprobado con fotograma de la señal.
    "ESPN8TheOcho.us@Cloudfront": ("us2", "ESPN8.The.Ocho.us2"),
    # Nuevas señales internacionales y Pluto descubiertas en IPTV-org.
    # Solo se asocian fuentes XMLTV cuando el ID de origen fue comprobado;
    # las restantes conservan la continuidad técnica explícita.
    "ComedyCentralenEspanol.us@SD": ("pluto", "5cf96dad1652631e36d43320"),
    "ComedyCentralLatinAmerica.us@Panregional": ("us2", "Comedy.Central.HD.us2"),
    "DisneyChannelLatinAmerica.ar@Panregional": ("us2", "Disney.Channel.HD.us2"),
    "CaracolTV.co@SD": ("us2", "CARACOL.INTERNATIONAL.us2"),
    "LifetimeLatinAmerica.us@Panregional": ("us2", "Lifetime.HD.us2"),
    "NationalGeographic.mx@SD": ("us2", "National.Geographic.HD.us2"),
    "NickelodeonLatinAmerica.us@Panregional": ("us2", "Nickelodeon.HD.us2"),
    "TelefeInternacional.ar@SD": ("us2", "Telefe.Internacional.us2"),
    "TelemundoInternacional.us@South": ("us2", "Telemundo.Satellite.Feed.us2"),
    "TVEInternacionalAmerica.es@HD": ("us2", "TVE.us2"),
    "UnivisionLatinAmerica.mx@Panregional": ("us2", "Univision.Network.HD.us2"),
    "HistoriaYVida.es@SD": ("pluto", "67517f923a61d40008c451f0"),
    "PlutoTVDocumentales.us@LatAm": ("pluto", "5ddc503ac7ef120009b101a2"),
    "PlutoTVNovelas.us@LatAm": ("pluto", "5dcde0cc2efd2700090b7ff4"),
    "Meganoticias.cl": ("tecnocentro", "LCH7159"),
    "0124": ("tecnocentro", "LCH6525"),
    "1153": ("tecnocentro", "LCH7017"),
    "45": ("tecnocentro", "LCH4087"),
    "M1.ua@SD": ("ukrainian-official", "M1.ua@SD"),
    "M2.ua@SD": ("ukrainian-official", "M2.ua@SD"),
    "BBCEarth.uk": ("plex1", "plex.tv.BBC.Earth.plex"),
    "BBCNews.uk": ("plex1", "plex.tv.BBC.News.(North.America).plex"),
    "BBCTravel.us": ("plex1", "plex.tv.BBC.Travel.plex"),
    "BloombergTV.us": ("plex1", "plex.tv.Bloomberg.TV.plex"),
    "BloombergOriginals.us": ("plex1", "plex.tv.Bloomberg.Originals.plex"),
    "CBSNews247.us": ("plex1", "plex.tv.CBS.News.24/7.plex"),
    "QelloConcertsbyStingray.ca": ("plex1", "plex.tv.Qello.Concerts.plex"),
    "StingrayClassica.ca": ("plex1", "plex.tv.Stingray.Classica.Stream.plex"),
    "StingrayDJAZZ.ca": ("plex1", "plex.tv.Stingray.DJAZZ.plex"),
    "XITE80sFlashback.us": ("plex1", "plex.tv.XITE.80s.Flashback.plex"),
    "XITE90sThrowback.us": ("plex1", "plex.tv.XITE.90s.Throwback.plex"),
    "XITERockxMetal.nl": ("plex1", "plex.tv.XITE.Rock.x.Metal.plex"),
    "XITEJustChill.nl": ("plex1", "plex.tv.XITE.Just.Chill.plex"),
    "TRTWorld.tr": ("tr1", "TRT.WORLD.HD.tr"),
}

# EPGShare01 entrega parrilla real para estas señales nuevas. Se asocia por
# el ID exacto de la fuente y no por coincidencia amplia del nombre visible.
EPG_PROGRAMME_SOURCES.update({
    "Vavoo.uk.BBCTWO@TvVoo": ("uk1", "BBC.Two.HD.uk"),
    "Vavoo.uk.BBCTHREE@TvVoo": ("uk1", "BBC.Three.HD.uk"),
    "Vavoo.uk.BBCFOUR@TvVoo": ("uk1", "BBC.Four.HD.uk"),
    "Vavoo.uk.TNTSPORTS2@TvVoo": ("uk1", "TNT.Sports.2.HD.uk"),
    "Vavoo.uk.TNTSPORTS4@TvVoo": ("uk1", "TNT.Sports.4.HD.uk"),
    "Vavoo.uk.TNTSPORTS5@TvVoo": ("uk1", "TNT.Sports.5.HD.uk"),
    # Directos de Lista 1 identificados por el usuario: «Win Sports [IP 181]»
    # es ESPN 3 Sur y «Win+ Fútbol [IP 181]» muestra ESPN 5 en español.
    # Verificado el 2026-10-06 UTC con Francia–Bélgica y luego Rumanía–Suecia:
    # ESPN.5.HD.uy coincide; [ESPN5SD].ESPN.5.uy trae programación brasileña.
    # No inferir la región por el sufijo SD/HD ni desplazar los horarios.
    "WinSports.co@Direct181": ("cl", "Canal.ESPN.3.(Chile).cl"),
    "WinPlusFutbol.co@Direct181": ("uy1", "ESPN.5.HD.uy"),
    # ESPN 2 Sur: foto del usuario el 2026-10-06 a las 18:20 Chile,
    # Tapia/Coello–Stupaczuk/Sanz. [ESP2LS] anuncia esa final de Rotterdam
    # 17:45–18:45 en su descripción de ESPN Compact; CL anuncia fútbol y
    # ESPN.2.HD.uy tenis. No confundir entradas ni desplazar horarios.
    "Vavoo.es.ESPN2@TvVoo": ("uy1", "[ESP2LS].ESPN.2.uy"),
    "Vavoo.ar.ESPN2@TvVoo": ("uy1", "[ESP2LS].ESPN.2.uy"),
    "Vavoo.it.BLOOMBERGTV@TvVoo": ("it1", "Bloomberg.it"),
    "Vavoo.it.EUROSPORT1@TvVoo": ("it1", "Eurosport.Italia.it"),
    "Vavoo.it.SKYSPORTF1@TvVoo": ("it1", "Sky.Sport.F1.it"),
    "Vavoo.it.SKYSPORTTENNIS@TvVoo": ("it1", "Sky.Sport.Tennis.it"),
    "Vavoo.de.SKYSPORT1@TvVoo": ("de", "Sky.Sport.1.de"),
    "Vavoo.de.SKYDOCUMENTARIES@TvVoo": ("de", "Sky.Documentaries.de"),
    "Vavoo.de.SKYNATURE@TvVoo": ("de", "Sky.Nature.de"),
    "Vavoo.de.HISTORY@TvVoo": ("de", "The.HISTORY.Channel.de"),
    "Vavoo.de.DELUXEMUSIC@TvVoo": ("de", "DELUXE.MUSIC.de"),
    "Vavoo.fr.MEZZOLIVE@TvVoo": ("fr", "Mezzo.Live.HD.fr"),
    "Vavoo.fr.RMCSPORT3@TvVoo": ("fr", "RMC.Sport.Live.3.fr"),
    "Vavoo.pt.SPORTTV3@TvVoo": ("pt1", "SPORT.TV3.HD.pt"),
    "Vavoo.pt.ELEVENSPORT3@TvVoo": ("pl", "Eleven.Sports.3.HD.pl"),
    "Vavoo.pt.EUROSPORT1@TvVoo": ("pt1", "Eurosport.1.HD.pt"),
    "Vavoo.pt.MTVPORTUGAL@TvVoo": ("pt1", "MTV.Portugal.HD.pt"),
    "Vavoo.pt.STINGRAYICONCERTS@TvVoo": ("pt1", "Stingray.iConcerts.HD.pt"),
    "Vavoo.es.DAZN4@TvVoo": ("es", "DAZN.4.es"),
    "Vavoo.es.EUROSPORT1@TvVoo": ("es", "Eurosport.1.es"),
    "Vavoo.es.DISCOVERYCHANNEL@TvVoo": ("es", "Discovery.Channel.es"),
    "Vavoo.pl.BBCEARTH@TvVoo": ("pl", "BBC.Earth.HD.pl"),
    "Vavoo.pl.CNN@TvVoo": ("pl", "CNN.pl"),
    "Vavoo.nl.ESPN1@TvVoo": ("nl", "ESPN.nl"),
    "Vavoo.nl.STINGRAYDJAZZ@TvVoo": ("nl", "Stingray.DJAZZ.nl"),
    "Vavoo.tr.EUROSPORT1@TvVoo": ("tr1", "EUROSPORT.1.HD.tr"),
})
EPG_PROGRAMME_SOURCES = {
    channel_id: source
    for channel_id, source in EPG_PROGRAMME_SOURCES.items()
    if channel_id not in PERMANENTLY_REMOVED_CHANNEL_IDS
    or channel_id in RESTORED_EXTERNAL_CHANNEL_IDS
}
# Guía Claro Video por familia de canales de Lista 2 (2026-10-24, pedido del usuario: una sola
# guía por canal, no una por cada copia). EPGShare dejó de traer futuro para la mayoría de los
# canales de pago latinoamericanos; Claro publica dos días por región. Cada familia (Warner,
# Fox, AXN…) apunta a un solo ``claro:<región>:<group_id>``: todas sus copias reciben la misma
# guía y epg-2.xml la guarda una vez (``data-guide-of``). Su EPGShare anterior queda de
# respaldo (``backup`` en epg-l2-map.json).
CLARO_GUIDE_PART = "claro-guia"
# GatoTV (2026-10-24): guía por canal para señales que Claro y EPGShare no cubren. Cada
# clave es el slug de gatotv.com/canal/<slug>; los programas salen con canal gatotv:<slug>.
GATOTV_PART = "gatotv"
GATOTV_ID_PREFIX = "gatotv:"
GATOTV_CHANNELS: dict[str, str] = {}
# mi.tv (2026-12-20, Atrescine): guía por canal; clave «<país>/<canal>» de
# mi.tv/<país>/canales/<canal>; los programas salen con canal mitv:<país>/<canal>.
MITV_PART = "mitv"
MITV_ID_PREFIX = "mitv:"
MITV_CHANNELS: dict[str, str] = {}
# Título original de mi.tv (2026-12-30): en las películas, el primer
# <span class="sub-title"> trae el título original («El vengador del futuro» →
# «Total Recall»). Solo se usa en las claves listadas: Space, Atrescine,
# Cinecanal, Golden, Golden Edge, Golden Premiere (co) y HBO Xtreme. Los canales
# con series que mi.tv localiza (Star Channel, Universal TV, TNT Series, AXN)
# quedan fuera.
MITV_ORIGINAL_TITLE_KEYS: set[str] = {
    "cl/space-hd",
    "ar/a3cine",
    "cl/cinecanal",
    "cl/golden",
    "cl/golden-edge",
    "cl/max-prime",
    "co/golden-premier-hd",
}
CLARO_GUIDE_ID_PREFIX = "claro:"


def claro_guide_key(source_id: str) -> tuple[str, str] | None:
    """``claro:<región>:<group_id>`` → (región, group_id)."""
    if not source_id.startswith(CLARO_GUIDE_ID_PREFIX):
        return None
    parts = source_id.split(":")
    if len(parts) != 3 or not parts[1] or not parts[2].isdigit():
        return None
    return parts[1], parts[2]


def load_epg_l2_backups() -> dict[str, tuple[str, str]]:
    """Respaldo EPGShare de cada canal de Lista 2 con guía Claro."""
    if not EPG_L2_MAP_PATH.is_file():
        return {}
    payload = json.loads(EPG_L2_MAP_PATH.read_text(encoding="utf-8"))
    result: dict[str, tuple[str, str]] = {}
    for target_id, entry in (payload.get("channels") or {}).items():
        backup = entry.get("backup") if isinstance(entry, dict) else None
        if isinstance(backup, dict) and backup.get("source") and backup.get("source_id"):
            result[str(target_id)] = (str(backup["source"]), str(backup["source_id"]))
    return result


def load_epg_l2_map() -> dict[str, tuple[str, str]]:
    """Mapeos EPG de Lista 2 (nombres exactos, verificados con capturas)."""
    path = EPG_L2_MAP_PATH
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    raw = payload.get("channels", payload)
    if not isinstance(raw, dict):
        raise ValueError("epg-l2-map.json: channels debe ser un objeto")
    result: dict[str, tuple[str, str]] = {}
    for target_id, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        source = str(entry.get("source", "")).strip()
        source_id = str(entry.get("source_id", "")).strip()
        if source and source_id:
            result[str(target_id)] = (source, source_id)
    return result


for _l2_id, _l2_source in load_epg_l2_map().items():
    # Una guía fija verificada con fotogramas (p. ej. DSports andino, ESPN 4 Norte) manda sobre
    # la de la familia en Lista 2.
    EPG_PROGRAMME_SOURCES.setdefault(_l2_id, _l2_source)
# Canales con guía Claro: tvg-id → (región, group_id).
# Incluye los respaldos Claro de canales con guía fija verificada (ESPN 4 Norte, ESPN 7).
CLARO_GUIDE_CHANNELS: dict[str, tuple[str, str]] = {
    _l2_id: _claro_key
    for _l2_id, (_l2_source_name, _l2_source_id) in [
        *load_epg_l2_map().items(), *load_epg_l2_backups().items()]
    if _l2_source_name == CLARO_GUIDE_PART
    and (_claro_key := claro_guide_key(_l2_source_id)) is not None
}
# Respaldo Claro de un canal cuya guía principal también es Claro (2026-10-29, Golden de
# Lista 1): CLARO_GUIDE_CHANNELS guarda una sola clave por canal, así que la del respaldo va
# aparte para que la guía de esa región también se descargue.
CLARO_GUIDE_BACKUP_CHANNELS: dict[str, tuple[str, str]] = {}
for _l2_id, (_l2_source_name, _l2_source_id) in load_epg_l2_map().items():
    if _l2_source_name == GATOTV_PART and _l2_source_id.startswith(GATOTV_ID_PREFIX):
        GATOTV_CHANNELS[_l2_id] = _l2_source_id[len(GATOTV_ID_PREFIX):]
# Zapping publica una guia HTML con marcas Unix absolutas para el programa
# actual, hoy y manana. Se usa solo para senales chilenas donde la fuente
# agregada estaba desplazada o no entregaba una parrilla util. TVN, Mega,
# Canal 13 y La Red conservan sus adaptadores oficiales especificos; T13 usa
# Zapping y TecnoCentro porque no hay una parrilla oficial diaria de esa senal.
ZAPPING_EPG_SOURCE = "zapping-guia-publica"
ZAPPING_EPG_BASE_URL = "https://guia.zappingtv.com"
ZAPPING_NOWPLAYING_URL = "https://charly.zappingtv.com/v3/webplayer/nowplaying"
# `charly` rechaza algunos rangos de GitHub antes de llegar a la aplicacion.
# Estos frontales regionales publicos sirven el mismo API. curl --connect-to
# cambia solo el destino TCP: conserva la URL, Host y SNI de `charly`, por lo
# que TLS sigue validandose normalmente y no se publica ningun token.
ZAPPING_NOWPLAYING_CONNECT_HOSTS = (
    "cl-apig.zappingtv.com",
    "br-apig.zappingtv.com",
    "ec-apig.zappingtv.com",
)
ZAPPING_EPG_CHANNELS = {
    "0104": "tvn",
    "0105": "mega",
    "0106": "chv",
    "0107": "canal13",
    "0201": "24horas",
    "Meganoticias.cl": "meganoticias",
    # ``dwe`` de Zapping es DW Español (títulos en castellano), no DW English:
    # ya no rellena la parrilla de DW English y solo aporta sinopsis a DW.de
    # (``ZAPPING_DESCRIPTION_CHANNELS``).
    "1153": "chvnoticias",
    "0124": "t13",
    "45": "ntv",
    "1437": "tvn3",
    "13C.cl@SD": "13cable",
    # ESPN de Lista 1: Zapping solo para los feeds de Chile verificados (ESPN y ESPN 2 Chile,
    # 2026-11-21). Zapping entrega el programa actual y unas horas (nowplaying): manda en ese
    # tramo y epg-overrides.json rellena el resto. ESPN 5 no usa Zapping (2026-12-01: la señal
    # es de Paraguay/Colombia). ESPN 3 Sur, ESPN 4 América Latina, ESPN 6 y ESPN 7 son otros
    # feeds: desde 2026-12-30 no se les aplica Zapping y usan su guía propia.
    "ESPN.co@Direct181": "espn",
    "PublicDirect.42095e66e7aa9b52a50125ae": "espn2",
    # History 2 con la parrilla de Chile (2026-11-21). History ya no (2026-12-25, pedido del
    # usuario «hisory esta dando civilizacion perdida»): la señal no es la de Chile y Zapping
    # tapaba en las horas cercanas la guía de Panamá de epg-overrides.json.
    "PublicDirect.39057ce89326a34e33998e2e": "h2",
}
# Canales cuya parrilla manda otra fuente (La Red, solo su oficial; Arirang y
# France 24, EPGShare) pero que en Zapping tienen sinopsis reales. De Zapping se
# toma solo la descripción, y solo cuando coinciden hora y título
# (``donate_epg_descriptions``): nunca entra a su parrilla.
ZAPPING_DESCRIPTION_CHANNELS = {
    "0102": "lared",
    "ArirangTV.kr": "arirang",
    "France24.fr": "fr24es",
    "DW.de": "dwe",
}
ZAPPING_DESCRIPTION_ID_PREFIX = "sinopsis:"
# Claro Video (guía pública) publica sinopsis por programa para casi todos los
# canales chilenos. Solo dona descripciones (``epg_sources/claro.py``); la clave
# es ``group_id`` de su API, única por canal.
CLARO_SYNOPSIS_PART = "claro-sinopsis"
CLARO_SYNOPSIS_CHANNELS = {
    "0104": "908389",  # TVN CHILE
    "0105": "793481",  # MEGA
    "0106": "793442",  # CHILEVISION HD
    "0107": "793523",  # CANAL13 CHILE HD
    "0102": "908404",  # LA RED HD
    "0201": "793269",  # CANAL 24 HORAS
    "0124": "1326688",  # T 13 EN VIVO
    "Meganoticias.cl": "1326690",  # MEGA NOTICIAS
    "1437": "1313001",  # TVN 3
    "45": "908362",  # NTV
    "13Cultura.cl@DPS": "1326687",  # 13 CULTURA
    "DW.de": "1028753",  # DEUTSCHE WELLE HD (en castellano)
    "France24.fr": "898467",  # FRANCE24 HD (en castellano)
    # ETC TV: verificado con fotogramas del stream el 2026-10-18; la guía de
    # Zapping para este id no coincide con la señal, así que Claro es la fuente.
    "PublicDirect.3ba5922c6040fadb816835b1": "793354",  # ETC TV HD
}
# Canales cuya parrilla Claro sale de otra región (la de CLARO_SYNOPSIS_CHANNELS es
# Chile): tvg-id → (región de la API, group_id). Sony Movies #55 (2026-10-21): el
# usuario vio «El Vengador Fantasma» y Claro Argentina «SONY MOVIES HD» lo tenía de
# 21:20 a 23:15 UTC; las guías us2/uy1 (Sony Movie Channel de EE. UU.) no coinciden.
CLARO_REGION_CHANNELS = {
    "PublicDirect.376c74e4d0452f743fd2c811": ("argentina", "1151743"),  # SONY MOVIES HD (Claro Argentina)
}
TECNOCENTRO_EPG_URL = "https://tecnocentro.cl/"
# Respaldo real por canal cuando la fuente principal no entrega bloques.
# Se consulta solo si el canal quedo sin parrilla fresca; nunca reemplaza a
# una fuente oficial ni a Zapping.
TECNOCENTRO_BACKUP_CHANNELS = {
    "0104": "LCH1225",
    "0105": "LCH497",
    "0106": "LCH481",
    "0107": "LCH482",
    "0201": "LCH594",
    "13Cultura.cl@DPS": "LCH5568",
    # Zapping (nowplaying) solo trae el programa actual y los siguientes: estos
    # canales siguen con TecnoCentro después del último bloque de Zapping.
    "Meganoticias.cl": "LCH7159",
    "0124": "LCH6525",
    "1153": "LCH7017",
    "45": "LCH4087",
}
try:
    CHILE_TIMEZONE = ZoneInfo("America/Santiago")
except ZoneInfoNotFoundError:
    CHILE_TIMEZONE = timezone(timedelta(hours=-4))
try:
    NHK_TIMEZONE = ZoneInfo("Asia/Tokyo")
except ZoneInfoNotFoundError:
    NHK_TIMEZONE = timezone(timedelta(hours=9))
try:
    UKRAINE_TIMEZONE = ZoneInfo("Europe/Kyiv")
except ZoneInfoNotFoundError:
    UKRAINE_TIMEZONE = timezone(timedelta(hours=3))
RED_BULL_SESSION_URL = (
    "https://api.redbull.tv/v3/session?category=smart_tv&os_family=android"
)
RED_BULL_OFFICIAL_EPG_URL = "https://api.redbull.tv/v3/epg?complete=true"
# Chile-specific Red Bull TV rail. The generic /es/epg page can expose a
# different regional schedule; do not use the global v3 EPG as the primary
# source for RedBullChileEspanol.cl.
RED_BULL_SPANISH_EPG_PAGE = "https://www.redbull.tv/es_CL/epg"
# TV World (RedBullWorldEnglish.int, feed internacional) usa la API global y, si falla, el relay
# (canal 10001). Del 2026-10-24 al 2026-11-07 usó la página en_CL, pero el 2026-11-07 esa
# página anunciaba pádel mientras la señal daba escalada, igual que la API (fotogramas
# 12:57 y 13:10 UTC). Además el import faltaba y el runner caía a Pluto, que también daba pádel.
# Red Bull entrega la parrilla según el país del visitante (la ruta es_CL no
# basta): desde GitHub (EE. UU.) la página traía otra región. Su propio servidor
# le pasa la IP del visitante en X-Forwarded-For, y la página y la API la
# respetan. Igual que los frontales de Zapping, se pide como visita desde un
# rango público chileno; no es la IP de ningún usuario ni se usa para señales.
RED_BULL_CHILE_FORWARDED_FOR = "200.1.123.46"
# Este relay esta documentado por iptv-org/epg, pero se usa solo como respaldo:
# su disponibilidad depende de la actualizacion diaria del proveedor.
RED_BULL_RELAY_EPG_URL = "https://nzxmltv.com/iptv/redbull.xml"
RED_BULL_WORLD_ID = "RedBullWorldEnglish.int"
RED_BULL_CHILE_ID = "RedBullChileEspanol.cl"
# Pluto TV ya no respalda a Red Bull TV World: su canal 5e7cb84a172a0f0007da69e4 anunciaba un
# bloque de 8 h de «Padel» el 2026-11-07 mientras la señal daba escalada. Respaldo: el relay.
PLUTO_BACKUP_CHANNELS: dict[str, str] = {}
# Feeds EPGShare que continúan una guía oficial corta: la oficial manda y el
# respaldo solo aporta lo que viene después de su último programa.
EPGSHARE_BACKUP_CHANNELS: dict[str, tuple[str, str]] = {
    # Al Jazeera (2026-11-29): ES1 tuvo un hueco y el canal quedó sin guía.
    # DE1 coincide con ES1 en 74/74 inicios y 72/74 títulos de las 48 h comparadas.
    "AlJazeera.qa": ("de", "Al.Jazeera.de"),
    "DW.de": ("mx1", "Canal.DW.(Latinoamérica).mx"),
    "DWEnglish.de": ("fr", "DW-TV.fr"),
    # ESPN 2 TvVoo usa solo [ESP2LS] y la última guía publicada: no hay
    # otro feed regional confirmado para rellenar sus huecos.
    # DSports (CO1, feed andino) dejó de publicar el día en curso el 2026-10-09;
    # UY1 trae «DSports Argentina HD» con días por delante. Es otro feed regional:
    # solo rellena después del último programa de CO1, nunca lo reemplaza.
    # DSports 2 no tiene un feed equivalente en ninguna fuente revisada.
    "DSports.us@Direct15": ("uy1", "[SPOARHD].DSports.Argentina.HD.uy"),
    "WinSports.co@Direct181": ("ar1", "Canal.ESPN.3.(Argentina).ar"),
    # ESPN 7 (2026-10-19): la señal daba el Masters de Shanghái 15:00 Chile; CO1
    # ESPN.7.HD.co decía «ESPN 7 Sur» y un bloque de 8 h. [ESPN7SS] (UY1) manda;
    # ESPN.7.HD.uy trae la misma parrilla y solo rellena después.
    "PublicDirect.ac1fca2303c88b6a69359958": ("uy1", "ESPN.7.HD.uy"),
}
# Lista 2 con guía Claro: su EPGShare anterior rellena lo que Claro no cubra.
for _l2_id, _l2_backup in load_epg_l2_backups().items():
    EPGSHARE_BACKUP_CHANNELS.setdefault(_l2_id, _l2_backup)
# Segunda fuente independiente (2026-11-29, pedido «que no vuelva a pasar»: Autentic History
# y Al Jazeera quedaron sin guía porque su única fuente se cayó). Cada una se comparó con la
# guía publicada del canal: mismos inicios (±5 min) y títulos en ≥ 90 % de 24 h. Van al final
# de la cadena, antes de la guía publicada anterior: solo rellenan lo que falte.
# `epg-overrides.json` puede sumar más con `"backups": [{"source": …, "source_id": …}]`.
EPG_EXTRA_BACKUP_CHANNELS: dict[str, list[tuple[str, str]]] = {
    "NHKWorldJapan.jp": [("tr3", "NHK.WORLD-JAPAN.tr")],  # 86/86 inicios y títulos
    # Autentic History (2026-11-29): WhaleTV+ responde 401 desde el 2026-11-23. Samsung TV Plus GB
    # coincide con dos fotogramas: neandertales a las 02:42 UTC y rally («Legends of Speed») a
    # las 17:35 UTC. Samsung publica ~7 h hacia adelante (parte «fast», cada 2 h).
    "AutenticHistory.de": [("samsung", "GB3200005SO")],
    "ArirangTV.kr": [("kr1", "Arirang.World.kr")],  # 45/45
    "BBCNews.uk": [("gr1", "BBC.News.gr")],  # 44/45 inicios, 42/45 títulos
    "PublicDirect.fd80dec5e49afad511890000": [("cl", "Canal.Cinecanal.(Chile).cl")],  # 12/12
    # DHE (2026-12-28): la principal es Claro Colombia 778928 (epg-overrides.json; marca
    # «7500» 18:15–19:50). EPGShare CO1 (respaldo del override) y CL comparten parrilla y
    # publicaban «2030» en ese bloque; CL sigue como segunda copia de EPGShare.
    "PublicDirect.4d0e0db3fdae2beb2450408b": [("cl", "Canal.DHE.cl")],  # 13/13
    "IPTVOrg.LoveNature.ca-4K": [("roku", "479fe0d11f3f5132a3f36b617547da3b")],  # 33/33
    "XITENuevoLatino.us": [("plex-mjh", "647f8d22a2fc3fadb4721685-6889479e67ddc0ef2cdbf501")],
    "XITESiempreLatino.us": [("plex-mjh", "647f8d22a2fc3fadb4721685-68800a594033a6a442ad9237")],
    "XITE80sFlashback.us": [("plex-mjh", "647f8d22a2fc3fadb4721685-688006e7015fe7e375a1a0ac")],
    "XITE90sThrowback.us": [("plex-mjh", "647f8d22a2fc3fadb4721685-6889430a3b7708975e7c07e3")],
    "XITERockxMetal.nl": [("plex-mjh", "647f8d22a2fc3fadb4721685-68800806996f1a2fb393a6e5")],
    "XITEJustChill.nl": [("plex-mjh", "647f8d22a2fc3fadb4721685-6889467267ddc0ef2cdbf4ff")],
    "StingrayClassica.ca": [("plex-mjh", "647f8d22a2fc3fadb4721685-62d7f68fb19cbf65dc7bef7d")],
}
RED_BULL_CHANNEL_LOCALES = {
    RED_BULL_WORLD_ID: "en",
    RED_BULL_CHILE_ID: "es",
}
# Feed internacional en inglés; el antiguo rbmn-live BoRB-AT conserva el
# master pero sus seis variantes dan 404 (2026-12-28).
RED_BULL_WORLD_URL = (
    "https://freqsyndlin.redbull.com/1723/rbtv/hls/master/playlist.m3u8"
)
RED_BULL_CHILE_URL = (
    "https://freqsyndlin.redbull.com/957/rbtv/hls/master/playlist.m3u8"
)
# La guia se actualiza junto con la validacion de canales cada 6 horas. Se
# conserva la reutilizacion de una guia valida si una ejecucion falla.
# El coordinador y el cron tienen cuatro ventanas diarias; tres horas es solo
# el margen informativo para una guia que termina pronto, no una quinta ventana.
EPG_REFRESH_INTERVAL = timedelta(hours=6)
# Keep twelve hours usable at any point in the six-hour refresh cycle. The
# published guide therefore carries the twelve-hour minimum plus one refresh
# interval, rather than ending twelve hours after the last runner started.
EPG_MAIN_MINIMUM_FUTURE = timedelta(hours=12)
EPG_MAIN_CONTINUITY_BUFFER = EPG_MAIN_MINIMUM_FUTURE + EPG_REFRESH_INTERVAL
EPG_MAIN_PUBLISHED_COVERAGE = timedelta(hours=24)
EPG_NON_MAIN_MINIMUM_FUTURE = timedelta(hours=24)
# Canales cuya única guía real publica menos de 24 h (2026-12-01, pedido del usuario): se
# exige lo que la fuente entrega, con el mínimo editorial de 12 h. Los dos Red Bull rondan
# 16-24 h y ninguna otra guía coincide (Roku, Pluto y EPGShare: 0 títulos en 24 h).
EPG_SOURCE_LIMITED_COVERAGE: dict[str, timedelta] = {
    "RedBullChileEspanol.cl": EPG_MAIN_MINIMUM_FUTURE,
    "RedBullWorldEnglish.int": EPG_MAIN_MINIMUM_FUTURE,
    # RT solo publica hoy y mañana (UTC): cerca de la medianoche quedan menos de 24 h.
    RT_SPANISH_CHANNEL_ID: EPG_MAIN_MINIMUM_FUTURE,
}


def epg_required_coverage(channel_id: str, main_ids: set[str] | frozenset[str]) -> timedelta:
    """Horas de guía por delante que se exigen a un canal antes de marcarlo pendiente."""
    if channel_id in EPG_SOURCE_LIMITED_COVERAGE:
        return EPG_SOURCE_LIMITED_COVERAGE[channel_id]
    return EPG_MAIN_PUBLISHED_COVERAGE if channel_id in main_ids else EPG_NON_MAIN_MINIMUM_FUTURE
EPG_MAIN_FALLBACK_TITLE = "Programación por confirmar"
EPG_MAIN_LIVE_CHANNEL_ID = "RewindTV.cl@SD"
HEALTH_FAILURE_THRESHOLD = 1
# 13C es la unica senal de la lista principal que se administra con una
# traslado temporal automatico. Se conserva en el catalogo y en la EPG; solo
# cambia su salida publica despues de varios fallos consecutivos.
AUTO_MAIN_DEMOTION_FAILURE_THRESHOLD = 3
AUTO_RECOVERABLE_MAIN_CHANNEL_IDS = frozenset({"13C.cl@SD"})
PUBLISHED_EPG_FALLBACK_SOURCE = "epg-publicada-conservada"
# El coordinador puede adelantar la siguiente ejecucion cuando una fuente real
# termina antes de las 6 horas. Los bloques de continuidad no cuentan para
# este calculo: solo sirven para que la guia no quede vacia mientras llega el
# siguiente refresco.
# Las fuentes opcionales no se completan con continuidad generica.
EPG_REFRESH_LEAD = timedelta(hours=3)
TVN_PROGRAMMING_PAGE = "https://www.tvn.cl/programacion"
TVN_PROGRAMMING_BASE_URL = "https://estaticos.tvn.cl/epg/tvn"
TVN_OFFICIAL_EPG_SOURCE = "tvn-oficial"
TVN3_OFFICIAL_PAGE = "https://www.tvn.cl/tvn3"
TVN_ALTERNATIVE_URL = "https://iptv2.intersurtv.cl/TVN/index.m3u8?PlaylistM3UCL"
TVE_INTERNACIONAL_AMERICA_1080_URL = (
    "https://rtvelivestream-rtveplayplus.rtve.es/rtvesec/int/"
    "tvei_ame_main_1080.m3u8"
)
TVE_INTERNACIONAL_AMERICA_576_URL = (
    "https://rtvelivestream-rtveplayplus.rtve.es/rtvesec/int/"
    "tvei_ame_main_576.m3u8"
)
# RTVE publica dos resoluciones del mismo feed de America. La de 576p sirve
# como respaldo publico estable si la ruta 1080p falla; ambas se validan hasta
# el primer segmento antes de usarse o publicarse.
CHV_PROGRAMMING_PAGE = "https://www.chilevision.cl/page/programacion"
CHV_OFFICIAL_EPG_SOURCE = "chilevision-oficial"
LA_RED_PROGRAMMING_PAGE = "https://www.lared.cl/guia-programacion"
LA_RED_OFFICIAL_EPG_SOURCE = "la-red-oficial"
LA_RED_MASTER_URL = "https://tv-mgmt.gtd.cl/bpk-tv/LARED/default/index.m3u8"
ARIRANG_TV_MASTER_URL = (
    "http://amdlive-ch01.ctnd.com.edgesuite.net/"
    "arirang_1ch/smil:arirang_1ch.smil/playlist.m3u8"
)
TWENTYFOUR_LIVE_PAGE = "https://www.24horas.cl/envivo"
TWENTYFOUR_DEFAULT_ID = "57d1a22064f5d85712b20dab"
MEGA_LIVE_PAGE = "https://www.mega.cl/senal-en-vivo/"
MEGA_PROGRAMMING_PAGE = "https://www.mega.cl/programacion/"
MEGA_OFFICIAL_EPG_SOURCE = "mega-oficial"
MEGA_SOURCE_MASTER_URL = (
    "https://tr.live.clarovtrcdn.vtrplay.com/megahdchi/"
    "vxfmt=dp/playlist.m3u8?device_profile=STB_HLS_VCAS_LIVE_HD"
)
MEGANOTICIAS_LIVE_PAGE = "https://www.meganoticias.cl/senal-en-vivo/meganoticias/"
MEGANOTICIAS_API_URL = "https://api-sitios.megamedia.cl/api/v1/mdstrm"
MEGANOTICIAS_DEFAULT_STREAM_ID = "561430ae330428c223687e1e"
MEGANOTICIAS_OFFICIAL_MASTER_URL = (
    "https://mdstrm.com/live-stream-playlist/"
    f"{MEGANOTICIAS_DEFAULT_STREAM_ID}.m3u8"
)
CANAL13_13C_PROGRAMMING_PAGE = "https://www.13.cl/c/programacion"
CANAL13_13C_OFFICIAL_EPG_SOURCE = "canal13-13c-oficial"
DW_ENGLISH_PROGRAMMING_PAGE = "https://www.dw.com/en/live-tv/channel-english"
DW_ENGLISH_OFFICIAL_EPG_SOURCE = "dw-english-oficial"
DW_SPANISH_PROGRAMMING_PAGE = "https://www.dw.com/es/live-tv/channel-spanish"
DW_SPANISH_OFFICIAL_EPG_SOURCE = "dw-espanol-oficial"
TVVOO_STREAM_BASE_URL = "https://tvvoo.hayd.uk/stream/tv"
# El relay publico de Highfly puede responder con un certificado vencido aun
# cuando el mismo HLS entrega playlist y segmentos. La excepcion queda
# limitada a este host y solo se activa ante el error explicito de expiracion.
EXPIRED_CERT_FALLBACK_HOSTS = {"papacito.cfd", "sports.highfly.to"}
# Algunos nodos efimeros ``/sunshine/`` de TvVoo estan sirviendo el HLS con un
# certificado vencido. Este sufijo es el dominio de CDN conocido del proveedor;
# mantenerlo acotado evita convertir un certificado vencido de cualquier host
# remoto en una fuente aceptable. La funcion ``is_tvvoo_hls_candidate_url``
# exige ademas HTTPS y la ruta efimera exacta.
TVVOO_HLS_HOST_SUFFIXES = (".ngolpdkyoctjcddxshli469r.org",)
TVVOO_HLS_PATH_PREFIX = "/sunshine/"
# TvVoo publica varios alias para las mismas senales. Se prueban primero los
# alias que hoy entregan un segmento funcional y se conservan las variantes HD
# como respaldo para cuando el proveedor las vuelva a servir.
TVVOO_STREAM_RESOLVER_IDS = {
    "Premier Sports 1": (
        "vavoo_PREMIER%20SPORT%7Cgroup%3Auk",
        "vavoo_PREMIER%20SPORTS%201%7Cgroup%3Auk",
        "vavoo_PREMIER%20SPORTS%201%20HD%7Cgroup%3Auk",
    ),
    "Premier Sports 2": (
        "vavoo_PREMIER%20SPORT%202%7Cgroup%3Auk",
        "vavoo_PREMIER%20SPORTS%202%7Cgroup%3Auk",
        "vavoo_PREMIER%20SPORTS%202%20HD%7Cgroup%3Auk",
    ),
    "Sky Sports Main Event": (
        "vavoo_SKY%20SPORTS%20MAIN%20EVENT%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20MAIN%20EVENT%20HD%7Cgroup%3Auk",
    ),
    # El catalogo TvVoo conserva el alias ARENA; la parrilla actual se
    # TvVoo devuelve la senal como ARENA; la EPG UK1 la identifica como Sky+.
    "Sky Sports Arena": (
        "vavoo_SKY%20SPORTS%20ARENA%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20ARENA%20HD%7Cgroup%3Auk",
    ),
    "TNT Sports 3": (
        "vavoo_TNT%20SPORTS%203%7Cgroup%3Auk",
        "vavoo_TNT%20SPORTS%203%20HD%7Cgroup%3Auk",
    ),
    "CNN": ("vavoo_CNN%7Cgroup%3Auk",),
    "Eurosport 1": (
        "vavoo_EUROSPORT%201%7Cgroup%3Afr",
        "vavoo_EUROSPORT%201%20FHD%7Cgroup%3Afr",
        "vavoo_EUROSPORT%201%20HD%7Cgroup%3Afr",
    ),
    "MTV Hits": (
        "vavoo_MTV%20HITS%7Cgroup%3Afr",
        "vavoo_MTV%20HITS%20HD%7Cgroup%3Afr",
        "vavoo_MTV%20HITS%20SD%7Cgroup%3Afr",
    ),
    "M6 Music": (
        "vavoo_M6%20MUSIC%7Cgroup%3Afr",
        "vavoo_M6%20MUSIC%20HD%7Cgroup%3Afr",
        "vavoo_M6%20MUSIC%20SD%7Cgroup%3Afr",
    ),
    "Trace Urban": (
        "vavoo_TRACE%20URBAN%7Cgroup%3Afr",
        "vavoo_TRACE%20URBAN%20HD%7Cgroup%3Afr",
        "vavoo_TRACE%20URBAN%20SD%7Cgroup%3Afr",
    ),
    "DAZN FAST+": ("vavoo_DAZN%20FAST%2B%7Cgroup%3Ade",),
    "Sport TV 1": (
        "vavoo_SPORT%20TV%201%7Cgroup%3Apt",
        "vavoo_SPORT%20TV%201%20HD%7Cgroup%3Apt",
    ),
    "Sport TV 2": (
        "vavoo_SPORT%20TV%202%7Cgroup%3Apt",
        "vavoo_SPORT%20TV%202%20HD%7Cgroup%3Apt",
    ),
    "Sky Sports Football": (
        "vavoo_SKY%20SPORTS%20FOOTBALL%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20FOOTBALL%20HD%7Cgroup%3Auk",
    ),
    "Sky Sports NFL": (
        "vavoo_SKY%20SPORTS%20NFL%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20NFL%20HD%7Cgroup%3Auk",
    ),
    "Sky Sports Mix": (
        "vavoo_SKY%20SPORTS%20MIX%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20MIX%20FHD%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20MIX%20HD%7Cgroup%3Auk",
    ),
    "Sky Sports News": (
        "vavoo_SKY%20SPORTS%20NEWS%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20NEWS%20HD%7Cgroup%3Auk",
    ),
    "Eurosport 2 UK": (
        "vavoo_EUROSPORT%202%7Cgroup%3Auk",
        "vavoo_EUROSPORT%202%20HD%7Cgroup%3Auk",
    ),
    "Eurosport 2 España": (
        "vavoo_EUROSPORT%202%7Cgroup%3Aes",
        "vavoo_EUROSPORT%202%20HD%7Cgroup%3Aes",
        "vavoo_EUROSPORT%202%20FHD%7Cgroup%3Aes",
    ),
    "DAZN Ligue 1 Live 1": (
        "vavoo_DAZN%20LIGUE%201%20LIVE%201%20FHD%7Cgroup%3Afr",
    ),
    "DAZN Ligue 1 Live 2": (
        "vavoo_DAZN%20LIGUE%201%20LIVE%202%20HD%7Cgroup%3Afr",
    ),
    "DAZN Ligue 1 Live 3": (
        "vavoo_DAZN%20LIGUE%201%20LIVE%203%20HD%7Cgroup%3Afr",
    ),
    "DAZN Ligue 1 Live 4": (
        "vavoo_DAZN%20LIGUE%201%20LIVE%204%20HD%7Cgroup%3Afr",
    ),
    "Eurosport 2 Germany": (
        "vavoo_EUROSPORT%202%7Cgroup%3Ade",
        "vavoo_EUROSPORT%202%20FHD%7Cgroup%3Ade",
        "vavoo_EUROSPORT%202%20HD%7Cgroup%3Ade",
    ),
    "DAZN 3 España": ("vavoo_DAZN%203%7Cgroup%3Aes",),
    "DAZN 2 España": (
        "vavoo_DAZN%202%7Cgroup%3Aes",
        "vavoo_DAZN%202%20HD%7Cgroup%3Aes",
        "vavoo_DAZN%202%20FHD%7Cgroup%3Aes",
    ),
    "DAZN LaLiga 1": ("vavoo_DAZN%20LALIGA%201%7Cgroup%3Aes",),
    "DAZN LaLiga 2": ("vavoo_DAZN%20LALIGA%202%7Cgroup%3Aes",),
    "DAZN 1 Portugal": ("vavoo_DAZN%201%7Cgroup%3Apt",),
    "DAZN 2 Portugal": ("vavoo_DAZN%202%7Cgroup%3Apt",),
    "DAZN 3 Portugal": ("vavoo_DAZN%203%7Cgroup%3Apt",),
    "DAZN 4 Portugal": ("vavoo_DAZN%204%7Cgroup%3Apt",),
    "DAZN 5 Portugal": ("vavoo_DAZN%205%7Cgroup%3Apt",),
    "DAZN 6 Portugal": ("vavoo_DAZN%206%7Cgroup%3Apt",),
    "DAZN 1 Italia": ("vavoo_DAZN%201%7Cgroup%3Ait",),
    "Eurosport 2 Italia": ("vavoo_EUROSPORT%202%7Cgroup%3Ait",),
    "Sky Sport 24 Italia": ("vavoo_SKY%20SPORT%2024%7Cgroup%3Ait",),
    "Sky Sport Calcio Italia": (
        "vavoo_SKY%20SPORT%20CALCIO%7Cgroup%3Ait",
    ),
    "Sky Sport Max Italia": ("vavoo_SKY%20SPORT%20MAX%7Cgroup%3Ait",),
    "Sky Sport MotoGP Italia": (
        "vavoo_SKY%20SPORT%20MOTO%20GP%7Cgroup%3Ait",
    ),
    "Sky Sport NBA Italia": ("vavoo_SKY%20SPORT%20NBA%7Cgroup%3Ait",),
    "Sky Sport Uno Italia": ("vavoo_SKY%20SPORT%20UNO%7Cgroup%3Ait",),
    "TNT Sports 1": (
        "vavoo_TNT%20SPORTS%201%7Cgroup%3Auk",
        "vavoo_TNT%20SPORTS%201%20HD%7Cgroup%3Auk",
        "vavoo_TNT%20SPORTS%201%20%28BACKUP%29%7Cgroup%3Auk",
    ),
    "NRJ Hits": (
        "vavoo_NRJ%20HITS%7Cgroup%3Afr",
        "vavoo_NRJ%20HITS%20HD%7Cgroup%3Afr",
        "vavoo_NRJ%20HITS%20SD%7Cgroup%3Afr",
    ),
    "MCM": (
        "vavoo_MCM%7Cgroup%3Afr",
        "vavoo_MCM%20HD%7Cgroup%3Afr",
        "vavoo_MCM%20SD%7Cgroup%3Afr",
    ),
    "DAZN F1": (
        "vavoo_DAZN%20F1%7Cgroup%3Aes",
        "vavoo_DAZN%20F1%20HD%7Cgroup%3Aes",
        "vavoo_DAZN%20F1%20FHD%7Cgroup%3Aes",
    ),
    "Sport TV 4": (
        "vavoo_SPORT%20TV%204%7Cgroup%3Apt",
        "vavoo_SPORT%20TV%204%20HD%7Cgroup%3Apt",
        "vavoo_SPORT%20TV%204%20%28BACKUP%29%7Cgroup%3Apt",
    ),
    "Sport TV 5": (
        "vavoo_SPORT%20TV%205%7Cgroup%3Apt",
        "vavoo_SPORT%20TV%205%20HD%7Cgroup%3Apt",
        "vavoo_SPORT%20TV%205%20%28BACKUP%29%7Cgroup%3Apt",
    ),
    "Sky Sport F1 Germany": (
        "vavoo_SKY%20SPORT%20F1%7Cgroup%3Ade",
        "vavoo_SKY%20SPORT%20F1%20HD%2B%7Cgroup%3Ade",
        "vavoo_SKY%20SPORT%20F1%20HD%20%28H265%29%7Cgroup%3Ade",
    ),
    "Sky Sport Golf Germany": (
        "vavoo_SKY%20SPORT%20GOLF%7Cgroup%3Ade",
        "vavoo_SKY%20SPORT%20GOLF%20HD%7Cgroup%3Ade",
    ),
    "Sky Sport Tennis Germany": (
        "vavoo_SKY%20SPORT%20TENNIS%7Cgroup%3Ade",
        "vavoo_SKY%20SPORT%20TENNIS%20HD%7Cgroup%3Ade",
    ),
    "Sky Sport Premier League Germany": (
        "vavoo_SKY%20SPORT%20PREMIER%20LEAGUE%7Cgroup%3Ade",
        "vavoo_SKY%20SPORT%20PREMIER%20LEAGUE%20HD%7Cgroup%3Ade",
    ),
    "Eurosport 1 Germany": (
        "vavoo_EUROSPORT%201%7Cgroup%3Ade",
        "vavoo_EUROSPORT%201%20HD%7Cgroup%3Ade",
        "vavoo_EUROSPORT%201%20FHD%7Cgroup%3Ade",
    ),
}

# Tanda adicional del catálogo TvVoo por país/región.
# El nombre visible identifica la región; HD/FHD quedan agrupados como aliases.
TVVOO_STREAM_RESOLVER_IDS.update({
    "BBC Two Reino Unido": ("vavoo_BBC%20TWO%7Cgroup%3Auk",),
    "BBC Three Reino Unido": (
        "vavoo_BBC%20THREE%7Cgroup%3Auk",
        "vavoo_BBC%203%7Cgroup%3Auk",
    ),
    "BBC Four Reino Unido": ("vavoo_BBC%20FOUR%7Cgroup%3Auk",),
    "BBC World News Reino Unido": ("vavoo_BBC%20WORLD%20NEWS%7Cgroup%3Auk",),
    "Sky F1 UK": ("vavoo_SKY%20SPORTS%20F1%20FHD%7Cgroup%3Auk", "vavoo_SKY%20SPORTS%20F1%20HD%7Cgroup%3Auk", "vavoo_SKY%20SPORTS%20F1%7Cgroup%3Auk",),
    "TNT Sports 2 Reino Unido": ("vavoo_TNT%20SPORTS%202%20HD%7Cgroup%3Auk", "vavoo_TNT%20SPORTS%202%7Cgroup%3Auk",),
    "TNT Sports 4 Reino Unido": (
        "vavoo_TNT%20SPORTS%204%7Cgroup%3Auk",
        "vavoo_TNT%20SPORTS%204%20HD%7Cgroup%3Auk",
    ),
    "National Geographic Reino Unido": (
        "vavoo_NATIONAL%20GEOGRAPHIC%7Cgroup%3Auk",
    ),
    "VH1 Reino Unido": ("vavoo_VH1%7Cgroup%3Auk",),
    "4Music Reino Unido": ("vavoo_4MUSIC%7Cgroup%3Auk",),
    "Bloomberg TV Italia": ("vavoo_BLOOMBERG%20TV%7Cgroup%3Ait", "vavoo_BLOOMBERG%20TV%204K%7Cgroup%3Ait",),
    "Eurosport 1 Italia": ("vavoo_EUROSPORT%201%7Cgroup%3Ait",),
    "Eurosport 4 TIMVISION Italia": (
        "vavoo_EUROSPORT%204%20TIMVISION%7Cgroup%3Ait",
    ),
    "Sky Sport Tennis Italia": ("vavoo_SKY%20SPORT%20TENNIS%7Cgroup%3Ait",),
    "Sky Sport F1 Italia": ("vavoo_SKY%20SPORT%20F1%7Cgroup%3Ait",),
    "Mezzo Live Francia": ("vavoo_MEZZO%20LIVE%20HD%7Cgroup%3Afr", "vavoo_MEZZO%20LIVE%7Cgroup%3Afr", "vavoo_MEZZO%20LIVE%20SD%7Cgroup%3Afr",),
    "Stingray Classica Francia": ("vavoo_STINGRAY%20CLASSICA%7Cgroup%3Afr",),
    "Discovery Science Francia": (
        "vavoo_DISCOVERY%20SCIENCE%7Cgroup%3Afr",
    ),
    "Trace Africa Francia": ("vavoo_TRACE%20AFRICA%7Cgroup%3Afr",),
    "RMC Sport 3 Francia": ("vavoo_RMC%20SPORT%203%20FHD%7Cgroup%3Afr", "vavoo_RMC%20SPORT%203%20HD%7Cgroup%3Afr", "vavoo_RMC%20SPORT%203%7Cgroup%3Afr",),
    "RT DE Alemania": ("vavoo_RT%20DE%7Cgroup%3Ade",),
    "Sky Sport 1 Alemania": ("vavoo_SKY%20SPORT%201%20HD%7Cgroup%3Ade", "vavoo_SKY%20SPORT%201%20HD%2B%7Cgroup%3Ade", "vavoo_SKY%20SPORT%201%7Cgroup%3Ade", "vavoo_SKY%20SPORT%201%20HEVC%7Cgroup%3Ade",),
    "Sky Documentaries Alemania": (
        "vavoo_SKY%20DOCUMENTARIES%7Cgroup%3Ade",
        "vavoo_SKY%20DOCUMENTARIES%20HD%7Cgroup%3Ade",
        "vavoo_SKY%20DOCUMENTARIES%20HD%20%28BACKUP%29%7Cgroup%3Ade",
    ),
    "Sky Nature Alemania": (
        "vavoo_SKY%20NATURE%7Cgroup%3Ade",
        "vavoo_SKY%20NATURE%20HD%7Cgroup%3Ade",
        "vavoo_SKY%20NATURE%20HD%20%28BACKUP%29%7Cgroup%3Ade",
    ),
    "History Alemania": (
        "vavoo_HISTORY%7Cgroup%3Ade",
        "vavoo_HISTORY%20HD%20%28BACKUP%29%7Cgroup%3Ade",
    ),
    "Deluxe Music Alemania": (
        "vavoo_DELUXE%20MUSIC%20HD%7Cgroup%3Ade",
        "vavoo_DELUXE%20MUSIC%7Cgroup%3Ade",
        "vavoo_DELUXE%20MUSIC%20HEVC%7Cgroup%3Ade",
    ),
    "XITE Alemania": ("vavoo_XITE%20HD%7Cgroup%3Ade", "vavoo_XITE%7Cgroup%3Ade",),
    "Sport TV 3 Portugal": ("vavoo_SPORT%20TV%203%20HD%7Cgroup%3Apt", "vavoo_SPORT%20TV%203%7Cgroup%3Apt",),
    "Eleven Sports 3 Portugal": ("vavoo_ELEVEN%20SPORT%203%7Cgroup%3Apt",),
    "Eurosport 1 Portugal": ("vavoo_EUROSPORT%201%20HD%7Cgroup%3Apt", "vavoo_EUROSPORT%201%7Cgroup%3Apt",),
    "MTV Portugal Portugal": ("vavoo_MTV%20PORTUGAL%7Cgroup%3Apt",),
    "MTV 00s Portugal": ("vavoo_MTV%2000S%7Cgroup%3Apt",),
    "Stingray Retro Portugal": (
        "vavoo_STINGRAY%20RETRO%7Cgroup%3Apt",
    ),
    "Stingray iConcerts Portugal": ("vavoo_STINGRAY%20ICONCERTS%7Cgroup%3Apt",),
    "ESPN 2 España": ("vavoo_ESPN%202%7Cgroup%3Aes",),
    "DAZN 4 España": ("vavoo_DAZN%204%7Cgroup%3Aes",),
    "Eurosport 1 España": ("vavoo_EUROSPORT%201%20HD%7Cgroup%3Aes", "vavoo_EUROSPORT%201%7Cgroup%3Aes",),
    "Discovery Channel España": (
        "vavoo_DISCOVERY%20CHANNEL%7Cgroup%3Aes",
    ),
    "Nat Geo Wild España": (
        "vavoo_NAT%20GEO%20WILD%20HD%7Cgroup%3Aes",
    ),
    "BBC Earth Polonia": ("vavoo_BBC%20EARTH%20HD%7Cgroup%3Apl", "vavoo_BBC%20EARTH%7Cgroup%3Apl",),
    "CNN Polonia": ("vavoo_CNN%7Cgroup%3Apl",),
    "Eurosport 3 Polonia": ("vavoo_EUROSPORT%203%7Cgroup%3Apl",),
    "ESPN 1 Países Bajos": ("vavoo_ESPN%201%7Cgroup%3Anl",),
    "Fox Sports 1 Países Bajos": ("vavoo_FOX%20SPORTS%201%7Cgroup%3Anl",),
    "XITE Rock Países Bajos": ("vavoo_XITE%20ROCK%7Cgroup%3Anl",),
    "XITE Classic Country Países Bajos": (
        "vavoo_XITE%20CLASSIC%20COUNTRY%7Cgroup%3Anl",
    ),
    "XITE Gospel Países Bajos": (
        "vavoo_XITE%20GOSPEL%7Cgroup%3Anl",
    ),
    "Stingray DJAZZ Países Bajos": ("vavoo_STINGRAY%20DJAZZ%7Cgroup%3Anl",),
    "TRT World Turquía": ("vavoo_TRT%20WORLD%7Cgroup%3Atr", "vavoo_TRT%20WORLD%20HEVC%7Cgroup%3Atr",),
    "Eurosport 1 Turquía": ("vavoo_EUROSPORT%201%7Cgroup%3Atr",),
    "beIN Sports 1 Turquía": ("vavoo_BEIN%20SPORTS%201%20HD%7Cgroup%3Atr", "vavoo_BEIN%20SPORTS%201%7Cgroup%3Atr", "vavoo_BEIN%20SPORTS%201%20H265%7Cgroup%3Atr",),
    "NBA TV Turquía": ("vavoo_NBA%20TV%20FHD%7Cgroup%3Atr", "vavoo_NBA%20TV%20HD%7Cgroup%3Atr", "vavoo_NBA%20TV%7Cgroup%3Atr",),
    "Arena Sport 1 Balcanes": ("vavoo_ARENA%20SPORT%201%20HD%7Cgroup%3Abk", "vavoo_ARENA%20SPORT%201%7Cgroup%3Abk",),
    "Eurosport 1 Balcanes": ("vavoo_EUROSPORT%201%7Cgroup%3Abk",),
    "RT Documentary Rusia": ("vavoo_RT%20DOCUMENTARY%7Cgroup%3Aru",),
    "Digi Sport 1 Rumanía": ("vavoo_DIGI%20SPORT%201%20HD%7Cgroup%3Aro", "vavoo_DIGI%20SPORT%201%7Cgroup%3Aro",),
    "Max Sport 1 Bulgaria": ("vavoo_MAX%20SPORT%201%7Cgroup%3Abg",),
    "Stingray iConcerts Bulgaria": ("vavoo_STINGRAY%20ICONCERTS%7Cgroup%3Abg",),
    "SuperSport 1 Albania": ("vavoo_SUPERSPORT%201%7Cgroup%3Aal",),
    "beIN Sports 1 MENA": ("vavoo_BEIN%20SPORTS%201%20HD%7Cgroup%3Aar", "vavoo_BEIN%20SPORTS%201%7Cgroup%3Aar", "vavoo_BEIN%20SPORTS%201%20SD%7Cgroup%3Aar",),
})

# Aliases recuperados del inventario historico para volver a probarlos en el
# catalogo 2. Las variantes de calidad se mantienen en el orden publicado por
# TvVoo; no son URLs ni credenciales y VibeM3U las resuelve bajo demanda.
TVVOO_STREAM_RESOLVER_IDS.update({
    "Al Jazeera English MENA": (
        "vavoo_AL%20JAZEERA%20EN%7Cgroup%3Aar",
    ),
    "Arena Sport 1 Albania": (
        "vavoo_ARENA%20SPORT%201%7Cgroup%3Aal",
    ),
    "Arena Sport 1 Balcanes": (
        "vavoo_ARENA%20SPORT%201%20HD%7Cgroup%3Abk",
        "vavoo_ARENA%20SPORT%201%7Cgroup%3Abk",
    ),
    "Bloomberg TV Italia": (
        "vavoo_BLOOMBERG%20TV%7Cgroup%3Ait",
        "vavoo_BLOOMBERG%20TV%204K%7Cgroup%3Ait",
    ),
    "CNN Polonia": ("vavoo_CNN%7Cgroup%3Apl",),
    "DAZN 1 France": ("vavoo_DAZN%201%7Cgroup%3Afr",),
    "DAZN 1 Germany": (
        "vavoo_DAZN%201%7Cgroup%3Ade",
        "vavoo_DAZN%201%20HD%7Cgroup%3Ade",
    ),
    "DAZN 2": (
        "vavoo_DAZN%202%7Cgroup%3Ade",
        "vavoo_DAZN%202%20HD%7Cgroup%3Ade",
        "vavoo_DAZN%202%20FHD%7Cgroup%3Ade",
    ),
    "DAZN FAST+": ("vavoo_DAZN%20FAST%2B%7Cgroup%3Ade",),
    "ESPN 3": ("vavoo_ESPN%203%7Cgroup%3Aar",),
    "Eleven Sports 1": (
        "vavoo_ELEVEN%20SPORTS%201%20HD%7Cgroup%3Apt",
    ),
    "Eleven Sports 2": (
        "vavoo_ELEVEN%20SPORTS%202%20HD%7Cgroup%3Apt",
    ),
    "Eurosport 1 Balcanes": (
        "vavoo_EUROSPORT%201%7Cgroup%3Abk",
    ),
    "Eurosport 1 Turquía": (
        "vavoo_EUROSPORT%201%7Cgroup%3Atr",
    ),
    "MTV 00s MENA": ("vavoo_MTV%2000S%7Cgroup%3Aar",),
    "NBA TV Turquía": (
        "vavoo_NBA%20TV%20FHD%7Cgroup%3Atr",
        "vavoo_NBA%20TV%20HD%7Cgroup%3Atr",
        "vavoo_NBA%20TV%7Cgroup%3Atr",
    ),
    "RMC Sport 1": (
        "vavoo_RMC%20SPORT%201%7Cgroup%3Afr",
        "vavoo_RMC%20SPORT%201%20FHD%7Cgroup%3Afr",
        "vavoo_RMC%20SPORT%201%20HD%7Cgroup%3Afr",
    ),
    "RMC Sport 2": (
        "vavoo_RMC%20SPORT%202%7Cgroup%3Afr",
        "vavoo_RMC%20SPORT%202%20FHD%7Cgroup%3Afr",
        "vavoo_RMC%20SPORT%202%20HD%7Cgroup%3Afr",
    ),
    "RMC Sport 3 Francia": (
        "vavoo_RMC%20SPORT%203%20FHD%7Cgroup%3Afr",
        "vavoo_RMC%20SPORT%203%20HD%7Cgroup%3Afr",
        "vavoo_RMC%20SPORT%203%7Cgroup%3Afr",
    ),
    "RT France": ("vavoo_RT%20FRANCE%7Cgroup%3Afr",),
    "Sky Sports Action": (
        "vavoo_SKY%20SPORTS%20ACTION%7Cgroup%3Auk",
        "vavoo_SKY%20SPORT%20ACTION%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20ACTION%20HD%7Cgroup%3Auk",
    ),
    "Sky Sports Cricket": (
        "vavoo_SKY%20SPORTS%20CRICKET%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20CRICKET%20HD%7Cgroup%3Auk",
    ),
    "Sky Sports Racing": (
        "vavoo_SKY%20SPORTS%20RACING%7Cgroup%3Auk",
        "vavoo_SKY%20SPORTS%20RACING%20HD%7Cgroup%3Auk",
    ),
    "Stingray DJAZZ Países Bajos": (
        "vavoo_STINGRAY%20DJAZZ%7Cgroup%3Anl",
    ),
    "TRT World Turquía": (
        "vavoo_TRT%20WORLD%7Cgroup%3Atr",
        "vavoo_TRT%20WORLD%20HEVC%7Cgroup%3Atr",
    ),
    "beIN Sports 1 Turquía": (
        "vavoo_BEIN%20SPORTS%201%20HD%7Cgroup%3Atr",
        "vavoo_BEIN%20SPORTS%201%7Cgroup%3Atr",
        "vavoo_BEIN%20SPORTS%201%20H265%7Cgroup%3Atr",
    ),
})

# Identidades incorporadas desde la revisión pública TvVoo 5.0.23. Solo se incorporan
# señales con una identidad regional explícita y una comprobación HLS
# satisfactoria; las URLs de sesión se renuevan al ejecutar el actualizador.
TVVOO_STREAM_RESOLVER_IDS.update({
    "Max Sport 3 Bulgaria": (
        "vavoo_MAX%20SPORT%203%7Cgroup%3Abg",
    ),
    "Mezzo Francia": (
        "vavoo_MEZZO%7Cgroup%3Afr",
    ),
    "Trace Sport Stars Francia": (
        "vavoo_TRACE%20SPORT%20STARS%7Cgroup%3Afr",
    ),
    "beIN Sports 2 Francia": (
        "vavoo_BEIN%20SPORTS%202%7Cgroup%3Afr",
    ),
    "beIN Sports 3 Francia": (
        "vavoo_BEIN%20SPORTS%203%7Cgroup%3Afr",
    ),
    "Rai Sport Italia": (
        "vavoo_RAI%20SPORT%7Cgroup%3Ait",
    ),
    "Sky Sport Serie A Italia": (
        "vavoo_SKY%20SPORT%20SERIE%20A%7Cgroup%3Ait",
    ),
    "Sky Super Tennis Italia": (
        "vavoo_SKY%20SUPER%20TENNIS%7Cgroup%3Ait",
    ),
    "Super Tennis Italia": (
        "vavoo_SUPER%20TENNIS%7Cgroup%3Ait",
    ),
    "XITE Paises Bajos": (
        "vavoo_XITE%7Cgroup%3Anl",
    ),
    "Ziggo Sport Paises Bajos": (
        "vavoo_ZIGGO%20SPORT%7Cgroup%3Anl",
    ),
    "Ziggo Sport Golf Paises Bajos": (
        "vavoo_ZIGGO%20SPORT%20GOLF%7Cgroup%3Anl",
    ),
    "Ziggo Sport Racing Paises Bajos": (
        "vavoo_ZIGGO%20SPORT%20RACING%7Cgroup%3Anl",
    ),
    "Ziggo Sport Tennis Paises Bajos": (
        "vavoo_ZIGGO%20SPORT%20TENNIS%7Cgroup%3Anl",
    ),
    "BBC First Polonia": (
        "vavoo_BBC%20FIRST%7Cgroup%3Apl",
    ),
    "Eurosport 2 Polonia": (
        "vavoo_EUROSPORT%202%7Cgroup%3Apl",
    ),
    "TVP Sport Polonia": (
        "vavoo_TVP%20SPORT%7Cgroup%3Apl",
    ),
    "Sport TV 6 Portugal": (
        "vavoo_SPORT%20TV%206%7Cgroup%3Apt",
    ),
    "Sport TV 7 Portugal": (
        "vavoo_SPORT%20TV%207%7Cgroup%3Apt",
    ),
    "Sport TV NBA Portugal": (
        "vavoo_SPORT%20TV%20NBA%7Cgroup%3Apt",
    ),
    "W-Sport Portugal": (
        "vavoo_W-SPORT%7Cgroup%3Apt",
    ),
    "Sky Sports Premier League Reino Unido": (
        "vavoo_SKY%20SPORTS%20PREMIER%20LEAGUE%7Cgroup%3Auk",
    ),
})

TVVOO_STREAM_RESOLVER_IDS = {
    name: aliases
    for name, aliases in TVVOO_STREAM_RESOLVER_IDS.items()
    if name in RESTORED_EXTERNAL_CHANNEL_NAMES
    or not any(
        pattern.search(name)
        for pattern in PERMANENTLY_REMOVED_CHANNEL_NAME_PATTERNS
    )
}


# The checked-in catalogue is the source of truth for the complete, manually
# curated TvVoo alias map. The larger Python map above remains as a fallback
# for tools that inspect this module without the catalogue file present.
_M3U_ATTRIBUTE_PATTERN = re.compile(r'([\w-]+)="([^"]*)"')


def load_checked_in_tvvoo_aliases(
    path: Path = CHANNEL_CATALOG_PATH,
) -> dict[str, tuple[str, ...]]:
    if not path.is_file():
        return {}
    aliases: dict[str, tuple[str, ...]] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("#EXTINF:") or 'x-resolver="tvvoo"' not in line:
            continue
        attributes = dict(_M3U_ATTRIBUTE_PATTERN.findall(line))
        stable_id = attributes.get("x-resolver-stable-id", "")
        if stable_id and attributes.get("tvg-id") == stable_id + "@TvVoo":
            # Ficha tvvoo:// con identidad exacta (bloque TvVoo de Lista 2, 2026-11-17): la app
            # resuelve con los alias de su propia línea; no va a compatibilityAliases, que
            # VibeM3U limita a 256 KiB.
            continue
        name = attributes.get("tvg-name") or line.rsplit(",", 1)[-1].strip()
        values = tuple(
            alias
            for alias in attributes.get("x-resolver-ids", "").split(";")
            if alias
        )
        if not name or not values:
            continue
        previous = aliases.get(name)
        if previous is not None and previous != values:
            raise ValueError(f"channel-catalog.m3u: aliases TvVoo distintos para {name}")
        aliases[name] = values
    return aliases


def load_checked_in_tvvoo_aliases_by_tvg_id(
    path: Path = CHANNEL_CATALOG_PATH,
) -> dict[str, tuple[str, ...]]:
    """Load TvVoo aliases by stable row identity, never by mutable display name."""
    if not path.is_file():
        return {}
    aliases: dict[str, tuple[str, ...]] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("#EXTINF:") or 'x-resolver="tvvoo"' not in line:
            continue
        attributes = dict(_M3U_ATTRIBUTE_PATTERN.findall(line))
        tvg_id = attributes.get("tvg-id", "")
        values = tuple(
            alias
            for alias in attributes.get("x-resolver-ids", "").split(";")
            if alias
        )
        if not tvg_id or not values:
            continue
        previous = aliases.get(tvg_id)
        if previous is not None and previous != values:
            raise ValueError(
                f"channel-catalog.m3u: aliases TvVoo distintos para {tvg_id}"
            )
        aliases[tvg_id] = values
    return aliases


_checked_in_tvvoo_aliases = load_checked_in_tvvoo_aliases()
if _checked_in_tvvoo_aliases:
    TVVOO_STREAM_RESOLVER_IDS = _checked_in_tvvoo_aliases
TVVOO_STREAM_RESOLVER_IDS_BY_TVG_ID = load_checked_in_tvvoo_aliases_by_tvg_id()


def build_resolver_catalog(*, catalog_version: str | None = None) -> dict:
    """Build the declarative catalogue consumed by VibeM3U.

    Only stable identifiers and allow-listed HTTPS endpoints belong here. The
    short-lived HLS responses returned by TvVoo/Highfly stay in the playlist as
    compatibility fallbacks and are never copied into this catalogue.
    """
    return {
        "schemaVersion": RESOLVER_SCHEMA_VERSION,
        "catalogVersion": catalog_version or RESOLVER_CATALOG_VERSION,
        "providers": [
            {
                "id": "tvn",
                "name": "TVN",
                "engine": "tvn",
                "enabledByDefault": True,
                "cacheTtlSeconds": 0,
                "match": {"tvgIds": ["0104"]},
                "config": {
                    # TVN movió su reproductor en vivo (2026-09); la app lee la
                    # dirección vigente desde discoveryUrl y usa estas de respaldo.
                    "pageUrl": "https://tvn-live-test-506364290967.southamerica-west1.run.app",
                    "discoveryUrl": "https://www.tvn.cl/en-vivo",
                    "fallbackPageUrls": "https://live.tvn.cl/?tvn_seccion=prehome",
                    "pageReferer": "https://www.tvn.cl/",
                    "playlistTemplate": (
                        "https://mdstrm.com/live-stream-playlist/"
                        "{streamId}.m3u8"
                    ),
                    "playbackOrigin": "https://live.tvn.cl",
                    "defaultStreamId": "57a498c4d7b86d600e5461cb",
                },
            },
            {
                "id": "meganoticias",
                "name": "Meganoticias dinamico",
                "engine": "meganoticias",
                "enabledByDefault": True,
                "cacheTtlSeconds": 0,
                "match": {
                    "tvgIds": ["Meganoticias.cl", "MeganoticiasAhora.cl"]
                },
                "config": {
                    "pageUrl": MEGANOTICIAS_LIVE_PAGE,
                    "apiUrl": MEGANOTICIAS_API_URL,
                    "playlistTemplate": (
                        "https://mdstrm.com/live-stream-playlist/"
                        "{streamId}.m3u8"
                    ),
                    "playbackOrigin": "https://www.meganoticias.cl",
                },
            },
            {
                "id": "tvvoo",
                "name": "TvVoo",
                "engine": "tvvoo",
                "enabledByDefault": True,
                "cacheTtlSeconds": 900,
                "match": {
                    "tvgIds": [
                        "PremierSports1.ie",
                        "PremierSports2.ie",
                    ],
                    "tvgIdSuffixes": ["@TvVoo"],
                },
                "config": {
                    "endpointBase": TVVOO_STREAM_BASE_URL,
                    "maxAliases": 8,
                    "maxCandidates": 16,
                    "streamsPath": "streams",
                    "urlField": "url",
                    "allowHttpFallback": True,
                    "recipeId": TVVOO_RECIPE_ID,
                    "validationMode": TVVOO_VALIDATION_MODE,
                    "maxPayloadDepth": 6,
                    "maxExtractedStrings": 256,
                },
                "compatibilityAliases": {
                    name: list(aliases)
                    for name, aliases in TVVOO_STREAM_RESOLVER_IDS.items()
                },
            },
            {
                "id": "highfly",
                "name": "Highfly",
                "engine": "highfly",
                "enabledByDefault": True,
                "cacheTtlSeconds": 300,
                "match": {
                    "tvgIds": list(HIGHFLY_RESOLVER_CHANNELS),
                    "hosts": ["papacito.cfd"],
                },
                "config": {
                    "directTemplate": (
                        "https://papacito.cfd/m3u/{id}/live.m3u8"
                    ),
                    "manifestUrl": HIGHFLY_MANIFEST_URL,
                    "allowHttpFallback": True,
                },
            },
        ],
    }


CI_GEO_RESTRICTED_CHANNELS = {
    "Mega",
    "NTV",
    "CHV",
    "CHV Deportes",
    "Canal 13",
    "24 Horas",
    "La Red",
    "TV Chile",
    "UChile TV",
    # GitHub Actions corre fuera de Chile y no puede validar estos maestros
    # cuando el emisor responde 401/403; la app resuelve su acceso al abrirlos.
    "TVN",
    "Meganoticias",
    # CNA publica el stream con restricciones regionales; la CDN puede
    # responder 403 desde GitHub aunque entregue segmentos desde Chile.
    "CNA",
}
# TVN mantiene su maestro original; la autenticacion de playback queda
# exclusivamente en la aplicacion y nunca se ejecuta desde Actions.
APP_HANDLED_CHANNELS = {"TVN", "Meganoticias"}
PREFERRED_LOGOS = {
    "TVN": f"{LOCAL_LOGOS_PUBLIC_BASE}/tvn.png",
    "Mega": f"{LOCAL_LOGOS_PUBLIC_BASE}/mega.png",
    "CHV": f"{LOCAL_LOGOS_PUBLIC_BASE}/chv.png",
    "Canal 13": f"{LOCAL_LOGOS_PUBLIC_BASE}/canal13.png",
    "La Red": f"{LOCAL_LOGOS_PUBLIC_BASE}/la-red.png",
    "24 Horas": f"{LOCAL_LOGOS_PUBLIC_BASE}/24-horas.svg",
    "Meganoticias": f"{LOCAL_LOGOS_PUBLIC_BASE}/meganoticias.png",
    "T13": f"{LOCAL_LOGOS_PUBLIC_BASE}/t13.svg",
    "CHV Noticias": f"{LOCAL_LOGOS_PUBLIC_BASE}/chv-noticias.svg",
    "NTV": f"{LOCAL_LOGOS_PUBLIC_BASE}/ntv.svg",
    "TVN3": f"{LOCAL_LOGOS_PUBLIC_BASE}/tvn3.svg",
    "CHV Deportes": f"{LOCAL_LOGOS_PUBLIC_BASE}/chv-deportes.svg",
    "DW Español": f"{LOCAL_LOGOS_PUBLIC_BASE}/dw.svg",
    "DW English": f"{LOCAL_LOGOS_PUBLIC_BASE}/dw.svg",
    "Autentic History": f"{LOCAL_LOGOS_PUBLIC_BASE}/autentic-history.svg",
    "France 24 Español": f"{LOCAL_LOGOS_PUBLIC_BASE}/france24.svg",
    "France 24 English": f"{LOCAL_LOGOS_PUBLIC_BASE}/france24.svg",
    "Euronews Español": f"{LOCAL_LOGOS_PUBLIC_BASE}/euronews-espanol.png",
    "NHK World Japan": f"{LOCAL_LOGOS_PUBLIC_BASE}/nhk-world.svg",
    "Al Jazeera English": f"{LOCAL_LOGOS_PUBLIC_BASE}/aljazeera.svg?v=2",
    "RedBull TV World": f"{LOCAL_LOGOS_PUBLIC_BASE}/red-bull-tv.png",
    "RedBull TV Español": f"{LOCAL_LOGOS_PUBLIC_BASE}/red-bull-tv.png",
    "XITE Hits Germany": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "XITE Nuevo Latino": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "XITE Siempre Latino": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "Arirang TV": f"{LOCAL_LOGOS_PUBLIC_BASE}/arirang.png",
    "M1": f"{LOCAL_LOGOS_PUBLIC_BASE}/m1.png",
    "M2": f"{LOCAL_LOGOS_PUBLIC_BASE}/m2.png",
    "13 Go": f"{LOCAL_LOGOS_PUBLIC_BASE}/13go-mosca.png",
    "13 Cultura": f"{LOCAL_LOGOS_PUBLIC_BASE}/13cultura.png",
    "13C": f"{LOCAL_LOGOS_PUBLIC_BASE}/13c.png",
    "RWND": f"{LOCAL_LOGOS_PUBLIC_BASE}/rewind-v2.png",
    "BBC Earth FAST": f"{LOCAL_LOGOS_PUBLIC_BASE}/bbc-earth-2023-i.svg",
    "BBC Earth Polonia": f"{LOCAL_LOGOS_PUBLIC_BASE}/bbc-earth-2023-i.svg",
    # Misma composición blanca y transparente que BBC Earth, con NEWS en el wordmark.
    "BBC News": f"{LOCAL_LOGOS_PUBLIC_BASE}/bbc-news-earth-style.svg",
    "BBC Travel": f"{LOCAL_LOGOS_PUBLIC_BASE}/bbc.svg",
    "BBC Three Reino Unido": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/united-kingdom/bbc-three-uk.png"
    ),
    "National Geographic Reino Unido": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/united-kingdom/national-geographic-uk.png"
    ),
    "Discovery Channel España": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/spain/discovery-channel-es.png"
    ),
    "Discovery Science Francia": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/argentina/discovery-science-ar.png"
    ),
    "Nat Geo Wild España": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/germany/nat-geo-wild-de.png"
    ),
    "Sky Documentaries Alemania": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/united-kingdom/sky-documentaries-uk.png"
    ),
    "Sky Nature Alemania": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/italy/sky-nature-it.png"
    ),
    "History Alemania": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/germany/history-de.png"
    ),
    "Bloomberg TV US": f"{LOCAL_LOGOS_PUBLIC_BASE}/bloomberg.svg",
    "Bloomberg Originals": f"{LOCAL_LOGOS_PUBLIC_BASE}/bloomberg.svg",
    "CBS News 24/7": f"{LOCAL_LOGOS_PUBLIC_BASE}/cbs-news.svg",
    "TRT World": f"{LOCAL_LOGOS_PUBLIC_BASE}/trt-world.svg",
    "CNA": f"{LOCAL_LOGOS_PUBLIC_BASE}/cna.svg",
    "Africanews English": f"{LOCAL_LOGOS_PUBLIC_BASE}/africanews.svg",
    "Qello Concerts by Stingray": f"{LOCAL_LOGOS_PUBLIC_BASE}/qello.png",
    "Stingray iConcerts Portugal": f"{LOCAL_LOGOS_PUBLIC_BASE}/qello.png",
    "Stingray iConcerts Bulgaria": f"{LOCAL_LOGOS_PUBLIC_BASE}/qello.png",
    "Stingray Retro Portugal": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/canada/stingray-retro-ca.png"
    ),
    "Stingray Classica": f"{LOCAL_LOGOS_PUBLIC_BASE}/stingray-classica-official.svg",
    "Stingray Classica Francia": f"{LOCAL_LOGOS_PUBLIC_BASE}/stingray-classica-official.svg",
    "Stingray DJAZZ": f"{LOCAL_LOGOS_PUBLIC_BASE}/stingray-djazz.svg",
    "XITE 80s Flashback": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "XITE 90s Throwback": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "MTV Biggest Pop": f"{LOCAL_LOGOS_PUBLIC_BASE}/mtv-biggest-pop.svg",
    "MTV Spankin' New": f"{LOCAL_LOGOS_PUBLIC_BASE}/mtv-spankin-new.svg",
    "MTV Flow Latino": f"{LOCAL_LOGOS_PUBLIC_BASE}/mtv-flow-latino.svg",
    "MTV 00s Portugal": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/argentina/mtv-00s-ar.png"
    ),
    "VH1 Reino Unido": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/united-kingdom/vh1-uk.png"
    ),
    "Deluxe Music Alemania": (
        "https://raw.githubusercontent.com/tv-logo/tv-logos/main/"
        "countries/germany/deluxe-music-de.png"
    ),
    "XITE Classic Country Países Bajos": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "XITE Gospel Países Bajos": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "XITE Rock x Metal": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "MTV Rocks": f"{LOCAL_LOGOS_PUBLIC_BASE}/mtv-rocks.svg",
    "XITE Just Chill": f"{LOCAL_LOGOS_PUBLIC_BASE}/xite.svg",
    "Sky Sports F1": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-f1.png",
    "Sky F1 UK": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-f1.png",
    "Sky Sports F1 UK (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-f1.png",
    "Sky Sports F1 Italia (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-f1.png",
    "Sky Sports Action UK (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sports Cricket UK (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sports Football Irlanda (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sports Main Event Irlanda (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-main-event.png",
    "Sky Sports News UK (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sports NFL UK (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport Austria 1 (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport Basket Italia (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport Top Event Alemania (Directo)": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "ESPN": f"{LOCAL_LOGOS_PUBLIC_BASE}/espn.svg",
    "ESPN 2": f"{LOCAL_LOGOS_PUBLIC_BASE}/espn.svg",
    "Sky Sports Premier League": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-premier-league.png",
    "Premier Sports 1": f"{LOCAL_LOGOS_PUBLIC_BASE}/premier-sports-1.png",
    "Premier Sports 2": f"{LOCAL_LOGOS_PUBLIC_BASE}/premier-sports-2.png",
    "Sky Sport 1 NZ": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sport-1-nz.png",
    "Sky Sports Tennis": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-tennis.png",
    "Reuters": f"{LOCAL_LOGOS_PUBLIC_BASE}/reuters.png",
    "Real Wild": f"{LOCAL_LOGOS_PUBLIC_BASE}/real-wild.png",
    "TyC Sports": f"{LOCAL_LOGOS_PUBLIC_BASE}/tyc-sports.png",
    "Sky Sports Main Event": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-main-event.png",
    "Sky Sports Arena": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "TNT Sports 3": f"{LOCAL_LOGOS_PUBLIC_BASE}/tnt-sports-3.png",
    # Familias exactas (2026-10-19): mismo lienzo y misma marca, solo cambia el número.
    "TNT Sports 2 Reino Unido": f"{LOCAL_LOGOS_PUBLIC_BASE}/tnt-sports-2.png",
    "TNT Sports 4 Reino Unido": f"{LOCAL_LOGOS_PUBLIC_BASE}/tnt-sports-4.png",
    "Eurosport 1 España": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport-1.png",
    "CNN": f"{LOCAL_LOGOS_PUBLIC_BASE}/cnn.png",
    "Eurosport 1": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport-1.png",
    "MTV Hits": f"{LOCAL_LOGOS_PUBLIC_BASE}/mtv-hits.png",
    "M6 Music": f"{LOCAL_LOGOS_PUBLIC_BASE}/m6-music.png",
    "Trace Urban": f"{LOCAL_LOGOS_PUBLIC_BASE}/trace-urban.png",
    "DAZN FAST+": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn-fast.png",
    "Sport TV 1": f"{LOCAL_LOGOS_PUBLIC_BASE}/sport-tv-1.png",
    "Sport TV 2": f"{LOCAL_LOGOS_PUBLIC_BASE}/sport-tv-2.png",
    "Sky Sports Football": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sports Mix": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sports News": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sports NFL": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport 24 Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport Calcio Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport Max Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport MotoGP Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport NBA Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Sky Sport Uno Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports.svg",
    "Eurosport 2 UK": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport.svg",
    "Eurosport 2 España": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport-2.png",
    "Eurosport 2 Germany": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport.svg",
    "Eurosport 2 Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport.svg",
    "Eurosport 4 TIMVISION Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport.svg",
    "DAZN Ligue 1 Live 1": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN Ligue 1 Live 2": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN Ligue 1 Live 3": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN Ligue 1 Live 4": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 3 España": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 2 España": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN LaLiga 1": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN LaLiga 2": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 1 Portugal": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 2 Portugal": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 3 Portugal": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 4 Portugal": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 5 Portugal": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 6 Portugal": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "DAZN 1 Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn.svg",
    "TNT Sports 1": f"{LOCAL_LOGOS_PUBLIC_BASE}/tnt-sports-1.png",
    "NRJ Hits": f"{LOCAL_LOGOS_PUBLIC_BASE}/nrj-hits.png",
    "MCM": f"{LOCAL_LOGOS_PUBLIC_BASE}/mcm.png",
    "DAZN F1": f"{LOCAL_LOGOS_PUBLIC_BASE}/dazn-f1.png",
    "Sport TV 4": f"{LOCAL_LOGOS_PUBLIC_BASE}/sport-tv-4.png",
    "Sport TV 5": f"{LOCAL_LOGOS_PUBLIC_BASE}/sport-tv-5.png",
    "Sky Sport F1 Germany": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sport-f1-de.png",
    "Sky Sport F1 Italia": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sports-f1.png",
    "Sky Sport Golf Germany": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sport-golf-de.png",
    "Sky Sport Tennis Germany": f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sport-tennis-de.png",
    "Sky Sport Premier League Germany": (
        f"{LOCAL_LOGOS_PUBLIC_BASE}/sky-sport-premier-league-de.png"
    ),
    "Eurosport 1 Germany": f"{LOCAL_LOGOS_PUBLIC_BASE}/eurosport-1-de.png",
}
CONTINUOUS_PROGRAMME_DETAILS = {
    "TVN3": (
        "Live",
        "",
    ),
    "CHV Deportes": (
        "Live",
        "",
    ),
    "XITE Hits Germany": (
        "XITE Hits Germany - videoclips",
        "Rotacion continua de videoclips musicales; no publica una parrilla horaria XMLTV estable.",
    ),
    "Arirang TV": (
        "Arirang TV en vivo",
        "Programacion continua de Arirang TV; la senal publica no ofrece una parrilla XMLTV estable.",
    ),
    "RedBull TV World": (
        "RedBull TV World en vivo",
        "Programacion continua de Red Bull TV; la senal inglesa no publica una parrilla XMLTV local estable.",
    ),
    "RedBull TV Español": (
        "RedBull TV Español en vivo",
        "Programacion continua de la senal chilena en espanol; la parrilla se obtiene desde Red Bull TV.",
    ),
    "M1": (
        "M1 - rotacion musical",
        "Rotacion continua de videos musicales de M1; los programas especiales pueden cambiar de horario.",
    ),
    "M2": (
        "M2 - rotacion musical",
        "Rotacion continua de videos musicales de M2; los programas especiales pueden cambiar de horario.",
    ),
    "XITE 80s Flashback": (
        "XITE 80s Flashback - videoclips",
        "Programacion musical de XITE; se conserva continuidad si la guia FAST no esta disponible.",
    ),
    "XITE 90s Throwback": (
        "XITE 90s Throwback - videoclips",
        "Programacion musical de XITE; se conserva continuidad si la guia FAST no esta disponible.",
    ),
    "MTV Biggest Pop": (
        "MTV Biggest Pop - videoclips",
        "Rotacion continua de videoclips pop de MTV; la senal no publica una parrilla XMLTV estable.",
    ),
    "MTV Spankin' New": (
        "MTV Spankin' New - videoclips",
        "Rotacion continua de novedades musicales de MTV; la senal no publica una parrilla XMLTV estable.",
    ),
    "XITE Rock x Metal": (
        "XITE Rock x Metal - videoclips",
        "Programacion musical de XITE; se conserva continuidad si la guia FAST no esta disponible.",
    ),
    "MTV Rocks": (
        "MTV Rocks - videoclips",
        "Rotacion continua de rock y videoclips de MTV; la senal no publica una parrilla XMLTV estable.",
    ),
    "XITE Just Chill": (
        "XITE Just Chill - videoclips",
        "Programacion musical de XITE; se conserva continuidad si la guia FAST no esta disponible.",
    ),
    "Premier Sports 1": (
        "Premier Sports 1 en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "Premier Sports 2": (
        "Premier Sports 2 en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "13 Cultura": (
        "13 Cultura en vivo",
        "Programacion continua de 13 Cultura; no publica una parrilla horaria XMLTV estable.",
    ),
    "13C": (
        "13C en vivo",
        "Programacion publica consultada en la guia de Zapping Chile.",
    ),
    "XITE Nuevo Latino": (
        "XITE Nuevo Latino - videoclips",
        "Rotacion continua de videoclips latinos; no publica una parrilla horaria XMLTV estable.",
    ),
    "XITE Siempre Latino": (
        "XITE Siempre Latino - videoclips",
        "Rotacion continua de videoclips latinos; no publica una parrilla horaria XMLTV estable.",
    ),
    "MTV Flow Latino": (
        "MTV Flow Latino - videoclips",
        "Rotacion continua de videoclips latinos de MTV; no publica una parrilla horaria XMLTV estable.",
    ),
    "Reuters": (
        "Reuters en vivo",
        "Senal informativa continua de Reuters; no publica una parrilla horaria XMLTV estable.",
    ),
    "Real Wild": (
        "Real Wild en vivo",
        "Senal documental continua; no publica una parrilla horaria XMLTV estable.",
    ),
    "RWND": (
        "Live",
        "",
    ),
    "13 Go": (
        "Diego y Glot",
        "Continuidad de Diego y Glot para cubrir toda la ventana visible de 13 Go.",
    ),
    "Autentic History": (
        "Live",
        "",
    ),
    "Sky Sports Mix": (
        "Sky Sports Mix en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "Sky Sports News": (
        "Sky Sports News en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "Eurosport 2 UK": (
        "Eurosport 2 UK en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "DAZN Ligue 1 Live 1": (
        "DAZN Ligue 1 Live 1 en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "DAZN Ligue 1 Live 2": (
        "DAZN Ligue 1 Live 2 en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "DAZN Ligue 1 Live 3": (
        "DAZN Ligue 1 Live 3 en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "DAZN Ligue 1 Live 4": (
        "DAZN Ligue 1 Live 4 en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
    "DAZN 6 Portugal": (
        "DAZN 6 Portugal en vivo",
        "Senal deportiva continua; TvVoo no publica una parrilla XMLTV estable para esta senal.",
    ),
}
FORCED_EPG_TITLES = {
    "13Kids.cl": "Diego y Glot",
}
NEWS_CHANNEL_ORDER = ("24 Horas", "Meganoticias", "CHV Noticias", "T13")
CONTENT_CATEGORY_ORDER = (
    "Nacionales",
    "Noticias nacionales",
    "Noticias internacionales",
    "Deportes",
    "Música",
    "Películas",
    "Adultos",
    "Misceláneos",
)
CONTENT_CATEGORY_INDEX = {
    category: index for index, category in enumerate(CONTENT_CATEGORY_ORDER)
}

# Estas cinco senales siguen siendo "Miscelaneos" por contenido, pero el
# usuario las quiere inmediatamente despues de NTV y en un orden estable.
# Se separa el orden visual de la categoria para no falsear su group-title.
POST_NATIONAL_NEWS_CHANNEL_IDS = {
    "45",  # NTV
    "1437",  # TVN3
    "13C.cl@SD",
    "13Cultura.cl@DPS",
    "RewindTV.cl@SD",
}
POST_NATIONAL_NEWS_CHANNEL_ORDER = (
    "45",
    "1437",
    "13C.cl@SD",
    "13Cultura.cl@DPS",
    "RewindTV.cl@SD",
)
POST_NATIONAL_NEWS_CHANNEL_INDEX = {
    channel_id: index
    for index, channel_id in enumerate(POST_NATIONAL_NEWS_CHANNEL_ORDER)
}
DW_CHANNEL_ORDER = ("DW.de", "DWEnglish.de")
DW_CHANNEL_IDS = frozenset(DW_CHANNEL_ORDER)
INTERNATIONAL_NEWS_PINNED_ORDER = ("NHKWorldJapan.jp", "ArirangTV.kr")
INTERNATIONAL_NEWS_PINNED_IDS = frozenset(INTERNATIONAL_NEWS_PINNED_ORDER)
POST_NATIONAL_NEWS_SECTION = "Despues de noticias nacionales"
ORDER_SECTION_ORDER = (
    "Nacionales",
    "Noticias nacionales",
    POST_NATIONAL_NEWS_SECTION,
    "Noticias internacionales",
    "Deportes",
    "Música",
    "Películas",
    "Adultos",
    "Misceláneos",
)
ORDER_SECTION_INDEX = {
    section: index for index, section in enumerate(ORDER_SECTION_ORDER)
}
ORDER_SECTION_GROUPS = {
    "Nacionales": "Nacionales",
    "Noticias nacionales": "Noticias nacionales",
    POST_NATIONAL_NEWS_SECTION: "Misceláneos",
    "Noticias internacionales": "Noticias internacionales",
    "Deportes": "Deportes",
    "Música": "Música",
    "Películas": "Películas",
    "Adultos": "Adultos",
    "Misceláneos": "Misceláneos",
}

# La clasificación se hace por ``tvg-id`` o por reglas acotadas de contenido,
# nunca por el estado de salud. Todos los canales conservan su posición en
# ``channel-catalog.m3u`` independientemente de su lista manual y su salud.
NATIONAL_CHANNEL_IDS = {
    "0104",  # TVN
    "0105",  # Mega
    "0106",  # CHV
    "0107",  # Canal 13
    "0102",  # La Red
    "13Kids.cl",
}
NATIONAL_NEWS_CHANNEL_IDS = {
    "0201",  # 24 Horas
    "Meganoticias.cl",
    "1153",  # CHV Noticias
    "0124",  # T13
}
INTERNATIONAL_NEWS_CHANNEL_IDS = {
    "TVChile.cl",
    "DW.de",
    "France24.fr",
    "France24.fr@English",
    "ReutersTV.us",
    "CNN.us@TvVoo",
    "EuronewsSpanish.fr",
    "NHKWorldJapan.jp",
    "ArirangTV.kr",
    "AlJazeera.qa",
    "DWEnglish.de",
    "BBCNews.uk",
    "Vavoo.uk.BBCWORLDNEWS@TvVoo",
    "Vavoo.it.BLOOMBERGTV@TvVoo",
    "Vavoo.pl.CNN@TvVoo",
    "Vavoo.de.RTDE@TvVoo",
    "Vavoo.tr.TRTWORLD@TvVoo",
}
INTERNATIONAL_NEWS_CHANNEL_IDS.difference_update(PERMANENTLY_REMOVED_CHANNEL_IDS)
MUSIC_CHANNEL_IDS = {
    "XITEHits.nl@Germany",
    "XITENuevoLatino.us",
    "XITESiempreLatino.us",
    "XITE80sFlashback.us",
    "XITE90sThrowback.us",
    "XITERockxMetal.nl",
    "XITEJustChill.nl",
    "M1.ua@SD",
    "M2.ua@SD",
    "QelloConcertsbyStingray.ca",
    "StingrayClassica.ca",
    "MTVBiggestPop.us",
    "MTVSpankinNew.us",
    "MTVFlowLatino.us",
    "MTVHits.fr@TvVoo",
    "M6Music.fr@TvVoo",
    "TraceUrban.fr@TvVoo",
    "NRJHits.fr@TvVoo",
    "MCM.fr@TvVoo",
    "Vavoo.uk.4MUSIC@TvVoo",
    "Vavoo.fr.MEZZOLIVE@TvVoo",
    "Vavoo.fr.STINGRAYCLASSICA@TvVoo",
    "Vavoo.pt.MTVPORTUGAL@TvVoo",
    "Vavoo.pt.MTV00S@TvVoo",
    "Vavoo.pt.STINGRAYICONCERTS@TvVoo",
    "Vavoo.pt.STINGRAYRETRO@TvVoo",
    "Vavoo.de.DELUXEMUSIC@TvVoo",
    "Vavoo.uk.VH1@TvVoo",
    "Vavoo.nl.XITEROCK@TvVoo",
    "Vavoo.nl.XITECLASSICCOUNTRY@TvVoo",
    "Vavoo.nl.XITEGOSPEL@TvVoo",
    "Vavoo.nl.STINGRAYDJAZZ@TvVoo",
    "Vavoo.bg.STINGRAYICONCERTS@TvVoo",
}
MUSIC_XITE_PATTERN = re.compile(r"xite", re.IGNORECASE)
MUSIC_MTV_PATTERN = re.compile(r"mtv", re.IGNORECASE)
SPORTS_NAME_PATTERN = re.compile(
    r"(?:\bsport(?:s)?\b|\beurosport\b|\bespn\b|\bdazn\b|\bf1\b|\bmotogp\b|"
    r"\bformula\s*1\b|\bsky\s+sport|\bsky\s+sports|\btyc\s+sports\b|"
    r"\bnba\b|\bsupersport\b|\brugby\b|\bboxing\b|\bufc\b|\bwwe\b|"
    r"\bwrestling\b|\bcycling\b|\bathletics\b|\bmotorsport\b|\bmoto\b|"
    r"\brally\b|\bracing\b|\bhorse\b|\bequestrian\b|\bvolley(?:ball)?\b|"
    r"\bbasket(?:ball)?\b|\bbaseball\b|\bhockey\b|\bski\b|\bsurf\b|"
    r"\bolympic\b|\bdarts\b|\bhandball\b|\bbadminton\b|\bswimming\b|"
    r"\bsoccer\b|\bfootball\b|\bfutbol\b|\bfútbol\b)",
    re.IGNORECASE,
)
MUSIC_NAME_PATTERN = re.compile(
    r"(?:\bxite\b|\bmtv\b|\bmusic\b|\bmusica\b|\bqello\b|\bstingray\b|"
    r"\btrace\b|\bnrj\b|\bmcm\b|\bmezzo\b|\b4music\b|"
    r"\bconcerts?\b|\biconcerts\b|\bjazz\b|\bclassical\b|\bopera\b|"
    r"\bdjazz\b|\brock\b|\bpop\b|\bcountry\b|\bkaraoke\b|\bhits\b)",
    re.IGNORECASE,
)
MOVIE_NAME_PATTERN = re.compile(
    r"(?:\bmovies?\b|\bfilms?\b|\bcinema\b|\bcine\b|\bciné\b|"
    r"\bsky\s+cinema\b|\btcm\b|\bamc\b|\bhollywood\b|\bstar\s+movies\b|"
    r"\bcinemax\b|\bparamount\b|\bfilm4\b|\bcanal\s*\+|"
    r"\bcinestar\b|\bkino\b)",
    re.IGNORECASE,
)
ADULT_NAME_PATTERN = re.compile(
    # «Adult Swim» es animación, no un canal para adultos (2026-10-28).
    r"(?:\badult\b(?!\W*swim)|\berotic(?:a|s)?\b|\bporn(?:o)?\b|\bxxx\b|"
    r"\bplayboy\b|\bprivate\s+(?:tv|channel|xxx)\b|\bbrazzers\b|"
    r"\bhustler\b|\bpenthouse\b|\bvenus\b|\bsextreme?\b|"
    r"\bredlight\b|\bdorcel\b|\bvivid\b|\berotik\b|\bbeate\b|\b18\s*\+)",
    re.IGNORECASE,
)
INTERNATIONAL_NEWS_NAME_PATTERN = re.compile(
    r"(?:\bbbc\s+(?:news|world\s+news)\b|\bcnn\b|\bdw(?:\s|$)|\bfrance\s*24\b|"
    r"\breuters\b|\beuronews\b|\bnhk\b|\bal\s+jazeera\b|\bbloomberg\b|"
    r"\brt\s+de\b|\btrt\s+world\b)",
    re.IGNORECASE,
)
PLAYER_USER_AGENT = "VLC/3.0.20 LibVLC/3.0.20"
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
OFFICIAL_STREAM_PAGES = {
    "Mega": ["https://www.mega.cl/senal-en-vivo/"],
    "CHV": ["https://www.chilevision.cl/senal-online"],
    # Las paginas oficiales pueden contener un reproductor Rudo con un
    # manifiesto de mayor calidad que el respaldo publico. Se inspeccionan
    # solo como fuente publica; no se publican sus tokens.
    "Canal 13": [
        "https://www.13.cl/en-vivo",
        "https://rudo.video/live/c13",
    ],
    "T13": [
        "https://www.t13.cl/en-vivo",
        "https://rudo.video/live/t13",
    ],
    "13C": [
        "https://www.13.cl/c",
        "https://rudo.video/live/13c",
    ],
    "CHV Deportes": ["https://www.chilevision.cl/deportes/senal-online/"],
    "24 Horas": ["https://www.24horas.cl/envivo"],
    "La Red": ["https://www.lared.cl/senal-online/"],
    "M1": ["https://m1.tv/live/"],
    "M2": ["https://m2.tv/stream/"],
}
OFFICIAL_CANDIDATE_HINTS = {
    "Mega": re.compile(r"mega", re.IGNORECASE),
    "Meganoticias": re.compile(r"(?:mega|meganoticias)", re.IGNORECASE),
    "CHV": re.compile(r"(?:chv|chilevision)", re.IGNORECASE),
    # No basta con que el host sea mdstrm: la pagina oficial de Deportes puede
    # contener referencias a otras senales de Chilevision. El identificador
    # historico y el slug del canal son los unicos candidatos acotados.
    "CHV Deportes": re.compile(
        r"(?:chvdeportes|6531749eaf244059b3ade17b)", re.IGNORECASE
    ),
    "Canal 13": re.compile(r"(?:13cl|canal.?13)", re.IGNORECASE),
    "13C": re.compile(r"(?:13c|13cable|w8a3r5t4shwawmpnmn-xg)", re.IGNORECASE),
    "T13": re.compile(r"(?:/t13/|t13\.)", re.IGNORECASE),
    "24 Horas": re.compile(
        r"(?:24horas|57d1a22064f5d85712b20dab|689ba606ecfe7915e1f8f741)",
        re.IGNORECASE,
    ),
    "La Red": re.compile(
        r"(?:lared|ds5i0a12qngha|airstream\.run|d1kqwrirylysyt)",
        re.IGNORECASE,
    ),
}
# Solo se siguen manifiestos extraidos de un reproductor Rudo que fue
# enlazado por una pagina oficial del canal. Esto evita aceptar URLs de HLS
# arbitrarias encontradas en scripts, anuncios o contenido incrustado.
OFFICIAL_PLAYER_STREAM_HOSTS = frozenset(
    {"origin.dpsgo.com", "redirector.dps.live", "redirector.rudo.video"}
)
OFFICIAL_PLAYER_SLUGS = {
    "Canal 13": frozenset({"c13"}),
    "T13": frozenset({"t13"}),
    "13C": frozenset({"13c"}),
    "CHV Deportes": frozenset({"chvdeportes"}),
}
OFFICIAL_QUALITY_UPGRADE_CHANNELS = frozenset({"Canal 13", "T13"})
TRANSIENT_HLS_QUERY_KEYS = frozenset(
    {
        "access-token",
        "auth-token",
        "did",
        "ndvc",
        "platform",
        "serverkey",
        "session",
        "sig",
        "signature",
        "sid",
        "token",
    }
)
KNOWN_STREAM_FALLBACKS = {
    "TVN": [
        TVN_ALTERNATIVE_URL,
        "http://45.162.193.35/TVN/index.m3u8",
        "http://15.204.246.24:8080/TVNHD/index.m3u8",
    ],
    "Mega": [
        "http://tr.live.clarovtrcdn.vtrplay.com/megahdchi/vxfmt=dp/playlist.m3u8?device_profile=STB_HLS_VCAS_LIVE_HD",
        "https://iptv.bitred.cl/mega/index.m3u8",
        "http://15.204.246.24:8080/MEGAHD/index.m3u8",
        "https://unlimited1-cl-isp.dps.live/mega/mega.smil/playlist.m3u8",
        "https://pantera1-100gb-cl-movistar.dps.live/mega/mega.smil/playlist.m3u8",
    ],
    "CHV": [
        "https://redirector.dps.live/hls/chv/playlist.m3u8",
        "https://redirector.rudo.video/hls-video/10b92cafdf3646cbc1e727f3dc76863621a327fd/chv/chv.smil/playlist.m3u8"
    ],
    "Canal 13": ["https://redirector.dps.live/hls/13cl/playlist.m3u8"],
    "T13": [
        # Respaldo oficial independiente del reproductor Rudo. La lista
        # actual sigue usando el Rudo dinamico, que tambien es 720p.
        "https://redirector.dps.live/hls/t13/playlist.m3u8",
        "https://redirector.rudo.video/hls-video/10b92cafdf3646cbc1e727f3dc76863621a327fd/t13/t13.smil/playlist.m3u8"
    ],
    "TVE Internacional": [
        TVE_INTERNACIONAL_AMERICA_576_URL,
    ],
    "CHV Deportes": [
        # Candidato historico publicado para la senal de Pluto/CHV. Se
        # conserva solo como ultima prueba y nunca sustituye el enlace si no
        # entrega playlist y segmento multimedia validos.
        "https://mdstrm.com/live-stream-playlist/6531749eaf244059b3ade17b.m3u8",
    ],
    "24 Horas": [
        "https://mdstrm.com/live-stream-playlist/57d1a22064f5d85712b20dab.m3u8"
    ],
    # El master oficial exige un access_token de corta duración. Se publica
    # solo como respaldo estable para clientes externos; VibeM3U lo renueva
    # desde la página oficial justo antes de reproducir.
    "Meganoticias": [MEGANOTICIAS_OFFICIAL_MASTER_URL],
    "La Red": [LA_RED_MASTER_URL],
    "Arirang TV": [ARIRANG_TV_MASTER_URL],
    "DW Español": [
        "https://dwamdstream104.akamaized.net/hls/live/2015530/dwstream104/master.m3u8"
    ],
    "France 24 Español": [
        FRANCE24_ES_1080_URL
    ],
    "Euronews Español": [
        "https://cdn-euronews.akamaized.net/live/eds/euronews-es/25053/index.m3u8"
    ],
    "NHK World Japan": [NHK_MASTER_URL],
    "Al Jazeera English": ["https://live-hls-apps-aje-v3-fa.getaj.net/AJE/index.m3u8"],
    "RedBull TV World": [RED_BULL_WORLD_URL],
    "RedBull TV Español": [RED_BULL_CHILE_URL],
    "XITE Hits Germany": [
        "https://xite-samsung-de-tsv2-g31rd.amagi.tv/playlist/xiteaaaaa-xite-samsung-de/playlist.m3u8"
    ],
    "XITE 80s Flashback": [
        "https://xite-rakuten.amagi.tv/playlist.m3u8"
    ],
    "XITE 90s Throwback": [
        "https://xite-rakuten.amagi.tv/playlist.m3u8"
    ],
    "XITE Rock x Metal": [
        "https://jmp2.uk/plu-623a1b5188ecdc0007c9ef5a.m3u8",
        "https://jmp2.uk/plu-623a1b5188ecdc0007c9ef5a.m3u8",
    ],
    "XITE Just Chill": [
        "https://xite-rakuten.amagi.tv/playlist.m3u8"
    ],
    "MTV Biggest Pop": [
        "https://jmp2.uk/plu-6047fabfce6e8e00070bcc9f.m3u8",
        "https://jmp2.uk/plu-5d14fd1a252d35decbc4080c.m3u8",
    ],
    "MTV Spankin' New": [
        "https://jmp2.uk/plu-6541010f770cf1000866be98.m3u8",
        "https://jmp2.uk/plu-5d14fdb8ca91eedee1633117.m3u8",
    ],
    "MTV Rocks": [
        "https://jmp2.uk/plu-66a01e07d2d50d0008100d6a.m3u8",
        "https://jmp2.uk/plu-66a01b52a4ee27000808ea36.m3u8",
    ],
}
SEGMENT_CHECK_CHANNELS = {
    "TVN",
    "NTV",
    "TVN3",
    "TVE Internacional",
    "CHV",
    "CHV Deportes",
    "Mega",
    "Meganoticias",
    "24 Horas",
    "La Red",
    "Canal 13",
    "CHV Noticias",
    "13 Cultura",
    "13 Go",
    "Autentic History",
    "France 24 Español",
    "Reuters",
    "DW Español",
    "Euronews Español",
    "NHK World Japan",
    "Al Jazeera English",
    "Arirang TV",
    "RedBull TV World",
    "RedBull TV Español",
    "XITE Hits Germany",
    "M1",
    "M2",
    "13C",
    "RWND",
    "BBC Earth FAST",
    "BBC News",
    "BBC Travel",
    "Bloomberg TV US",
    "Bloomberg Originals",
    "CBS News 24/7",
    "TRT World",
    "CNA",
    "Africanews English",
    "Qello Concerts by Stingray",
    "Stingray Classica",
    "Stingray DJAZZ",
    "XITE 80s Flashback",
    "XITE 90s Throwback",
    "MTV Biggest Pop",
    "MTV Spankin' New",
    "XITE Rock x Metal",
    "MTV Rocks",
    "XITE Just Chill",
    "Premier Sports 1",
    "Premier Sports 2",
    "Sky Sports Main Event",
    "Sky Sports Arena",
    "Sky Sports F1",
    "Sky Sports Tennis",
    "Sky Sports F1 UK (Directo)",
    "Sky Sports F1 Italia (Directo)",
    "Sky Sports Action UK (Directo)",
    "Sky Sports Cricket UK (Directo)",
    "Sky Sports Football Irlanda (Directo)",
    "Sky Sports Main Event Irlanda (Directo)",
    "Sky Sports News UK (Directo)",
    "Sky Sports NFL UK (Directo)",
    "Sky Sport Austria 1 (Directo)",
    "Sky Sport Basket Italia (Directo)",
    "Sky Sport Top Event Alemania (Directo)",
    "TNT Sports 3",
    "CNN",
    "Eurosport 1",
    "MTV Hits",
    "M6 Music",
    "Trace Urban",
    "DAZN FAST+",
    "Sport TV 1",
    "Sport TV 2",
    "Sky Sports Football",
    "Sky Sports NFL",
    "Sky Sports Mix",
    "Sky Sports News",
    "Eurosport 2 UK",
    "Eurosport 2 España",
    "DAZN Ligue 1 Live 1",
    "DAZN Ligue 1 Live 2",
    "DAZN Ligue 1 Live 3",
    "DAZN Ligue 1 Live 4",
    "Eurosport 2 Germany",
    "DAZN 3 España",
    "DAZN 2 España",
    "DAZN LaLiga 1",
    "DAZN LaLiga 2",
    "DAZN 1 Portugal",
    "DAZN 2 Portugal",
    "DAZN 3 Portugal",
    "DAZN 4 Portugal",
    "DAZN 5 Portugal",
    "DAZN 6 Portugal",
    "DAZN 1 Italia",
    "Eurosport 2 Italia",
    "Sky Sport 24 Italia",
    "Sky Sport Calcio Italia",
    "Sky Sport Max Italia",
    "Sky Sport MotoGP Italia",
    "Sky Sport NBA Italia",
    "Sky Sport Uno Italia",
    "TNT Sports 1",
    "NRJ Hits",
    "MCM",
    "DAZN F1",
    "Sport TV 4",
    "Sport TV 5",
    "Sky Sport F1 Germany",
    "Sky Sport Golf Germany",
    "Sky Sport Tennis Germany",
    "Sky Sport Premier League Germany",
    "Eurosport 1 Germany",
}

# Las nuevas pruebas deben pasar master, variante y primer segmento en cada
# ejecución antes de que el updater las considere publicables.
SEGMENT_CHECK_CHANNELS.update({
    "SuperSport 1 Albania",
    "beIN Sports 1 MENA",
    "Max Sport 1 Bulgaria",
    "Stingray iConcerts Bulgaria",
    "Arena Sport 1 Balcanes",
    "Eurosport 1 Balcanes",
    "RT DE Alemania",
    "Sky Sport 1 Alemania",
    "XITE Alemania",
    "DAZN 4 España",
    "ESPN 2 España",
    "Eurosport 1 España",
    "Mezzo Live Francia",
    "RMC Sport 3 Francia",
    "Stingray Classica Francia",
    "Trace Africa Francia",
    "Bloomberg TV Italia",
    "Eurosport 1 Italia",
    "Sky Sport F1 Italia",
    "Sky Sport Tennis Italia",
    "ESPN 1 Países Bajos",
    "Fox Sports 1 Países Bajos",
    "Stingray DJAZZ Países Bajos",
    "XITE Rock Países Bajos",
    "BBC Earth Polonia",
    "CNN Polonia",
    "Eurosport 3 Polonia",
    "Eleven Sports 3 Portugal",
    "Eurosport 1 Portugal",
    "MTV Portugal Portugal",
    "Sport TV 3 Portugal",
    "Stingray iConcerts Portugal",
    "Digi Sport 1 Rumanía",
    "RT Documentary Rusia",
    "beIN Sports 1 Turquía",
    "Eurosport 1 Turquía",
    "NBA TV Turquía",
    "TRT World Turquía",
    "4Music Reino Unido",
    "BBC Four Reino Unido",
    "BBC Two Reino Unido",
    "BBC World News Reino Unido",
    "Sky F1 UK",
    "TNT Sports 2 Reino Unido",
    "BBC Three Reino Unido",
    "National Geographic Reino Unido",
    "Discovery Channel España",
    "Discovery Science Francia",
    "Nat Geo Wild España",
    "Sky Documentaries Alemania",
    "Sky Nature Alemania",
    "History Alemania",
    "Deluxe Music Alemania",
    "MTV 00s Portugal",
    "Stingray Retro Portugal",
    "TNT Sports 4 Reino Unido",
    "Eurosport 4 TIMVISION Italia",
    "VH1 Reino Unido",
    "XITE Classic Country Países Bajos",
    "XITE Gospel Países Bajos",
})
SEGMENT_CHECK_CHANNELS = {
    name
    for name in SEGMENT_CHECK_CHANNELS
    if not any(
        pattern.search(name)
        for pattern in PERMANENTLY_REMOVED_CHANNEL_NAME_PATTERNS
    )
}
# Los candidatos restaurados vuelven a pasar la comprobacion completa
# maestro/variante/segmento, aunque su nombre coincida con una exclusion
# historica. Esto solo afecta a la lista externa de pruebas.
SEGMENT_CHECK_CHANNELS.update(RESTORED_EXTERNAL_CHANNEL_NAMES)
# Los candidatos nuevos también requieren master, variante y segmento antes
# de renovar el respaldo temporal de la lista externa.
SEGMENT_CHECK_CHANNELS.update({
    "Max Sport 3 Bulgaria",
    "Mezzo Francia",
    "Trace Sport Stars Francia",
    "beIN Sports 2 Francia",
    "beIN Sports 3 Francia",
    "Rai Sport Italia",
    "Sky Sport Serie A Italia",
    "Sky Super Tennis Italia",
    "Super Tennis Italia",
    "XITE Paises Bajos",
    "Ziggo Sport Paises Bajos",
    "Ziggo Sport Golf Paises Bajos",
    "Ziggo Sport Racing Paises Bajos",
    "Ziggo Sport Tennis Paises Bajos",
    "BBC First Polonia",
    "Eurosport 2 Polonia",
    "TVP Sport Polonia",
    "Sport TV 6 Portugal",
    "Sport TV 7 Portugal",
    "Sport TV NBA Portugal",
    "W-Sport Portugal",
    "Sky Sports Premier League Reino Unido",
    "Fox Sports 1",
    "Fox Sports 2",
    "Eurosport 4K Czechia",
})
@dataclass(frozen=True)
class Channel:
    name: str
    url: str
    url_line: int
    info_line: int = -1
    logo_url: str = ""
    group: str = ""
    tvg_id: str = ""
    display_name: str = ""
    stream_format: str = "hls"


@dataclass(frozen=True)
class CheckResult:
    channel: str
    url: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class DynamicRefreshOutcome:
    """Resultado en memoria de una renovacion de fuente dinamica.

    ``resolved_url`` y ``check_result`` no se escriben en los informes: solo
    sirven para aplicar de forma serial los cambios producidos por los
    workers y evitar una segunda validacion del mismo candidato.
    """

    channel: str
    resolver: str
    accepted: bool
    changed: bool
    skipped: bool
    detail: str
    resolved_url: str | None = None
    check_result: CheckResult | None = None


# Partes de canales: cada proveedor se verifica y renueva en su propio job y el
# job final arma las listas con esos resultados. Una parte ausente, dañada o de
# un canal cuya URL cambió se verifica de nuevo en el job final (como antes).
CHANNEL_PART_NAMES: tuple[str, ...] = ("direct", "tvn", "meganoticias", "highfly", "tvvoo")
CHANNEL_PART_SCHEMA = 1


@dataclass(frozen=True)
class ChannelPartEntry:
    """Resultado de un canal en su parte: URL revisada, validación y renovación."""

    url: str
    result: CheckResult
    outcome: DynamicRefreshOutcome | None = None


def channel_part_path(directory: Path, name: str) -> Path:
    return directory / f"{name}.json"


def _check_result_payload(result: CheckResult | None) -> dict | None:
    if result is None:
        return None
    return {"channel": result.channel, "url": result.url, "ok": result.ok, "detail": result.detail}


def _check_result_from(payload: dict | None) -> CheckResult | None:
    if payload is None:
        return None
    return CheckResult(
        str(payload["channel"]), str(payload["url"]), bool(payload["ok"]), str(payload["detail"])
    )


def write_channel_part(
    directory: Path,
    name: str,
    channels: list[Channel],
    results_by_name: dict[str, CheckResult],
    outcomes: list[DynamicRefreshOutcome],
) -> Path:
    outcomes_by_name = {outcome.channel: outcome for outcome in outcomes}
    entries = {}
    for channel in channels:
        result = results_by_name.get(channel.name)
        if result is None:
            continue
        outcome = outcomes_by_name.get(channel.name)
        entries[channel.name] = {
            "url": channel.url,
            "result": _check_result_payload(result),
            "outcome": None if outcome is None else {
                "resolver": outcome.resolver,
                "accepted": outcome.accepted,
                "changed": outcome.changed,
                "skipped": outcome.skipped,
                "detail": outcome.detail,
                "resolvedUrl": outcome.resolved_url,
                "checkResult": _check_result_payload(outcome.check_result),
            },
        }
    payload = {
        "schema": CHANNEL_PART_SCHEMA,
        "name": name,
        "generatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "channels": entries,
    }
    directory.mkdir(parents=True, exist_ok=True)
    path = channel_part_path(directory, name)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path


def read_channel_part(directory: Path, name: str) -> dict[str, ChannelPartEntry] | None:
    """Lee la parte de un proveedor; None si falta o está dañada."""
    path = channel_part_path(directory, name)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema") != CHANNEL_PART_SCHEMA or payload.get("name") != name:
            raise ValueError("esquema o nombre inesperado")
        entries: dict[str, ChannelPartEntry] = {}
        for channel_name, item in dict(payload.get("channels") or {}).items():
            outcome_payload = item.get("outcome")
            outcome = None
            if outcome_payload is not None:
                outcome = DynamicRefreshOutcome(
                    channel=channel_name,
                    resolver=str(outcome_payload["resolver"]),
                    accepted=bool(outcome_payload["accepted"]),
                    changed=bool(outcome_payload["changed"]),
                    skipped=bool(outcome_payload["skipped"]),
                    detail=str(outcome_payload["detail"]),
                    resolved_url=outcome_payload.get("resolvedUrl"),
                    check_result=_check_result_from(outcome_payload.get("checkResult")),
                )
            entries[channel_name] = ChannelPartEntry(
                url=str(item["url"]),
                result=_check_result_from(item["result"]),
                outcome=outcome,
            )
        return entries
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f"AVISO parte de canales {name} dañada: {error}", file=sys.stderr)
        return None


def load_channel_parts(
    directory: Path | None, channels: list[Channel]
) -> dict[str, ChannelPartEntry]:
    """Resultados utilizables de las partes: solo si el canal sigue con la misma URL."""
    if directory is None:
        return {}
    usable: dict[str, ChannelPartEntry] = {}
    loaded = {name: read_channel_part(directory, name) for name in CHANNEL_PART_NAMES}
    for name, entries in loaded.items():
        if entries is None:
            print(f"AVISO: falta la parte de canales {name}; se verifica aqui", file=sys.stderr)
    for channel in channels:
        entries = loaded.get(resolver_engine_for(channel))
        entry = entries.get(channel.name) if entries else None
        if entry is not None and entry.url == channel.url:
            usable[channel.name] = entry
    return usable


def verify_with_channel_parts(
    channels: list[Channel],
    parts: dict[str, ChannelPartEntry],
    *,
    allow_ci_geo_block: bool,
) -> list[CheckResult]:
    """Usa los resultados de las partes y verifica aquí solo lo que falte."""
    pending = [channel for channel in channels if channel.name not in parts]
    if parts:
        print(
            f"Partes de canales: {len(channels) - len(pending)} resultados reutilizados, "
            f"{len(pending)} por verificar aqui"
        )
    verified = {
        result.channel: result
        for result in verify_all(pending, allow_ci_geo_block=allow_ci_geo_block)
    }
    return [
        parts[channel.name].result if channel.name in parts else verified[channel.name]
        for channel in channels
    ]


@dataclass(frozen=True)
class LogoResult:
    channel: str
    url: str
    ok: bool
    detail: str


# Politicas conservadoras por proveedor. Los limites mas cortos evitan que un
# CDN caido monopolice el runner, pero se mantienen dos intentos para no
# confundir una perdida puntual con una senal retirada.
@dataclass(frozen=True)
class ChannelCheckPolicy:
    attempts: int
    playlist_timeout: int
    segment_timeout: int
    resolver_timeout: int
    retry_delay: float
    workers: int


CHANNEL_CHECK_POLICIES = {
    "direct": ChannelCheckPolicy(
        attempts=2,
        playlist_timeout=20,
        segment_timeout=14,
        resolver_timeout=20,
        retry_delay=0.75,
        workers=8,
    ),
    "tvn": ChannelCheckPolicy(
        attempts=2,
        playlist_timeout=22,
        segment_timeout=16,
        resolver_timeout=22,
        retry_delay=0.75,
        workers=4,
    ),
    "meganoticias": ChannelCheckPolicy(
        attempts=2,
        playlist_timeout=22,
        segment_timeout=16,
        resolver_timeout=22,
        retry_delay=0.75,
        workers=3,
    ),
    "tvvoo": ChannelCheckPolicy(
        attempts=2,
        playlist_timeout=18,
        segment_timeout=12,
        # El endpoint de alias normalmente responde en menos de un segundo.
        # Un alias muerto no debe retener el mantenimiento durante 22 s por
        # cada intento; los aliases siguientes y la proxima ventana vuelven a
        # probarlo.
        resolver_timeout=10,
        retry_delay=0.5,
        # TvVoo es el pool mas grande. Doce workers mantienen la carga acotada
        # y evitan que cientos de aliases lentos conviertan una renovacion en
        # una ejecucion de doce minutos.
        workers=12,
    ),
    "highfly": ChannelCheckPolicy(
        attempts=2,
        playlist_timeout=20,
        segment_timeout=14,
        resolver_timeout=20,
        retry_delay=0.5,
        workers=4,
    ),
}


def channel_check_policy(channel: Channel) -> ChannelCheckPolicy:
    """Choose timeouts/retries from the explicit resolver classification."""
    return CHANNEL_CHECK_POLICIES.get(
        resolver_engine_for(channel), CHANNEL_CHECK_POLICIES["direct"]
    )


def parse_channels(lines: list[str]) -> list[Channel]:
    channels: list[Channel] = []
    for index, line in enumerate(lines):
        if not line.startswith("#EXTINF:"):
            continue
        display_name = line.rsplit(",", 1)[-1].strip() or f"Canal en linea {index + 1}"
        name = DISPLAY_NAME_ALIASES.get(display_name, display_name)
        logo_match = re.search(r'\btvg-logo="([^"]+)"', line)
        group_match = re.search(r'\bgroup-title="([^"]+)"', line)
        id_match = re.search(r'\btvg-id="([^"]+)"', line)
        logo_url = logo_match.group(1) if logo_match else ""
        group = group_match.group(1) if group_match else ""
        tvg_id = id_match.group(1) if id_match else ""
        for url_line in range(index + 1, len(lines)):
            candidate = lines[url_line].strip()
            if not candidate:
                continue
            if candidate.startswith("#"):
                raise ValueError(f"{name}: falta la URL despues de #EXTINF")
            format_match = re.search(r'\bx-stream-format="([^"]+)"', line)
            stream_format = (
                format_match.group(1).strip().lower()
                if format_match
                else (
                    "dash"
                    if urlparse(candidate).path.lower().endswith(".mpd")
                    else "hls"
                )
            )
            channels.append(
                Channel(
                    name,
                    candidate,
                    url_line,
                    index,
                    logo_url,
                    group,
                    tvg_id,
                    display_name,
                    stream_format,
                )
            )
            break
        else:
            raise ValueError(f"{name}: falta la URL al final del archivo")
    return channels


def tvvoo_reference_stable_id(channel: Channel) -> str:
    """Return the stable id carried by an app-exported TvVoo URI.

    These entries are metadata references, not HLS playlists.  Keeping the
    check here URL based lets them coexist with the legacy name-to-alias map
    without adding resolver metadata to the ``Channel`` dataclass.
    """
    parsed = urlparse(channel.url)
    if (
        parsed.scheme.lower() != "tvvoo"
        or parsed.netloc.lower() != "channel"
        or parsed.query
        or parsed.fragment
    ):
        return ""
    path = parsed.path.lstrip("/")
    if not path or "/" in path:
        return ""
    stable_id = unquote(path)
    if "|" not in stable_id:
        return ""
    country, alias = stable_id.split("|", 1)
    return stable_id if country and alias.startswith("vavoo_") else ""


def has_tvvoo_reference_scheme(channel: Channel) -> bool:
    """Recognize every TvVoo URI, including malformed refs, fail-closed."""
    return urlparse(channel.url).scheme.lower() == "tvvoo"


def is_tvvoo_reference(channel: Channel) -> bool:
    """Whether ``channel`` is a tokenless ``tvvoo://channel/<stableId>`` ref."""
    return bool(tvvoo_reference_stable_id(channel))


def is_permanently_removed_channel_name(name: str) -> bool:
    return any(
        pattern.search(name)
        for pattern in PERMANENTLY_REMOVED_CHANNEL_NAME_PATTERNS
    )


def is_permanently_removed_channel(channel: Channel) -> bool:
    # The user explicitly restored the complete ar catalogue.
    if is_tvvoo_ar_channel(channel):
        return False
    if (
        channel.tvg_id in RESTORED_EXTERNAL_CHANNEL_IDS
        or channel.name in RESTORED_EXTERNAL_CHANNEL_NAMES
        or channel.display_name in RESTORED_EXTERNAL_CHANNEL_NAMES
    ):
        return False
    return (
        channel.tvg_id in PERMANENTLY_REMOVED_CHANNEL_IDS
        or is_permanently_removed_channel_name(channel.name)
        or is_permanently_removed_channel_name(channel.display_name)
    )


def remove_permanently_removed_channels(
    lines: list[str], *, protected_ids: set[str] | frozenset[str] = frozenset()
) -> list[str]:
    """Remove excluded records without touching manual main-list members."""
    channels = parse_channels(lines)
    removed = [
        channel
        for channel in channels
        if channel.tvg_id not in protected_ids
        and is_permanently_removed_channel(channel)
    ]
    if not removed:
        return []
    omitted_indexes = {
        index
        for channel in removed
        for index in (channel.info_line, channel.url_line)
    }
    lines[:] = [
        line for index, line in enumerate(lines) if index not in omitted_indexes
    ]
    return [channel.display_name or channel.name for channel in removed]


def content_category_for(channel: Channel) -> str:
    """Return the stable thematic bucket used by both published playlists.

    The explicit ID sets cover the current catalogue. The narrow name/group
    rules let future additions be placed sensibly without using a broad,
    error-prone substring match for resolver selection.
    """
    group_text = channel.group.casefold()
    name_text = channel.name
    if (
        "adult" in group_text
        or "adultos" in group_text
        or ADULT_NAME_PATTERN.search(name_text)
    ):
        return "Adultos"
    if channel.tvg_id in NATIONAL_CHANNEL_IDS:
        return "Nacionales"
    if channel.tvg_id in NATIONAL_NEWS_CHANNEL_IDS:
        return "Noticias nacionales"
    if (
        channel.tvg_id in INTERNATIONAL_NEWS_CHANNEL_IDS
        or INTERNATIONAL_NEWS_NAME_PATTERN.search(name_text)
    ):
        return "Noticias internacionales"
    if (
        channel.tvg_id == "1763"
        or "deporte" in group_text
        or SPORTS_NAME_PATTERN.search(name_text)
    ):
        return "Deportes"
    if (
        "pelicula" in group_text
        or "películas" in group_text
        or "movie" in group_text
        or MOVIE_NAME_PATTERN.search(name_text)
    ):
        return "Películas"
    if (
        channel.tvg_id in MUSIC_CHANNEL_IDS
        or "musica" in group_text
        or "música" in group_text
        or MUSIC_NAME_PATTERN.search(name_text)
    ):
        return "Música"
    return "Misceláneos"


def with_content_category(line: str, category: str) -> str:
    """Set the visible group without changing any other EXTINF metadata."""
    metadata, separator, display_name = line.rpartition(",")
    if not separator or not metadata.startswith("#EXTINF:"):
        raise ValueError(f"linea #EXTINF invalida: {line[:120]}")
    group_attribute = f'group-title="{category}"'
    if re.search(r'\bgroup-title="[^"]*"', metadata):
        metadata = re.sub(
            r'\bgroup-title="[^"]*"', group_attribute, metadata, count=1
        )
    else:
        metadata = f"{metadata} {group_attribute}"
    return f"{metadata},{display_name}"


def order_section_for(channel: Channel) -> str:
    if channel.tvg_id in POST_NATIONAL_NEWS_CHANNEL_IDS:
        return POST_NATIONAL_NEWS_SECTION
    return content_category_for(channel)


def music_family_order(channel: Channel) -> int:
    """Return the stable family order requested for the music block.

    The catalogue contains both curated XITE entries and regional TvVoo
    aliases. Matching the stable metadata instead of only the current display
    name keeps every XITE together even when a provider changes its label.
    MTV follows the complete XITE block; all other music keeps its catalogue
    order after those two families.
    """
    identity = " ".join(
        value for value in (channel.tvg_id, channel.name, channel.display_name)
        if value
    )
    if MUSIC_XITE_PATTERN.search(identity):
        return 0
    if MUSIC_MTV_PATTERN.search(identity):
        return 1
    return 2


def within_section_order_key(
    channel: Channel,
    original_index: int,
    section: str,
    channels: list[Channel],
) -> tuple[int, int]:
    """Keep requested channel families together without changing categories."""
    if section == POST_NATIONAL_NEWS_SECTION:
        return (0, POST_NATIONAL_NEWS_CHANNEL_INDEX[channel.tvg_id])

    if section == "Música":
        return (music_family_order(channel), original_index)

    if section == "Deportes" and channel.tvg_id in SPORTS_CHANNEL_IDS:
        sports_positions = [
            index
            for index, item in enumerate(channels)
            if item.tvg_id in SPORTS_CHANNEL_IDS
        ]
        if sports_positions:
            # Sky, Eurosport y DAZN pueden estar dispersos en un catalogo
            # antiguo. Reserve un bloque unico en la primera posicion actual
            # de Sky Sports F1 para conservar la posicion solicitada.
            return (
                min(sports_positions),
                SPORTS_CHANNEL_INDEX[channel.tvg_id],
            )

    if section == "Noticias internacionales":
        international_news_positions = [
            index
            for index, item in enumerate(channels)
            if item.tvg_id in INTERNATIONAL_NEWS_PINNED_IDS
        ]
        if (
            len(international_news_positions)
            == len(INTERNATIONAL_NEWS_PINNED_ORDER)
            and channel.tvg_id in INTERNATIONAL_NEWS_PINNED_IDS
        ):
            # NHK y Arirang se mantienen como pareja; Arirang queda
            # inmediatamente despues de NHK aunque el catalogo antiguo los
            # haya separado con otros canales internacionales.
            return (
                min(international_news_positions),
                INTERNATIONAL_NEWS_PINNED_ORDER.index(channel.tvg_id),
            )
        dw_positions = [
            index
            for index, item in enumerate(channels)
            if item.tvg_id in DW_CHANNEL_IDS
        ]
        if len(dw_positions) == len(DW_CHANNEL_ORDER):
            dw_anchor = min(dw_positions)
            if channel.tvg_id in DW_CHANNEL_IDS:
                return (dw_anchor, DW_CHANNEL_ORDER.index(channel.tvg_id))
            # Reserve two adjacent positions at the first DW occurrence. This
            # keeps DW Español immediately followed by DW English even when an
            # older catalogue had another international channel between them.
            if original_index > dw_anchor:
                return (original_index + 1, 2)

    return (original_index, 2)


def order_channels_by_content(lines: list[str]) -> bool:
    """Order the complete catalogue and normalize its six public groups.

    Only channel records are moved. The first ``#EXTM3U`` header is retained;
    explanatory section comments from older layouts are intentionally removed
    so a failed channel cannot leave a misleading heading in the public copy.
    ``filter_playlist_to_channel_ids`` later selects both manual outputs from
    this already ordered sequence without changing their relative position.
    """
    channels = parse_channels(lines)
    if not channels:
        return False

    first_info_line = min(channel.info_line for channel in channels)
    header = [
        line for line in lines[:first_info_line] if line.startswith("#EXTM3U")
    ]
    if not header:
        header = ["#EXTM3U"]

    records = []
    for original_index, channel in enumerate(channels):
        category = content_category_for(channel)
        section = order_section_for(channel)
        records.append(
            (
                ORDER_SECTION_INDEX[section],
                within_section_order_key(
                    channel, original_index, section, channels
                ),
                original_index,
                section,
                category,
                with_content_category(lines[channel.info_line], category),
                lines[channel.url_line],
            )
        )
    records.sort(key=lambda item: (item[0], item[1]))
    # A TvVoo reference is an app-owned identity row.  Keep its channel slot
    # fixed while legacy rows are normalized around it; this preserves the
    # user's exported order and never substitutes the reference URI.
    reference_slots = {
        record[2]: record
        for record in records
        if is_tvvoo_reference(channels[record[2]])
    }
    if reference_slots:
        movable = [
            record for record in records if record[2] not in reference_slots
        ]
        records = []
        movable_index = 0
        for original_index in range(len(channels)):
            fixed = reference_slots.get(original_index)
            if fixed is not None:
                records.append(fixed)
            else:
                records.append(movable[movable_index])
                movable_index += 1

    ordered_lines = list(header)
    current_section = None
    category_counts = {category: 0 for category in CONTENT_CATEGORY_ORDER}
    for _, _, _, section, category, info_line, url_line in records:
        if section != current_section:
            if ordered_lines and ordered_lines[-1] != "":
                ordered_lines.append("")
            ordered_lines.append(f"# {section}")
            current_section = section
        ordered_lines.extend((info_line, url_line))
        category_counts[category] += 1
    while ordered_lines and ordered_lines[-1] == "":
        ordered_lines.pop()

    changed = ordered_lines != lines
    if changed:
        lines[:] = ordered_lines
        counts = ", ".join(
            f"{category}={category_counts[category]}"
            for category in CONTENT_CATEGORY_ORDER
        )
        print(f"  [OK] Orden tematico aplicado: {counts}")
    return changed


def filter_playlist_to_channel_ids(
    lines: list[str],
    channels: list[Channel],
    selected_ids: set[str] | frozenset[str],
) -> list[str]:
    """Select a stable-ID subset of the canonical catalogue.

    ``channel-catalog.m3u`` remains the canonical inventory. Only the EXTINF
    and URL lines whose stable ``tvg-id`` is not selected are omitted. The
    selected IDs are normally the manual main membership, with the explicit
    automatic 13C demotion/recovery policy already applied by the caller.
    """
    selected = set(selected_ids)
    omitted_indexes: set[int] = set()
    for channel in channels:
        if channel.tvg_id not in selected:
            omitted_indexes.update((channel.info_line, channel.url_line))
    working_groups = {
        channel.group
        for channel in channels
        if channel.tvg_id in selected
    }
    category_headers = {
        f"# {section}": category for section, category in ORDER_SECTION_GROUPS.items()
    }
    filtered_lines = [
        line
        for index, line in enumerate(lines)
        if index not in omitted_indexes
        and (
            line not in category_headers
            or category_headers[line] in working_groups
        )
    ]
    while filtered_lines and not filtered_lines[-1].strip():
        filtered_lines.pop()
    return filtered_lines


def move_external_research_blocks_to_end(
    lines: list[str],
    research_ids: set[str] | frozenset[str],
    dash_ids: set[str] | frozenset[str],
) -> list[str]:
    """Move newly researched candidates to visible blocks at list-2's end.

    The canonical catalogue remains thematically ordered. Only the external
    publication gets this presentation rule, so the manual list and the EPG
    scope do not inherit a special research ordering. DASH is emitted after
    the HLS research block and is never mixed with ordinary channels.
    """
    channels = parse_channels(lines)
    if not channels:
        return lines
    research = set(research_ids)
    dash = set(dash_ids)
    selected_tail_ids = research | dash
    tail_channels = [
        channel for channel in channels if channel.tvg_id in selected_tail_ids
    ]
    if not tail_channels:
        return lines
    omitted_indexes = {
        index
        for channel in tail_channels
        for index in (channel.info_line, channel.url_line)
    }
    remaining = [
        line
        for index, line in enumerate(lines)
        if index not in omitted_indexes
    ]
    while remaining and not remaining[-1].strip():
        remaining.pop()

    research_channels = [
        channel for channel in tail_channels if channel.tvg_id not in dash
    ]
    dash_channels = [
        channel for channel in tail_channels if channel.tvg_id in dash
    ]
    if research_channels:
        if remaining:
            remaining.append("")
        remaining.append("# Investigación deportiva publicada")
        for channel in research_channels:
            remaining.extend((lines[channel.info_line], lines[channel.url_line]))
    if dash_channels:
        if remaining:
            remaining.append("")
        remaining.append("# DASH FTA sin DRM")
        for channel in dash_channels:
            remaining.extend((lines[channel.info_line], lines[channel.url_line]))
    return remaining


def stable_channel_ids(channels: list[Channel], *, label: str) -> tuple[str, ...]:
    """Return unique stable IDs or reject a playlist unsafe for manual use."""
    missing = [channel.name for channel in channels if not channel.tvg_id]
    if missing:
        raise ValueError(f"{label} contiene canales sin tvg-id: " + ", ".join(missing))
    ids = [channel.tvg_id for channel in channels]
    duplicates = sorted(
        channel_id
        for channel_id in set(ids)
        if ids.count(channel_id) > 1
    )
    if duplicates:
        raise ValueError(f"{label} contiene tvg-id duplicados: " + ", ".join(duplicates))
    return tuple(ids)


def catalog_id_for_public_channel(
    channel: Channel,
    catalog_channels: Iterable[Channel],
) -> str | None:
    """Resolve a public TvVoo reference to its legacy catalog identity."""
    catalog_by_id = {item.tvg_id: item for item in catalog_channels if item.tvg_id}
    if channel.tvg_id in catalog_by_id:
        return channel.tvg_id
    if not is_tvvoo_reference(channel):
        return None
    matches = [item for item in catalog_by_id.values() if item.name == channel.name]
    if len(matches) == 1:
        return matches[0].tvg_id
    return None


def load_manual_main_channel_ids(
    catalog_channels: list[Channel],
    path: Path = DEFAULT_PLAYLIST,
) -> frozenset[str]:
    """Read the sticky main-list membership before any automated update."""
    if not path.is_file():
        raise RuntimeError(f"falta la lista principal manual: {path.name}")
    main_channels = parse_channels(
        path.read_text(encoding="utf-8-sig").splitlines()
    )
    catalog_ids = set(stable_channel_ids(catalog_channels, label="channel-catalog.m3u"))
    canonical_ids = [
        catalog_id_for_public_channel(channel, catalog_channels)
        for channel in main_channels
    ]
    unknown = sorted(
        channel.tvg_id
        for channel, canonical_id in zip(main_channels, canonical_ids)
        if canonical_id is None
    )
    if unknown:
        raise ValueError(
            f"{path.name} contiene IDs fuera del catalogo: " + ", ".join(unknown)
        )
    main_ids = frozenset(canonical_id for canonical_id in canonical_ids if canonical_id)
    if not main_ids:
        raise ValueError(f"{path.name} no puede quedar sin canales")
    unknown = sorted(main_ids - catalog_ids)
    if unknown:
        raise ValueError(
            f"{path.name} contiene IDs fuera del catalogo: " + ", ".join(unknown)
        )
    return main_ids


def app_only_resolver_channel_ids(
    catalog_channels: Iterable[Channel],
) -> frozenset[str]:
    """Return catalog identities that must be resolved only inside VibeM3U."""

    return frozenset(
        channel.tvg_id
        for channel in catalog_channels
        if channel.tvg_id
        and resolver_engine_for(channel) in APP_ONLY_RESOLVER_ENGINES
    )


def public_main_membership_ids(
    configured_main_ids: Iterable[str],
    app_only_ids: Iterable[str],
) -> frozenset[str]:
    """Keep app-only resolver identities out of the public main playlist."""

    return frozenset(set(configured_main_ids) - set(app_only_ids))


def apply_web_direct_membership(
    configured_main_ids: Iterable[str],
    app_only_ids: Iterable[str],
    catalog_channels: Iterable[Channel],
    overrides: dict[str, object],
) -> tuple[frozenset[str], frozenset[str]]:
    """Apply the editor's direct-list assignment and durable exclusions."""
    orders = overrides.get("orders", {})
    if not isinstance(orders, dict):
        raise ValueError("manifiesto de presentacion: orders debe ser un objeto")
    main_order = orders.get(DEFAULT_PLAYLIST.name, [])
    external_order = orders.get(EXTERNAL_PLAYLIST.name, [])
    if not isinstance(main_order, list) or not isinstance(external_order, list):
        raise ValueError("manifiesto de presentacion: orden directo invalido")
    main_ids = {str(channel_id).strip() for channel_id in main_order}
    external_ids = {str(channel_id).strip() for channel_id in external_order}
    excluded_value = overrides.get("excluded_m3u", [])
    if not isinstance(excluded_value, list):
        raise ValueError("manifiesto de presentacion: excluded_m3u debe ser una lista")
    excluded_ids = {str(channel_id).strip() for channel_id in excluded_value}
    catalog_ids = {
        channel.tvg_id for channel in catalog_channels if channel.tvg_id
    }
    listed_ids = main_ids | external_ids
    unknown = sorted(listed_ids - catalog_ids)
    if unknown:
        raise ValueError(
            "el orden web directo contiene IDs fuera del catalogo: "
            + ", ".join(unknown)
        )
    overlap = sorted(
        (main_ids & external_ids)
        | (main_ids & excluded_ids)
        | (external_ids & excluded_ids)
    )
    if overlap:
        raise ValueError(
            "el manifiesto web asigna canales a listas incompatibles: "
            + ", ".join(overlap)
        )
    managed_ids = listed_ids | (excluded_ids & catalog_ids)
    desired_main = (set(configured_main_ids) - managed_ids) | main_ids
    desired_main.difference_update(excluded_ids)
    # Desde 2026-10-18 los canales TvVoo/Highfly que el editor asigna a la Lista 1 se escriben
    # en m3u.m3u (pedido del usuario: solo existen Lista 1 y Lista 2). La regla «solo app» queda
    # para las identidades dinámicas que nadie asignó a esa lista.
    return (
        public_main_membership_ids(desired_main, set(app_only_ids) - main_ids),
        frozenset(excluded_ids),
    )


def apply_provider_logo_overrides(
    overrides: dict[str, object],
    reconciliation: vibem3u_selection.SelectionReconciliation,
) -> dict[str, object]:
    """Translate selected provider catalog keys to their matched canonical IDs."""
    raw_logos = overrides.get("logos", {})
    if not isinstance(raw_logos, dict):
        raise ValueError("manifiesto de presentacion: logos debe ser un objeto")
    logos = dict(raw_logos)
    assigned: set[str] = set()
    for match in reconciliation.matched:
        path = raw_logos.get(match.row.catalog_key)
        # Si varias versiones comparten la ficha, manda la primera elegida.
        if path and match.catalog_id not in assigned:
            logos[match.catalog_id] = path
            assigned.add(match.catalog_id)
    updated = dict(overrides)
    updated["logos"] = logos
    return updated


PROVIDER_ORDER_LISTS = ("m3u.m3u", "m3u-externa.m3u", "1.m3u", "2.m3u")


def apply_provider_order_overrides(
    overrides: dict[str, object],
    reconciliation: vibem3u_selection.SelectionReconciliation,
) -> dict[str, object]:
    """Translate provider catalog keys in the list orders to their catalogue IDs.

    Desde 2026-10-18 el editor pone las filas TvVoo/Highfly en el orden de su lista con su
    ``catalogKey``; aquí pasan a la entrada del catálogo que les corresponde. Una fila que no
    coincide con el catálogo (pendiente) se quita del orden: no hay entrada que publicar.
    """
    raw_orders = overrides.get("orders", {})
    if not isinstance(raw_orders, dict):
        raise ValueError("manifiesto de presentacion: orders debe ser un objeto")
    translation = {
        item.row.catalog_key: item.catalog_id for item in reconciliation.matched
    }
    unmatched = {
        str(item.get("catalogKey", "")) for item in reconciliation.pending
    } - set(translation)
    orders = dict(raw_orders)
    for name in PROVIDER_ORDER_LISTS:
        values = raw_orders.get(name)
        if not isinstance(values, list):
            continue
        translated: list[str] = []
        for value in values:
            key = str(value)
            if key in unmatched:
                continue
            target = translation.get(key, key)
            if target not in translated:
                translated.append(target)
        orders[name] = translated
    updated = dict(overrides)
    updated["orders"] = orders
    return updated


def apply_provider_name_overrides(
    overrides: dict[str, object],
    reconciliation: vibem3u_selection.SelectionReconciliation,
) -> dict[str, object]:
    """Translate stable app identities to matched M3U IDs for display labels."""
    raw_names = overrides.get("names", {})
    if not isinstance(raw_names, dict):
        raise ValueError("manifiesto de presentacion: names debe ser un objeto")
    names = dict(raw_names)
    assigned: set[str] = set()
    for match in reconciliation.matched:
        label = raw_names.get(match.row.catalog_key)
        if label and match.catalog_id not in assigned:
            names[match.catalog_id] = label
            assigned.add(match.catalog_id)
    updated = dict(overrides)
    updated["names"] = names
    return updated


def load_vibem3u_selection(
    path: Path = VIBEM3U_SELECTION_PATH,
) -> vibem3u_selection.SelectionDocument:
    """Load the optional Android selection declaration without HLS data."""

    return vibem3u_selection.load_selection(path)


def vibem3u_managed_main_ids(
    catalog_channels: list[Channel],
    path: Path = DEFAULT_PLAYLIST,
) -> frozenset[str]:
    """Return legacy app-managed IDs still present in the main playlist."""

    if not path.is_file():
        return frozenset()
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    managed: set[str] = set()
    for channel in parse_channels(lines):
        if not vibem3u_selection.selection_marker_is_managed(lines[channel.info_line]):
            continue
        catalog_id = catalog_id_for_public_channel(channel, catalog_channels)
        if catalog_id:
            managed.add(catalog_id)
    return frozenset(managed)


def apply_vibem3u_selection(
    lines: list[str],
    reconciliation: vibem3u_selection.SelectionReconciliation,
) -> tuple[bool, int]:
    """Mark selected catalogue rows and adopt current Highfly references.

    The marker stays in the canonical catalogue as reconciliation evidence;
    it does not promote a TvVoo/Highfly row into the public main playlist. No
    provider URL is read from the selection file; only the allow-listed
    Highfly slug is used to refresh its token-free compatibility leaf.
    """

    changed = False
    resource_updates = 0
    selected_ids = set(reconciliation.selected_catalog_ids)
    tvvoo_stable_ids = {
        item.catalog_id: item.row.catalog_key
        for item in reconciliation.matched
        if item.row.provider == "tvvoo"
    }
    channels = parse_channels(lines)
    channels_by_id = {channel.tvg_id: channel for channel in channels}
    for channel in channels:
        desired = channel.tvg_id in selected_ids
        current = vibem3u_selection.selection_marker_is_managed(
            lines[channel.info_line]
        )
        if current != desired:
            lines[channel.info_line] = vibem3u_selection.with_selection_marker(
                lines[channel.info_line], desired
            )
            changed = True
        # La app reconoce la fila TvVoo del editor por su catalogKey (2026-10-18): sin esto
        # la entrada escrita en la lista no recibe el número ni el orden del editor.
        updated_info = with_stable_id_attribute(
            lines[channel.info_line], tvvoo_stable_ids.get(channel.tvg_id, "")
        )
        if updated_info != lines[channel.info_line]:
            lines[channel.info_line] = updated_info
            changed = True

    for item in reconciliation.matched:
        if item.row.provider != "highfly":
            continue
        # Por identidad, no por posición (2026-12-26): si el catálogo se reordenó o recibió una
        # ficha después de conciliar, la posición apunta a otra fila y ESPN 5 abría Sky Sports.
        channel = channels_by_id.get(item.catalog_id)
        if channel is None:
            continue
        current_resolver = resolver_attributes_for(channel).get("x-resolver", "")
        if current_resolver and current_resolver != "highfly":
            # La fila del catálogo usa otro resolutor. La selección Highfly la marca
            # como gestionada para EPG y logo, pero no reescribe su resolutor: la app
            # reproduce Highfly desde el layout y las listas públicas conservan el
            # resolutor del catálogo.
            continue
        HIGHFLY_RUNTIME_RESOLVER_CHANNELS[channel.tvg_id] = item.row.resolver_slug
        expected_attributes = {
            "x-resolver": "highfly",
            "x-resolver-id": item.row.resolver_slug,
            "x-resolver-manifest": HIGHFLY_MANIFEST_URL,
            "x-resolver-refresh": "on_play",
        }
        updated_info = with_resolver_attributes(
            lines[channel.info_line], expected_attributes
        )
        if updated_info != lines[channel.info_line]:
            lines[channel.info_line] = updated_info
            changed = True
            resource_updates += 1
        expected_url = highfly_fallback_url(item.row.resolver_slug)
        if is_highfly_leaf_url(channel.url) and channel.url != expected_url:
            lines[channel.url_line] = expected_url
            changed = True
            resource_updates += 1
    return changed, resource_updates


def resolver_attributes_for(channel: Channel) -> dict[str, str]:
    if has_tvvoo_reference_scheme(channel):
        # The EXTINF line is authoritative for a reference.  Its aliases,
        # logo and any presentation fields must survive a catalogue update;
        # only the resolver family is needed by partitioning and health code.
        return {"x-resolver": "tvvoo"}
    if channel.tvg_id == "0104":
        return {"x-resolver": "tvn", "x-resolver-refresh": "on_play"}
    if channel.tvg_id in {"Meganoticias.cl", "MeganoticiasAhora.cl"}:
        return {
            "x-resolver": "meganoticias",
            "x-resolver-refresh": "on_play",
        }
    resolver_ids = TVVOO_STREAM_RESOLVER_IDS_BY_TVG_ID.get(channel.tvg_id)
    if resolver_ids is None and (
        channel.tvg_id.endswith("@TvVoo") or not CHANNEL_CATALOG_PATH.is_file()
    ):
        # The name-keyed table remains useful for a TvVoo stable identity whose
        # row is not in this checkout. It must never turn a direct M3U row into
        # TvVoo merely because an editor changed that row's visible name.
        resolver_ids = TVVOO_STREAM_RESOLVER_IDS.get(channel.name)
    if resolver_ids:
        return {
            "x-resolver": "tvvoo",
            "x-resolver-endpoint": TVVOO_STREAM_BASE_URL,
            "x-resolver-ids": ";".join(resolver_ids),
            "x-resolver-refresh": "on_play",
            "x-resolver-recipe": TVVOO_RECIPE_ID,
        }
    highfly_slug = highfly_slug_for(channel.tvg_id)
    if highfly_slug:
        return {
            "x-resolver": "highfly",
            "x-resolver-id": highfly_slug,
            "x-resolver-manifest": HIGHFLY_MANIFEST_URL,
            "x-resolver-refresh": "on_play",
        }
    return {}


def resolver_engine_for(channel: Channel) -> str:
    """Return the executable resolver family assigned to ``channel``."""
    return resolver_attributes_for(channel).get("x-resolver", "direct")


def playlist_key_for(channel: Channel) -> str:
    """Return the validation pool assigned to a channel's original source.

    This is deliberately separate from the public output assignment. It keeps
    validation workers and resolver-specific policies isolated. The final
    public list is selected by :func:`publication_playlist_for` from the
    manual main-list membership.
    """
    if channel.tvg_id in MAIN_PLAYLIST_CHANNEL_IDS:
        return "main"
    engine = resolver_engine_for(channel)
    if engine in EXTERNAL_PLAYLIST_RESOLVERS:
        return "external"
    if engine in MAIN_PLAYLIST_RESOLVERS:
        return "main"
    # Unknown/future providers stay in the principal fallback until an
    # explicit executable resolver and list policy are added.
    return "main"


def publication_playlist_for(
    channel: Channel,
    main_channel_ids: set[str] | frozenset[str],
) -> str:
    """Return the effective public-list assignment for this run."""
    return "main" if channel.tvg_id in main_channel_ids else "external"


def is_tvvoo_ar_channel(channel: Channel) -> bool:
    """Identify the requested ar group by its resolver aliases, not its name.

    La identidad estable manda: una fila directa cuyo nombre visible coincide
    con el de un candidato TvVoo (por ejemplo «ESPN 3») no debe heredar sus
    alias ni caer del filtro de salud de la lista externa.
    """
    aliases = TVVOO_STREAM_RESOLVER_IDS_BY_TVG_ID.get(channel.tvg_id)
    if aliases is None and (
        channel.tvg_id.endswith("@TvVoo") or not CHANNEL_CATALOG_PATH.is_file()
    ):
        aliases = TVVOO_STREAM_RESOLVER_IDS.get(channel.name, ())
    return any(
        unquote(alias).endswith("|group:ar")
        for alias in (aliases or ())
    )


def external_vavoo_channel_is_allowed(channel: Channel) -> bool:
    """Return whether a TvVoo candidate is allowed in the public list 2.

    Direct channels and non-TvVoo resolvers are intentionally accepted here;
    the policy narrows only the Vavoo/TvVoo portion of the external catalogue.
    The provider's ``ar`` group is intentionally excluded from publication;
    its catalog entries remain available to the retry inventory.
    """
    if (
        resolver_engine_for(channel) != "tvvoo"
        and "@tvvoo" not in channel.tvg_id.casefold()
    ):
        return True
    if is_tvvoo_ar_channel(channel):
        return False
    searchable = " ".join(
        value
        for value in (channel.tvg_id, channel.name, channel.display_name)
        if value
    )
    return any(
        pattern.search(searchable)
        for pattern in EXTERNAL_VAVOO_ALLOWED_BRAND_PATTERNS
    )


def strip_tvvoo_catalog_block(lines: list[str]) -> list[str]:
    """La lista sin las entradas del bloque TvVoo (su #EXTINF y la línea de URL siguiente)."""
    marker = f'{TVVOO_CATALOG_BLOCK_ATTRIBUTE}="tvvoo-catalogo"'
    result: list[str] = []
    skip_url = False
    for line in lines:
        if skip_url:
            skip_url = False
            if line and not line.startswith("#"):
                continue
        if line.startswith("#EXTINF") and marker in line:
            skip_url = True
            continue
        result.append(line)
    return result


def with_tvvoo_catalog_block(lines: list[str], path: Path | None = None) -> list[str]:
    """La lista con el bloque TvVoo al final (una sola vez, aunque ya lo trajera)."""
    base = strip_tvvoo_catalog_block(lines)
    while base and not base[-1].strip():
        base.pop()
    if not TVVOO_CATALOG_BLOCK_ENABLED:
        # 2026-11-18: bloque apagado a pedido del usuario; se retira lo ya publicado.
        return base
    block_path = TVVOO_CATALOG_BLOCK_PATH if path is None else path
    if not block_path.is_file():
        return base
    block = [
        line
        for line in block_path.read_text(encoding="utf-8-sig").splitlines()
        if line and not line.startswith("#EXTM3U")
    ]
    return base + block


def strip_lista2_new_block(lines: list[str]) -> list[str]:
    """La lista sin el bloque manual de señales nuevas de Lista 2."""
    marker = f'{LISTA2_NEW_BLOCK_ATTRIBUTE}="nuevas"'
    result: list[str] = []
    skip_url = False
    for line in lines:
        if skip_url:
            skip_url = False
            if line and not line.startswith("#"):
                continue
        if line.startswith("#EXTINF") and marker in line:
            skip_url = True
            continue
        result.append(line)
    return result


def _lista2_fold_name(text: str) -> str:
    folded = unicodedata.normalize("NFD", text or "")
    return "".join(char for char in folded if not unicodedata.combining(char)).casefold().lstrip("@#*-_. ")


def _sort_lista2_by_group(lines: list[str]) -> list[str]:
    """Ordena las entradas de Lista 2 por el orden de grupos de Lista 1 y, dentro de cada
    grupo conocido, A-Z por nombre visible. Los grupos no conocidos van al final en su
    orden relativo (estable), para no romper el bloque TvVoo por países."""
    preamble: list[str] = []
    entries: list[list[str]] = []
    for line in lines:
        if line.startswith("#EXTINF"):
            entries.append([line])
        elif entries:
            entries[-1].append(line)
        else:
            preamble.append(line)

    def key(item: tuple[int, list[str]]) -> tuple[int, str, int]:
        index, entry = item
        line = entry[0]
        group_match = re.search(r'\bgroup-title="([^"]*)"', line)
        group = group_match.group(1) if group_match else ""
        rank = LISTA2_GROUP_ORDER.index(group) if group in LISTA2_GROUP_ORDER else len(LISTA2_GROUP_ORDER)
        name = line.rsplit(",", 1)[-1].strip()
        return (rank, _lista2_fold_name(name) if rank < len(LISTA2_GROUP_ORDER) else "", index)

    ordered = [entry for _, entry in sorted(enumerate(entries), key=key)]
    return preamble + [line for entry in ordered for line in entry]


def with_lista2_new_block(lines: list[str], path: Path | None = None) -> list[str]:
    """La lista con el bloque manual de señales nuevas, ordenada por grupos de Lista 1."""
    base = strip_lista2_new_block(lines)
    while base and not base[-1].strip():
        base.pop()
    block_path = LISTA2_NEW_BLOCK_PATH if path is None else path
    if not block_path.is_file():
        return _sort_lista2_by_group(base)
    block = [
        line
        for line in block_path.read_text(encoding="utf-8-sig").splitlines()
        if line and not line.startswith("#EXTM3U")
    ]
    if not block:
        return _sort_lista2_by_group(base)
    return _sort_lista2_by_group(base + [""] + block)


def external_publication_channel_ids(
    channels: list[Channel],
    external_ids: set[str] | frozenset[str],
    available_ids: set[str] | frozenset[str] | None = None,
) -> frozenset[str]:
    """Return currently publishable list-2 IDs.

    ``channel-catalog.m3u`` remains the retry inventory. ``available_ids`` is
    therefore only an output filter: a failed external channel stays in the
    catalogue and can return on a later successful validation. The explicit
    clear-DASH research entries are the one deliberate exception: they remain
    visible in list 2 for manual playback checks, while the next run retries
    their MPD and fragment validation.
    """
    return frozenset(
        channel.tvg_id
        for channel in channels
        if channel.tvg_id in external_ids
        and channel.tvg_id not in EXTERNAL_MANUAL_EXCLUDED_CHANNEL_IDS
        and channel.tvg_id not in EXTERNAL_TVVOO_COMPLEMENT_BLOCK_IDS
        and (
            available_ids is None
            or channel.tvg_id in available_ids
            or channel.tvg_id in EXTERNAL_DASH_TAIL_CHANNEL_IDS
        )
        and external_vavoo_channel_is_allowed(channel)
    )


def external_available_ids_from_health(
    channels: list[Channel],
    external_ids: set[str] | frozenset[str],
    health_state: dict,
) -> frozenset[str]:
    """Return external IDs not marked unavailable by the previous run.

    This is used only by the offline partition validator. Missing health data
    is treated as available for legacy entries. The complete ar import must
    have health evidence before its metadata-only candidates enter list 2.
    """
    raw_channels = health_state.get("channels", {})
    if not isinstance(raw_channels, dict):
        raw_channels = {}
    available: set[str] = set()
    for channel in channels:
        channel_id = channel.tvg_id
        if channel_id not in external_ids:
            continue
        health = raw_channels.get(channel_id)
        if channel_id in EXTERNAL_DASH_TAIL_CHANNEL_IDS:
            available.add(channel_id)
            continue
        if is_tvvoo_ar_channel(channel) and not isinstance(health, dict):
            continue
        if not isinstance(health, dict) or health.get("status") != "temporarily_unavailable":
            available.add(channel_id)
    return frozenset(available)


def is_direct_probe(channel: Channel) -> bool:
    """Return whether a direct channel is intentionally kept for live testing."""
    return (
        resolver_engine_for(channel) == "direct"
        and (
            channel.tvg_id in DIRECT_PROBE_CHANNEL_IDS
            or channel.tvg_id in DASH_PROBE_CHANNEL_IDS
        )
    )


STABLE_ID_ATTRIBUTE = "x-resolver-stable-id"

# Existing public IDs keep their EPG/logo/history when the retired source becomes
# a tokenless reference. This closed mapping cannot authorize another alias.
TVVOO_LEGACY_REFERENCE_KEYS = {
    "SkySportsMainEvent.uk@TvVoo": "unitedkingdom|vavoo_SKY%20SPORTS%20MAIN%20EVENT%7Cgroup%3Auk",
    "DAZNF1.es@TvVoo": "spain|vavoo_DAZN%20F1%7Cgroup%3Aes",
    "TNTSports3.uk@TvVoo": "unitedkingdom|vavoo_TNT%20SPORTS%203%7Cgroup%3Auk",
    "Vavoo.uk.TNTSPORTS4@TvVoo": "unitedkingdom|vavoo_TNT%20SPORT%204%7Cgroup%3Auk",
    "Vavoo.es.EUROSPORT1@TvVoo": "spain|vavoo_EUROSPORT%201%7Cgroup%3Aes",
    "Eurosport2.es@TvVoo": "spain|vavoo_EUROSPORT%202%7Cgroup%3Aes",
}


def with_stable_id_attribute(line: str, stable_id: str) -> str:
    """Set or remove ``x-resolver-stable-id`` (clave TvVoo del editor) on an EXTINF line."""
    metadata, separator, display_name = line.rpartition(",")
    if not separator or not metadata.startswith("#EXTINF:"):
        raise ValueError(f"linea #EXTINF invalida: {line[:120]}")
    if stable_id and ('"' in stable_id or "://" in stable_id or len(stable_id) > 256):
        raise ValueError(f"identidad TvVoo invalida: {stable_id[:80]}")
    stripped = re.sub(
        rf'\s+{re.escape(STABLE_ID_ATTRIBUTE)}="[^"]*"',
        "",
        metadata,
    )
    if stable_id:
        stripped = f'{stripped} {STABLE_ID_ATTRIBUTE}="{stable_id}"'
    return f"{stripped},{display_name}"


def with_resolver_attributes(line: str, attributes: dict[str, str]) -> str:
    metadata, separator, display_name = line.rpartition(",")
    if not separator or not metadata.startswith("#EXTINF:"):
        raise ValueError(f"linea #EXTINF invalida: {line[:120]}")
    for name in RESOLVER_ATTRIBUTE_NAMES:
        metadata = re.sub(
            rf"\s+{re.escape(name)}=(?:\"[^\"]*\"|[^\s,]+)",
            "",
            metadata,
        )
    if attributes:
        encoded = " ".join(f'{name}="{value}"' for name, value in attributes.items())
        metadata = f"{metadata} {encoded}"
    # x-resolver-stable-id (2026-10-18) va siempre al final: las listas se comparan con el
    # catálogo como texto exacto y no debe cambiar de lugar al rehacer los metadatos.
    stable_match = re.search(rf'\s+{re.escape(STABLE_ID_ATTRIBUTE)}="([^"]*)"', metadata)
    if stable_match:
        metadata = metadata[: stable_match.start()] + metadata[stable_match.end():]
        metadata = f'{metadata} {STABLE_ID_ATTRIBUTE}="{stable_match.group(1)}"'
    return f"{metadata},{display_name}"


def with_display_name(line: str, display_name: str) -> str:
    """Set the app-visible EXTINF title while preserving its stable identity."""
    metadata, separator, _ = line.rpartition(",")
    label = display_name.strip()
    if (
        not separator
        or not metadata.startswith("#EXTINF:")
        or not label
        or len(label) > 160
        or "\n" in label
        or "\r" in label
        or DISPLAY_NAME_UNSAFE_PATTERN.search(label)
    ):
        raise ValueError("manifiesto de presentacion: nombre visible invalido")
    return f"{metadata},{label}"


def load_presentation_overrides(
    path: Path = PRESENTATION_OVERRIDES_PATH,
) -> dict[str, object]:
    """Load the durable presentation decisions recorded by the directed runner."""
    empty: dict[str, object] = {
        "schema": 1,
        "orders": {},
        "info_lines": {},
        "logos": {},
        "names": {},
        "excluded_m3u": [],
        "trial_m3u": [],
        "external_list_disabled": False,
        "assets": [],
    }
    if not path.exists():
        return empty
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{path.name} no es JSON valido: {error}") from error
    if not isinstance(payload, dict) or payload.get("schema", 1) != 1:
        raise ValueError(f"{path.name} debe usar schema 1")
    presentation = payload.get("presentation", payload)
    if not isinstance(presentation, dict):
        raise ValueError(f"{path.name}: presentation debe ser un objeto")
    orders = presentation.get("orders", {})
    if not isinstance(orders, dict):
        raise ValueError(f"{path.name}: orders debe ser un objeto")
    normalized_orders: dict[str, list[str]] = {}
    for playlist_name, raw_order in orders.items():
        if not isinstance(raw_order, list):
            raise ValueError(f"{path.name}: orden invalido para {playlist_name}")
        order = [str(channel_id).strip() for channel_id in raw_order]
        if any(not channel_id for channel_id in order):
            raise ValueError(f"{path.name}: orden con tvg-id vacio")
        if len(order) != len(set(order)):
            raise ValueError(f"{path.name}: orden duplicado para {playlist_name}")
        normalized_orders[str(playlist_name)] = order
    info_lines = presentation.get("info_lines", {})
    if not isinstance(info_lines, dict):
        raise ValueError(f"{path.name}: info_lines debe ser un objeto")
    normalized_info: dict[str, str] = {}
    for channel_id, raw_line in info_lines.items():
        stable_id = str(channel_id).strip()
        line = str(raw_line)
        if not stable_id or not line.startswith("#EXTINF:"):
            raise ValueError(f"{path.name}: info_line invalida para {channel_id}")
        match = re.search(r'\btvg-id="([^"]+)"', line)
        if not match or match.group(1) != stable_id:
            raise ValueError(f"{path.name}: info_line no coincide con {stable_id}")
        normalized_info[stable_id] = line
    logos = presentation.get("logos", {})
    if not isinstance(logos, dict):
        raise ValueError(f"{path.name}: logos debe ser un objeto por tvg-id")
    normalized_logos: dict[str, str] = {}
    for channel_id, raw_logo in logos.items():
        stable_id = str(channel_id).strip()
        logo_path = str(raw_logo).replace("\\", "/").strip()
        if (
            not stable_id
            or not logo_path.startswith("logos/")
            or any(part in {"", ".", ".."} for part in logo_path.split("/"))
        ):
            raise ValueError(f"{path.name}: ruta de logo invalida para {channel_id}")
        candidate = Path(__file__).parent / logo_path.replace("/", os.sep)
        logo_root = (Path(__file__).parent / "logos").resolve()
        try:
            candidate.resolve().relative_to(logo_root)
        except ValueError as error:
            raise ValueError(
                f"{path.name}: ruta de logo fuera de logos para {channel_id}"
            ) from error
        if not candidate.is_file():
            raise ValueError(f"{path.name}: no existe el logo {logo_path}")
        normalized_logos[stable_id] = logo_path
    raw_names = presentation.get("names", {})
    if not isinstance(raw_names, dict):
        raise ValueError(f"{path.name}: names debe ser un objeto por identidad")
    normalized_names: dict[str, str] = {}
    for channel_id, raw_name in raw_names.items():
        stable_id = str(channel_id).strip()
        if not isinstance(raw_name, str):
            raise ValueError(f"{path.name}: nombre invalido para {channel_id}")
        display_name = raw_name.strip()
        if (
            not stable_id
            or len(stable_id) > 512
            or not display_name
            or len(display_name) > 160
            or DISPLAY_NAME_UNSAFE_PATTERN.search(display_name)
        ):
            raise ValueError(f"{path.name}: nombre visible invalido para {channel_id}")
        normalized_names[stable_id] = display_name
    raw_excluded = presentation.get("excluded_m3u", [])
    if not isinstance(raw_excluded, list):
        raise ValueError(f"{path.name}: excluded_m3u debe ser una lista de tvg-id")
    normalized_excluded: list[str] = []
    for raw_id in raw_excluded:
        if not isinstance(raw_id, str):
            raise ValueError(f"{path.name}: excluded_m3u solo acepta tvg-id de texto")
        stable_id = raw_id.strip()
        if (
            not stable_id
            or len(stable_id) > 512
            or "\n" in stable_id
            or "\r" in stable_id
            or "://" in stable_id
            or stable_id.lower().endswith((".m3u", ".m3u8", ".mpd"))
        ):
            raise ValueError(f"{path.name}: tvg-id invalido en excluded_m3u")
        if stable_id in normalized_excluded:
            raise ValueError(f"{path.name}: tvg-id duplicado en excluded_m3u: {stable_id}")
        normalized_excluded.append(stable_id)
    raw_trial = presentation.get("trial_m3u", [])
    if not isinstance(raw_trial, list) or any(
        not isinstance(item, str)
        or not item.strip()
        or len(item) > 512
        or "://" in item
        or "\n" in item
        or "\r" in item
        for item in raw_trial
    ):
        raise ValueError(f"{path.name}: trial_m3u debe ser una lista de tvg-id")
    normalized_trial = sorted({item.strip() for item in raw_trial})
    external_disabled = presentation.get("external_list_disabled", False)
    if not isinstance(external_disabled, bool):
        raise ValueError(f"{path.name}: external_list_disabled debe ser true o false")
    assets = presentation.get("assets", [])
    if not isinstance(assets, list) or any(not isinstance(asset, str) for asset in assets):
        raise ValueError(f"{path.name}: assets debe ser una lista de rutas")
    return {
        "schema": 1,
        "orders": normalized_orders,
        "info_lines": normalized_info,
        "logos": normalized_logos,
        "names": normalized_names,
        "excluded_m3u": normalized_excluded,
        "trial_m3u": normalized_trial,
        "external_list_disabled": external_disabled,
        "assets": sorted({asset.replace("\\", "/") for asset in assets}),
    }


def trial_m3u_ids(overrides: dict[str, object] | None = None) -> frozenset[str]:
    """Canales de Lista 1 en prueba (2026-10-04).

    Se publican tal cual en m3u.m3u, pero quedan fuera del mantenimiento: no se
    validan ni se reparan, no cuentan en la salud ni en la compuerta EPG y no
    se les busca guía. Los marca el editor (``trial_m3u``) hasta oficializarlos.
    """
    source = load_presentation_overrides() if overrides is None else overrides
    value = source.get("trial_m3u", []) if isinstance(source, dict) else []
    return frozenset(str(item) for item in value) if isinstance(value, list) else frozenset()


def external_list_disabled(overrides: dict[str, object] | None = None) -> bool:
    """Lista 2 vacía por decisión editorial (``external_list_disabled``)."""
    source = load_presentation_overrides() if overrides is None else overrides
    return isinstance(source, dict) and source.get("external_list_disabled") is True


def _reorder_lines_by_override(lines: list[str], desired_ids: list[str]) -> list[str]:
    channels = parse_channels(lines)
    if not channels:
        return list(lines)
    rank = {channel_id: index for index, channel_id in enumerate(desired_ids)}
    ordered = sorted(
        enumerate(channels),
        key=lambda item: (rank.get(item[1].tvg_id, len(rank)), item[0]),
    )
    first_info_line = min(channel.info_line for channel in channels)
    header = [
        line for line in lines[:first_info_line] if line.startswith("#EXTM3U")
    ]
    if not header:
        header = ["#EXTM3U"]
    result = list(header)
    previous_group = None
    for _, channel in ordered:
        if channel.group != previous_group:
            result.extend(["", f"# {channel.group}" if channel.group else ""])
            previous_group = channel.group
        result.extend((lines[channel.info_line], lines[channel.url_line]))
    while result and result[-1] == "":
        result.pop()
    return result


def apply_presentation_overrides(
    lines: list[str],
    playlist_name: str,
    overrides: dict[str, object] | None = None,
) -> bool:
    """Apply durable metadata/order decisions after automatic normalization."""
    payload = overrides if overrides is not None else load_presentation_overrides()
    info_lines = payload.get("info_lines", {})
    orders = payload.get("orders", {})
    logos = payload.get("logos", {})
    names = payload.get("names", {})
    if (
        not isinstance(info_lines, dict)
        or not isinstance(orders, dict)
        or not isinstance(logos, dict)
        or not isinstance(names, dict)
    ):
        raise ValueError("manifiesto de presentacion invalido")
    changed = False
    channels = parse_channels(lines)
    for channel in channels:
        resolver_attributes = resolver_attributes_for(channel)
        override = info_lines.get(channel.tvg_id)
        if override:
            current_attrs = dict(_M3U_ATTRIBUTE_PATTERN.findall(lines[channel.info_line]))
            if is_tvvoo_reference(channel):
                # A presentation snapshot may predate the reference migration.
                # Keep current routing metadata while applying its visible fields.
                resolver_attributes = {key: value for key, value in current_attrs.items()
                                       if key in RESOLVER_ATTRIBUTE_NAMES or key == "x-resolver-country"}
                override = re.sub(r'\s+x-resolver-country="[^"]*"', "", str(override))
            elif current_attrs.get("x-resolver") == "highfly":
                # Highfly rota sus slugs a diario: el catálogo ya trae el vigente (layout). La
                # tabla de resolver_attributes_for busca por nombre y Sky Sports F1 y F1 UHD se
                # llaman igual, así que devolvía el slug del otro canal (2026-11-21/22: el runner
                # fallaba con «la salida publica no adopto la URL o los metadatos»).
                resolver_attributes = {key: value for key, value in current_attrs.items()
                                       if key in RESOLVER_ATTRIBUTE_NAMES}
            updated = with_resolver_attributes(
                str(override), resolver_attributes
            )
            # La clave TvVoo del editor la escribe el runner (2026-10-18), no la presentación:
            # una línea guardada no debe borrarla.
            stable_match = re.search(
                rf'\b{re.escape(STABLE_ID_ATTRIBUTE)}="([^"]*)"', lines[channel.info_line]
            )
            updated = with_stable_id_attribute(
                updated, stable_match.group(1) if stable_match else ""
            )
            if updated != lines[channel.info_line]:
                lines[channel.info_line] = updated
                changed = True
        display_name = names.get(channel.tvg_id)
        # Solo el nombre de presentación de un resolutor TvVoo conserva el
        # título canónico. Una fila directa no se vuelve TvVoo por compartir
        # una etiqueta visible con una clave del mapa del proveedor.
        if display_name and resolver_attributes.get("x-resolver") != "tvvoo":
            updated = with_display_name(lines[channel.info_line], str(display_name))
            if updated != lines[channel.info_line]:
                lines[channel.info_line] = updated
                changed = True
        logo_path = logos.get(channel.tvg_id)
        if logo_path:
            normalized = str(logo_path).replace("\\", "/").strip()
            if not normalized.startswith("logos/") or any(
                part in {"", ".", ".."} for part in normalized.split("/")
            ):
                print(
                    "AVISO: ruta de logo invalida para "
                    f"{channel.tvg_id}: {normalized}",
                    file=sys.stderr,
                )
                continue
            logo_file = Path(__file__).parent / normalized.replace("/", os.sep)
            logo_root = (Path(__file__).parent / "logos").resolve()
            try:
                logo_file.resolve().relative_to(logo_root)
            except ValueError:
                print(
                    "AVISO: logo fuera de logos para "
                    f"{channel.tvg_id}: {normalized}",
                    file=sys.stderr,
                )
                continue
            if not logo_file.is_file():
                print(
                    "AVISO: no existe el logo "
                    f"{normalized} para {channel.tvg_id}",
                    file=sys.stderr,
                )
                continue
            logo_url = f"{LOCAL_LOGOS_PUBLIC_BASE}/{quote(normalized[6:], safe='/-._~')}"
            original = lines[channel.info_line]
            updated = re.sub(
                r'(\btvg-logo=")[^"]*(")',
                lambda match: f"{match.group(1)}{logo_url}{match.group(2)}",
                original,
                count=1,
            )
            if updated == original and not re.search(r'\btvg-logo="', original):
                metadata, separator, display_name = original.rpartition(",")
                if separator and metadata.startswith("#EXTINF:"):
                    updated = f'{metadata} tvg-logo="{logo_url}",{display_name}'
            if updated != original:
                lines[channel.info_line] = updated
                changed = True
    desired_ids = orders.get(playlist_name)
    if isinstance(desired_ids, list) and desired_ids:
        reordered = _reorder_lines_by_override(lines, desired_ids)
        if reordered != lines:
            lines[:] = reordered
            changed = True
    return changed


def _stream_override_entries(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{path.name} no es JSON valido: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} debe contener un objeto JSON")
    raw_channels = payload.get("channels", payload)
    if not isinstance(raw_channels, dict):
        raise ValueError(f"{path.name}: channels debe ser un objeto por tvg-id")
    entries: dict[str, dict[str, str]] = {}
    for channel_id, raw_entry in raw_channels.items():
        stable_id = str(channel_id).strip()
        entry = raw_entry if isinstance(raw_entry, dict) else {"url": raw_entry}
        url = str(
            entry.get("url", entry.get("stream_url", entry.get("candidate_url", "")))
        ).strip()
        if not stable_id or not is_persistable_stream_override_url(url):
            raise ValueError(
                f"{path.name}: {channel_id} necesita una URL HTTP(S) estable, sin token"
            )
        entries[stable_id] = {"url": url}
    return entries


def is_persistable_stream_override_url(url: str) -> bool:
    """Accept only durable stream choices, never a signed playback response."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    if parsed.query or parsed.fragment:
        return False
    lowered = url.casefold()
    return not any(
        marker in lowered
        for marker in (
            "/sunshine/",
            "access_token=",
            "token=",
            "serverkey",
            "sig=",
            "signature=",
            "hdnts=",
            "expires=",
        )
    )


def stream_override_urls(
    path: Path = STREAM_OVERRIDES_PATH,
) -> dict[str, str]:
    return {
        channel_id: entry["url"]
        for channel_id, entry in _stream_override_entries(path).items()
    }


def apply_stream_overrides(
    lines: list[str],
    overrides: dict[str, str] | None = None,
) -> set[str]:
    urls = overrides if overrides is not None else stream_override_urls()
    applied: set[str] = set()
    for channel in parse_channels(lines):
        if channel.tvg_id not in urls:
            continue
        lines[channel.url_line] = urls[channel.tvg_id]
        applied.add(channel.tvg_id)
    unknown = sorted(set(urls) - applied)
    if unknown:
        raise ValueError(
            "stream-overrides.json contiene canales fuera del catalogo: "
            + ", ".join(unknown)
        )
    return applied


def lista2_new_block_channels(path: Path | None = None) -> list[Channel]:
    """Canales del bloque manual de señales nuevas de Lista 2."""
    block_path = LISTA2_NEW_BLOCK_PATH if path is None else path
    if not block_path.is_file():
        return []
    return parse_channels(block_path.read_text(encoding="utf-8-sig").splitlines())


def apply_stream_overrides_to_lista2_new_block(
    overrides: dict[str, str] | None = None,
    path: Path | None = None,
) -> set[str]:
    """Aplica las URLs fijadas al bloque de señales nuevas de Lista 2.

    El bloque es la fuente de esas filas al escribir m3u-externa.m3u, así que un cambio
    dirigido o la medición diaria debe actualizarlo antes de regenerar las listas.
    """
    block_path = LISTA2_NEW_BLOCK_PATH if path is None else path
    if not block_path.is_file():
        return set()
    urls = overrides if overrides is not None else stream_override_urls()
    original = block_path.read_text(encoding="utf-8-sig")
    lines = original.splitlines()
    present = {channel.tvg_id for channel in parse_channels(lines)}
    wanted = {key: url for key, url in urls.items() if key in present}
    if not wanted:
        return set()
    applied = apply_stream_overrides(lines, wanted)
    updated = "\n".join(lines) + "\n"
    if applied and updated != original:
        block_path.write_text(updated, encoding="utf-8", newline="\n")
    return applied


def pin_resolver_metadata(lines: list[str]) -> bool:
    changed = False
    for channel in parse_channels(lines):
        if channel.info_line < 0:
            continue
        # The shared public addon was retired. Keep its editorial identity,
        # never its /live/ URL, which now redirects to an HTML guide.
        attrs = dict(_M3U_ATTRIBUTE_PATTERN.findall(lines[channel.info_line]))
        stable_id = attrs.get(STABLE_ID_ATTRIBUTE, "")
        if (attrs.get("x-resolver") == "tvvoo" and stable_id
                and urlparse(channel.url).hostname == "tvvoo.hayd.uk"):
            if (channel.tvg_id != stable_id + "@TvVoo"
                    and TVVOO_LEGACY_REFERENCE_KEYS.get(channel.tvg_id) != stable_id):
                raise ValueError(f"{channel.tvg_id}: migración TvVoo sin identidad canónica verificada")
            reference = "tvvoo://channel/" + quote(stable_id, safe="")
            if not is_tvvoo_reference(replace(channel, url=reference)):
                raise ValueError(f"{channel.tvg_id}: identidad TvVoo inválida")
            country = stable_id.split("|", 1)[0]
            if attrs.get("x-resolver-country", country) != country:
                raise ValueError(f"{channel.tvg_id}: país TvVoo distinto de la identidad")
            if "x-resolver-country" not in attrs:
                metadata, _, title = lines[channel.info_line].rpartition(",")
                lines[channel.info_line] = f'{metadata} x-resolver-country="{country}",{title}'
            lines[channel.url_line] = reference
            changed = True
            continue
        if is_tvvoo_reference(channel):
            # App-exported references have no renewable HLS metadata.  Do not
            # rewrite their aliases or URI while normalizing legacy entries.
            continue
        original = lines[channel.info_line]
        attributes = resolver_attributes_for(channel)
        updated = with_resolver_attributes(original, attributes)
        if updated != original:
            lines[channel.info_line] = updated
            changed = True
            resolver = attributes.get("x-resolver", "directo")
            print(f"  [OK] {channel.name}: metadatos de resolutor {resolver}")
    return changed


def resolver_catalog_text(catalog: dict) -> str:
    return json.dumps(catalog, indent=2, ensure_ascii=False) + "\n"


def catalog_version_key(value: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d{4}(?:\.\d+){3}", value):
        raise ValueError(f"catalogVersion invalida: {value}")
    return tuple(int(part) for part in value.split("."))


def next_catalog_version(value: str) -> str:
    parts = list(catalog_version_key(value))
    parts[-1] += 1
    return f"{parts[0]:04d}.{parts[1]:02d}.{parts[2]:02d}.{parts[3]}"


def write_resolver_catalog(path: Path = RESOLVER_CATALOG_PATH) -> bool:
    base_version = RESOLVER_CATALOG_VERSION
    base_expected = build_resolver_catalog(catalog_version=base_version)
    expected_version = base_version
    current = None
    if path.exists():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"{path.name} existente no es JSON valido: {error}") from error
        current_version = str(current.get("catalogVersion", ""))
        current_key = catalog_version_key(current_version)
        base_key = catalog_version_key(base_version)
        if current == base_expected:
            return False
        if current_key < base_key:
            expected_version = base_version
        elif current_key == base_key:
            expected_version = next_catalog_version(base_version)
        else:
            # A previous maintenance run may already have advanced the patch
            # component. Rebuild that exact version first; only advance it
            # again when the stable map really changed.
            current_expected = build_resolver_catalog(
                catalog_version=current_version
            )
            if current == current_expected:
                return False
            expected_version = next_catalog_version(current_version)
    expected = build_resolver_catalog(catalog_version=expected_version)
    if current == expected:
        return False
    path.write_text(resolver_catalog_text(expected), encoding="utf-8", newline="\n")
    print(f"  [OK] {path.name}: catalogo {expected_version} generado")
    return True


def iter_catalog_urls(value: object):
    if isinstance(value, dict):
        for nested in value.values():
            yield from iter_catalog_urls(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from iter_catalog_urls(nested)
    elif isinstance(value, str) and value.startswith(("http://", "https://")):
        yield value


def validate_resolver_catalog(path: Path = RESOLVER_CATALOG_PATH) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
        catalog = json.loads(raw)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{path.name} no es JSON valido: {error}") from error
    if len(raw.encode("utf-8")) > 262_144:
        raise ValueError(f"{path.name} supera el limite de 256 KiB de VibeM3U")
    if catalog.get("schemaVersion") != RESOLVER_SCHEMA_VERSION:
        raise ValueError("resolver-catalog.json debe usar schemaVersion 1")
    catalog_version_key(str(catalog.get("catalogVersion", "")))
    providers = catalog.get("providers")
    if not isinstance(providers, list):
        raise ValueError("resolver-catalog.json no contiene providers validos")
    ids = [provider.get("id") for provider in providers if isinstance(provider, dict)]
    engines = {
        provider.get("engine") for provider in providers if isinstance(provider, dict)
    }
    if len(ids) != len(set(ids)):
        raise ValueError("resolver-catalog.json contiene proveedores duplicados")
    if set(ids) != ALLOWED_RESOLVER_ENGINES or engines != ALLOWED_RESOLVER_ENGINES:
        raise ValueError("el catalogo contiene motores fuera del contrato permitido")
    forbidden = ("serverkey", "/sunshine/", "access_token=", "token=", "streams[].url")
    lowered = raw.lower()
    if any(marker in lowered for marker in forbidden):
        raise ValueError("el catalogo contiene una clave, token o URL de sesion")
    allowed_hosts = {
        "stremio-addon-wheat.vercel.app",
        "live.tvn.cl",
        "www.tvn.cl",
        "tvn-live-test-506364290967.southamerica-west1.run.app",
        "mdstrm.com",
        "www.meganoticias.cl",
        "api-sitios.megamedia.cl",
        "www.24horas.cl",
        "tvvoo.hayd.uk",
        "papacito.cfd",
        "sports.highfly.to",
        "raw.githubusercontent.com",
    }
    for url in iter_catalog_urls(catalog):
        parsed = urlparse(url.replace("{streamId}", "stream").replace("{id}", "id"))
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in allowed_hosts:
            raise ValueError(f"endpoint no permitido en catalogo: {url}")
        if parsed.hostname == "raw.githubusercontent.com" and not parsed.path.startswith(
            "/SPxMM3R1/lista-m3u/"
        ):
            raise ValueError(f"ruta GitHub Raw no permitida: {url}")
    by_id = {provider["id"]: provider for provider in providers}
    tvvoo_config = by_id["tvvoo"].get("config", {})
    if tvvoo_config.get("recipeId") != TVVOO_RECIPE_ID:
        raise ValueError("TvVoo debe autorizar la receta declarativa versionada")
    if tvvoo_config.get("validationMode") != TVVOO_VALIDATION_MODE:
        raise ValueError("TvVoo debe exigir validacion por firma multimedia")
    if tvvoo_config.get("maxPayloadDepth") != 6:
        raise ValueError("TvVoo debe conservar el limite de profundidad del payload")
    if tvvoo_config.get("maxExtractedStrings") != 256:
        raise ValueError("TvVoo debe conservar el limite de cadenas del payload")
    aliases = by_id["tvvoo"].get("compatibilityAliases")
    expected_aliases = {
        name: list(values) for name, values in TVVOO_STREAM_RESOLVER_IDS.items()
    }
    if aliases != expected_aliases:
        raise ValueError("los aliases TvVoo no coinciden con la fuente del actualizador")
    highfly_manifest = by_id["highfly"].get("config", {}).get("manifestUrl")
    if highfly_manifest != HIGHFLY_MANIFEST_URL or "/configure" in highfly_manifest:
        raise ValueError("Highfly debe apuntar al manifest.json con el código configurado")
    return catalog


def validate_playlist_resolvers(lines: list[str]) -> dict[str, int]:
    channels = parse_channels(lines)
    identities: set[tuple[str, str]] = set()
    counts = {engine: 0 for engine in sorted(ALLOWED_RESOLVER_ENGINES)}
    for channel in channels:
        identity = (channel.tvg_id, channel.name)
        if identity in identities:
            raise ValueError(
                f"entrada de canal duplicada: {channel.name} ({channel.tvg_id})"
            )
        identities.add(identity)
        line = lines[channel.info_line]
        attrs = {
            name: match.group(1)
            for name in RESOLVER_ATTRIBUTE_NAMES
            if (match := re.search(rf'\b{re.escape(name)}="([^"]*)"', line))
        }
        if urlparse(channel.url).scheme == "vibem3u":
            raise ValueError(f"{channel.name}: referencia interna sin resolutor")
        if has_tvvoo_reference_scheme(channel):
            if not is_tvvoo_reference(channel):
                raise ValueError(f"{channel.name}: referencia TvVoo invalida")
            stable_id = tvvoo_reference_stable_id(channel)
            stable_alias = stable_id.split("|", 1)[1]
            aliases = [
                alias
                for alias in attrs.get("x-resolver-ids", "").split(";")
                if alias
            ]
            resolver_id = attrs.get("x-resolver-id", "")
            if attrs.get("x-resolver") != "tvvoo":
                raise ValueError(
                    f"{channel.name}: referencia TvVoo sin x-resolver=tvvoo"
                )
            if not aliases and resolver_id:
                aliases = [resolver_id]
            if not aliases or stable_alias not in aliases:
                raise ValueError(
                    f"{channel.name}: referencia TvVoo sin alias estable del URI"
                )
            if resolver_id and resolver_id != stable_alias:
                raise ValueError(
                    f"{channel.name}: x-resolver-id no coincide con el URI TvVoo"
                )
            if (channel.tvg_id and channel.tvg_id != stable_id + "@TvVoo"
                    and TVVOO_LEGACY_REFERENCE_KEYS.get(channel.tvg_id) != stable_id):
                raise ValueError(
                    f"{channel.name}: tvg-id no coincide con el stableId TvVoo"
                )
            country_match = re.search(r'\bx-resolver-country="([^"]*)"', line)
            reference_country = country_match.group(1) if country_match else ""
            if reference_country != stable_id.split("|", 1)[0]:
                raise ValueError(
                    f"{channel.name}: x-resolver-country no coincide con el URI TvVoo"
                )
            serialized = " ".join(attrs.values()).lower()
            if any(marker in serialized for marker in ("/sunshine/", "serverkey", "token=")):
                raise ValueError(f"{channel.name}: referencia TvVoo contiene datos temporales")
            counts["tvvoo"] += 1
            continue
        expected = resolver_attributes_for(channel)
        highfly_dynamic_match = (
            expected.get("x-resolver") == "highfly"
            and set(attrs) == set(expected)
            and attrs.get("x-resolver") == "highfly"
            and attrs.get("x-resolver-manifest") == expected.get("x-resolver-manifest")
            and attrs.get("x-resolver-refresh") == "on_play"
            and bool(
                HIGHFLY_LEAF_ID_PATTERN.fullmatch(
                    f"leaf:{attrs.get('x-resolver-id', '')}"
                )
            )
        )
        if attrs != expected and not highfly_dynamic_match:
            raise ValueError(
                f"{channel.name}: metadatos de resolutor distintos al contrato"
            )
        engine = attrs.get("x-resolver")
        if not engine:
            continue
        if engine not in ALLOWED_RESOLVER_ENGINES:
            raise ValueError(f"{channel.name}: resolutor no permitido {engine}")
        if not channel.tvg_id:
            raise ValueError(f"{channel.name}: canal dinamico sin tvg-id estable")
        counts[engine] += 1
        serialized = " ".join(attrs.values()).lower()
        if any(marker in serialized for marker in ("/sunshine/", "serverkey", "token=")):
            raise ValueError(f"{channel.name}: atributos contienen datos temporales")
        if engine == "tvvoo":
            aliases = attrs.get("x-resolver-ids", "").split(";")
            if not aliases or any(not alias for alias in aliases):
                raise ValueError(f"{channel.name}: TvVoo sin aliases estables")
            expected_aliases = expected.get("x-resolver-ids", "").split(";")
            expected_aliases = [alias for alias in expected_aliases if alias]
            if tuple(aliases) != tuple(expected_aliases):
                raise ValueError(f"{channel.name}: aliases TvVoo fuera de orden")
            if attrs.get("x-resolver-recipe") != TVVOO_RECIPE_ID:
                raise ValueError(f"{channel.name}: receta TvVoo ausente o desconocida")
        elif engine == "highfly":
            if not attrs.get("x-resolver-id") or not attrs.get("x-resolver-manifest"):
                raise ValueError(f"{channel.name}: Highfly incompleto")
            if "/configure" in attrs["x-resolver-manifest"]:
                raise ValueError(f"{channel.name}: Highfly apunta a HTML configure")
            if not HIGHFLY_LEAF_ID_PATTERN.fullmatch(
                f"leaf:{attrs['x-resolver-id']}"
            ):
                raise ValueError(f"{channel.name}: slug Highfly invalido")
    production_meganoticias = [
        channel for channel in channels if channel.tvg_id == "Meganoticias.cl"
    ]
    if len(production_meganoticias) != 1:
        raise ValueError("Meganoticias.cl debe conservar exactamente una entrada")
    production_attributes = resolver_attributes_for(production_meganoticias[0])
    if production_attributes.get("x-resolver") != "meganoticias":
        raise ValueError("Meganoticias.cl debe usar el resolutor oficial")
    for channel in channels:
        if channel.url.startswith("https://jmp2.uk/plu-") and resolver_attributes_for(channel):
            raise ValueError(f"{channel.name}: Pluto no debe usar x-resolver")
    expected_tvvoo = set(TVVOO_STREAM_RESOLVER_IDS)
    actual_tvvoo = {
        channel.name
        for channel in channels
        if resolver_attributes_for(channel).get("x-resolver") == "tvvoo"
    }
    missing_tvvoo = sorted(expected_tvvoo - actual_tvvoo)
    if missing_tvvoo:
        raise ValueError("faltan canales TvVoo del mapa: " + ", ".join(missing_tvvoo))
    missing_highfly = sorted(
        set(HIGHFLY_RESOLVER_CHANNELS)
        - {
            channel.tvg_id
            for channel in channels
            if resolver_attributes_for(channel).get("x-resolver") == "highfly"
        }
    )
    if missing_highfly:
        raise ValueError("faltan canales Highfly: " + ", ".join(missing_highfly))
    return counts


def validate_resolver_contract(lines: list[str]) -> dict[str, int]:
    validate_resolver_catalog()
    counts = validate_playlist_resolvers(lines)
    print(
        "Contrato de resolutores valido: "
        + ", ".join(f"{engine}={count}" for engine, count in counts.items())
    )
    return counts


def playlist_records_by_id(lines: list[str], *, label: str) -> dict[str, tuple[str, str]]:
    channels = parse_channels(lines)
    stable_channel_ids(channels, label=label)
    return {
        channel.tvg_id: (lines[channel.info_line], lines[channel.url_line])
        for channel in channels
    }


def validate_public_playlist_partition(
    catalog_lines: list[str],
    main_lines: list[str],
    external_lines: list[str],
    expected_main_ids: set[str] | frozenset[str],
    expected_external_ids: set[str] | frozenset[str] | None = None,
    excluded_ids: set[str] | frozenset[str] = frozenset(),
) -> dict[str, int]:
    """Prove that both public lists match their explicit membership policy."""
    external_lines = strip_tvvoo_catalog_block(external_lines)
    catalog_channels = parse_channels(catalog_lines)
    catalog = playlist_records_by_id(catalog_lines, label=CHANNEL_CATALOG_PATH.name)
    main_channels = parse_channels(main_lines)
    playlist_records_by_id(main_lines, label=DEFAULT_PLAYLIST.name)
    external_channels = parse_channels(external_lines)
    playlist_records_by_id(external_lines, label=EXTERNAL_PLAYLIST.name)
    main: dict[str, tuple[str, str]] = {}
    main_channel_by_catalog_id: dict[str, Channel] = {}
    for channel in main_channels:
        catalog_id = catalog_id_for_public_channel(channel, catalog_channels)
        if catalog_id is None:
            continue
        if catalog_id in main:
            raise ValueError(
                f"{catalog_id}: la lista principal repite la identidad del catalogo"
            )
        main[catalog_id] = (main_lines[channel.info_line], main_lines[channel.url_line])
        main_channel_by_catalog_id[catalog_id] = channel
    external: dict[str, tuple[str, str]] = {}
    external_channel_by_catalog_id: dict[str, Channel] = {}
    for channel in external_channels:
        catalog_id = catalog_id_for_public_channel(channel, catalog_channels)
        if catalog_id is None:
            continue
        external[catalog_id] = (
            external_lines[channel.info_line],
            external_lines[channel.url_line],
        )
        external_channel_by_catalog_id[catalog_id] = channel
    catalog_ids = set(catalog)
    visible_catalog_ids = catalog_ids - set(excluded_ids)
    expected_main = set(expected_main_ids)
    if not expected_main:
        raise ValueError("la membresia manual de m3u.m3u no puede estar vacia")
    unknown_main = sorted(expected_main - visible_catalog_ids)
    if unknown_main:
        raise ValueError(
            "la lista principal manual contiene IDs fuera del catalogo o excluidos: "
            + ", ".join(unknown_main)
        )
    if set(main) != expected_main:
        missing = sorted(expected_main - set(main))
        added = sorted(set(main) - expected_main)
        raise ValueError(
            "la automatizacion altero la membresia manual de m3u.m3u; "
            f"faltan={missing}, agregados={added}"
        )
    expected_external = (
        visible_catalog_ids - expected_main
        if expected_external_ids is None
        else set(expected_external_ids)
    )
    unknown_external = sorted(expected_external - visible_catalog_ids)
    if unknown_external:
        raise ValueError(
            "la lista externa contiene IDs fuera del catalogo: "
            + ", ".join(unknown_external)
        )
    overlap_expected = sorted(expected_main.intersection(expected_external))
    if overlap_expected:
        raise ValueError(
            "la politica publica repite canales entre listas: "
            + ", ".join(overlap_expected)
        )
    if set(external) != expected_external:
        missing = sorted(expected_external - set(external))
        added = sorted(set(external) - expected_external)
        raise ValueError(
            "m3u-externa.m3u no coincide con el complemento del catalogo; "
            f"faltan={missing}, agregados={added}"
        )
    overlap = sorted(set(main).intersection(external))
    if overlap:
        raise ValueError("canales repetidos entre listas: " + ", ".join(overlap))
    for channel_id, record in {**main, **external}.items():
        public_channel = main_channel_by_catalog_id.get(channel_id) or external_channel_by_catalog_id.get(channel_id)
        if public_channel is not None and is_tvvoo_reference(public_channel):
            continue
        if record != catalog[channel_id]:
            raise ValueError(
                f"{channel_id}: la salida publica no adopto la URL o "
                "los metadatos de resolutor actuales del catalogo"
            )
    print(
        "Particion manual valida: "
        f"principal={len(main)}, externa={len(external)}, catalogo={len(catalog)}"
    )
    return {
        "main_channels": len(main),
        "external_channels": len(external),
        "catalog_channels": len(catalog),
    }


def pin_preferred_logos(lines: list[str]) -> bool:
    changed = False
    for channel in parse_channels(lines):
        preferred = PREFERRED_LOGOS.get(channel.name)
        if not preferred or channel.info_line < 0:
            continue
        original = lines[channel.info_line]
        updated = re.sub(
            r'(\btvg-logo=")[^"]+(\")',
            lambda match: f"{match.group(1)}{preferred}{match.group(2)}",
            original,
        )
        if updated != original:
            lines[channel.info_line] = updated
            changed = True
            print(f"  [OK] {channel.name}: logo preferido configurado")
    return changed


def pin_news_channel_order(lines: list[str]) -> bool:
    channels = {channel.name: channel for channel in parse_channels(lines)}
    if not all(name in channels for name in NEWS_CHANNEL_ORDER):
        return False
    slots = sorted(
        (channels[name].info_line, channels[name].url_line)
        for name in NEWS_CHANNEL_ORDER
    )
    current = [
        next(name for name in NEWS_CHANNEL_ORDER if channels[name].info_line == info_line)
        for info_line, _ in slots
    ]
    if tuple(current) == NEWS_CHANNEL_ORDER:
        return False
    records = {
        name: (lines[channels[name].info_line], lines[channels[name].url_line])
        for name in NEWS_CHANNEL_ORDER
    }
    for (info_line, url_line), name in zip(slots, NEWS_CHANNEL_ORDER):
        lines[info_line], lines[url_line] = records[name]
    print("  [OK] Noticias: orden 24 Horas, Meganoticias, CHV Noticias, T13")
    return True


def request_headers(channel: str) -> dict[str, str]:
    headers = {"User-Agent": PLAYER_USER_AGENT, "Accept": "*/*"}
    if channel in {"NTV", "TVN3", "TVN"}:
        headers["Referer"] = "https://live.tvn.cl/"
        headers["Origin"] = "https://live.tvn.cl"
    elif channel == "Mega":
        headers["Referer"] = MEGA_LIVE_PAGE
        headers["Origin"] = "https://www.mega.cl"
    elif channel == "Meganoticias":
        headers["Referer"] = MEGANOTICIAS_LIVE_PAGE
        headers["Origin"] = "https://www.meganoticias.cl"
    elif channel in {"CHV Noticias", "CHV Deportes"}:
        headers["Referer"] = "https://www.chilevision.cl/senal-online"
        headers["Origin"] = "https://www.chilevision.cl"
    elif channel == "Power Hit Radio":
        headers["Referer"] = "https://play.tv3.lt/"
        headers["Origin"] = "https://play.tv3.lt"
    elif channel.startswith("MNB Sport"):
        headers.update(
            {
                "User-Agent": BROWSER_USER_AGENT,
                "Accept": "application/dash+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": "https://www.mnb.mn/",
                "Origin": "https://www.mnb.mn",
            }
        )
    return headers


def is_tvvoo_hls_candidate_url(url: str) -> bool:
    """Return whether ``url`` is a known, scoped TvVoo HLS candidate.

    TvVoo's resolver returns short-lived CDN URLs. Only those URLs may use the
    narrowly scoped expired-certificate fallback below; official pages, EPG,
    logos, GitHub and arbitrary direct sources always keep normal TLS checks.
    """
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    return (
        parsed.scheme.lower() == "https"
        and parsed.path.lower().startswith(TVVOO_HLS_PATH_PREFIX)
        and any(hostname.endswith(suffix) for suffix in TVVOO_HLS_HOST_SUFFIXES)
    )


def expired_certificate_context() -> ssl.SSLContext:
    """Create the deliberately insecure context used only for known fallbacks."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def fetch_bytes(
    url: str,
    headers: dict[str, str],
    *,
    timeout: int = 25,
    context: ssl.SSLContext | None = None,
    limit: int = 262_144,
    data: bytes | None = None,
    allow_scoped_expired_cert: bool = False,
) -> tuple[int, bytes, str]:
    request = urllib.request.Request(url, headers=headers, data=data)
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            return response.status, response.read(limit), response.geturl()
    except urllib.error.URLError as error:
        hostname = (urlparse(url).hostname or "").lower()
        reason = str(getattr(error, "reason", error)).lower()
        if (
            context is None
            and (
                hostname in EXPIRED_CERT_FALLBACK_HOSTS
                or (
                    allow_scoped_expired_cert
                    and is_tvvoo_hls_candidate_url(url)
                )
            )
            and "certificate has expired" in reason
        ):
            expired_cert_context = expired_certificate_context()
            with urllib.request.urlopen(
                request, timeout=timeout, context=expired_cert_context
            ) as response:
                return response.status, response.read(limit), response.geturl()
        raise


def _highfly_catalog_text(value: object, maximum_length: int = 180) -> str:
    """Normalize public Highfly catalogue text before matching channel names."""
    normalized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    normalized = re.sub(r"\s+", " ", normalized).replace('"', "").replace(",", " · ")
    normalized = normalized.strip()
    return normalized[:maximum_length].strip()


def _highfly_leaf_slug(value: object) -> str | None:
    match = HIGHFLY_LEAF_ID_PATTERN.fullmatch(str(value or "").strip())
    return match.group("slug").lower() if match else None


def _highfly_catalog_metas(payload: bytes | str | dict) -> list:
    """Decode a Highfly catalogue payload and return its metas list."""
    decoded: object | None = None
    if isinstance(payload, bytes):
        raw_payload = payload.decode("utf-8-sig")
    elif isinstance(payload, str):
        raw_payload = payload
    elif isinstance(payload, dict):
        decoded = payload
        raw_payload = ""
    else:
        raise ValueError("catalogo Highfly invalido")
    if raw_payload:
        if len(raw_payload.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("catalogo Highfly demasiado grande")
        try:
            decoded = json.loads(raw_payload)
        except json.JSONDecodeError as error:
            raise ValueError("catalogo Highfly no es JSON valido") from error
    if not isinstance(decoded, dict):
        raise ValueError("catalogo Highfly no contiene un objeto")
    metas = decoded.get("metas")
    if not isinstance(metas, list):
        raise ValueError("catalogo Highfly no contiene metas")
    return metas


_HIGHFLY_QUALITY_TAG_PATTERN = re.compile(
    r"\((?:SD|HD|FHD|UHD|4K|8K|HEVC|H\.?265|H\.?264|FULL\s*HD)\)",
    re.IGNORECASE,
)
_HIGHFLY_QUALITY_WORD_PATTERN = re.compile(
    r"\b(?:SD|HD|FHD|UHD|4K|8K|HEVC|H265|H264)\b",
    re.IGNORECASE,
)


def highfly_payload_premium_locked(payload: object) -> bool:
    """Highfly devuelve un marcador (sin HLS) cuando la hoja exige Premium."""
    streams = payload.get("streams") if isinstance(payload, dict) else None
    if not isinstance(streams, list):
        return False
    return any(
        isinstance(stream, dict)
        and "premium" in f"{stream.get('name', '')} {stream.get('title', '')}".casefold()
        for stream in streams[:32]
    )


def highfly_catalog_name_key(value: object) -> str:
    """Normalize a Highfly display name without its quality tag.

    The key only locates alternative leaves that describe the same channel.
    It is never published, never used as a channel identity and never replaces
    a ``catalogKey``.
    """
    normalized = _highfly_catalog_text(value, 180)
    normalized = _HIGHFLY_QUALITY_TAG_PATTERN.sub(" ", normalized)
    normalized = _HIGHFLY_QUALITY_WORD_PATTERN.sub(" ", normalized)
    return re.sub(r"[^a-z0-9]+", "", normalized.casefold())


def parse_highfly_live_variants(payload: bytes | str | dict) -> dict[str, list[str]]:
    """Map normalized channel names to every allow-listed leaf in the catalog.

    Highfly can publish the same channel as several leaves (for example 4K and
    FHD). Only leaf:* resources are kept and the provider order is preserved.
    """
    variants: dict[str, list[str]] = {}
    for meta in _highfly_catalog_metas(payload)[:512]:
        if not isinstance(meta, dict):
            continue
        slug = _highfly_leaf_slug(meta.get("id"))
        if not slug:
            continue
        key = highfly_catalog_name_key(meta.get("name"))
        if not key:
            continue
        bucket = variants.setdefault(key, [])
        if slug not in bucket:
            bucket.append(slug)
    return variants


def update_highfly_runtime_variants(
    payload: bytes | str | dict,
) -> dict[str, list[str]]:
    """Merge current Highfly quality variants without changing any identity."""
    variants = parse_highfly_live_variants(payload)
    for key, slugs in variants.items():
        current = HIGHFLY_RUNTIME_VARIANTS.setdefault(key, [])
        for slug in slugs:
            if slug not in current:
                current.append(slug)
    return variants


def highfly_candidate_slugs(channel: Channel) -> list[str]:
    """Return the ordered leaves to try for one channel.

    The configured leaf stays first: the user's choice is only replaced by
    another allow-listed leaf when the provider no longer serves a playable
    candidate. Variants share the canonical identity, so the ``catalogKey``,
    EPG and logo never change.
    """
    candidates: list[str] = []

    def add(slug: str | None) -> None:
        if slug and slug not in candidates:
            candidates.append(slug)

    add(highfly_slug_for(channel.tvg_id))
    for value in (channel.display_name, channel.name):
        key = highfly_catalog_name_key(value)
        if not key:
            continue
        for slug in HIGHFLY_RUNTIME_VARIANTS.get(key, []):
            add(slug)
    add(HIGHFLY_RESOLVER_CHANNELS.get(channel.tvg_id or ""))
    return candidates


def parse_highfly_live_resolver_map(payload: bytes | str | dict) -> dict[str, str]:
    """Map stable app IDs to the current public Highfly leaf slugs.

    The public sports catalog is the source of current leaf slugs. Only allow-listed leaf
    IDs are retained; event IDs and poster URLs are deliberately ignored. The
    map is runtime state and is not a resolver credential or a permanent
    channel identity.
    """
    metas = _highfly_catalog_metas(payload)

    resolver_map: dict[str, str] = {}
    for meta in metas[:512]:
        if not isinstance(meta, dict):
            continue
        slug = _highfly_leaf_slug(meta.get("id"))
        if not slug:
            continue
        raw_name = _highfly_catalog_text(meta.get("name"), 180)
        # El slug no identifica al canal: Highfly publica Sky Sports Darts en hojas
        # terminadas en "-f1" (now-sky-sports45545-f1). Clasificar solo por el
        # nombre evita publicar Darts como Sky Sports F1.
        searchable = raw_name.casefold()
        is_sky_f1 = bool(
            re.search(r"\bsky\s+sports?\b.*\bf1\b", searchable)
            or re.search(r"\bf1\b.*\bsky\s+sports?\b", searchable)
        )
        is_sky_tennis = bool(
            re.search(r"\bsky\s+sports?\b.*\btennis\b", searchable)
            or re.search(r"\btennis\b.*\bsky\s+sports?\b", searchable)
        )
        is_sky_premier_league = bool(
            re.search(
                r"\bsky\s+sports?\b.*\bpremier\s+league\b", searchable
            )
            or re.search(
                r"\bpremier\s+league\b.*\bsky\s+sports?\b", searchable
            )
        )
        stable_id: str | None = None
        is_uhd = bool(re.search(r"\((?:4k|uhd|8k)\)|\b(?:4k|uhd|8k)\b", searchable))
        is_sky_main_event = bool(re.search(r"\bsky\s+sports?\b.*\bmain\s+event\b", searchable))
        tnt_match = re.search(r"\btnt\s+sports?\s+([12])\b", searchable)
        if is_sky_f1 and is_uhd:
            # La hoja 4K es otro canal (Sky Sports F1 UHD, Premium): no reemplaza a la FHD.
            stable_id = "SkySportsF1UHD.uk"
        elif is_sky_main_event and is_uhd:
            stable_id = "SkySportsMainEventUHD.uk"
        elif is_uhd:
            stable_id = None
        elif is_sky_f1:
            stable_id = "SkySportsF1.uk"
        elif is_sky_tennis:
            stable_id = "SkySportsTennis.uk"
        elif is_sky_premier_league:
            stable_id = "SkySportsPremierLeague.uk"
        elif tnt_match:
            stable_id = f"TNTSports{tnt_match.group(1)}.uk"

        if stable_id and stable_id not in resolver_map:
            resolver_map[stable_id] = slug
    return resolver_map


def update_highfly_runtime_resolver_map(payload: bytes | str | dict) -> dict[str, str]:
    """Merge current Highfly slugs after a validated catalog fetch.

    The public catalog can omit a leaf while still serving the rest of the
    catalogue. Merging prevents that partial response from erasing a slug
    seeded from the checked-in M3U or updated earlier in the same run. When the
    catalogue publishes several leaves for one channel, the editorial choice
    already in RAM (selection or seed) is preserved while it remains published;
    a leaf that disappeared is replaced by the current catalogue default.
    """
    resolver_map = parse_highfly_live_resolver_map(payload)
    published = {
        slug
        for slugs in parse_highfly_live_variants(payload).values()
        for slug in slugs
    }
    effective: dict[str, str] = {}
    for key, slug in resolver_map.items():
        current = HIGHFLY_RUNTIME_RESOLVER_CHANNELS.get(key)
        if current and current != slug and current in published:
            effective[key] = current
            continue
        HIGHFLY_RUNTIME_RESOLVER_CHANNELS[key] = slug
        effective[key] = slug
    return effective


def seed_highfly_runtime_resolver_map(lines: list[str]) -> dict[str, str]:
    """Seed runtime slugs from checked-in metadata before the public lookup.

    This keeps the last published leaf available when the public Highfly
    catalogue temporarily omits it. Only known canonical Highfly IDs and
    syntactically valid leaf slugs are accepted; no URL query, token, cookie,
    or provider response is copied into runtime state.
    """
    seeded: dict[str, str] = {}
    for channel in parse_channels(lines):
        if channel.tvg_id not in HIGHFLY_RESOLVER_CHANNELS or channel.info_line < 0:
            continue
        info_line = lines[channel.info_line]
        if not re.search(r'\bx-resolver="highfly"', info_line):
            continue
        match = re.search(r'\bx-resolver-id="([^"]+)"', info_line)
        raw_slug = match.group(1) if match else ""
        slug = _highfly_leaf_slug(f"leaf:{raw_slug}")
        if slug:
            seeded[channel.tvg_id] = slug
            HIGHFLY_RUNTIME_RESOLVER_CHANNELS.setdefault(channel.tvg_id, slug)
    return seeded


def highfly_slug_for(tvg_id: str | None) -> str | None:
    if not tvg_id:
        return None
    return HIGHFLY_RUNTIME_RESOLVER_CHANNELS.get(tvg_id) or HIGHFLY_RESOLVER_CHANNELS.get(
        tvg_id
    )


def highfly_fallback_url(slug: str) -> str:
    """Build the token-free compatibility URL for one allow-listed leaf."""
    if not HIGHFLY_LEAF_ID_PATTERN.fullmatch(f"leaf:{slug}"):
        raise ValueError("slug Highfly invalido")
    return f"https://papacito.cfd/m3u/{slug}/live.m3u8"


def public_playlist_url(url: str) -> str:
    """Quita la firma ``ft`` de un enlace Highfly antes de escribirlo en una M3U pública.

    La firma va atada a la IP del runner y al código del addon: publicarla no le sirve a
    ninguna TV y deja el código expuesto. La app vuelve a resolver la hoja al reproducir.
    """
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() in HIGHFLY_STREAM_ALLOWED_HOSTS and parsed.query:
        return parsed._replace(query="", fragment="").geturl()
    return url


def is_highfly_leaf_url(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme.lower() == "https"
        and (parsed.hostname or "").lower() in HIGHFLY_STREAM_ALLOWED_HOSTS
        and parsed.path.lower().startswith("/m3u/")
        and parsed.path.lower().endswith(".m3u8")
        and not parsed.query
        and not parsed.fragment
    )


def sync_highfly_runtime_fallbacks(lines: list[str]) -> bool:
    """Pin current public leaf fallbacks after the runtime catalog refresh.

    A leaf is only a compatibility fallback. The app resolver remains the
    canonical playback path and obtains any authorization in memory. Updating
    the fallback and ``x-resolver-id`` together prevents a stale leaf from
    being mistaken for the current channel on the next app refresh.
    """
    changed = False
    for channel in parse_channels(lines):
        if resolver_engine_for(channel) != "highfly":
            continue
        slug = highfly_slug_for(channel.tvg_id)
        if not slug:
            continue
        expected_url = highfly_fallback_url(slug)
        if is_highfly_leaf_url(channel.url) and channel.url != expected_url:
            lines[channel.url_line] = expected_url
            changed = True
            print(
                f"  [OK] {channel.name}: fallback Highfly actualizado a {slug}"
            )
        if channel.info_line >= 0:
            expected_info = with_resolver_attributes(
                lines[channel.info_line], resolver_attributes_for(channel)
            )
            if expected_info != lines[channel.info_line]:
                lines[channel.info_line] = expected_info
                changed = True
                print(
                    f"  [OK] {channel.name}: x-resolver-id Highfly actualizado a {slug}"
                )
    return changed


def refresh_highfly_runtime_catalog() -> dict[str, str]:
    """Refresh Highfly leaf slugs in RAM without changing any playlist."""
    try:
        status, body, final_url = fetch_bytes(
            HIGHFLY_PUBLIC_CATALOG_URL,
            {
                "Accept": "application/json",
                "User-Agent": BROWSER_USER_AGENT,
            },
            timeout=25,
            limit=2 * 1024 * 1024,
        )
        final_host = (urlparse(final_url).hostname or "").lower()
        if status != 200 or final_host != "sports.highfly.to":
            raise ValueError("catalogo Highfly no respondio desde el host esperado")
        variants = update_highfly_runtime_variants(body)
        resolver_map = update_highfly_runtime_resolver_map(body)
        if variants:
            multi = {
                key: slugs for key, slugs in variants.items() if len(slugs) > 1
            }
            if multi:
                print(
                    "Señales Highfly con más de una hoja: "
                    + ", ".join(
                        f"{key}=" + "|".join(slugs)
                        for key, slugs in sorted(multi.items())
                    )
                )
        if resolver_map:
            print(
                "Slugs Highfly renovados en memoria: "
                + ", ".join(f"{key}={value}" for key, value in sorted(resolver_map.items()))
            )
        return resolver_map
    except Exception as error:
        print(
            "Catalogo Highfly no disponible; se conservan los slugs estaticos "
            f"({type(error).__name__})",
            file=sys.stderr,
        )
        return {}


def fetch_channel_bytes(
    url: str,
    headers: dict[str, str],
    *,
    timeout: int = 25,
    allow_scoped_expired_cert: bool = False,
) -> tuple[int, bytes, str]:
    status, body, final_url = fetch_bytes(
        url,
        headers,
        timeout=timeout,
        allow_scoped_expired_cert=allow_scoped_expired_cert,
    )
    return status, decode_highfly_playlist_body(body, final_url), final_url


def decode_highfly_playlist_body(body: bytes, final_url: str) -> bytes:
    """Decode Highfly's scoped numeric HLS playlist wrapper.

    The current papacito relay returns each playlist byte as one decimal line.
    This is a provider-specific transport wrapper, not a reason to disable TLS
    or to accept arbitrary decoded content. Decode only responses from the
    allow-listed Highfly stream host and only when the result is a valid HLS
    header; all other responses are returned byte-for-byte unchanged.
    """
    hostname = (urlparse(final_url).hostname or "").lower()
    if hostname not in HIGHFLY_STREAM_ALLOWED_HOSTS:
        return body
    if body.lstrip(b"\xef\xbb\xbf\r\n \t").startswith(b"#EXTM3U"):
        return body
    try:
        raw_lines = body.decode("ascii").splitlines()
        if not raw_lines or len(raw_lines) > 4096:
            return body
        values = [int(line.strip()) for line in raw_lines if line.strip()]
        if not values or any(value < 0 or value > 255 for value in values):
            return body
        decoded = bytes(values)
    except (UnicodeDecodeError, ValueError):
        return body
    return decoded if decoded.lstrip(b"\xef\xbb\xbf\r\n \t").startswith(b"#EXTM3U") else body


def hls_attribute(line: str, name: str) -> str | None:
    match = re.search(
        rf"(?:^|[:,]){re.escape(name)}=(?:\"([^\"]*)\"|([^,]*))", line
    )
    if not match:
        return None
    return match.group(1) if match.group(1) is not None else match.group(2).strip()


def xmltv_datetime(value: str) -> datetime:
    match = re.match(r"^(\d{14})\s*([+-]\d{4})?", value.strip())
    if not match:
        raise ValueError(f"fecha XMLTV invalida: {value}")
    offset = match.group(2) or "+0000"
    return datetime.strptime(match.group(1) + " " + offset, "%Y%m%d%H%M%S %z")


def ensure_playlist_epg_url(lines: list[str], url: str | None = None) -> bool:
    if not lines or not lines[0].startswith("#EXTM3U"):
        raise ValueError("la lista no tiene una cabecera #EXTM3U valida")
    header = re.sub(r'\s+(?:x-tvg-url|url-tvg)="[^"]*"', "", lines[0])
    expected = f'{header} x-tvg-url="{url or EPG_PUBLIC_URL}"'
    if lines[0] == expected:
        return False
    lines[0] = expected
    return True


def xmltv_format(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S +0000")


def xmltv_format_chile(value: datetime) -> str:
    """Format a timestamp in Santiago time for players that ignore offsets."""
    return value.astimezone(CHILE_TIMEZONE).strftime("%Y%m%d%H%M%S %z")


EPG_TITLE_ACRONYMS = frozenset(
    {
        "A3D",
        "ABC",
        "ADN",
        "AFL",
        "AFLW",
        "AMC",
        "ARN",
        "BBC",
        "CBS",
        "CGTN",
        "CHV",
        "CNN",
        "DNI",
        "DW",
        "EFL",
        "ESPN",
        "F1",
        "F1H2O",
        "F360",
        "F90",
        "FIH",
        "FIM",
        "FMI",
        "GP",
        "HD",
        "ITSF",
        "IVA",
        "M1000",
        "MTV",
        "NBC",
        "NHK",
        "NTV",
        "NCAAF",
        "ODI",
        "OMS",
        "ONU",
        "OPS",
        "OTAN",
        "OVNI",
        "P1",
        "PBS",
        "PIB",
        "PSG",
        "RTVE",
        "RUT",
        "SIDA",
        "TCM",
        "T13",
        "TVN",
        "UHD",
        "UCL",
        "UNESCO",
        "UNICEF",
        "WRC",
        "XITE",
        "ATP",
        "WTA",
        "NBA",
        "NFL",
        "MLB",
        "NHL",
        "UFC",
        "WWE",
        "MMA",
        "UEFA",
        "FIFA",
        "CONMEBOL",
        "ANFP",
        "TNT",
        "DAZN",
        "CSI",
        "NCIS",
        "FBI",
        "CIA",
        "HBO",
        "AXN",
        "NASA",
        "NASCAR",
        "PGA",
        "SWAT",
        "WNBA",
        "XXX",
        "TV",
        "TYC",
        "USA",
        "EE.UU.",
        "3D",
        "4K",
        "8K",
    }
)
# Siglas en títulos con mayúsculas y minúsculas (2026-10-28): «Csi: Miami» → «CSI: Miami».
# Solo palabras en minúscula o con inicial mayúscula (no toca «TyC»); «USA» queda fuera
# porque en español «usa» es un verbo.
EPG_TITLE_MIXED_ACRONYMS = EPG_TITLE_ACRONYMS - {"USA"}
EPG_TITLE_WORD = re.compile(r"\b[^\W\d_]\w*\b")


def _uppercase_known_acronyms(title: str) -> str:
    def fix(match: re.Match[str]) -> str:
        word = match.group(0)
        # «XXX» va siempre en mayúscula, también la forma estilizada «xXx».
        if word.upper() in EPG_TITLE_MIXED_ACRONYMS and (word.islower() or word[1:].islower() or word.upper() == "XXX"):
            return word.upper()
        return word

    return EPG_TITLE_WORD.sub(fix, title)


# Mayúscula tras «:» (2026-10-04): «Fútbol: la final» → «Fútbol: La final». Solo con un
# espacio después, para no tocar horas como «20:30».
EPG_TITLE_AFTER_COLON = re.compile(r"(:\s+)([^\W\d_])")


def _is_short_code(core: str) -> bool:
    """Sigla corta con números («A3D», «4K», «MTV2»): se deja entera en mayúsculas."""
    has_digit = any(character.isdigit() for character in core)
    has_letter = any(character.isalpha() for character in core)
    return has_digit and has_letter and len(core) <= 6


def _capitalize_after_colon(title: str) -> str:
    return EPG_TITLE_AFTER_COLON.sub(
        lambda match: match.group(1) + match.group(2).upper(), title
    )


# Números romanos frecuentes en sagas («Rocky II», «Rambo III»). En títulos ya en
# mayúsculas se conservan; en texto mixto no se fuerzan formas que también son palabras
# («Vi», «Mi», «Di», «Li»).
EPG_TITLE_ROMAN = frozenset({
    "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII", "XIII", "XIV", "XV",
    "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII", "XXIII", "XXIV", "XXV", "XXX",
    "XL", "LX", "LXX", "LXXX", "XC", "CC", "CD", "DC", "DCCC", "CM", "MM", "MMM",
})
EPG_TITLE_ROMAN_MIXED = EPG_TITLE_ROMAN - {"VI", "MI", "DI", "LI"}
# Abreviaturas con punto («A.C.», «P.P.», «EE.UU.») se tratan como una sola pieza y
# se conservan en mayúsculas; no confundir con «Mr.» o «etc.» (un solo grupo).
EPG_TITLE_DOTTED_ABBR = r"(?<![^\W\d_])(?:[^\W\d_]{1,2}\.){1,}[^\W\d_]{1,2}\.?(?![^\W\d_])"
EPG_TITLE_TOKEN = re.compile(rf"{EPG_TITLE_DOTTED_ABBR}|[^\W_]+(?:['’][^\W_]+)*")
# Códigos que conviene mantener solo cuando el título original viene entero en
# mayúsculas. No entran en EPG_TITLE_ACRONYMS para no convertir «us» o «am» en
# títulos con minúsculas («The Last of Us», «I am»).
EPG_TITLE_ALLCAPS_KEEP = frozenset({
    "AC", "AV", "BBL", "BBQ", "BF", "BFF", "BWV", "BYU", "CC", "CS", "CZE",
    "DC", "EE", "ESC", "FC", "GFC", "IWL", "LPF", "MTB", "NHRL", "NWLA", "NYE",
    "NZ", "PD", "PREM", "RB", "RCDE", "RFA", "ROX", "RUS", "SC", "SG", "TD", "UIM",
    "UK", "USC", "UU", "WC", "WDC", "YETI", "ZZ", "ITA", "EU",
})
# Marcas con grafía propia (minúscula inicial o mayúscula interna) que no se
# reescriben aunque el resto del título pase a «Xxx».
EPG_TITLE_BRANDS = {
    "IPHONE": "iPhone",
    "IPAD": "iPad",
    "IPOD": "iPod",
    "ITUNES": "iTunes",
    "IMAC": "iMac",
    "IMESSAGE": "iMessage",
    "ICLOUD": "iCloud",
    "IMOVIE": "iMovie",
    "IBOOKS": "iBooks",
    "IOS": "iOS",
    "ICONCERTS": "iConcerts",
    "ESPORTS": "eSports",
    "ESKOOTR": "eSkootr",
    "EBAY": "eBay",
}
EPG_TITLE_LOWERCASE_BRANDS = frozenset({"pH", "mRNA"})
# Palabras normales que a veces llegan en mayúsculas dentro de un título mixto
# («Fútbol 4K EN VIVO», «Miami America NOW»). Las siglas cortas y los códigos quedan fuera.
EPG_TITLE_CAPS_WORDS = frozenset({
    "A", "AL", "ALL", "AN", "AND", "ARE", "AS", "BE", "BEST", "BY", "CASA", "CITY", "CLUB",
    "CON", "CUP", "DE", "DEL", "DIA", "DÍA", "DIOS", "DOÑA", "DON", "E", "EL", "EN", "ERA",
    "ES", "ESA", "ESE", "ESO", "ESTA", "ESTE", "FUE", "FIN", "FOR", "FROM", "GOLD", "GRAN",
    "HAY", "HORA", "IN", "IS", "IT", "LA", "LAS", "LE", "LIFE", "LIVE", "LO", "LOS", "LOVE",
    "MAN", "MAS", "MÁS", "MI", "MUY", "NEW", "NO", "NOS", "NOW", "O", "OF", "ON", "ONLY",
    "OPEN", "OR", "PARA", "PERO", "POR", "QUE", "RED", "REY", "SAN", "SE", "SHOW", "SI", "SÍ",
    "SIN", "SON", "SU", "SUS", "TE", "THE", "TI", "TO", "TODA", "TODO", "TOP", "TU", "UN",
    "UNA", "UNAS", "UNOS", "VIVA", "VIVO", "VIDA", "WITH", "Y", "YA", "YO", "AÑO", "AÑOS",
    "AMOR", "VEZ", "SOLO",
    "SOLA", "WOMAN", "WOMEN", "BOY", "GIRL", "KID", "KIDS", "GAME", "FILM", "MOVIE", "WEEK",
    "DAY", "TIME", "TOUR", "RACE", "HOME", "BACK", "STORY", "STAR",
})


def _title_case_mixed_token(word: str) -> str:
    """Aplica «Xxx» a una palabra de un título que ya tiene minúsculas.

    Respeta siglas conocidas, códigos con números (sin partir «F1» ni «Moto2»), números
    romanos y marcas con mayúsculas internas («TyC», «iPhone», «MotoGP», «McCartney's»).
    """
    if "." in word:
        return word.upper()
    upper = word.upper()
    brand = EPG_TITLE_BRANDS.get(upper)
    if brand:
        return brand
    if any(character.isdigit() for character in word):
        if upper in EPG_TITLE_ACRONYMS or upper in EPG_TITLE_ROMAN:
            return upper
        if any(character.isupper() for character in word):
            return word
        # «ep22» → «Ep22», «t13» → «T13»; se conservan sufijos como «5min» o «3x3».
        match = re.fullmatch(r"([^\W\d_]+)(\d+)", word)
        if match:
            stem = match.group(1)
            return stem[:1].upper() + stem[1:].lower() + match.group(2)
        return word
    if upper in EPG_TITLE_MIXED_ACRONYMS and (
        word.islower() or word[1:].islower() or upper == "XXX"
    ):
        return upper
    if word.isupper():
        if (upper in EPG_TITLE_ACRONYMS or upper in EPG_CAPS_KEEP_ACRONYMS
                or upper in EPG_STYLED_CAPS_KEEP or upper in EPG_TITLE_ROMAN):
            return word
        if "'" in word or "’" in word:
            return _title_case_all_caps_word(word)
        if upper in EPG_TITLE_CAPS_WORDS:
            return word[:1].upper() + word[1:].lower()
        # Siglas cortas no listadas («SC», «PD», «BWV»); una palabra larga en mayúsculas
        # («ANYTIME») sí pasa a «Anytime».
        if len(word) <= 4:
            return word
        return word.capitalize()
    if (any(character.isupper() for character in word[1:])
            and any(character.islower() for character in word)):
        if (word[0].isupper() or word in EPG_TITLE_LOWERCASE_BRANDS
                or (len(word) > 1 and word[0] in "ie" and word[1].isupper())):
            return word
        # «puntasII» o «mcDonald's»: la palabra debe empezar en mayúscula; se
        # conserva la mayúscula interna en vez de destruirla.
        return word[:1].upper() + word[1:]
    if upper in EPG_TITLE_ROMAN_MIXED:
        return upper
    return word[:1].upper() + word[1:].lower()


def _title_case_mixed(title: str) -> str:
    return EPG_TITLE_TOKEN.sub(lambda match: _title_case_mixed_token(match.group(0)), title)


def _title_case_all_caps_word(word: str) -> str:
    """Pasa una palabra de un título todo en mayúsculas a «Xxx» (o sigla conocida)."""
    upper = word.upper()
    brand = EPG_TITLE_BRANDS.get(upper)
    if brand:
        return brand
    if any(character.isdigit() for character in word):
        if (upper in EPG_TITLE_ACRONYMS or upper in EPG_CAPS_KEEP_ACRONYMS
                or upper in EPG_TITLE_ROMAN or _is_short_code(word)):
            return upper
        return word.casefold().capitalize()
    if (upper in EPG_TITLE_ACRONYMS or upper in EPG_CAPS_KEEP_ACRONYMS
            or upper in EPG_STYLED_CAPS_KEEP or upper in EPG_TITLE_ROMAN
            or upper in EPG_TITLE_ALLCAPS_KEEP):
        return upper
    if "'" in word or "’" in word:
        parts = word.replace("’", "'").split("'")
        if len(parts) == 2 and parts[1].upper() in {"S", "T", "RE", "VE", "LL", "D", "M"}:
            return parts[0].capitalize() + "'" + parts[1].lower()
        return "'".join(part.capitalize() for part in parts)
    return word[:1].upper() + word[1:].lower()


def _title_case_all_caps(title: str) -> str:
    return EPG_TITLE_TOKEN.sub(
        lambda match: (
            match.group(0).upper() if "." in match.group(0)
            else _title_case_all_caps_word(match.group(0))
        ),
        title,
    )


# Prefijos que sobran en los títulos (2026-10-31, pedido del usuario: «que diga
# directamente» el partido). Deporte o liga antes de un partido, el deporte solo como
# prefijo y «Live» delante. Los subtítulos de películas y series («Maze Runner: La cura
# mortal») y los nombres de evento («UFC 333: …») no se tocan.
EPG_TITLE_SPORT = (
    r"(?:F[úu]tbol|Baloncesto|B[áa]squetbol|Tenis|Rugby|Hockey|V[óo]leibol|B[ée]isbol|Balonmano)"
)
EPG_TITLE_MATCH = re.compile(r"\S\s+(?:vs\.?|v\.?|@)\s+\S", re.IGNORECASE)
EPG_TITLE_LEAGUE_HEAD = re.compile(
    rf"^(?:{EPG_TITLE_SPORT}\b[^:|]{{0,45}}|[A-Z]{{2,5}}|Serie A)\s*:\s+(?P<rest>.+)$"
)
EPG_TITLE_SPORT_ONLY_HEAD = re.compile(rf"^{EPG_TITLE_SPORT}\s*:\s+(?P<rest>.+)$", re.IGNORECASE)
EPG_TITLE_LIVE_HEAD = re.compile(r"^Live(?::\s+|\s+(?=[^:]{1,30}:\s))")


def strip_epg_title_prefixes(title: str) -> str:
    """Quita los prefijos de categoría que no aportan al título."""
    title = EPG_TITLE_LIVE_HEAD.sub("", title, count=1)
    sport_only = EPG_TITLE_SPORT_ONLY_HEAD.match(title)
    if sport_only:
        title = sport_only.group("rest")
    league = EPG_TITLE_LEAGUE_HEAD.match(title)
    if league and EPG_TITLE_MATCH.search(league.group("rest")):
        title = league.group("rest")
    return re.sub(r"\s+:\s+", ": ", title).strip()


_SPORTSCENTER_WORD = re.compile(r"\bsportscenter\b", re.IGNORECASE)


def normalize_sportscenter_text(value: str) -> str:
    """Escribe «Sportscenter» siempre, nunca «SportsCenter» (pedido del usuario, 2027-01-01)."""
    return _SPORTSCENTER_WORD.sub("Sportscenter", value)


def normalize_epg_title(value: object) -> str:
    """Escribe los títulos en formato «Xxx Xxx Xxx» (pedido del usuario, 2026-12-30).

    Todas las palabras llevan inicial mayúscula, incluidos los conectores («De», «La», «Y»,
    «Vs.»). Se conservan las siglas en mayúscula total (``EPG_TITLE_ACRONYMS``, como CSI,
    ADN, FBI o A3D), los códigos y números, y las marcas con mayúsculas internas (TyC,
    iPhone, MotoGP, McCartney's). También convierte los títulos que ya venían en mayúsculas
    completas y es idempotente.
    """
    title = html.unescape(re.sub(r"\s+", " ", str(value or ""))).strip()
    title = normalize_sportscenter_text(title)
    title = strip_epg_title_prefixes(title)
    letters = [character for character in title if character.isalpha()]
    if not title or not letters:
        return title
    if not all(character.isupper() for character in letters):
        return _capitalize_after_colon(_title_case_mixed(_uppercase_known_acronyms(title)))
    # Un título hecho solo de siglas o códigos («F1», «CSI») queda como está; el
    # texto en mayúsculas de varias palabras se pasa a formato de título.
    return _capitalize_after_colon(_title_case_all_caps(title))


EPG_DESCRIPTION_METADATA_PATTERNS = (
    re.compile(r"^(?:programacion|parrilla)\s+(?:publica|oficial|diaria|semanal)\s+consultada\b"),
    re.compile(r"^parrilla publica de zapping chile\b"),
    re.compile(r"^programacion continua de .+;\s*(?:no publica|se conserva)\b"),
    re.compile(r"^rotacion continua de .+;\s*(?:no publica|se conserva)\b"),
    re.compile(r"^senal (?:deportiva|informativa|documental) continua;\s*tvvoo\b"),
    re.compile(r"^programa pagado\b|productos para la venta\b"),
)


def _fold_epg_description(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value)
    return "".join(character for character in folded if not unicodedata.combining(character))


# Canales cuya fuente escribe palabras sueltas en mayúsculas por estilo de marca
# («RICE in JAPAN», «GRAND SUMO Highlights», «NEWSHOUR: The World Now»). Pedido del usuario
# (2026-11-22, «mayúsculas en la epg, como NEWS»). Solo aquí: en otros canales esas palabras
# suelen ser siglas reales (PSG, UCL, LASK) y no se tocan.
EPG_STYLED_CAPS_CHANNELS = frozenset({"NHKWorldJapan.jp", "AlJazeera.qa"})
EPG_STYLED_CAPS_KEEP = frozenset({"NHK", "TV", "DJ", "MV", "NHKWORLD"})


def normalize_styled_caps(value: str) -> str:
    """«RICE in JAPAN» → «Rice in Japan»: palabras de 3+ letras en mayúsculas pasan a «Xxx».

    Respeta las siglas conocidas (``EPG_TITLE_ACRONYMS``), los códigos con números y las de
    ``EPG_STYLED_CAPS_KEEP``.
    """
    def fix(match: re.Match[str]) -> str:
        word = match.group(0)
        if (len(word) < 3 or not word.isupper() or word in EPG_TITLE_ACRONYMS
                or word in EPG_STYLED_CAPS_KEEP or _is_short_code(word)):
            return word
        return word[:1] + word[1:].lower()

    text = re.sub(r"[A-Za-zÀ-ÿ0-9]+", fix, value)
    return text[:1].upper() + text[1:] if text else text


EPG_CAPS_WORD = re.compile(r"[A-Za-zÀ-ÿ]+")


EPG_CAPS_MIN_PLAIN_USES = 3
EPG_CAPS_KEEP_ACRONYMS = frozenset({"NWSL", "MILF", "GILF", "DILF", "CONCACAF", "CONMEBOL", "LALIGA",
                                    "FIBA", "KNVB", "CMLL", "COVID", "BRICS", "CDMX", "LASK",
                                    "HYROX", "WHOOP"})


def epg_plain_vocabulary(root: ET.Element) -> set[str]:
    """Palabras que la propia guía escribe en forma normal («world», «World»).

    Una palabra que aparece así en algún título o descripción es una palabra, no una sigla:
    su versión en mayúsculas («WORLD») se puede corregir sin riesgo. Las siglas reales
    (KNVB, CMLL, LASK) nunca aparecen como «Knvb», así que se respetan.
    """
    uses: dict[str, int] = {}
    for programme in root.findall("programme"):
        for element_name in ("title", "sub-title", "desc"):
            text = programme.findtext(element_name) or ""
            for word in EPG_CAPS_WORD.findall(text):
                if len(word) >= 4 and (word.islower() or (word[0].isupper() and word[1:].islower())):
                    key = word.lower()
                    uses[key] = uses.get(key, 0) + 1
    # Varias apariciones: una sola puede ser una sigla escrita al pasar («Nwsl»).
    return {word for word, count in uses.items() if count >= EPG_CAPS_MIN_PLAIN_USES}


def normalize_caps_words(value: str, vocabulary: set[str]) -> str:
    """En un título con minúsculas, «RICE in JAPAN» → «Rice in Japan» si «rice»/«japan» son
    palabras normales de la guía. Respeta siglas conocidas y títulos enteros en mayúsculas
    (de esos se encarga ``normalize_epg_title``)."""
    if not any(character.islower() for character in value):
        return value

    def fix(match: re.Match[str]) -> str:
        word = match.group(0)
        if (len(word) < 4 or not word.isupper() or word in EPG_TITLE_ACRONYMS
                or word in EPG_STYLED_CAPS_KEEP or word in EPG_CAPS_KEEP_ACRONYMS
                or word.lower() not in vocabulary):
            return word
        return word[:1] + word[1:].lower()

    return EPG_CAPS_WORD.sub(fix, value)


def normalize_caps_in_epg_root(root: ET.Element) -> int:
    """Normaliza títulos, subtítulos y «SportsCenter» en el XML ya armado; cuántos cambió.

    Aplica el formato «Xxx Xxx Xxx» a todos los canales (``normalize_epg_title``) y corrige
    además las mayúsculas de estilo con el vocabulario de la propia guía. Pedido del usuario
    (2026-12-30): «Haz que la guía siempre se escriba así Xxx Xxx Xxx»; las siglas como CSI,
    ADN, FBI o A3D van en mayúsculas. Al llamarse también al unir fragmentos
    (``normalize_styled_caps_in_epg``), corrige la guía publicada sin reconstruir canales.
    También cambia «SportsCenter» por «Sportscenter» en las sinopsis (2027-01-01).
    """
    vocabulary = epg_plain_vocabulary(root)
    changed = 0
    for programme in root.findall("programme"):
        styled = programme.get("channel") in EPG_STYLED_CAPS_CHANNELS
        for element_name in ("title", "sub-title"):
            element = programme.find(element_name)
            if element is None or not element.text:
                continue
            fixed = normalize_epg_title(element.text)
            fixed = normalize_caps_words(fixed, vocabulary)
            if styled:
                fixed = normalize_styled_caps(fixed)
            if fixed != element.text:
                element.text = fixed
                changed += 1
        for description in programme.findall("desc"):
            if not description.text:
                continue
            fixed = normalize_sportscenter_text(description.text)
            if fixed != description.text:
                description.text = fixed
                changed += 1
    return changed


# Regla propia de canal (2026-12-02, pedido de Roberto): en ESPN 8 The Ocho el feed trae casi
# todo como «Great American Events» y el evento real va en el subtítulo. La TV solo muestra el
# título, así que ahí se muestra el evento. Fuera de estos canales no se toca nada.
EVENT_TITLE_CHANNEL_RULES: dict[str, frozenset[str]] = {
    "ESPN8TheOcho.us@Cloudfront": frozenset({"Great American Events"}),
}


def promote_event_subtitles(root: ET.Element) -> int:
    """Para los canales de ``EVENT_TITLE_CHANNEL_RULES``: si el título genérico tiene subtítulo,
    el subtítulo pasa a ser el título y se quita el subtítulo duplicado. Devuelve cuántos cambió."""
    changed = 0
    for programme in root.findall("programme"):
        generic_titles = EVENT_TITLE_CHANNEL_RULES.get(programme.get("channel") or "")
        if not generic_titles:
            continue
        title = programme.find("title")
        subtitle = programme.find("sub-title")
        if (title is None or subtitle is None or not subtitle.text
                or (title.text or "").strip() not in generic_titles):
            continue
        title.text = subtitle.text.strip()
        programme.remove(subtitle)
        changed += 1
    return changed


def normalize_styled_caps_in_epg(data: bytes) -> bytes:
    """Aplica ``normalize_caps_in_epg_root`` al unir fragmentos: los fragmentos guardados solo
    se reemplazan al quedarse sin futuro, así el cambio se ve de inmediato en epg.xml."""
    root = ET.fromstring(data)
    events = promote_event_subtitles(root)
    caps = normalize_caps_in_epg_root(root)
    titles = apply_original_movie_titles(root)
    if not caps and not events and not titles:
        return data
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def normalize_epg_description(value: object) -> str:
    """Return a safe, source-backed XMLTV synopsis or an empty string.

    Descriptions are optional XMLTV metadata. A schedule-only source must not
    be turned into a fake synopsis, so known provenance/continuity boilerplate
    is removed while real descriptions from official or XMLTV sources are
    preserved without destructive length limits.
    """
    text = html.unescape(str(value or ""))
    text = re.sub(
        r"<(?:script|style)\b[^>]*>.*?</(?:script|style)\s*>",
        " ",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    text = re.sub(r"<\s*br\s*/?\s*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"</(?:p|div|li|tr|td|h[1-6])\s*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" \t\r\n-–—")
    if not text:
        return ""
    text = normalize_sportscenter_text(text)
    folded = _fold_epg_description(text).casefold()
    if re.fullmatch(r"(?:https?://|www\.)\S+", folded):
        return ""
    if any(pattern.search(folded) for pattern in EPG_DESCRIPTION_METADATA_PATTERNS):
        return ""
    if re.match(r"^(?:publicidad|aviso publicitario|anuncio)\b", folded):
        return ""
    return text


def sanitize_xmltv_descriptions(root: ET.Element) -> dict[str, int]:
    """Clean programme descriptions while retaining the best text per lang.

    This is intentionally applied at the final XMLTV boundary, after source
    precedence and fallback selection. It therefore protects descriptions
    copied from EPGShare/Pluto/official XMLTV as well as descriptions created
    by the official JSON importers, without changing titles or time windows.
    """
    programme_count = 0
    channel_ids: set[str] = set()
    for programme in root.findall("programme"):
        descriptions = programme.findall("desc")
        best_by_language: dict[str, tuple[int, ET.Element, str]] = {}
        for description in descriptions:
            cleaned = normalize_epg_description(description.text)
            if not cleaned:
                programme.remove(description)
                continue
            language = description.get("lang", "")
            candidate = (len(cleaned), description, cleaned)
            previous = best_by_language.get(language)
            if previous is not None:
                if candidate[0] <= previous[0]:
                    programme.remove(description)
                    continue
                programme.remove(previous[1])
            description.text = cleaned
            best_by_language[language] = candidate
        if best_by_language:
            programme_count += 1
            channel_id = programme.get("channel", "")
            if channel_id:
                channel_ids.add(channel_id)
    return {
        "programmes": programme_count,
        "channels": len(channel_ids),
    }


def localize_xmltv_programme(programme: ET.Element) -> ET.Element:
    localized = copy.deepcopy(programme)
    for attribute in ("start", "stop"):
        value = localized.get(attribute)
        if value:
            localized.set(attribute, xmltv_format_chile(xmltv_datetime(value)))
    return localized


def epg_status_from_xml(
    data: bytes,
    expected_ids: set[str],
    *,
    now: datetime,
    minimum_future: timedelta,
    allow_empty_ids: set[str] | None = None,
    minimum_future_by_channel: dict[str, timedelta] | None = None,
) -> dict:
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc).replace(microsecond=0)
    root = ET.fromstring(data)
    if root.tag != "tv":
        raise ValueError("la guia publicada no contiene una raiz XMLTV <tv>")
    channel_elements = root.findall("channel")
    channel_ids = {channel.get("id", "") for channel in channel_elements}
    missing = sorted(expected_ids - channel_ids)
    if missing:
        raise ValueError("faltan canales en la EPG: " + ", ".join(missing))

    counts = {channel_id: 0 for channel_id in expected_ids}
    last_by_channel: dict[str, datetime] = {}
    intervals_by_channel: dict[str, list[tuple[datetime, datetime]]] = {}
    invalid_duration_channels: set[str] = set()
    first_start: datetime | None = None
    last_stop: datetime | None = None
    for programme in root.findall("programme"):
        channel_id = programme.get("channel", "")
        if channel_id not in expected_ids:
            continue
        start = xmltv_datetime(programme.get("start", ""))
        stop = xmltv_datetime(programme.get("stop", ""))
        if stop <= start:
            invalid_duration_channels.add(channel_id)
            continue
        counts[channel_id] += 1
        intervals_by_channel.setdefault(channel_id, []).append((start, stop))
        previous = last_by_channel.get(channel_id)
        last_by_channel[channel_id] = stop if previous is None or stop > previous else previous
        first_start = start if first_start is None or start < first_start else first_start
        last_stop = stop if last_stop is None or stop > last_stop else last_stop

    if invalid_duration_channels:
        raise ValueError(
            "programas con duracion nula o negativa en la EPG: "
            + ", ".join(sorted(invalid_duration_channels))
        )

    overlapping_channels = []
    for channel_id, intervals in intervals_by_channel.items():
        intervals.sort()
        previous_stop: datetime | None = None
        for start, stop in intervals:
            if previous_stop is not None and start < previous_stop:
                overlapping_channels.append(channel_id)
                break
            previous_stop = stop if previous_stop is None or stop > previous_stop else previous_stop
    validation_warnings: list[str] = []
    if overlapping_channels:
        validation_warnings.append(
            "programas superpuestos en: " + ", ".join(sorted(overlapping_channels))
        )

    allowed_empty = set(allow_empty_ids or ()) & expected_ids
    empty = sorted(
        channel_id
        for channel_id, count in counts.items()
        if count == 0 and channel_id not in allowed_empty
    )
    if empty:
        raise ValueError("canales sin programas en la EPG: " + ", ".join(empty))
    expiring = sorted(
        channel_id
        for channel_id in expected_ids
        if channel_id not in allowed_empty
        and last_by_channel.get(channel_id, now)
        < now + (minimum_future_by_channel or {}).get(channel_id, minimum_future)
    )
    if expiring:
        raise ValueError("programacion insuficiente para: " + ", ".join(expiring))
    if first_start is None or last_stop is None:
        raise ValueError("la EPG no contiene programas")

    generated_at_text = root.get("data-generated-at", "")
    generated_at = (
        datetime.fromisoformat(generated_at_text.replace("Z", "+00:00"))
        if generated_at_text
        else None
    )
    next_refresh_text = root.get("data-next-refresh-at", "")
    next_refresh: datetime | None = None
    if next_refresh_text:
        try:
            next_refresh = datetime.fromisoformat(
                next_refresh_text.replace("Z", "+00:00")
            )
            if next_refresh.tzinfo is None:
                next_refresh = next_refresh.replace(tzinfo=timezone.utc)
            next_refresh = next_refresh.astimezone(timezone.utc)
        except ValueError:
            next_refresh = None
    guide_types = {
        channel.get("id", ""): channel.get("data-guide", "real")
        for channel in channel_elements
        if channel.get("id", "") in expected_ids
    }
    guide_sources = {
        channel.get("id", ""): channel.get("data-guide-source", "")
        for channel in channel_elements
        if channel.get("id", "") in expected_ids
    }
    return {
        "ok": True,
        "channels": len(expected_ids),
        "programmes": sum(counts.values()),
        "first_start_utc": first_start.astimezone(timezone.utc).isoformat(),
        "last_stop_utc": last_stop.astimezone(timezone.utc).isoformat(),
        "generated_at": generated_at.isoformat() if generated_at else None,
        "next_refresh_at": next_refresh.isoformat() if next_refresh else None,
        "guide_types": guide_types,
        "guide_sources": guide_sources,
        "warnings": validation_warnings,
    }


def epg_generated_at(data: bytes) -> datetime | None:
    """Return the UTC generation instant recorded in an XMLTV document."""
    try:
        value = ET.fromstring(data).get("data-generated-at", "")
        if not value:
            return None
        generated_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ET.ParseError, ValueError):
        return None
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)
    return generated_at.astimezone(timezone.utc)


def epg_pending_details(
    data: bytes | ET.Element,
    pending_ids: Iterable[str],
    *,
    now: datetime,
    main_ids: set[str] | frozenset[str],
) -> dict[str, dict]:
    """Clasifica cada canal pendiente para el reporte.

    - ``sin-guia``: no tiene ningún programa.
    - ``guia-corta``: la guía termina antes del horizonte exigido.
    - ``hueco``: llega al horizonte, pero tiene tramos sin programa (por ejemplo, un canal
      fuera del aire de madrugada).
    """
    root = ET.fromstring(data) if isinstance(data, bytes) else data
    current = now.astimezone(timezone.utc).replace(microsecond=0)
    details: dict[str, dict] = {}
    for channel_id in sorted(set(pending_ids)):
        horizon = epg_required_coverage(channel_id, main_ids)
        stops = []
        for programme in root.findall("programme"):
            if programme.get("channel", "") != channel_id:
                continue
            try:
                stops.append(xmltv_datetime(programme.get("stop", "")))
            except ValueError:
                continue
        required_hours = round(horizon.total_seconds() / 3600, 1)
        if not stops:
            details[channel_id] = {"kind": "sin-guia", "futureHours": 0.0,
                                   "requiredHours": required_hours, "gaps": []}
            continue
        last_stop = max(stops)
        limit = current + horizon
        gaps = [
            [start.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
             stop.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")]
            for _channel, start, stop in epg_coverage_gaps(
                root, {channel_id}, now=current, minimum_future=horizon
            )
            # El tramo final (después del último programa) es «guía corta», no un hueco.
            if not (stop >= limit and start >= last_stop)
        ]
        details[channel_id] = {
            "kind": "guia-corta" if last_stop < limit else "hueco",
            "futureHours": round(max(0.0, (last_stop - current).total_seconds()) / 3600, 1),
            "requiredHours": required_hours,
            "gaps": gaps[:5],
        }
    return details


def epg_coverage_gaps(
    data: bytes | ET.Element,
    expected_ids: set[str],
    *,
    now: datetime,
    minimum_future: timedelta,
) -> list[tuple[str, datetime, datetime]]:
    """Return uncovered intervals between now and the required EPG horizon."""
    root = ET.fromstring(data) if isinstance(data, bytes) else data
    current = (
        now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    ).replace(microsecond=0)
    horizon = current + minimum_future
    intervals: dict[str, list[tuple[datetime, datetime]]] = {
        channel_id: [] for channel_id in expected_ids
    }
    for programme in root.findall("programme"):
        channel_id = programme.get("channel", "")
        if channel_id not in intervals:
            continue
        try:
            start = xmltv_datetime(programme.get("start", ""))
            stop = xmltv_datetime(programme.get("stop", ""))
        except ValueError:
            continue
        if stop > start:
            intervals[channel_id].append((start, stop))

    gaps: list[tuple[str, datetime, datetime]] = []
    for channel_id, channel_intervals in intervals.items():
        cursor = current
        for start, stop in sorted(channel_intervals):
            if stop <= current or start >= horizon:
                continue
            start = max(start, current)
            stop = min(stop, horizon)
            if start > cursor:
                gaps.append((channel_id, cursor, start))
            cursor = max(cursor, stop)
            if cursor >= horizon:
                break
        if cursor < horizon:
            gaps.append((channel_id, cursor, horizon))
    return gaps


def fill_epg_coverage_gaps(
    root: ET.Element,
    required_ids: set[str],
    *,
    now: datetime,
    minimum_future: timedelta,
    formatter: Callable[[datetime], str] = xmltv_format_chile,
    title_for_channel: Callable[[str], str] | None = None,
) -> dict[str, int]:
    """Fill uncovered time with clearly titled technical schedule blocks."""
    added_by_channel: dict[str, int] = {}
    for channel_id, gap_start, gap_stop in epg_coverage_gaps(
        root,
        required_ids,
        now=now,
        minimum_future=minimum_future,
    ):
        cursor = gap_start
        while cursor < gap_stop:
            stop = min(cursor + timedelta(hours=6), gap_stop)
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": formatter(cursor),
                    "stop": formatter(stop),
                    "channel": channel_id,
                },
            )
            title = title_for_channel(channel_id) if title_for_channel else "Live"
            ET.SubElement(programme, "title", {"lang": "es"}).text = title
            added_by_channel[channel_id] = added_by_channel.get(channel_id, 0) + 1
            cursor = stop
    return added_by_channel


def replace_rewind_live_schedule(
    root: ET.Element,
    *,
    now: datetime,
    minimum_future: timedelta = EPG_MAIN_CONTINUITY_BUFFER,
    formatter: Callable[[datetime], str] = xmltv_format_chile,
) -> tuple[int, bool]:
    """Replace Rwnd's placeholder with continuous Live blocks on whole hours.

    The schedule is not programme data: every entry remains the explicitly
    requested ``Live`` marker. Start/end boundaries are rounded to the local
    clock hour and blocks are at most six hours long, independent of the exact
    minute/second when a runner happens to execute.
    """
    current = now.astimezone(timezone.utc) if now.tzinfo else now.replace(
        tzinfo=timezone.utc
    )
    start = current.replace(minute=0, second=0, microsecond=0)
    horizon = current + minimum_future
    stop_limit = horizon.replace(minute=0, second=0, microsecond=0)
    if stop_limit < horizon:
        stop_limit += timedelta(hours=1)

    expected: list[tuple[datetime, datetime]] = []
    cursor = start
    while cursor < stop_limit:
        stop = min(cursor + timedelta(hours=6), stop_limit)
        expected.append((cursor, stop))
        cursor = stop

    existing = [
        programme
        for programme in root.findall("programme")
        if programme.get("channel") == EPG_MAIN_LIVE_CHANNEL_ID
    ]
    existing_by_time: list[tuple[datetime, datetime, bool]] = []
    for programme in existing:
        try:
            item_start = xmltv_datetime(programme.get("start", ""))
            item_stop = xmltv_datetime(programme.get("stop", ""))
        except ValueError:
            existing_by_time.append((start, stop_limit, False))
            continue
        canonical_metadata = (
            programme.attrib
            == {
                "start": formatter(item_start),
                "stop": formatter(item_stop),
                "channel": EPG_MAIN_LIVE_CHANNEL_ID,
            }
            and len(programme) == 1
            and programme[0].tag == "title"
            and programme[0].attrib == {"lang": "es"}
            and programme[0].text == "Live"
        )
        existing_by_time.append((item_start, item_stop, canonical_metadata))

    canonical_existing = sorted(existing_by_time, key=lambda item: item[0])
    if len(canonical_existing) == len(expected) and all(
        item_start == expected_start
        and item_stop == expected_stop
        and canonical_metadata
        for (item_start, item_stop, canonical_metadata), (expected_start, expected_stop)
        in zip(canonical_existing, expected)
    ):
        return len(expected), False

    for programme in existing:
        root.remove(programme)
    for item_start, item_stop in expected:
        programme = ET.SubElement(
            root,
            "programme",
            {
                "start": formatter(item_start),
                "stop": formatter(item_stop),
                "channel": EPG_MAIN_LIVE_CHANNEL_ID,
            },
        )
        ET.SubElement(programme, "title", {"lang": "es"}).text = "Live"
    return len(expected), True


def main_epg_fallback_title(channel_id: str) -> str:
    """Use the one explicitly requested continuous-stream exception in List 1."""
    return "Live" if channel_id == EPG_MAIN_LIVE_CHANNEL_ID else EPG_MAIN_FALLBACK_TITLE


def strip_france24_english_marker(programme: ET.Element) -> bool:
    """Remove the source language marker from France 24 English's visible EPG fields."""
    changed = False
    for element in programme.iter():
        if element.tag not in {"title", "sub-title", "desc", "category"} or not element.text:
            continue
        cleaned = FRANCE24_ENGLISH_MARKER.sub(" ", element.text)
        cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned != element.text:
            element.text = cleaned
            changed = True
    return changed


def normalize_main_epg_schedule(
    root: ET.Element,
    required_ids: set[str],
    *,
    now: datetime,
) -> tuple[set[str], bool]:
    """Normalize List 1 titles, keeping every real programme the sources sent.

    The 12 h (+6 h) buffer is a minimum coverage check, not a ceiling: a
    source that publishes the whole week is integrated in full.
    """
    placeholder_channels: set[str] = set()
    changed = False
    current = (
        now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    ).replace(microsecond=0)
    for programme in root.findall("programme"):
        channel_id = programme.get("channel", "")
        if channel_id == FRANCE24_ENGLISH_EPG_CHANNEL_ID:
            changed |= strip_france24_english_marker(programme)
        if channel_id not in required_ids:
            continue
        try:
            start = xmltv_datetime(programme.get("start", ""))
            stop = xmltv_datetime(programme.get("stop", ""))
        except ValueError:
            start = stop = None
        if start is not None and stop is not None:
            if stop <= start:
                root.remove(programme)
                changed = True
                continue
        titles = programme.findall("title")
        if channel_id == EPG_MAIN_LIVE_CHANNEL_ID:
            # Rwnd no tiene parrilla: tampoco conservar sinopsis, subtítulos,
            # categorías u otros metadatos de una guía publicada anteriormente.
            for child in list(programme):
                if child.tag != "title":
                    programme.remove(child)
                    changed = True
            if not titles:
                ET.SubElement(programme, "title", {"lang": "es"}).text = "Live"
                changed = True
            else:
                for title in titles:
                    if title.text != "Live":
                        title.text = "Live"
                        changed = True
            continue

        if not titles:
            ET.SubElement(programme, "title", {"lang": "es"}).text = (
                EPG_MAIN_FALLBACK_TITLE
            )
            placeholder_channels.add(channel_id)
            changed = True
            continue

        has_real_title = any(
            (title.text or "").strip()
            and (title.text or "").strip().casefold() != "live"
            for title in titles
        )
        for title in titles:
            value = (title.text or "").strip()
            if not value or value.casefold() == "live":
                if title.text != EPG_MAIN_FALLBACK_TITLE:
                    title.text = EPG_MAIN_FALLBACK_TITLE
                    changed = True
                placeholder_channels.add(channel_id)
            elif value.casefold() == EPG_MAIN_FALLBACK_TITLE.casefold():
                placeholder_channels.add(channel_id)
        if not has_real_title:
            placeholder_channels.add(channel_id)

    for channel in root.findall("channel"):
        channel_id = channel.get("id", "")
        if channel_id not in required_ids:
            continue
        if channel_id == EPG_MAIN_LIVE_CHANNEL_ID:
            if channel.get("data-guide") != "Live":
                channel.set("data-guide", "Live")
                changed = True
            if channel.get("data-guide-source") != "rewind-continuous":
                channel.set("data-guide-source", "rewind-continuous")
                changed = True
            continue
        if channel_id not in placeholder_channels:
            continue

        guide = channel.get("data-guide", "")
        if "continuidad tecnica" in guide.casefold():
            guide = re.sub(
                "continuidad tecnica",
                EPG_MAIN_FALLBACK_TITLE,
                guide,
                flags=re.IGNORECASE,
            )
        elif EPG_MAIN_FALLBACK_TITLE.casefold() not in guide.casefold():
            guide = (
                f"{guide} + {EPG_MAIN_FALLBACK_TITLE}"
                if guide
                else EPG_MAIN_FALLBACK_TITLE
            )
        if channel.get("data-guide") != guide:
            channel.set("data-guide", guide)
            changed = True
        if not channel.get("data-guide-source"):
            channel.set("data-guide-source", "continuidad-tecnica")
            changed = True

    if EPG_MAIN_LIVE_CHANNEL_ID in required_ids:
        _count, rewind_changed = replace_rewind_live_schedule(
            root,
            now=now,
            minimum_future=EPG_MAIN_CONTINUITY_BUFFER,
        )
        changed |= rewind_changed

    return placeholder_channels, changed


def extend_main_epg_coverage(
    data: bytes,
    required_ids: set[str],
    *,
    now: datetime,
) -> tuple[bytes, dict[str, int]]:
    """Keep List 1 covered for 12h after the next six-hour refresh window."""
    root = ET.fromstring(data)
    rewind_ids = required_ids & {EPG_MAIN_LIVE_CHANNEL_ID}
    added: dict[str, int] = {}
    for channel_id in rewind_ids:
        count, _changed = replace_rewind_live_schedule(
            root,
            now=now,
            minimum_future=EPG_MAIN_CONTINUITY_BUFFER,
        )
        added[channel_id] = count
    added.update(fill_epg_coverage_gaps(
        root,
        required_ids - rewind_ids,
        now=now,
        minimum_future=EPG_MAIN_CONTINUITY_BUFFER,
        title_for_channel=main_epg_fallback_title,
    ))
    normalize_main_epg_schedule(root, required_ids, now=now)
    root.set("data-continuity-policy", "technical-fill-unlisted-gaps")
    root.set(
        "data-main-continuity-hours",
        str(int(EPG_MAIN_CONTINUITY_BUFFER.total_seconds() // 3600)),
    )
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n", added


def ensure_main_epg_refresh_buffer(
    data: bytes,
    required_ids: set[str],
    *,
    now: datetime,
) -> tuple[bytes, dict[str, int]]:
    """Extend an existing List 1 guide through the next refresh window."""
    gaps = epg_coverage_gaps(
        data,
        required_ids,
        now=now,
        minimum_future=EPG_MAIN_CONTINUITY_BUFFER,
    )
    if not gaps and EPG_MAIN_LIVE_CHANNEL_ID not in required_ids:
        return data, {}

    extended, added = extend_main_epg_coverage(data, required_ids, now=now)
    remaining = epg_coverage_gaps(
        extended,
        required_ids,
        now=now,
        minimum_future=EPG_MAIN_CONTINUITY_BUFFER,
    )
    if remaining:
        examples = ", ".join(channel_id for channel_id, _start, _stop in remaining[:8])
        raise ValueError(
            "no se pudo extender la EPG de Lista 1 hasta el proximo refresco: "
            + examples
        )
    return extended, added


def validate_main_playlist_epg(
    channels: list[Channel],
    *,
    required_channels: list[Channel] | None = None,
    data: bytes | None = None,
    now: datetime | None = None,
) -> dict:
    """Validate the hard EPG gate for the principal public playlist.

    The independent EPG job still builds coverage for the complete catalogue.
    This narrower audit is intentionally run by the channel job as a safety
    gate before replacing ``m3u.m3u``. When ``required_channels`` is supplied,
    it represents every member of the manually curated principal list,
    regardless of health. Technical continuity
    blocks count as coverage so a transient source outage cannot erase a
    channel's XMLTV ID; their explicit ``data-guide`` marker remains visible
    to the app/report and they are never presented as an official programme
    source.
    """
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    principal_channels = (
        list(required_channels)
        if required_channels is not None
        else [
            channel for channel in channels if playlist_key_for(channel) == "main"
        ]
    )
    missing_id_channels = [channel.name for channel in principal_channels if not channel.tvg_id]
    principal_ids = [channel.tvg_id for channel in principal_channels if channel.tvg_id]
    duplicate_ids = sorted(
        tvg_id
        for tvg_id in set(principal_ids)
        if principal_ids.count(tvg_id) > 1
    )
    expected_ids = set(principal_ids)
    base = {
        "scope": DEFAULT_PLAYLIST.name,
        "required_channels": len(principal_channels),
        "required_ids": sorted(expected_ids),
        "minimum_future_hours": int(EPG_MAIN_MINIMUM_FUTURE.total_seconds() // 3600),
    }
    if missing_id_channels:
        return {
            **base,
            "ok": False,
            "error": "canales principales sin tvg-id: " + ", ".join(missing_id_channels),
            "channels": 0,
            "programmes": 0,
            "technical_guides": [],
        }
    if duplicate_ids:
        return {
            **base,
            "ok": False,
            "error": "tvg-id duplicados en la lista principal: " + ", ".join(duplicate_ids),
            "channels": 0,
            "programmes": 0,
            "technical_guides": [],
        }
    if not expected_ids:
        return {
            **base,
            "ok": False,
            "error": "la lista principal no contiene canales con tvg-id",
            "channels": 0,
            "programmes": 0,
            "technical_guides": [],
        }
    if data is None:
        try:
            data = EPG_PATH.read_bytes()
        except OSError as error:
            return {
                **base,
                "ok": False,
                "error": f"no se pudo leer {EPG_PATH.name}: {error}",
                "channels": 0,
                "programmes": 0,
                "technical_guides": [],
            }
    try:
        status = epg_status_from_xml(
            data,
            expected_ids,
            now=current,
            minimum_future=EPG_MAIN_MINIMUM_FUTURE,
            allow_empty_ids=set(),
        )
    except (ET.ParseError, ValueError) as error:
        detail = str(error)
        if detail.startswith("programacion insuficiente"):
            detail += " (horizonte exigido: 12 horas)"
        return {
            **base,
            "ok": False,
            "error": detail,
            "channels": 0,
            "programmes": 0,
            "technical_guides": [],
        }
    horizon = current + EPG_MAIN_MINIMUM_FUTURE
    root = ET.fromstring(data)
    invalid_titles: set[str] = set()
    unrounded_rewind_times: set[str] = set()
    for programme in root.findall("programme"):
        channel_id = programme.get("channel", "")
        if channel_id not in expected_ids:
            continue
        try:
            start = xmltv_datetime(programme.get("start", ""))
            stop = xmltv_datetime(programme.get("stop", ""))
        except ValueError:
            continue
        if channel_id == EPG_MAIN_LIVE_CHANNEL_ID and any(
            value != 0
            for value in (
                start.minute,
                start.second,
                start.microsecond,
                stop.minute,
                stop.second,
                stop.microsecond,
            )
        ):
            unrounded_rewind_times.add(channel_id)
        if stop <= current or start >= horizon:
            continue
        titles = [
            (title.text or "").strip()
            for title in programme.findall("title")
        ]
        if channel_id == EPG_MAIN_LIVE_CHANNEL_ID:
            if not titles or any(title.casefold() != "live" for title in titles):
                invalid_titles.add(channel_id)
        elif not titles or any(
            not title or title.casefold() == "live" for title in titles
        ):
            invalid_titles.add(channel_id)
    if unrounded_rewind_times:
        return {
            **base,
            "ok": False,
            "error": (
                "los bloques Live de RWND deben comenzar y terminar a la hora "
                "en punto: "
                + ", ".join(sorted(unrounded_rewind_times))
            ),
            "channels": status.get("channels", 0),
            "programmes": status.get("programmes", 0),
            "technical_guides": [],
        }
    if invalid_titles:
        return {
            **base,
            "ok": False,
            "error": (
                "títulos vacíos o Live no permitido en Lista 1 durante las "
                "próximas 12 horas: "
                + ", ".join(sorted(invalid_titles))
            ),
            "channels": status.get("channels", 0),
            "programmes": status.get("programmes", 0),
            "technical_guides": [],
        }
    gaps = epg_coverage_gaps(
        data,
        expected_ids,
        now=current,
        minimum_future=EPG_MAIN_MINIMUM_FUTURE,
    )
    if gaps:
        examples = "; ".join(
            f"{channel_id} ({start.isoformat()}–{stop.isoformat()})"
            for channel_id, start, stop in gaps[:8]
        )
        return {
            **base,
            "ok": False,
            "error": "huecos de programación en las próximas 12 horas: " + examples,
            "channels": status.get("channels", 0),
            "programmes": status.get("programmes", 0),
            "technical_guides": [],
            "coverage_gaps": len(gaps),
        }
    technical_guides = sorted(
        channel_id
        for channel_id, guide_type in (status.get("guide_types") or {}).items()
        if "continuidad tecnica" in str(guide_type).lower()
    )
    status.update(base)
    status["technical_guides"] = technical_guides
    status["coverage_gaps"] = 0
    status["coverage_percent"] = 100 if status.get("ok") else 0
    return status


def add_continuous_programmes(
    root: ET.Element,
    channel_id: str,
    channel_name: str,
    *,
    now: datetime,
    start_at: datetime | None = None,
    technical: bool = False,
    fallback_title: str | None = None,
    stop_at: datetime | None = None,
    formatter: Callable[[datetime], str] = xmltv_format_chile,
) -> int:
    current_utc = now.astimezone(timezone.utc).replace(microsecond=0)
    day_aligned_technical = (
        technical and start_at is None and fallback_title is None
    )
    if day_aligned_technical:
        start = now.astimezone(CHILE_TIMEZONE).replace(
            hour=0, minute=0, second=0, microsecond=0
        ) - timedelta(days=1)
    elif fallback_title is not None and start_at is None:
        start = current_utc
    else:
        start = start_at or (
            current_utc.replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            - timedelta(days=1)
        )
    stop_limit = (
        stop_at.astimezone(timezone.utc).replace(microsecond=0)
        if stop_at is not None
        else current_utc + timedelta(days=5)
    )
    count = 0
    while start < stop_limit:
        proposed_stop = (
            start + timedelta(days=1) - timedelta(minutes=1)
            if day_aligned_technical
            else start + timedelta(hours=6)
        )
        stop = min(proposed_stop, stop_limit)
        programme = ET.SubElement(
            root,
            "programme",
            {
                "start": formatter(start),
                "stop": formatter(stop),
                "channel": channel_id,
            },
        )
        if technical:
            title = fallback_title or "Live"
            description = ""
        else:
            title, description = CONTINUOUS_PROGRAMME_DETAILS.get(
                channel_name,
                (f"{channel_name} en vivo", "Programacion continua de la senal en vivo."),
            )
        ET.SubElement(programme, "title", {"lang": "es"}).text = title
        if description:
            ET.SubElement(programme, "desc", {"lang": "es"}).text = description
        count += 1
        start = start + timedelta(days=1) if day_aligned_technical else stop
    return count


@dataclass(frozen=True)
class OfficialEpgSource:
    """Una fuente EPG oficial: cómo se descarga y a qué canales sustituye.

    ``fetch`` es el nombre de la función (se resuelve al usarla, para que los
    tests puedan reemplazarla). ``targets`` mapea canal del catálogo -> id del
    canal dentro de la fuente. Con ``replaces=None`` la fuente desplaza a toda
    otra fuente del canal; con una tupla, solo a esas claves (fuente, id).
    """

    name: str
    fetch: str
    targets: dict[str, str]
    replaces: tuple[tuple[str, str], ...] | None = None


MOVISTAR_SPAIN_FEEDS = {
    "DAZNF1.es@TvVoo": "MVF1",
    "IPTVOrg.Eurosport1.fr-Spain": "ESP",
    "Eurosport2.es@TvVoo": "ESP2",
}

# Orden = prioridad al construir la guía (una fuente posterior gana si dos
# cubren el mismo canal). Un fallo de una fuente oficial nunca bloquea la
# guía: ese canal cae a la siguiente fuente (Zapping, EPGShare, TecnoCentro).
OFFICIAL_EPG_SOURCES: tuple[OfficialEpgSource, ...] = (
    OfficialEpgSource(
        "movistar-plus-es", "fetch_movistar_spain_epg",
        MOVISTAR_SPAIN_FEEDS,
        replaces=(),
    ),
    OfficialEpgSource(
        "tnt-sports-premium-oficial", "fetch_tnt_sports_premium_epg",
        {"PublicDirect.475329883c23116340a88ef6": "CDFH_CL"},
    ),
    OfficialEpgSource(CANAL13_MAIN_EPG_SOURCE, "fetch_canal13_main_official_epg", {"0107": "0107"}),
    OfficialEpgSource(MEGA_OFFICIAL_EPG_SOURCE, "fetch_mega_official_epg", {"0105": "0105"}),
    OfficialEpgSource(TVN_OFFICIAL_EPG_SOURCE, "fetch_tvn_official_epg", {"0104": "0104"}),
    OfficialEpgSource(CHV_OFFICIAL_EPG_SOURCE, "fetch_chv_official_epg", {"0106": "0106"}),
    OfficialEpgSource(
        DW_ENGLISH_OFFICIAL_EPG_SOURCE, "fetch_dw_english_official_epg",
        {"DWEnglish.de": "DWEnglish.de"},
    ),
    OfficialEpgSource(DW_SPANISH_OFFICIAL_EPG_SOURCE, "fetch_dw_spanish_official_epg", {"DW.de": "DW.de"}),
    OfficialEpgSource(
        NHK_OFFICIAL_EPG_SOURCE, "fetch_nhk_official_epg",
        {"NHKWorldJapan.jp": "NHKWorldJapan.jp"},
        replaces=(("cl", "Canal.NHK.World.cl"),),
    ),
    OfficialEpgSource(
        RT_SPANISH_OFFICIAL_EPG_SOURCE, "fetch_rt_spanish_epg",
        {RT_SPANISH_CHANNEL_ID: RT_SPANISH_CHANNEL_ID},
    ),
    OfficialEpgSource(
        LA_RED_OFFICIAL_EPG_SOURCE, "fetch_la_red_official_epg", {"0102": "0102"},
        replaces=(("cl", "Canal.La.Red.(Chile).cl"), (ZAPPING_EPG_SOURCE, "0102")),
    ),
    OfficialEpgSource(
        CANAL13_13C_OFFICIAL_EPG_SOURCE, "fetch_13c_official_epg", {"13C.cl@SD": "13C.cl@SD"},
        replaces=((ZAPPING_EPG_SOURCE, "13C.cl@SD"),),
    ),
    OfficialEpgSource(
        CANAL13_13GO_EPG_SOURCE, "fetch_13go_epg",
        {"13Cultura.cl@DPS": "13cultura", "13Kids.cl": "13kids"},
    ),
    OfficialEpgSource(SKY_OFFICIAL_EPG_SOURCE, "fetch_sky_official_epg", dict(SKY_OFFICIAL_EPG_CHANNELS)),
    OfficialEpgSource(
        AUTENTIC_HISTORY_EPG_SOURCE, "fetch_autentic_history_epg",
        {"AutenticHistory.de": AUTENTIC_HISTORY_CHANNEL_ID},
    ),
)


def run_epg_source(label: str, fetch: Callable, *args):
    """Ejecuta una fuente aislada: una excepción inesperada queda como error
    de esa fuente y no detiene la actualización de las demás."""
    try:
        return fetch(*args), None
    except Exception as error:  # noqa: BLE001 - aislar cada fuente
        detail = f"{type(error).__name__}: {error}"
        print(f"AVISO EPG {label}: fallo inesperado ({detail})", file=sys.stderr)
        return None, detail


def fetch_official_epg_sources(
    channels: list[Channel], now: datetime
) -> tuple[dict[str, bytes], dict[str, str]]:
    documents: dict[str, bytes] = {}
    errors: dict[str, str] = {}
    for source in OFFICIAL_EPG_SOURCES:
        result, crash = run_epg_source(source.name, globals()[source.fetch], channels, now)
        data, error = result if result is not None else (None, crash)
        if data:
            documents[source.name] = data
        if error:
            errors[source.name] = error
    return documents, errors


EPGSHARE_PART = "epgshare"
RED_BULL_PART = "red-bull"
TECNOCENTRO_PART = "tecnocentro"
UKRAINIAN_PART = "ukrainian-official"
EPG_PART_SCHEMA = 1
EPG_PART_ATTEMPTS = 3
EPG_PART_RETRY_DELAY_SECONDS = 30


@dataclass
class EpgPart:
    """Resultado de descargar una parte de la EPG (una fuente o grupo de feeds)."""

    documents: dict[str, bytes] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    red_bull_schedules: dict[str, list[dict]] = field(default_factory=dict)
    red_bull_source_names: list[str] = field(default_factory=list)


def epg_part_names() -> list[str]:
    """Partes que el runner descarga por separado, en orden de construcción."""
    return [
        EPGSHARE_PART,
        FAST_EPG_PART,
        *(source.name for source in OFFICIAL_EPG_SOURCES),
        RED_BULL_PART,
        ZAPPING_EPG_SOURCE,
        TECNOCENTRO_PART,
        UKRAINIAN_PART,
        CLARO_SYNOPSIS_PART,
        CLARO_GUIDE_PART,
        GATOTV_PART,
        MITV_PART,
    ]


def missing_epg_part(name: str) -> EpgPart:
    """Parte que no llegó (su job falló): se registra como error de esa fuente."""
    detail = "parte no disponible en esta corrida"
    if name == RED_BULL_PART:
        return EpgPart(errors={"red_bull:todas": detail})
    if name in {ZAPPING_EPG_SOURCE, TECNOCENTRO_PART, UKRAINIAN_PART, CLARO_SYNOPSIS_PART,
                CLARO_GUIDE_PART, GATOTV_PART, MITV_PART}:
        return EpgPart(errors={f"{name}:todas": detail})
    return EpgPart(errors={name: detail})


_XMLTV_STOP = re.compile(rb'stop="(\d{14}) ?([+-]\d{4})?"')


def xmltv_latest_stop(document: bytes) -> datetime | None:
    """Fin del último programa de un XMLTV (None si no trae ninguno)."""
    latest: datetime | None = None
    for match in _XMLTV_STOP.finditer(document):
        try:
            value = datetime.strptime(
                match.group(1).decode() + (match.group(2) or b"+0000").decode(), "%Y%m%d%H%M%S%z")
        except ValueError:
            continue
        if latest is None or value > latest:
            latest = value
    return latest


def stale_feed_error(document: bytes, now: datetime) -> str | None:
    """Error si un feed llegó pero no trae nada futuro (2026-11-29: es2 respondía bien
    y su último programa era del 2026-11-06; nadie lo notó y Al Jazeera quedó sin guía)."""
    latest = xmltv_latest_stop(document)
    if latest is None:
        return "sin programas"
    if latest <= now:
        # ASCII: el texto pasa por artefactos y JSON de Actions (las tildes llegaban rotas).
        return f"sin programas futuros (ultimo fin {latest.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC)"
    return None


def fetch_epgshare_part(channels: list[Channel], expected_ids: set[str]) -> EpgPart:
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "application/gzip,application/octet-stream,*/*",
    }
    part = EpgPart()
    required = set(epgshare_source_names_for(channels))
    if any(target_id in expected_ids for target_id in PLUTO_BACKUP_CHANNELS):
        # El respaldo Pluto del canal Red Bull solo existe si se descarga su
        # feed; el runner ya lo usa para otros canales, aqui se asegura.
        required.add("pluto")
    required.update(
        source_name
        for target_id, (source_name, _source_id) in EPGSHARE_BACKUP_CHANNELS.items()
        if target_id in expected_ids and source_name in EPG_SOURCES
    )
    required.update(
        source_name
        for target_id, extras in EPG_EXTRA_BACKUP_CHANNELS.items()
        if target_id in expected_ids
        for source_name, _source_id in extras
        if source_name in EPG_SOURCES
    )
    skipped = sorted(set(EPG_SOURCES) - required)
    if skipped:
        print("Fuentes EPGShare no requeridas: " + ", ".join(skipped))
    for source_name, source_url in EPG_SOURCES.items():
        if source_name not in required:
            continue
        try:
            status, compressed, _ = fetch_bytes(
                source_url, headers, timeout=60, limit=10_485_760
            )
            if status != 200 or not compressed.startswith(b"\x1f\x8b"):
                raise ValueError(f"HTTP {status} sin contenido gzip")
            document = gzip.decompress(compressed)
            stale = stale_feed_error(document, datetime.now(timezone.utc))
            if stale:
                raise ValueError(stale)
            part.documents[source_name] = document
        except Exception as error:
            part.errors[source_name] = str(error)
    return part


def fast_source_names_for(expected_ids: set[str]) -> list[str]:
    """Guías FAST que usa algún canal del alcance (en su cadena de fuentes)."""
    used = {
        source_name
        for target_id in expected_ids
        for source_name, _source_id in epg_source_chain(target_id)
        if source_name in FAST_EPG_SOURCES
    }
    return [name for name in FAST_EPG_SOURCES if name in used]


def fetch_fast_part(expected_ids: set[str]) -> EpgPart:
    """Descarga solo las guías FAST (i.mjh.nz) que algún canal usa."""
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "application/gzip,application/octet-stream,*/*",
    }
    part = EpgPart()
    for source_name in fast_source_names_for(expected_ids):
        try:
            status, compressed, _ = fetch_bytes(
                FAST_EPG_SOURCES[source_name], headers, timeout=60, limit=16_777_216
            )
            if status != 200 or not compressed.startswith(b"\x1f\x8b"):
                raise ValueError(f"HTTP {status} sin contenido gzip")
            document = gzip.decompress(compressed)
            stale = stale_feed_error(document, datetime.now(timezone.utc))
            if stale:
                raise ValueError(stale)
            part.documents[source_name] = document
        except Exception as error:
            part.errors[source_name] = str(error)
    return part


def fetch_epg_part(
    name: str, channels: list[Channel], expected_ids: set[str], now: datetime
) -> EpgPart:
    """Descarga una sola parte; una excepción queda como error de esa parte."""
    if name == EPGSHARE_PART:
        return fetch_epgshare_part(channels, expected_ids)
    if name == FAST_EPG_PART:
        return fetch_fast_part(expected_ids)
    official = {source.name: source for source in OFFICIAL_EPG_SOURCES}
    if name in official:
        source = official[name]
        result, crash = run_epg_source(source.name, globals()[source.fetch], channels, now)
        data, error = result if result is not None else (None, crash)
        return EpgPart(
            documents={name: data} if data else {},
            errors={name: error} if error else {},
        )
    if name == RED_BULL_PART:
        result, crash = run_epg_source(
            "red-bull", fetch_red_bull_schedules, expected_ids, now
        )
        schedules, source_names, errors = result or (
            {}, [], {"red_bull:todas": crash}
        )
        return EpgPart(
            errors=dict(errors),
            red_bull_schedules=dict(schedules),
            red_bull_source_names=list(source_names),
        )
    fetchers = {
        ZAPPING_EPG_SOURCE: fetch_zapping_epg,
        TECNOCENTRO_PART: fetch_tecnocentro_epg,
        UKRAINIAN_PART: fetch_ukrainian_music_epg,
        CLARO_SYNOPSIS_PART: fetch_claro_synopsis_epg,
        CLARO_GUIDE_PART: fetch_claro_guide_epg,
        GATOTV_PART: fetch_gatotv_epg,
        MITV_PART: fetch_mitv_epg,
    }
    if name not in fetchers:
        raise ValueError(f"parte EPG desconocida: {name}")
    result, crash = run_epg_source(name, fetchers[name], channels, now)
    data, errors = result or (None, {"todas": crash})
    if name == TECNOCENTRO_PART:
        for target_id, error in sorted(errors.items()):
            print(f"AVISO TecnoCentro {target_id}: {error}", file=sys.stderr)
    # Los fallos de Zapping, TecnoCentro y la fuente ucraniana son por canal y
    # nunca bloquean la guía: ese canal cae a su respaldo.
    return EpgPart(
        documents={name: data} if data else {},
        errors={f"{name}:{target_id}": error for target_id, error in errors.items()},
    )


def epg_part_path(directory: Path, name: str) -> Path:
    return directory / f"{name}.json.gz"


def write_epg_part(directory: Path, name: str, part: EpgPart) -> Path:
    payload = {
        "schema": EPG_PART_SCHEMA,
        "name": name,
        "generatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "documents": {
            source: base64.b64encode(data).decode("ascii")
            for source, data in part.documents.items()
        },
        "errors": part.errors,
        "redBullSchedules": part.red_bull_schedules,
        "redBullSourceNames": part.red_bull_source_names,
    }
    directory.mkdir(parents=True, exist_ok=True)
    path = epg_part_path(directory, name)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(
        gzip.compress(json.dumps(payload, ensure_ascii=True).encode("utf-8"))
    )
    temporary.replace(path)
    return path


def read_epg_part(directory: Path, name: str) -> EpgPart | None:
    """Lee una parte descargada; None si falta o está dañada."""
    path = epg_part_path(directory, name)
    if not path.exists():
        return None
    try:
        payload = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
        if payload.get("schema") != EPG_PART_SCHEMA or payload.get("name") != name:
            raise ValueError("esquema o nombre inesperado")
        return EpgPart(
            documents={
                source: base64.b64decode(data)
                for source, data in dict(payload.get("documents") or {}).items()
            },
            errors={str(k): str(v) for k, v in dict(payload.get("errors") or {}).items()},
            red_bull_schedules=dict(payload.get("redBullSchedules") or {}),
            red_bull_source_names=list(payload.get("redBullSourceNames") or []),
        )
    except (OSError, ValueError, TypeError, AttributeError, EOFError) as error:
        print(f"AVISO EPG parte {name} dañada: {error}", file=sys.stderr)
        return None


def collect_epg_parts(
    channels: list[Channel],
    expected_ids: set[str],
    now: datetime,
    *,
    parts_dir: Path | None = None,
    parts_only: bool = False,
    only: set[str] | None = None,
) -> dict[str, EpgPart]:
    """Todas las partes de la guía: descargadas aquí o leídas de ``parts_dir``.

    Con ``parts_only`` (corrida de una sola fuente) las partes ausentes no son
    errores: sus canales conservan la guía publicada. Con ``only`` solo se
    procesan esas partes (EPG dirigida, 2026-12-30).
    """
    parts: dict[str, EpgPart] = {}
    names = epg_part_names()
    if only is not None:
        wanted = set(only)
        names = [name for name in names if name in wanted]
    for name in names:
        if parts_dir is None:
            parts[name] = fetch_epg_part(name, channels, expected_ids, now)
            continue
        part = read_epg_part(parts_dir, name)
        if part is not None:
            parts[name] = part
        elif not parts_only:
            print(f"AVISO EPG: falta la parte {name}; sus canales usan respaldo", file=sys.stderr)
            parts[name] = missing_epg_part(name)
    return parts


def epg_scope_channels() -> tuple[list[Channel], set[str]]:
    """Canales de la EPG (Lista 1 + selección gestionada + Lista 2 mapeada)."""
    apply_epg_overrides()
    main_channels = main_playlist_channels()
    main_ids = {channel.tvg_id for channel in main_channels if channel.tvg_id}
    extra_channels = epg_scope_extra_channels(main_ids)
    l2_map = load_epg_l2_map()
    list2_channels = []
    if l2_map and EXTERNAL_PLAYLIST.is_file():
        list2_lines = EXTERNAL_PLAYLIST.read_text(encoding="utf-8-sig").splitlines()
        for channel in parse_channels(list2_lines):
            if (
                channel.tvg_id in l2_map
                and channel.tvg_id not in main_ids
                and channel.tvg_id not in {item.tvg_id for item in extra_channels}
            ):
                list2_channels.append(channel)
    channels = main_channels + extra_channels + list2_channels
    unique: list[Channel] = []
    seen: set[str] = set()
    for channel in channels:
        if not channel.tvg_id or channel.tvg_id in seen:
            continue
        seen.add(channel.tvg_id)
        unique.append(channel)
    return unique, seen


def epg_list2_ids() -> set[str]:
    """Ids de la guía que son solo de Lista 2 (van a epg-2.xml, no a epg.xml)."""
    main_ids = {channel.tvg_id for channel in main_playlist_channels() if channel.tvg_id}
    extra_ids = {channel.tvg_id for channel in epg_scope_extra_channels(main_ids) if channel.tvg_id}
    l2_map = load_epg_l2_map()
    if not l2_map or not EXTERNAL_PLAYLIST.is_file():
        return set()
    lines = EXTERNAL_PLAYLIST.read_text(encoding="utf-8-sig").splitlines()
    return {
        channel.tvg_id
        for channel in parse_channels(lines)
        if channel.tvg_id in l2_map and channel.tvg_id not in main_ids and channel.tvg_id not in extra_ids
    }


EPG_SHARED_GUIDE_ATTRIBUTE = "data-guide-of"


def dedupe_shared_guides(root: ET.Element) -> int:
    """Una sola copia de cada guía idéntica (epg-2.xml, 2026-10-21).

    De ~1.150 canales de Lista 2 solo ~140 guías son distintas (p. ej. 25 ESPN 6 con la
    misma fuente). El primer canal de cada grupo conserva sus programas; los demás quedan
    como ``<channel id="X" data-guide-of="Y">`` sin programas. VibeM3U 0.6.27+ lo entiende.
    Devuelve cuántos canales pasaron a compartir guía.
    """
    by_channel: dict[str, list[ET.Element]] = {}
    for programme in root.findall("programme"):
        by_channel.setdefault(programme.get("channel", ""), []).append(programme)

    def signature(items: list[ET.Element]) -> bytes:
        parts = []
        for item in items:
            clone = copy.copy(item)
            clone.attrib = {key: value for key, value in item.attrib.items() if key != "channel"}
            parts.append(ET.tostring(clone, encoding="utf-8"))
        return b"\n".join(sorted(parts))

    owner_by_signature: dict[bytes, str] = {}
    aliases: dict[str, str] = {}
    for channel in root.findall("channel"):
        channel_id = channel.get("id", "")
        items = by_channel.get(channel_id)
        if not items or channel.get("data-app-alias-of"):
            continue
        key = signature(items)
        owner = owner_by_signature.setdefault(key, channel_id)
        if owner != channel_id:
            aliases[channel_id] = owner
    if not aliases:
        return 0
    for channel in root.findall("channel"):
        owner = aliases.get(channel.get("id", ""))
        if owner:
            channel.set(EPG_SHARED_GUIDE_ATTRIBUTE, owner)
    for programme in list(root.findall("programme")):
        if programme.get("channel", "") in aliases:
            root.remove(programme)
    return len(aliases)


def expand_shared_guides(root: ET.Element) -> None:
    """Inverso de :func:`dedupe_shared_guides`: cada canal vuelve a tener sus programas."""
    sources: dict[str, list[ET.Element]] = {}
    for programme in root.findall("programme"):
        sources.setdefault(programme.get("channel", ""), []).append(programme)
    for channel in root.findall("channel"):
        owner = channel.get(EPG_SHARED_GUIDE_ATTRIBUTE)
        if not owner:
            continue
        del channel.attrib[EPG_SHARED_GUIDE_ATTRIBUTE]
        for programme in sources.get(owner, []):
            clone = copy.deepcopy(programme)
            clone.set("channel", channel.get("id", ""))
            root.append(clone)


def read_combined_epg() -> bytes:
    """epg.xml + epg-2.xml en un solo documento (para actualizar y volver a separar)."""
    data = EPG_PATH.read_bytes()
    if not EPG2_PATH.is_file():
        return data
    root = ET.fromstring(data)
    second = ET.fromstring(EPG2_PATH.read_bytes())
    expand_shared_guides(second)
    present = {element.get("id", "") for element in root.findall("channel")}
    channels = [element for element in second.findall("channel") if element.get("id", "") not in present]
    moved = {element.get("id", "") for element in channels}
    insert_at = len(root.findall("channel"))
    for offset, element in enumerate(channels):
        root.insert(insert_at + offset, element)
    for programme in second.findall("programme"):
        if programme.get("channel", "") in moved:
            root.append(programme)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def split_epg_documents(data: bytes, list2_ids: set[str]) -> tuple[bytes, bytes]:
    """(epg.xml, epg-2.xml): Lista 2 aparte; los alias de la app siguen a su canal."""
    root = ET.fromstring(data)
    second_ids = {
        element.get("id", "")
        for element in root.findall("channel")
        if element.get("id", "") in list2_ids or element.get("data-app-alias-of", "") in list2_ids
    }
    documents = []
    for keep_second in (False, True):
        part = ET.fromstring(data)
        for element in list(part.findall("channel")):
            if (element.get("id", "") in second_ids) != keep_second:
                part.remove(element)
        for element in list(part.findall("programme")):
            if (element.get("channel", "") in second_ids) != keep_second:
                part.remove(element)
        if keep_second:
            part.set("data-epg-scope", EXTERNAL_PLAYLIST.name)
            if EPG2_SHARED_GUIDES:
                dedupe_shared_guides(part)
        documents.append(ET.tostring(part, encoding="utf-8", xml_declaration=True) + b"\n")
    return documents[0], documents[1]


def write_split_epg(data: bytes, list2_ids: set[str] | None = None) -> None:
    """Escribe epg.xml (sin Lista 2) y epg-2.xml (solo Lista 2) desde una guía completa."""
    first, second = split_epg_documents(data, epg_list2_ids() if list2_ids is None else set(list2_ids))
    for path, content in ((EPG_PATH, first), (EPG2_PATH, second)):
        if path.is_file() and path.read_bytes() == content:
            continue
        temporary = path.with_name(f".{path.name}.tmp")
        temporary.write_bytes(content)
        temporary.replace(path)


def fetch_epg_part_to_dir(name: str, directory: Path) -> int:
    """Descarga una parte (con reintentos si falla) y la deja en ``directory``."""
    if name not in epg_part_names():
        print(f"ERROR: parte EPG desconocida: {name}", file=sys.stderr)
        return 2
    channels, expected_ids = epg_scope_channels()
    best: EpgPart | None = None
    for attempt in range(1, EPG_PART_ATTEMPTS + 1):
        part = fetch_epg_part(name, channels, expected_ids, datetime.now(timezone.utc))
        if best is None or len(part.errors) < len(best.errors):
            best = part
        if not best.errors:
            break
        if attempt < EPG_PART_ATTEMPTS:
            print(
                f"AVISO EPG {name}: {len(part.errors)} error(es); reintento "
                f"{attempt}/{EPG_PART_ATTEMPTS - 1} en {EPG_PART_RETRY_DELAY_SECONDS}s",
                file=sys.stderr,
            )
            time.sleep(EPG_PART_RETRY_DELAY_SECONDS)
    assert best is not None
    path = write_epg_part(directory, name, best)
    print(
        f"Parte EPG {name}: {len(best.documents)} documento(s), "
        f"{sum(len(v) for v in best.red_bull_schedules.values())} tarjetas Red Bull, "
        f"{len(best.errors)} error(es) -> {path}"
    )
    for key, error in sorted(best.errors.items()):
        print(f"  {key}: {error}", file=sys.stderr)
    return 0


# Canales cuya guía oficial omite bloques (la de Chilevisión no publica sus
# noticieros y su importador estira el programa anterior hasta el siguiente):
# ahí la oficial pasa a relleno detrás de Zapping y TecnoCentro.
EPG_INCOMPLETE_OFFICIAL_IDS = frozenset({"0106"})


def epg_source_chain(target_id: str) -> list[tuple[str, str]]:
    """Fuentes de un canal de mayor a menor prioridad, como (fuente, id).

    La primera manda donde tiene programas; cada siguiente solo rellena lo que
    las anteriores no cubren (antes, entre medio o después). Así, cuando una
    fuente oficial vuelve, recupera sus tramos y el respaldo se corre solo.
    Las claves de ``OfficialEpgSource.replaces`` quedan prohibidas para ese
    canal (La Red nunca usa la EPG agregada ni Zapping).
    """
    # Excepción editorial explícita: solo continuidad Live. Rewind TV de EE.UU.
    # no es una guía del canal chileno; tampoco reutilizar la guía anterior.
    if target_id == EPG_MAIN_LIVE_CHANNEL_ID:
        return []
    chain: list[tuple[str, str]] = []
    forbidden: set[tuple[str, str]] = set()
    official: list[tuple[str, str]] = []
    # Override con «primary» (2026-11-22, TVN): manda antes que la oficial y Zapping; esas
    # solo rellenan lo que la fuente elegida no cubra.
    if target_id in EPG_OVERRIDE_PRIMARY_IDS and target_id in EPG_PROGRAMME_SOURCES:
        chain.append(EPG_PROGRAMME_SOURCES[target_id])
    # Una fuente oficial posterior en la tabla gana si dos cubren el canal.
    for source in reversed(OFFICIAL_EPG_SOURCES):
        if target_id in source.targets:
            official.append((source.name, source.targets[target_id]))
            if source.replaces is not None:
                forbidden.update(source.replaces)
    official_is_fill = target_id in EPG_INCOMPLETE_OFFICIAL_IDS
    if not official_is_fill:
        chain.extend(official)
    if target_id in ZAPPING_EPG_CHANNELS:
        chain.append((ZAPPING_EPG_SOURCE, target_id))
    if target_id in CLARO_SCHEDULE_FALLBACK_IDS:
        chain.append((CLARO_SYNOPSIS_PART, ZAPPING_DESCRIPTION_ID_PREFIX + target_id))
    if official_is_fill and target_id in TECNOCENTRO_BACKUP_CHANNELS:
        # La oficial omite bloques: Zapping y TecnoCentro mandan y la oficial
        # solo cubre los días que ellos no alcanzan.
        chain.append(("tecnocentro", TECNOCENTRO_BACKUP_CHANNELS[target_id]))
    if official_is_fill:
        chain.extend(official)
    if target_id in EPG_PROGRAMME_SOURCES:
        chain.append(EPG_PROGRAMME_SOURCES[target_id])
    if target_id not in NO_EPG_CHANNEL_IDS:
        if target_id in TECNOCENTRO_BACKUP_CHANNELS:
            chain.append(("tecnocentro", TECNOCENTRO_BACKUP_CHANNELS[target_id]))
        if target_id in PLUTO_BACKUP_CHANNELS:
            chain.append(("pluto", PLUTO_BACKUP_CHANNELS[target_id]))
        if target_id in EPGSHARE_BACKUP_CHANNELS:
            chain.append(EPGSHARE_BACKUP_CHANNELS[target_id])
        chain.extend(EPG_EXTRA_BACKUP_CHANNELS.get(target_id, ()))
        # La última guía publicada solo rellena lo que ninguna fuente fresca trae.
        chain.append((PUBLISHED_EPG_FALLBACK_SOURCE, target_id))
    unique: list[tuple[str, str]] = []
    for key in chain:
        if key not in forbidden and key not in unique:
            unique.append(key)
    if EPG_FAILOVER_FAILURES:
        tail: list[tuple[str, str]] = []
        body = unique
        if body and body[-1][0] == PUBLISHED_EPG_FALLBACK_SOURCE and target_id not in NO_EPG_CHANNEL_IDS:
            tail = body[-1:]
            body = body[:-1]

        def _failing(key: tuple[str, str]) -> bool:
            part = epg_part_for_source(key[0])
            failures = max(
                EPG_FAILOVER_FAILURES.get(key[0], 0),
                EPG_FAILOVER_FAILURES.get(part or "", 0),
            )
            return failures >= EPG_FAILOVER_MIN_FAILURES

        unique = [key for key in body if not _failing(key)] + [key for key in body if _failing(key)] + tail
    return unique


EPG_MINIMUM_FILL_BLOCK = timedelta(minutes=1)
EPG_DESCRIPTION_TIME_TOLERANCE = timedelta(hours=3)
EPG_TITLE_NOISE = re.compile(
    r"\((?:estreno|en vivo|vivo|directo|repeticion|r|hd|lo mejor)\)|\bestreno\b"
)
# Mismo programa con otro nombre de marca según la fuente.
EPG_TITLE_SYNONYMS = {"chilevision": "chv"}


def epg_title_key(title: str) -> str:
    """Título comparable entre fuentes: sin tildes, mayúsculas ni marcas de emisión."""
    folded = _fold_epg_description(title or "").casefold()
    folded = EPG_TITLE_NOISE.sub(" ", folded).replace(".", "")
    words = (EPG_TITLE_SYNONYMS.get(word, word) for word in re.findall(r"[a-z0-9]+", folded))
    return " ".join(words)


_ORIGINAL_MOVIE_TITLES: dict[str, str] | None = None


def load_original_movie_titles() -> dict[str, str]:
    """Mapa título localizado → título original desde data/titulos-originales.json."""
    global _ORIGINAL_MOVIE_TITLES
    if _ORIGINAL_MOVIE_TITLES is not None:
        return _ORIGINAL_MOVIE_TITLES
    payload = json.loads(ORIGINAL_MOVIE_TITLES_PATH.read_text(encoding="utf-8"))
    titles = payload.get("titulos") if isinstance(payload, dict) else None
    if not isinstance(titles, dict):
        raise ValueError("titulos-originales.json: falta el objeto 'titulos'.")
    mapping: dict[str, str] = {}
    for localized, original in titles.items():
        key = epg_title_key(str(localized))
        value = str(original).strip()
        if not key or not value:
            continue
        previous = mapping.get(key)
        if previous is not None and previous != value:
            raise ValueError(f"titulos-originales.json: clave duplicada para {localized!r}")
        mapping[key] = value
    _ORIGINAL_MOVIE_TITLES = mapping
    return mapping


# Ampliación del mapa (2027-01-01): los títulos originales se aplican solo en canales de
# películas y series. El grupo sale del layout que lee la app.
ORIGINAL_TITLE_GROUPS = frozenset({"Cine", "Series", "Películas", "Peliculas"})


def original_title_channel_ids(path: Path = CHANNEL_EDITOR_LAYOUT_PATH) -> set[str]:
    """tvg-id de los canales de Cine/Series del layout publicado."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    ids: set[str] = set()
    for row in payload.get("channels", []):
        if not isinstance(row, dict):
            continue
        group = str(row.get("group") or "")
        if group in ORIGINAL_TITLE_GROUPS and row.get("tvgId"):
            ids.add(str(row["tvgId"]))
    return ids


def apply_original_movie_titles(
    root: ET.Element, allowed_channels: set[str] | None = None
) -> int:
    """Cambia el <title> de películas y series según el mapa, solo en canales Cine/Series.

    El valor del mapa se muestra con el formato de título de la EPG («Xxx Xxx Xxx»), igual
    que cualquier otro título; la búsqueda de la clave no distingue mayúsculas ni tildes.
    """
    mapping = load_original_movie_titles()
    changed = 0
    if not mapping:
        return changed
    allowed = set(original_title_channel_ids()) if allowed_channels is None else set(allowed_channels)
    if not allowed:
        return changed
    aliases = {
        str(channel.get("id")): str(channel.get("data-app-alias-of"))
        for channel in root.findall("channel")
        if channel.get("id") and channel.get("data-app-alias-of")
    }
    for programme in root.findall("programme"):
        channel_id = str(programme.get("channel") or "")
        if channel_id not in allowed and aliases.get(channel_id) not in allowed:
            continue
        element = programme.find("title")
        if element is None or not element.text:
            continue
        original = mapping.get(epg_title_key(element.text))
        if not original:
            continue
        shown = normalize_epg_title(original)
        if shown and shown != element.text:
            element.text = shown
            changed += 1
    return changed


def epg_titles_match(left: str, right: str) -> bool:
    a, b = epg_title_key(left), epg_title_key(right)
    if not a or not b:
        return False
    if a == b or a.replace(" ", "") == b.replace(" ", ""):
        return True
    # «A fondo: Guerra en Ucrania» y «A fondo - Debates sin rodeos»: mismo programa
    # si coincide el nombre antes del episodio (al menos 6 letras).
    head_a = epg_title_key(re.split(r":| - | – ", left or "", maxsplit=1)[0])
    head_b = epg_title_key(re.split(r":| - | – ", right or "", maxsplit=1)[0])
    if len(head_a) >= 6 and head_a.replace(" ", "") == head_b.replace(" ", ""):
        return True
    shorter, longer = sorted((a, b), key=len)
    if len(shorter) >= 6 and (longer.startswith(shorter + " ") or f" {shorter} " in f" {longer} "):
        return True
    words_a, words_b = set(a.split()), set(b.split())
    return len(words_a & words_b) / len(words_a | words_b) >= 0.6


def donate_epg_descriptions(
    root: ET.Element,
    programmes_by_key: dict[tuple[str, str], list[tuple[datetime, datetime, ET.Element]]],
    expected_ids: set[str],
) -> int:
    """Completa la sinopsis de los programas que no la tienen.

    La parrilla de cada canal la decide ``epg_source_chain``; aquí no se mueve
    ningún horario. Si el programa publicado no trae descripción, se toma la de
    otra fuente del mismo canal (o de Zapping y Claro Video, solo sinopsis) cuando el
    mismo programa se superpone al menos a la mitad y el título coincide. No se
    inventa texto: sin una coincidencia así, el programa queda sin descripción.
    """
    donors_by_target: dict[str, list[tuple[datetime, datetime, str, str]]] = {}
    for target_id in expected_ids:
        if target_id == EPG_MAIN_LIVE_CHANNEL_ID:
            continue
        try:
            keys = list(epg_source_chain(target_id))
        except Exception as error:  # noqa: BLE001 (un canal roto no corta las sinopsis del resto)
            print(f"AVISO EPG: sin sinopsis donadas para {target_id}: {error}", file=sys.stderr)
            continue
        keys.append((ZAPPING_EPG_SOURCE, ZAPPING_DESCRIPTION_ID_PREFIX + target_id))
        keys.append((CLARO_SYNOPSIS_PART, ZAPPING_DESCRIPTION_ID_PREFIX + target_id))
        donors: list[tuple[datetime, datetime, str, str]] = []
        for key in keys:
            for start, stop, programme in programmes_by_key.get(key, []):
                text = ""
                for element in programme.findall("desc"):
                    text = normalize_epg_description(element.text)
                    if text:
                        break
                if text:
                    donors.append((start, stop, programme.findtext("title", ""), text))
        if donors:
            donors_by_target[target_id] = donors

    donated = 0
    for programme in root.findall("programme"):
        donors = donors_by_target.get(programme.get("channel", ""))
        if not donors:
            continue
        if any(normalize_epg_description(element.text) for element in programme.findall("desc")):
            continue
        try:
            start = xmltv_datetime(programme.get("start", ""))
            stop = xmltv_datetime(programme.get("stop", ""))
        except ValueError:
            continue
        title = programme.findtext("title", "")
        best: tuple[timedelta, str] | None = None
        for donor_start, donor_stop, donor_title, text in donors:
            overlap = min(stop, donor_stop) - max(start, donor_start)
            shortest = min(stop - start, donor_stop - donor_start)
            if overlap <= timedelta(0) or overlap * 2 < shortest:
                continue
            if not epg_titles_match(title, donor_title):
                continue
            if best is None or overlap > best[0]:
                best = (overlap, text)
        if best is None:
            # Algunas guías (Claro) tienen la parrilla corrida una hora o más:
            # mismo título a menos de 3 h es la misma emisión, nunca la de otro día.
            nearest: tuple[timedelta, str] | None = None
            for donor_start, _donor_stop, donor_title, text in donors:
                distance = abs(donor_start - start)
                if distance > EPG_DESCRIPTION_TIME_TOLERANCE:
                    continue
                if not epg_titles_match(title, donor_title):
                    continue
                if nearest is None or distance < nearest[0]:
                    nearest = (distance, text)
            best = nearest
        if best is None:
            continue
        for element in programme.findall("desc"):
            programme.remove(element)
        description = ET.Element("desc", {"lang": "es"})
        description.text = best[1]
        # XMLTV: la descripción va después del título y del subtítulo.
        anchors = [index for index, child in enumerate(programme) if child.tag in ("title", "sub-title")]
        programme.insert(anchors[-1] + 1 if anchors else 0, description)
        donated += 1
    return donated
# Ninguna fuente aporta programas que terminaron hace más de 6 h: las fuentes
# EPGShare traen días anteriores y la guía crecía con pasado que nadie mira
# (2026-10-09: 562 de 3.527 programas ya habían terminado, algunos hace 3 días).
EPG_PAST_RETENTION = timedelta(hours=6)
# Nombre anterior: la guía publicada fue la primera fuente con este recorte.
EPG_PUBLISHED_FALLBACK_PAST = EPG_PAST_RETENTION


def free_segments(
    start: datetime,
    stop: datetime,
    covered: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    """Partes de [start, stop) que ninguna fuente de más prioridad cubre."""
    segments = [(start, stop)]
    for covered_start, covered_stop in sorted(covered):
        next_segments: list[tuple[datetime, datetime]] = []
        for segment_start, segment_stop in segments:
            if covered_stop <= segment_start or segment_stop <= covered_start:
                next_segments.append((segment_start, segment_stop))
                continue
            if segment_start < covered_start:
                next_segments.append((segment_start, covered_start))
            if covered_stop < segment_stop:
                next_segments.append((covered_stop, segment_stop))
        segments = next_segments
    return [
        (segment_start, segment_stop)
        for segment_start, segment_stop in segments
        if segment_stop - segment_start >= EPG_MINIMUM_FILL_BLOCK
    ]


def epgshare_source_names_for(
    channels: Iterable[Channel],
) -> frozenset[str]:
    """Return only EPGShare feeds mapped to the current catalogue IDs."""
    expected_ids = {channel.tvg_id for channel in channels if channel.tvg_id}
    return frozenset(
        source_name
        for target_id, (source_name, _source_id) in EPG_PROGRAMME_SOURCES.items()
        if target_id in expected_ids
        and target_id != EPG_MAIN_LIVE_CHANNEL_ID
        and source_name in EPG_SOURCES
    )


def build_epg(
    source_documents: dict[str, bytes],
    channels: list[Channel],
    red_bull_schedules: dict[str, list[dict]],
    *,
    now: datetime,
    coverage_required_ids: set[str] | None = None,
    optional_empty_ids: set[str] | frozenset[str] | None = None,
) -> tuple[bytes, dict]:
    expected_ids = {channel.tvg_id for channel in channels if channel.tvg_id}
    if len(expected_ids) != len(channels):
        raise ValueError("todos los canales necesitan un tvg-id unico")
    main_ids = set(coverage_required_ids or ()) & expected_ids

    root = ET.Element(
        "tv",
        {
            "generator-info-name": "lista-m3u updater",
            "source-info-name": (
                "EPGShare01, FreeEPG, Zapping, TecnoCentro, fuentes oficiales y relay GitHub"
            ),
            "data-generated-at": now.astimezone(timezone.utc).isoformat(),
        },
    )
    channel_by_id = {channel.tvg_id: channel for channel in channels}
    guide_types: dict[str, str] = {}
    for channel in channels:
        element = ET.SubElement(root, "channel", {"id": channel.tvg_id})
        ET.SubElement(element, "display-name").text = channel.display_name or channel.name
        if channel.logo_url:
            ET.SubElement(element, "icon", {"src": channel.logo_url})
        if channel.tvg_id == "1437":
            ET.SubElement(element, "url").text = TVN3_OFFICIAL_PAGE

    source_roots: dict[str, ET.Element] = {}
    for source_name, source_xml in source_documents.items():
        source_root = ET.fromstring(source_xml)
        if source_root.tag != "tv":
            raise ValueError(f"la fuente EPG {source_name} no contiene una raiz <tv>")
        source_roots[source_name] = source_root

    programmes_by_target = {channel_id: 0 for channel_id in expected_ids}
    real_last_stop_by_target: dict[str, datetime] = {}
    guide_sources: dict[str, str] = {}
    continuity_blocks_by_channel: dict[str, int] = {}
    # Cada canal mezcla sus fuentes por prioridad: la de más arriba manda donde
    # tiene programas y las siguientes solo rellenan huecos, antes o después.
    covered_by_target: dict[str, list[tuple[datetime, datetime]]] = {}

    # Red Bull (API oficial) va primero: sus tarjetas nunca se recortan.
    for red_bull_id, red_bull_cards in red_bull_schedules.items():
        if red_bull_id not in expected_ids:
            continue
        red_bull_last_stop: datetime | None = None
        for card in normalize_red_bull_schedule(red_bull_cards):
            start = datetime.fromisoformat(card["start_time"].replace("Z", "+00:00"))
            stop = datetime.fromisoformat(card["end_time"].replace("Z", "+00:00"))
            if stop <= now - EPG_PAST_RETENTION:
                continue
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": xmltv_format_chile(start),
                    "stop": xmltv_format_chile(stop),
                    "channel": red_bull_id,
                },
            )
            language = card.get("lang", "es")
            ET.SubElement(programme, "title", {"lang": language}).text = card[
                "title"
            ]
            subtitle = card.get("subheading")
            if subtitle:
                ET.SubElement(programme, "sub-title", {"lang": language}).text = (
                    subtitle
                )
            description = card.get("short_description") or card.get("long_description")
            if description:
                ET.SubElement(programme, "desc", {"lang": language}).text = description
            programmes_by_target[red_bull_id] += 1
            covered_by_target.setdefault(red_bull_id, []).append((start, stop))
            red_bull_last_stop = (
                stop
                if red_bull_last_stop is None or stop > red_bull_last_stop
                else red_bull_last_stop
            )
        if red_bull_last_stop is not None:
            real_last_stop_by_target[red_bull_id] = red_bull_last_stop
        if programmes_by_target[red_bull_id]:
            guide_sources[red_bull_id] = (
                "red-bull-es-oficial-page"
                if red_bull_id == RED_BULL_CHILE_ID
                else "red-bull-oficial"
            )
            guide_types[red_bull_id] = "parrilla oficial Red Bull"

    # Programas de cada (fuente, id) ordenados por inicio.
    programmes_by_key: dict[tuple[str, str], list[tuple[datetime, datetime, ET.Element]]] = {}
    for source_name, source_root in source_roots.items():
        seen_source_programmes: set[tuple[str, str, str, str]] = set()
        for programme in source_root.findall("programme"):
            source_id = programme.get("channel", "")
            # Algunas fuentes (Pluto) repiten la misma tarjeta en un borde.
            duplicate_key = (
                source_id,
                programme.get("start", ""),
                programme.get("stop", ""),
                programme.findtext("title", ""),
            )
            if duplicate_key in seen_source_programmes:
                continue
            seen_source_programmes.add(duplicate_key)
            try:
                start = xmltv_datetime(programme.get("start", ""))
                stop = xmltv_datetime(programme.get("stop", ""))
            except ValueError:
                continue
            if stop <= start:
                continue
            if stop <= now - EPG_PAST_RETENTION:
                continue
            programmes_by_key.setdefault((source_name, source_id), []).append(
                (start, stop, programme)
            )
    for items in programmes_by_key.values():
        items.sort(key=lambda item: (item[0], item[1]))

    for target_id in sorted(expected_ids):
        # Cada canal en su propio intento (2026-10-12): si uno falla, se descarta solo lo
        # suyo y los demás siguen. Su fragmento anterior lo conserva la guía por canal.
        mark = len(root)
        count_before = programmes_by_target[target_id]
        covered_before = list(covered_by_target.get(target_id, []))
        try:
            covered = covered_by_target.setdefault(target_id, [])
            for source_name, source_id in epg_source_chain(target_id):
                items = programmes_by_key.get((source_name, source_id))
                if not items:
                    continue
                added = 0
                # Desfase fijo del canal (shift_minutes en epg-overrides.json): solo corre la
                # fuente principal medida. La guía publicada anterior ya viene corrida y el
                # respaldo es otra señal con su propio horario (TNT México no va con Claro).
                shift = (
                    EPG_SHIFT_BY_TARGET.get(target_id)
                    if EPG_PROGRAMME_SOURCES.get(target_id) == (source_name, source_id)
                    else None
                )
                for source_start, source_stop, programme in items:
                    start, stop = (
                        (source_start + shift, source_stop + shift)
                        if shift
                        else (source_start, source_stop)
                    )
                    for segment_start, segment_stop in free_segments(start, stop, covered):
                        # Un respaldo no rellena el pasado que se recortó de la fuente principal.
                        if segment_stop <= now - EPG_PAST_RETENTION:
                            continue
                        copied = localize_xmltv_programme(programme)
                        if segment_start != source_start:
                            # Ya estaba al aire cuando termina la fuente de más prioridad,
                            # o el canal tiene desfase.
                            copied.set("start", xmltv_format_chile(segment_start))
                        if segment_stop != source_stop:
                            copied.set("stop", xmltv_format_chile(segment_stop))
                        forced_title = FORCED_EPG_TITLES.get(target_id)
                        if forced_title:
                            title_element = copied.find("title")
                            if title_element is None:
                                title_element = ET.SubElement(copied, "title", {"lang": "es"})
                            title_element.text = forced_title
                            for subtitle in copied.findall("sub-title"):
                                copied.remove(subtitle)
                        copied.set("channel", target_id)
                        root.append(copied)
                        covered.append((segment_start, segment_stop))
                        added += 1
                        programmes_by_target[target_id] += 1
                        previous_stop = real_last_stop_by_target.get(target_id)
                        if previous_stop is None or segment_stop > previous_stop:
                            real_last_stop_by_target[target_id] = segment_stop
                if added and target_id not in guide_sources:
                    # La fuente principal del canal es la de más prioridad que aportó.
                    guide_sources[target_id] = source_name
                    guide_types[target_id] = (
                        "parrilla real conservada"
                        if source_name == PUBLISHED_EPG_FALLBACK_SOURCE
                        else "parrilla real"
                    )

        except Exception as error:  # noqa: BLE001
            print(f"AVISO EPG: el canal {target_id} falló al combinar fuentes: {error}", file=sys.stderr)
            for element in list(root)[mark:]:
                root.remove(element)
            programmes_by_target[target_id] = count_before
            covered_by_target[target_id] = covered_before
            guide_sources.pop(target_id, None)
            guide_types.pop(target_id, None)
            real_last_stop_by_target.pop(target_id, None)

    donate_epg_descriptions(root, programmes_by_key, expected_ids)

    last_stop_by_channel: dict[str, datetime] = {}
    for programme in root.findall("programme"):
        channel_id = programme.get("channel", "")
        if channel_id not in expected_ids:
            continue
        stop = xmltv_datetime(programme.get("stop", ""))
        previous = last_stop_by_channel.get(channel_id)
        if previous is None or stop > previous:
            last_stop_by_channel[channel_id] = stop

    pending_channels: list[str] = []
    for channel_id, count in programmes_by_target.items():
        channel = channel_by_id[channel_id]
        last_stop = last_stop_by_channel.get(channel_id)
        is_main_channel = channel_id in main_ids
        minimum_future = now + (
            EPG_MAIN_CONTINUITY_BUFFER
            if is_main_channel
            else EPG_NON_MAIN_MINIMUM_FUTURE
        )
        if count and last_stop is not None and last_stop >= minimum_future:
            continue
        continuity_start = last_stop if count and last_stop is not None else None
        if is_main_channel and continuity_start is not None:
            current_start = now.astimezone(timezone.utc).replace(microsecond=0)
            continuity_start = max(continuity_start, current_start)
        if channel_id in FORCED_EPG_TITLES:
            added = add_continuous_programmes(
                root,
                channel_id,
                channel.name,
                now=now,
                start_at=continuity_start,
                technical=False,
                stop_at=now + EPG_MAIN_CONTINUITY_BUFFER if is_main_channel else None,
            )
            programmes_by_target[channel_id] += added
            guide_types[channel_id] = (
                "parrilla Diego y Glot + continuidad"
                if count
                else "continuidad Diego y Glot"
            )
            if not count:
                guide_sources[channel_id] = "continuidad-diego-y-glot"
            continue
        if channel_id == EPG_MAIN_LIVE_CHANNEL_ID:
            # El calendario canónico de Live se reconstruye al final, con
            # límites alineados a la hora, independientemente de la corrida.
            guide_types[channel_id] = "Live"
            guide_sources[channel_id] = "rewind-continuous"
            continue
        # Sin continuidad tecnica: si el canal no logro parrilla fresca
        # completa, queda pendiente y visible en el reporte; nunca se rellena.
        if count:
            guide_types[channel_id] = "parrilla real parcial"
            if not is_main_channel:
                pending_channels.append(channel_id)
        else:
            guide_types[channel_id] = "pendiente de guia"
            guide_sources[channel_id] = guide_sources.get(channel_id, "pendiente")
            pending_channels.append(channel_id)

    # Algunas fuentes entregan títulos completos en mayúsculas. Normalizar
    # aquí, justo antes de publicar, cubre EPGShare, Zapping, fuentes oficiales
    # y continuidad sin obligar a cada importador a repetir la misma regla.
    for programme in root.findall("programme"):
        for element_name in ("title", "sub-title"):
            element = programme.find(element_name)
            if element is not None and element.text:
                element.text = normalize_epg_title(element.text)
    normalize_caps_in_epg_root(root)
    apply_original_movie_titles(root)

    description_status = sanitize_xmltv_descriptions(root)
    root.set("data-description-policy", "verified-source-only")
    root.set(
        "data-description-programmes",
        str(description_status["programmes"]),
    )
    root.set(
        "data-description-channels",
        str(description_status["channels"]),
    )

    for channel in root.findall("channel"):
        channel_id = channel.get("id", "")
        channel.set("data-guide", guide_types.get(channel_id, "senal continua"))
        channel.set("data-guide-source", guide_sources.get(channel_id, ""))

    real_stop_candidates = list(real_last_stop_by_target.values())
    if real_stop_candidates:
        next_refresh = max(
            min(real_stop_candidates) - EPG_REFRESH_LEAD,
            now + EPG_REFRESH_LEAD,
        )
        root.set(
            "data-next-refresh-at",
            next_refresh.astimezone(timezone.utc).isoformat(),
        )

    ET.indent(root, space="  ")
    output = ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
    output = apply_epg_manual_overrides(output, allowed_ids=expected_ids)
    root = ET.fromstring(output)
    required_ids = (
        expected_ids
        if coverage_required_ids is None
        else set(coverage_required_ids) & expected_ids
    )
    minimum_future = (
        EPG_MAIN_CONTINUITY_BUFFER
        if coverage_required_ids is not None
        else EPG_NON_MAIN_MINIMUM_FUTURE
    )
    rwnd_ids = {
        channel_id
        for channel_id in required_ids
        if channel_id == EPG_MAIN_LIVE_CHANNEL_ID
    }
    if rwnd_ids:
        # Sustituir cualquier intervalo previo por continuidad canónica:
        # solo título Live, sin datos de programa, con horas cerradas.
        for channel_id in rwnd_ids:
            added, _changed = replace_rewind_live_schedule(
                root,
                now=now,
                minimum_future=EPG_MAIN_CONTINUITY_BUFFER,
            )
            continuity_blocks_by_channel[channel_id] = added
            programmes_by_target[channel_id] = added
            guide_types[channel_id] = "Live"
            guide_sources[channel_id] = "rewind-continuous"
    for channel_id, _start, _stop in epg_coverage_gaps(
        root,
        required_ids - rwnd_ids,
        now=now,
        minimum_future=minimum_future,
    ):
        # Sin continuidad tecnica: si ya hay parrilla real, el canal queda
        # como parcial; si no hay nada, queda pendiente y visible.
        if channel_id not in pending_channels:
            pending_channels.append(channel_id)
        existing_type = guide_types.get(channel_id, "")
        if "parrilla real" in existing_type.casefold():
            guide_types[channel_id] = "parrilla real parcial"
        elif not existing_type:
            guide_types[channel_id] = "pendiente de guia"
        if guide_sources.get(channel_id, "") in {"", "pendiente"}:
            guide_sources[channel_id] = "pendiente"
    for channel in root.findall("channel"):
        channel_id = channel.get("id", "")
        channel.set("data-guide", guide_types.get(channel_id, "senal continua"))
        channel.set("data-guide-source", guide_sources.get(channel_id, ""))
    if main_ids:
        normalize_main_epg_schedule(root, main_ids, now=now)
        for channel in root.findall("channel"):
            channel_id = channel.get("id", "")
            if channel_id in main_ids:
                channel.set(
                    "data-guide", guide_types.get(channel_id, "senal continua")
                )
                channel.set(
                    "data-guide-source",
                    guide_sources.get(channel_id, ""),
                )
        root.set(
            "data-main-continuity-hours",
            str(int(EPG_MAIN_CONTINUITY_BUFFER.total_seconds() // 3600)),
        )
    root.set("data-continuity-policy", "real-sources-only-except-rewind")
    ET.indent(root, space="  ")
    output = ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
    pending_set = set(pending_channels)
    status = epg_status_from_xml(
        output,
        expected_ids,
        now=now,
        minimum_future=EPG_NON_MAIN_MINIMUM_FUTURE,
        allow_empty_ids=(
            EPG_ALLOWED_EMPTY_IDS | set(optional_empty_ids or ()) | pending_set
        ),
        minimum_future_by_channel={
            channel_id: EPG_MAIN_MINIMUM_FUTURE
            for channel_id in main_ids
            if channel_id not in pending_set
        },
    )
    status["guide_types"] = guide_types
    status["guide_sources"] = guide_sources
    status["continuity_blocks_added"] = sum(continuity_blocks_by_channel.values())
    status["pending_channels"] = sorted(pending_set)
    status["pending_details"] = epg_pending_details(
        root, pending_set, now=now, main_ids=set(main_ids)
    )
    status["descriptions"] = {
        **description_status,
        "policy": "verified-source-only",
    }
    status["real_last_stop_utc"] = {
        channel_id: stop.astimezone(timezone.utc).isoformat()
        for channel_id, stop in real_last_stop_by_target.items()
    }
    return output, status


# tvg-id → desfase fijo de su guía (shift_minutes en epg-overrides.json).
EPG_SHIFT_BY_TARGET: dict[str, timedelta] = {}
# tvg-id cuyo override de epg-overrides.json lleva "primary": true.
EPG_OVERRIDE_PRIMARY_IDS: set[str] = set()


def apply_epg_overrides(path: Path = EPG_OVERRIDES_PATH) -> dict[str, tuple[str, str]]:
    """Apply token-free per-channel EPG source overrides when configured."""
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{path.name} no es JSON valido: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} debe contener un objeto JSON")
    raw_channels = payload.get("channels", payload)
    if not isinstance(raw_channels, dict):
        raise ValueError(f"{path.name}: channels debe ser un objeto por tvg-id")
    allowed_sources = set(EPG_SOURCES) | set(FAST_EPG_SOURCES) | {
        ZAPPING_EPG_SOURCE,
        "tecnocentro",
        "ukrainian-official",
        TVN_OFFICIAL_EPG_SOURCE,
        CHV_OFFICIAL_EPG_SOURCE,
        LA_RED_OFFICIAL_EPG_SOURCE,
        MEGA_OFFICIAL_EPG_SOURCE,
        CANAL13_MAIN_EPG_SOURCE,
        CANAL13_13C_OFFICIAL_EPG_SOURCE,
        CANAL13_13GO_EPG_SOURCE,
        DW_ENGLISH_OFFICIAL_EPG_SOURCE,
        DW_SPANISH_OFFICIAL_EPG_SOURCE,
        NHK_OFFICIAL_EPG_SOURCE,
        RT_SPANISH_OFFICIAL_EPG_SOURCE,
        SKY_OFFICIAL_EPG_SOURCE,
        AUTENTIC_HISTORY_EPG_SOURCE,
        CLARO_GUIDE_PART,
        GATOTV_PART,
        MITV_PART,
    }
    applied: dict[str, tuple[str, str]] = {}
    for channel_id, raw_entry in raw_channels.items():
        if not isinstance(raw_entry, dict):
            raise ValueError(f"{path.name}: {channel_id} debe ser un objeto")
        source = str(raw_entry.get("source", "")).strip()
        source_id = str(
            raw_entry.get("source_id", raw_entry.get("sourceId", ""))
        ).strip()
        if not source or not source_id:
            raise ValueError(f"{path.name}: {channel_id} necesita source y source_id")
        if source not in allowed_sources:
            raise ValueError(f"{path.name}: fuente EPG no permitida: {source}")
        stable_id = str(channel_id).strip()
        if not stable_id:
            raise ValueError(f"{path.name}: contiene un tvg-id vacio")
        if source == CLARO_GUIDE_PART:
            # Guía Claro por canal (2026-10-24): región elegida comparando un fotograma de la
            # señal con lo que emitía cada región de Claro.
            claro_key = claro_guide_key(source_id)
            if claro_key is None:
                raise ValueError(f"{path.name}: {channel_id} source_id Claro inválido: {source_id}")
            CLARO_GUIDE_CHANNELS[stable_id] = claro_key
        if source == GATOTV_PART:
            # GatoTV por canal (2026-11-02, HBO): «gatotv:<slug>» de gatotv.com/canal/<slug>.
            if not source_id.startswith(GATOTV_ID_PREFIX) or len(source_id) <= len(GATOTV_ID_PREFIX):
                raise ValueError(f"{path.name}: {channel_id} source_id GatoTV inválido: {source_id}")
            GATOTV_CHANNELS[stable_id] = source_id[len(GATOTV_ID_PREFIX):]
        if source == MITV_PART:
            # mi.tv por canal (2026-12-20, Atrescine): «mitv:<país>/<canal>».
            mitv_key = source_id[len(MITV_ID_PREFIX):]
            if not source_id.startswith(MITV_ID_PREFIX) or "/" not in mitv_key:
                raise ValueError(f"{path.name}: {channel_id} source_id mi.tv inválido: {source_id}")
            MITV_CHANNELS[stable_id] = mitv_key
        extra_backups = raw_entry.get("backups")
        if extra_backups is not None:
            # Fuentes adicionales comprobadas (2026-11-29): van detrás del «backup».
            if not isinstance(extra_backups, list):
                raise ValueError(f"{path.name}: {channel_id} backups debe ser una lista")
            extras: list[tuple[str, str]] = []
            for item in extra_backups:
                if not isinstance(item, dict) or not item.get("source") or not item.get("source_id"):
                    raise ValueError(f"{path.name}: {channel_id} backups requiere source y source_id")
                if str(item["source"]) not in allowed_sources:
                    raise ValueError(f"{path.name}: {channel_id} fuente de respaldo desconocida: {item['source']}")
                extras.append((str(item["source"]), str(item["source_id"])))
            EPG_EXTRA_BACKUP_CHANNELS[stable_id] = extras
        backup = raw_entry.get("backup")
        if isinstance(backup, dict) and backup.get("source") and backup.get("source_id"):
            if backup["source"] == CLARO_GUIDE_PART:
                backup_key = claro_guide_key(str(backup["source_id"]))
                if backup_key is None:
                    raise ValueError(
                        f"{path.name}: {channel_id} respaldo Claro inválido: {backup['source_id']}")
                CLARO_GUIDE_BACKUP_CHANNELS[stable_id] = backup_key
            backup_id = str(backup["source_id"])
            if (backup["source"] == GATOTV_PART and stable_id not in GATOTV_CHANNELS
                    and backup_id.startswith(GATOTV_ID_PREFIX)):
                # Respaldo GatoTV (2026-12-20): su página también se descarga.
                GATOTV_CHANNELS[stable_id] = backup_id[len(GATOTV_ID_PREFIX):]
            # La guía anterior rellena lo que la nueva no cubra.
            EPGSHARE_BACKUP_CHANNELS[stable_id] = (str(backup["source"]), str(backup["source_id"]))
        shift_minutes = raw_entry.get("shift_minutes")
        if shift_minutes is not None:
            # Desfase fijo medido con fotogramas (2026-11-14, TNT: Claro marca ~10 min antes).
            if isinstance(shift_minutes, bool) or not isinstance(shift_minutes, int)                     or not -120 <= shift_minutes <= 120 or shift_minutes == 0:
                raise ValueError(f"{path.name}: {channel_id} shift_minutes inválido: {shift_minutes}")
            EPG_SHIFT_BY_TARGET[stable_id] = timedelta(minutes=shift_minutes)
        else:
            EPG_SHIFT_BY_TARGET.pop(stable_id, None)
        if raw_entry.get("primary") is True:
            EPG_OVERRIDE_PRIMARY_IDS.add(stable_id)
        else:
            EPG_OVERRIDE_PRIMARY_IDS.discard(stable_id)
        EPG_PROGRAMME_SOURCES[stable_id] = (source, source_id)
        applied[stable_id] = (source, source_id)
    if applied:
        print(
            "Overrides EPG dirigidos aplicados: "
            + ", ".join(sorted(applied))
        )
    return applied


def _epg_override_root(path: Path = EPG_MANUAL_OVERRIDES_PATH) -> ET.Element | None:
    if not path.exists():
        return None
    try:
        root = ET.fromstring(path.read_bytes())
    except (OSError, ET.ParseError) as error:
        raise ValueError(f"{path.name} no es XML valido: {error}") from error
    if root.tag != "tv":
        raise ValueError(f"{path.name} debe tener raiz <tv>")
    if not root.findall("channel"):
        raise ValueError(f"{path.name} no contiene canales")
    return root


def apply_epg_manual_overrides(
    document: bytes,
    path: Path = EPG_MANUAL_OVERRIDES_PATH,
    *,
    allowed_ids: set[str] | frozenset[str] | None = None,
) -> bytes:
    """Replace locked channel blocks after a normal EPG refresh."""
    overrides = _epg_override_root(path)
    if overrides is None:
        return document
    root = ET.fromstring(document)
    if root.tag != "tv":
        raise ValueError("la EPG generada debe tener raiz <tv>")
    channel_ids = {
        element.get("id", "").strip()
        for element in overrides.findall("channel")
        if element.get("id", "").strip()
    }
    if allowed_ids is not None:
        channel_ids.intersection_update(allowed_ids)
    # Ni un bloqueo manual puede reintroducir programación en Rwnd.
    channel_ids.discard(EPG_MAIN_LIVE_CHANNEL_ID)
    if not channel_ids:
        return document
    replacement_channels = {
        element.get("id", ""): element
        for element in overrides.findall("channel")
        if element.get("id", "") in channel_ids
    }
    current_ids = {
        element.get("id", "")
        for element in root.findall("channel")
    }
    missing = sorted(channel_ids - current_ids)
    if missing:
        raise ValueError(
            "el bloqueo manual de EPG contiene canales fuera del catalogo: "
            + ", ".join(missing)
        )
    for element in list(root.findall("channel")):
        if element.get("id", "") in channel_ids:
            root.remove(element)
    for element in list(root.findall("programme")):
        if element.get("channel", "") in channel_ids:
            root.remove(element)
    insertion_index = next(
        (
            index
            for index, element in enumerate(list(root))
            if element.tag == "programme"
        ),
        len(list(root)),
    )
    for channel_id in sorted(channel_ids):
        root.insert(insertion_index, copy.deepcopy(replacement_channels[channel_id]))
        insertion_index += 1
    for programme in overrides.findall("programme"):
        if programme.get("channel", "") in channel_ids:
            root.append(copy.deepcopy(programme))
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


# Canales en prueba que sí entran a la EPG por pedido explícito del usuario
# (2026-11-23: «No puede quedar ningún canal sin programación»). Son dos feeds
# ESPN Premium con guía de su país; siguen en prueba para no meterlos al
# mantenimiento automático de canales, pero su parrilla sí se publica.
EPG_TRIAL_GUIDE_IDS = frozenset({
    "PublicDirect.9cd6da14085f95bfe651ca1e",  # ESPN Premium Chile (GatoTV)
    "IPTVOrg.ESPNPremium.ar-HD",              # ESPN Premium Argentina (Claro)
    # Canales por feed (2026-12-24, «Agrega ambos, con nombre del feed» y «Aprovecha de ir
    # agregando la EPG considerando que ya sabes que señal es»): en prueba, con la guía de su feed.
    "PublicDirect.cb15627abb48f22217500563",  # ESPN Colombia (CO1)
    "PublicDirect.19f7e46ce171817a49592dcc",  # ESPN Norte (PA1 + GatoTV)
    "PublicDirect.ffc0253de60974af959e3220",  # ESPN 2 Colombia (CO1)
    "PublicDirect.0582fb453d77a1c7253c2c25",  # ESPN 2 Norte (PA1 + GatoTV)
    "PublicDirect.5ce4d3efe4fb7bf54c123b39",  # ESPN 5 Norte (MX1)
    "PublicDirect.48bd55e4e8ad726ad69d4bd0",  # Warner Venezuela (SV1)
    "PublicDirect.fba307b139358706f62fcd0b",  # Warner Sur (CL)
    "PublicDirect.fc8be859ae831e5b7622997d",  # Space Chile (CL)
    "PublicDirect.cd6f9610595acc7e5400a6d0",  # Space México (MX1)
    "PublicDirect.db838279440b440794d1e2a3",  # History Chile (CL)
    "PublicDirect.458bdf6e3fd3491c8bea5f6b",  # TNT Argentina (AR1)
    "PublicDirect.1f7ca5066e3a2a9977d5e43a",  # ESPN 5 Sudamérica (SV1)
    "PublicDirect.37de16a37ee2bfc0c73d77ef",  # Golden Premiere 2 (MX1)
    "PublicDirect.7725e3c80f88ed0e6f4d1fd5",  # Space Chile (CL)
    "PublicDirect.56d2612adc49c532525bb686",  # Warner Colombia (CO1)
    "PublicDirect.d6233fd95453dbb92a04ac58",  # ESPN 3 Norte (MX1)
    "PublicDirect.8d018ed794cb9fa37c64175b",  # ESPN 4 Norte (PA1)
    "PublicDirect.d9c701067e5d38cc68712079",  # HBO 2 Sur (CO1)
    "PublicDirect.bd18d55255a7773b5d6a78ca",  # Love Nature en Español (ROKU)
    "PublicDirect.e8011d31755f4f2f3f8bb82c",  # Discovery Chile (CL)
    "PublicDirect.3baff060c4b46b169d34e62e",  # Universal Premiere Sur (CLARO-GUIA)
    "PublicDirect.e536b131c61f151e76163547",  # USA Network +1 (PA1)
    "PublicDirect.a8b59c546c1a10f16dad3f74",  # HBO Chile (CL)
    "PublicDirect.4000e460fceb0d24722961a4",  # HBO Sur (UY1)
})


def main_playlist_channels() -> list[Channel]:
    """Load the sole public EPG scope: the channels published in m3u.m3u."""
    if not DEFAULT_PLAYLIST.is_file():
        raise RuntimeError(f"no existe la lista principal {DEFAULT_PLAYLIST.name}")
    channels = parse_channels(
        DEFAULT_PLAYLIST.read_text(encoding="utf-8-sig").splitlines()
    )
    if not channels:
        raise RuntimeError(f"{DEFAULT_PLAYLIST.name} no contiene canales para la EPG")
    channel_ids = [channel.tvg_id for channel in channels]
    if any(not channel_id for channel_id in channel_ids):
        raise RuntimeError(
            f"todos los canales de {DEFAULT_PLAYLIST.name} necesitan tvg-id"
        )
    if len(set(channel_ids)) != len(channel_ids):
        raise RuntimeError(f"{DEFAULT_PLAYLIST.name} contiene tvg-id duplicados")
    # Los canales en prueba se publican, pero no tienen guía ni entran a su compuerta.
    # Excepción: los dos ESPN Premium con guía de país declarada (2026-11-23).
    trial_ids = trial_m3u_ids() - EPG_TRIAL_GUIDE_IDS
    if trial_ids:
        channels = [channel for channel in channels if channel.tvg_id not in trial_ids]
        if not channels:
            raise RuntimeError(
                f"{DEFAULT_PLAYLIST.name} solo tiene canales en prueba; oficializa al menos uno"
            )
    return channels


def epg_scope_extra_channels(
    main_ids: set[str] | frozenset[str] | None = None,
    path: Path | None = None,
) -> list[Channel]:
    """Managed app-only channels that have a guide source mapped.

    La app muestra estos canales aunque no pertenezcan a ``m3u.m3u``. Se suman
    a la EPG como filas opcionales: si su fuente no entrega o no publica nada,
    la guia principal se publica igual y el pendiente queda aislado.
    """
    catalog_path = path or CHANNEL_CATALOG_PATH
    if not catalog_path.is_file():
        return []
    lines = catalog_path.read_text(encoding="utf-8-sig").splitlines()
    covered = set(main_ids or ())
    extras: list[Channel] = []
    channels = parse_channels(lines)
    # La selección vigente manda, no solo la marca del catálogo: una corrida de
    # canales borró la marca de TNT Sports 1, 2 y 4 (2026-10-01) y se quedaron sin
    # guía aunque seguían elegidos en el editor.
    try:
        selected = vibem3u_selection.reconcile_selection(
            load_vibem3u_selection(), channels, lines
        ).selected_catalog_ids
    except Exception as error:  # la EPG nunca se cae por la selección
        print(f"AVISO EPG: selección VibeM3U ilegible: {error}", file=sys.stderr)
        selected = frozenset()
    for channel in channels:
        if not channel.tvg_id or channel.tvg_id in covered:
            continue
        if channel.info_line < 0:
            continue
        if channel.tvg_id not in selected and not vibem3u_selection.selection_marker_is_managed(
            lines[channel.info_line]
        ):
            continue
        if channel.tvg_id not in EPG_PROGRAMME_SOURCES:
            continue
        covered.add(channel.tvg_id)
        extras.append(channel)
    return extras


def app_epg_alias_ids(
    catalog_lines: list[str],
    selection: vibem3u_selection.SelectionDocument,
) -> dict[str, list[str]]:
    """IDs de EPG que busca VibeM3U para cada canal TvVoo seleccionado.

    La app identifica un canal TvVoo como ``countryKey|alias@TvVoo`` y busca su
    guía con ese ID, mientras la EPG usa el ``tvg-id`` del catálogo (por ejemplo
    ``DAZNF1.es@TvVoo``). Devuelve ``{tvg-id del catálogo: [ID de la app]}`` solo
    para coincidencias confirmadas por la reconciliación de la selección.
    """
    reconciliation = vibem3u_selection.reconcile_selection(
        selection, parse_channels(catalog_lines), catalog_lines
    )
    aliases: dict[str, list[str]] = {}
    for match in reconciliation.matched:
        if match.row.provider != "tvvoo":
            continue
        app_id = f"{match.row.catalog_key}@TvVoo"
        if app_id != match.catalog_id:
            aliases.setdefault(match.catalog_id, []).append(app_id)
    return aliases


def add_app_epg_aliases(
    data: bytes,
    catalog_path: Path | None = None,
    selection_path: Path | None = None,
) -> bytes:
    """Publica la guía de cada canal TvVoo seleccionado también con el ID de la app.

    Copia el ``<channel>`` y sus ``<programme>`` del catálogo bajo el ID que usa
    VibeM3U. No inventa programación: solo duplica la guía ya asociada por
    identidad confirmada. Si la selección no se puede leer, deja la EPG igual.
    """
    try:
        catalog_lines = (catalog_path or CHANNEL_CATALOG_PATH).read_text(
            encoding="utf-8-sig"
        ).splitlines()
        selection = (
            vibem3u_selection.load_selection(selection_path)
            if selection_path is not None
            else load_vibem3u_selection()
        )
        aliases = app_epg_alias_ids(catalog_lines, selection)
    except (OSError, ValueError) as error:
        print(f"AVISO: EPG sin alias de la app: {error}", file=sys.stderr)
        return data
    if not aliases:
        return data
    root = ET.fromstring(data)
    existing_ids = {channel.get("id") for channel in root.findall("channel")}
    programmes_by_channel: dict[str, list[ET.Element]] = {}
    for programme in root.findall("programme"):
        programmes_by_channel.setdefault(programme.get("channel", ""), []).append(programme)
    changed = False
    for catalog_id, app_ids in aliases.items():
        source_channel = next(
            (item for item in root.findall("channel") if item.get("id") == catalog_id),
            None,
        )
        programmes = programmes_by_channel.get(catalog_id, [])
        if source_channel is None or not programmes:
            continue
        for app_id in app_ids:
            if app_id in existing_ids:
                continue
            alias_channel = copy.deepcopy(source_channel)
            alias_channel.set("id", app_id)
            alias_channel.set("data-app-alias-of", catalog_id)
            root.append(alias_channel)
            for programme in programmes:
                alias_programme = copy.deepcopy(programme)
                alias_programme.set("channel", app_id)
                root.append(alias_programme)
            existing_ids.add(app_id)
            changed = True
    if not changed:
        return data
    # XMLTV: todos los <channel> antes de los <programme>.
    channels = [item for item in root if item.tag == "channel"]
    others = [item for item in root if item.tag != "channel"]
    for item in list(root):
        root.remove(item)
    for item in channels + others:
        root.append(item)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def filter_epg_to_channel_ids(
    data: bytes,
    allowed_ids: set[str],
) -> tuple[bytes, bool]:
    """Remove every XMLTV channel and programme outside the public list-1 IDs."""
    root = ET.fromstring(data)
    if root.tag != "tv":
        raise ValueError("la guia publicada no contiene una raiz <tv>")
    changed = root.get("data-epg-scope") != DEFAULT_PLAYLIST.name
    root.set("data-epg-scope", DEFAULT_PLAYLIST.name)
    # Los alias con el ID de la app (add_app_epg_aliases) siguen a su canal de origen.
    allowed_ids = set(allowed_ids) | {
        element.get("id", "")
        for element in root.findall("channel")
        if element.get("data-app-alias-of", "") in allowed_ids
    }
    for element in list(root.findall("channel")):
        if element.get("id", "") not in allowed_ids:
            root.remove(element)
            changed = True
    for element in list(root.findall("programme")):
        if element.get("channel", "") not in allowed_ids:
            root.remove(element)
            changed = True
    if not changed:
        return data, False
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n", True


def strip_epg_filler_programmes(data: bytes) -> bytes:
    """Drop continuity placeholders so they are never recycled as real EPG.

    La guia publicada anterior se usa como respaldo de parrilla real. Si esa
    guia traia bloques tecnicos o "Programacion por confirmar", no deben
    volver a publicarse como si fueran datos de una fuente.
    """
    root = ET.fromstring(data)
    if root.tag != "tv":
        return data
    filler_titles = {
        EPG_MAIN_FALLBACK_TITLE.casefold(),
        "pendiente de guia",
    }
    filler_channels = {
        element.get("id", "")
        for element in root.findall("channel")
        if element.get("data-guide-source", "") in {"continuidad-tecnica", "pendiente"}
        or element.get("data-guide", "").strip().casefold() in filler_titles
    }
    removed = False
    for programme in list(root.findall("programme")):
        channel_id = programme.get("channel", "")
        title = (programme.findtext("title", "") or "").strip().casefold()
        if channel_id in filler_channels or title in filler_titles:
            root.remove(programme)
            removed = True
    if not removed:
        return data
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def refresh_epg(
    channels: list[Channel],
    *,
    force: bool = False,
    output_path: Path | None = None,
    parts_dir: Path | None = None,
    parts_only: bool = False,
    preserve_on_shared_failure: bool = True,
) -> dict:
    apply_epg_overrides()
    main_channels = main_playlist_channels()
    main_ids = {channel.tvg_id for channel in main_channels if channel.tvg_id}
    extra_channels = epg_scope_extra_channels(main_ids)
    extra_ids = {channel.tvg_id for channel in extra_channels if channel.tvg_id}
    l2_map = load_epg_l2_map()
    list2_channels = [
        channel
        for channel in epg_scope_channels()[0]
        if channel.tvg_id in l2_map
        and channel.tvg_id not in main_ids
        and channel.tvg_id not in extra_ids
    ]
    list2_ids = {channel.tvg_id for channel in list2_channels if channel.tvg_id}
    channels = main_channels + extra_channels + list2_channels
    output_path = output_path or EPG_PATH
    now = datetime.now(timezone.utc)
    expected_ids = main_ids | extra_ids | list2_ids
    main_minimum_future_by_channel = {
        channel_id: EPG_MAIN_MINIMUM_FUTURE for channel_id in main_ids
    }
    optional_empty_ids = EPG_ALLOWED_EMPTY_IDS | extra_ids
    print(
        f"Alcance EPG: {DEFAULT_PLAYLIST.name} ({len(main_ids)} canales) + "
        f"seleccion gestionada ({len(extra_ids)} canales opcionales) + "
        f"Lista 2 mapeada ({len(list2_ids)} canales)"
    )
    existing_status = None
    existing_data: bytes | None = None
    # Guía publicada legible aunque ya no cubra el horizonte: una corrida de
    # fuentes sueltas la usa de respaldo en vez de abortar (2026-10-12).
    readable_published: bytes | None = None
    if output_path.exists():
        try:
            existing_data = output_path.read_bytes()
            existing_data, scope_changed = filter_epg_to_channel_ids(
                existing_data, expected_ids
            )
            existing_root = ET.fromstring(existing_data)
            readable_published = existing_data
            existing_channel_ids = {
                channel.get("id", "") for channel in existing_root.findall("channel")
            }
            missing_existing_ids = set(main_ids) - existing_channel_ids
            if missing_existing_ids:
                raise ValueError(
                    "la guia publicada no contiene canales del catalogo: "
                    + ", ".join(sorted(missing_existing_ids))
                )
            _, schedule_changed = normalize_main_epg_schedule(
                existing_root,
                main_ids,
                now=now,
            )
            main_hours = str(
                int(EPG_MAIN_CONTINUITY_BUFFER.total_seconds() // 3600)
            )
            if existing_root.get("data-main-continuity-hours") != main_hours:
                existing_root.set("data-main-continuity-hours", main_hours)
                schedule_changed = True
            if scope_changed or schedule_changed:
                existing_root.set(
                    "data-epg-scope", DEFAULT_PLAYLIST.name
                )
                existing_root.set(
                    "data-continuity-policy", "technical-fill-unlisted-gaps"
                )
                ET.indent(existing_root, space="  ")
                existing_data = (
                    ET.tostring(
                        existing_root,
                        encoding="utf-8",
                        xml_declaration=True,
                    )
                    + b"\n"
                )
            existing_changed = scope_changed or schedule_changed
            existing_status = epg_status_from_xml(
                existing_data,
                expected_ids,
                now=now,
                minimum_future=EPG_NON_MAIN_MINIMUM_FUTURE,
                allow_empty_ids=optional_empty_ids,
                minimum_future_by_channel=main_minimum_future_by_channel,
            )
            main_status = validate_main_playlist_epg(
                main_channels,
                required_channels=main_channels,
                data=existing_data,
                now=now,
            )
            continuity_added: dict[str, int] = {}
            if not main_status.get("ok") or epg_coverage_gaps(
                existing_data,
                main_ids,
                now=now,
                minimum_future=EPG_MAIN_CONTINUITY_BUFFER,
            ):
                # La politica sin continuidad tecnica no extiende la guia
                # anterior: si no cubre Lista 1 se reconstruye desde fuentes.
                raise ValueError(
                    "la guia existente no cubre Lista 1 sin continuidad tecnica"
                )
                existing_status = epg_status_from_xml(
                    existing_data,
                    expected_ids,
                    now=now,
                    minimum_future=EPG_MAIN_MINIMUM_FUTURE,
                    allow_empty_ids=optional_empty_ids,
                    minimum_future_by_channel=main_minimum_future_by_channel,
                )
                existing_status["main_playlist"] = main_status
                existing_status["continuity_blocks_added"] = sum(
                    continuity_added.values()
                )
                existing_changed = True
            existing_status["main_playlist"] = main_status
            if existing_changed or continuity_added:
                temporary = output_path.with_suffix(".xml.tmp")
                temporary.write_bytes(existing_data)
                temporary.replace(output_path)
            generated_at = existing_status.get("generated_at")
            if generated_at and not force:
                age = now - datetime.fromisoformat(generated_at)
                if age < EPG_REFRESH_INTERVAL:
                    if existing_changed or continuity_added:
                        temporary = output_path.with_suffix(".xml.tmp")
                        temporary.write_bytes(existing_data)
                        temporary.replace(output_path)
                    existing_status.update({"updated": False, "reused": True})
                    return existing_status
        except Exception:
            existing_status = None

    parts = collect_epg_parts(
        channels, expected_ids, now, parts_dir=parts_dir, parts_only=parts_only
    )
    source_documents: dict[str, bytes] = {}
    source_errors: dict[str, str] = {}
    red_bull_schedules: dict[str, list[dict]] = {}
    red_bull_source_names: list[str] = []
    for part in parts.values():
        source_documents.update(part.documents)
        source_errors.update(part.errors)
        red_bull_schedules.update(part.red_bull_schedules)
        red_bull_source_names.extend(part.red_bull_source_names)

    # Solo EPGShare (fuente compartida por muchos canales) conserva la guía
    # anterior completa. Las fuentes por canal fallan solas: ese canal cae
    # a su respaldo y el resto se actualiza igual.
    blocking_source_errors = dict(parts[EPGSHARE_PART].errors) if EPGSHARE_PART in parts else {}
    if blocking_source_errors and existing_status is not None and preserve_on_shared_failure:
        if existing_data is not None and output_path.read_bytes() != existing_data:
            temporary = output_path.with_suffix(".xml.tmp")
            temporary.write_bytes(existing_data)
            temporary.replace(output_path)
        existing_status.update(
            {
                "updated": False,
                "preserved": True,
                "warning": "se conservo la guia anterior por fallos de fuente",
                "source_errors": source_errors,
            }
        )
        return existing_status

    if parts_only and readable_published is None:
        raise RuntimeError(
            "una corrida de fuentes sueltas necesita una guia publicada legible"
        )
    if not source_documents and not parts_only:
        raise RuntimeError("ninguna fuente EPG respondio correctamente")
    if existing_status is not None and existing_data is not None:
        source_documents[PUBLISHED_EPG_FALLBACK_SOURCE] = (
            strip_epg_filler_programmes(existing_data)
        )
    elif parts_only:
        # La guía anterior quedó corta (p. ej. runners detenidos): se renuevan las
        # fuentes pedidas y el resto conserva lo que ya estaba publicado.
        source_documents[PUBLISHED_EPG_FALLBACK_SOURCE] = (
            strip_epg_filler_programmes(readable_published)
        )

    generation_now = datetime.now(timezone.utc).replace(microsecond=0)
    # Failover por salud solo en la corrida real, y devolviendo el global como
    # estaba al salir (asi las pruebas unitarias no dependen de epg/estado.json).
    previous_failover = dict(EPG_FAILOVER_FAILURES)
    try:
        refresh_epg_failover_state()
        output, epg_status = build_epg(
            source_documents,
            channels,
            red_bull_schedules,
            now=generation_now,
            coverage_required_ids=main_ids,
            optional_empty_ids=extra_ids,
        )
    finally:
        EPG_FAILOVER_FAILURES.clear()
        EPG_FAILOVER_FAILURES.update(previous_failover)
    output, _ = filter_epg_to_channel_ids(output, expected_ids)
    output = add_app_epg_aliases(output)
    main_status = validate_main_playlist_epg(
        main_channels,
        required_channels=main_channels,
        data=output,
        now=generation_now,
    )
    if not main_status.get("ok"):
        # Sin continuidad tecnica, una cobertura parcial no impide publicar la
        # guia: el detalle de canales pendientes queda en el reporte.
        print(
            "AVISO: la EPG publicada no cubre de forma continua Lista 1; "
            "canales pendientes en el reporte: "
            + str(main_status.get("error", "cobertura incompleta")),
            file=sys.stderr,
        )
    epg_status["main_playlist"] = main_status
    epg_status["channels"] = len(expected_ids)
    temporary = output_path.with_suffix(".xml.tmp")
    temporary.write_bytes(output)
    temporary.replace(output_path)
    epg_status.update(
        {
            "updated": True,
            "sources": list(source_documents) + sorted(red_bull_source_names),
            "source_errors": source_errors,
        }
    )
    return epg_status


def refresh_epg_targets(
    channels: list[Channel],
    *,
    output_path: Path,
    main_target_ids: set[str] | None = None,
    optional_target_ids: set[str] | None = None,
) -> dict:
    """Refresca solo los canales de una EPG dirigida (2026-12-30).

    Antes el modo dirigido llamaba a ``refresh_epg``, que ignoraba la lista de
    canales y descargaba todas las partes para reconstruir los 122 canales de
    Lista 1; una publicación de un solo canal tardaba ~7 min. Aquí se descargan
    solo las partes de la cadena de esos canales (más los donantes de sinopsis
    Zapping y Claro) y se construyen solo esos canales. El resto de la guía
    publicada no se toca: ``targeted_update.apply_epg`` mezcla el resultado.
    """
    apply_epg_overrides()
    if not channels or any(not channel.tvg_id for channel in channels):
        raise ValueError("EPG dirigida: canales vacios")
    target_ids = {channel.tvg_id for channel in channels}
    if len(target_ids) != len(channels):
        raise ValueError("EPG dirigida: canales repetidos")
    main_ids = set(main_target_ids or ()) & target_ids
    optional_ids = (
        set(optional_target_ids or ()) | (target_ids - main_ids)
    ) & target_ids
    output_path = output_path or EPG_PATH
    if not output_path.exists():
        raise RuntimeError("no existe la EPG de trabajo para la actualizacion parcial")
    now = datetime.now(timezone.utc)
    existing_filtered, _ = filter_epg_to_channel_ids(
        output_path.read_bytes(), target_ids
    )
    needed_parts: set[str] = {ZAPPING_EPG_SOURCE, CLARO_SYNOPSIS_PART}
    for channel_id in target_ids:
        needed_parts.update(epg_channel_parts(channel_id))
    part_names = [name for name in epg_part_names() if name in needed_parts]
    print(
        f"EPG dirigida: {len(target_ids)} canal(es), {len(part_names)} parte(s): "
        + ", ".join(part_names)
    )
    parts = collect_epg_parts(
        channels,
        target_ids,
        now,
        only=needed_parts,
    )
    source_documents: dict[str, bytes] = {}
    source_errors: dict[str, str] = {}
    red_bull_schedules: dict[str, list[dict]] = {}
    red_bull_source_names: list[str] = []
    for part in parts.values():
        source_documents.update(part.documents)
        source_errors.update(part.errors)
        red_bull_schedules.update(part.red_bull_schedules)
        red_bull_source_names.extend(part.red_bull_source_names)
    if EPGSHARE_PART in parts and parts[EPGSHARE_PART].errors:
        # Misma regla que la corrida completa: si falla EPGShare, se conserva la
        # guía anterior de los canales pedidos en vez de publicar una incompleta.
        output_path.write_bytes(existing_filtered)
        return {
            "updated": False,
            "preserved": True,
            "source_errors": source_errors,
        }
    source_documents[PUBLISHED_EPG_FALLBACK_SOURCE] = strip_epg_filler_programmes(
        existing_filtered
    )
    previous_failover = dict(EPG_FAILOVER_FAILURES)
    try:
        refresh_epg_failover_state()
        output, status = build_epg(
            source_documents,
            channels,
            red_bull_schedules,
            now=now,
            coverage_required_ids=main_ids,
            optional_empty_ids=optional_ids,
        )
    finally:
        EPG_FAILOVER_FAILURES.clear()
        EPG_FAILOVER_FAILURES.update(previous_failover)
    output = add_app_epg_aliases(output)
    output_path.write_bytes(output)
    result = dict(status or {})
    result.update(
        {
            "updated": True,
            "sources": list(source_documents) + sorted(red_bull_source_names),
            "source_errors": source_errors,
        }
    )
    return result


EPG_FILLER_TITLES = frozenset({EPG_MAIN_FALLBACK_TITLE.casefold(), "pendiente de guia"})
EPG_DEFAULT_ROOT_ATTRIBUTES = {
    "generator-info-name": "lista-m3u updater",
    "source-info-name": "EPGShare01, Zapping, TecnoCentro, fuentes oficiales y relay GitHub",
}


def epg_part_for_source(source_name: str) -> str | None:
    """Parte del runner que descarga una fuente de la cadena de un canal."""
    if source_name in {source.name for source in OFFICIAL_EPG_SOURCES}:
        return source_name
    if source_name in EPG_SOURCES:
        return EPGSHARE_PART
    if source_name in FAST_EPG_SOURCES:
        return FAST_EPG_PART
    if source_name in {ZAPPING_EPG_SOURCE, TECNOCENTRO_PART, UKRAINIAN_PART, CLARO_SYNOPSIS_PART,
                       CLARO_GUIDE_PART, GATOTV_PART, MITV_PART}:
        return source_name
    return None


def epg_single_source_channels(channel_ids: Iterable[str]) -> list[tuple[str, str]]:
    """Canales cuya guía depende de una sola fuente (sin contar la guía publicada anterior).

    Informativo para la alerta diaria (2026-11-29): si esa fuente se cae, el canal se queda
    sin guía. No incluye los canales sin guía por diseño (RWND, permitidos vacíos).
    """
    skip = set(EPG_ALLOWED_EMPTY_IDS) | {EPG_MAIN_LIVE_CHANNEL_ID}
    rows = []
    for channel_id in sorted(set(channel_ids) - skip):
        sources = [name for name, _ in epg_source_chain(channel_id)
                   if name != PUBLISHED_EPG_FALLBACK_SOURCE]
        if channel_id in RED_BULL_CHANNEL_LOCALES:
            sources.insert(0, RED_BULL_PART)
        if len(set(sources)) == 1:
            rows.append((channel_id, sources[0]))
    return rows


def epg_channel_parts(channel_id: str) -> set[str]:
    """Partes de las que depende la guía de un canal (su cadena de fuentes)."""
    parts = {epg_part_for_source(name) for name, _ in epg_source_chain(channel_id)}
    parts.discard(None)
    if channel_id in RED_BULL_CHANNEL_LOCALES:
        parts.add(RED_BULL_PART)
    return parts  # type: ignore[return-value]


def epg_primary_part(channel_id: str) -> str | None:
    """Parte de la fuente principal de un canal (la primera de su cadena que se descarga)."""
    if channel_id in RED_BULL_CHANNEL_LOCALES:
        return RED_BULL_PART
    for name, _ in epg_source_chain(channel_id):
        part = epg_part_for_source(name)
        if part is not None:
            return part
    return None


# Si en una corrida solo se descargó el respaldo de un canal, su guía anterior (de la
# fuente principal) se conserva mientras le queden estas horas de guía real (2026-12-27:
# de 12 h a 24 h, para que una caída de un día no deje sin guía al canal).
EPG_BACKUP_ONLY_KEEP_HORIZON = timedelta(hours=24)

# Failover por salud (2026-12-27): una parte con 3+ fallos seguidos en epg/estado.json
# baja al final de la cadena de ese canal (antes del respaldo publicado) hasta que
# vuelva a descargar bien. Lo puebla build_epg/build_epg_fragments al partir; las
# pruebas y los procesos sin estado no ven ningún cambio.
EPG_FAILOVER_MIN_FAILURES = 3
EPG_FAILOVER_FAILURES: dict[str, int] = {}


EPG_STATE_PATH = Path(__file__).with_name("epg") / "estado.json"


def load_epg_failover_failures(state_path: Path | None = None) -> dict[str, int]:
    """Lee epg/estado.json (partes y feeds) y devuelve los fallos seguidos por nombre."""
    path = state_path or EPG_STATE_PATH
    failures: dict[str, int] = {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        payload = {}
    if isinstance(payload, dict):
        for section in ("parts", "feeds"):
            for name, entry in (payload.get(section) or {}).items():
                if isinstance(entry, dict):
                    count = int(entry.get("failures", 0) or 0)
                    failures[str(name)] = max(failures.get(str(name), 0), count)
    return failures


def refresh_epg_failover_state(state_path: Path | None = None) -> dict[str, int]:
    """Carga el estado de fallos en el global (lo usa refresh_epg, con restauración)."""
    failures = load_epg_failover_failures(state_path)
    EPG_FAILOVER_FAILURES.clear()
    EPG_FAILOVER_FAILURES.update(failures)
    return failures


def epg_scope_order() -> tuple[list[str], set[str]]:
    """Ids de la EPG en el orden de Lista 1 + selección gestionada, y los de Lista 1."""
    channels, _ = epg_scope_channels()
    main_ids = {channel.tvg_id for channel in main_playlist_channels() if channel.tvg_id}
    seen: set[str] = set()
    order = []
    for channel in channels:
        if channel.tvg_id and channel.tvg_id not in seen:
            seen.add(channel.tvg_id)
            order.append(channel.tvg_id)
    return order, main_ids


def epg_root_attributes() -> dict[str, str]:
    try:
        stored = json.loads(EPG_ROOT_META_PATH.read_text(encoding="utf-8"))
        if isinstance(stored, dict) and stored:
            return {str(k): str(v) for k, v in stored.items()}
    except (OSError, ValueError):
        pass
    return dict(EPG_DEFAULT_ROOT_ATTRIBUTES)


def epg_assembled_pending(data: bytes, scope_ids: list[str], main_ids: set[str],
                          now: datetime) -> tuple[list[str], dict[str, dict]]:
    """Pendientes por canal sobre la guía unida, sin cortar nada si un canal está vacío."""
    root = ET.fromstring(data)
    filler_channels = {
        element.get("id", "")
        for element in root.findall("channel")
        if element.get("data-guide-source", "") in epg_fragments.FILLER_GUIDE_SOURCES
    }
    pending = []
    for channel_id in scope_ids:
        if channel_id in EPG_ALLOWED_EMPTY_IDS or channel_id == EPG_MAIN_LIVE_CHANNEL_ID:
            continue
        horizon = epg_required_coverage(channel_id, main_ids)
        if channel_id in filler_channels or epg_coverage_gaps(
            root, {channel_id}, now=now, minimum_future=horizon
        ):
            pending.append(channel_id)
    return pending, epg_pending_details(root, pending, now=now, main_ids=main_ids)


def assemble_epg_from_fragments(
    *,
    include_manual: bool = True,
    output_path: Path | None = None,
    now: datetime | None = None,
) -> dict:
    """Une fragmentos (y correcciones manuales) en el epg.xml que lee la app. Sin red."""
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    output_path = output_path or EPG_PATH
    scope_ids, main_ids = epg_scope_order()
    fragments = epg_fragments.read_dir(EPG_FRAGMENTS_DIR)
    manual = epg_fragments.read_dir(EPG_MANUAL_DIR) if include_manual else {}
    data, missing = epg_fragments.assemble(
        fragments,
        manual,
        scope_ids,
        root_attributes=epg_root_attributes(),
        now=now,
        past_retention=EPG_PAST_RETENTION,
    )
    if include_manual:
        data = add_app_epg_aliases(data)
    data, _ = filter_epg_to_channel_ids(data, set(scope_ids))
    data = normalize_styled_caps_in_epg(data)
    if EPG_MAIN_LIVE_CHANNEL_ID in main_ids:
        # RWND is generated even when the dispatcher only assembles existing fragments.
        root = ET.fromstring(data)
        if root.find(f"channel[@id='{EPG_MAIN_LIVE_CHANNEL_ID}']") is None:
            channel = ET.Element("channel", {
                "id": EPG_MAIN_LIVE_CHANNEL_ID,
                "data-guide-source": "rewind-continuous",
            })
            ET.SubElement(channel, "display-name").text = "RWND"
            root.insert(0, channel)
        replace_rewind_live_schedule(
            root, now=now, minimum_future=EPG_MAIN_PUBLISHED_COVERAGE + EPG_REFRESH_INTERVAL
        )
        data = ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
        missing = [channel_id for channel_id in missing if channel_id != EPG_MAIN_LIVE_CHANNEL_ID]
    if output_path == EPG_PATH:
        # Una guía por lista (2026-10-21): Lista 2 va aparte en epg-2.xml.
        write_split_epg(data)
    else:
        temporary = output_path.with_suffix(".xml.tmp")
        temporary.write_bytes(data)
        temporary.replace(output_path)
    pending, details = epg_assembled_pending(data, scope_ids, main_ids, now)
    if include_manual and output_path == EPG_PATH:
        try:
            write_epg_index(data, scope_ids, now)
        except Exception as error:  # noqa: BLE001 (el índice no bloquea la guía)
            print(f"AVISO: no se pudo escribir {EPG_INDEX_PATH.name}: {error}", file=sys.stderr)
    root = ET.fromstring(data)
    return {
        "channels": len(scope_ids),
        "programmes": len(root.findall("programme")),
        "missing_fragments": missing,
        "manual_channels": sorted(set(manual) & set(scope_ids)),
        "pending_channels": pending,
        "pending_details": details,
    }


def epg_editor_keys(scope_ids: list[str]) -> dict[str, list[str]]:
    """Claves de fila del editor (``m3u:<id>``, ``provider:<p>:<clave>``) por id de guía."""
    keys = {channel_id: [f"m3u:{channel_id}"] for channel_id in scope_ids}
    try:
        catalog_lines = CHANNEL_CATALOG_PATH.read_text(encoding="utf-8-sig").splitlines()
        reconciliation = vibem3u_selection.reconcile_selection(
            load_vibem3u_selection(), parse_channels(catalog_lines), catalog_lines
        )
        for match in reconciliation.matched:
            if match.catalog_id in keys:
                keys[match.catalog_id].append(
                    f"provider:{match.row.provider}:{match.row.catalog_key}"
                )
    except (OSError, ValueError) as error:
        print(f"AVISO: índice de guía sin filas TvVoo/Highfly: {error}", file=sys.stderr)
    return keys


def write_epg_index(data: bytes, scope_ids: list[str], now: datetime) -> None:
    root = ET.fromstring(data)
    channels = {element.get("id", ""): element for element in root.findall("channel")}
    last_stop: dict[str, datetime] = {}
    for programme in root.findall("programme"):
        try:
            stop = xmltv_datetime(programme.get("stop", ""))
        except ValueError:
            continue
        channel_id = programme.get("channel", "")
        if stop > last_stop.get(channel_id, stop - timedelta(seconds=1)):
            last_stop[channel_id] = stop
    keys = epg_editor_keys(scope_ids)
    entries = []
    for channel_id in scope_ids:
        element = channels.get(channel_id)
        entries.append({
            "id": channel_id,
            "file": epg_fragments.fragment_filename(channel_id),
            "name": (element.findtext("display-name", "") if element is not None else "") or channel_id,
            "keys": keys.get(channel_id, []),
            "guideSource": element.get("data-guide-source", "") if element is not None else "",
            "manual": element is not None and element.get("data-manual") == "true",
            "lastStop": last_stop[channel_id].astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            if channel_id in last_stop else None,
        })
    EPG_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    EPG_INDEX_PATH.write_text(json.dumps({
        "schema": 1,
        "generatedAt": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "channels": entries,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def build_epg_fragments(
    parts_dir: Path | None,
    *,
    fetched_parts: set[str] | None = None,
    now: datetime | None = None,
) -> dict:
    """Reconstruye los canales con las partes recién descargadas y guarda un fragmento por canal.

    La guía anterior de cada canal (sus fragmentos, sin correcciones manuales) es el respaldo
    de la construcción. Un canal cuya nueva guía quedó en relleno conserva su fragmento real.
    Si la construcción completa falla, no se toca ningún fragmento.
    """
    import tempfile

    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    with tempfile.TemporaryDirectory() as temporary_dir:
        base = Path(temporary_dir) / "base.xml"
        assemble_epg_from_fragments(include_manual=False, output_path=base, now=now)
        try:
            status = refresh_epg(
                epg_scope_channels()[0],
                force=True,
                output_path=base,
                parts_dir=parts_dir,
                parts_only=True,
                preserve_on_shared_failure=False,
            )
            built = base.read_bytes()
        except Exception as error:  # noqa: BLE001
            print(f"AVISO EPG: la construcción no terminó; se conservan todos los fragmentos: {error}",
                  file=sys.stderr)
            return {"built": False, "error": str(error), "changed": [], "kept": []}
    changed, kept = [], []
    old = epg_fragments.read_dir(EPG_FRAGMENTS_DIR)
    if fetched_parts is None and parts_dir is not None:
        fetched_parts = {path.name.split(".")[0] for path in parts_dir.glob("*.json.gz")}
    # Las sinopsis de Claro se donan a cualquier canal: con esa parte, todos se rehacen.
    all_channels = fetched_parts is None or CLARO_SYNOPSIS_PART in fetched_parts
    for channel_id, fragment in epg_fragments.split_epg(built).items():
        touched = all_channels or bool(epg_channel_parts(channel_id) & fetched_parts)
        if channel_id in old and not touched:
            continue  # Ninguna de sus fuentes se descargó: su fragmento no se toca.
        primary = epg_primary_part(channel_id)
        if (channel_id in old and fetched_parts is not None and primary is not None
                and primary not in fetched_parts):
            # Solo llegó un respaldo (2026-11-14, TNT: una corrida de epgshare cambió la
            # guía de Claro por la de TNT México): la guía anterior de la principal manda
            # mientras siga cubriendo el futuro.
            real_stop = epg_fragments.real_future_stop(old[channel_id], now, EPG_FILLER_TITLES)
            if real_stop is not None and real_stop >= now + EPG_BACKUP_ONLY_KEEP_HORIZON:
                kept.append(channel_id)
                continue
        if epg_fragments.should_replace(old.get(channel_id), fragment, now, EPG_FILLER_TITLES):
            if epg_fragments.write_fragment(EPG_FRAGMENTS_DIR, channel_id, fragment):
                changed.append(channel_id)
        else:
            kept.append(channel_id)
    attributes = {
        key: value
        for key, value in ET.fromstring(built).attrib.items()
        if key not in {"data-generated-at"}
    }
    EPG_ROOT_META_PATH.parent.mkdir(parents=True, exist_ok=True)
    EPG_ROOT_META_PATH.write_text(json.dumps(attributes, indent=2, ensure_ascii=False) + "\n",
                                  encoding="utf-8")
    return {"built": True, "changed": changed, "kept": kept,
            "source_errors": status.get("source_errors", {})}


def write_epg_pending(pending_channels: list[str], details: dict) -> None:
    try:
        EPG_PENDING_PATH.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    # «channels» lo usa run_epg_6h.py para reintentar; «details»
                    # distingue sin guía, guía corta y huecos.
                    "channels": pending_channels,
                    "details": details or {},
                },
                indent=2,
                ensure_ascii=True,
            )
            + "\n",
            encoding="utf-8",
        )
    except OSError as error:
        print(f"AVISO: no se pudo escribir {EPG_PENDING_PATH.name}: {error}", file=sys.stderr)


def report_epg_pending(pending_channels: list[str], details: dict) -> None:
    labels = {"sin-guia": "sin guía", "guia-corta": "guía corta", "hueco": "con huecos"}
    for kind, label in labels.items():
        ids = [
            f"{channel_id} ({details[channel_id]['futureHours']} h de "
            f"{details[channel_id]['requiredHours']} h)"
            for channel_id in pending_channels
            if details.get(channel_id, {}).get("kind") == kind
        ]
        if ids:
            print(f"  [EPG-PENDIENTE] {label}: " + ", ".join(ids), file=sys.stderr)


def check_channel(
    channel: Channel,
    attempts: int | None = None,
    *,
    allow_ci_geo_block: bool = False,
) -> CheckResult:
    if urlparse(channel.url).scheme == "vibem3u":
        return CheckResult(channel.name, channel.url, False, "referencia interna inválida")
    if has_tvvoo_reference_scheme(channel):
        valid = is_tvvoo_reference(channel)
        return CheckResult(
            channel.name,
            channel.url,
            valid,
            "referencia TvVoo conservada; sin sondeo HLS"
            if valid
            else "referencia TvVoo invalida; sin sondeo",
        )
    if resolver_engine_for(channel) == "highfly":
        # 2026-12-13: el runner ya no pregunta a Highfly. La app consulta la señal con el
        # código de la TV al abrir el canal y, si no hay, pasa al respaldo; preguntar desde
        # GitHub solo exponía el código (Highfly lo bloqueó). Se valida solo la forma.
        valid = is_highfly_leaf_url(channel.url)
        return CheckResult(
            channel.name,
            channel.url,
            valid,
            "enlace Highfly conservado; la app lo resuelve al reproducir"
            if valid
            else "enlace Highfly con forma inválida; sin sondeo",
        )
    policy = channel_check_policy(channel)
    allow_scoped_expired_cert = resolver_engine_for(channel) == "tvvoo"
    attempt_count = max(1, attempts if attempts is not None else policy.attempts)
    last_error = "respuesta desconocida"
    for attempt in range(attempt_count):
        try:
            status, body, final_url = fetch_channel_bytes(
                channel.url,
                request_headers(channel.name),
                timeout=policy.playlist_timeout,
                allow_scoped_expired_cert=allow_scoped_expired_cert,
            )
            text = body.decode("utf-8", "replace").lstrip("\ufeff\r\n ")
            if status == 200 and channel.stream_format == "dash":
                dash_ok, dash_detail = check_dash_first_segments(
                    channel.url,
                    request_headers(channel.name),
                    initial_body=body,
                    initial_final_url=final_url,
                    request_timeout=policy.playlist_timeout,
                    segment_timeout=policy.segment_timeout,
                )
                if dash_ok:
                    detail = f"manifiesto DASH valido; {dash_detail}"
                    return CheckResult(channel.name, channel.url, True, detail)
                last_error = dash_detail
            elif status == 200 and text.startswith("#EXTM3U"):
                detail = "playlist HLS valida"
                if final_url != channel.url:
                    detail += " (con redireccion)"
                if (
                    channel.name in SEGMENT_CHECK_CHANNELS
                    or is_direct_probe(channel)
                    or is_tvvoo_ar_channel(channel)
                ):
                    segment_ok, segment_detail = check_hls_first_segment(
                        channel.url,
                        request_headers(channel.name),
                        initial_body=body,
                        initial_final_url=final_url,
                        request_timeout=policy.playlist_timeout,
                        segment_timeout=policy.segment_timeout,
                        allow_scoped_expired_cert=allow_scoped_expired_cert,
                    )
                    if not segment_ok:
                        if (
                            allow_ci_geo_block
                            and channel.name in CI_GEO_RESTRICTED_CHANNELS
                            and "segmento HTTP 403" in segment_detail
                        ):
                            return CheckResult(
                                channel.name,
                                channel.url,
                                True,
                                "reproduccion limitada fuera de Chile (segmento HTTP 403)",
                            )
                        last_error = segment_detail
                        if attempt + 1 < attempt_count:
                            time.sleep(policy.retry_delay)
                            continue
                        return CheckResult(channel.name, channel.url, False, last_error)
                    detail += f"; {segment_detail}"
                return CheckResult(channel.name, channel.url, True, detail)
            last_error = f"HTTP {status}, contenido no reconocido"
        except urllib.error.HTTPError as error:
            geo_error_codes = {403}
            if channel.name in APP_HANDLED_CHANNELS:
                geo_error_codes.add(401)
            app_managed_master = (
                channel.name in APP_HANDLED_CHANNELS
                and "/live-stream-playlist/" in channel.url
            )
            if (
                (allow_ci_geo_block or app_managed_master)
                and channel.name in CI_GEO_RESTRICTED_CHANNELS
                and error.code in geo_error_codes
            ):
                detail = (
                    f"maestro reservado para la app; Actions no obtiene acceso "
                    f"(HTTP {error.code})"
                    if channel.name in APP_HANDLED_CHANNELS
                    else f"reproduccion limitada fuera de Chile (HTTP {error.code})"
                )
                return CheckResult(
                    channel.name,
                    channel.url,
                    True,
                    detail,
                )
            last_error = f"HTTP {error.code} {error.reason}"
        except Exception as error:  # Network and TLS failures need a compact report.
            if (
                allow_ci_geo_block
                and channel.name in APP_HANDLED_CHANNELS
                and "/live-stream-playlist/" in channel.url
                and isinstance(error, urllib.error.URLError)
            ):
                return CheckResult(
                    channel.name,
                    channel.url,
                    True,
                    "maestro conservado; Actions fuera de Chile no pudo probarlo",
                )
            last_error = f"{type(error).__name__}: {error}"
        if attempt + 1 < attempt_count:
            time.sleep(policy.retry_delay)
    return CheckResult(channel.name, channel.url, False, last_error)


def _dash_local_name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1].casefold()


def _dash_child(element: ET.Element, name: str) -> ET.Element | None:
    wanted = name.casefold()
    return next(
        (child for child in list(element) if _dash_local_name(child) == wanted),
        None,
    )


def _dash_children(element: ET.Element, name: str) -> list[ET.Element]:
    wanted = name.casefold()
    return [child for child in list(element) if _dash_local_name(child) == wanted]


def _dash_base_url(parent: str, element: ET.Element) -> str:
    value = parent
    for base_element in _dash_children(element, "BaseURL"):
        base = (base_element.text or "").strip()
        if base:
            value = urljoin(value, base)
    return value


def _dash_safe_url(value: str) -> bool:
    parsed = urlparse(value)
    return (
        parsed.scheme.casefold() == "https"
        and bool(parsed.netloc)
        and not parsed.query
        and not parsed.fragment
    )


def _dash_is_protected(root: ET.Element) -> bool:
    """Reject DRM or license signalling before any DASH candidate is published."""
    protected_names = {"contentprotection", "pssh", "laurl", "license"}
    protected_markers = (
        "widevine",
        "playready",
        "clearkey",
        "license",
        "pssh",
    )
    for element in root.iter():
        if _dash_local_name(element) in protected_names:
            return True
        for key, raw_value in element.attrib.items():
            key_text = key.casefold()
            value_text = str(raw_value).casefold()
            if key_text in {"schemeiduri", "value", "default_kid"} and any(
                marker in value_text for marker in protected_markers
            ):
                return True
    return False


def _dash_timeline_points(timeline: ET.Element) -> list[tuple[int, int]]:
    """Expand the bounded live portion of a SegmentTimeline."""
    points: list[tuple[int, int]] = []
    cursor: int | None = None
    segments = _dash_children(timeline, "S")
    for index, segment in enumerate(segments):
        duration_raw = segment.attrib.get("d")
        if not duration_raw:
            continue
        duration = int(duration_raw)
        start_raw = segment.attrib.get("t")
        start = int(start_raw) if start_raw is not None else cursor
        if start is None:
            start = 0
        repeat = int(segment.attrib.get("r", "0"))
        if repeat < 0:
            next_explicit = next(
                (
                    int(candidate.attrib["t"])
                    for candidate in segments[index + 1 :]
                    if "t" in candidate.attrib
                ),
                None,
            )
            if next_explicit is not None and next_explicit > start:
                repeat = max(0, (next_explicit - start) // duration - 1)
            else:
                # A live MPD can leave r=-1 open-ended. Four recent entries
                # are enough to test the CDN without generating an unbounded
                # request set.
                repeat = 3
        for offset in range(repeat + 1):
            points.append((start + offset * duration, duration))
        cursor = start + (repeat + 1) * duration
    return points


def _dash_expand_template(
    template: str,
    *,
    representation_id: str,
    bandwidth: str,
    number: int | None = None,
    time_value: int | None = None,
) -> str:
    values = {
        "RepresentationID": representation_id,
        "Bandwidth": bandwidth,
        "Number": "" if number is None else str(number),
        "Time": "" if time_value is None else str(time_value),
    }

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        width = match.group(2)
        value = values[name]
        if width and value.isdigit():
            value = value.zfill(int(width))
        return value

    return re.sub(r"\$(RepresentationID|Bandwidth|Number|Time)(?:%0(\d+)d)?\$", replace, template)


def _dash_track_urls(
    *,
    adaptation: ET.Element,
    representation: ET.Element,
    base_url: str,
) -> tuple[str | None, list[str]]:
    adaptation_template = _dash_child(adaptation, "SegmentTemplate")
    representation_template = _dash_child(representation, "SegmentTemplate")
    template = representation_template or adaptation_template
    if template is not None:
        attributes = dict(adaptation_template.attrib if adaptation_template is not None else {})
        attributes.update(template.attrib)
        representation_id = representation.attrib.get("id", "")
        bandwidth = representation.attrib.get("bandwidth", "0")
        initialization = attributes.get("initialization")
        init_url = (
            urljoin(
                base_url,
                _dash_expand_template(
                    initialization or "",
                    representation_id=representation_id,
                    bandwidth=bandwidth,
                ),
            )
            if initialization
            else None
        )
        timeline = _dash_child(template, "SegmentTimeline")
        media_template = attributes.get("media")
        media_urls: list[str] = []
        if timeline is not None and media_template:
            points = _dash_timeline_points(timeline)
            for time_value, _ in points[-3:]:
                media_urls.append(
                    urljoin(
                        base_url,
                        _dash_expand_template(
                            media_template,
                            representation_id=representation_id,
                            bandwidth=bandwidth,
                            time_value=time_value,
                        ),
                    )
                )
        elif media_template and "$Number$" in media_template:
            start_number = int(attributes.get("startNumber", "1"))
            for number in range(start_number, start_number + 3):
                media_urls.append(
                    urljoin(
                        base_url,
                        _dash_expand_template(
                            media_template,
                            representation_id=representation_id,
                            bandwidth=bandwidth,
                            number=number,
                        ),
                    )
                )
        return init_url, list(dict.fromkeys(media_urls))

    segment_list = _dash_child(representation, "SegmentList") or _dash_child(
        adaptation, "SegmentList"
    )
    if segment_list is not None:
        initialization_element = _dash_child(segment_list, "Initialization")
        init_url = (
            urljoin(base_url, initialization_element.attrib["sourceURL"])
            if initialization_element is not None
            and initialization_element.attrib.get("sourceURL")
            else None
        )
        media_urls = [
            urljoin(base_url, element.attrib["media"])
            for element in _dash_children(segment_list, "SegmentURL")
            if element.attrib.get("media")
        ]
        return init_url, media_urls[-3:]

    # A clear DASH MPD may expose a complete file through Representation's
    # BaseURL. It is still probed as a media object, but never as a hidden
    # license or a query-bearing session URL.
    representation_base = _dash_base_url(base_url, representation)
    if representation_base != base_url:
        return None, [representation_base]
    return None, []


def check_dash_first_segments(
    url: str,
    headers: dict[str, str],
    *,
    initial_body: bytes | None = None,
    initial_final_url: str | None = None,
    request_timeout: int = 25,
    segment_timeout: int = 25,
) -> tuple[bool, str]:
    """Validate a clear, query-free live MPD and recent media segments.

    The validator intentionally refuses DRM signalling and any query-bearing
    manifest or segment URL. It proves at least one video representation and,
    when advertised, one audio representation by fetching initialization and
    recent media fragments. It is deliberately independent of HLS validation.
    """
    try:
        if initial_body is None:
            status, body, final_url = fetch_bytes(
                url,
                headers,
                timeout=request_timeout,
                limit=2_097_152,
            )
        else:
            status, body, final_url = (
                200,
                initial_body,
                initial_final_url or url,
            )
        if status != 200:
            return False, f"manifiesto DASH HTTP {status}"
        if not _dash_safe_url(final_url):
            return False, "DASH rechazado: URL del manifiesto no es HTTPS estable"
        try:
            root = ET.fromstring(body)
        except (ET.ParseError, UnicodeDecodeError) as error:
            return False, f"MPD XML invalido: {error}"
        if _dash_local_name(root) != "mpd":
            return False, "respuesta DASH sin elemento MPD"
        if _dash_is_protected(root):
            return False, "DASH rechazado: MPD anuncia DRM o licencia"

        mpd_base = _dash_base_url(final_url, root)
        if not _dash_safe_url(mpd_base):
            return False, "DASH rechazado: BaseURL no es HTTPS estable"
        periods = _dash_children(root, "Period")
        if not periods:
            return False, "MPD sin Period"
        video_tracks: list[tuple[int, int, int, str | None, list[str]]] = []
        audio_tracks: list[tuple[int, int, int, str | None, list[str]]] = []
        for period in periods[:1]:
            period_base = _dash_base_url(mpd_base, period)
            for adaptation in _dash_children(period, "AdaptationSet"):
                adaptation_base = _dash_base_url(period_base, adaptation)
                mime = adaptation.attrib.get("mimeType", "").casefold()
                content_type = adaptation.attrib.get("contentType", "").casefold()
                kind = "video" if content_type == "video" or mime.startswith("video/") else (
                    "audio" if content_type == "audio" or mime.startswith("audio/") else ""
                )
                if not kind:
                    continue
                representations = _dash_children(adaptation, "Representation")
                for representation in representations:
                    representation_base = _dash_base_url(adaptation_base, representation)
                    init_url, media_urls = _dash_track_urls(
                        adaptation=adaptation,
                        representation=representation,
                        base_url=representation_base,
                    )
                    if not init_url and not media_urls:
                        continue
                    if any(not _dash_safe_url(candidate) for candidate in [
                        candidate for candidate in [init_url, *media_urls] if candidate
                    ]):
                        return False, "DASH rechazado: segmento con query o URL no HTTPS"
                    score = (
                        int(representation.attrib.get("height", "0") or 0),
                        int(representation.attrib.get("width", "0") or 0),
                        int(representation.attrib.get("bandwidth", "0") or 0),
                        init_url,
                        media_urls,
                    )
                    (video_tracks if kind == "video" else audio_tracks).append(score)
        if not video_tracks:
            return False, "MPD sin representación de video utilizable"

        def probe_track(track: tuple[int, int, int, str | None, list[str]], label: str) -> tuple[bool, str]:
            height, width, _, init_url, media_urls = track
            candidates = [candidate for candidate in [init_url, *media_urls[-3:]] if candidate]
            if not candidates:
                return False, f"DASH {label} sin fragmentos"
            for candidate in candidates:
                try:
                    segment_status, segment_body, segment_final_url = fetch_bytes(
                        candidate,
                        headers,
                        timeout=segment_timeout,
                        limit=64,
                    )
                    if (
                        segment_status == 200
                        and segment_body
                        and _dash_safe_url(segment_final_url)
                    ):
                        continue
                    return False, f"DASH {label} HTTP {segment_status} o redireccion insegura"
                except urllib.error.HTTPError as error:
                    return False, f"DASH {label} HTTP {error.code} {error.reason}"
                except Exception as error:
                    return False, f"DASH {label} {type(error).__name__}: {error}"
            return True, f"{label} {width}x{height}" if width and height else label

        video = max(video_tracks, key=lambda item: item[:3])
        video_ok, video_detail = probe_track(video, "video")
        if not video_ok:
            return False, video_detail
        audio_detail = ""
        if audio_tracks:
            audio = max(audio_tracks, key=lambda item: item[:3])
            audio_ok, audio_detail = probe_track(audio, "audio")
            if not audio_ok:
                return False, audio_detail
        return True, "; ".join(
            part for part in (video_detail, audio_detail, "fragmentos recientes validos") if part
        )
    except urllib.error.HTTPError as error:
        return False, f"DASH HTTP {error.code} {error.reason}"
    except Exception as error:
        return False, f"DASH {type(error).__name__}: {error}"


def check_hls_first_segment(
    url: str,
    headers: dict[str, str],
    *,
    initial_body: bytes | None = None,
    initial_final_url: str | None = None,
    depth: int = 0,
    request_timeout: int = 25,
    segment_timeout: int = 25,
    allow_scoped_expired_cert: bool = False,
) -> tuple[bool, str]:
    """Confirm that an HLS master or media playlist delivers a live segment."""
    if depth > 3:
        return False, "playlist HLS con demasiados niveles"
    try:
        if initial_body is None:
            status, body, final_url = fetch_bytes(
                url,
                headers,
                timeout=request_timeout,
                limit=1_048_576,
                allow_scoped_expired_cert=allow_scoped_expired_cert,
            )
        else:
            status, body, final_url = 200, initial_body, initial_final_url or url
        body = decode_highfly_playlist_body(body, final_url)
        text = body.decode("utf-8", "replace").lstrip("\ufeff\r\n ")
        if status != 200 or not text.startswith("#EXTM3U"):
            return False, f"playlist HTTP {status}, contenido no reconocido"
        lines = [line.strip() for line in text.splitlines()]
        variants: list[tuple[int, int, str]] = []
        for index, line in enumerate(lines):
            if not line.startswith("#EXT-X-STREAM-INF:") or index + 1 >= len(lines):
                continue
            child = lines[index + 1]
            if not child or child.startswith("#"):
                continue
            resolution = hls_attribute(line, "RESOLUTION") or "0x0"
            width, height = (int(value) for value in resolution.split("x", 1))
            variants.append((height, width, urljoin(final_url, child)))
        if variants:
            _, _, child_url = max(variants)
            return check_hls_first_segment(
                child_url,
                headers,
                depth=depth + 1,
                request_timeout=request_timeout,
                segment_timeout=segment_timeout,
                allow_scoped_expired_cert=allow_scoped_expired_cert,
            )
        segments = [line for line in lines if line and not line.startswith("#")]
        if not segments:
            return False, "playlist sin segmento multimedia"
        # El primer segmento de una playlist en vivo puede retirarse mientras
        # se comprueba. Probar también los más recientes evita falsos 404/502.
        candidates = list(dict.fromkeys([segments[0], *segments[-3:]]))
        last_detail = "segmento no disponible"
        for segment in candidates:
            segment_url = urljoin(final_url, segment)
            try:
                segment_status, segment_body, _ = fetch_bytes(
                    segment_url,
                    headers,
                    timeout=segment_timeout,
                    limit=64,
                    allow_scoped_expired_cert=allow_scoped_expired_cert,
                )
                if segment_status == 200 and segment_body:
                    return True, "segmento multimedia valido"
                last_detail = f"segmento HTTP {segment_status}"
            except urllib.error.HTTPError as error:
                last_detail = f"segmento HTTP {error.code} {error.reason}"
            except Exception as error:
                last_detail = f"segmento {type(error).__name__}: {error}"
        return False, last_detail
    except urllib.error.HTTPError as error:
        return False, f"segmento HTTP {error.code} {error.reason}"
    except Exception as error:
        return False, f"segmento {type(error).__name__}: {error}"


def check_logo(channel: Channel) -> LogoResult:
    if not channel.logo_url:
        if channel.group.startswith(TEST_GROUP_PREFIX):
            return LogoResult(
                channel.name,
                "",
                True,
                "entrada de prueba sin tvg-logo local; se omite sin marcar fallo",
            )
        return LogoResult(channel.name, "", False, "falta tvg-logo")
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "image/svg+xml,image/png,image/*;q=0.8,*/*;q=0.5",
    }
    try:
        local_path = None
        if channel.logo_url.startswith(LOCAL_LOGOS_PUBLIC_BASE):
            logo_name = Path(urlparse(channel.logo_url).path).name
            candidate_path = Path(__file__).with_name("logos") / logo_name
            if candidate_path.is_file():
                local_path = candidate_path
        if local_path is not None:
            status, body = 200, local_path.read_bytes()
            source_suffix = " (copia local)"
        else:
            status, body, _ = fetch_bytes(channel.logo_url, headers, limit=65_536)
            source_suffix = ""
        if status == 200 and body.startswith(b"\x89PNG\r\n\x1a\n"):
            if not png_has_transparency(body):
                return LogoResult(
                    channel.name,
                    channel.logo_url,
                    False,
                    f"PNG valido pero sin canal alfa transparente{source_suffix}",
                )
            return LogoResult(
                channel.name,
                channel.logo_url,
                True,
                f"PNG valido y transparente{source_suffix}",
            )
        if status == 200 and webp_is_valid(body):
            return LogoResult(
                channel.name,
                channel.logo_url,
                True,
                f"WebP valido{source_suffix}",
            )
        if status == 200 and jpeg_is_valid(body):
            return LogoResult(
                channel.name,
                channel.logo_url,
                True,
                f"JPEG valido{source_suffix}",
            )
        if status == 200 and svg_is_valid(body):
            return LogoResult(
                channel.name,
                channel.logo_url,
                True,
                f"SVG valido y vectorial{source_suffix}",
            )
        return LogoResult(
            channel.name,
            channel.logo_url,
            False,
            f"HTTP {status}, no es PNG ni SVG valido",
        )
    except urllib.error.HTTPError as error:
        return LogoResult(channel.name, channel.logo_url, False, f"HTTP {error.code} {error.reason}")
    except Exception as error:
        return LogoResult(channel.name, channel.logo_url, False, f"{type(error).__name__}: {error}")


def png_has_transparency(body: bytes) -> bool:
    """Check the PNG color type or tRNS chunk without requiring Pillow."""
    if len(body) < 33 or not body.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    if body[12:16] != b"IHDR":
        return False
    color_type = body[25]
    if color_type in {4, 6}:
        return True
    if color_type != 3:
        return False
    offset = 8
    while offset + 12 <= len(body):
        length = int.from_bytes(body[offset : offset + 4], "big")
        chunk_type = body[offset + 4 : offset + 8]
        end = offset + 12 + length
        if end > len(body):
            break
        if chunk_type == b"tRNS":
            return True
        if chunk_type == b"IEND":
            break
        offset = end
    return False


def jpeg_is_valid(body: bytes) -> bool:
    return len(body) >= 3 and body[:3] == b"\xff\xd8\xff"


def webp_is_valid(body: bytes) -> bool:
    return (
        len(body) >= 16
        and body[:4] == b"RIFF"
        and body[8:12] == b"WEBP"
        and body[12:16] in {b"VP8 ", b"VP8L", b"VP8X"}
    )


def svg_is_valid(body: bytes) -> bool:
    try:
        root = ET.fromstring(body)
    except (ET.ParseError, UnicodeDecodeError):
        return False
    return root.tag.rsplit("}", 1)[-1].lower() == "svg"


def verify_logos(channels: list[Channel]) -> list[LogoResult]:
    results: dict[str, LogoResult] = {}
    with ThreadPoolExecutor(max_workers=min(6, len(channels))) as pool:
        futures = {pool.submit(check_logo, channel): channel for channel in channels}
        for future in as_completed(futures):
            result = future.result()
            results[result.channel] = result
            state = "OK" if result.ok else "FALLO"
            print(f"  [{state}] Logo {result.channel}: {result.detail}")
    return [results[channel.name] for channel in channels]


def extract_hls_urls(page_text: str) -> list[str]:
    matches = re.findall(
        r"https?:\\?/\\?/[^\s\"'<>]+?\.m3u8(?:\?[^\s\"'<>]*)?",
        page_text,
        flags=re.IGNORECASE,
    )
    urls: list[str] = []
    for match in matches:
        cleaned = html.unescape(match).replace("\\/", "/")
        cleaned = re.sub(r"\\+u0026", "&", cleaned, flags=re.IGNORECASE)
        cleaned = cleaned.rstrip("\\,);]")
        alternatives = [cleaned]
        if "#" in cleaned:
            alternatives.extend(
                part for part in cleaned.split("#") if part.startswith("http")
            )
        for alternative in alternatives:
            if alternative not in urls:
                urls.append(alternative)
    return urls


def extract_official_player_urls(page_text: str) -> list[str]:
    """Find the bounded Rudo player pages embedded by an official site."""
    matches = re.findall(
        r"https?:\\?/\\?/rudo\.video/live/[A-Za-z0-9_-]+/?",
        page_text,
        flags=re.IGNORECASE,
    )
    urls: list[str] = []
    for match in matches:
        player_url = html.unescape(match).replace("\\/", "/").rstrip("/")
        if player_url not in urls:
            urls.append(player_url)
    return urls


def sanitize_official_hls_url(raw_url: str) -> str | None:
    """Return a publishable HLS URL without session material.

    Official player pages sometimes render an HLS URL with empty query
    placeholders such as ``ndvc=``. Non-empty values for those fields are
    session data and must never be copied into a public M3U. Empty transient
    fields are removed so the candidate remains comparable to the stable
    fallback URL.
    """
    cleaned = html.unescape(raw_url).replace("\\/", "/").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    if (
        (parsed.hostname or "").lower() == "rudo.video"
        and parsed.path.rstrip("/").lower() == "/rudo.m3u8"
    ):
        # Rudo's generic relay is a player-internal helper, not the channel
        # manifest extracted from the official page.
        return None
    safe_query: list[tuple[str, str]] = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        normalized_key = key.lower().replace("_", "-")
        if normalized_key in TRANSIENT_HLS_QUERY_KEYS:
            if value:
                return None
            continue
        safe_query.append((key, value))
    return parsed._replace(query=urlencode(safe_query, doseq=True)).geturl()


def discover_official_candidates(channel: Channel) -> list[str]:
    candidates: list[str] = []
    dynamic_factories = {
        "24 Horas": fresh_24horas_url,
    }
    factory = dynamic_factories.get(channel.name)
    if factory:
        try:
            candidates.append(factory())
        except Exception as error:
            print(f"  [AVISO] {channel.name}: no se pudo renovar el enlace oficial: {error}")
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
    }

    def append_candidates(page_text: str, *, from_official_player: bool) -> None:
        hint = OFFICIAL_CANDIDATE_HINTS.get(channel.name)
        for raw_candidate in extract_hls_urls(page_text):
            candidate = sanitize_official_hls_url(raw_candidate)
            if not candidate or candidate in candidates:
                continue
            if from_official_player:
                hostname = (urlparse(candidate).hostname or "").lower()
                if hostname not in OFFICIAL_PLAYER_STREAM_HOSTS:
                    continue
            elif hint is not None and not hint.search(candidate):
                continue
            candidates.append(candidate)

    player_pages: list[str] = []
    expected_player_slugs = OFFICIAL_PLAYER_SLUGS.get(channel.name)
    for page_url in OFFICIAL_STREAM_PAGES.get(channel.name, []):
        try:
            _, body, _ = fetch_bytes(page_url, headers, limit=2_097_152)
            page_text = body.decode("utf-8", "replace")
            page_host = (urlparse(page_url).hostname or "").lower()
            page_path = urlparse(page_url).path.rstrip("/").lower()
            append_candidates(
                page_text,
                from_official_player=(
                    page_host == "rudo.video" and page_path.startswith("/live/")
                ),
            )
            for player_url in extract_official_player_urls(page_text):
                player_slug = urlparse(player_url).path.rstrip("/").rsplit("/", 1)[-1].lower()
                if expected_player_slugs and player_slug not in expected_player_slugs:
                    continue
                if player_url not in player_pages:
                    player_pages.append(player_url)
        except Exception as error:
            print(f"  [AVISO] {channel.name}: no se pudo leer {page_url}: {error}")
    for player_url in player_pages:
        try:
            _, body, _ = fetch_bytes(player_url, headers, limit=1_048_576)
            append_candidates(
                body.decode("utf-8", "replace"),
                from_official_player=True,
            )
        except Exception as error:
            print(f"  [AVISO] {channel.name}: no se pudo leer {player_url}: {error}")
    # Solo despues de consultar las paginas oficiales se prueban los respaldos
    # conocidos. Pueden ser CDNs del proveedor o retransmisores comunitarios.
    candidates.extend(KNOWN_STREAM_FALLBACKS.get(channel.name, []))
    return list(dict.fromkeys(candidate for candidate in candidates if candidate != channel.url))


def hls_max_resolution(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    depth: int = 0,
) -> tuple[int, int]:
    """Read the highest advertised HLS resolution without retaining media data."""
    if depth > 3:
        return (0, 0)
    request_headers_value = headers or {
        "User-Agent": PLAYER_USER_AGENT,
        "Accept": "*/*",
    }
    try:
        status, body, final_url = fetch_bytes(
            url,
            request_headers_value,
            timeout=25,
            limit=1_048_576,
        )
    except Exception:
        return (0, 0)
    if status != 200:
        return (0, 0)
    body = decode_highfly_playlist_body(body, final_url)
    text = body.decode("utf-8", "replace").lstrip("\ufeff\r\n ")
    if not text.startswith("#EXTM3U"):
        return (0, 0)
    lines = [line.strip() for line in text.splitlines()]
    variants: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        if not line.startswith("#EXT-X-STREAM-INF:") or index + 1 >= len(lines):
            continue
        resolution = hls_attribute(line, "RESOLUTION")
        child = lines[index + 1]
        if not resolution or not child or child.startswith("#"):
            continue
        try:
            width, height = (int(value) for value in resolution.split("x", 1))
        except ValueError:
            continue
        variants.append((height, width, urljoin(final_url, child)))
    if not variants:
        return (0, 0)
    best_height, best_width, best_child = max(variants)
    child_height, child_width = hls_max_resolution(
        best_child,
        headers=request_headers_value,
        depth=depth + 1,
    )
    if (child_height, child_width) > (best_height, best_width):
        return (child_width, child_height)
    return (best_width, best_height)


def upgrade_official_quality(
    lines: list[str],
    channels: list[Channel],
    results_by_name: dict[str, CheckResult],
    *,
    allow_ci_geo_block: bool,
    protected_channel_ids: set[str] | frozenset[str] = frozenset(),
) -> list[str]:
    """Adopt only a verified, strictly higher-quality official HLS candidate."""
    upgraded: list[str] = []
    for channel in channels:
        if channel.tvg_id in protected_channel_ids:
            continue
        if channel.name not in OFFICIAL_QUALITY_UPGRADE_CHANNELS:
            continue
        current_result = results_by_name.get(channel.name)
        if not current_result or not current_result.ok:
            continue
        current_width, current_height = hls_max_resolution(
            channel.url,
            headers=request_headers(channel.name),
        )
        current_quality = (current_height, current_width)
        if current_quality == (0, 0):
            print(
                f"  [AVISO] {channel.name}: no se pudo determinar la resolucion actual; "
                "no se intenta degradar ni sustituir"
            )
            continue
        print(
            f"  [CALIDAD] {channel.name}: actual {current_width}x{current_height}; "
            "buscando solo una mejora oficial"
        )
        for candidate_url in discover_official_candidates(channel):
            hostname = (urlparse(candidate_url).hostname or "").lower()
            if hostname not in OFFICIAL_PLAYER_STREAM_HOSTS:
                continue
            candidate = Channel(
                channel.name,
                candidate_url,
                channel.url_line,
                channel.info_line,
                channel.logo_url,
                channel.group,
                channel.tvg_id,
                channel.display_name,
            )
            candidate_result = check_channel(
                candidate,
                allow_ci_geo_block=allow_ci_geo_block,
            )
            if not candidate_result.ok:
                continue
            candidate_width, candidate_height = hls_max_resolution(
                candidate_url,
                headers=request_headers(channel.name),
            )
            candidate_quality = (candidate_height, candidate_width)
            if candidate_quality <= current_quality:
                continue
            lines[channel.url_line] = candidate_url
            results_by_name[channel.name] = candidate_result
            upgraded.append(channel.name)
            print(
                f"  [MEJORA] {channel.name}: {current_width}x{current_height} -> "
                f"{candidate_width}x{candidate_height}; fuente oficial validada"
            )
            break
        if channel.name not in upgraded:
            print(
                f"  [OK] {channel.name}: no se encontro una mejora oficial estable; "
                "se conserva el enlace actual"
            )
    return upgraded


def repair_failed_channels(
    lines: list[str],
    channels: list[Channel],
    results: list[CheckResult],
    *,
    allow_ci_geo_block: bool,
    repaired_results: dict[str, CheckResult] | None = None,
    protected_channel_ids: set[str] | frozenset[str] = frozenset(),
) -> list[str]:
    channels_by_name = {channel.name: channel for channel in channels}
    repaired: list[str] = []
    for result in results:
        if result.ok:
            continue
        channel = channels_by_name[result.channel]
        if channel.tvg_id in protected_channel_ids:
            print(
                f"  [MANUAL] {channel.name}: se conserva el stream fijado aunque falle"
            )
            continue
        print(f"Buscando reemplazo oficial para {channel.name}")
        for candidate_url in discover_official_candidates(channel):
            candidate = Channel(
                channel.name,
                candidate_url,
                channel.url_line,
                channel.info_line,
                channel.logo_url,
                channel.group,
                channel.tvg_id,
                channel.display_name,
            )
            candidate_result = check_channel(
                candidate, allow_ci_geo_block=allow_ci_geo_block
            )
            if candidate_result.ok:
                lines[channel.url_line] = candidate_url
                repaired.append(channel.name)
                if repaired_results is not None:
                    repaired_results[channel.name] = candidate_result
                print(f"  [REPARADO] {channel.name}: enlace alternativo verificado")
                break
        if channel.name not in repaired:
            print(f"  [SIN REEMPLAZO] {channel.name}: se conserva el enlace para revision manual")
    return repaired


def fresh_24horas_url() -> str:
    html = megamedia_page_html(
        TWENTYFOUR_LIVE_PAGE,
        timeout=CHANNEL_CHECK_POLICIES["direct"].resolver_timeout,
    )
    stream_id_match = re.search(
        r'<a[^>]+class=["\'][^"\']*playertablink[^"\']*active[^"\']*["\']'
        r'[^>]+data-ms=["\']([a-zA-Z0-9]+)["\']',
        html,
        flags=re.IGNORECASE,
    )
    stream_id = stream_id_match.group(1) if stream_id_match else TWENTYFOUR_DEFAULT_ID
    return f"https://mdstrm.com/live-stream-playlist/{stream_id}.m3u8"


def fetch_highfly_manifest() -> dict:
    """Confirm the public Highfly manifest (service up) without persisting its body."""
    status, body, _ = fetch_bytes(
        HIGHFLY_PUBLIC_MANIFEST_URL,
        {
            "User-Agent": BROWSER_USER_AGENT,
            "Accept": "application/json",
        },
        timeout=CHANNEL_CHECK_POLICIES["highfly"].resolver_timeout,
        limit=1_048_576,
    )
    if status != 200:
        raise RuntimeError(f"manifest Highfly HTTP {status}")
    try:
        payload = json.loads(body.decode("utf-8", "replace"))
    except json.JSONDecodeError as error:
        raise ValueError(f"manifest Highfly no es JSON valido: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError("manifest Highfly no contiene un objeto JSON")
    # El manifiesto describe un addon y puede cambiar de forma; exigir solo
    # sus secciones publicas evita depender de URLs de sesion o de un esquema
    # que no controla este repositorio.
    if not any(key in payload for key in ("resources", "catalogs", "types")):
        raise ValueError("manifest Highfly no parece un manifiesto de canales")
    return payload


def highfly_stream_urls_from_payload(payload: bytes | str | dict) -> list[str]:
    """Extract playable HLS URLs, preferring the highest reported bitrate.

    Highfly currently reports the bitrate in the human-readable stream title
    (for example ``1920x1080 ... ~9.6 Mbps``), but some responses expose it as
    a numeric ``bitrate`` or ``bandwidth`` field. Unknown bitrates retain the
    provider order and are placed after streams with an explicit bitrate.
    """
    decoded: object | None = None
    if isinstance(payload, bytes):
        raw_payload = payload.decode("utf-8-sig")
    elif isinstance(payload, str):
        raw_payload = payload
    elif isinstance(payload, dict):
        decoded = payload
        raw_payload = ""
    else:
        raise ValueError("respuesta Highfly invalida")
    if raw_payload:
        if len(raw_payload.encode("utf-8")) > 1_048_576:
            raise ValueError("respuesta Highfly demasiado grande")
        decoded = json.loads(raw_payload)
    if not isinstance(decoded, dict):
        raise ValueError("respuesta Highfly no contiene un objeto")
    streams = decoded.get("streams")
    if not isinstance(streams, list):
        return []

    candidates: dict[str, tuple[int | None, int]] = {}
    for index, stream in enumerate(streams[:32]):
        if not isinstance(stream, dict):
            continue
        candidate = str(stream.get("url", "")).strip()
        parsed = urlparse(candidate)
        if (
            parsed.scheme.lower() != "https"
            or (parsed.hostname or "").lower() not in HIGHFLY_STREAM_ALLOWED_HOSTS
            or not parsed.path.lower().startswith("/m3u/")
            or not parsed.path.lower().endswith(".m3u8")
        ):
            continue
        bitrate = highfly_stream_bitrate(stream)
        previous = candidates.get(candidate)
        if previous is None or (
            bitrate is not None
            and (previous[0] is None or bitrate > previous[0])
        ):
            candidates[candidate] = (bitrate, index)

    if any(bitrate is not None for bitrate, _ in candidates.values()):
        ordered = sorted(
            candidates.items(),
            key=lambda item: (
                item[1][0] is None,
                -(item[1][0] or 0),
                item[1][1],
            ),
        )
    else:
        ordered = list(candidates.items())
    return [url for url, _ in ordered]


def highfly_stream_bitrate(stream: dict) -> int | None:
    """Return the advertised stream bitrate in bits per second, if present."""
    for key in ("bitrate", "bitrate_bps", "bandwidth", "bandwidth_bps"):
        bitrate = parse_highfly_bitrate(stream.get(key), bare_is_bps=True)
        if bitrate is not None:
            return bitrate
    for key in ("title", "name", "quality", "description"):
        bitrate = parse_highfly_bitrate(stream.get(key))
        if bitrate is not None:
            return bitrate
    return None


def parse_highfly_bitrate(value: object, *, bare_is_bps: bool = False) -> int | None:
    """Parse a Highfly bitrate value without treating resolution as bitrate."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value) if value > 0 else None
    text = str(value).strip()
    if bare_is_bps and re.fullmatch(r"\d+(?:[.,]\d+)?", text):
        return int(float(text.replace(",", ".")))
    match = HIGHFLY_BITRATE_PATTERN.search(text)
    if not match:
        return None
    amount = float(match.group("value").replace(",", "."))
    multiplier = {
        "bps": 1,
        "kbps": 1_000,
        "kbit/s": 1_000,
        "mbps": 1_000_000,
        "mbit/s": 1_000_000,
        "gbps": 1_000_000_000,
        "gbit/s": 1_000_000_000,
    }[match.group("unit").lower()]
    bitrate = int(amount * multiplier)
    return bitrate if bitrate > 0 else None


def fetch_highfly_stream_urls_for_slug(slug: str) -> list[str]:
    """Ask Highfly's current stream API for a leaf."""
    if not HIGHFLY_LEAF_ID_PATTERN.fullmatch(f"leaf:{slug}"):
        raise ValueError("slug Highfly invalido")
    status, body, final_url = fetch_bytes(
        HIGHFLY_STREAM_API_TEMPLATE.format(slug=quote(slug, safe="-_.~")),
        {
            "Accept": "application/json",
            "User-Agent": BROWSER_USER_AGENT,
        },
        timeout=CHANNEL_CHECK_POLICIES["highfly"].resolver_timeout,
        limit=1_048_576,
    )
    final_host = (urlparse(final_url).hostname or "").lower()
    if status != 200 or final_host != "sports.highfly.to":
        raise ValueError("API Highfly no respondio desde el host esperado")
    try:
        payload = json.loads(body.decode("utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError("respuesta Highfly no es JSON valido") from error
    urls = highfly_stream_urls_from_payload(payload)
    if not urls and highfly_payload_premium_locked(payload):
        raise ValueError("hoja Highfly bloqueada por Premium")
    return urls


def fresh_highfly_stream_urls(
    channel: Channel, *, manifest_verified: bool
) -> Iterable[str]:
    """Return the current Highfly leaf, with renamed or downgraded fallbacks.

    The configured leaf is tried first. When it publishes no allow-listed HLS
    candidate anymore, the remaining leaves of the same channel are tried in
    catalog order. The catalogKey, EPG and logo never change: only the volatile
    leaf reference is updated in RAM so the caller can repoint the M3U.
    """
    candidate_slugs = highfly_candidate_slugs(channel)
    if not candidate_slugs:
        raise ValueError(f"no hay slug Highfly para {channel.tvg_id or channel.name}")
    if not manifest_verified:
        raise RuntimeError("manifest Highfly no verificable en esta ejecucion")

    for candidate_slug in candidate_slugs:
        try:
            fresh_urls = fetch_highfly_stream_urls_for_slug(
                candidate_slug,
            )
        except Exception:
            continue
        if fresh_urls:
            if channel.tvg_id:
                HIGHFLY_RUNTIME_RESOLVER_CHANNELS[channel.tvg_id] = candidate_slug
            yield from fresh_urls
            return

    # Keep the old contract-compatible URL as a last resort for external
    # players. The channel checker will reject it if Highfly has no worker;
    # this must never hide the API failure or be treated as a fresh success.
    yield highfly_fallback_url(candidate_slugs[0])


def load_health_state() -> dict:
    """Read token-free health metadata used for the short validation cache."""
    try:
        state = json.loads(HEALTH_STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return state if isinstance(state, dict) else {}


def automatic_demoted_main_ids(
    health_state: dict,
    catalog_ids: set[str] | frozenset[str],
) -> frozenset[str]:
    """Return managed main-list IDs currently held in the external output.

    The public M3U is the durable output, so an automatically demoted channel
    is no longer present in ``m3u.m3u`` on the next run. This small state block
    lets the updater still recognize that the channel was originally selected
    for the main list and can be restored after a successful validation.
    """
    partition = health_state.get("automatic_partition", {})
    if not isinstance(partition, dict):
        return frozenset()
    raw_ids = partition.get("demoted_main_ids", [])
    if not isinstance(raw_ids, list):
        return frozenset()
    catalog = set(catalog_ids)
    return frozenset(
        str(channel_id)
        for channel_id in raw_ids
        if str(channel_id) in AUTO_RECOVERABLE_MAIN_CHANNEL_IDS
        and str(channel_id) in catalog
    )


def apply_automatic_main_partition(
    channels: list[Channel],
    results: list[CheckResult],
    configured_main_ids: set[str] | frozenset[str],
    health_state: dict,
) -> tuple[frozenset[str], frozenset[str], dict[str, str]]:
    """Apply the narrow automatic demotion/recovery policy.

    ``configured_main_ids`` comes from the current ``m3u.m3u``. When 13C was
    previously demoted, its ID is restored into the evaluation set from the
    token-free health state so a successful probe can promote it again. Other
    manually selected channels remain sticky and are never changed here.
    """
    catalog_ids = {
        channel.tvg_id for channel in channels if channel.tvg_id
    }
    previous_demoted = automatic_demoted_main_ids(health_state, catalog_ids)
    managed_ids = (
        (set(configured_main_ids) | set(previous_demoted))
        & set(AUTO_RECOVERABLE_MAIN_CHANNEL_IDS)
        & catalog_ids
    )
    effective_main_ids = set(configured_main_ids) | set(previous_demoted)
    demoted_ids = set(previous_demoted)
    actions: dict[str, str] = {}
    results_by_name = {result.channel: result for result in results}
    previous_channels = health_state.get("channels", {})
    if not isinstance(previous_channels, dict):
        previous_channels = {}

    for channel in channels:
        channel_id = channel.tvg_id
        if channel_id not in managed_ids:
            continue
        result = results_by_name.get(channel.name)
        old = previous_channels.get(channel_id, {})
        if not isinstance(old, dict):
            old = {}
        old_failures = int(old.get("consecutive_failures", 0) or 0)
        failures = 0 if result and result.ok else old_failures + 1

        if result and result.ok:
            effective_main_ids.add(channel_id)
            if channel_id in previous_demoted:
                actions[channel_id] = "recovered_to_main"
            demoted_ids.discard(channel_id)
            continue

        if failures >= AUTO_MAIN_DEMOTION_FAILURE_THRESHOLD:
            effective_main_ids.discard(channel_id)
            demoted_ids.add(channel_id)
            if channel_id not in previous_demoted:
                actions[channel_id] = "moved_to_external"
        elif channel_id in previous_demoted:
            # Do not oscillate back to the main output after one inconclusive
            # check. A successful validation is required for reactivation.
            effective_main_ids.discard(channel_id)
            demoted_ids.add(channel_id)

    return (
        frozenset(effective_main_ids),
        frozenset(demoted_ids),
        actions,
    )


def resolver_url_fingerprint(url: str) -> str:
    """Store only a non-reversible URL fingerprint in persistent state."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def dynamic_validation_is_fresh(
    channel: Channel,
    current_result: CheckResult,
    health_state: dict,
    *,
    now: datetime,
) -> bool:
    """Return whether a successful dynamic URL can be reused briefly.

    The fingerprint prevents a manually changed URL from inheriting the age of
    a previous one. A missing/invalid state always causes a normal renewal.
    """
    if not current_result.ok:
        return False
    resolver = resolver_engine_for(channel)
    ttl = RESOLVER_VALIDATION_TTL.get(resolver)
    if ttl is None:
        return False
    entries = health_state.get("channels", {})
    if not isinstance(entries, dict):
        return False
    entry = entries.get(channel.tvg_id or channel.name)
    if not isinstance(entry, dict):
        return False
    recorded_resolver = entry.get("resolver")
    if recorded_resolver and recorded_resolver != resolver:
        return False
    validated_at = entry.get("last_resolver_validated_at") or entry.get("last_ok_at")
    if not validated_at:
        return False
    try:
        previous = datetime.fromisoformat(str(validated_at).replace("Z", "+00:00"))
    except ValueError:
        return False
    if previous.tzinfo is None:
        previous = previous.replace(tzinfo=timezone.utc)
    age = now.astimezone(timezone.utc) - previous.astimezone(timezone.utc)
    if age < timedelta(0) or age > ttl:
        return False
    return entry.get("resolver_url_hash") == resolver_url_fingerprint(channel.url)


def _health_without_timestamps(state: dict) -> dict:
    channels = state.get("channels", {})
    return {
        **{key: value for key, value in state.items() if key not in {"updated_at", "channels"}},
        "channels": {
            key: (
                {field: item for field, item in value.items() if field not in HEALTH_TIMESTAMP_FIELDS}
                if isinstance(value, dict) else value
            )
            for key, value in (channels.items() if isinstance(channels, dict) else [])
        },
    }


def keep_unchanged_health_timestamps(previous: dict, current: dict, now: datetime) -> dict:
    """Un canal sin cambios (fuera de sus horas) conserva sus horas anteriores mientras tengan
    menos de 24 h. Así el commit solo trae los canales que cambiaron y no ~290 horas nuevas."""
    merged = {}
    for key, entry in current.items():
        old = previous.get(key) if isinstance(previous, dict) else None
        if not isinstance(entry, dict) or not isinstance(old, dict):
            merged[key] = entry
            continue
        strip = lambda value: {f: v for f, v in value.items() if f not in HEALTH_TIMESTAMP_FIELDS}
        try:
            checked = datetime.fromisoformat(str(old.get("last_checked_at", "")).replace("Z", "+00:00"))
            if checked.tzinfo is None:
                checked = checked.replace(tzinfo=timezone.utc)
            age = now.astimezone(timezone.utc) - checked.astimezone(timezone.utc)
        except ValueError:
            age = HEALTH_TIMESTAMP_REFRESH
        if strip(old) == strip(entry) and timedelta(0) <= age < HEALTH_TIMESTAMP_REFRESH:
            merged[key] = {**entry, **{f: old[f] for f in HEALTH_TIMESTAMP_FIELDS if f in old}}
        else:
            merged[key] = entry
    return merged


def health_state_needs_write(previous: dict, current: dict, now: datetime) -> bool:
    """True si cambió algo más que las horas de revisión, o si esas horas tienen ≥ 24 h.

    Conservar una hora anterior solo puede adelantar una revalidación (los TTL de resolutor
    miran ``last_resolver_validated_at``); nunca la salta.
    """
    if not previous or _health_without_timestamps(previous) != _health_without_timestamps(current):
        return True
    try:
        updated = datetime.fromisoformat(str(previous.get("updated_at", "")).replace("Z", "+00:00"))
    except ValueError:
        return True
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    age = now.astimezone(timezone.utc) - updated.astimezone(timezone.utc)
    return age < timedelta(0) or age >= HEALTH_TIMESTAMP_REFRESH


def iter_fresh_tvvoo_stream_urls(channel_name: str) -> Iterable[str]:
    """Yield current TvVoo HLS URLs lazily, without storing provider tokens."""
    resolver_ids = TVVOO_STREAM_RESOLVER_IDS.get(channel_name)
    if not resolver_ids:
        raise ValueError(f"no hay resolver TvVoo para {channel_name}")
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "application/json",
    }
    resolver_timeout = CHANNEL_CHECK_POLICIES["tvvoo"].resolver_timeout
    errors: list[str] = []
    yielded = False
    for resolver_id in resolver_ids:
        endpoint = f"{TVVOO_STREAM_BASE_URL}/{resolver_id}.json"
        try:
            status, body, _ = fetch_bytes(
                endpoint,
                headers,
                timeout=resolver_timeout,
                limit=131_072,
            )
            if status != 200:
                raise ValueError(f"HTTP {status}")
            payload = json.loads(body.decode("utf-8", "replace"))
            for stream in payload.get("streams", []):
                stream_url = str(stream.get("url", "")).strip()
                if not stream_url:
                    continue
                yielded = True
                parsed = urlparse(stream_url)
                # Algunos nodos HTTPS del proveedor estan entregando un
                # certificado vencido; el mismo JSON publica el mismo nodo por
                # HTTP y ese es el respaldo que se debe publicar primero. El
                # HTTPS queda como ultimo recurso: solo check_channel puede
                # aceptar su certificado vencido de forma acotada al HLS
                # TvVoo conocido.
                if parsed.scheme.lower() == "https":
                    yield parsed._replace(scheme="http").geturl()
                    yield stream_url
                else:
                    yield stream_url
        except Exception as error:
            errors.append(f"{resolver_id}: {type(error).__name__}: {error}")
    if not yielded:
        detail = "; ".join(errors) if errors else "respuesta sin streams"
        raise RuntimeError(f"TvVoo no entrego una URL para {channel_name}: {detail}")


def megamedia_page_html(page_url: str, *, timeout: int = 25) -> str:
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Referer": page_url,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
    }
    try:
        _, body, _ = fetch_bytes(
            page_url,
            headers,
            timeout=timeout,
            limit=2_097_152,
        )
    except urllib.error.URLError as error:
        reason = str(getattr(error, "reason", error)).lower()
        if "certificate verify failed" not in reason and "certificate has expired" not in reason:
            raise
        print(
            f"  {page_url}: certificado web vencido; usando excepcion TLS solo para "
            "leer su configuracion publica"
        )
        insecure_context = ssl.create_default_context()
        insecure_context.check_hostname = False
        insecure_context.verify_mode = ssl.CERT_NONE
        _, body, _ = fetch_bytes(
            page_url,
            headers,
            context=insecure_context,
            timeout=timeout,
            limit=2_097_152,
        )
    return body.decode("utf-8", "replace")


def refresh_dynamic_channel(
    channel: Channel,
    fresh_url_factory: Callable[[], str | Iterable[str]],
    *,
    running_in_ci: bool,
    current_result: CheckResult | None = None,
) -> DynamicRefreshOutcome:
    """Renew one dynamic source without mutating shared playlist lines.

    The initial parallel validation is passed in so this worker does not
    request the current URL a second time. A successful candidate is checked
    here and returned to the caller, which applies the URL serially.
    """
    if has_tvvoo_reference_scheme(channel):
        reference_result = current_result or check_channel(
            channel, allow_ci_geo_block=running_in_ci
        )
        return DynamicRefreshOutcome(
            channel=channel.name,
            resolver="tvvoo",
            accepted=is_tvvoo_reference(channel),
            changed=False,
            skipped=True,
            detail="referencia TvVoo conservada; no se renueva",
            resolved_url=channel.url,
            check_result=reference_result,
        )
    if current_result is None:
        current_result = check_channel(channel, allow_ci_geo_block=running_in_ci)
    state = "OK" if current_result.ok else "FALLO"
    print(f"  [{state}] {channel.name}: {current_result.detail}")

    fresh_candidates: Iterable[str] = ()
    try:
        fresh_result = fresh_url_factory()
        fresh_candidates = (fresh_result,) if isinstance(fresh_result, str) else fresh_result
    except Exception as error:
        print(f"  [AVISO] {channel.name}: no se pudo renovar el enlace oficial: {error}")

    seen: set[str] = set()

    def try_candidate(candidate_url: str) -> DynamicRefreshOutcome | None:
        if candidate_url == channel.url:
            if current_result.ok:
                return DynamicRefreshOutcome(
                    channel=channel.name,
                    resolver=resolver_engine_for(channel),
                    accepted=True,
                    changed=False,
                    skipped=False,
                    detail=(
                        "enlace actual validado; se conserva antes de probar "
                        "candidatos de menor prioridad"
                    ),
                    resolved_url=channel.url,
                    check_result=current_result,
                )
            return None
        if candidate_url in seen:
            return None
        seen.add(candidate_url)
        candidate = Channel(
            channel.name,
            candidate_url,
            channel.url_line,
            channel.info_line,
            channel.logo_url,
            channel.group,
            channel.tvg_id,
        )
        candidate_result = check_channel(
            candidate, allow_ci_geo_block=running_in_ci
        )
        geo_blocked = (
            running_in_ci
            and candidate_url.startswith("https://mdstrm.com/live-stream-playlist/")
            and channel.name == "TVN"
            and not candidate_result.ok
            and any(f"HTTP {status}" in candidate_result.detail for status in (401, 403))
        )
        if candidate_result.ok or geo_blocked:
            if geo_blocked:
                print(
                    f"  [GEO] {channel.name}: maestro renovado; GitHub Actions no puede "
                    "reproducirlo fuera de Chile"
                )
            else:
                print(f"  [OK] {channel.name}: enlace renovado o respaldo verificado")
            accepted_result = candidate_result
            if geo_blocked:
                accepted_result = CheckResult(
                    channel.name,
                    candidate_url,
                    True,
                    "maestro renovado; Actions no puede probar el segmento fuera de Chile",
                )
            return DynamicRefreshOutcome(
                channel=channel.name,
                resolver=resolver_engine_for(channel),
                accepted=True,
                changed=candidate_url != channel.url,
                skipped=False,
                detail="enlace dinamico renovado y validado",
                resolved_url=candidate_url,
                check_result=accepted_result,
            )
        print(f"  [AVISO] {channel.name}: candidato no usable: {candidate_result.detail}")
        return None

    try:
        for candidate_url in fresh_candidates:
            outcome = try_candidate(candidate_url)
            if outcome is not None:
                return outcome
    except Exception as error:
        print(f"  [AVISO] {channel.name}: fallo al leer candidatos renovados: {error}")

    for candidate_url in KNOWN_STREAM_FALLBACKS.get(channel.name, []):
        outcome = try_candidate(candidate_url)
        if outcome is not None:
            return outcome

    if current_result.ok:
        print(f"  [AVISO] {channel.name}: se conserva el enlace actual")
        return DynamicRefreshOutcome(
            channel=channel.name,
            resolver=resolver_engine_for(channel),
            accepted=True,
            changed=False,
            skipped=False,
            detail="enlace actual validado; no hubo candidato nuevo",
            resolved_url=channel.url,
            check_result=current_result,
        )
    else:
        print(f"  [SIN RESPALDO] {channel.name}: se conserva el enlace fallido para revision")
        return DynamicRefreshOutcome(
            channel=channel.name,
            resolver=resolver_engine_for(channel),
            accepted=False,
            changed=False,
            skipped=False,
            detail="sin candidato dinamico usable",
            check_result=current_result,
        )


def skipped_dynamic_refresh(
    channel: Channel, current_result: CheckResult
) -> DynamicRefreshOutcome:
    """Represent a short-lived cache hit without contacting the resolver."""
    print(
        f"  [CACHE] {channel.name}: enlace {resolver_engine_for(channel)} "
        "validado recientemente; no se renueva"
    )
    return DynamicRefreshOutcome(
        channel=channel.name,
        resolver=resolver_engine_for(channel),
        accepted=current_result.ok,
        changed=False,
        skipped=True,
        detail="validacion dinamica reciente reutilizada",
        resolved_url=channel.url,
        check_result=current_result,
    )


def skipped_tvvoo_reference(
    channel: Channel, current_result: CheckResult
) -> DynamicRefreshOutcome:
    """Represent an app reference that is intentionally never resolved here."""
    valid = is_tvvoo_reference(channel)
    return DynamicRefreshOutcome(
        channel=channel.name,
        resolver="tvvoo",
        accepted=valid,
        changed=False,
        skipped=True,
        detail="referencia TvVoo conservada; no se renueva",
        resolved_url=channel.url,
        check_result=current_result,
    )


def skipped_highfly_channel(
    channel: Channel, current_result: CheckResult
) -> DynamicRefreshOutcome:
    """Highfly se resuelve solo en la app: el runner no consulta su API (2026-12-13)."""
    return DynamicRefreshOutcome(
        channel=channel.name,
        resolver="highfly",
        accepted=current_result.ok,
        changed=False,
        skipped=True,
        detail="Highfly se resuelve en la app; no se consulta desde el runner",
        resolved_url=channel.url,
        check_result=current_result,
    )


def run_dynamic_refreshes(
    jobs: list[
        tuple[Channel, Callable[[], str | Iterable[str]], CheckResult]
    ],
    *,
    allow_ci_geo_block: bool,
) -> list[DynamicRefreshOutcome]:
    """Run TvVoo, Highfly and official dynamic renewals in isolated pools."""
    if not jobs:
        return []
    grouped: dict[str, list[tuple[Channel, Callable[[], str | Iterable[str]], CheckResult]]] = {}
    for job in jobs:
        grouped.setdefault(resolver_engine_for(job[0]), []).append(job)

    def run_group(
        engine: str,
        group: list[tuple[Channel, Callable[[], str | Iterable[str]], CheckResult]],
    ) -> list[DynamicRefreshOutcome]:
        workers = min(
            max(1, CHANNEL_CHECK_POLICIES.get(engine, CHANNEL_CHECK_POLICIES["direct"]).workers),
            len(group),
        )
        outcomes: list[DynamicRefreshOutcome] = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(
                    refresh_dynamic_channel,
                    channel,
                    fresh_url_factory,
                    running_in_ci=allow_ci_geo_block,
                    current_result=current_result,
                ): channel.name
                for channel, fresh_url_factory, current_result in group
            }
            for future in as_completed(futures):
                outcomes.append(future.result())
        return outcomes

    outcomes: list[DynamicRefreshOutcome] = []
    with ThreadPoolExecutor(max_workers=len(grouped)) as phase_pool:
        futures = {
            phase_pool.submit(run_group, engine, group): engine
            for engine, group in grouped.items()
        }
        for future in as_completed(futures):
            outcomes.extend(future.result())
    order = {job[0].name: index for index, job in enumerate(jobs)}
    return sorted(outcomes, key=lambda item: order.get(item.channel, len(order)))


def _verify_channel_group(
    channels: list[Channel], *, allow_ci_geo_block: bool
) -> dict[str, CheckResult]:
    if not channels:
        return {}

    by_resolver: dict[str, list[Channel]] = {}
    for channel in channels:
        by_resolver.setdefault(resolver_engine_for(channel), []).append(channel)

    def verify_resolver_group(
        resolver: str, resolver_channels: list[Channel]
    ) -> dict[str, CheckResult]:
        policy = CHANNEL_CHECK_POLICIES.get(
            resolver, CHANNEL_CHECK_POLICIES["direct"]
        )
        workers = min(policy.workers, len(resolver_channels))
        resolver_results: dict[str, CheckResult] = {}
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(
                    check_channel,
                    channel,
                    allow_ci_geo_block=allow_ci_geo_block,
                ): channel
                for channel in resolver_channels
            }
            for future in as_completed(futures):
                result = future.result()
                resolver_results[result.channel] = result
                state = "OK" if result.ok else "FALLO"
                print(f"  [{state}] {result.channel}: {result.detail}")
        return resolver_results

    # Cada lista tiene pools independientes y cada proveedor tiene su propio
    # limite: un retraso de TvVoo/Highfly no consume los workers directos.
    results: dict[str, CheckResult] = {}
    with ThreadPoolExecutor(max_workers=len(by_resolver)) as phase_pool:
        futures = {
            phase_pool.submit(verify_resolver_group, resolver, resolver_channels): resolver
            for resolver, resolver_channels in by_resolver.items()
        }
        for future in as_completed(futures):
            results.update(future.result())
    return results


def verify_all(
    channels: list[Channel], *, allow_ci_geo_block: bool = False
) -> list[CheckResult]:
    """Validate every stream in parallel while isolating the two public lists."""
    if not channels:
        return []
    groups: dict[str, list[Channel]] = {"main": [], "external": []}
    for channel in channels:
        groups.setdefault(playlist_key_for(channel), []).append(channel)

    results: dict[str, CheckResult] = {}
    active_groups = {
        name: group for name, group in groups.items() if group
    }
    with ThreadPoolExecutor(max_workers=len(active_groups)) as phase_pool:
        futures = {
            phase_pool.submit(
                _verify_channel_group,
                group,
                allow_ci_geo_block=allow_ci_geo_block,
            ): name
            for name, group in active_groups.items()
        }
        for future in as_completed(futures):
            results.update(future.result())
    return [results[channel.name] for channel in channels]


def write_report(
    channels: list[Channel],
    results: list[CheckResult],
    tvn_refreshed: bool,
    logo_results: list[LogoResult] | None = None,
    repaired_channels: list[str] | None = None,
    epg_status: dict | None = None,
    *,
    main_channel_ids: set[str] | frozenset[str],
    main_epg_status: dict | None = None,
    refreshed_channels: list[str] | None = None,
    dynamic_refresh_status: dict[str, dict] | None = None,
    automatic_partition_actions: dict[str, str] | None = None,
    automatic_demoted_main_ids: set[str] | frozenset[str] = frozenset(),
    external_channel_ids: set[str] | frozenset[str] | None = None,
    vibem3u_selection_report: dict[str, object] | None = None,
) -> dict:
    """Write a token-free run report and update persistent channel health.

    Main-list membership is manual and sticky except for the explicitly
    managed automatic 13C demotion/recovery policy. List-2 membership is the
    currently healthy subset of the external catalogue. Health changes status
    and diagnostics for every channel, while the canonical catalogue remains
    the source for URLs, resolver metadata, order and future retries. A
    systemic direct-source outage still marks the principal quality gate, but
    it does not authorize keeping stale ephemeral links in the public copy.
    """

    def safe_detail(value: str) -> str:
        sanitized = re.sub(r"https?://\S+", "[URL omitida]", value)
        sanitized = re.sub(
            r"(?i)\b(access_token|token|serverkey|signature|sig|auth)=\S+",
            r"\1=[omitido]",
            sanitized,
        )
        return sanitized[:500]

    try:
        previous_state = json.loads(HEALTH_STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(previous_state, dict):
            previous_state = {}
    except (OSError, json.JSONDecodeError):
        previous_state = {}
    previous_channels = previous_state.get("channels", {})
    if not isinstance(previous_channels, dict):
        previous_channels = {}

    generated_at = datetime.now(timezone.utc).replace(microsecond=0)
    checked_at = generated_at.isoformat().replace("+00:00", "Z")
    refreshed = set(refreshed_channels or [])
    repaired = set(repaired_channels or [])
    dynamic_status = dynamic_refresh_status or {}
    partition_actions = automatic_partition_actions or {}
    demoted_main_ids = frozenset(
        channel_id
        for channel_id in automatic_demoted_main_ids
        if channel_id in AUTO_RECOVERABLE_MAIN_CHANNEL_IDS
    )
    results_by_name = {result.channel: result for result in results}
    health_entries: list[dict] = []
    new_health_channels: dict[str, dict] = {}

    for channel in channels:
        result = results_by_name.get(channel.name)
        key = channel.tvg_id or channel.name
        old = previous_channels.get(key, {})
        if not isinstance(old, dict):
            old = {}
        old_failures = int(old.get("consecutive_failures", 0) or 0)
        attributes = resolver_attributes_for(channel)
        resolver = attributes.get("x-resolver")
        ok = bool(result and result.ok)
        failures = 0 if ok else old_failures + 1

        metadata_only = is_tvvoo_reference(channel)
        if metadata_only:
            status = "identity_only"
        elif ok:
            if old_failures:
                status = "recovered"
            elif channel.name in refreshed or channel.name in repaired:
                status = "renewed"
            else:
                status = "functional"
        else:
            status = "temporarily_unavailable"

        # Un fallo individual no cambia de lista salvo la politica explicita
        # y reversible de 13C. La proteccion sistemica se calcula mas abajo
        # unicamente con fuentes directas; los resolutores tienen enlaces
        # efimeros y pueden fallar en bloque mientras el motor sigue siendo
        # recuperable.
        blocking = False
        previous_status = str(old.get("status", "new"))
        last_ok_at = (
            checked_at
            if ok and not metadata_only
            else (None if metadata_only else old.get("last_ok_at"))
        )
        resolver_validated_at = old.get("last_resolver_validated_at")
        resolver_url_hash = old.get("resolver_url_hash")
        if resolver in DYNAMIC_RESOLVER_ENGINES and not is_tvvoo_reference(channel):
            if ok:
                resolver_validated_at = checked_at
                resolver_url_hash = resolver_url_fingerprint(channel.url)
            elif not isinstance(resolver_validated_at, str):
                resolver_validated_at = None
            elif not isinstance(resolver_url_hash, str):
                resolver_url_hash = None
        detail = safe_detail(result.detail if result else "sin resultado de validacion")
        source_host = urlparse(result.url).hostname if result and result.url else None
        playlist_key = publication_playlist_for(channel, main_channel_ids)
        automatic_partition_action = partition_actions.get(key)
        entry = {
            "id": key,
            "name": channel.display_name or channel.name,
            "tvg_id": channel.tvg_id,
            "group": channel.group,
            "playlist": playlist_key,
            "validation_playlist": playlist_key_for(channel),
            "resolver": resolver or "direct",
            "test_candidate": is_direct_probe(channel),
            "source_host": source_host,
            "status": status,
            "previous_status": previous_status,
            "status_changed": previous_status != status,
            "ok": ok,
            "identity_only": metadata_only,
            "blocking": blocking,
            "consecutive_failures": failures,
            "last_checked_at": checked_at,
            "last_ok_at": last_ok_at,
            "detail": detail,
            "automatic_partition_action": automatic_partition_action,
        }
        if resolver in DYNAMIC_RESOLVER_ENGINES:
            entry.update(
                {
                    "last_resolver_validated_at": resolver_validated_at,
                    "resolver_url_hash": resolver_url_hash,
                }
            )
        health_entries.append(entry)
        health_entry = {
            field: entry[field]
            for field in (
                "name",
                "tvg_id",
                "group",
                "playlist",
                "resolver",
                "status",
                "consecutive_failures",
                "last_checked_at",
                "last_ok_at",
                "identity_only",
            )
        }
        if resolver in DYNAMIC_RESOLVER_ENGINES:
            health_entry.update(
                {
                    "last_resolver_validated_at": resolver_validated_at,
                    "resolver_url_hash": resolver_url_hash,
                }
            )
        new_health_channels[key] = health_entry

    if MAINTENANCE_MAIN_ONLY:
        # El resto del catalogo no se valida en este alcance: su historial de
        # salud se conserva tal como estaba.
        for key, value in previous_channels.items():
            if key not in new_health_channels and isinstance(value, dict):
                new_health_channels[key] = value

    current_ids = set(new_health_channels)
    removed_channels = [
        {
            "id": key,
            "name": str(value.get("name", key)) if isinstance(value, dict) else key,
            "previous_status": (
                str(value.get("status", "unknown"))
                if isinstance(value, dict)
                else "unknown"
            ),
        }
        for key, value in previous_channels.items()
        if key not in current_ids
    ]

    new_health_channels = keep_unchanged_health_timestamps(
        previous_channels, new_health_channels, generated_at
    )
    health_state = {
        "schema": 1,
        "updated_at": checked_at,
        "failure_threshold": HEALTH_FAILURE_THRESHOLD,
        "automatic_partition": {
            "schema": 1,
            "policy": "demote_main_after_consecutive_failures",
            "failure_threshold": AUTO_MAIN_DEMOTION_FAILURE_THRESHOLD,
            "managed_main_ids": sorted(AUTO_RECOVERABLE_MAIN_CHANNEL_IDS),
            "demoted_main_ids": sorted(demoted_main_ids),
        },
        "channels": new_health_channels,
    }
    if health_state_needs_write(previous_state, health_state, generated_at):
        HEALTH_STATE_PATH.write_text(
            json.dumps(health_state, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
    else:
        print("Salud de canales: ningún estado cambió; se conservan las horas anteriores.")

    logos = logo_results or []
    main_epg = main_epg_status if main_epg_status is not None else (epg_status or {})
    direct_entries = [
        entry
        for entry in health_entries
        if entry["resolver"] == "direct" and not entry["test_candidate"]
    ]
    direct_failures = [entry for entry in direct_entries if not entry["ok"]]
    direct_probe_entries = [
        entry for entry in health_entries if entry["test_candidate"]
    ]
    direct_probe_failures = [
        entry for entry in direct_probe_entries if not entry["ok"]
    ]
    systemic_threshold = max(5, (len(direct_entries) + 3) // 4)
    systemic_direct_failure = len(direct_failures) >= systemic_threshold

    # ``playlist`` is assigned from the effective membership. Only the narrow
    # automatic 13C policy can differ from the current manual main file.
    main_entries = [entry for entry in health_entries if entry["playlist"] == "main"]
    external_entries = [
        entry for entry in health_entries if entry["playlist"] == "external"
    ]
    main_working_entries = [entry for entry in main_entries if entry["ok"]]
    external_working_entries = [entry for entry in external_entries if entry["ok"]]
    main_epg_ok = bool(main_epg.get("ok"))
    # LogoResult uses the parser's canonical channel name. Keep that lookup
    # independent from the display label, because aliases such as XITE Hits
    # can intentionally render a shorter name in the public report/M3U.
    entry_by_name = {
        channel.name: entry
        for channel, entry in zip(channels, health_entries)
    }
    main_unavailable_entries = [entry for entry in main_entries if not entry["ok"]]
    external_unavailable_entries = [
        entry for entry in external_entries if not entry["ok"]
    ]
    logo_failures_by_playlist = {"main": [], "external": []}
    for result in logos:
        if result.ok:
            continue
        entry = entry_by_name.get(result.channel)
        key = entry.get("playlist", "external") if entry else "external"
        logo_failures_by_playlist.setdefault(key, []).append(result.channel)
    main_logo_failures = sorted(logo_failures_by_playlist.get("main", []))
    external_logo_failures = sorted(logo_failures_by_playlist.get("external", []))

    # The 25% direct-source guard applies only to the principal list. An
    # outage in the external resolver pool must not hide otherwise healthy
    # direct/official channels, and the two outputs are published separately.
    if systemic_direct_failure:
        for entry in main_entries:
            if not entry["ok"]:
                entry["blocking"] = True

    main_hold_reason = None
    if systemic_direct_failure:
        main_hold_reason = "systemic_direct_failure"
    elif not main_epg_ok:
        main_hold_reason = "epg_incomplete"
    elif main_logo_failures:
        main_hold_reason = "logo_validation"
    elif not main_entries:
        main_hold_reason = "empty_manual_membership"

    # The external output is the healthy subset of the catalogue complement.
    # Failed entries stay in channel-catalog.m3u so the next run can retry and
    # reactivate them, but they must not be offered to the player meanwhile.
    external_hold_reason = None

    for entry in health_entries:
        is_main = entry["playlist"] == "main"
        if is_main and systemic_direct_failure:
            entry["published"] = None
            entry["publication_action"] = "unchanged_systemic_guard"
        elif is_main and not main_epg_ok:
            entry["published"] = False
            entry["publication_action"] = "held_missing_epg"
        elif is_main and main_logo_failures:
            entry["published"] = False
            entry["publication_action"] = "held_logo_validation"
        elif is_main:
            entry["published"] = True
            if not entry["ok"]:
                entry["publication_action"] = "retained_main_unavailable"
            elif entry["automatic_partition_action"] == "recovered_to_main":
                entry["publication_action"] = "recovered_in_main"
            else:
                entry["publication_action"] = (
                    "recovered_in_main"
                    if entry["previous_status"] in {
                        "intermittent",
                        "temporarily_unavailable",
                        "resolver_required",
                    }
                    else "published_in_main"
                )
        elif (
            external_channel_ids is not None
            and entry["tvg_id"] not in external_channel_ids
        ):
            entry["published"] = False
            entry["publication_action"] = (
                "temporarily_removed_external"
                if not entry["ok"]
                else "filtered_external_policy"
            )
        else:
            entry["published"] = True
            if entry["automatic_partition_action"] == "moved_to_external":
                entry["publication_action"] = "moved_to_external"
            else:
                entry["publication_action"] = (
                    "available_in_external"
                    if entry["ok"]
                    else "retained_external_unavailable"
                )

    blocking_failures = [entry for entry in health_entries if entry["blocking"]]
    degraded_channels = [
        entry
        for entry in health_entries
        if not entry["ok"]
        and entry["resolver"] != "direct"
    ]
    status_counts: dict[str, int] = {}
    for entry in health_entries:
        status = str(entry["status"])
        status_counts[status] = status_counts.get(status, 0) + 1
    logo_entries = [
        {
            "channel": result.channel,
            "ok": result.ok,
            "detail": safe_detail(result.detail),
        }
        for result in logos
    ]
    main_epg_types = main_epg.get("guide_types") or {}
    main_epg_covered = len(
        set(main_epg_types).intersection(
            {entry["tvg_id"] for entry in main_entries if entry["tvg_id"]}
        )
    )
    main_epg_coverage = round(
        100 * main_epg_covered / len(main_entries), 2
    ) if main_entries else 0
    main_ready = bool(
        main_entries
        and main_epg_ok
        and not main_logo_failures
        and not systemic_direct_failure
    )
    # The external output is a persistent candidate view, so an all-failed
    # resolver pool is still a valid publication.
    external_ready = True
    temporarily_moved_entries = [
        entry
        for entry in health_entries
        if entry.get("automatic_partition_action") == "moved_to_external"
    ]
    automatically_reactivated_entries = [
        entry
        for entry in health_entries
        if entry.get("automatic_partition_action") == "recovered_to_main"
    ]
    resolver_refresh_summary = {
        "attempted": sum(
            1
            for status in dynamic_status.values()
            if status.get("status") not in {"skipped_recent"}
        ),
        "skipped_recent": sum(
            1
            for status in dynamic_status.values()
            if status.get("status") == "skipped_recent"
        ),
        "changed": sum(
            1 for status in dynamic_status.values() if status.get("changed")
        ),
        "accepted": sum(
            1 for status in dynamic_status.values() if status.get("accepted")
        ),
        "failed": sum(
            1
            for status in dynamic_status.values()
            if status.get("status") == "failed"
        ),
        "by_engine": {},
    }
    for status in dynamic_status.values():
        engine = str(status.get("resolver", "unknown"))
        engine_summary = resolver_refresh_summary["by_engine"].setdefault(
            engine,
            {"attempted": 0, "skipped_recent": 0, "changed": 0, "failed": 0},
        )
        if status.get("status") == "skipped_recent":
            engine_summary["skipped_recent"] += 1
        else:
            engine_summary["attempted"] += 1
        if status.get("changed"):
            engine_summary["changed"] += 1
        if status.get("status") == "failed":
            engine_summary["failed"] += 1
    playlists = {
        "main": {
            "file": DEFAULT_PLAYLIST.name,
            "membership_mode": "manual_sticky_with_13c_auto_recovery",
            "candidate_channels": len(main_entries),
            "working_channels": len(main_working_entries),
            "active_channels": len(main_working_entries),
            "unavailable_channels": len(main_unavailable_entries),
            "disabled_channels": 0,
            "published_channels": sum(
                1
                for entry in main_entries
                if entry["published"] is True
            ),
            "epg_required": True,
            "epg_ok": main_epg_ok,
            "epg_covered_channels": main_epg_covered,
            "epg_coverage_percent": main_epg_coverage,
            "epg_programmes": main_epg.get("programmes", 0),
            "technical_guides": main_epg.get("technical_guides", []),
            "publication_ready": main_ready,
            "hold_reason": main_hold_reason,
            "logo_failures": main_logo_failures,
        },
        "external": {
            "file": EXTERNAL_PLAYLIST.name,
            "membership_mode": "catalog_complement_with_13c_auto_demotion",
            "candidate_channels": len(external_entries),
            "working_channels": len(external_working_entries),
            "active_channels": len(external_working_entries),
            "unavailable_channels": len(external_unavailable_entries),
            "disabled_channels": 0,
            "published_channels": sum(
                1
                for entry in external_entries
                if entry["published"] is True
            ),
            "filtered_channels": sum(
                1
                for entry in external_entries
                if entry.get("publication_action") == "filtered_external_policy"
            ),
            "temporarily_removed_channels": sum(
                1
                for entry in external_entries
                if entry.get("publication_action") == "temporarily_removed_external"
            ),
            "epg_required": False,
            "epg_ok": None,
            "publication_ready": external_ready,
            "hold_reason": external_hold_reason,
            "logo_failures": external_logo_failures,
        },
    }
    report = {
        "playlist": DEFAULT_PLAYLIST.name,
        "generated_at": checked_at,
        "tvn_refreshed": tvn_refreshed,
        "refreshed_channels": refreshed_channels or [],
        "resolver_refresh": resolver_refresh_summary,
        "repaired_channels": repaired_channels or [],
        "automatic_partition": {
            "policy": "demote_main_after_consecutive_failures",
            "failure_threshold": AUTO_MAIN_DEMOTION_FAILURE_THRESHOLD,
            "managed_main_ids": sorted(AUTO_RECOVERABLE_MAIN_CHANNEL_IDS),
            "demoted_main_ids": sorted(demoted_main_ids),
            "actions": partition_actions,
        },
        "vibem3u_selection": vibem3u_selection_report or {},
        "all_ok": (
            not direct_failures
            and not degraded_channels
            and all(result.ok for result in logos)
            and main_epg_ok
        ),
        "publication_ready": main_ready and external_ready,
        "playlists": playlists,
        "main_epg": main_epg,
        "summary": {
            "total_channels": len(health_entries),
            "blocking_failures": len(blocking_failures),
            "direct_failures": len(direct_failures),
            "direct_probe_candidates": len(direct_probe_entries),
            "direct_probe_failures": len(direct_probe_failures),
            "resolver_degradations": len(degraded_channels),
            "retained_main_unavailable": len(main_unavailable_entries),
            "external_available": len(external_working_entries),
            "external_unavailable": len(external_unavailable_entries),
            "external_published": sum(
                1
                for entry in external_entries
                if entry["published"] is True
            ),
            "external_temporarily_removed": sum(
                1
                for entry in external_entries
                if entry.get("publication_action") == "temporarily_removed_external"
            ),
            "systemic_direct_failure": systemic_direct_failure,
            "systemic_direct_failure_threshold": systemic_threshold,
            "published_channels": sum(
                1 for entry in health_entries if entry["published"] is True
            ),
            "active_channels": sum(1 for entry in health_entries if entry["ok"]),
            "temporarily_removed": len(temporarily_moved_entries),
            "temporarily_moved_to_external": len(temporarily_moved_entries),
            "held_channels": sum(
                1
                for entry in health_entries
                if str(entry["publication_action"]).startswith("held_")
            ),
            "reactivated": sum(
                1
                for entry in health_entries
                if entry["publication_action"] == "recovered_in_main"
            ),
            "automatic_reactivated": len(automatically_reactivated_entries),
            "main_epg_ok": main_epg_ok,
            "main_epg_coverage_percent": main_epg_coverage,
            "main_publication_ready": main_ready,
            "external_publication_ready": external_ready,
            "removed_since_previous_run": len(removed_channels),
            "resolver_refresh_attempted": resolver_refresh_summary["attempted"],
            "resolver_refresh_skipped_recent": resolver_refresh_summary[
                "skipped_recent"
            ],
            "resolver_refresh_changed": resolver_refresh_summary["changed"],
            "status_counts": status_counts,
        },
        "epg": epg_status or {},
        "channels": health_entries,
        "blocking_failures": blocking_failures,
        "direct_failures": direct_failures,
        "direct_probe_candidates": direct_probe_entries,
        "direct_probe_failures": direct_probe_failures,
        "degraded_channels": degraded_channels,
        "main_unavailable_channels": main_unavailable_entries,
        "external_unavailable_channels": external_unavailable_entries,
        "temporarily_removed": temporarily_moved_entries,
        "temporarily_moved_to_external": temporarily_moved_entries,
        "removed_channels": removed_channels,
        "logos": logo_entries,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return report


def verify_published_copy(
    url: str,
    path: Path,
    attempts: int = 4,
    *,
    expected_prefix: str = "#EXTM3U",
) -> bool:
    expected = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    separator = "&" if "?" in url else "?"
    large = expected_prefix != "#EXTM3U"
    if large:
        attempts = max(attempts, 8)
    for attempt in range(attempts):
        cache_busted = f"{url}{separator}verify={int(time.time())}-{attempt}"
        try:
            _, body, _ = fetch_bytes(
                cache_busted,
                {"User-Agent": PLAYER_USER_AGENT, "Cache-Control": "no-cache"},
                limit=134_217_728,
            )
            published = body.decode("utf-8-sig", "replace").replace("\r\n", "\n")
            if published == expected and published.startswith(expected_prefix):
                if expected_prefix == "#EXTM3U":
                    detail = f"{published.count('#EXTINF:')} canales"
                else:
                    detail = f"{published.count('<programme ')} programas"
                print(f"{path.name} publicado verificado: {detail} y contenido exacto")
                return True
            print(f"  [REINTENTO] El raw aun no coincide ({attempt + 1}/{attempts})")
        except Exception as error:
            print(f"  [REINTENTO] No se pudo leer el raw: {error}")
        if attempt + 1 < attempts:
            time.sleep(5.0 if large else 2.0)
    return False


def sync_short_playlist_aliases() -> list[Path]:
    """Keep the official one-character playlist aliases byte-for-byte current.

    Antes de copiar, cada lista canónica apunta a su guía (2026-10-21): Lista 1 a
    epg.xml y Lista 2 a epg-2.xml. Todos los escritores de listas pasan por aquí.
    """
    changed: list[Path] = []
    for canonical, alias in SHORT_PLAYLIST_ALIASES:
        if not canonical.is_file():
            raise RuntimeError(f"falta la lista canonica para el alias: {canonical.name}")
        lines = canonical.read_text(encoding="utf-8-sig").splitlines()
        url = EPG2_PUBLIC_URL if canonical == EXTERNAL_PLAYLIST else EPG_PUBLIC_URL
        if lines and ensure_playlist_epg_url(lines, url):
            canonical.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        content = canonical.read_bytes()
        if alias.is_file() and alias.read_bytes() == content:
            continue
        temporary = alias.with_name(f".{alias.name}.tmp")
        try:
            temporary.write_bytes(content)
            temporary.replace(alias)
        finally:
            if temporary.exists():
                temporary.unlink()
        changed.append(alias)
    if changed:
        print(
            "Alias cortos oficiales sincronizados: "
            + ", ".join(path.name for path in changed)
        )
    return changed


def main() -> int:
    # GitHub Actions usa UTF-8, pero algunas ejecuciones locales de Windows
    # heredan la consola ``charmap``. Un nombre con acentos no debe abortar la
    # corrida después de validar los canales; sustituir solo la salida es
    # seguro porque no altera los archivos publicados.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--playlist", type=Path, default=DEFAULT_PLAYLIST)
    parser.add_argument("--verify-published", metavar="URL")
    parser.add_argument("--verify-epg-published", metavar="URL")
    parser.add_argument(
        "--refresh-tvvoo-block",
        action="store_true",
        help="vuelve a pegar data/lista2-tvvoo-bloque.m3u al final de la Lista 2, sin red",
    )
    parser.add_argument(
        "--sync-resolver-contract",
        action="store_true",
        help="genera metadatos M3U y resolver-catalog.json sin usar la red",
    )
    parser.add_argument(
        "--validate-resolvers-only",
        action="store_true",
        help="valida el contrato M3U/catalogo sin actualizar streams ni EPG",
    )
    parser.add_argument(
        "--validate-public-lists-only",
        action="store_true",
        help="valida offline la membresia manual y la propagacion de resolutores",
    )
    parser.add_argument(
        "--validate-vibem3u-selection",
        action="store_true",
        help="valida offline la seleccion publicada por VibeM3U",
    )
    parser.add_argument(
        "--list-epg-parts",
        action="store_true",
        help="imprime en JSON las partes de la EPG que se descargan por separado",
    )
    parser.add_argument(
        "--fetch-epg-part",
        metavar="PARTE",
        help="descarga solo esa parte de la EPG en --epg-parts-dir",
    )
    parser.add_argument(
        "--epg-parts-dir",
        type=Path,
        help="carpeta de partes EPG ya descargadas (construye sin descargar)",
    )
    parser.add_argument(
        "--epg-parts-only",
        action="store_true",
        help="las partes ausentes conservan la guia publicada (corrida parcial)",
    )
    parser.add_argument(
        "--list-channel-parts",
        action="store_true",
        help="imprime en JSON los proveedores que se verifican por separado",
    )
    parser.add_argument(
        "--fetch-channel-part",
        metavar="PROVEEDOR",
        help="verifica y renueva solo ese proveedor y deja su parte en --channel-parts-dir",
    )
    parser.add_argument(
        "--channel-parts-dir",
        type=Path,
        default=Path(os.environ["M3U_CHANNEL_PARTS_DIR"])
        if os.environ.get("M3U_CHANNEL_PARTS_DIR")
        else None,
        help="carpeta de partes de canales ya verificadas (M3U_CHANNEL_PARTS_DIR)",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--refresh-epg-only",
        action="store_true",
        help="fuerza y publica solo la EPG de m3u.m3u (Lista 1)",
    )
    mode_group.add_argument(
        "--build-epg-fragments",
        action="store_true",
        help="reconstruye por canal con las partes de --epg-parts-dir y une epg.xml",
    )
    mode_group.add_argument(
        "--assemble-epg",
        action="store_true",
        help="une epg.xml desde epg/canales y epg/manual, sin consultar fuentes",
    )
    mode_group.add_argument(
        "--channels-only",
        action="store_true",
        help="actualiza solo canales, resolutores y salud; no toca la EPG",
    )
    args = parser.parse_args()
    if args.refresh_tvvoo_block:
        current = EXTERNAL_PLAYLIST.read_text(encoding="utf-8-sig").splitlines()
        EXTERNAL_PLAYLIST.write_text(
            "\n".join(with_lista2_new_block(with_tvvoo_catalog_block(current))) + "\n", encoding="utf-8", newline="\n"
        )
        sync_short_playlist_aliases()
        print(
            "Bloque TvVoo de Lista 2 actualizado"
            if TVVOO_CATALOG_BLOCK_ENABLED
            else "Bloque TvVoo de Lista 2 desactivado: se retiró de la lista publicada"
        )
        return 0

    playlist = args.playlist.resolve()
    if args.list_channel_parts:
        print(json.dumps(list(CHANNEL_PART_NAMES)))
        return 0
    channel_part = args.fetch_channel_part
    if channel_part:
        if channel_part not in CHANNEL_PART_NAMES:
            print(f"ERROR: proveedor desconocido: {channel_part}", file=sys.stderr)
            return 2
        if args.channel_parts_dir is None:
            parser.error("--fetch-channel-part requiere --channel-parts-dir")
        if args.refresh_epg_only:
            parser.error("--fetch-channel-part no se combina con --refresh-epg-only")
        # Una parte recorre la preparación y la validación del mantenimiento de
        # canales, pero se detiene antes de escribir listas o estado.
        args.channels_only = True
    channel_parts_dir = None if channel_part else args.channel_parts_dir
    if args.list_epg_parts:
        print(json.dumps(epg_part_names()))
        return 0
    if args.fetch_epg_part:
        if args.epg_parts_dir is None:
            parser.error("--fetch-epg-part requiere --epg-parts-dir")
        return fetch_epg_part_to_dir(args.fetch_epg_part, args.epg_parts_dir)
    if args.verify_published:
        return 0 if verify_published_copy(args.verify_published, playlist) else 1
    if args.verify_epg_published:
        return (
            0
            if verify_published_copy(
                args.verify_epg_published, EPG_PATH, expected_prefix="<?xml"
            )
            else 1
        )
    if args.build_epg_fragments or args.assemble_epg:
        if args.build_epg_fragments:
            built = build_epg_fragments(args.epg_parts_dir)
            print(
                f"Guía por canal: {len(built['changed'])} fragmento(s) nuevos, "
                f"{len(built['kept'])} conservado(s) por falla de su fuente"
                + ("" if built["built"] else " (construcción fallida: sin cambios)")
            )
            if built["kept"]:
                print("  [EPG] Conservan su guía anterior: " + ", ".join(sorted(built["kept"])),
                      file=sys.stderr)
        assembled = assemble_epg_from_fragments()
        write_epg_pending(assembled["pending_channels"], assembled["pending_details"])
        report_epg_pending(assembled["pending_channels"], assembled["pending_details"])
        if assembled["missing_fragments"]:
            print("  [EPG] Sin fragmento todavía: " + ", ".join(assembled["missing_fragments"]),
                  file=sys.stderr)
        print(
            f"EPG unida: {assembled['channels']} canales, {assembled['programmes']} programas; "
            f"correcciones manuales en {len(assembled['manual_channels'])} canal(es)"
        )
        return 0

    if args.refresh_epg_only:
        main_channels = main_playlist_channels()
        epg_status = refresh_epg(
            main_channels,
            force=True,
            parts_dir=args.epg_parts_dir,
            parts_only=args.epg_parts_only,
        )
        published_data = EPG_PATH.read_bytes()
        generated_at = epg_generated_at(published_data)
        main_status = validate_main_playlist_epg(
            main_channels,
            required_channels=main_channels,
            data=published_data,
            now=generated_at or datetime.now(timezone.utc),
        )
        if not main_status.get("ok"):
            # Un canal sin guia no debe impedir publicar la EPG del resto:
            # el fallo queda aislado en el reporte y la guia disponible se
            # publica igual.
            print(
                "AVISO: la EPG no cubre todos los canales de Lista 1; "
                "se publica la guia disponible y el fallo queda aislado por canal: "
                + str(main_status.get("error", "cobertura incompleta")),
                file=sys.stderr,
            )
            technical = main_status.get("technical_guides") or []
            if technical:
                print(
                    "  [EPG] Canales sin datos confiables: "
                    + ", ".join(str(value) for value in technical),
                    file=sys.stderr,
                )
        else:
            print(
                "  [OK] Compuerta EPG de m3u.m3u: cobertura para "
                f"{main_status['required_channels']} canales"
            )
        pending_channels = list(epg_status.get("pending_channels") or [])
        try:
            EPG_PENDING_PATH.write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "updated_at": datetime.now(timezone.utc)
                        .isoformat()
                        .replace("+00:00", "Z"),
                        # «channels» lo usa run_epg_6h.py para reintentar; «details»
                        # distingue sin guía, guía corta y huecos.
                        "channels": pending_channels,
                        "details": epg_status.get("pending_details") or {},
                    },
                    indent=2,
                    ensure_ascii=True,
                )
                + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            print(
                f"AVISO: no se pudo escribir {EPG_PENDING_PATH.name}: {error}",
                file=sys.stderr,
            )
        if pending_channels:
            labels = {"sin-guia": "sin guía", "guia-corta": "guía corta", "hueco": "con huecos"}
            details = epg_status.get("pending_details") or {}
            for kind, label in labels.items():
                ids = [
                    f"{channel_id} ({details[channel_id]['futureHours']} h de "
                    f"{details[channel_id]['requiredHours']} h)"
                    for channel_id in pending_channels
                    if details.get(channel_id, {}).get("kind") == kind
                ]
                if ids:
                    print(f"  [EPG-PENDIENTE] {label}: " + ", ".join(ids), file=sys.stderr)
        print(
            f"EPG actualizada: {epg_status['channels']} canales y "
            f"{epg_status['programmes']} programas; "
            f"{epg_status.get('continuity_blocks_added', 0)} bloques de continuidad"
        )
        return 0

    source_playlist = (
        CHANNEL_CATALOG_PATH
        if playlist == DEFAULT_PLAYLIST.resolve() and CHANNEL_CATALOG_PATH.exists()
        else playlist
    )
    lines = source_playlist.read_text(encoding="utf-8-sig").splitlines()
    presentation_overrides = load_presentation_overrides()
    apply_presentation_overrides(lines, source_playlist.name, presentation_overrides)
    catalogue_before_update = parse_channels(lines)
    membership_path = (
        DEFAULT_PLAYLIST
        if source_playlist == CHANNEL_CATALOG_PATH
        else playlist
    )
    configured_manual_main_ids = load_manual_main_channel_ids(
        catalogue_before_update,
        membership_path,
    )
    app_only_ids = app_only_resolver_channel_ids(catalogue_before_update)
    selection_document = load_vibem3u_selection()
    selection_reconciliation = vibem3u_selection.reconcile_selection(
        selection_document,
        catalogue_before_update,
        lines,
    )
    presentation_overrides = apply_provider_logo_overrides(
        presentation_overrides,
        selection_reconciliation,
    )
    presentation_overrides = apply_provider_name_overrides(
        presentation_overrides,
        selection_reconciliation,
    )
    presentation_overrides = apply_provider_order_overrides(
        presentation_overrides,
        selection_reconciliation,
    )
    apply_presentation_overrides(
        lines,
        source_playlist.name,
        presentation_overrides,
    )
    previous_vibem3u_ids = vibem3u_managed_main_ids(
        catalogue_before_update,
        membership_path,
    )
    # The app selection is intentionally not a public-list promotion
    # mechanism.  TvVoo/Highfly rows are resolved in VibeM3U at playback time;
    # removing them here also protects the policy if an older m3u.m3u still
    # contains a manually published dynamic row.
    manual_main_ids, excluded_m3u_ids = apply_web_direct_membership(
        configured_manual_main_ids,
        app_only_ids,
        catalogue_before_update,
        presentation_overrides,
    )
    selection_changed = False
    selection_resource_updates = 0
    if selection_document.present and source_playlist == CHANNEL_CATALOG_PATH:
        selection_changed, selection_resource_updates = apply_vibem3u_selection(
            lines,
            selection_reconciliation,
        )
    selection_report = selection_reconciliation.report()
    selection_report["previous_managed_rows"] = len(previous_vibem3u_ids)
    selection_report["app_only_resolver_ids"] = sorted(app_only_ids)
    selection_report["selection_promotes_to_main"] = False
    selection_report["resource_updates"] = selection_resource_updates
    selection_report["effective_main_ids"] = sorted(manual_main_ids)
    selection_report["excluded_m3u_ids"] = sorted(excluded_m3u_ids)
    trial_main_ids = frozenset(
        trial_m3u_ids(presentation_overrides) & set(manual_main_ids)
    )
    selection_report["trial_m3u_ids"] = sorted(trial_main_ids)
    external_disabled = external_list_disabled(presentation_overrides)
    if args.validate_vibem3u_selection:
        print(
            "Seleccion VibeM3U valida: "
            f"{len(selection_reconciliation.matched)} coincidencias, "
            f"{len(selection_reconciliation.pending)} pendientes"
        )
        for item in selection_reconciliation.pending:
            print(
                "  [PENDING] "
                f"{item['provider']}/{item['catalogKey']}: {item['reason']}"
            )
        return 0
    previous_health_state = load_health_state()
    previous_auto_demoted_main_ids = automatic_demoted_main_ids(
        previous_health_state,
        {
            channel.tvg_id
            for channel in catalogue_before_update
            if channel.tvg_id
        },
    )
    if args.validate_public_lists_only:
        validate_resolver_contract(lines)
        # Se compara contra el catálogo que escribió el runner, no contra ``lines``: este proceso
        # vuelve a consultar Highfly y, si una señal tiene varias hojas, puede elegir otra
        # (2026-11-22, TNT Sports 2: «la salida publica no adopto la URL o los metadatos»).
        written_catalog_lines = source_playlist.read_text(encoding="utf-8-sig").splitlines()
        validation_catalog_ids = set(
            stable_channel_ids(catalogue_before_update, label=CHANNEL_CATALOG_PATH.name)
        )
        validation_main_ids = frozenset(
            set(manual_main_ids)
            - (set(previous_auto_demoted_main_ids) - set(trial_main_ids))
        )
        if not validation_main_ids:
            raise ValueError("la membresia validada de m3u.m3u no puede estar vacia")
        if MAINTENANCE_MAIN_ONLY:
            validate_public_playlist_partition(
                written_catalog_lines,
                DEFAULT_PLAYLIST.read_text(encoding="utf-8-sig").splitlines(),
                [],
                validation_main_ids,
                expected_external_ids=frozenset(),
                excluded_ids=excluded_m3u_ids,
            )
            return 0
        validation_external_ids = frozenset(
            validation_catalog_ids - set(validation_main_ids) - set(excluded_m3u_ids)
        )
        validate_public_playlist_partition(
            written_catalog_lines,
            DEFAULT_PLAYLIST.read_text(encoding="utf-8-sig").splitlines(),
            EXTERNAL_PLAYLIST.read_text(encoding="utf-8-sig").splitlines(),
            validation_main_ids,
            expected_external_ids=(
                frozenset()
                if external_disabled
                else external_publication_channel_ids(
                    catalogue_before_update,
                    validation_external_ids,
                    available_ids=external_available_ids_from_health(
                        catalogue_before_update,
                        validation_external_ids,
                        previous_health_state,
                    ),
                )
            ),
            excluded_ids=excluded_m3u_ids,
        )
        return 0
    removed_channels = remove_permanently_removed_channels(
        lines,
        protected_ids=set(manual_main_ids) | set(previous_auto_demoted_main_ids),
    )
    if args.validate_resolvers_only:
        validate_resolver_contract(lines)
        return 0
    if removed_channels or selection_changed:
        source_playlist.write_text(
            "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
        )
        if removed_channels:
            print(
                "Exclusiones permanentes retiradas del catalogo: "
                + ", ".join(removed_channels)
            )
        if selection_changed:
            print(
                "Seleccion VibeM3U reconciliada: "
                f"{len(selection_reconciliation.matched)} coincidencias, "
                f"{len(selection_reconciliation.pending)} pendientes"
            )
    if args.sync_resolver_contract:
        resolver_changed = pin_resolver_metadata(lines)
        if resolver_changed or removed_channels or selection_changed:
            source_playlist.write_text(
                "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
            )
        write_resolver_catalog()
        validate_resolver_contract(lines)
        return 0

    content_order_changed = order_channels_by_content(lines)
    epg_url_changed = ensure_playlist_epg_url(lines)
    if epg_url_changed:
        source_playlist.write_text(
            "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
        )
        if epg_url_changed:
            print("Cabecera M3U enlazada a la guia EPG publicada en GitHub")
    news_order_changed = pin_news_channel_order(lines)
    preferred_logo_changed = pin_preferred_logos(lines)
    highfly_runtime_changed = False
    if any(
        channel.tvg_id in HIGHFLY_RESOLVER_CHANNELS
        for channel in parse_channels(lines)
    ):
        # Refrescar antes de escribir los metadatos evita publicar un
        # x-resolver-id nuevo junto a un fallback leaf ya retirado. El
        # catalogo solo aporta slugs allow-listed; nunca aporta tokens.
        seed_highfly_runtime_resolver_map(lines)
        refresh_highfly_runtime_catalog()
        highfly_runtime_changed = sync_highfly_runtime_fallbacks(lines)
    resolver_changed = pin_resolver_metadata(lines)
    presentation_override_changed = apply_presentation_overrides(
        lines,
        source_playlist.name,
        presentation_overrides,
    )
    stream_overrides = stream_override_urls()
    block_ids = {channel.tvg_id for channel in lista2_new_block_channels()}
    manual_stream_ids = apply_stream_overrides(
        lines,
        {key: url for key, url in stream_overrides.items() if key not in block_ids},
    )
    manual_stream_ids |= apply_stream_overrides_to_lista2_new_block(
        {key: url for key, url in stream_overrides.items() if key in block_ids}
    )
    unknown_stream_ids = sorted(set(stream_overrides) - manual_stream_ids)
    if unknown_stream_ids:
        raise ValueError(
            "stream-overrides.json contiene canales fuera del catalogo: "
            + ", ".join(unknown_stream_ids)
        )
    if presentation_override_changed:
        print("  [MANUAL] Decisiones de orden/metadatos reaplicadas")
    if manual_stream_ids:
        print(
            "  [MANUAL] Streams fijados por manifiesto: "
            + ", ".join(sorted(manual_stream_ids))
        )
    if (
        content_order_changed
        or news_order_changed
        or preferred_logo_changed
        or highfly_runtime_changed
        or resolver_changed
        or presentation_override_changed
        or manual_stream_ids
        or selection_changed
    ):
        source_playlist.write_text(
            "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
        )
        print("Cambios de lista y maestros originales guardados")
    write_resolver_catalog()
    validate_resolver_contract(lines)
    channels = parse_channels(lines)
    if not channels:
        raise RuntimeError("la lista no contiene canales activos")
    if load_manual_main_channel_ids(channels, membership_path) != configured_manual_main_ids:
        raise RuntimeError("la membresia manual principal cambio durante la preparacion")

    maintenance_scope_ids: frozenset[str] | None = None
    if args.channels_only and MAINTENANCE_MAIN_ONLY:
        maintenance_scope_ids = frozenset(
            (set(manual_main_ids) | set(previous_auto_demoted_main_ids))
            - set(excluded_m3u_ids)
        )
        channels = restrict_channels_to_scope(channels, maintenance_scope_ids)
        print(
            "Alcance de mantenimiento: m3u.m3u exclusivamente "
            f"({len(channels)} canales); Lista 2 se conserva sin cambios"
        )
    if trial_main_ids:
        # En prueba: se publican tal cual; no se validan, reparan ni cuentan.
        base_scope = (
            maintenance_scope_ids
            if maintenance_scope_ids is not None
            else frozenset(channel.tvg_id for channel in channels if channel.tvg_id)
        )
        maintenance_scope_ids = frozenset(set(base_scope) - set(trial_main_ids))
        channels = restrict_channels_to_scope(channels, maintenance_scope_ids)
        print(
            f"Canales en prueba fuera del mantenimiento: {len(trial_main_ids)} "
            "(se publican sin validar, sin guía y sin reparaciones)"
        )

    if channel_part:
        channels = [
            channel for channel in channels if resolver_engine_for(channel) == channel_part
        ]
        print(f"Parte de canales {channel_part}: {len(channels)} canales")

    # El mapa Highfly ya se actualizo antes de pin_resolver_metadata(). Se
    # conserva en RAM para que la renovacion y la validacion usen exactamente
    # los mismos slugs que quedaron en la M3U.

    if args.channels_only:
        # The final main-list EPG gate is evaluated after stream maintenance
        # against the complete manual membership. The independent EPG job
        # still covers the full catalogue.
        main_epg_status = {}
        epg_status = {
            "updated": False,
            "skipped": True,
            "catalog_scope": CHANNEL_CATALOG_PATH.name,
        }
        print(
            "EPG omitida: este proceso mantiene canales y resolutores; "
            "la EPG se ejecuta de forma independiente sobre channel-catalog.m3u; "
            "la compuerta de m3u.m3u se calculara al terminar la validacion"
        )
    else:
        print("Actualizando la guia de programacion de todos los canales")
        force_epg_refresh = os.environ.get("EPG_FORCE_REFRESH", "").lower() == "true"
        epg_channels = channels
        epg_status = refresh_epg(epg_channels, force=force_epg_refresh)
        main_epg_status = {}
        updated = "actualizada" if epg_status.get("updated") else "vigente"
        print(
            f"  [OK] EPG {updated}: {epg_status['channels']} canales y "
            f"{epg_status['programmes']} programas"
        )
        for channel in epg_channels:
            guide_type = epg_status.get("guide_types", {}).get(channel.tvg_id, "sin datos")
            print(f"  [EPG] {channel.name}: {guide_type}")
        for warning in epg_status.get("warnings", []):
            print(f"  [AVISO] EPG: {warning}", file=sys.stderr)

    print(
        f"Revisando {len(channels)} candidatos de {source_playlist.name} "
        f"para publicar {playlist.name}"
    )
    running_in_ci = os.environ.get("CI", "").lower() == "true"
    allow_geo_restricted = running_in_ci or (
        os.environ.get("M3U_ALLOW_GEO_RESTRICTED", "").lower() == "true"
    )
    print(
        "Validacion paralela inicial por pool de origen; la salud no cambia "
        "la membresia manual de las listas"
    )
    channel_parts = load_channel_parts(channel_parts_dir, channels)
    initial_results = verify_with_channel_parts(
        channels, channel_parts, allow_ci_geo_block=allow_geo_restricted
    )
    results_by_name = {result.channel: result for result in initial_results}
    validation_now = datetime.now(timezone.utc)

    # Primero se decide que necesita renovar cada canal. Las corridas normales
    # pueden reutilizar durante unos minutos una URL dinamica ya comprobada,
    # pero el coordinador marca las corridas programadas/forzadas para que
    # consulten el proveedor siempre. Esto evita que un TTL corto convierta una
    # ventana de mantenimiento en un falso "sin cambios".
    force_dynamic_refresh = (
        os.environ.get("M3U_FORCE_DYNAMIC_REFRESH", "").lower() == "true"
    )
    if force_dynamic_refresh:
        print("Renovacion dinamica forzada: se consultaran TvVoo y Highfly")
    dynamic_jobs: list[
        tuple[Channel, Callable[[], str | Iterable[str]], CheckResult]
    ] = []
    dynamic_outcomes: list[DynamicRefreshOutcome] = []
    cached_dynamic_names: set[str] = set()
    highfly_channels_needing_refresh: list[Channel] = []
    for channel in channels:
        resolver = resolver_engine_for(channel)
        if resolver not in DYNAMIC_RESOLVER_ENGINES:
            continue
        if channel.tvg_id in manual_stream_ids:
            print(f"  [MANUAL] {channel.name}: stream fijado por override")
            continue
        part_entry = channel_parts.get(channel.name)
        if part_entry is not None and part_entry.outcome is not None:
            # El job del proveedor ya renovó este canal.
            dynamic_outcomes.append(part_entry.outcome)
            cached_dynamic_names.add(channel.name)
            continue
        current_result = results_by_name[channel.name]
        if has_tvvoo_reference_scheme(channel):
            dynamic_outcomes.append(skipped_tvvoo_reference(channel, current_result))
            cached_dynamic_names.add(channel.name)
            continue
        if resolver == "highfly":
            dynamic_outcomes.append(skipped_highfly_channel(channel, current_result))
            cached_dynamic_names.add(channel.name)
            continue
        if not force_dynamic_refresh and dynamic_validation_is_fresh(
            channel,
            current_result,
            previous_health_state,
            now=validation_now,
        ):
            dynamic_outcomes.append(
                skipped_dynamic_refresh(channel, current_result)
            )
            cached_dynamic_names.add(channel.name)
            continue
        if resolver == "highfly":
            highfly_channels_needing_refresh.append(channel)

    highfly_manifest_verified = False
    if highfly_channels_needing_refresh:
        try:
            fetch_highfly_manifest()
            highfly_manifest_verified = True
            print(
                f"  [OK] Highfly: manifest verificado para "
                f"{len(highfly_channels_needing_refresh)} canales"
            )
        except Exception as error:
            print(
                f"  [AVISO] Highfly: no se pudo verificar el manifest; "
                f"se conservaran los enlaces actuales si siguen funcionando: {error}"
            )

    for channel in channels:
        resolver = resolver_engine_for(channel)
        if resolver not in DYNAMIC_RESOLVER_ENGINES:
            continue
        if channel.tvg_id in manual_stream_ids:
            continue
        current_result = results_by_name[channel.name]
        if channel.name in cached_dynamic_names:
            continue
        if resolver == "tvvoo":
            fresh_url_factory = lambda channel_name=channel.name: iter_fresh_tvvoo_stream_urls(
                channel_name
            )
        elif resolver == "highfly":
            fresh_url_factory = lambda channel=channel: fresh_highfly_stream_urls(
                channel,
                manifest_verified=highfly_manifest_verified,
            )
        else:
            continue
        dynamic_jobs.append((channel, fresh_url_factory, current_result))

    dynamic_outcomes.extend(
        run_dynamic_refreshes(
            dynamic_jobs,
            allow_ci_geo_block=allow_geo_restricted,
        )
    )
    if channel_part:
        path = write_channel_part(
            args.channel_parts_dir,
            channel_part,
            channels,
            {result.channel: result for result in initial_results},
            dynamic_outcomes,
        )
        failed = sum(1 for result in initial_results if not result.ok)
        print(
            f"Parte de canales {channel_part}: {len(channels)} canales, "
            f"{failed} con fallo inicial, {len(dynamic_outcomes)} renovaciones -> {path}"
        )
        return 0
    dynamic_outcomes_by_name = {
        outcome.channel: outcome for outcome in dynamic_outcomes
    }
    refreshed_channels: list[str] = []
    for channel in channels:
        outcome = dynamic_outcomes_by_name.get(channel.name)
        if outcome is None:
            continue
        if outcome.check_result is not None:
            results_by_name[channel.name] = outcome.check_result
        if outcome.changed and outcome.resolved_url:
            lines[channel.url_line] = public_playlist_url(outcome.resolved_url)
            refreshed_channels.append(channel.name)

    highfly_variant_changed = sync_highfly_runtime_fallbacks(lines)
    refresh_changed = bool(refreshed_channels) or highfly_variant_changed
    if refresh_changed:
        source_playlist.write_text(
            "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
        )
    tvn_refreshed = "TVN" in refreshed_channels

    print(
        "Validacion de resolutores completada; no se repite la comprobacion "
        "de los candidatos ya validados"
    )
    final_lines = list(lines)
    final_channels = restrict_channels_to_scope(
        parse_channels(final_lines), maintenance_scope_ids
    )
    results = [results_by_name[channel.name] for channel in final_channels]
    repaired_results: dict[str, CheckResult] = {}
    repaired_channels = repair_failed_channels(
        final_lines,
        final_channels,
        results,
        allow_ci_geo_block=allow_geo_restricted,
        repaired_results=repaired_results,
        protected_channel_ids=manual_stream_ids,
    )
    if repaired_channels:
        source_playlist.write_text(
            "\n".join(final_lines) + "\n", encoding="utf-8", newline="\n"
        )
        final_lines = list(final_lines)
        final_channels = restrict_channels_to_scope(
            parse_channels(final_lines), maintenance_scope_ids
        )
        results_by_name.update(repaired_results)
        results = [results_by_name[channel.name] for channel in final_channels]

    quality_upgraded_channels = upgrade_official_quality(
        final_lines,
        final_channels,
        results_by_name,
        allow_ci_geo_block=allow_geo_restricted,
        protected_channel_ids=manual_stream_ids,
    )
    if quality_upgraded_channels:
        source_playlist.write_text(
            "\n".join(final_lines) + "\n", encoding="utf-8", newline="\n"
        )
        final_lines = list(final_lines)
        final_channels = restrict_channels_to_scope(
            parse_channels(final_lines), maintenance_scope_ids
        )
        results = [results_by_name[channel.name] for channel in final_channels]
        refreshed_channels.extend(
            channel_name
            for channel_name in quality_upgraded_channels
            if channel_name not in refreshed_channels
        )

    dynamic_refresh_status = {
        outcome.channel: {
            "resolver": outcome.resolver,
            "status": (
                "skipped_recent"
                if outcome.skipped
                else (
                    "failed"
                    if not outcome.accepted
                    else ("renewed" if outcome.changed else "validated")
                )
            ),
            "accepted": outcome.accepted,
            "changed": outcome.changed,
        }
        for outcome in dynamic_outcomes
    }

    catalogue_ids = frozenset(
        stable_channel_ids(final_channels, label=CHANNEL_CATALOG_PATH.name)
    )
    (
        effective_main_ids,
        new_automatic_demoted_main_ids,
        automatic_partition_actions,
    ) = (
        apply_automatic_main_partition(
            final_channels,
            results,
            manual_main_ids,
            previous_health_state,
        )
    )
    if automatic_partition_actions:
        for channel_id, action in automatic_partition_actions.items():
            print(
                f"  [AUTO] {channel_id}: {action} "
                f"(umbral={AUTO_MAIN_DEMOTION_FAILURE_THRESHOLD})"
            )
    if trial_main_ids:
        # Un canal en prueba no se valida, así que tampoco se degrada a Lista 2.
        effective_main_ids = frozenset(set(effective_main_ids) | set(trial_main_ids))
        new_automatic_demoted_main_ids = frozenset(
            set(new_automatic_demoted_main_ids) - set(trial_main_ids)
        )
    excluded_catalog_ids = set(excluded_m3u_ids) & set(catalogue_ids)
    effective_main_ids = frozenset(set(effective_main_ids) - excluded_catalog_ids)
    new_automatic_demoted_main_ids = frozenset(
        set(new_automatic_demoted_main_ids) - excluded_catalog_ids
    )
    automatic_partition_actions = {
        channel_id: action
        for channel_id, action in automatic_partition_actions.items()
        if channel_id not in excluded_catalog_ids
    }
    selection_report["effective_main_ids"] = sorted(effective_main_ids)
    missing_manual_ids = sorted(
        set(manual_main_ids) - set(catalogue_ids) - set(trial_main_ids)
    )
    if missing_manual_ids:
        raise RuntimeError(
            "el reparador elimino canales de la lista principal manual: "
            + ", ".join(missing_manual_ids)
        )
    if not effective_main_ids:
        raise RuntimeError(
            "la Lista 1 no puede quedar vacia: reactiva o reasigna al menos un canal"
        )
    external_ids = frozenset(
        set(catalogue_ids) - set(effective_main_ids) - excluded_catalog_ids
    )
    external_available_ids = {
        channel.tvg_id
        for channel, result in zip(final_channels, results)
        if result.ok
    }
    external_publication_ids = (
        frozenset()
        if external_disabled
        else external_publication_channel_ids(
            final_channels,
            external_ids,
            available_ids=external_available_ids,
        )
    )
    main_publication_channels = [
        channel
        for channel in final_channels
        if channel.tvg_id in effective_main_ids
    ]
    # Evaluate the hard gate against the exact set that will be written to
    # m3u.m3u. The full catalog remains the EPG scope, including demoted 13C.
    main_epg_status = validate_main_playlist_epg(
        final_channels,
        required_channels=main_publication_channels,
    )
    if args.channels_only:
        epg_status.update(
            {
                key: value
                for key, value in main_epg_status.items()
                if key not in {"updated", "skipped", "catalog_scope"}
            }
        )
        epg_status.update(
            {
                "updated": False,
                "skipped": True,
                "catalog_scope": CHANNEL_CATALOG_PATH.name,
            }
        )
    if main_epg_status.get("ok"):
        print(
            "  [OK] Compuerta EPG de m3u.m3u: cobertura 100% para "
            f"{main_epg_status['required_channels']} canales publicados"
        )
    else:
        print(
            "  [AVISO] Compuerta EPG de m3u.m3u cerrada: "
            + str(main_epg_status.get("error", "cobertura incompleta")),
            file=sys.stderr,
        )

    print("Verificacion de logos")
    logo_results = verify_logos(final_channels)
    report = write_report(
        final_channels,
        results,
        tvn_refreshed,
        logo_results,
        repaired_channels,
        epg_status,
        main_channel_ids=effective_main_ids,
        main_epg_status=main_epg_status,
        refreshed_channels=refreshed_channels,
        dynamic_refresh_status=dynamic_refresh_status,
        automatic_partition_actions=automatic_partition_actions,
        automatic_demoted_main_ids=new_automatic_demoted_main_ids,
        external_channel_ids=external_publication_ids,
        vibem3u_selection_report=selection_report,
    )
    main_publication = report["playlists"]["main"]
    external_publication = report["playlists"]["external"]
    # El filtrado de salida siempre parte del catalogo completo: el alcance de
    # mantenimiento limita la validacion, no la membresia publicada.
    publication_catalogue_channels = parse_channels(final_lines)
    candidate_main_lines = filter_playlist_to_channel_ids(
        final_lines,
        publication_catalogue_channels,
        effective_main_ids,
    )
    candidate_external_lines = filter_playlist_to_channel_ids(
        final_lines,
        publication_catalogue_channels,
        external_publication_ids,
    )
    candidate_external_lines = move_external_research_blocks_to_end(
        candidate_external_lines,
        frozenset(),
        EXTERNAL_DASH_TAIL_CHANNEL_IDS,
    )
    apply_presentation_overrides(
        candidate_main_lines,
        DEFAULT_PLAYLIST.name,
        presentation_overrides,
    )
    apply_presentation_overrides(
        candidate_external_lines,
        EXTERNAL_PLAYLIST.name,
        presentation_overrides,
    )
    if MAINTENANCE_MAIN_ONLY:
        validate_public_playlist_partition(
            final_lines,
            candidate_main_lines,
            [],
            effective_main_ids,
            expected_external_ids=frozenset(),
            excluded_ids=excluded_catalog_ids,
        )
    else:
        validate_public_playlist_partition(
            final_lines,
            candidate_main_lines,
            candidate_external_lines,
            effective_main_ids,
            expected_external_ids=external_publication_ids,
            excluded_ids=excluded_catalog_ids,
        )
    main_working_count = sum(
        1
        for channel, result in zip(final_channels, results)
        if channel.tvg_id in effective_main_ids and result.ok
    )
    external_working_count = sum(
        1
        for channel, result in zip(final_channels, results)
        if channel.tvg_id in external_publication_ids and result.ok
    )
    # La membresia de la lista 1 sigue siendo manual salvo la excepcion
    # automatica y reversible de 13C. La EPG independiente se limita a la
    # lista principal; mover un canal a Lista 2 ya no publica su guia.
    playlist.write_text(
        "\n".join(candidate_main_lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if main_publication["publication_ready"]:
        print(
            f"M3U principal efectiva: {len(effective_main_ids)} canales; "
            f"{main_working_count} activos y "
            f"{len(effective_main_ids) - main_working_count} temporalmente no disponibles; "
            "EPG 100% validada"
        )
    else:
        print(
            "M3U principal sincronizada con enlaces/metadatos actuales; "
            "la compuerta de calidad de EPG/logos queda registrada como: "
            + str(main_publication.get("hold_reason", "validacion incompleta")),
            file=sys.stderr,
        )
    if MAINTENANCE_MAIN_ONLY:
        print(
            "M3U externa sin cambios: el mantenimiento de canales corre solo "
            "sobre m3u.m3u (Lista 1)"
        )
    elif external_publication["publication_ready"]:
        EXTERNAL_PLAYLIST.write_text(
            "\n".join(with_lista2_new_block(with_tvvoo_catalog_block(candidate_external_lines))) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(
            f"M3U externa: {len(external_ids)} candidatos no promovidos; "
            f"{len(external_publication_ids)} publicados tras el filtro TvVoo; "
            f"{external_working_count} activos; "
            f"{external_publication.get('temporarily_removed_channels', 0)} "
            "retirados temporalmente por fallo; "
            f"{external_publication.get('filtered_channels', 0)} fuera por politica"
        )
    else:
        print(
            "M3U externa conservada sin reemplazo: "
            + str(external_publication.get("hold_reason", "validacion incompleta")),
            file=sys.stderr,
        )
    sync_short_playlist_aliases()
    failed = [entry["name"] for entry in report["blocking_failures"]]
    direct_failed = [entry["name"] for entry in report["direct_failures"]]
    direct_probe_failed = [
        entry["name"] for entry in report["direct_probe_failures"]
    ]
    degraded = [entry["name"] for entry in report["degraded_channels"]]
    failed_logos = [result.channel for result in logo_results if not result.ok]
    epg_failed = not bool(main_epg_status.get("ok"))
    if degraded:
        print(
            "Resolutores degradados; conservaron su lista asignada y se "
            "volveran a reparar: "
            + ", ".join(degraded),
            file=sys.stderr,
        )
    if direct_failed:
        print(
            "Fuentes directas no disponibles; conservaron su asignacion salvo "
            "la politica automatica de 13C: "
            + ", ".join(direct_failed),
            file=sys.stderr,
        )
    if direct_probe_failed:
        print(
            "Sondas directas de Sky conservadas para prueba manual aunque el "
            "chequeo automatico fallo: "
            + ", ".join(direct_probe_failed),
            file=sys.stderr,
        )
    if failed or failed_logos or epg_failed:
        if failed:
            print("Canales directos con problemas: " + ", ".join(failed), file=sys.stderr)
        if failed_logos:
            print("Logos con problemas: " + ", ".join(failed_logos), file=sys.stderr)
        if epg_failed:
            print(
                "La EPG de la lista principal no supero la compuerta; "
                "los enlaces se sincronizaron y la alerta queda para el workflow de EPG",
                file=sys.stderr,
            )
    if not main_publication["publication_ready"] and not external_publication[
        "publication_ready"
    ]:
        print(
            "Ninguna de las dos listas pudo publicarse de forma segura; "
            "se conservaron las salidas anteriores",
            file=sys.stderr,
        )
        return 1
    working = sum(1 for result in results if result.ok)
    print(
        f"Catalogo verificado: {working} canales activos y "
        f"{len(results) - working} temporalmente no disponibles; "
        f"membresia efectiva principal={len(effective_main_ids)}, "
        f"externa={len(external_ids)} ({len(results)} candidatos conservados)"
    )
    return 0


# Fuentes EPG individuales (epg_sources/). Se importan al final porque usan
# utilidades de este módulo.
from epg_sources.common import *  # noqa: E402,F401,F403
from epg_sources.red_bull import *  # noqa: E402,F401,F403
from epg_sources.mega import *  # noqa: E402,F401,F403
from epg_sources.tvn import *  # noqa: E402,F401,F403
from epg_sources.la_red import *  # noqa: E402,F401,F403
from epg_sources.chv import *  # noqa: E402,F401,F403
from epg_sources.dw import *  # noqa: E402,F401,F403
from epg_sources.nhk import *  # noqa: E402,F401,F403
from epg_sources.rt import *  # noqa: E402,F401,F403
from epg_sources.canal13 import *  # noqa: E402,F401,F403
from epg_sources.sky import *  # noqa: E402,F401,F403
from epg_sources.autentic import *  # noqa: E402,F401,F403
from epg_sources.zapping import *  # noqa: E402,F401,F403
from epg_sources.ukrainian import *  # noqa: E402,F401,F403
from epg_sources.tecnocentro import *  # noqa: E402,F401,F403
from epg_sources.claro import *  # noqa: E402,F401,F403
from epg_sources.gatotv import *  # noqa: E402,F401,F403
from epg_sources.mitv import *  # noqa: E402,F401,F403
from epg_sources.movistar_spain import fetch_movistar_spain_epg
from epg_sources.tnt_sports import *  # noqa: E402,F401,F403


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        REPORT_PATH.write_text(
            json.dumps(
                {"playlist": DEFAULT_PLAYLIST.name, "all_ok": False, "fatal_error": str(error)},
                indent=2,
                ensure_ascii=True,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
