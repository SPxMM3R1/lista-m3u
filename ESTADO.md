# ESTADO.md — Lista M3U hoy

Cómo está todo **ahora**, qué falta y cómo trabaja el usuario. No es un diario: al cambiar algo
se reemplaza lo que dejó de ser cierto (la historia queda en los commits y en `docs/archivo/`).
Cómo trabajar: `AGENTS.md`. Reglas: `REGLAS.md`. App hermana: `SPxMM3R1/vibem3u` (su `ESTADO.md`).

## Listas publicadas

- **Lista 1**: 105 canales publicados (los dos ESPN Premium siguen en prueba: fuera del
  mantenimiento automático, pero con guía). Orden de
  grupos: Nacionales, Noticias nacionales, Noticias internacionales, Internacional, Deportes, Cine,
  Series, Documentales, Infantil, Música y Adultos al final; dentro de cada grupo, las señales en
  español primero. Deportes abre con ESPN 1–7, ESPN Premium ×2 y TNT Sports Premium; luego Sky,
  TNT Sports, DAZN F1, Eurosport y Red Bull.
- **Lista 2**: publica solo la cabecera (`#EXTM3U`); todo lo que abría pasó a Lista 1. Quedan 16
  filas sin publicar porque no abren. El bloque TvVoo de Lista 2 está apagado (`docs/tvvoo.md`).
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
- Red Bull TV Español y World no llegan a 24 h (sus fuentes no publican más); Autentic History
  (Samsung TV Plus) publica ~7 h hacia adelante.
- `epg-alertas.yml` (01:00 y 13:00 UTC) abre la issue «Fuentes EPG caídas» con feeds caídos,
  canales con menos de 6 h y los de una sola fuente.

## Pendientes y decisiones abiertas

- **Documentos cortos**: esta reescritura (sin diario) espera la revisión del usuario.
- **EPG que depende de la fuente**: TVN3 solo existe en Zapping, que desde GitHub entrega ~3 h
  (`nowplaying`; la guía completa da 403 aun con IP chilena simulada). La Red no transmite de
  madrugada: puede figurar con «hueco» sin faltar guía. CHV: la oficial no publica los noticieros;
  más allá de ~30 h puede aparecer un programa estirado. MTV Biggest Pop, Flow Latino y Spankin'
  New: Pluto publica ~13 h.
- es2 (Movistar/Orange en GitHub Pages) está muerto desde el 2026-11-06; sigue configurado para
  DAZN F1 y Eurosport, pero no aporta.
- **RWND**: falta probar en la TV la URL nueva del reproductor oficial (el usuario pidió no probar).
- **ESPN 5, decide el usuario**: la señal es ESPN 5 de Paraguay/Colombia y Zapping Chile `espn5cl`
  tapa a Claro Paraguay en las horas cercanas.
- **ESPN, decide el usuario**: la señal emite el feed Norte (cinta MÉX/PAN) y el usuario quiere
  ESPN y ESPN 2 de Chile: habría que buscar otra señal, no cambiar la guía.
- **Logos**: falta decidir si la coincidencia por nombre exige país. HBO 2, TNT, Space y Brazzers
  tienen en el layout otro archivo de logo que en la M3U (mismo diseño; desde VibeM3U 0.6.84 manda
  el `logoPath` del layout).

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
