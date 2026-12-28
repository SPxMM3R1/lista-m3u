# Escaneo de audio 5.1 en las playlists públicas de cinco IPs

Revisión hecha el **2026-12-28**, en solo lectura y **sin credenciales**, sobre las
playlists públicas `/playlist.m3u8` de `177.234.218.66:8084`, `181.78.8.199:8000`,
`181.78.106.127:5000`, `138.59.177.78:9999` y `181.78.14.26:4000`.
Evidencia completa: [`contracts/scan-ip-51-20261228.json`](../contracts/scan-ip-51-20261228.json).
Para repetir o ampliar: [`tools/probe_ip_51.py`](../tools/probe_ip_51.py).

## Resultado

- **27 URLs con 5.1** detectado (cualquier pista de audio con 6 o más canales; todas
  leídas dos veces y confirmadas):
  - **10 ya conocidas**: las 4 principales de Lista 1 en `177.234.218.66:8084`
    (Golden, Golden Edge, Telehit y Telehit Música), Star Channel en
    `181.78.8.199:8000` y las 5 copias de `backups.json` con `audio_channels=6`
    (Cinecanal; Golden Edge en 181.78.8.199 y 181.78.106.127; Telehit en
    181.78.106.127 y 138.59.177.78).
  - **17 nuevas** (no estaban como 5.1 en el scan de Lista 1 ni en `backups.json`):
    8 en `177.234.218.66:8084` (entradas `ALCATEL …`), 8 en `181.78.14.26:4000`
    y 1 en `138.59.177.78:9999`.
- **Cobertura**: 400 de 1020 URLs únicas sondeadas (39,2 %): 379 abrieron, 21 con
  error y 620 sin sondear. Quedaron **completas** `177.234.218.66:8084` (77/77) y
  `181.78.14.26:4000` (137/137); **parciales** `181.78.8.199:8000` (97/195),
  `181.78.106.127:5000` (71/226) y `138.59.177.78:9999` (18/385).
- La 5.1 está en **pista secundaria** (2.ª a 4.ª, detrás de estéreo) en casi todas las
  señales nuevas y en Golden/Golden Edge/Telehit/Telehit Música; solo Star Channel
  (pista 1), las 5 copias de respaldo con `audio_channels=6` y la nueva
  `GOLDEN EDGE-IXP` la traen como única o primera pista.
- **No se modificó** `backups.json`, `stream-overrides.json`, listas, layout ni
  ranking. Tampoco se agregó ningún canal.

## Cobertura por IP

| Host | Entradas | `ADULTOS` omitidas | URLs únicas | Sondeadas | OK | Error | Con 5.1 | Nuevas | Sin sondear |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 177.234.218.66:8084 | 87 | 10 | 77 | 77 | 74 | 3 | 12 | 8 | 0 |
| 181.78.8.199:8000 | 195 | 0 | 195 | 97 | 93 | 4 | 3 | 0 | 98 |
| 181.78.106.127:5000 | 226 | 0 | 226 | 71 | 71 | 0 | 2 | 0 | 155 |
| 138.59.177.78:9999 | 385 | 0 | 385 | 18 | 13 | 5 | 2 | 1 | 367 |
| 181.78.14.26:4000 | 137 | 0 | 137 | 137 | 128 | 9 | 8 | 8 | 0 |
| **Total** | **1030** | **10** | **1020** | **400** | **379** | **21** | **27** | **17** | **620** |

Las 16 entradas de adultos se trataron así: las 10 `ADULTOS 1..10` de
`177.234.218.66:8084` **se omitieron** (no se sondearon); las 6 nombradas
(`Playboy`, `VENUS`, `PlayBoy Latino`, `SexTream`) se sondearon en la tanda
dirigida **por decisión del escaneo** y ninguna dio 5.1 (Playboy y VENUS de
181.78.106.127 abren con audio AAC estéreo; las 4 de 138.59.177.78 dan 404).
«Adult Swim» se conservó como canal normal.

## Mapa IP → señales 5.1

Todas las lecturas de 5.1 son de este escaneo y están confirmadas por dos lecturas
válidas. «Conocida» = ya estaba como 5.1 en el scan de Lista 1 o en `backups.json`.

### 177.234.218.66:8084 — 77/77 sondeadas, 12 con 5.1 (4 conocidas + 8 nuevas)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| ALCATEL GOLDEN | <http://177.234.218.66:8084/play/a06x/index.m3u8> | ac3 2 spa, 2 eng, 6 spa, 6 eng | 3.ª spa y 4.ª eng | Golden (Lista 1) | conocida |
| ALCATEL GOLDEN EDGE MD2 | <http://177.234.218.66:8084/play/a07x/index.m3u8> | ac3 2 spa, 2 eng, 6 spa, 6 eng | 3.ª spa y 4.ª eng | Golden Edge (Lista 1) | conocida |
| ALCATEL TELEHIT URBANO MD 2 | <http://177.234.218.66:8084/play/a07s/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | Telehit (Lista 1) | conocida |
| ALCATEL TELEHIT MUSICA | <http://177.234.218.66:8084/play/a071/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | Telehit Música (Lista 1) | conocida |
| ALCATEL ADRENALINA | <http://177.234.218.66:8084/play/a0a0/index.m3u8> | ac3 2 spa, 2 eng, 6 spa | 3.ª spa | **sin ficha en el catálogo** | **nueva** |
| ALCATEL BANDAMAX | <http://177.234.218.66:8084/play/a07y/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | ALCATEL BANDAMAX | **nueva** |
| ALCATEL BITME MD1 | <http://177.234.218.66:8084/play/a07f/index.m3u8> | ac3 2 spa, 2 eng, 6 spa | 3.ª spa | Bitme (ficha `ALCATEL BITME MD1`, Lista 2 n.º 88) | **nueva** |
| ALCATEL DE PELICULA | <http://177.234.218.66:8084/play/a07p/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | ALCATEL DE PELICULA | **nueva** |
| ALCATEL DISTRITO COMEDIA MD2 | <http://177.234.218.66:8084/play/a07q/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | ALCATEL DISTRITO COMEDIA MD2 | **nueva** |
| ALCATEL LAS ESTRELLAS MD2 | <http://177.234.218.66:8084/play/a07h/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | ALCATEL LAS ESTRELLAS MD2 | **nueva** |
| ALCATEL TELENOVELAS MD 2 | <http://177.234.218.66:8084/play/a07r/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | ALCATEL TELENOVELAS MD 2 | **nueva** |
| ALCATEL UNIVISION MD1 | <http://177.234.218.66:8084/play/a07g/index.m3u8> | ac3 2 spa, 2 eng, 6 spa | 3.ª spa | ALCATEL UNIVISION MD1 | **nueva** |

En esta IP se cubrió **toda** la playlist no adulta. Además de estas 12, los otros
**62** URLs que abrieron (MPTS, `X …`, `Z …`, el resto de `ALCATEL …`, etc.) no tienen
ninguna pista de 5.1. Quedaron 3 errores, todos `MPTS` con 404 (`MPTS 1 AMC`,
`MPTS 2 AMC SERIES`, `MPTS 2 GURMET`), así que no se pudo leer su audio.

### 181.78.8.199:8000 — 97/195 sondeadas, 3 con 5.1 (3 conocidas, ninguna nueva)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| STARCHANNEL | <http://181.78.8.199:8000/play/a0i9/index.m3u8> | ac3 6 spa, 2 eng | **1.ª spa** | Star Channel (Lista 1) | conocida |
| Cinecanal HD | <http://181.78.8.199:8000/play/a094/index.m3u8> | ac3 6 spa | única | Cinecanal (respaldo) | conocida |
| GOLDEN EDGE | <http://181.78.8.199:8000/play/a0ab/index.m3u8> | ac3 6 spa | única | Golden Edge (respaldo) | conocida |

Se probaron todos los principales de Lista 1 de este host, todas las copias de
`backups.json` y 23 canales extra. Las otras copias de Golden y Golden Edge
(`Golden`, `Golden (PRINCIPAL)`, `Golden Edge`, `EDGE (PRINCIPAL)`, `Golden Edge` a0ck),
Telehit Música (`a0g7`) y Cinecanal (`a0bz`) abrieron **sin 5.1** (estéreo). Los 4
errores fueron copias de History/Discovery H&H con 404 (`Discoveryhh`, `HISTORY 1
(PRINCIPAL)`, `HISTORY1`, `history`). Quedan **98 extras sin sondear** (Discovery
Kids, Disney, MTV, Nick, `DEPELICULA`, `DISTRITO COMEDIA`, etc.).

### 181.78.106.127:5000 — 71/226 sondeadas, 2 con 5.1 (2 conocidas, ninguna nueva)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| GOLDEN PLUS | <http://181.78.106.127:5000/play/ca078/index.m3u8> | ac3 6 spa | única | Golden Plus (respaldo de Golden Edge) | conocida |
| TELEHIT | <http://181.78.106.127:5000/play/ca065/index.m3u8> | ac3 6 spa | única | Telehit (respaldo) | conocida |

Se probaron todos los principales de Lista 1 y todas las copias de `backups.json` de
este host, más 35 extras con nombre de catálogo y las 2 entradas adultas nombradas;
0 errores. `Golden` (`ca076`), `STAR CHANNEL` (`a0r9`) y `STAR CHANNEL HD` (`a0qj`),
`CineCanal`, `Cinecanal HD`, `DHE`, `TNT`, `TNT Series`, etc. abrieron **sin 5.1**.
Quedan **155 extras sin sondear**.

### 138.59.177.78:9999 — 18/385 sondeadas, 2 con 5.1 (1 conocida + 1 nueva)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| GOLDEN EDGE-IXP | <http://138.59.177.78:9999/play/a07p/index.m3u8> | ac3 6 spa | **única** | Golden Edge (ficha de catálogo `PublicDirect.433b…`) | **nueva** |
| TELEHIT | <http://138.59.177.78:9999/play/a009/index.m3u8> | ac3 6 spa | única | Telehit (respaldo) | conocida |

Solo se sondearon 18 URLs: 14 dirigidas (Telehit, Golden, Golden Edge, Golden
Premiere, Star Channel, Cinecanal y Caracol, con sus variantes) y las 4 entradas
adultas nombradas. `GOLDEN-IXP` (`a07u`), `STAR CHANNEL-IXP` (`a071`), `GOLDEN
PREMIER-IXP`, `GOLDEN PREMIER 2-IXP`, `CINECANAL-IXP`, `3 CINECANAL HD`, `3 STAR
CHANNEL HD`, `1 STAR CHANNEL`, `4 Golden`, `TELEHIT MUSICA` y `CARACOL-IXP`
abrieron sin 5.1. `STAR CHANNEL HD` (`a0ea`) y las 4 adultas nombradas dieron 404.
**Quedan 367 URLs sin sondear**; los 9 principales de Lista 1 de este host ya estaban
en el scan previo (ninguno con 5.1 en la 1.ª pista) y no se repitieron aquí.

### 181.78.14.26:4000 — 137/137 sondeadas, 8 con 5.1 (8 nuevas)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| ZXGOLDEN | <http://181.78.14.26:4000/play/a0a4/index.m3u8> | ac3 2 spa, 2 eng, 6 spa, 6 eng | 3.ª spa y 4.ª eng | Golden ZX (respaldo de Golden) | **nueva** |
| ZXGOLDEN EDGE | <http://181.78.14.26:4000/play/a0a5/index.m3u8> | ac3 2 spa, 2 eng, 6 spa, 6 eng | 3.ª spa y 4.ª eng | Golden Edge ZX (respaldo de Golden Edge) | **nueva** |
| ZXTELEHIT | <http://181.78.14.26:4000/play/a0a7/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | Telehit ZX (respaldo de Telehit) | **nueva** |
| ZXDEPELICULA | <http://181.78.14.26:4000/play/a0a6/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | DEPELICULA | **nueva** |
| ZXESTRELLAS | <http://181.78.14.26:4000/play/a0a2/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | ESTRELLAS | **nueva** |
| ZXTLNOVELAS | <http://181.78.14.26:4000/play/a0ba/index.m3u8> | ac3 2 spa, 2 spa, 6 spa | 3.ª spa | TLNOVELAS | **nueva** |
| ZXUNIVISION | <http://181.78.14.26:4000/play/a0a8/index.m3u8> | ac3 2 spa, 2 eng, 6 spa | 3.ª spa | UNIVISION | **nueva** |
| @DIG - CARACOL TV HD | <http://181.78.14.26:4000/play/a02r/index.m3u8> | mp2 2 spa, ac3 6 eng | 2.ª eng | CARACOL TV | **nueva** |

Las copias `@DIG - GOLDEN HD`, `@DIG - GOLDEN EDGE HD` y `@DIG - TELEHIT` tienen 4/3
pistas pero **todas estéreo** (mp2 2 canales): no son 5.1. Lo mismo `ZXHISTORY`,
`@DIG - HISTORY HD` y el resto de copias de History (pistas estéreo, incluidas
`aac`/`ac3` de 2 canales). Los 9 errores (5 con 404 y 4 por timeout/`-138`) están en
el contrato: 3 con 404, 2 por timeout y 4 por `-138`; entre ellos `@DIG - TNT SERIES
SD`, `@DIG - CANAL UNO SD`, `@DIG - RCN SD` y `@DIG - STUDIO UNIVERSAL HD IN`.

## Señales 5.1 nuevas (17)

Todas se leyeron dos veces. «Ficha» es la coincidencia por URL en
`channel-catalog.m3u` (catálogo publicado, leído del checkout principal; no está
versionado en git). Ninguna está en Lista 1 ni en `2.m3u`; 3 ya eran copias de
`backups.json` (marcadas con `audio_channels=2` porque la medición solo mira la 1.ª
pista).

| # | Host | Señal | URL | 5.1 | Ficha/catálogo |
| ---: | --- | --- | --- | --- | --- |
| 1 | 177.234.218.66:8084 | ALCATEL ADRENALINA | <http://177.234.218.66:8084/play/a0a0/index.m3u8> | 3.ª spa | sin ficha |
| 2 | 177.234.218.66:8084 | ALCATEL BANDAMAX | <http://177.234.218.66:8084/play/a07y/index.m3u8> | 3.ª spa | ALCATEL BANDAMAX |
| 3 | 177.234.218.66:8084 | ALCATEL BITME MD1 | <http://177.234.218.66:8084/play/a07f/index.m3u8> | 3.ª spa | Bitme |
| 4 | 177.234.218.66:8084 | ALCATEL DE PELICULA | <http://177.234.218.66:8084/play/a07p/index.m3u8> | 3.ª spa | ALCATEL DE PELICULA |
| 5 | 177.234.218.66:8084 | ALCATEL DISTRITO COMEDIA MD2 | <http://177.234.218.66:8084/play/a07q/index.m3u8> | 3.ª spa | ALCATEL DISTRITO COMEDIA MD2 |
| 6 | 177.234.218.66:8084 | ALCATEL LAS ESTRELLAS MD2 | <http://177.234.218.66:8084/play/a07h/index.m3u8> | 3.ª spa | ALCATEL LAS ESTRELLAS MD2 |
| 7 | 177.234.218.66:8084 | ALCATEL TELENOVELAS MD 2 | <http://177.234.218.66:8084/play/a07r/index.m3u8> | 3.ª spa | ALCATEL TELENOVELAS MD 2 |
| 8 | 177.234.218.66:8084 | ALCATEL UNIVISION MD1 | <http://177.234.218.66:8084/play/a07g/index.m3u8> | 3.ª spa | ALCATEL UNIVISION MD1 |
| 9 | 181.78.14.26:4000 | ZXGOLDEN | <http://181.78.14.26:4000/play/a0a4/index.m3u8> | 3.ª spa, 4.ª eng | Golden ZX (respaldo de Golden) |
| 10 | 181.78.14.26:4000 | ZXGOLDEN EDGE | <http://181.78.14.26:4000/play/a0a5/index.m3u8> | 3.ª spa, 4.ª eng | Golden Edge ZX (respaldo de Golden Edge) |
| 11 | 181.78.14.26:4000 | ZXTELEHIT | <http://181.78.14.26:4000/play/a0a7/index.m3u8> | 3.ª spa | Telehit ZX (respaldo de Telehit) |
| 12 | 181.78.14.26:4000 | ZXDEPELICULA | <http://181.78.14.26:4000/play/a0a6/index.m3u8> | 3.ª spa | DEPELICULA |
| 13 | 181.78.14.26:4000 | ZXESTRELLAS | <http://181.78.14.26:4000/play/a0a2/index.m3u8> | 3.ª spa | ESTRELLAS |
| 14 | 181.78.14.26:4000 | ZXTLNOVELAS | <http://181.78.14.26:4000/play/a0ba/index.m3u8> | 3.ª spa | TLNOVELAS |
| 15 | 181.78.14.26:4000 | ZXUNIVISION | <http://181.78.14.26:4000/play/a0a8/index.m3u8> | 3.ª spa | UNIVISION |
| 16 | 181.78.14.26:4000 | @DIG - CARACOL TV HD | <http://181.78.14.26:4000/play/a02r/index.m3u8> | 2.ª eng | CARACOL TV |
| 17 | 138.59.177.78:9999 | GOLDEN EDGE-IXP | <http://138.59.177.78:9999/play/a07p/index.m3u8> | única spa | Golden Edge |

## Propuesta (sin ejecutar cambios)

1. **Copias con 5.1 como única/primera pista**: Cinecanal (`a094`), Golden Edge
   (`a0ab` y `GOLDEN PLUS` `ca078`), Telehit (`ca065` y `a009`) ya están en
   `backups.json` con `audio_channels=6`; si la app reproduce la 1.ª pista, esas
   copias dan 5.1 directo, mientras que Golden, Golden Edge y Telehit en Lista 1 lo
   traen en la 3.ª/4.ª (la app reproduciría estéreo por defecto). Merece la pena
   confirmar clonado/audio y valorar priorizarlas para 5.1.
2. **Golden Edge 138.59 (`a07p`, `GOLDEN EDGE-IXP`)**: única pista AC3 6ch y ficha
   de catálogo `Golden Edge` (`PublicDirect.433bb3…`), pero **no** está en
   `backups.json`. Candidata a respaldo 5.1 directo de Golden Edge; revisar si es
   clon y si conviene incorporarla a respaldos.
3. **Copias con 5.1 en pista 3.ª/4.ª**: Golden ZX, Golden Edge ZX y Telehit ZX ya
   son copias en `backups.json` (con `audio_channels=2`, porque la medición mira
   solo la 1.ª pista). Sirven como respaldo 5.1 solo si la app permite/deja elegir
   la pista; si no, no aportan sobre las actuales. Lo mismo aplica a las 8
   `ALCATEL …` de 177.234.218.66 (fichas de catálogo fuera de Lista 1 salvo Bitme,
   que es ficha Lista 2 n.º 88).
4. **Canales de catálogo fuera de Lista 1 con 5.1 secundario**: `DEPELICULA`,
   `ESTRELLAS`, `TLNOVELAS`, `UNIVISION`, `CARACOL TV` (en 181.78.14.26) y
   `ALCATEL BANDAMAX`, `ALCATEL DE PELICULA`, `ALCATEL DISTRITO COMEDIA MD2`,
   `ALCATEL LAS ESTRELLAS MD2`, `ALCATEL TELENOVELAS MD 2`, `ALCATEL UNIVISION MD1`
   (en 177.234.218.66). Son fichas existentes que no están en Lista 1; si el usuario
   quiere ampliar la lista de canales 5.1, son las candidatas a revisar en la app,
   sabiendo que el 5.1 está detrás de estéreo.
5. **`ALCATEL ADRENALINA`** (`a0a0`) es la única señal 5.1 sin ficha en
   `channel-catalog.m3u`; si interesa habría que crear ficha (logo/EPG) y decidir
   si se agrega. No se agregó.
6. **Medición de calidad de respaldos**: `measure_backup_quality.py` guarda
   `audio_channels` de la 1.ª pista; por eso Golden ZX/Edge ZX/Telehit ZX figuran
   con 2. Si se quiere que el ranking valore el 5.1 secundario, habría que ampliar
   la medición a todas las pistas (fuera del alcance de esta revisión).
7. **Sin cambios** en `backups.json`, `stream-overrides.json`, listas, layout ni
   ranking; ningún canal nuevo. Las 10 que ya eran 5.1 siguen igual; lo nuevo es
   evidencia para decidir.

## Qué se probó y qué no

- **Playlists**: se descargaron las 5 públicas (hashes SHA-256 y nº de entradas en
  el contrato); las copias del barrido coinciden byte a byte con las de la base.
  1030 entradas, 16 de adultos: 10 `ADULTOS 1..10` omitidas y 6 nombradas
  sondeadas en la tanda dirigida por decisión del escaneo (ninguna con 5.1).
- **Método**: `ffprobe -select_streams a` sobre cada URL, leyendo **todas** las
  pistas; 5.1 = alguna pista con `channels >= 6`. Concurrencia 4, 150 ms entre
  inicios, timeout 18 s. Las señales con 5.1 se leyeron dos veces; en el barrido
  priorizado los errores no se reintentaron; en el piloto de 181.78.14.26 y en la
  tanda dirigida sí (una vez). Se deduplicó por URL y se omitieron las 10 `ADULTOS`.
- **Cobertura completa**: 177.234.218.66:8084 (77/77 no adultas) y
  181.78.14.26:4000 (137/137).
- **Cobertura parcial**:
  - 181.78.8.199:8000: 97/195 (todos los principales/copias + 23 extras);
    **98 extras sin probar** (p. ej. `DEPELICULA`, `DISTRITO COMEDIA`, Disney,
    MTV, Nick, Discovery Kids).
  - 181.78.106.127:5000: 71/226 (todos los principales/copias + 35 extras + 2
    adultas); **155 extras sin probar**.
  - 138.59.177.78:9999: 18/385 (14 dirigidas + 4 adultas); **367 sin probar**
    (extras y la mayoría de copias; los 9 principales de Lista 1 ya estaban en el
    scan previo).
- **No se probó**: las 10 `ADULTOS 1..10`; las URLs sin sondear listadas arriba;
  audio real/clonado (solo pistas de ffprobe), video, EPG, calidad, ni si la app
  reproduce la pista 5.1. Tampoco se escanearon puertos ni rutas de administración,
  ni se usaron credenciales.
- **Límite de la evidencia**: una lectura de ffprobe con `channels >= 6` no prueba
  que el contenido sea 5.1 real ni que suene en 5.1; y que una copia tenga 5.1 en
  la 3.ª pista no implica que la app la use por defecto.

## Reproducir

```bash
# Simulación: no sale a la red ni ejecuta ffprobe
python tools/probe_ip_51.py --playlists-dir outputs/ip51-fresh --include-named-adult

# Host 181.78.14.26:4000 completo (137/137, con reintento de errores)
python tools/probe_ip_51.py --execute --host 181.78.14.26:4000 --include-named-adult \
  --prior-scan <ruta>/lista1-audio-scan.json --out outputs/pilot-14.26.json

# Barrido priorizado: 177 completo + 8.199 y 106.127 (240 URLs, 4 workers, sin reintentar errores)
python tools/probe_ip_51.py --execute --host 177.234.218.66:8084 \
  --host 181.78.8.199:8000 --host 181.78.106.127:5000 --limit 240 \
  --include-named-adult --no-retry-errors \
  --prior-scan <ruta>/lista1-audio-scan.json --out outputs/scan-ip-51-priority.json

# Tanda dirigida (adultos nombrados y variantes clave; lista de --only-url en el contrato)
python tools/probe_ip_51.py --execute --playlists-dir outputs/ip51-fresh \
  --include-named-adult --only-url <url> --only-url <url> ... \
  --prior-scan <ruta>/lista1-audio-scan.json --out outputs/scan-ip-51-targeted.json
```

El detalle por URL (nombre, URL, pistas, 5.1 sí/no, error, intentos y si estaba en
Lista 1/backups) está en `entries` del contrato; las 27 con 5.1, en `findings51`.
