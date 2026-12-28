# ESTADO.md — Lista M3U hoy

Qué hay **ahora** y qué falta; al cambiar algo se reemplaza lo que dejó de ser cierto (historia:
commits y `docs/archivo/`). Cómo trabajar: `AGENTS.md`. Reglas: `REGLAS.md`. App hermana:
`SPxMM3R1/vibem3u` (su `ESTADO.md`).

## Listas publicadas

- Guía (`epg.xml`, `epg-2.xml`), catálogo y estado de guía viven en el release `datos`
  (`datos_release.py`), no en git; `datos-generados.yml` sube el snapshot.
- **Lista 1**: 125 canales sin huecos (5 TvVoo, clave en `orders`). Grupos en orden:
  Nacionales, Noticias nacionales, Noticias internacionales, Internacional, Deportes, Cine,
  Series, Documentales, Infantil, Música, Adultos; español. Protegidos por
  `contracts/respaldos-protegidos.json` (889).
- **Lista 2**: 4 canales: tres Stingray (Movie Music, Pluto TV Shows y ZenLIFE) y Claro Sports 1
  HD (bloque de nuevas). Los tres Stingray tienen guía corta (bajo 18 h). Los clones internos
  anteriores quedan en `backups.json`. Las 4 se miden.
- Bajo 720p a papelera (contrato 20261226).
- **Papelera por entidad**: `scripts/papelera_entidades.py list|restore` agrupa clones y devuelve todos juntos (ver `docs/respaldos.md`).
- Respaldos que no son canales: CHV HD (91.206 y 83.69) y Adult Swim IXP.
- **Mejor versión**: estable (≥90) primero, luego 50/50 (estabilidad sin medir: 65), AC3, 5.1 (+5), motion blur (−15 visual), apertura, 1080i, fps, audio
  español (sin pista confirmada: 0; MP2 cuenta como audio); 3 mediciones/día; servidores alternados; TV cifrada (`tv`, cortes por hora si la app
  manda `visto`); cortes simultáneos de GitHub no cuentan; 90 s a las 3 que compiten. Gana (+10) 2 fechas, salvo a
  mano. Papelera: 7 días sin abrir (si abrió en GitHub) o ESPN no 720p60 (`docs/respaldos.md`); «quitado en la app» (pedido `trash-backup`) y «feed no Chile» no vuelven solos.
- **Por feed** (REGLAS, `docs/respaldos.md`): ESPN, ESPN 2–5, AXN, Sony, HBO, TNT, Space, Warner,
  History, USA, Discovery, Universal TV y Premiere.
- **Recuperables**: 5 XITE + M1/M2 en `data/canales-recuperables.json`; Hits sigue en Lista 1.
  Rock x Metal en papelera (app).
- Proveedores: TvVoo por ruta directa (`tvvoo://`, VibeM3U 0.6.59+; instancia pública
  retirada); Highfly con el código gratuito del usuario en `HIGHFLY_MANIFEST_URL`. El runner
  ya no consulta la señal Highfly: la app la consulta al abrir el canal (Premium se pega en cada TV). Nauta y M6Foot no existen.
- Nombres de feed: 34 confirmados; ESPN 2/4/5 Norte y Love Nature sin ficha en LyngSat.
- La app lee `data/app-layout.json` (activas y ocultas); el layout completo tiene ~16.000
  filas casi todas borradas, `order` 1..N sin repetir.

## Guía (EPG)

- Lista 1: todos con programación; 29 canales tienen una sola fuente porque ninguna segunda
  guía pública coincide aún (`epg_single_source_channels`; el detalle sale en la issue
  `epg-fuentes-caidas`).
- Red Bull TV Español y World: guía de 16–24 h, exigencia 12 h; World usa el feed 1723.
- Autentic History: WhaleTV+ con respaldo Samsung GB.
- Atrescine: mi.tv `ar/a3cine` (fuente `mitv`, pedido 2026-12-20) con respaldo GatoTV `a3cine`.
- RT en Español: Claro Colombia `claro:colombia:1393998` (principal); la oficial de RT, de respaldo.
- **TVN3**: Zapping `nowplaying` (~2–5 h); sin Claro Chile, EPGShare ni GatoTV. La grabación
  nocturna + OCR (`tvn3-parrilla.yml`) quedó solo a mano: la parrilla de madrugada era de NTV.
- `epg-alertas.yml` (01:00 y 13:00 UTC) abre «Fuentes EPG caídas» con feeds caídos, canales
  <6 h y los de una sola fuente.

## Robots (Actions)

- Sin total fijo de Lista 1 en pruebas; nada corre tras pedido cancelado.
- `bitrate-lista2.yml` retirado; `tools/probe_bitrate.py --playlist` sigue.
- `revisar-papelera.yml` (semanal): papeleras contra activos y respaldos, ffprobe, issue `papelera-clones`; no restaura solo.
- `revisar-servidores.yml` (semanal): `/playlist.m3u8` de servidores conocidos; señales nuevas de canales presentes a issue `servidores-senales`.

## Pendientes y decisiones abiertas

- **Europa**: la MP2 antigua no da audio en la app; queda AAC.
- **Meganoticias**: código listo en ambos; falta publicar la APK (vigente 0.7.17).
- **EPG según fuente**: La Red de madrugada puede figurar con «hueco» sin faltar guía.
- **RWND**: `/senal/m3u/playlist.m3u8` (ver docs); falta confirmarla en la TV.
- **Logos**: manda `logoPath` (app ≥0.6.84). Lista 1: 95 SVG para 101 filas, 31/37 revisados;
  faltan Sky ×4, Real Wild y RedBull; H2 aproximado; rutas en PNG, sin re-sello ni release
  (`docs/lista1-vectorial-candidatos.md`). Familias HBO, ESPN y Golden al píxel
  (`docs/decisiones-por-canal.md`); HBO Family/Pop/Xtreme: texto inferior al tamaño/posición
  oficial.

## Cómo trabaja el usuario

- Responder en **español de Chile, tuteando**; nunca en inglés.
- **Su pedido es la aprobación**: aplicar y unir sin esperar otro «ok»; diseño con mockup antes
  (`REGLAS.md` §1). Preguntar solo ante una duda real.
- **No usar el PC del usuario para automatizar** (tareas ni servicios locales): todo en GitHub
  Actions. Para diagnosticar fuera de Chile, rama temporal con workflow `on: push` que se
  borra después.
- Antes de decir que un canal o fuente no funciona: comprobarlo más de una vez y decir «en este
  momento».
- Nunca force-push ni nada destructivo sin confirmación; nunca tokens, credenciales ni URL
  firmadas.
- No proponer de nuevo mostrar el `<sub-title>` de la guía en la app («Déjalo como está»).

## Entorno de trabajo

- Windows; repos en `D:\Users\SP4MM3R\Documents\Proyectos IA\` (`Lista M3U`, `VibeM3U`); Git Bash,
  PowerShell y `gh` autenticado.
- Disco D: se ha llenado más de una vez: si un commit falla por espacio, avisar al usuario y no
  borrar nada suyo. Manda `origin/main`, no una copia vieja en otro disco.
- Mockups: HTML renderizado con Edge headless (`Start-Process msedge.exe --headless=new
  --screenshot=... -Wait`, con `--user-data-dir` nuevo por captura).
