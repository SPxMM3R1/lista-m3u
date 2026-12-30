# Recetas editoriales (Lista M3U)

Secuencias para las tareas editoriales típicas. Las reglas duras viven en `REGLAS.md` y
`AGENTS.md`; acá está solo el orden de trabajo. Antes de partir: leer `AGENTS.md`, `REGLAS.md`,
`ESTADO.md` y el doc del tema (`docs/decisiones-por-canal.md` para canales puntuales).

## Antes de cualquier cambio

1. Ubica el canal por **nombre y vecinos**, nunca por el número que dé el usuario: la TV puede
   ocultar adultos o tener filas borradas y su numeración no coincide con la del catálogo.
2. Revisa si ya hay una decisión vigente para ese canal en `docs/decisiones-por-canal.md`.
3. Comprueba la señal más de una vez (`ffprobe`/`ffmpeg` decodificando cuadros) y di «en este
   momento» si algo no abre. Las URL `vibem3u://resolver/...` no se abren con ffmpeg: eso no es
   falla de la señal.
4. Nunca guardes URL firmadas, tokens ni HLS de sesión en ningún archivo.

## Agregar un canal directo

1. **Identidad primero:** si no está en `channel-catalog.m3u`, agrégalo ahí y mantén
   `orders["channel-catalog.m3u"]` (aplicar el orden antes de filtrar y re-parsear). La identidad
   es el `tvg-id`; la URL puede rotar después sin cambiarla.
2. **Fila editorial:** crea la fila en `data/channel-editor-layout.json` (con `trial: true`
   mientras no esté confirmado; ver «Canal en prueba» en `AGENTS.md`) o vía el editor web. Al
   mover o activar filas, renumera todo el `order` 1..N (incluye borradas y ocultas, sin repetir
   ni dejar huecos) y vuelve a sellar: `approval.sha256` con
   `tests.catalog_approval.layout_approval_digest` y `approved_by_user=true`, solo si el cambio
   lo pidió el usuario en el chat (citarlo en el commit). Nunca sellar para silenciar una prueba.
3. **Logo local:** archivo real en `logos/` (de Claro vía `claro_channels` → `image`, o el
   `<icon src>` del XMLTV), nunca placeholder. Límites: lado máx. 512 px, ≤64 KB (≤40 KB si
   pasa de 512 px). Manda `logoPath`.
4. **EPG:** busca fuente con fotograma (el programa al aire debe ser el título de la guía); sin
   coincidencia clara queda pendiente en `epg-pending.json`, nunca asignada por parecido. En
   Lista 1 se exigen dos fuentes independientes (ver `docs/epg.md`).
5. **Publicación:** layout + selección + presentación se generan con `editor-core` y van en **un
   solo commit** (`tests/test_editorial_consistency.py` exige los mismos proveedores activos).
   El runner materializa la M3U en la corrida siguiente (cron o tras el push editorial); no
   edites `1.m3u`/`2.m3u` a mano como fuente de verdad.
6. **Cierre:** suites completas en verde, `ESTADO.md` actualizado en el mismo commit, verificar
   en remoto con `git show origin/main:<archivo>`.

## Mover un canal entre listas

1. Publica con `python targeted_update.py --mode presentation` (el mantenimiento programado
   solo reescribe Lista 1).
2. Corrige el `group-title` de su línea guardada en `info_lines` y revisa que
   `content_category_for` no lo mande a otra categoría por el nombre.
3. Si cambió de identidad o proveedor, su línea vieja va a `excludedM3u` (si no, la app la
   muestra como canal suelto).
4. Actualiza `backups.json` con `python scripts/refresh_backup_numbers.py`.
5. Mismo cierre de arriba (suites, ESTADO, verificar en remoto).

## Cambiar el logo de un canal

1. El archivo va a `logos/` y debe verse sobre fondo oscuro (versión blanca si hace falta).
   Familias exactas (ESPN, TNT Sports, Eurosport): mismo lienzo y posición, solo cambia el
   número (`docs/decisiones-por-canal.md` tiene el detalle por familia).
2. Cambiar `logoPath` en el layout **exige re-sellar** y aprobación explícita del usuario.
3. Ojo con la rama de trabajo `logos-vectoriales-preview`: ahí viven los SVG candidatos **no
   aplicados** (95 archivos para 101 filas; el publicado sigue apuntando a PNG). No confundir
   el candidato con lo publicado (ver `docs/lista1-vectorial-candidatos.md`).

## Fijar una fuente de EPG o un respaldo de guía

1. Busca candidatos con `python tools/epg_buscar_respaldo.py <tvg-id>` (o `--una-fuente`):
   descarga EPGShare y las guías FAST y compara 24 h (inicio ±5 min, mismo título; sirve con
   ≥90 % y ≥5 programas).
2. Suma el respaldo en `EPG_EXTRA_BACKUP_CHANNELS` (`update_m3u.py`) o en
   `epg-overrides.json` (`"backups": [{"source", "source_id"}]`), con el feed regional que trae
   ese id (el sufijo del id indica país: comprobarlo, p. ej. `.tr` puede estar en TR1 o TR3).
3. Fuente nueva como tal = adaptador en `epg_sources/` (u `OFFICIAL_EPG_SOURCES` / entrada en
   `EPG_SOURCES`) + fila de identidad + test. Una fuente que falla solo afecta a sus canales.
4. Sin candidato al 90 % no se asigna nada. Detalle y mezcla por prioridad: `docs/epg.md`.

## Convertir un clon en respaldo (o lo contrario)

1. Confirma el clon como mandan las reglas (`AGENTS.md` § Señales): mismo contenido por
   fotograma simultáneo y audio correlacionado ≥0,6 en tramo continuo (pista en español,
   desfase ±90 s, dos pasadas). En ESPN/deportivos, el mismo evento en vivo en ambas pasadas no
   cuenta.
2. Al pasar un principal a respaldo, hereda sus respaldos. La copia sale de la lista publicada
   y queda en `backups.json` (o en `backupm3u` del layout solo en los casos ya aprobados:
   ver `docs/respaldos.md`).
3. Sin confirmación suficiente queda como canal independiente; no se elimina por sospecha.

## Restaurar un canal con todos sus clones

1. Ver la entidad y sus clones: `python scripts/papelera_entidades.py list "<canal>"` (o `--json`). Agrupa las cuatro papeleras (respaldos, bloque, layout y TvVoo) sin mezclar feeds activos distintos.
2. Revisar el dry-run: `python scripts/papelera_entidades.py restore "<canal>"` (sin `--apply` no toca archivos). Si la consulta es ambigua, precisar el `tvg-id` que muestra la lista.
3. Aplicar: `python scripts/papelera_entidades.py restore "<canal>" --apply`. Mueve las copias de `backups.json` a `backups`, el bloque a `data/lista2-nuevas.m3u`, las filas borradas de canal del layout a `active` (re-sella el layout `chat` y sincroniza `presentation-overrides.json`) y quita las claves TvVoo de su papelera.
4. Revisar el diff (las copias de respaldo siguen `deleted` en el layout), correr suites y publicar con `targeted_update.py` o el workflow dirigido según corresponda.

## Promover un respaldo a principal

- Desde la TV: el usuario elige «Promover a principal» en el selector y la app deja un pedido
  `promote-main` en `data/app-requests/`; lo aplica `app-requests.yml`. No lo hagas a mano salvo
  pedido expreso en el chat.
- Automático: la medición diaria cambia la principal cuando la mejor copia gana por el margen
  de evidencia (estabilidad ≥60, puntaje esperado e incertidumbre de las muestras; si la
  diferencia es chica se revisa cara a cara en la misma corrida:
  `scripts/backup_ranking.py`, `docs/respaldos.md`). La URL nueva se fija en
  `stream-overrides.json` y se publica con `python targeted_update.py --mode stream`; el
  `tvg-id` nunca cambia. Después de publicar, `scripts/verify_backup_principals.py` audita la
  principal contra `backups.json`, las listas y el artefacto de medición.

## Trampa: la guía no vive en git

`epg.xml`, `epg-2.xml`, `channel-catalog.m3u` y el estado de la guía viven en el release fijo
`datos` (`datos_release.py`); las copias en el checkout están stale y en limpieza pendiente
(ESTADO). No las edites ni las commitees. Para ver lo publicado: `git show origin/main:<archivo>`
o el asset del release `datos`. Si falta saber si la limpieza sigue pendiente, busca el PR con
`gh pr list --search datos` en vez de asumir.
