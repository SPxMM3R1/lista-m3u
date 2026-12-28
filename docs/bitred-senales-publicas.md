# Búsqueda profunda de señales públicas en Bitred

Búsqueda hecha el **2026-12-28**, en solo lectura y **sin credenciales**, sobre
`iptv.bitred.cl` y `stream1.bitred.cl` y subdominios relacionados. Evidencia
completa: [`contracts/bitred-senales-publicas-20261228.json`](../contracts/bitred-senales-publicas-20261228.json).
Para repetir o ampliar: [`tools/probe_bitred_public.py`](../tools/probe_bitred_public.py).

## Resultado

- **No apareció ninguna señal ni canal público nuevo.** No se agregó nada al
  catálogo, a las listas ni al layout.
- De los 8 slugs conocidos, **7 abren ahora** y **`mega` devuelve 404**
  (también fallaba en las pruebas previas del proyecto).
- **422 sondas exploratorias** (390 de la enumeración controlada + 32
  variantes dirigidas; 421 slugs únicos, `NTN24_HD` se repitió) devolvieron
  **404**.
- **`BITRED_HD`** en `stream1.bitred.cl`, candidato histórico de iptv-org, hoy
  también es **404**.
- Durante la enumeración de slugs no hubo 401/403/429/5xx: solo 200 en los
  conocidos que abren y 404 en el resto.

| Canal | URL | Estado 2026-12-28 |
| --- | --- | --- |
| TVN | <https://iptv.bitred.cl/tvn/index.m3u8> | 200 |
| Mega | <https://iptv.bitred.cl/mega/index.m3u8> | **404** |
| Euronews | <https://iptv.bitred.cl/euronews/index.m3u8> | 200 |
| Europa Europa | <https://iptv.bitred.cl/EUROPAEUROPA_HD/index.m3u8> | 200 |
| El Gourmet | <https://iptv.bitred.cl/ELGOURMET_HD/index.m3u8> | 200 |
| NTN24 | <https://stream1.bitred.cl/ntn24/index.m3u8> | 200 |
| Nuestra Tele Internacional | <https://stream1.bitred.cl/nuestra-tele/index.m3u8> | 200 |
| RCN Novelas | <https://stream1.bitred.cl/rcn-novelas/index.m3u8> | 200 |

Las variantes públicas ya conocidas de Europa Europa y El Gourmet
(`tracks-v1a1/mono.ts.m3u8`) no son señales nuevas. `BITRED_HD` no se propone:
fue rechazado como roto en `iptv-org/iptv#56240` (octubre de 2026) y hoy da 404.

## Cobertura

- **Parrilla pública de Bitred:** `tv-digital.html` muestra 134 canales únicos
  con logo (declara 140 HD + 60 SD). Se usó como diccionario, junto con
  aliases de marca y 14 entradas extra (Europa Europa, Canal Nacional y 12
  canales colombianos). Se generaron 1.268 candidatos para `iptv` y 1.175 para
  `stream1`; se probaron los 240 y 150 de mayor prioridad.
- **Enumeración controlada:** HEAD a `https://<host>/<slug>/index.m3u8` con
  concurrencia 3, pausa de ~250 ms por petición y presupuesto cerrado. Total
  de la investigación: **499 peticiones HTTP** a los dos servidores de
  streaming (69 de reconocimiento/verificación, 390 de enumeración y 40 de
  comprobación final).
- **Subdominios:** 75 nombres únicos por CT y DNS pasivo (crt.sh, Cert Spotter,
  HackerTarget, subdomain.center, RapidDNS) y 52 nombres adicionales por DNS
  (DoH). Solo `iptv.bitred.cl` y `stream1.bitred.cl` sirven streaming; no hay
  `stream2`, `iptv2`, `tv`, `live`, `cdn`, etc. `170.238.200.200` es
  `iptv.bitred.cl` (PTR `fibra-200-200.scl.bitred.cl`) y `170.238.200.199` es
  `stream1.bitred.cl` (PTR `fibra-199-200.scl.bitred.cl`), ASN 264814.
- **Archivos web:** Wayback CDX (505 filas de `bitred.cl`, 5 `.m3u8` en
  `iptv` y 3 en `stream1`, los 8 conocidos); Common Crawl 2026-51/47/34/30
  (solo el sitio `bitred.cl`); URLScan (0 resultados en su ventana anónima de
  30 días).
- **Código y listas:** GitHub code search (`bitred.cl`: 504 resultados; IP
  `.199`: 45; `BITRED_HD`: 0), GitHub Gists (23 gists), issues/PRs de
  iptv-org, API de iptv-org (7 URLs), famelack, IPTVListaLibre, open-tv-atlas
  y mirrors: **solo los 8 slugs conocidos** (más `BITRED_HD` y `mega` como
  intentos caídos). Sourcegraph dio 0; grep.app, searchcode y GitLab no
  estuvieron utilizables (429/404/401).
- **Servidores:** ambos son Flussonic `Streamer 26.11`; `/` redirige a
  `/admin/` (SPA que carga sin sesión, pero sus datos no). Los endpoints
  `GET /streamer/api/v3/streams` y `/streamer/api/v3/iptv/packages` responden
  **403 `authorization_failed`** sin credenciales; no se insistió ni se
  intentó autenticar. Rutas de playlist/EPG públicas probadas
  (`/playlist.m3u8`, `/m3u`, `/all.m3u8`, `/streams`, `/epg.xml`, `/xmltv.xml`,
  etc.): 404. HTTP en el puerto 8080 de `iptv` solo redirige al admin.

## Qué se probó y qué no

Se cubrieron las convenciones observadas y plausibles: minúsculas compactas,
minúsculas con guiones, `MAYÚSCULAS_HD` compactas, `MAYUSCULAS_CON_GUIONES_BAJOS_HD`,
sufijos `_hd`/`-hd`, sin sufijo, y alias de marca (`chv`, `lared`, `natgeo`,
`elgourmet`, `europaeuropa`, `tele13`, `tvmas`, etc.), además de variantes
dirigidas con guion o forma completa para los canales chilenos y los slugs
conocidos. Todo eso está listado con su resultado en el contrato JSON.

**No es una prueba de ausencia.** Puede haber streams con nombres internos o
numéricos, en otra convención no probada, o protegidos (404/403); el inventario
completo está detrás del login de administración. Tampoco se cubrieron:
buscadores web generales (Google, Bing, DuckDuckGo, Brave, Mojeek, Startpage,
Yandex y otros quedaron bloqueados o devolvieron resultados irrelevantes; la
búsqueda web del entorno falló por saldo), foros/Telegram/listas privadas,
GitLab, el puerto 554 (RTSP) ni el 22 de `iptv` (no se escanearon puertos;
InternetDB los reporta de forma pasiva), ni la app/portal de cliente de Bitred
(requiere acceso). Wayback devolvió 503 para consultas por IP y Common Crawl
502 para dos índices.

## Propuesta

No hay altas que proponer: **ninguna URL nueva abrió**, así que no hay
nombre/URL/video/audio/guía/logo que llevar al catálogo. Se mantienen los 8
slugs conocidos; `mega` sigue sin abrir en este momento (404) y `BITRED_HD` no
se propone (404 y rechazado antes por caído).

Si el usuario puede aportar la playlist/M3U de cliente o autoriza revisar el
inventario con credenciales, ese es el camino para el resto de canales. Sin
credenciales, lo único pendiente razonable es repetir esta comprobación o
probar un slug concreto que aparezca en una lista del usuario.

## Reproducir

```bash
# Simulación: no envía peticiones
python tools/probe_bitred_public.py --mode all

# Re-verificar los 8 conocidos
python tools/probe_bitred_public.py --mode known --execute --out outputs/bitred-known.json

# Repetir toda la lista documentada (8 conocidos + 421 candidatos; 429 slugs)
python tools/probe_bitred_public.py --mode all --execute --out outputs/bitred-publico.json

# Probar slugs nuevos, uno por --slug
python tools/probe_bitred_public.py --mode custom \
  --slug iptv.bitred.cl:canal13 --slug stream1.bitred.cl:caracol \
  --execute --out outputs/bitred-nuevos.json
```

El script exige `--execute` para salir a la red, limita a 450 slugs por corrida,
espacia las peticiones y no prueba autenticación ni rutas de API.
