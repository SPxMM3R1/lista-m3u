# ESTADO.md — Lista M3U hoy

Qué hay **ahora** y qué falta; al cambiar algo se reemplaza lo que dejó de ser cierto (historia:
commits y `docs/archivo/`). Cómo trabajar: `AGENTS.md`. Reglas: `REGLAS.md`. App hermana:
`SPxMM3R1/vibem3u` (su `ESTADO.md`).

## Listas publicadas

- Guía (`epg.xml`, `epg-2.xml`), catálogo y estado de guía viven en el release `datos`
  (`datos_release.py`), no en git; `datos-generados.yml` sube el snapshot.
- **Lista 1**: 109 canales sin huecos (5 TvVoo, clave en `orders`). 2026-12-13: las 54 ocultas de Lista 2 pasaron a definitivas, junto a su canal con letra o al final de su grupo; A&E, Discovery Theater y la copia oculta de Playboy a la papelera; las 97 filas de Adultos en papelera pasaron a activas; 2026-12-14: 22 respaldos de FX, 5 de Playboy y 10 de Venus volvieron a `backups.json` y sus copias con letra a la papelera. Protegidos por `contracts/respaldos-protegidos.json` (717). Grupos en orden: Nacionales, Noticias nacionales, Noticias internacionales, Internacional, Deportes, Cine, Series, Documentales, Infantil, Música, Adultos; español. Clones con letra: 17 a respaldo (2026-12-18).
- **Lista 2**: 32 Stingray en prueba (`trial`) desde 2026-12-21, A–Z
  (`contracts/lista2-stingray-pruebas-20261221.json`); 4 copias de Concerts HD siguen de respaldo.
  Bloque TvVoo apagado.
- Respaldos que no son canales: CHV HD (91.206 y 83.69) y Adult Swim IXP. Sin audio por
  pedido: TVN, Telehit, Mega (3 IP, Movistar), Warner.
- **Mejor versión**: estabilidad/calidad 50/50, AC3, apertura, 1080i, fps, audio
  español; 3 mediciones/día; servidores alternados; TV cifrada (`tv`, cortes por hora si la app
  manda `visto`); cortes simultáneos de GitHub no cuentan; 90 s a las 3 que compiten. Gana (+10) 2 fechas, salvo a
  mano. Papelera: 7 días sin abrir (si abrió en GitHub) o ESPN no 720p60 (`docs/respaldos.md`); «quitado en la app» (pedido `trash-backup`) y «feed no Chile» no vuelven solos.
- **ESPN solo feed Chile** (2026-12-24): principal de ESPN = 190.60.46.228 (181.224.200.5 era
  Colombia); ESPN 5-IXP es Norte. Falta separar Chile/Sur en ESPN 2–7.
- **Recuperables**: 5 XITE + M1/M2 en `data/canales-recuperables.json`; Hits sigue en Lista 1.
  Rock x Metal en papelera (app).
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
- Nuevos de Lista 1 (2026-12-13): Studio Universal ×3 y TVMAX (PA1), Win Sports ×3 (CO1), Universal
  Cinema (MX1 −120 min). Sin guía aún: Syfy, Claro Sports 2, Win Sports+ y los que no abren.
- Atrescine: mi.tv `ar/a3cine` (fuente `mitv`, pedido 2026-12-20) con respaldo GatoTV `a3cine`.
- **TVN3**: Zapping `nowplaying` (~2–5 h); sin Claro Chile, EPGShare ni GatoTV. La grabación
  nocturna + OCR (`tvn3-parrilla.yml`) quedó solo a mano: la parrilla de madrugada era de NTV.
- `epg-alertas.yml` (01:00 y 13:00 UTC) abre «Fuentes EPG caídas» con feeds caídos, canales
  <6 h y los de una sola fuente.

## Robots (Actions)

- Pruebas sin total fijo de Lista 1 (la papelera de la app lo cambia); nada corre tras un
  pedido cancelado.
- `bitrate-lista2.yml` retirado (Lista 2 vacía); `tools/probe_bitrate.py --playlist` sigue.

## Pendientes y decisiones abiertas

- **EPG según fuente**: La Red de madrugada puede figurar con «hueco» sin faltar guía.
- es2 muerto desde 2026-11-06; sigue configurado para DAZN F1 y Eurosport sin aportar.
- **RWND**: usa `/senal/m3u/playlist.m3u8` (`/stream/hls` da 502 fuera del navegador); falta
  confirmarla en la TV.
- **Logos**: manda `logoPath` (app ≥0.6.84). Lista 1: 95 SVG para 101 filas, 31/37 revisados;
  faltan Sky ×4, Real Wild y RedBull; H2 aproximado; rutas en PNG, sin re-sello ni release
  (`docs/lista1-vectorial-candidatos.md`). Familias HBO, ESPN y Golden al píxel
  (`docs/decisiones-por-canal.md`); HBO Family/Pop/Xtreme: texto inferior al tamaño/posición
  oficial.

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
