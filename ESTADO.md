# ESTADO.md — Lista M3U hoy

Qué hay **ahora** y qué falta; al cambiar algo se reemplaza lo que dejó de ser cierto (historia:
commits y `docs/archivo/`). Cómo trabajar: `AGENTS.md`. Reglas: `REGLAS.md`. App hermana:
`SPxMM3R1/vibem3u` (su `ESTADO.md`).

## Listas publicadas

- Guía (`epg.xml`, `epg-2.xml`), catálogo y estado de guía viven en el release `datos`
  (`datos_release.py`), no en git: los escritores ya no commitean esos archivos y
  `datos-generados.yml` sube el snapshot; ya no hay copias en git.
- **Lista 1**: 121 canales sin huecos (5 TvVoo, clave en `orders`); nombre sin coletilla de
  país salvo ESPN Premium Chile/Argentina. 2026-12-13: 20 señales distintas de Lista 2
  tras su canal («B/C/D», «Dual», «Norte», CNN en Español; las del bloque de nuevas con ficha
  nueva en el catálogo) y 77 clones a `backups.json` (`contracts/*-20261213.json`). Grupos en orden: Nacionales, Noticias nacionales, Noticias internacionales,
  Internacional, Deportes, Cine, Series, Documentales, Infantil, Música, Adultos; español
  primero en cada grupo. Deportes abre con ESPN 1–8 (ESPN 8 The Ocho: logo propio, guía
  EPGShare US2, evento como título por `EVENT_TITLE_CHANNEL_RULES`), ESPN Premium ×2 y TNT
  Sports Premium; luego Sky, TNT Sports, DAZN F1, Eurosport y Red Bull.
- **Lista 2**: A–Z con calidad, logo de la familia ESPN; desde 2026-12-13 incluye 44 señales
  FX de la papelera sin probar (`docs/decisiones-por-canal.md`).
  Bloque TvVoo apagado (`docs/tvvoo.md`). Señales nuevas de paneles (sin ZX/Z/IXP, ya en
  Lista 1) en `data/lista2-nuevas.m3u`, al final con `x-vibem3u-block="nuevas"` (los
  publicadores las conservan; la papelera de la app las pasa a
  `data/lista2-nuevas-papelera.m3u`), con logo sin marca (`lista2/texto-*`). Su fila activa
  del layout (espejo ESPN 6HD) no entra en las órdenes web.
- Respaldos que no son canales: CHV HD (IP 91.206 y 83.69) y Adult Swim IXP. Sin audio por
  pedido: TVN, Telehit, Mega (3 IP, Movistar), Warner.
- **Mejor versión**: estabilidad/calidad 50/50; calidad 25% alto +25% Mbps +50% visual
  (+AC3), promedio 4 días. Gana (+10) en 2 fechas, salvo a mano. Papelera: 7
  días sin abrir si abrió alguna vez desde GitHub, ESPN fuera de 720p60 (`docs/respaldos.md`).
- **Recuperables**: 5 XITE + M1/M2 en `data/canales-recuperables.json`; Hits sigue en Lista 1.
  XITE Rock x Metal fue a papelera desde la app (2026-12-12).
- Proveedores: TvVoo por ruta directa (`tvvoo://`, VibeM3U 0.6.59+; instancia pública
  retirada); Highfly con el código gratuito del usuario en `HIGHFLY_MANIFEST_URL`. El runner
  ya no consulta la señal Highfly: la app la consulta al abrir el canal (Premium se pega en cada TV). Nauta y M6Foot no existen.
- La app lee `data/app-layout.json` (activas y ocultas); el layout completo tiene ~16.000
  filas casi todas borradas, `order` 1..N sin repetir.

## Guía (EPG)

- Lista 1: todos con programación y dos fuentes independientes por canal. Con una sola fuente
  (ninguna guía pública coincide aún): La Red, Star TVE, ESPN Premium ×2, Universal TV,
  Discovery, ID, Warner, Real Wild, XITE Hits Germany, Music Box ×2, Qello, Stingray
  iConcerts, RedBull TV Español, Venus y Brazzers.
- Red Bull TV Español y World: fuente de 16–24 h, exigencia 12 h
  (`EPG_SOURCE_LIMITED_COVERAGE`); ninguna otra coincide (Roku, Pluto, EPGShare).
- Autentic History: WhaleTV+ con respaldo Samsung GB.
- **TVN3**: parser Zapping nuevo; Claro Chile vacío. Solo Actions desde
  2026-12-12: captura 03:00 + OCR con respaldo `tvn3-parrilla-dispatch.yml`.
- `epg-alertas.yml` (01:00 y 13:00 UTC) abre «Fuentes EPG caídas» con feeds caídos, canales
  <6 h y los de una sola fuente.

## Robots (Actions)

- Pruebas sin total fijo de Lista 1 (la papelera de la app lo cambia); nada corre tras un
  pedido cancelado.

## Pendientes y decisiones abiertas

- **EPG según fuente**: La Red de madrugada puede figurar con «hueco» sin faltar guía.
- **Clones**: 21 pares de Lista 2 sin medir (`AGENTS.md`).
- es2 muerto desde 2026-11-06; sigue configurado para DAZN F1 y Eurosport sin aportar.
- **RWND**: usa `/senal/m3u/playlist.m3u8` (`/stream/hls` da 502 fuera del navegador); falta
  confirmarla en la TV.
- **Logos**: manda `logoPath` (app ≥0.6.84). Lista 1: 95 SVG para 101 filas, 31/37 revisados;
  faltan Sky ×4, Real Wild y RedBull; H2 aproximado; rutas en PNG, sin re-sello ni release
  (`docs/lista1-vectorial-candidatos.md`). Familias HBO, ESPN y Golden al píxel
  (`docs/decisiones-por-canal.md`); HBO Family/Pop/Xtreme: texto inferior al tamaño/posición
  oficial.
- **Logo provisional**: Win Sports (Lista 2) usa `logos/espn-3.png`.

## Cómo trabaja el usuario (ambos proyectos)

- Responder en **español de Chile, tuteando**; nunca en inglés.
- **Diseño**: primero mockup (imagen); código, compilación o publicación solo con «aplícalo»
  («Sí» no cuenta).
- **No usar el PC del usuario para automatizar** (tareas ni servicios locales): todo en GitHub
  Actions. Para diagnosticar fuera de Chile, rama temporal con workflow `on: push` que se
  borra después.
- Antes de decir que un canal o fuente no funciona: comprobarlo más de una vez y decir «en este
  momento».
- Nunca force-push ni nada destructivo sin confirmación; nunca tokens, credenciales ni URL
  firmadas.
- Versiones de la app: solo sube el último número, salvo decisión contraria del usuario.
- No proponer de nuevo mostrar el `<sub-title>` de la guía en la app («Déjalo como está»).

## Entorno de trabajo

- Windows; repos en `D:\Users\SP4MM3R\Documents\Codex\` (`Lista M3U`, `VibeM3U`); Git Bash,
  PowerShell y `gh` autenticado.
- Disco D: se ha llenado más de una vez: si un commit falla por espacio, avisar al usuario y no
  borrar nada suyo. Manda `origin/main`, no una copia vieja en otro disco.
- Mockups: HTML renderizado con Edge headless (`Start-Process msedge.exe --headless=new
  --screenshot=... -Wait`, con `--user-data-dir` nuevo por captura).
