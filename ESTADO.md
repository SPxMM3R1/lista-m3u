# ESTADO.md — Lista M3U hoy

Cómo está todo **ahora**, qué falta y cómo trabaja el usuario. No es un diario: al cambiar algo
se reemplaza lo que dejó de ser cierto (la historia queda en los commits y en `docs/archivo/`).
Cómo trabajar: `AGENTS.md`. Reglas: `REGLAS.md`. App hermana: `SPxMM3R1/vibem3u` (su `ESTADO.md`).

## Listas publicadas

- La guía (`epg.xml`, `epg-2.xml`), el catálogo `channel-catalog.m3u` y el estado de la guía viven
  en el release `datos` (`datos_release.py`), no en git. Los escritores ya no commitean esos
  archivos; `datos-generados.yml` sube el snapshot. Pendiente: quitar las copias de git (ver PR).

- **Lista 1**: 102 canales (sin huecos; 5 TvVoo, clave en `orders`), sin coletilla de país en el nombre salvo ESPN Premium Chile/Argentina
  y 16 clones ZX/Z/IXP volvieron a `backups.json`; 4 bases Z. Orden de
  grupos: Nacionales, Noticias nacionales, Noticias internacionales, Internacional, Deportes, Cine,
  Series, Documentales, Infantil, Música y Adultos al final; español primero en cada grupo. Deportes abre con ESPN 1–8 (ESPN 8 The Ocho: logo propio, guía EPGShare US2, evento como título por `EVENT_TITLE_CHANNEL_RULES`), ESPN Premium ×2 y TNT Sports Premium; luego Sky,
  TNT Sports, DAZN F1, Eurosport y Red Bull.
- **Lista 2**: 266 canales; solo filas que abren y miden al menos 1280×720 (A–Z con calidad, logo de la familia
  ESPN). El 2026-12-02 fueron a la papelera las que no abrieron en dos pruebas desde EE. UU. y las
  de menos de 1280×720, y volvieron feeds de canales de Lista 1 que miden 1280×720 (`contracts/lista2-*-20261202.json`). El bloque TvVoo de Lista 2 está apagado (`docs/tvvoo.md`). Las señales nuevas de paneles (sin las ZX/Z/IXP, ya en Lista 1) viven en `data/lista2-nuevas.m3u` y van al final de Lista 2 con `x-vibem3u-block="nuevas"`; los publicadores las conservan; la papelera de la app las pasa a `data/lista2-nuevas-papelera.m3u`. Con logo (sin marca: `lista2/texto-*`).
- CHV HD (IP 91.206 y 83.69) y Adult Swim IXP son respaldos, no canales.
- **Mejor versión**: se ordena por estabilidad y calidad a igual peso (+AC3), cambia la
  principal si otra gana claro 2 veces; a `papelera` lo que no abre 7 días y los ESPN fuera de
  720p60 (`docs/respaldos.md`).
- **Recuperables**: 5 XITE + M1/M2 en `data/canales-recuperables.json`; Hits y Rock siguen.
- Respaldos por pedido sin audio: TVN, Telehit, Mega (3 IP, Movistar), Warner.
- Proveedores: TvVoo por ruta directa (`tvvoo://`, VibeM3U 0.6.59+; la instancia pública se
  retiró) y Highfly con el código gratuito del usuario en `HIGHFLY_MANIFEST_URL` (sin él
  «Please reinstall the addon»; Premium se pega en cada TV). Nauta y M6Foot no existen.
- La app lee `data/app-layout.json` (activas y ocultas); el layout completo tiene ~16.000 filas
  casi todas borradas, `order` 1..N sin repetir.

## Guía (EPG)

- Lista 1: todos los canales con programación; cada uno debe tener dos fuentes independientes.
  Siguen con **una sola fuente** (ninguna guía pública coincide todavía): La Red, Star TVE, ESPN
  Premium ×2, Universal TV, Discovery, ID, Warner, Real Wild, XITE Hits Germany, Music Box
  ×2, Qello, Stingray iConcerts, RedBull TV Español, Venus y Brazzers.
- Red Bull TV Español y World: su fuente publica 16–24 h y se les exigen 12 h
  (`EPG_SOURCE_LIMITED_COVERAGE`); ninguna otra guía coincide (Roku, Pluto, EPGShare).
- Autentic History: WhaleTV+ (API v2, ~120 h) con Samsung TV Plus GB de respaldo. La oficial de
  TVN volvió y se mantiene.
- `epg-alertas.yml` (01:00 y 13:00 UTC) abre la issue «Fuentes EPG caídas» con feeds caídos,
  canales con menos de 6 h y los de una sola fuente.

## Pendientes y decisiones abiertas

- **EPG que depende de la fuente**: La Red no transmite de madrugada: puede figurar con «hueco»
  sin faltar guía.
- es2 (Movistar/Orange en GitHub Pages) está muerto desde el 2026-11-06; sigue configurado para
  DAZN F1 y Eurosport, pero no aporta.
- **RWND**: falta probar en la TV la URL nueva del reproductor oficial (no probar, pidió el usuario).
- **Logos HBO, ESPN y Golden**: familias al píxel (`docs/decisiones-por-canal.md`); Premium con letras
  blancas, caja centrada; HBO Family/Pop/Xtreme: texto de abajo
  con el tamaño y la posición del oficial (mismas medidas de archivo).
- **Logos**: manda el `logoPath` del layout (app ≥0.6.84). 45 PNG nítidos: 16 desde su SVG de
  Wikimedia y 29 retrazados del propio PNG (mismo diseño y caja; degradados intactos).
- **Logo provisional**: Win Sports (Lista 2) usa `logos/espn-3.png` hasta tener uno propio.

## Cómo trabaja el usuario (ambos proyectos)

- Responder siempre en **español de Chile, tuteando**; nunca en inglés.
- **Diseño**: primero mockup (imagen) y solo con «aplícalo» se toca código, se compila o se
  publica. «Sí» a una pregunta no es «aplícalo».
- **No usar el PC del usuario para automatizar** (ni tareas programadas ni servicios locales):
  todo en GitHub Actions. Para diagnosticar desde fuera de Chile, una rama temporal con un workflow
  `on: push` que se borra después.
- Antes de afirmar que un canal o fuente no funciona, comprobarlo más de una vez y decir «en este
  momento».
- Nunca force-push; nada destructivo sin confirmación; nunca tokens, credenciales ni URL firmadas.
- Versiones de la app: solo sube el último número salvo que el usuario decida otra cosa.
- Pidió no proponer de nuevo mostrar el `<sub-title>` de la guía en la app («Déjalo como está»).

## Entorno de trabajo

- Windows; repos en `D:\Users\SP4MM3R\Documents\Codex\` (`Lista M3U` y `VibeM3U`); Git Bash,
  PowerShell y `gh` autenticado.
- El disco D: se ha llenado más de una vez: si un commit falla por espacio, avisar al usuario y no
  borrar nada suyo. Una copia vieja en otro disco no es autoridad: manda `origin/main`.
- Mockups: HTML renderizado con Edge headless (`Start-Process msedge.exe --headless=new
  --screenshot=... -Wait` con un `--user-data-dir` nuevo por captura).
