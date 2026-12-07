# XITE recuperables

Los canales XITE que se sacaron de Lista 1 quedan en `data/xite-recuperables.json` con su
`tvg-id`, nombre, logo, URL vieja y consultas de búsqueda. **No se borran**: la fila del layout
queda en `deleted` y el `tvg-id` queda en `excluded_m3u`.

## Qué se sacó (2026-12-07)

Los 5 XITE que apuntaban al **mismo playlist genérico** de Rakuten
(`https://xite-rakuten.amagi.tv/playlist.m3u8`), que no es una señal propia:

- XITE Nuevo Latino
- XITE Siempre Latino
- XITE 80s Flashback
- XITE 90s Throwback
- XITE Just Chill

Siguen en Lista 1:

- **XITE Hits** (`XITEHits.nl@Germany`): feed AMAGI/Samsung UK.
- **XITE Rock x Metal** (`XITERockxMetal.nl`): feed Pluto.

## Cómo recuperar uno

1. Lee `data/xite-recuperables.json`.
2. Busca un feed **propio** del canal. Consultas base:
   - `"XITE Nuevo Latino" m3u8`
   - `"XITE Siempre Latino" m3u8`
   - `"XITE 80s Flashback" m3u8`
   - `"XITE 90s Throwback" m3u8`
   - `"XITE Just Chill" m3u8`
   - `"xite-rakuten.amagi.tv"` (solo como pista; el feed genérico no sirve para 5 canales)
3. Verifica **dos veces** con `ffprobe`/`ffmpeg` que abra y entregue video, no solo HTTP 200.
4. Si abre:
   - Devuelve la fila del layout a `state: "active"`, `sourceList: "1.m3u"`, con su `number`/`order`.
   - Quita el `tvg-id` de `excluded_m3u`.
   - Agrega la entrada a `m3u.m3u`/`1.m3u` y a `orders`.
   - Borra el canal de `data/xite-recuperables.json`.
   - Regenera `data/app-layout.json`, corre las pruebas y publica en el mismo PR.
5. Si no abre, déjalo en el registro con la fecha y el motivo.

## Búsqueda diaria

`.github/workflows/restaurar-xite.yml` corre todos los días:

1. Busca en GitHub los 5 nombres exactos.
2. Baja los archivos que los mencionan y saca las URLs.
3. Prueba cada URL dos veces con `ffmpeg`; descarta el feed genérico y las URLs con credenciales.
4. Si una URL abre, `scripts/restaurar_xite.py` reactiva el canal, agrega la M3U, orden,
   `stream-overrides.json` y regenera `app-layout`.
5. Corre las pruebas. Si pasan, abre un PR y lo mergea solo; si fallan, no publica nada.

Si GitHub bloquea el auto-merge, el PR queda abierto para revisión.
