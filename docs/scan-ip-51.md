# Escaneo de audio 5.1 en las playlists públicas de cinco IPs

Revisión hecha el **2026-12-28**, en solo lectura y **sin credenciales**, sobre las
playlists públicas `/playlist.m3u8` de `177.234.218.66:8084`, `181.78.8.199:8000`,
`181.78.106.127:5000`, `138.59.177.78:9999` y `181.78.14.26:4000`.
Evidencia completa: [`contracts/scan-ip-51-20261228.json`](../contracts/scan-ip-51-20261228.json).
Para repetir o ampliar: [`tools/probe_ip_51.py`](../tools/probe_ip_51.py).

## Resultado

- **41 URLs con 5.1** detectado (cualquier pista de audio con 6 o más canales; todas
  leídas dos veces y confirmadas):
  - **10 ya conocidas**: las 4 principales de Lista 1 en `177.234.218.66:8084`
    (Golden, Golden Edge, Telehit y Telehit Música), Star Channel en
    `181.78.8.199:8000` y las 5 copias de `backups.json` con `audio_channels=6`
    (Cinecanal; Golden Edge en 181.78.8.199 y 181.78.106.127; Telehit en
    181.78.106.127 y 138.59.177.78).
  - **31 nuevas** (no estaban como 5.1 en el scan de Lista 1 ni en `backups.json`):
    8 en `177.234.218.66:8084`, 3 en `181.78.8.199:8000`, 5 en
    `181.78.106.127:5000`, 7 en `138.59.177.78:9999` y 8 en `181.78.14.26:4000`.
- **Cobertura completa**: las **1020 URLs únicas** de las 5 playlists fueron
  sondeadas (100 %): 896 con lectura válida y **124 con error** de apertura
  (113 con 404, 6 por timeout y 5 por error de red `-138`). No quedó ninguna URL
  sin intentar.
- **Dónde está la 5.1**: 14 señales la traen como **única o primera pista**
  (8 nuevas + Star Channel y las 5 copias de respaldo); las otras **27** la traen
  en pista **secundaria** (3.ª/4.ª detrás de estéreo; 2.ª en `@DIG - CARACOL TV HD`).
  Si la app reproduce la primera pista, esas 27 no entregan 5.1 por defecto.
- **Cambios posteriores** (pedido «Hazlo»): la medición ahora guarda `audio_51` y el
  ranking da +5 si **cualquier** pista trae 5.1 (ver `docs/respaldos.md`);
  `GOLDEN EDGE-IXP` se confirmó clon y se agregó como respaldo de Golden Edge. El
  escaneo en sí no modificó listas, layout ni canales.

## Cobertura por IP

| Host | Entradas | `ADULTOS` omitidas | URLs únicas | Sondeadas | OK | Error | Con 5.1 | Nuevas | Sin sondear |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 177.234.218.66:8084 | 87 | 10 | 77 | 77 | 74 | 3 | 12 | 8 | 0 |
| 181.78.8.199:8000 | 195 | 0 | 195 | 195 | 183 | 12 | 6 | 3 | 0 |
| 181.78.106.127:5000 | 226 | 0 | 226 | 226 | 222 | 4 | 7 | 5 | 0 |
| 138.59.177.78:9999 | 385 | 0 | 385 | 385 | 289 | 96 | 8 | 7 | 0 |
| 181.78.14.26:4000 | 137 | 0 | 137 | 137 | 128 | 9 | 8 | 8 | 0 |
| **Total** | **1030** | **10** | **1020** | **1020** | **896** | **124** | **41** | **31** | **0** |

Las 16 entradas de adultos se trataron así: las 10 `ADULTOS 1..10` de
`177.234.218.66:8084` **se omitieron** (no se sondearon); las 6 nombradas
(`Playboy`, `VENUS`, `PlayBoy Latino`, `SexTream`) se sondearon en la tanda
dirigida **por decisión del escaneo** y ninguna dio 5.1 (Playboy y VENUS de
181.78.106.127 abren con audio AAC estéreo; las 4 de 138.59.177.78 dan 404).
«Adult Swim» se conservó como canal normal.
El 2026-12-30, a pedido del usuario, esas seis señales adultas se agregaron a
Lista 2 en el bloque de nuevas y ocultas por `adultos.json` (ver
`contracts/adultos-ac3-lista2-20261230.json`).

## Mapa IP → señales 5.1

Todas las lecturas de 5.1 son de este escaneo y están confirmadas por dos lecturas
válidas. «Conocida» = ya estaba como 5.1 en el scan de Lista 1 o en `backups.json`.
Las pistas se listan en orden; el códec es `ac3` salvo que se indique otro.

### 177.234.218.66:8084 — 77/77 sondeadas, 12 con 5.1 (4 conocidas + 8 nuevas)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| ALCATEL GOLDEN | <http://177.234.218.66:8084/play/a06x/index.m3u8> | 2spa, 2eng, 6spa, 6eng | 3.ª spa y 4.ª eng | Golden (Lista 1) | conocida |
| ALCATEL GOLDEN EDGE MD2 | <http://177.234.218.66:8084/play/a07x/index.m3u8> | 2spa, 2eng, 6spa, 6eng | 3.ª spa y 4.ª eng | Golden Edge (Lista 1) | conocida |
| ALCATEL TELEHIT URBANO MD 2 | <http://177.234.218.66:8084/play/a07s/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | Telehit (Lista 1) | conocida |
| ALCATEL TELEHIT MUSICA | <http://177.234.218.66:8084/play/a071/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | Telehit Música (Lista 1) | conocida |
| ALCATEL ADRENALINA | <http://177.234.218.66:8084/play/a0a0/index.m3u8> | 2spa, 2eng, 6spa | 3.ª spa | **sin ficha por URL** | **nueva** |
| ALCATEL BANDAMAX | <http://177.234.218.66:8084/play/a07y/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | ALCATEL BANDAMAX | **nueva** |
| ALCATEL BITME MD1 | <http://177.234.218.66:8084/play/a07f/index.m3u8> | 2spa, 2eng, 6spa | 3.ª spa | Bitme (ficha `ALCATEL BITME MD1`, Lista 2 n.º 88) | **nueva** |
| ALCATEL DE PELICULA | <http://177.234.218.66:8084/play/a07p/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | ALCATEL DE PELICULA | **nueva** |
| ALCATEL DISTRITO COMEDIA MD2 | <http://177.234.218.66:8084/play/a07q/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | ALCATEL DISTRITO COMEDIA MD2 | **nueva** |
| ALCATEL LAS ESTRELLAS MD2 | <http://177.234.218.66:8084/play/a07h/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | ALCATEL LAS ESTRELLAS MD2 | **nueva** |
| ALCATEL TELENOVELAS MD 2 | <http://177.234.218.66:8084/play/a07r/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | ALCATEL TELENOVELAS MD 2 | **nueva** |
| ALCATEL UNIVISION MD1 | <http://177.234.218.66:8084/play/a07g/index.m3u8> | 2spa, 2eng, 6spa | 3.ª spa | ALCATEL UNIVISION MD1 | **nueva** |

Los otros **62** URLs que abrieron (MPTS, `X …`, `Z …`, el resto de `ALCATEL …`,
etc.) no tienen ninguna pista de 5.1. Quedaron **3 errores**, todos `MPTS` con 404
(`MPTS 1 AMC`, `MPTS 2 AMC SERIES`, `MPTS 2 GURMET`).

### 181.78.8.199:8000 — 195/195 sondeadas, 6 con 5.1 (3 conocidas + 3 nuevas)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| STARCHANNEL | <http://181.78.8.199:8000/play/a0i9/index.m3u8> | 6spa, 2eng | **1.ª spa** | Star Channel (Lista 1) | conocida |
| Cinecanal HD | <http://181.78.8.199:8000/play/a094/index.m3u8> | 6spa | única | Cinecanal (respaldo) | conocida |
| GOLDEN EDGE | <http://181.78.8.199:8000/play/a0ab/index.m3u8> | 6spa | única | Golden Edge (respaldo) | conocida |
| TELEVISA CON ENTRETEIMENT | <http://181.78.8.199:8000/play/a0av/index.m3u8> | 2spa, 2eng, 6spa | 3.ª spa | **sin ficha por URL** (feed Televisa) | **nueva** |
| TELEVISA DE 3 CANALES | <http://181.78.8.199:8000/play/a0at/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | **sin ficha por URL** (feed Televisa) | **nueva** |
| UNIVISION | <http://181.78.8.199:8000/play/a0er/index.m3u8> | 6spa | única | sin ficha por URL (UNIVISION existe por otras URLs) | **nueva** |

Las demás copias de Golden, Golden Edge, Cinecanal y Telehit Música abrieron
**sin 5.1** (estéreo). Los **12 errores**: 8 con 404 (`Discoveryhh`, `HISTORY 1
(PRINCIPAL)`, `HISTORY1`, `history`, `IVC`, `OLE 1`, `TELEVISA 1`, `TLC`), 3 por
timeout (`CITY ENVIADO`, `CITY ENVIADO ENVIAR`, `CRISTOVISION`) y 1 por `-138`
(`DEPELICULA`). Los otros 177 URLs que abrieron no tienen 5.1.

### 181.78.106.127:5000 — 226/226 sondeadas, 7 con 5.1 (2 conocidas + 5 nuevas)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| GOLDEN PLUS | <http://181.78.106.127:5000/play/ca078/index.m3u8> | 6spa | única | Golden Plus (respaldo de Golden Edge) | conocida |
| TELEHIT | <http://181.78.106.127:5000/play/ca065/index.m3u8> | 6spa | única | Telehit (respaldo) | conocida |
| BANDAMAX | <http://181.78.106.127:5000/play/ca064/index.m3u8> | 6spa | **única** | Bandamax | **nueva** |
| DISTRITO COMEDIA | <http://181.78.106.127:5000/play/ca055/index.m3u8> | 6spa | **única** | Distrito Comedia | **nueva** |
| ESTRELLAS | <http://181.78.106.127:5000/play/a006/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | ESTRELLAS | **nueva** |
| TLNOVELAS | <http://181.78.106.127:5000/play/ca013/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | TLNOVELAS | **nueva** |
| TUDN (MX) | <http://181.78.106.127:5000/play/ca025/index.m3u8> | 6spa | **única** | TUDN (MX) | **nueva** |

`Golden` (`ca076`), `STAR CHANNEL`, `CineCanal`, `Cinecanal HD`, `DHE`, `TNT`,
`TNT Series`, etc. abrieron **sin 5.1**. Las 2 adultas nombradas (`Playboy`,
`VENUS`) tampoco tienen 5.1. Los **4 errores** son 404: `CNBC`, `DSPORT
ARGENTINA`, `Teen Nick HD` y `comedi central`.

### 138.59.177.78:9999 — 385/385 sondeadas, 8 con 5.1 (1 conocida + 7 nuevas)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| TELEHIT | <http://138.59.177.78:9999/play/a009/index.m3u8> | 6spa | única | Telehit (respaldo) | conocida |
| BANDA MAX-IXP | <http://138.59.177.78:9999/play/a090/index.m3u8> | 6spa | **única** | BANDA MAX | **nueva** |
| CANAL DE LAS ESTRELLAS-IXP | <http://138.59.177.78:9999/play/a03r/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | CANAL DE LAS ESTRELLAS | **nueva** |
| DISTRITO COMEDIA | <http://138.59.177.78:9999/play/a005/index.m3u8> | 6spa | **única** | Distrito Comedia | **nueva** |
| GOLDEN EDGE-IXP | <http://138.59.177.78:9999/play/a07p/index.m3u8> | 6spa | **única** | Golden Edge | **nueva** |
| TLNOVELAS-IXP | <http://138.59.177.78:9999/play/a09x/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | TLNOVELAS | **nueva** |
| TUDN-IXP | <http://138.59.177.78:9999/play/a07z/index.m3u8> | 6spa | **única** | TUDN | **nueva** |
| UNIVISION-IXP | <http://138.59.177.78:9999/play/a03c/index.m3u8> | 2spa, 2eng, 6spa | 3.ª spa | UNIVISION | **nueva** |

En este host se sondearon las 385 URLs; **96 errores** (95 con 404 y 1 timeout),
la mayoría en extras y copias: solo 289 abrieron. Entre los 404 están `STAR
CHANNEL HD` (`a0ea`) y las 4 adultas nombradas. `TELEHIT MUSICA`, `GOLDEN-IXP`,
`STAR CHANNEL-IXP`, `GOLDEN PREMIER-IXP`, `GOLDEN PREMIER 2-IXP`, `CINECANAL-IXP`,
`3 CINECANAL HD`, `3 STAR CHANNEL HD`, `1 STAR CHANNEL`, `4 Golden` y
`CARACOL-IXP` abrieron sin 5.1.

### 181.78.14.26:4000 — 137/137 sondeadas, 8 con 5.1 (8 nuevas)

| Señal | URL | Pistas de audio | 5.1 | Corresponde a | Estado |
| --- | --- | --- | --- | --- | --- |
| ZXGOLDEN | <http://181.78.14.26:4000/play/a0a4/index.m3u8> | 2spa, 2eng, 6spa, 6eng | 3.ª spa y 4.ª eng | Golden ZX (respaldo de Golden) | **nueva** |
| ZXGOLDEN EDGE | <http://181.78.14.26:4000/play/a0a5/index.m3u8> | 2spa, 2eng, 6spa, 6eng | 3.ª spa y 4.ª eng | Golden Edge ZX (respaldo de Golden Edge) | **nueva** |
| ZXTELEHIT | <http://181.78.14.26:4000/play/a0a7/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | Telehit ZX (respaldo de Telehit) | **nueva** |
| ZXDEPELICULA | <http://181.78.14.26:4000/play/a0a6/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | DEPELICULA | **nueva** |
| ZXESTRELLAS | <http://181.78.14.26:4000/play/a0a2/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | ESTRELLAS | **nueva** |
| ZXTLNOVELAS | <http://181.78.14.26:4000/play/a0ba/index.m3u8> | 2spa, 2spa, 6spa | 3.ª spa | TLNOVELAS | **nueva** |
| ZXUNIVISION | <http://181.78.14.26:4000/play/a0a8/index.m3u8> | 2spa, 2eng, 6spa | 3.ª spa | UNIVISION | **nueva** |
| @DIG - CARACOL TV HD | <http://181.78.14.26:4000/play/a02r/index.m3u8> | mp2 2spa, ac3 6eng | 2.ª eng | CARACOL TV | **nueva** |

Las copias `@DIG - GOLDEN HD`, `@DIG - GOLDEN EDGE HD` y `@DIG - TELEHIT` tienen 4/3
pistas pero **todas estéreo** (mp2 2 canales): no son 5.1. Lo mismo `ZXHISTORY`,
`@DIG - HISTORY HD` y el resto de copias de History (pistas estéreo, incluidas
`aac`/`ac3` de 2 canales). Los **9 errores**: 3 con 404, 2 por timeout y 4 por
`-138` (ver contrato).

## Señales 5.1 nuevas (31)

Todas se leyeron dos veces. «Ficha» es la coincidencia por URL en
`channel-catalog.m3u` (catálogo publicado, leído del checkout principal; no está
versionado en git). Ninguna estaba en Lista 1 ni en `2.m3u`; 3 ya eran copias de
`backups.json` (Golden ZX, Golden Edge ZX y Telehit ZX, marcadas con
`audio_channels=2` porque en ese momento la medición de respaldos solo miraba la
1.ª pista; después se amplió a todas con `audio_51`, ver `docs/respaldos.md`) y
`GOLDEN EDGE-IXP` se agregó después como respaldo (ver «Propuesta y cambios
aplicados»). **27 de las 31 tienen ficha por URL**; las 4 sin coincidencia exacta
por URL son `ALCATEL ADRENALINA`, `TELEVISA CON ENTRETEIMENT`, `TELEVISA DE 3
CANALES` y `UNIVISION` (`a0er`).

| # | Host | Señal | URL | 5.1 | Ficha/catálogo |
| ---: | --- | --- | --- | --- | --- |
| 1 | 177.234.218.66:8084 | ALCATEL ADRENALINA | <http://177.234.218.66:8084/play/a0a0/index.m3u8> | 3.ª spa | sin ficha por URL |
| 2 | 177.234.218.66:8084 | ALCATEL BANDAMAX | <http://177.234.218.66:8084/play/a07y/index.m3u8> | 3.ª spa | ALCATEL BANDAMAX |
| 3 | 177.234.218.66:8084 | ALCATEL BITME MD1 | <http://177.234.218.66:8084/play/a07f/index.m3u8> | 3.ª spa | Bitme |
| 4 | 177.234.218.66:8084 | ALCATEL DE PELICULA | <http://177.234.218.66:8084/play/a07p/index.m3u8> | 3.ª spa | ALCATEL DE PELICULA |
| 5 | 177.234.218.66:8084 | ALCATEL DISTRITO COMEDIA MD2 | <http://177.234.218.66:8084/play/a07q/index.m3u8> | 3.ª spa | ALCATEL DISTRITO COMEDIA MD2 |
| 6 | 177.234.218.66:8084 | ALCATEL LAS ESTRELLAS MD2 | <http://177.234.218.66:8084/play/a07h/index.m3u8> | 3.ª spa | ALCATEL LAS ESTRELLAS MD2 |
| 7 | 177.234.218.66:8084 | ALCATEL TELENOVELAS MD 2 | <http://177.234.218.66:8084/play/a07r/index.m3u8> | 3.ª spa | ALCATEL TELENOVELAS MD 2 |
| 8 | 177.234.218.66:8084 | ALCATEL UNIVISION MD1 | <http://177.234.218.66:8084/play/a07g/index.m3u8> | 3.ª spa | ALCATEL UNIVISION MD1 |
| 9 | 181.78.8.199:8000 | TELEVISA CON ENTRETEIMENT | <http://181.78.8.199:8000/play/a0av/index.m3u8> | 3.ª spa | sin ficha por URL |
| 10 | 181.78.8.199:8000 | TELEVISA DE 3 CANALES | <http://181.78.8.199:8000/play/a0at/index.m3u8> | 3.ª spa | sin ficha por URL |
| 11 | 181.78.8.199:8000 | UNIVISION | <http://181.78.8.199:8000/play/a0er/index.m3u8> | **única** | sin ficha por URL |
| 12 | 181.78.106.127:5000 | BANDAMAX | <http://181.78.106.127:5000/play/ca064/index.m3u8> | **única** | Bandamax |
| 13 | 181.78.106.127:5000 | DISTRITO COMEDIA | <http://181.78.106.127:5000/play/ca055/index.m3u8> | **única** | Distrito Comedia |
| 14 | 181.78.106.127:5000 | ESTRELLAS | <http://181.78.106.127:5000/play/a006/index.m3u8> | 3.ª spa | ESTRELLAS |
| 15 | 181.78.106.127:5000 | TLNOVELAS | <http://181.78.106.127:5000/play/ca013/index.m3u8> | 3.ª spa | TLNOVELAS |
| 16 | 181.78.106.127:5000 | TUDN (MX) | <http://181.78.106.127:5000/play/ca025/index.m3u8> | **única** | TUDN (MX) |
| 17 | 138.59.177.78:9999 | BANDA MAX-IXP | <http://138.59.177.78:9999/play/a090/index.m3u8> | **única** | BANDA MAX |
| 18 | 138.59.177.78:9999 | CANAL DE LAS ESTRELLAS-IXP | <http://138.59.177.78:9999/play/a03r/index.m3u8> | 3.ª spa | CANAL DE LAS ESTRELLAS |
| 19 | 138.59.177.78:9999 | DISTRITO COMEDIA | <http://138.59.177.78:9999/play/a005/index.m3u8> | **única** | Distrito Comedia |
| 20 | 138.59.177.78:9999 | GOLDEN EDGE-IXP | <http://138.59.177.78:9999/play/a07p/index.m3u8> | **única** | Golden Edge |
| 21 | 138.59.177.78:9999 | TLNOVELAS-IXP | <http://138.59.177.78:9999/play/a09x/index.m3u8> | 3.ª spa | TLNOVELAS |
| 22 | 138.59.177.78:9999 | TUDN-IXP | <http://138.59.177.78:9999/play/a07z/index.m3u8> | **única** | TUDN |
| 23 | 138.59.177.78:9999 | UNIVISION-IXP | <http://138.59.177.78:9999/play/a03c/index.m3u8> | 3.ª spa | UNIVISION |
| 24 | 181.78.14.26:4000 | ZXGOLDEN | <http://181.78.14.26:4000/play/a0a4/index.m3u8> | 3.ª spa, 4.ª eng | Golden ZX (respaldo de Golden) |
| 25 | 181.78.14.26:4000 | ZXGOLDEN EDGE | <http://181.78.14.26:4000/play/a0a5/index.m3u8> | 3.ª spa, 4.ª eng | Golden Edge ZX (respaldo de Golden Edge) |
| 26 | 181.78.14.26:4000 | ZXTELEHIT | <http://181.78.14.26:4000/play/a0a7/index.m3u8> | 3.ª spa | Telehit ZX (respaldo de Telehit) |
| 27 | 181.78.14.26:4000 | ZXDEPELICULA | <http://181.78.14.26:4000/play/a0a6/index.m3u8> | 3.ª spa | DEPELICULA |
| 28 | 181.78.14.26:4000 | ZXESTRELLAS | <http://181.78.14.26:4000/play/a0a2/index.m3u8> | 3.ª spa | ESTRELLAS |
| 29 | 181.78.14.26:4000 | ZXTLNOVELAS | <http://181.78.14.26:4000/play/a0ba/index.m3u8> | 3.ª spa | TLNOVELAS |
| 30 | 181.78.14.26:4000 | ZXUNIVISION | <http://181.78.14.26:4000/play/a0a8/index.m3u8> | 3.ª spa | UNIVISION |
| 31 | 181.78.14.26:4000 | @DIG - CARACOL TV HD | <http://181.78.14.26:4000/play/a02r/index.m3u8> | 2.ª eng | CARACOL TV |

## Propuesta y cambios aplicados

1. **GOLDEN EDGE-IXP**: verificado como clon de Golden Edge (dos pasadas de audio
   5.1 español, correlación 1,0000 y mismo TS en la pasada 2) y agregado como
   respaldo de Golden Edge, protegido en `contracts/respaldos-protegidos.json`.
   Queda sin `quality` hasta la próxima medición; la fila del layout sigue `deleted`.
2. **5.1 directo (única o primera pista)**: además de Star Channel y de las 5 copias
   ya marcadas con `audio_channels=6` (Cinecanal `a094`, Golden Edge `a0ab` y
   `GOLDEN PLUS` `ca078`, Telehit `ca065` y `a009`), aparecen 8 URLs nuevas con 5.1
   directo: `GOLDEN EDGE-IXP` (ya agregada), `BANDA MAX-IXP`, `DISTRITO COMEDIA` en
   106.127 y 138.59, `TUDN-IXP`, `TUDN (MX)`, `BANDAMAX` (106.127) y `UNIVISION`
   (8.199). Las otras 7 URLs con 5.1 directo no están activas en Lista 1 ni Lista 2
   (son fichas borradas de la antigua Lista 2); no se agregaron como canales.
3. **5.1 en pista secundaria**: las 23 señales nuevas restantes y las 4 principales
   de Lista 1 (Golden, Golden Edge, Telehit y Telehit Música) lo traen en la
   3.ª/4.ª pista. La medición ahora guarda `audio_51` y el ranking cuenta cualquier
   pista, pero la app puede seguir eligiendo la 1.ª pista por defecto. Las copias ZX
   y `GOLDEN EDGE-IXP` aprovechan el 5.1 en la próxima medición.
4. **Canales de catálogo fuera de lista**: las fichas nuevas (`BANDA MAX`, `DISTRITO
   COMEDIA`, `TUDN`, `ESTRELLAS`, `TLNOVELAS`, `UNIVISION`, `ALCATEL ...`,
   `DEPELICULA`, `CARACOL TV`, `Golden ZX`, etc.) corresponden a filas `deleted` de
   la antigua Lista 2 (o de Lista 1 en las ZX). No se reactivaron; si se quiere
   ampliar las listas con 5.1 son las candidatas a revisar en la app. Las 4 señales
   sin ficha por URL (`ALCATEL ADRENALINA`, feeds `TELEVISA`, `UNIVISION` `a0er`)
   necesitarían ficha o mapeo.
5. **Estado final**: el escaneo fue solo lectura. Después, por «Hazlo», se agregó
   `GOLDEN EDGE-IXP` como respaldo y se amplió la medición/ranking; no se agregaron
   canales ni se reactivaron filas (`docs/respaldos.md`, `docs/decisiones-por-canal.md`).

## Qué se probó y qué no

- **Playlists**: se descargaron las 5 públicas (hashes SHA-256 y nº de entradas en
  el contrato) y se sondearon **las 1020 URLs únicas**: 1030 entradas, 16 de
  adultos (10 `ADULTOS 1..10` omitidas; 6 nombradas sondadas en la tanda dirigida
  por decisión del escaneo, ninguna con 5.1).
- **Método**: `ffprobe -select_streams a` sobre cada URL, leyendo **todas** las
  pistas; 5.1 = alguna pista con `channels >= 6`. Concurrencia 4, 150 ms entre
  inicios, timeout 18 s. Las señales con 5.1 se leyeron dos veces; las que no,
  una vez. El barrido inicial priorizó 240 URLs y no reintentó errores; la
  finalización (`--missing-from`, 620 URLs: 98 de 181.78.8.199, 155 de
  181.78.106.127 y 367 de 138.59.177.78) reintentó cada error una vez, igual que
  el piloto de 181.78.14.26 y la tanda dirigida. Se deduplicó por URL.
- **Errores finales**: 124 URLs no abrieron (113 con 404, 6 por timeout y 5 por
  error de red `-138`). Por host: 177.234.218.66 3; 181.78.8.199 12; 181.78.106.127
  4; 138.59.177.78 96; 181.78.14.26 9. El detalle por URL está en `entries` del
  contrato. Un error es «no abrió en la lectura final», no una prueba de que la
  señal esté caída.
- **Cobertura completa**: 177.234.218.66:8084 77/77, 181.78.8.199:8000 195/195,
  181.78.106.127:5000 226/226, 138.59.177.78:9999 385/385 y 181.78.14.26:4000
  137/137. **No quedó ninguna URL sin sondear**; las únicas entradas no probadas
  son las 10 `ADULTOS 1..10`.
- **Cruce con el catálogo**: se usó `channel-catalog.m3u` del checkout principal
  (17.539 fichas; sha256 en `catalogCrossCheck` del contrato). 27 de las 31
  señales nuevas tienen ficha por URL; las otras 4 no tienen coincidencia exacta
  por URL.
- **No se probó**: audio real (solo se leen pistas con ffprobe), clonado, video,
  EPG, calidad de imagen ni si la app reproduce la pista 5.1. Tampoco se
  escanearon puertos ni rutas de administración, ni se usaron credenciales.
- **Límites de la evidencia**: una lectura de ffprobe con `channels >= 6` no
  prueba que el contenido sea 5.1 real; y que una señal tenga 5.1 en la 3.ª pista
  no implica que la app lo use por defecto. Las lecturas corresponden al instante
  del sondeo.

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

# Finalización: las 620 URLs que quedaron con probed=false en el contrato previo
# (sin adultos; 8.199 + 106.127 + 138.59, con reintento de errores)
python tools/probe_ip_51.py --execute --playlists-dir outputs/ip51-fresh \
  --missing-from <contrato previo>.json \
  --prior-scan <ruta>/lista1-audio-scan.json --out outputs/scan-ip-51-completion.json
```

El detalle por URL (nombre, URL, pistas, 5.1 sí/no, error, intentos y si estaba en
Lista 1/backups) está en `entries` del contrato; las 41 con 5.1, en `findings51`.
