# ESTADO.md — Lista M3U hoy

Cómo está todo **ahora**, qué falta y cómo trabaja el usuario. No es un diario: al cambiar algo
se reemplaza lo que dejó de ser cierto (la historia queda en los commits y en `docs/archivo/`).
Cómo trabajar: `AGENTS.md`. Reglas: `REGLAS.md`. App hermana: `SPxMM3R1/vibem3u` (su `ESTADO.md`).

## Listas publicadas

- La guía (`epg.xml`, `epg-2.xml`), el catálogo `channel-catalog.m3u` y el estado de la guía viven
  en el release `datos` (`datos_release.py`), no en git. Los escritores ya no commitean esos
  archivos; `datos-generados.yml` sube el snapshot. Pendiente: quitar las copias de git (ver PR).

- **Lista 1**: 106 canales publicados (los dos ESPN Premium siguen en prueba: fuera del
  mantenimiento automático, pero con guía). Orden de
  grupos: Nacionales, Noticias nacionales, Noticias internacionales, Internacional, Deportes, Cine,
  Series, Documentales, Infantil, Música y Adultos al final; dentro de cada grupo, las señales en
  español primero. Deportes abre con ESPN 1–8 (ESPN 8 The Ocho con logo propio y guía EPGShare US2; su evento va como título, regla en `EVENT_TITLE_CHANNEL_RULES`), ESPN Premium ×2 y TNT Sports Premium; luego Sky,
  TNT Sports, DAZN F1, Eurosport y Red Bull.
- **Lista 2**: solo filas que abren y miden al menos 1280×720 (A–Z con calidad, logo de la familia
  ESPN). Las que no abrieron en dos pruebas desde GitHub (EE. UU.) fueron a la papelera el
  2026-12-02 (`contracts/lista2-espn-no-abren-20261202.json`), y las que miden menos de 1280×720 el
  mismo día (`contracts/lista2-bajo-1280x720-20261202.json`). Ese día también volvieron desde la
  papelera los feeds de canales que ya están en Lista 1 y miden 1280×720
  (`contracts/lista2-devueltos-desde-papelera-20261202.json`). El bloque TvVoo de Lista 2 está apagado (`docs/tvvoo.md`).
- **Respaldos de CHV**: CHV HD [IP 190.108.91.206] y CHV HD [IP 190.108.83.69] (114 y 115 de Lista 2 en el
  catálogo) son respaldo de CHV (Lista 1) por pedido del usuario (`backups.json`, 2026-12-04). Salieron de
  Lista 2 a la papelera y no aparecen como canales separados.
- Respaldos por pedido, sin audio: TVN, Telehit, Mega (3 IP y Movistar), Warner.
- Proveedores: TvVoo por ruta directa (`tvvoo://`, VibeM3U 0.6.59+; la instancia pública se
  retiró) y Highfly con el código gratuito del usuario en `HIGHFLY_MANIFEST_URL` (sin él Highfly
  responde «Please reinstall the addon»; Premium se pega en cada TV). Nauta y M6Foot no existen.
- La app lee `data/app-layout.json` (solo filas activas y ocultas, ~50 KB; el layout completo
  tiene ~16.000 filas casi todas borradas).

## Guía (EPG)

- Lista 1: todos los canales con programación; cada uno debe tener dos fuentes independientes.
  Siguen con **una sola fuente** (ninguna guía pública coincide todavía): La Red, Star TVE, ESPN
  Premium ×2, Universal TV, Discovery, ID, Warner, Real Wild, XITE Hits Germany, M1, M2, Music Box
  ×2, Qello, Stingray iConcerts, RedBull TV Español, Venus y Brazzers.
- Red Bull TV Español y World: su fuente publica 16–24 h y se les exigen 12 h
  (`EPG_SOURCE_LIMITED_COVERAGE`); ninguna otra guía coincide (Roku, Pluto, EPGShare).
- Autentic History: WhaleTV+ (API v2, ~120 h) con Samsung TV Plus GB de respaldo. La oficial de
  TVN volvió y se mantiene.
- `epg-alertas.yml` (01:00 y 13:00 UTC) abre la issue «Fuentes EPG caídas» con feeds caídos,
  canales con menos de 6 h y los de una sola fuente.

## Pendientes y decisiones abiertas

- **Documentos cortos**: esta reescritura (sin diario) espera la revisión del usuario.
- **EPG que depende de la fuente**: La Red no transmite de madrugada: puede figurar con «hueco»
  sin faltar guía.
- es2 (Movistar/Orange en GitHub Pages) está muerto desde el 2026-11-06; sigue configurado para
  DAZN F1 y Eurosport, pero no aporta.
- **RWND**: falta probar en la TV la URL nueva del reproductor oficial (el usuario pidió no probar).
- **Logos HBO**: HBO, HBO 2, HBO Plus, HBO Family, HBO Pop y HBO Xtreme usan `logos/hbo-familia/`
  (512×240; las letras HBO son el mismo recorte en todas, en la misma posición). HBO Plus lleva el
  «+» blanco reproducido a partir de una captura del oficial de 2019: el SVG de Commons no se pudo
  bajar; cambiar por el archivo oficial cuando esté. El «2» de HBO 2 queda recortado en el borde de la O.
- **Logos**: TNT, Space, Brazzers, Cinecanal, Investigation Discovery, Discovery Channel, Warner Channel
  y Golden Perú usan el mismo archivo en la M3U y en el layout. Desde VibeM3U 0.6.84 manda el
  `logoPath` del layout.
- **Logos ESPN 2 a 6**: las filas del layout usan `logos/espn-2.png` a `espn-6.png` (el lienzo de
  familia que mide igual que ESPN 7), no los `logos/lista2/<hash>.png` de antes, que la app no
  reconoce como familia y se veían de otro tamaño y posición.
- **Logos provisionales**: Win Sports (dos feeds de Lista 2) usa `logos/espn-3.png`; cambiar cuando
  haya logo propio.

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
