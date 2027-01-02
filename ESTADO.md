# ESTADO.md — Lista M3U hoy

Qué hay **ahora** y qué falta; al cambiar algo se reemplaza lo que dejó de ser cierto (historia:
commits y `docs/archivo/`). Cómo trabajar: `AGENTS.md`; reglas: `REGLAS.md`. App hermana:
`SPxMM3R1/vibem3u` (`ESTADO.md`).

## Listas publicadas

- Guía (`epg.xml`, `epg-2.xml`), catálogo y estado viven en el release `datos`
  (`datos_release.py`), no en git; `datos-generados.yml` sube el snapshot.
- **Lista 1**: 110 canales sin huecos (5 TvVoo, clave en `orders`). Feeds únicos sin coletilla: TNT, Warner Channel, Universal Premiere e History. Grupos en orden:
  Nacionales, Noticias nacionales, Noticias internacionales, Internacional, Deportes, Cine,
  Series, Documentales, Infantil, Música, Adultos; español. Protegidos por
  `contracts/respaldos-protegidos.json` (893).
- **Lista 2**: 6 adultos ocultos; Pluto TV Shows es respaldo de Qello.
- Bajo 720p a papelera (contrato 20261226).
- **Papelera por entidad**: `scripts/papelera_entidades.py list|restore` agrupa clones y devuelve todos juntos (ver `docs/respaldos.md`).
- **Mejor versión**: puntaje 50/50 con calidad reciente y evidencia (incertidumbre de muestras; copia ≥60; revisión si está cerca; sin margen fijo ni «estable primero»): AC3, 5.1, motion blur, apertura, progresivo y fps, audio español; HEVC/H.265 multiplica la calidad por 1,05 (tope 100) y el blur pesa más (`BLUR_STEP` 12; motion blur hasta 25); `backup-quality.yml` reactivado y prioridad AC3 temporal revertida; 3 mediciones/día; TV cifrada; 90 s a la principal, 5 copias cercanas y 2 nuevas; manifiesto de URLs y auditoría (`verify_backup_principals.py`) antes/después. Papelera: 7 días sin abrir o ESPN no 720p60; «quitado en la app» y «feed no Chile» no vuelven solos. Ver `docs/respaldos.md`.
- **Recuperables**: 5 XITE + M1/M2 en `data/canales-recuperables.json`; XITE Hits sigue en Lista 1
  con feed Samsung Alemania. Rock x Metal en papelera (app).
- Proveedores: TvVoo por ruta directa (`tvvoo://`, VibeM3U 0.6.59+; instancia pública
  retirada); Highfly con el código gratuito del usuario en `HIGHFLY_MANIFEST_URL`. La app
  resuelve Highfly al abrir (Premium se pega en cada TV); F1 no está en Highfly: mapear por nombre y cae a TvVoo.
- La app lee `data/app-layout.json`; el layout (~16.000 filas, casi todas borradas) tiene `order` 1..N sin repetir.

## Guía (EPG)

- Lista 1: todos los no-trial con EPG; 29 con una sola fuente (issue `epg-fuentes-caidas`). EPG dirigida: solo canales pedidos. Títulos «Xxx Xxx Xxx»; sin título original (revertido); Sportscenter, nunca SportsCenter.
- Red Bull TV Español y World: guía de 16–24 h, exigencia 12 h; World usa el feed 1723.
- Autentic History: WhaleTV+ con respaldo Samsung GB.
- Atrescine, Space, Cinecanal, Golden, Golden Edge, Golden Premiere y HBO Xtreme: mi.tv (título localizado).
- DHE: Claro Colombia `claro:colombia:778928`, EPGShare respaldo.
- TNT: cine (SV1/AR1), series (PA1).
- HBO Family: Claro Colombia 792165 (CO1/UY1 respaldo).
- RT en Español: Claro Colombia `claro:colombia:1393998` (principal); la oficial de RT, de respaldo.
- **TVN3**: runner (`tvn3-zapping.yml`, min 17) con Zapping + Claro; el cron falla y además corre por `workflow_run`; guía corta (~2–5 h, `guia-corta`); `tvn3-parrilla` a mano.
- `epg-alertas.yml` (01:00/13:00 UTC) abre «Fuentes EPG caídas» con feeds caídos, canales <6 h y de una sola fuente.

## Robots (Actions)

- Sin total fijo de Lista 1 en pruebas; nada corre tras pedido cancelado.
- `bitrate-lista2.yml` retirado; `tools/probe_bitrate.py --playlist` sigue.
- `revisar-papelera.yml` (semanal): papeleras contra activos y respaldos, ffprobe, issue `papelera-clones`; no restaura solo.
- `revisar-servidores.yml` (semanal): `/playlist.m3u8` de servidores conocidos; señales nuevas de canales presentes a issue `servidores-senales`.

## Pendientes y decisiones abiertas

- **5.1**: 41 URLs en 5 IPs (ver `docs/scan-ip-51.md`); bono +5 por cualquier pista; GOLDEN EDGE-IXP respaldo.
- **ESPN 6 y 7**: guía CO1 (2026-12-30); Zapping solo para ESPN y ESPN 2 Chile.
- **Meganoticias**: app 0.7.18; verificar en TV.
- **F1**: Sky no lo lista (3835 = SkySp Darts); TvVoo dio verde en VibeTV; ver si se oculta.
- **EPG según fuente**: La Red de madrugada puede figurar con «hueco»; iConcerts sin +60, falta medir deriva fina.
- **RWND**: vivo verificado en emulador (OSD); falta la TV; publicado sigue `Live`.
- **Logos**: manda `logoPath` (app ≥0.6.84). Lista 1: 95 SVG para 101 filas, 31/37 revisados;
  faltan Sky ×4, Real Wild y RedBull; H2 aproximado; PNG sin re-sello ni release
  (`docs/lista1-vectorial-candidatos.md`). HBO, ESPN y Golden al píxel
  (`docs/decisiones-por-canal.md`); HBO Family/Pop/Xtreme: texto menor al tamaño/posición oficial.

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
- Disco D: se ha llenado; si falla un commit por espacio, avisar y no borrar nada del usuario. Manda `origin/main`, no una copia vieja.
- Mockups: HTML renderizado con Edge headless (`Start-Process msedge.exe --headless=new
  --screenshot=... -Wait`, con `--user-data-dir` nuevo por captura).
