# AGENTS.md — Lista M3U

Catálogo público de canales, guía EPG y logos que consume la app VibeM3U (Android TV), el runner
que los mantiene en GitHub Actions y el editor web (`site/`). Reglas propias de este
proyecto: `REGLAS.md` (mandan sobre todo lo demás; la app tiene las suyas en su repositorio).
Estado de hoy y pendientes: `ESTADO.md`.

## Protocolo (obligatorio)

- El usuario cambia de proveedor de IA sin aviso: todo lo que otro agente necesite va en este
  repo, nunca solo en el chat o en la memoria de una herramienta. Al empezar lee este archivo,
  `REGLAS.md` y `ESTADO.md`; antes de tocar un tema, su documento de `docs/` (lista abajo).
- Con cada cambio, en el mismo commit: `ESTADO.md` (estado y pendientes), este archivo si cambió
  la forma de trabajar, un comando o una prueba esperada, y `REGLAS.md` si cambió una regla.
- **Sin diario**: la historia la cuentan los commits. Se reemplaza lo que dejó de ser cierto; no
  se agregan fechas ni mediciones que no sean una regla. Excepción: `docs/bitacora/AAAA-MM.md`
  registra en pocas líneas los hitos operativos que un commit no cuenta (cortes de señal,
  renovaciones fuera de Actions, verificaciones pedidas en el chat); nada más entra ahí. Lo de
  `docs/decisiones-por-canal.md`; lo de EPG a `docs/epg.md`; respaldos a `docs/respaldos.md`;
  TvVoo a `docs/tvvoo.md`. `tests/test_docs_size.py` falla si estos archivos pasan su tope.
- `CLAUDE.md`, `GEMINI.md` y `.github/copilot-instructions.md` solo apuntan aquí; `opencode.json`
  carga este archivo, `ESTADO.md` y `REGLAS.md`. No se agregan reglas en ellos.

## Mapa del repositorio

- Publicado: `channel-catalog.m3u` (inventario canónico), `m3u.m3u` = `1.m3u` (Lista 1),
  `m3u-externa.m3u` = `2.m3u` (Lista 2), `epg.xml`, `epg-2.xml`, `epg-pending.json`,
  `resolver-catalog.json`, `backups.json`, `adultos.json`, `logos/`.
- Datos editoriales: `data/channel-editor-layout.json` (lo lee la app; versión liviana
  `data/app-layout.json` que rehace `app-layout.yml`), `data/vibem3u-selection.json` (lo lee el
  runner), `presentation-overrides.json` (órdenes, `info_lines`, exclusiones), `epg-overrides.json`,
  `epg-l2-map.json`, `stream-overrides.json`.
- Runner: `update_m3u.py` (canales, resolutores y EPG: `EPG_SOURCES`, `OFFICIAL_EPG_SOURCES`,
  `EPG_EXTRA_BACKUP_CHANNELS`), `epg_sources/` (adaptadores), `epg_fragments.py`,
  `epg_dispatch.py`, `publish_epg.py`, `targeted_update.py`, `change_plan.py`, `highfly_live.py`,
  `tvvoo_variants.py`, `scripts/` y `tools/`. `run_m3u_6h.py` (lo corre `update-channels.yml`) y
  `run_epg_6h.py`. En la raíz solo queda un `.ps1`: `run_epg_local.ps1` (Zapping local, ver
  `docs/bitacora/2026-12.md`).
- Editor: lógica pura en `site/editor-core.mjs` y `site/provider-catalog.mjs` (tests en
  `tests/*.mjs`); se sirve con el auxiliar `VibeM3U/local-catalog` (`LOCAL_CATALOG_EDITOR.md`).
- `outputs/` está en `.gitignore`: lo que deba quedar va a `contracts/` o `docs/`.

## Límites

- No modificar el checkout de VibeM3U desde aquí. Un commit por repositorio.
- No publicar sin tests en verde, diff revisado y estado remoto verificado.
- No tocar la carpeta del usuario `experiments/direct_links_lab/` (sin commitear): no incluirla en
  commits ni usar `git stash -u`.
- **Sello del layout**: todo cambio en `data/channel-editor-layout.json` exige recalcular
  `approval.sha256` (`tests.catalog_approval.layout_approval_digest`) y que `approved_by_user` sea
  verdadero. Un agente sella con `approveLayout(layout, "chat")` solo al aplicar un cambio que el
  usuario pidió en el chat, citándolo en el commit; nunca para silenciar una prueba ni con origen
  `editor`/`app`. Con el sello viejo corren las pruebas `@live_catalog` contra
  `contracts/editorial-baseline-20261012.json` (protección, no error a silenciar).

## Pruebas y commits

- Antes de commitear: `python -m unittest discover -s tests -p "test_*.py"` y
  `node --test tests/*.mjs`. Las pruebas solo usan la biblioteca estándar (el CI no instala PIL ni otras).
- Validar el editor sin tocar el repo: `python scripts/build_site_data.py --output <carpeta temp>`.
- Ramas: un PR unido puede borrar su rama; `ref/*`/`backup/*` se conservan; sin PR, tag `archivo/<rama>`.
- Commits en español con prefijo: `feat(editor)`, `fix(resolvers)`, `feat(epg)`, `fix(catalogo)`,
  `chore(...)`.
- Cambios del editor: primero `editor-core.mjs`/`provider-catalog.mjs` con test, luego
  `site/editor.js`, `index.html` y `styles.css`.
- Contrato de filas de proveedor: al cambiarlo, agregar el caso en
  `contracts/layout-provider-rows.json`, copiarlo a VibeM3U y dejar en verde editor, runner, app y
  auxiliar (`test_vibem3u_copy_is_identical` avisa si difieren).

## Cómo hacer cambios editoriales

Secuencias paso a paso de estas tareas: `docs/recetas.md`.

- `order` del layout = posición de la fila (1..N, sin repetir ni huecos; incluye borradas y
  ocultas): al mover o activar filas, renumerar todo y volver a sellar.
- Layout, selección y presentación se generan con `editor-core` y se publican en un solo commit;
  `tests/test_editorial_consistency.py` exige que declaren los mismos proveedores activos.
- Los órdenes de `presentation-overrides.json` salen del layout (`buildPresentationOverrides`):
  `1.m3u`/`2.m3u` idénticos a `m3u.m3u`/`m3u-externa.m3u`; puede faltar una fila activa, nunca sobrar
  una borrada ni cambiar el orden (`tests/derived-drift.test.mjs`). Las filas TvVoo van con la clave
  del layout, no con el id `…@TvVoo`.
- **Respaldos protegidos** (2026-12-14): una fila de la papelera que es respaldo en `backups.json` no se activa como canal suelto al pasar filas a una lista; `tests/test_respaldos_protegidos.py` falla si un respaldo de `contracts/respaldos-protegidos.json` deja de serlo sin estar en `salidas_aprobadas` (con el pedido del usuario). Respaldo nuevo: `python tests/test_respaldos_protegidos.py --sumar`.
- Clones internos de Lista 2: en `backups.json`; principal con fila activa en el layout.
- **Mover un canal entre listas**: publicar con `targeted_update.py --mode presentation` (el
  mantenimiento programado solo reescribe Lista 1). Corregir el `group-title` de su línea guardada
  en `info_lines` y revisar que `content_category_for` no lo mande a otra categoría por el nombre.
  Si cambia de identidad o proveedor, su línea vieja va a `excludedM3u` (si no, la app la muestra
  como canal suelto). Actualizar `backups.json` (`scripts/refresh_backup_numbers.py`).
  Un merge que toca docs además difiere la publicación dirigida («Cambio amplio diferido»): lanzar
  `targeted-changes.yml` a mano (`mode=stream` + `channel_ids`, o `mode=presentation` sin ids para
  Lista 2) y verificar con `git show origin/main:2.m3u`.
- **Señal del bloque de nuevas a Lista 1** (PR #108): las `Nuevo.…` no sirven de id. Ficha nueva
  `PublicDirect.<sha1(url)[:24]>` subida antes al `channel-catalog.m3u` del release `datos` (workflow
  temporal en la rama, `concurrency: m3u-publisher`, borrado antes del merge); luego fila `trial`
  re-sellada (chat), id en `orders["channel-catalog.m3u"]`, `info_lines`, `epg-overrides`, fuera de
  `data/lista2-nuevas.m3u` y `epg-l2-map.json`, y `--mode presentation`.
- **Números que da el usuario**: ubicar siempre por nombre y vecinos; la TV puede ocultar adultos o
  tener filas borradas y su número no coincide con el del catálogo.
- **Canal en prueba** (`trial: true`, botón «Oficializar»): se publica en Lista 1 pero queda fuera
  del mantenimiento, de la EPG y de la compuerta EPG (salvo un override explícito en
  `epg-overrides.json`). `external_list_disabled: true` en `presentation-overrides.json` deja
  Lista 2 vacía. Un nombre visible no puede repetir el de un
  canal con resolutor.
- **Highfly en una fila**: fila de layout (`kind: provider`, `provider: highfly`, `catalogKey`,
  `resolverSlug`, `providerResourceId: leaf:<slug>`, `backupTvVoo` si había), más el `catalogKey` en
  `HIGHFLY_RESOLVER_CHANNELS`, `parse_highfly_live_resolver_map`, el mapa EPG,
  `appCompatibleHighflyIdentity` y una entrada en `channel-catalog.m3u` (copiar la de Sky Sports
  Tennis; si falta, `validate_playlist_resolvers` falla con «faltan canales Highfly»). Highfly rota
  sus slugs a diario: nunca recalcular `x-resolver-id` por nombre.
- Resolutores TvVoo por identidad: `resolver_attributes_for()` usa el `tvg-id`
  (`TVVOO_STREAM_RESOLVER_IDS_BY_TVG_ID`); el título nunca convierte una fila directa en TvVoo.
- Catálogo: al agregar o quitar registros de `channel-catalog.m3u`, mantener
  `orders["channel-catalog.m3u"]`, aplicar el orden antes de filtrar y volver a parsear tras
  reordenar (`test_catalog_filter_reparses_line_offsets_after_presentation_reorder`).
- **Lista 2**: por los grupos de Lista 1, A–Z dentro de cada grupo (`LISTA2_GROUP_ORDER`,
  `tests/test_lista2_order.py`); los ajenos (Relajación, TvVoo) al final en orden relativo.
  Sin religiosos, infantiles, latinos de EE. UU., NTN 24 ni Internacional en el bloque.
  Unificar variantes cambia solo `displayName` según
  `contracts/lista2-nombres-oficiales-20261022.json`; las señales regionales no se unen. Filtrar
  bajas permanentes antes de importar candidatos (`tests/test_iptvorg_exclusions.py`) y traducir las
  categorías de iptv-org con `data/iptvorg-categories.json`. Lista vacía = solo `#EXTM3U`.
- Logos de filas nuevas sin logo: imagen de Claro de su guía (`claro_channels` → `image`) o
  `<icon src>` del XMLTV, guardada bajo `logos/` y puesta en `logoPath`.

## Señales, clones y pruebas en vivo

- Antes de decir que algo «no funciona», probar más de una vez y decir «en este momento».
- URLs `vibem3u://resolver/...` no se abren con ffmpeg: nunca mandarlas a la papelera por eso.
- **Clones**: audio de a pares (tramo continuo más largo de cada señal, desfase ±90 s, dos pasadas,
  clon = correlación ≥ 0,6 en una) usando la pista en español, más fotograma simultáneo a ojo. En
  ESPN y deportivos, si en ambas pasadas daban el mismo evento en vivo no cuenta. Máximo 4 señales HD
  a la vez. Al pasar un principal a respaldo hereda sus respaldos.
- Medición de calidad: `tools/probe_bitrate.py` (variante HLS mayor; fps = cuadros decodificados).
  `backup-quality.yml` escribe `quality` en `backups.json`: no borrar esos campos a mano. Desde
  2026-12-07 también ordena las copias y puede cambiar la principal (`scripts/backup_ranking.py`;
  estabilidad con `tools/probe_stability.py`, ver `docs/respaldos.md`); `"orden_fijo": true` en un canal lo deja como está.
  Tope por señal (apertura 60 s, estabilidad 75 s o 135 s en las 3 que compiten, visual 35 s), no por corrida: el job
  tiene 4 h de red y el log de «Medir» imprime cuánto tardó cada fase. A la papelera por no abrir
  solo va lo que abrió alguna vez desde GitHub (`last_ok`); lo que solo abre desde Chile queda al
  final. El cron de 09:15 UTC GitHub lo larga ~15 h tarde (de noche en Chile).
- Clones de Lista 2 medidos desde Chile (2026-12-13, PR #104/#107): pasan a `backups.json` con
  imagen simultánea y audio en español ≥ 0,6 (o misma URL); los distintos (otro feed, doble audio)
  van a Lista 1 en prueba tras su canal. Quedan 21 pares sin medir en
  `contracts/clones-lista2-desde-chile-20261213.json` (`sin_medir`).

## Automatización (workflows)

- `update-channels.yml` (un job por proveedor: `direct`, `tvn`, `meganoticias`, `highfly`, `tvvoo`;
  `python update_m3u.py --fetch-channel-part <proveedor>`), `update-epg.yml` (despachador cada
  30 min), `update-highfly.yml`, `targeted-changes.yml`, `app-layout.yml`, `app-requests.yml`,
  `backup-quality.yml`, `backup-numbers.yml`, `epg-alertas.yml` (issue «Fuentes
  EPG caídas»), `deploy-site.yml` (editor en GitHub Pages), `restaurar-recuperables.yml` (diaria),
  `revisar-papelera.yml` (papelera semanal), `revisar-servidores.yml` (servidores semanal).
- `highfly_live.py` copia en cada corrida el id vigente de cada `catalogKey` al layout y a la
  selección (`sync_files`) y renueva el sello con el mismo origen; un editor abierto de antes puede
  republicar el id viejo y la corrida siguiente lo corrige. `data/highfly-live.json` renueva
  `generatedAt` cada 3 h (la app lo descarta con más de 24 h).
- A mano: `gh workflow run update-channels.yml -f force_run=true`, `gh workflow run update-epg.yml`.
- Pedidos de la app (`data/app-requests/*.json`, solo los escribe VibeM3U: `trash`,
  `promote-backup`) los aplica `app-requests.yml` con `scripts/apply_app_requests.mjs` (usa
  editor-core). `promote-backup` fija la URL del respaldo en `stream-overrides.json` sin cambiar el
  tvg-id y se publica con `targeted_update.py --mode stream`. `scripts/build_app_layout.py --check`
  dice si `data/app-layout.json` está al día. Sin acciones nuevas sin contraparte en la app; el editor
  conserva esas bajas (`mergeRemoteDeletions`). Filas borradas desde la app no se recrean sin pedido.
- Verificar publicaciones con `git show origin/main:<archivo>` o raw fijado al SHA.

## Documentos de referencia

- `docs/decisiones-por-canal.md`: decisiones vigentes de canales puntuales (buscar por nombre o
  tvg-id antes de tocar un canal).
- Canales recuperables (XITE, M1/M2): `data/canales-recuperables.json` y `docs/canales-recuperables.md`;
  `restaurar-recuperables.yml` busca, verifica dos veces y auto-mergea con pruebas; a mano, igual.
- `docs/epg.md` (fuentes, overrides, alertas), `docs/respaldos.md`, `docs/tvvoo.md`.
- `docs/recetas.md` (secuencias paso a paso), `docs/entorno.md` (setup de ambos
  repos) y `docs/glosario.md` (términos diarios).
- `VIBEM3U_ID_CONTRACT_EPG_LOGOS.md`, `RESOLVER_RECIPE_CONTRACT.md`, `TVVOO_UK_EQUIVALENCIAS.md`,
  `LOCAL_CATALOG_EDITOR.md`, `PRODUCT.md`, `README.md`.
- Historia (contexto, no reglas): `docs/historial-operativo.md`,
  `docs/estado-anterior.md` y `docs/archivo/` (incluye las versiones de
  `AGENTS.md`, `REGLAS.md` y `ESTADO.md` hasta el 2026-11-29); `docs/bitacora/` va viva, solo
  hitos operativos (ver «Sin diario»).
