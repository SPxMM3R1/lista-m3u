# TvVoo tras el retiro de la instancia pública — 2026-11-06

`tvvoo.hayd.uk` redirige a la guía de ElfHosted con la marca `retired`; en CI,
la API responde 429. No se debe conservar `/live/` como fuente permanente.

Lista 1 conserva sus seis identidades TvVoo, nombres, logos, números y EPG.
Sus URL y las de esas seis filas canónicas pasan a referencias
`tvvoo://channel/<catalogKey codificado>`. `pin_resolver_metadata` migra una
URL del host retirado únicamente si declara `x-resolver="tvvoo"` y una
`x-resolver-stable-id` válida. No infiere identidades desde nombres.
Se declara también `x-resolver-country`, derivado de la identidad. Una tabla cerrada
`TVVOO_LEGACY_REFERENCE_KEYS` conserva los seis tvg-id históricos sin permitir
que apunten a otro alias. El runner las informa como `identity_only`; eso no acredita reproducción.

VibeM3U 0.6.59 conserva `TvVooStreamResolver` y su selector, pero obtiene los enlaces
mediante `VavooSessionClient` en RAM. El engine
publicado sigue llamándose `tvvoo`; no cambia el contrato ni la identidad. Con
MediaFlow, se descubre el destino original en el catálogo Vavoo y se entrega
al extractor configurado por el usuario, sin consultar la instancia retirada.

Las variantes se obtienen del inventario del código oficial
https://github.com/qwertyuiop8899/tvvoo/blob/main/src/channels/lists.json
sin resolver enlaces ni tokens. Un país ausente (Italia no está en ese archivo)
se considera fallo y conserva sus variantes anteriores. Desde el 2026-11-16 ese caso no impide renovar
`generatedAt` (antes congelaba el archivo y la app descartaba todas las variantes a los 7 días). Nunca interpretar una
lista vacía como desaparición de todas las señales de un país.

El editor de catálogo (`site/provider-catalog.mjs`) usa el mismo inventario que `tvvoo_variants.py`:
el `lists.json` de ese repositorio. Filtra por país igual que el runner (país en minúsculas sin
caracteres fuera de a-z y nombre no vacío). Un país sin canales en el inventario se informa como
fallo de esa carga, no como lista vacía.

Pruebas de la ruta nativa en VibeTV, 2026-11-07 02:21–02:22 UTC:
Sky Sports Main Event, TNT Sports 3, TNT Sports 4 y Eurosport 1 superaron playlist y segmento.
TNT 3 y 4 además mostraron video real (rugby y cricket) en la app. DAZN F1 y
Eurosport 2 mantienen fallos de origen 502/403. Son fallos
de esas fuentes, no una recuperación completa de las seis señales. En la
instancia local de referencia, Main Event mostró Sky Sports News: no cambiar
su EPG o nombre automáticamente a partir de ese alias mal rotulado.

La instancia Node local fue una prueba aislada, se apagó antes del test nativo
y no es necesaria para la TV. No se publican firmas ni URL de sesión.

La presentación guardada nunca debe quitar alias/country de una referencia.
`apply_presentation_overrides` conserva los metadatos de enrutamiento actuales
al aplicar nombres, grupos y logos antiguos. Validación real de sincronización:
13 selecciones reconciliadas, 0 pendientes y contrato con 1.494 identidades TvVoo.

Entrega coordinada verificada el 2026-11-07: runner 42329413083 correcto;
VibeM3U v0.6.59/268 publicado (tag 2e2ed9d), CI 42330554604 y Release
42372890583 correctos. El parser de esa versión admite los seis IDs históricos
mediante tabla cerrada; versiones previas pueden omitir las nuevas referencias.
El éxito del runner valida identidad/publicación, no que todas las fuentes
estén emitiendo. DAZN F1 y Eurosport 2 fallaron en origen en la prueba Android;
Main Event mostró otro feed en la referencia local. No se altera EPG ni identidad.

El inventario de GitHub no es el catálogo real: Vavoo (`POST https://kool.to/mediahubmx-catalog.json`
con firma de `/api/app/ping`, como `VavooSessionClient`) tenía el 2026-11-17 Italia y nombres
distintos (p. ej. «TNT SPORT 1», no «TNT SPORTS 1»). Antes de dar por muerto un alias, buscarlo
ahí y probarlo en la app con fotograma. Detalle en la bitácora de `ESTADO.md` del 2026-11-17.

## Bloque TvVoo de Lista 2 (apagado; resumen al 2026-11-29)

- Fuera del layout: `tools/build_lista2_tvvoo_block.py` → `data/lista2-tvvoo-bloque.m3u`, pegado al
  final de Lista 2 por `with_tvvoo_catalog_block`. **Apagado** a pedido del usuario («Elimina todos
  los vavoo en lista 2 por ahora»): `TVVOO_CATALOG_BLOCK_ENABLED = False` en `update_m3u.py`. Se
  reactiva con `True`; archivo y herramientas se conservan.
- Filtros del generador: solo deportes y música (`SPORT_PATTERN`/`MUSIC_PATTERN`) más todo TVE
  (`TVE_PATTERN`); fuera los países de `EXCLUDED_COUNTRIES` (Rusia, Turquía, Rumania, Polonia,
  Países Bajos, Bulgaria, Balcanes, Albania), `PERMANENTLY_REMOVED_CHANNEL_NAME_PATTERNS`, los que no
  abrieron (`contracts/lista2-tvvoo-sin-respuesta-20261117.json`) y los que ya están en Lista 1.
- La papelera de la app anota estos canales en `data/lista2-tvvoo-papelera.json`; «Pedidos de la
  app» rehace el bloque. `targeted_update.py` no copia el bloque a los órdenes de Lista 2.
- No meter el catálogo completo en el layout: con ~8.000 filas la app se quedaba sin memoria.
- `EXTERNAL_TVVOO_COMPLEMENT_BLOCK_IDS`: 17 filas del complemento con falla repetida que no se
  publican en Lista 2 (no son tombstone; siguen en `channel-catalog.m3u`).
- Si Vavoo falla en masa (`mediahubmx-catalog.json` «Internal error»), no es el canal: no mandar a
  la papelera por eso.
