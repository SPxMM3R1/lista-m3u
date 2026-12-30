# Canales recuperables

Los canales que se sacaron de Lista 1/2 por no abrir quedan en
`data/canales-recuperables.json` con su `tvg-id`, nombre, logo, URL vieja, motivo,
fecha y consultas de búsqueda. **No se borran**: la fila del layout queda en
`deleted` y el `tvg-id` queda en `excluded_m3u`.

## XITE (5)

Apuntaban al mismo playlist genérico de Rakuten
(`https://xite-rakuten.amagi.tv/playlist.m3u8`), que no es una señal propia:

- XITE Nuevo Latino
- XITE Siempre Latino
- XITE 80s Flashback
- XITE 90s Throwback
- XITE Just Chill

Sigue en Lista 1 **XITE Hits** (Samsung Alemania desde el 2026-12-30); **XITE Rock x Metal**
(Pluto) está en la papelera desde la app.

## M1 y M2 (2)

`M1.ua@SD` y `M2.ua@SD`, música de Ucrania. El panel
`stream.mcquack.net` devuelve **403** en dos pasadas; no hubo feed alternativo
verificado. Los feeds que sí abren (`1tv.od.ua`, `91.194.79.46`) son de
**Перший міський**, no de M1/M2.

## Cómo recuperar uno

1. Lee `data/canales-recuperables.json`.
2. Busca un feed **propio** del canal. Consultas base:
   - `"XITE Nuevo Latino" m3u8`, `"XITE Siempre Latino" m3u8`,
     `"XITE 80s Flashback" m3u8`, `"XITE 90s Throwback" m3u8`,
     `"XITE Just Chill" m3u8`
   - `"M1 Ukraine" m3u8`, `"M2 Ukraine" m3u8`
   - `"xite-rakuten.amagi.tv"` solo como pista; el feed genérico no sirve.
3. Verifica **dos veces** con `ffprobe`/`ffmpeg` que abra y entregue video.
4. Si abre: `python scripts/restaurar_canal.py --tvg-id <id> --url <url>`, corre
   las pruebas, revisa el PR y publica. El script reactiva la fila, agrega M3U,
   orden, `stream-overrides.json`, regenera `app-layout` y quita el registro.
5. Si no abre, déjalo en el registro con la fecha y el motivo.

## Búsqueda diaria

`.github/workflows/restaurar-recuperables.yml` corre todos los días:

1. Busca en GitHub cada nombre con su consulta del registro.
2. Baja los archivos que los mencionan y saca las URLs.
3. Prueba cada URL dos veces con `ffmpeg`; descarta el feed genérico y las URLs
   con credenciales.
4. Si una URL abre, restaura y corre las pruebas.
5. Si pasan, abre un PR y lo mergea solo; si fallan, no publica nada.

Si GitHub bloquea el auto-merge, el PR queda abierto para revisión.
