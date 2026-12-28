# REGLAS.md — reglas vigentes de Lista M3U

Reglas propias de este repositorio; las de la app (versiones, diseño, control) están en el
`REGLAS.md` de VibeM3U. Si un documento antiguo dice otra cosa, manda este.
Sin fechas ni historia: al cambiar una regla se reemplaza la línea (la historia está en los
commits y en `docs/archivo/REGLAS-hasta-2026-11-29.md`). El estado de hoy va en `ESTADO.md`.

## 1. Repositorios y límites

- **Lista M3U** (`SPxMM3R1/lista-m3u`): catálogo público, runner de canales y EPG, logos y editor
  web (`site/`). **VibeM3U** (`SPxMM3R1/vibem3u`): app Android TV y auxiliar local del editor.
- Un commit por repositorio; nunca editar uno desde el otro.
- **Diseño** (editor web y logos): primero un mockup dibujado con código, mostrado al usuario; se
  aplica sin esperar otro «ok», porque su pedido ya es la aprobación. Si pidió solo el mockup, se
  queda en el mockup.
- Nunca publicar tokens, credenciales, URL firmadas ni URL HLS de sesión (JSON, M3U, EPG, logs,
  commits). Excepción decidida por el usuario: el código gratuito de Highfly va en
  `HIGHFLY_MANIFEST_URL` (§6).

## 2. Identidad de canales

- Identidad estable: `tvg-id` (M3U), `catalogKey` (Highfly) y `countryKey|alias` (TvVoo).
  `providerResourceId`, `resolverSlug`, `leaf:` y las URL HLS rotan: nunca son identidad.
- TvVoo: `providerResourceId` = `catalogKey`; `countryKey` = prefijo de `catalogKey`; `country`
  es solo texto visible.
- Un canal con dos proveedores tiene **una** fila en el catálogo con su resolutor real
  (`x-resolver`) y los alias del otro en `x-tvvoo-aliases` (solo para EPG y logo; no lo vuelven
  TvVoo). La app reproduce cada selección con su propio proveedor desde el layout.
- Highfly: `resolverSlug` = hoja sin `leaf:`. `identityState` es para el runner (EPG y logo); no
  impide reproducir.
- Contrato compartido de filas de proveedor: `contracts/layout-provider-rows.json` (lo validan
  editor, runner, app y auxiliar; copia idéntica en VibeM3U). Toda regla nueva va ahí primero.
  Detalle: `VIBEM3U_ID_CONTRACT_EPG_LOGOS.md`.
- Un host nuevo de un resolutor (p. ej. TVN) no se publica hasta que la app lo tenga en su lista
  permitida: con un host desconocido la app pierde todos los resolutores.
- Nauta y M6Foot están retirados por completo (filas, guías, respaldos, código y resolutores). No
  volver a agregarlos sin pedido nuevo; sus registros en `contracts/` y `data/app-requests/` son
  historia.
- «Definitivo» (fuera de prueba) es un estado editorial, no garantía de guía: sin fuente o
  identidad regional inequívoca, la EPG o el logo quedan pendientes; nunca se inventa `Live` ni se
  usa otra región por parecido.

## 3. Catálogo editorial

- `data/channel-editor-layout.json` lo lee la app (orden, número, visibilidad, nombre, logo; desde
  la 0.6.72 vía `data/app-layout.json`): un error puede impedir que abra.
  `data/vibem3u-selection.json` lo lee el runner y declara los mismos canales de proveedor activos.
  Layout + selección + presentación se publican juntos, generados con `editor-core`.
- **Solo existen Lista 1 y Lista 2** (decisión permanente del usuario). Toda fila tiene
  `sourceList` `1.m3u` o `2.m3u` y su canal queda escrito en esa lista (las de proveedor, en
  `orders` con su `catalogKey`, publicadas con `x-resolver`; TvVoo además con
  `x-resolver-stable-id`). La app no agrega canales que ninguna lista encendida trae.
- Numeración 1..N sin huecos, Lista 1 primero (`normalizeLists`). Respaldos (`backupm3u`) y
  señales preferidas (`preferredM3u`) van después de los visibles y no ocupan número. Una fila
  cambia de lista con «Lista de publicación», no por su número.
- Categorías con nombre corto de una palabra o frase (Nacionales, Internacional, Cine,
  Documentales, Infantil, Música…), nunca «X, Y y Z». La app arma sus filtros con `group`; la M3U
  se alinea con `info_lines`.
- **Sin coletilla de feed en Lista 1** (pedido del usuario, 2026-12-05): el nombre visible no
  lleva país ni feed al final («HBO», no «HBO Latinoamérica»). Excepción: los dos ESPN Premium
  siguen como «ESPN Premium Chile» y «ESPN Premium Argentina» para distinguirlos, y lo mismo todo
  canal con más de un feed en Lista 1 («ESPN 2 Chile», «ESPN 2 Colombia», «ESPN 2 Norte»). Las señales ZX, Z e IXP que van tras su canal (2026-12-06) llevan esa sigla («Telehit ZX») por la misma razón. Las filas TvVoo
  y Highfly conservan su nombre canónico en el texto del M3U (`TVVOO_STREAM_RESOLVER_IDS` busca
  por nombre); solo cambia `displayName` del layout. No usar nombres de
  `PERMANENTLY_REMOVED_CHANNEL_NAME_PATTERNS` (p. ej. «Turquía»): el runner borraría la fila.
- Adultos: todo canal del grupo «Adultos» va en `adultos.json` (la app los oculta hasta la clave).
  Comparar señales de adultos solo por huella de fotograma; sin logo seguro quedan sin logo. Nunca
  usar `xc.adultiptv.net/live/...` (credenciales demo en la ruta); las marcas de las listas de foros
  (PenthouseX, BRAZZERS…) son etiquetas cosméticas.
- Respaldos M3U: identidad estable (`tvg-id`) en `backupm3u`, solo filas HTTP(S), nunca
  resolutores, enlaces firmados ni IDs opacos. La app oculta las filas enlazadas.
- **Respaldos ESPN**: solo 1280×720 a 59,94/60 fps reales (framemd5, no metadatos) y con el mismo
  rótulo OSD; 1080i, 1080p y 480 no son respaldos (van sueltos a Lista 2). Tope 16 por canal en el
  layout (VibeM3U 0.6.23+).
- **Un canal por feed** (pedido del usuario, 2026-12-24: «Agrega ambos, con nombre del feed, los 480p
  igual. Haz lo mismo con todos los canales que encuentres otros feed»): si un canal tiene copias
  de feeds con programación distinta (Chile, Colombia, Norte…), cada feed es un canal aparte con su
  nombre real de FTA, guía y respaldos propios; Chile va primero. Si queda una sola señal, va a secas.
  Nunca se mezclan feeds en los respaldos. Feed = otra programación medida
  (fotograma + audio en dos momentos), no cada copia. Esos canales llevan `"regla_espn": false`
  en `backups.json`. Lo bajo 720p que el usuario mandó a la papelera
  (`contracts/bajo-720p-papelera-20261226.json`) no se repone sin pedido nuevo. Una copia de otro
  feed sacada a mano queda en papelera como «feed no Chile».
- **Papelera por entidad**: canales clones entre sí (respaldos, contratos verificados, nombre/URL) son
  una entidad; pedir devolver uno restaura todos sus clones con `scripts/papelera_entidades.py restore`;
  los feeds activos distintos nunca se unen.
- **TvVoo UK**: lista cerrada de equivalencias BT/TNT verificadas por fotograma (`UK_VERIFIED_SIGNALS`,
  `TVVOO_UK_EQUIVALENCIAS.md`): BT ESPN = TNT 4, BT SPORT 3 HD = TNT 3 (sumada a pedido del usuario),
  TNT SPORTS ESPN excluido. No generalizar SPORT=SPORTS ni añadir HD/BACKUP sin verificar.
- **Variantes TvVoo** (`tvvoo_variants.py` → `data/tvvoo-variantes.json`, tope 240 KB): las otras
  entradas del mismo canal y país (HD, FHD, UHD, 4K, SD, HD+, HEVC, H265, (BACKUP n)). SPORT ≠
  SPORTS; (MATCH TIME), [LIVE DURING EVENTS ONLY], (LOCAL) y RAW no son hermanas; nunca se cruzan
  países. Una hermana ausente se conserva 3 corridas y un país ausente conserva su copia. Tras una
  consulta correcta se renueva `generatedAt` cada 24 h (la app las descarta a los 7 días).
- Un cambio editorial no requiere APK nueva.

## 4. EPG

- Alcance: Lista 1 más los canales gestionados con fuente. Lista 2 solo publica guía de
  `epg-l2-map.json`, con fuente real de ≥ 18 h futuras (`epg-2.xml` comprimida con
  `data-guide-of`, VibeM3U 0.6.27+).
- No asignar guía por posición, nombre parecido, bitrate ni URL. Se elige con fotograma
  (programa al aire = título de la guía); ante la duda, pendiente (`epg-pending.json`). Sin
  relleno técnico.
- **Dos fuentes independientes por canal de Lista 1** (segunda solo si coincide ≥ 90 % en inicios
  y títulos; `tools/epg_buscar_respaldo.py`). Un feed sin programas futuros cuenta como fallo.
- Mezcla por prioridad (`epg_source_chain`): override `primary: true` → Red Bull → oficial →
  Zapping → fuente base → TecnoCentro → Pluto → EPGShare/FAST de respaldo → guía publicada anterior
  (6 h de pasado). La de arriba manda donde tiene programas; las demás rellenan huecos y un bloque
  ya al aire se recorta. Oficial incompleta (CHV, `EPG_INCOMPLETE_OFFICIAL_IDS`) = solo relleno.
- Si en una corrida no se descargó la fuente principal de un canal, se conserva su guía anterior
  mientras le queden ≥ 24 h (`EPG_BACKUP_ONLY_KEEP_HORIZON`). Una parte con ≥3 fallos seguidos en
  `epg/estado.json` baja al final de la cadena de ese canal hasta volver a descargar bien.
- `shift_minutes` en `epg-overrides.json` (−120..120, ≠ 0) corre solo la fuente principal del
  override; nunca el respaldo ni la guía publicada anterior.
- Objetivo ≥ 24 h por canal (12 h para las fuentes cortas de `EPG_SOURCE_LIMITED_COVERAGE`, hoy
  Red Bull), hasta 8 días; las fuentes de Lista 1 se adelantan al quedar < 25 h.
  Claro limita por inicio consultado: se encadenan ventanas a +18 h hasta 96 h si las trae.
  Una parte no se descarga mientras todos sus canales sigan sobre su cobertura requerida.
- Sinopsis (`donate_epg_descriptions`, `<desc>` ≤ 600 caracteres): se toma de otra fuente del
  mismo canal si se superpone ≥ la mitad y el título coincide (o mismo título a < 3 h); nunca de
  otro día ni inventada. Donantes que no entran a la parrilla: Zapping y Claro Video (`authpt` se
  lee de clarovideo.com en cada corrida y nunca se guarda; igual las claves públicas de la API v2
  de WhaleTV+, que se leen del reproductor).
- Títulos: mayúsculas de estilo («NEWSHOUR») pasan a «Newshour» si la propia guía escribe la
  palabra normal 3+ veces (`epg_plain_vocabulary`); las siglas reales se respetan
  (`EPG_CAPS_KEEP_ACRONYMS`). Sin prefijos de categoría en el título.
- Excepciones fijas: **RWND** (`RewindTV.cl@SD`) solo continuidad `Live` en bloques de hasta 6 h
  a la hora en punto, sin fuente, sinopsis ni metadatos, nunca la Rewind TV de EE. UU. **La Red**:
  solo `lared.cl` (pestañas lun..dom = próximos 7 días desde hoy); si falla, se conserva su última
  parrilla real. **TVN3**: Zapping aunque a veces no calce (decisión del usuario); la guía completa de Zapping
  (hoy + mañana) responde desde GitHub. **France 24 English**: quitar
  `(EN)` de los campos visibles solo en esa identidad. **FreeEPG Guatemala** solo para los cinco
  IDs GUA de `epg-overrides.json`.
- Fuente nueva = adaptador en `epg_sources/` (u `OFFICIAL_EPG_SOURCES` / entrada XMLTV en
  `EPG_SOURCES`) + fila de identidad + test. Una fuente que falla solo afecta a sus canales.
- La app lee `<title>` y `<desc>`, no `<sub-title>` (el usuario decidió dejarlo así).
- Detalle y decisiones de EPG: `docs/epg.md`.

## 5. Logos

1. Orden: logo elegido para la identidad → logo local de esa identidad → alias + país con
   coincidencia única → búsqueda editorial por nombre, país y categoría.
2. Nunca son identidad del logo el nombre con `(FHD)`, el `leaf` ni el archivo remoto.
3. Ante la duda, el logo de su marca; nunca el de otra región. Todo canal publicado lleva logo
   (`tests/test_all_logos.py`), salvo adultos sin logo seguro.
4. Siempre locales en `logos/` (la app solo acepta esas rutas); vectoriales en SVG, el resto PNG,
   visibles sobre fondo oscuro (versión blanca si hace falta). Lado máximo 512 px, ≤ 64 KB y ≤ 40 KB
   si pasa de 512 px (`tests/test_logo_size.py`).
5. `logos/history/` solo si el editor lo elige; el runner no lo elige solo.
6. Familias exactas (ESPN, TNT Sports, Eurosport): mismo lienzo y posición, solo cambia el
   número; los PNG de familia llevan un píxel alfa 4 en las esquinas. MTV: marca de 514×308 px en
   referencia 1280×783 y 36 px al nombre, sin cambiar colores ni formas.
7. `tools/assign_channel_logos.py` copia logos reales de `tv-logo/tv-logos`, nunca placeholders.
8. La coincidencia por nombre (`suggestLogo`, `assign_channel_logos.py`) no exige país, salvo los
   logos de canales nacionales (`NATIONAL_LOGO_KEYS`: chilenos, M2, Sport TV), que solo valen para
   su país; las banderas de `logos/tvvoo-paises/` nunca cuentan.

## 6. Publicación automática (Lista M3U)

- Todo corre en GitHub Actions; nada en el PC del usuario. Todos los push integran `main` y
  reintentan; **nunca force-push**.
- Canales (`update-channels.yml`): cron `0 4,10,16,22` America/Santiago y cada commit editorial;
  grupo `m3u-publisher` (compartido con cambios dirigidos). Un job por proveedor y uno final.
- EPG (`update-epg.yml`): despachador cada 30 min que baja solo las fuentes vencidas, más tras
  canales y al cambiar `epg/manual/**`. La guía no se commitea: `epg.xml`, `epg-2.xml`,
  `channel-catalog.m3u` y el estado de la guía (`epg/` sin `manual/`, en `epg-estado.tar.gz`)
  viven en el release fijo `datos` (`datos_release.py`); la app lee la guía desde la cabecera
  `x-tvg-url` de cada M3U. Todos los escritores van en el grupo `m3u-publisher`.
- Highfly (`update-highfly.yml`): publica `data/highfly-live.json` y copia el id vigente de cada
  `catalogKey` al layout y a la selección. `HIGHFLY_MANIFEST_URL` lleva el código gratuito del
  usuario SOLO para las TV. Desde 2026-12-13 el runner no consulta la señal de Highfly (la app lo
  hace al reproducir): solo lee el catálogo público para los ids, `highfly-live.json` sale vacío y
  las M3U llevan los enlaces papacito sin `ft=`. Si Highfly
  lo bloquea (papacito da el video «stream could not be verified»), se saca otro en
  `sports.highfly.to/configure` (no se automatiza la verificación). Premium se pega en cada TV. La app abre el enlace directo y, si la hoja rotó,
  usa su resolutor.
- `revisar-servidores.yml` (semanal): consulta el catálogo público de los servidores ya usados y reporta señales nuevas de canales conocidos; no cambia listas.
- El Raw de GitHub cachea minutos: verificar con `git show origin/main:<archivo>`.
