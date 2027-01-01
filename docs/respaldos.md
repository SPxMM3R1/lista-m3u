# Respaldos: reglas vigentes

> Movidas desde `AGENTS.md` el 2026-10-31 sin cambiar el texto. **Léelo antes de tocar respaldos** (`backupTvVoo`, `backupCountries`, `backups.json`, variantes TvVoo). Cada bloque conserva la sección de `AGENTS.md` de la que salió.

## Cómo trabajar

- **Sin respaldos directos (2026-10-22, decisión del usuario)**: solo se usan respaldos TvVoo (`backupTvVoo`, `backupCountries`). No volver a crear `backupm3u` ni `preferredM3u` salvo pedido explícito; las señales directas extra van como canales independientes de Lista 2 (con guía en `epg-l2-map.json`). `tests/test_channel_quality_backups.py` lo verifica. **Excepción 2026-12-11** (pedido del usuario «los clones sean backups, no eliminarlos»): los pares espejo confirmados por fotograma idéntico ESPN 4HD/6HD/7HD de Lista 2 llevan `backupm3u` (principal + copia espejo en otro servidor, `contracts/clones-a-respaldo-esphd-20261211.json`); ESPN 5HD suma sus copias espejo a `backups.json` de la principal de Lista 1. Ningún otro activo puede llevar `backupm3u`.
- **Respaldos TvVoo de otros países** (2026-10-06): una fila TvVoo con `backupCountries` (lista de countryKey, hasta 6) suma en `tvvoo-variantes.json` el mismo canal de esos países después de sus hermanas. Solo por pedido explícito (hoy Eurosport 1 y 2); la regla general sigue siendo no cruzar países. Desde 2026-11-08 también vale en una señal directa con `backupTvVoo` (el país propio es el del respaldo): Eurosport 1 de Lista 1 es la directa `IPTVOrg.Eurosport1.fr-Spain` con respaldo TvVoo España y los 6 países que tenía la fila TvVoo.
- **Versiones hermanas TvVoo** (`tvvoo_variants.py` → `data/tvvoo-variantes.json`, en el workflow de Highfly): por cada canal TvVoo elegido, las otras entradas del mismo canal y país (HD, FHD, UHD, 4K, SD, HD+, HEVC, H265, (BACKUP n)). La app las prueba si la elegida no entrega video. SPORT y SPORTS no se igualan (en DE/IT «SKY SPORT» es la señal local y «SKY SPORTS» la inglesa); (MATCH TIME), [LIVE DURING EVENTS ONLY], (LOCAL) y RAW no son hermanas; nunca se cruzan países. Una hermana que falta en el catálogo se conserva 3 corridas (TvVoo omite entradas de una consulta a otra). Varias versiones elegidas comparten la ficha del catálogo (guía y logo; nombre/logo personalizado de la primera) y una versión sin ficha usa la de su hermana.
- Vigencia de variantes TvVoo: `generatedAt` se renueva cada 24 h tras consultar con éxito
  los catálogos aunque no cambien los alias (la app descarta el archivo a los 7 días).
  No renovar por fecha solamente si hay errores del proveedor; conservar los respaldos.
- Excepción BT/TNT UK: solo nombres completos verificados por fotograma en
  `TVVOO_UK_EQUIVALENCIAS.md`. BT ESPN corresponde a TNT 4; TNT SPORTS ESPN es ESPN US.
  BT 3 HD queda excluido por contenido distinto; no extender la excepción por sufijos.
  Las exclusiones se aplican también al conservar variantes publicadas antes.

## Publicación automática

- **Señal preferida** (2026-10-04): una fila M3U puede llevar `preferredM3u` (tvg-id de otra fila M3U activa de la misma señal; campo «Señal preferida» en el editor). La app 0.5.65+ abre esa señal primero, usa la propia de respaldo y no muestra la otra fila sola. Solo es del layout; el runner no lo usa.
- **Respaldo TvVoo** (2026-10-04): una fila M3U puede llevar `backupTvVoo` (catalogKey de la misma señal en TvVoo; campo «Respaldo TvVoo» en el editor). Es solo del layout: la app 0.5.64+ abre el directo y pasa a TvVoo si falla. El runner no lo usa.
- Respaldos de un canal M3U en el layout: `backupTvVoo` (catalogKey TvVoo), `preferredM3u` (otra fila M3U que la app abre primero) y `backupm3u` (hasta 16 identidades estables, ordenadas). Admite filas M3U HTTP(S) (las referencias Nauta se retiraron el 2026-10-29, ver «Nauta y M6Foot retirados» en `AGENTS.md`); solo establecer el vínculo con petición editorial explícita. No guardar URLs de proveedor, tokens ni HLS firmados. El runner publica las filas igualmente. **VibeM3U 0.6.23+ (`MAX_DIRECT_BACKUPS = 16`) ya usa hasta 16**; el APK v0.6.23 está publicado.

## Reglas funcionales vigentes

- **Respaldo TvVoo (`backupTvVoo`)**: válido en filas M3U y en filas Highfly (2026-10-17), nunca en filas TvVoo. Formato `paisclave|vavoo_…%7Cgroup%3Axx`; para Sky UK solo `unitedkingdom`/`group:uk` con nombre exacto. Un cambio hecho desde el chat se sella con `approval.source = "chat"` (ver `tests/catalog_approval.py`).
- **Formato de `backups.json` (2026-10-24)**: clave = tvg-id del principal en Lista 1 o Lista 2; `fields` explica cada campo. Cada copia lleva `tvg_id`, `display_name`, `url`, `group` (los que lee la app), `source_name`, `from_list` y `from_number` (de dónde venía). `number` es informativo: lo pone al día el workflow «Actualizar números de respaldos» (`backup-numbers.yml`, `scripts/refresh_backup_numbers.py`), que corre al final, cuando terminan los workflows del catálogo; el emparejamiento es siempre por tvg-id. `tests/test_backups_json.py` exige que el principal tenga fila en el layout activa (o histórica si se recupera) y que las copias estén fuera de las listas.
- **Clones internos de Lista 2 (2026-12-28)**: un principal de Lista 2 puede tener sus clones en `backups.json` (la app los lee por tvg-id). Si el principal vive en el bloque de señales nuevas (`data/lista2-nuevas.m3u`, id `Nuevo.…`) necesita una fila activa en el layout (`sourceList: 2.m3u`, solo posición y backupm3u; el editor no la pone en `orders`), porque la app sólo adjunta `backups.json` a filas configuradas. Cada copia sale de `data/lista2-nuevas.m3u`, `2.m3u`, `m3u-externa.m3u` y `epg-l2-map.json`, queda `deleted` en el layout y en `backups.json` con `guide` y evidencia. La medición diaria (`scripts/measure_backup_quality.py`) lee las principales directas de `m3u.m3u` y `m3u-externa.m3u`; el ranking también puede cambiarles la principal con `stream-overrides.json`, que se aplica a `data/lista2-nuevas.m3u`. Los pedidos de la app para esas filas usan `m3u:<id>` y leen la URL fija de ambas listas (`scripts/apply_app_requests.mjs`). Pruebas: `tests/test_backups_json.py`, `tests/test_measure_backup_quality.py`, `tests/test_targeted_update.py`, `tests/app-requests.test.mjs`.
- **Lista 2 en el medidor de calidad (2026-12-28)**: todo canal activo y directo de Lista 2 tiene entrada en `backups.json` aunque no tenga copias (las tres Stingray), para que la medición diaria mida su principal; `tests/test_measure_backup_quality.py` lo exige.
- **Respaldos de Lista 2 en `backups.json` (2026-10-24)**: `backups.json` (raíz) guarda por canal de Lista 1 sus copias de Lista 2 con la misma familia y la misma guía exacta (`source_id` igual), confirmadas con captura de ambos lados. Esas copias pasan a papelera (`state=deleted`) y salen de `2.m3u`; la app las prueba en orden si la principal falla. Una copia nueva solo entra con captura y guía exacta; si la guía difiere, no es clon.
- **Respaldos por detector de clones (2026-10-28)**: una copia de Lista 2 pasa a respaldo de un canal de Lista 1 solo si abre al primer intento, graba 60 s seguidos, tiene la misma resolución y fps (comparar `r_frame_rate` y además contar cuadros reales: `avg_frame_rate` de HLS da valores falsos como 23,08 o 56) y su audio correlaciona ≥ 0,6 con la de Lista 1 grabada en paralelo. No lanzar varias familias contra el mismo servidor a la vez: 181.78.12.119 dejó de aceptar conexiones. Si la referencia de Lista 1 no graba 60 s, la familia queda sin comparar.
- **Revisión semanal de papelera (2026-12-27)**: `revisar-papelera.yml` (domingos) corre `scripts/revisar_papelera.py`: cruza por nombre normalizado todas las papeleras (`backups.json`→`papelera`, `data/lista2-nuevas-papelera.m3u`, filas `deleted` del layout con URL del catálogo y `data/lista2-tvvoo-papelera.json`) contra canales activos y dueños de respaldos; descarta URLs activas o de respaldo vigente y prueba con ffprobe 1,5 s (máx. 2 conexiones por servidor). Los que abren van a una issue con etiqueta `papelera-clones` y al artefacto `revision-papelera`; no restaura solos: confirmar clon por audio/fotograma antes.
- **Entidades de clones en la papelera (2026-12-27)**: `scripts/papelera_entidades.py list [canal]` agrupa todas las papeleras por entidad usando evidencia de clon (`backups.json` dueño ↔ copias, contratos `contracts/*clon*.json`, `tvg-id`, URL y nombre visible normalizado; nunca mezcla dos feeds activos distintos). `restore "canal"` es dry-run y `--apply` devuelve todos los clones juntos: copias de `backups.json` → `backups` (sin `papelera_*`), bloque → `data/lista2-nuevas.m3u` (ordenado por grupos de Lista 1), filas `deleted` de canal del layout → `active` (re-sella `chat`, renumera y sincroniza `presentation-overrides.json`) y claves de `data/lista2-tvvoo-papelera.json` fuera de la papelera. Las copias de respaldo del layout siguen `deleted` y las filas viejas `Nuevo.…` no entran; tras aplicar se publica con el flujo normal. Pruebas: `tests/test_papelera_entidades.py`.
- **Revisión semanal de servidores (2026-12-27)**: `revisar-servidores.yml` (domingos 13:00 UTC) corre `scripts/revisar_servidores.py`: reúne las URLs de Lista 1, Lista 2, respaldos y papeleras (layout borrado vía `channel-catalog.m3u`) y consulta una vez `http://<host:puerto>/playlist.m3u8` en cada host conocido (IPs y hosts con rutas `/play/`; endpoint Astra HTTP Play ya usado por el catálogo, sin barrido de puertos, credenciales ni IPs nuevas). Guarda en `data/servidores-estado.json` las huellas SHA-256 de los endpoints ya vistos de cada host que respondió: la primera lectura de un host es línea base (no reporta), y en las siguientes solo los endpoints nuevos cuyo nombre normalizado coincide con una entidad activa de Lista 1/Lista 2 pasan a candidatas (con `existing_on_host`/`missing_on_host` para detectar posible cambio de URL). Las candidatas se prueban con ffprobe (~1,5 s, máx. 2 conexiones por servidor) y las que abren van a una issue con etiqueta `servidores-senales` y al artefacto `revision-servidores`; las URLs candidatas solo van en el JSON del artefacto. No modifica listas, respaldos ni papelera: confirmar clon por audio/fotograma y guía antes de agregar o cambiar a respaldo. `--no-state` ignora el estado para una consulta puntual de todo lo no inventariado. Pruebas: `tests/test_revisar_servidores.py`.

## Orden por estabilidad y calidad (2026-12-07; criterio del 2026-12-08, pedido del usuario)

- La medición diaria (`backup-quality.yml`, `scripts/backup_ranking.py`) ordena las copias de cada
  canal de `backups.json` por un puntaje donde estabilidad y calidad pesan igual (2026-12-08, «no me
  sirve buena estabilidad si se ve horrendo»): (estabilidad + calidad) / 2. Calidad = 25% puntos del
  alto (1080 → 100, 720 → 80, 576 → 60, 480 → 50, 360 → 35, menos → 20; todo entrelazado vale
  88 % de esos puntos: 1080i = 88, 720i = 70,4, 480i = 44) + 25% puntos de Mbps contra
  lo que ese alto necesita (6 Mbps en 1080, 4 en 720, 2,5 abajo, tope 100) + 50% probe visual; sin
  probe visual, 40% alto + 60% Mbps. El probe visual (5 s decodificados) combina 50% bpp, 25%
  bloqueo (`blockdetect`) y 25% desenfoque (`blurdetect`), menos hasta 25 puntos por **motion
  blur** (`motion_blur`, 0–100: exceso de blur en cuadros con movimiento `vmafmotion`, descartando
  el 5 % de cortes; 2026-12-27; penalización subida a 25 el 2027-01-01, antes 15; el desenfoque
  estático también pesa más: `BLUR_STEP` 12, antes 8); es una estimación sin referencia, no VMAF
  absoluto. Un video **HEVC/H.265** multiplica el puntaje de calidad por 1,05 (tope 100;
  2027-01-01); las mediciones sin `video_codec` no reciben el multiplicador. La calidad que ordena usa las últimas 4 mediciones buenas (una por fecha; auditoría
  2026-12-11), con más peso a lo reciente (2026-12-30): 50 % del promedio de los últimos 2 días
  + 50 % del promedio de los 4. Si el último día cae 15 puntos o más respecto del promedio
  anterior, se le da otro 50 % al último valor (caída fuerte se nota en la misma corrida). El
  `calidad.puntaje` guardado sigue siendo el promedio simple; el ranking recalcula lo ponderado.
  Así un 720p de 3.807 kbps puede superar a un 1080p de 2.487 kbps. Estabilidad sin medir = 65; una
  versión con audio confirmado ausente (medición buena con `audio` vacío) puntúa 0 total y su estabilidad
  queda en máx. 40; una que no abre dos veces seguidas va al final. AC3 suma +5 (ver abajo) y
  audio 5.1 o más suma +5 aparte (2026-12-27) cuando **cualquier pista** de audio trae 6 o más
  canales (`audio_51`; 2026-12-28, «Hazlo»), en cualquier idioma; en la mañana del 2026-12-08 no
  contaba («el parámetro ac3 sácalo»); `ac3` también da la etiqueta de la app. `audio_channels`
  sigue siendo el de la **primera pista** (compatibilidad con la app); un 5.1 en una pista
  posterior ahora sí suma, y las mediciones viejas sin `audio_51` caen a `audio_channels` ≥ 6.
  El escaneo por IP de las playlists públicas (2026-12-28) sondeó las 1020 URLs únicas y encontró
  41 con 5.1 en 5 hosts, 31 no registradas antes y la mayoría en pistas secundarias; `GOLDEN
  EDGE-IXP` se confirmó clon de Golden Edge y quedó como respaldo; ver `docs/scan-ip-51.md`. Las
  mediciones anteriores al cambio no traen `audio_51`; el efecto se ve en las próximas.
- Estabilidad (`tools/probe_stability.py`): cada versión que abre se lee 30 s en vivo con ffmpeg
  (copia a null, máx. 3 a la vez por servidor). Puntaje del día: 100 − 25 por corte (el video
  bajado queda > 3 s atrás de lo que mostraría un reproductor) − 5 por error de red o de
  transporte (segmento o lista que no baja, HTTP, conexión, paquetes TS perdidos; máx. 10; los
  avisos del decodificador al entrar a mitad de GOP no cuentan);
  0 si no abre o no llega a 30 s. `quality.estabilidad.dias` guarda hasta 21 muestras de 30 s
  (`v` = 2; las muestras sin `v` de la 1.ª corrida se descartan) y `puntaje` es su promedio simple.
  Para ordenar, la estabilidad pondera **50 % el promedio de las últimas 5 muestras + 50 % el
  promedio de la ventana de 21** (≈7 días; 2026-12-28, «más peso a lo reciente»): una caída
  reciente pesa aunque el promedio de 7 días siga alto. Con menos de 3 muestras se conserva el
  prior de 65 (2 muestras ficticias), y después se mezcla con el informe de TV y se aplica el
  tope de 40 sin audio. `stability_band` usa la misma ponderación reciente que el ranking (sin
  prior, TV ni tope) para informar la banda. Estable ≥ 90,
  regular ≥ 60 (también sin medir), inestable < 60. `gh workflow run backup-quality.yml -f
  rondas=N` encadena N corridas seguidas (candado propio `backup-quality`, no el de los números) (se usó el 2026-12-08 para llenar 10 muestras en la noche).
- Una copia que no abre una vez conserva su lugar con `last_ok`; desde la segunda falla seguida
  (`fails`) baja al final. Si no abre en 7 días seguidos (`sin_senal_desde`) pasa a `papelera`
  del canal (`papelera_desde`): la app no la prueba, la medición diaria sí, y vuelve a `backups`
  el día que abre. Solo va a la papelera por no abrir una copia que alguna vez abrió desde GitHub
  (`last_ok`): GitHub mide desde EE. UU. y una que nunca abrió desde ahí puede funcionar solo en
  Chile, así que se queda en `backups`, al final (2026-12-13, «evita que se caigan si no abren solo
  desde GitHub»).
- Tiempo (2026-12-13, «que el tiempo se mida por señal y no por el proceso total»): cada señal
  tiene su tope (apertura y medición 60 s en total, `probe_bitrate.SIGNAL_BUDGET`; estabilidad
  75 s; visual 35 s) y una que no abre no gasta las otras lecturas. Las lecturas se intercalan por
  servidor. El job tiene 4 h solo como red; el log imprime cuánto tardó cada fase.
- **AC3** (2026-12-08, «las señales que vengan de la misma IP que viene Cartoon Network ahora con
  AC3, dales preferencia, y en general a las IP con AC3»): +5 puntos a una versión con AC3 y +10 a
  toda versión de un servidor «AC3» (de sus versiones que abren, ≥ 80 % traen AC3, mínimo 3; se
  calcula en cada medición; hoy solo 177.234.218.66, el de Cartoon Network). La regla ESPN manda igual.
- **ESPN** (canal con «ESPN» en el nombre; 2026-12-08, «máx. 1280 y sí o sí progresivo a 60 FPS, lo
  demás a papelera»): solo valen copias ≤ 1280×720, progresivas y ≥ 59 fps. El resto va a `papelera`
  con `papelera_motivo: "regla ESPN"` (vuelve si un día mide dentro de la regla). Una principal fuera
  de regla se cambia en el acto por la mejor copia que cumple; si ninguna cumple, se queda.
- Cambio de principal: desde 2026-12-30 decide el **puntaje esperado con margen de evidencia**
  (ver «Principal con evidencia» abajo), no un margen fijo de 10 ni «estable primero». Ya no se
  guarda `candidata`: es un campo legado que `order_channel` limpia; el cambio aplica en la
  misma corrida si la mejor copia supera a la principal por el margen de sus muestras, o si una
  segunda medición cara a cara confirma una diferencia chica. El canal conserva su tvg-id: la
  URL nueva va a `stream-overrides.json`, se publica con `targeted_update.py --mode stream` y
  la URL anterior ocupa el lugar de la copia que ganó. Unos pocos Mbps más solo ordenan respaldos.
- No cambian la principal: si no abrió una vez (puede ser bloqueo por país; con dos fallas
  seguidas sí se la puede reemplazar por quien le gane a su última medición buena), si es
  TvVoo/Highfly o tiene token, o si el canal lleva `"orden_fijo": true`. Tampoco la cambia una
  copia con estabilidad < 60.
- **Principal elegida en la app** (2026-12-08, «si en la app yo elijo una señal a mano, que exista
  un botón de promover a principal»): la app deja un pedido `promote-main` en `data/app-requests/`;
  `scripts/apply_app_requests.mjs` intercambia (la URL del respaldo va a `stream-overrides.json` y la
  principal anterior queda como ese respaldo, no va a la papelera) y anota `principal_manual` {url,
  desde}. El ranking no la cambia por puntaje; la marca se suelta si falla 2 mediciones seguidas o si
  la URL publicada ya no es esa. La regla ESPN manda igual. Sin URL fija (resolutor, token) se omite.
  El `promote-backup` de la Papelera de la app (0.6.57) sigue igual: manda la principal a la papelera.
- **ESPN de otro feed** (2026-12-24, «deja todo en chile»): copias ESPN del feed Norte, Sur o
  Colombia/Andino van a `papelera` con `papelera_motivo: "feed no Chile"` y no vuelven solas
  (`TRASH_FEED` en `scripts/backup_ranking.py`). Se distinguen por fotograma (horarios «COL»,
  «PAN/MÉX», «#ESPNF90Chile») y audio en español comparado al mismo tiempo, no por la imagen sola.
- **Feeds aparte** (2026-12-24): «ESPN 2 Chile» y los canales Colombia/Norte llevan `"regla_espn": false`
  (`is_espn` en `scripts/backup_ranking.py`): sus 480i no van solos a la papelera (los medidos el 2026-12-26 salieron por pedido, motivo
  `bajo 720p`, `TRASH_SD`, que no vuelve solo; ESPN 2 Chile quedó con a0jl). Feeds medidos desde el
  PC del usuario: ESPN 2 Chile = 200.7.99.59 a0jl (720p60) + 480i de 190.60.46.228 a05x,
  190.108.91.206 a0cm, 158.172.217.18 a02u y 45.170.130.224 a01p; las demás ESPN 2 son Colombia o Norte.
- **Cine y series por feed** (2026-12-25, nombres FTA reales el 2026-12-28): TNT Am?rica Latina/Argentina,
  Space, Warner Channel Atl?ntico Sur/Panregional, HBO Chile/Latinoam?rica,
  Universal Premiere/Universal Premiere +3, Discovery Channel Chile/Latinoam?rica, Love Nature en Espa?ol
  (gu?a Roku), USA Network +1 (la misma programaci?n 60 min despu?s) e History Atl?ntico Sur/Latinoam?rica.
  Warner Channel Atl?ntico Sur (158.172.217.18 a00q) sigue la gu?a de Chile; la se?al de Venezuela
  (a04b y 181.224.200.5 a01g) va ~1 h despu?s y usa EPGShare `sv1`. Ojo: EPGShare corrige horarios durante el d?a,
  comparar con el archivo reci?n bajado. Los 1080i de 190.60.46.228, 190.108.91.206, 190.108.83.69 y
  181.224.200.5 son feed Chile o Sur; 177.234.218.66 es Centroam?rica o Colombia. Cada feed lleva su gu?a y
  respaldos solo de su feed; en `trial`, la gu?a sale por `EPG_TRIAL_GUIDE_IDS`.
- **Respaldo quitado en la app** (2026-12-15, «como elimino un backup que es una señal que no
  corresponde?»): pedido `trash-backup` {rowKey, backupTvgId}; la copia pasa a `papelera` del canal con
  `papelera_motivo: "quitado en la app"`. La medición no la devuelve aunque abra (solo a mano, moviéndola
  a `backups`); sigue contando como respaldo protegido (`tests/test_respaldos_protegidos.py`).

## Mejoras del ranking (2026-12-13, «Sí, aplica las propuestas»)

- **Respaldos repartidos por servidor** (`diversify`): tras ordenar por puntaje, el primer respaldo es el mejor de
  otro servidor que la principal y cada copia siguiente evita el servidor de la anterior. Si se cae un servidor, la
  app no prueba seguidas varias copias del mismo. El ganador para cambiar la principal se elige por puntaje.
- **Tres mediciones al día**: 09:15, 23:30 y 01:30 UTC (20:30 y 22:30 en Chile en verano). La estabilidad usa
  las últimas 21 muestras (`STABILITY_SAMPLES`) con 50 % de peso para las últimas 5
  (`STABILITY_RECENT_SAMPLES`); ver «Estabilidad reciente y una fecha».
- **Confianza**: sin medir vale 65; con menos de 3 muestras se promedia con 2 muestras ficticias de 65.
- **Apertura** (`abre_ms`, lista maestra + primera lectura): −3 / −6 / −10 puntos sobre 3 / 6 / 10 s.
- **1080i** vale 88 puntos de alto (1080p 100, 720p 80). En Deportes y ESPN, ≥ 50 fps suman 10 puntos de alto y
  < 30 fps restan 10; desde 2026-12-28 el 88 % rige para todo entrelazado y el bono de fps es
  solo de progresivo (ver «Progresivo antes que entrelazado»).
- **Audio** (`audio_langs`): si las pistas traen idioma y ninguna es español, −15 puntos.
- **5.1 en cualquier pista** (2026-12-28, «Hazlo»): `tools/probe_bitrate.py` expone
  `audio_channels_all` (canales de cada pista; incluye las que `complete_separate_audio` agrega
  desde la maestra) y `audio_51` (alguna pista con 6+ canales). `scripts/measure_backup_quality.py`
  guarda `audio_51` en la calidad (false si no hay pistas) y `scripts/backup_ranking.py` da el +5
  de 5.1 con `audio_51`, en cualquier idioma y sin importar que sea la 1.ª pista. `audio_channels`
  sigue guardando solo la 1.ª; si un resultado viejo no trae `audio_51`, el ranking cae a
  `audio_channels` ≥ 6. El castigo `lacks_spanish` no cambia. El bono premia que la señal ofrezca
  5.1, no que la app elija esa pista por defecto (puede quedarse con la 1.ª estéreo o con una
  pista en inglés). `tests/test_probe_bitrate.py`, `tests/test_measure_backup_quality.py` y
  `tests/test_backup_ranking.py` lo cubren.
- **Sin audio confirmado (2026-12-28)**: una medición buena con `audio` vacío vale 0 puntos totales,
  aunque tenga AC3, 5.1, 60 fps o estabilidad alta. Las mediciones anteriores sin el campo `audio` no
  se castigan. Como su estabilidad también queda en máx. 40, no alcanza el mínimo de 60 para
  aspirar a principal. `audio` vacío es ausencia de pista; una pista presente que no se oye (muda, o que el
  manifiesto/reproductor no activa) no cuenta como «sin audio».
- **Audio en representación aparte (2026-12-28)**: si la variante de video no trae pista de audio
  (HLS con `EXT-X-MEDIA`, p. ej. Mega), `tools/probe_bitrate.py` lee las pistas de la lista maestra
  antes de dejar `audio` vacío. Sin esa comprobación, un AAC separado se guardaba como «sin audio».
- **HLS que no declara el audio (2026-12-28)**: si el master declara solo video en `CODECS` (caso
  Europa Europa con `iptv.bitred.cl`), la app muestra video sin audio aunque el TS traiga MP2 y el
  probe sí vea la pista; no es «sin audio confirmado». La app sí reproduce MP2 cuando el HLS lo
  declara (ESPN 4) y AAC (CNN en Español), comprobado en `VibeTV`. La variante directa
  `tracks-v1a1/mono.ts.m3u8` evita ese master y deja el MP2 con audio en la app.

## Progresivo antes que entrelazado (2026-12-28)

Pedido del usuario: «a igual bitrate y resolución dé más puntaje a un progresivo, porque si ve 59
fps interlaceado puede pensar que es mejor que 29 progresivo».

- **Alto**: todo entrelazado vale 88 % de los puntos de su alto: 1080i = 88 (entre 720p y 1080p),
  720i = 70,4, 576i = 52,8, 480i = 44, 360i = 30,8. A igual resolución, bitrate, visual y
  estabilidad, un progresivo queda estrictamente arriba; antes, en resoluciones menores a 1080 no
  había castigo y un 720i podía empatar a un 720p.
- **Deportes/ESPN**: el bono de ≥ 50 fps y el castigo de < 30 fps se cuentan en cuadros y el bono
  es solo para progresivo. Un entrelazado que declara 50/59,94/60 suele declarar campos
  (25/29,97/30 cuadros): se divide por 2, así un 1080i a 59,94 no gana por fps a un 1080p a 29,97
  ni un 720i a 59,94 a un 720p a 29,97.
- **Historial y medición**: `tools/probe_bitrate.py` guarda `fps_measured` (cuadros decodificados:
  29,97 en 1080i) y `measure_backup_quality.summary` lo prefiere; si falta, normaliza la tasa
  declarada de un entrelazado a cuadros. El ranking normaliza igual al leer datos viejos y ajusta
  una vez los promedios de calidad anteriores a esta regla (sin reescribir `backups.json`; al
  recalcularlos quedan con `v: 2`). Pruebas: `tests/test_backup_ranking.py`
  (`ProgressivePreferenceTest`) y `tests/test_measure_backup_quality.py`.

## Principal con evidencia (2026-12-30, «que el principal siempre sea el mejor»)

El usuario aprobó «Aplica los cambios propuestos» a una revisión del runner. La regla anterior
(«estable primero», 2026-12-24, más un margen fijo de 10) queda reemplazada por una sola: **la
principal es la de mejor puntaje esperado y solo se cambia si la evidencia alcanza**.

- **Puntaje esperado**: `score()` sigue siendo (estabilidad + calidad) / 2, con los bonos y
  castigos de siempre (AC3, 5.1, apertura, audio sin español, TV, Deportes, ESPN). La calidad que
  ordena tiene más peso a lo reciente (50 % últimos 2 días + 50 % ventana de 4; caída de 15+
  puntos en el último día pesa la mitad del último valor, ver arriba). La estabilidad sigue con
  50 % de las últimas 5 muestras + 50 % de la ventana de 21.
- **Margen de evidencia**: se acabó el `SWAP_MARGIN = 10`. `evidence_margin()` combina la
  incertidumbre de las muestras de las dos señales: error estándar de los días de calidad y de
  las muestras de estabilidad, pisos por ruido del probe, prior de 65 con <3 muestras, dispersión
  de la TV cuando pesa, y una banda amplia si todavía no hay historial (un solo día de calidad o
  sin muestras). El aspirante debe cumplir `score(copia) ≥ score(principal) + margen`; con
  historiales consistentes el margen puede ser ~3 puntos y una diferencia de 5,5 ya pide revisión
  cara a cara; si la segunda lectura confirma, cambia. Con muestras dispares o pocas, el margen
  sube y no alcanza. Así una copia nueva o ruidosa necesita más evidencia, no una fecha fija.
- **Estabilidad mínima, no veto**: una copia con `stability_points < 60` (`REGULAR`,
  `MIN_STABILITY`) no puede aspirar a principal, por nítida que sea. Pero una copia de 60–89 que
  tenga mejor puntaje esperado y supere el margen sí reemplaza a una principal estable (≥ 90):
  «estable primero» ya no manda por encima del puntaje. Una principal inestable no es desalojada
  por una copia de menor puntaje; si la copia gana por evidencia, cambia igual.
- **Medición cara a cara**: si el aspirante gana por ≤ 3 puntos sobre el margen, o queda a ≤ 3
  puntos de alcanzarlo (`RECHECK_BAND`), `recheck_ids()` marca a la principal y a la mejor copia.
  `measure_backup_quality.py` vuelve a medir a ambos con lectura de 90 s en la misma corrida
  («Revisión cara a cara» en el log); la segunda lectura reemplaza a la primera y solo se cambia
  si confirma la evidencia. Si no confirma, la principal se queda y la diferencia queda en el
  informe de auditoría como «cerca». El cambio se aplica en una sola corrida (no hace falta otra
  fecha); `candidata` sigue siendo campo legado.
- **Medir parejo**: la lectura larga de 90 s ya no es solo para la principal y las 2 primeras
  copias. `contenders()` da 90 s a la principal y hasta 5 copias cercanas al líder (≤ 10 puntos de
  su puntaje) y, además, hasta 2 copias nuevas o con <3 muestras de estabilidad cuya calidad esté
  a ≤ 10 puntos de la principal que no entren en esas 5. El resto se criba con 30 s. Las muestras
  desiguales se comparan con su incertidumbre, que es mayor para quien tiene menos historial.
- **Excepciones**: siguen igual el pin manual de la app (`principal_manual`), `"orden_fijo"`, las
  principales sin URL fija (TvVoo/Highfly, token o resolutor), la regla ESPN (que tiene prioridad
  incluso sobre el pin), la falla única (se respeta; con dos seguidas se puede reemplazar por
  quien gane a su última medición buena) y la papelera. El pin manual y `orden_fijo` se informan
  en la auditoría: con ellos no se puede prometer que la principal sea la mejor.
- **Manifiesto y publicación**: `medir` y `publicar` son jobs distintos. El artefacto
  `calidad.json` ahora lleva un manifiesto `tvg-id → URL` de la principal y todas las copias
  medidas. En `apply`, si la URL actual de la principal o de una copia no es la medida para ese
  canal, si una copia se mudó a otro canal con otra URL, o si un `tvg-id` quedó ambiguo entre
  canales, el canal **no se toca ni se ordena** y se informa en `--stale`; `order_all` lo saltea.
  La principal de un canal sin URL directa no recibe la medición de una copia que comparta su
  `tvg-id` (colisiones históricas de `ESPN 2`, Warner y History). Si `medir` y `publicar` no
  coinciden, no se asigna una calidad a otra URL. Si `targeted_update.py` falla, el workflow
  ahora **falla** en vez de imprimir un aviso y seguir.
- **Auditoría**: `audit_principals()` (en `scripts/backup_ranking.py`) y
  `scripts/verify_backup_principals.py` verifican, antes de commitear y de nuevo después de
  empujar a `main`, que ninguna copia elegible supere a la principal por el margen sin haberse
  promovido, que la URL principal publicada y las copias con calidad sean URLs medidas para ese
  canal en la corrida, y que `stream-overrides.json` coincida con la lista. Las excepciones
  anteriores, los canales de medición desactualizada y las diferencias «cerca» se listan, no se
  ocultan. Una violación bloquea la publicación (y el workflow queda en rojo).
  `tests/test_backup_ranking.py`, `tests/test_measure_backup_quality.py` y
  `tests/test_verify_backup_principals.py` lo cubren.

Historia: con el margen de 10, 17 de 85 canales directos tenían alguna copia con más puntaje
que la principal; 11 quedaban frenados solo por ese margen, y «estable primero» podía cambiarla
sin margen. Casos citados el 2026-12-24 y 2026-12-28 (Star con 56 de estabilidad; Discovery Chile
con la principal en 89,9 y la copia en 94,4) ahora se resuelven por puntaje con evidencia; en la
simulación previa a la primera corrida, 7 canales cambiaban y 8 diferencias chicas quedaban cerca.

## Estabilidad mejorada (2026-12-23, «Aplica las 3»)

- **Red de GitHub**: cada corte y error lleva su hora; uno que pasó a la vez (±5 s) en al menos 2
  servidores más, que son ≥ 30 % de los que se leían, no cuenta (`probe_stability.discount_shared`;
  el log de «Medir» dice cuántos descartó). Varias lecturas del mismo servidor cortadas a la vez sí cuentan.
- **Lectura larga**: la principal y hasta 5 copias cercanas al líder se leen 90 s (tope 135 s) y
  van primero; también las copias nuevas o con <3 muestras de estabilidad cuya calidad está cerca
  de la principal. El resto 30 s. Cortes y errores se cuentan por cada 30 s, así el puntaje se
  compara.
- **Estabilidad en la casa**: la app que informa `visto` (segundos vistos por URL y día) permite
  cortes por hora: puntaje TV = 100 − 10 por corte por hora. Desde 5 min vistos en 7 días pesa en la
  estabilidad en proporción (1 h = manda sola; `tv_stability`). Días sin `visto` no cuentan.

## Informe de la TV (2026-12-13, «Haz solo la primera» y «Haz que la info vaya encriptada»)

- VibeM3U 0.7.04+ (`SignalReports`): por día y por URL directa pública (sin token, no local), cuántas veces abrió
  y falló cada versión en la TV, ms promedio hasta la imagen y cortes. Una vez al día, si la TV está vinculada a
  GitHub, sube los días cerrados a `data/tv-reports/` **cifrados** (`TvReportCrypto`: AES-256-GCM con la llave
  envuelta en RSA-OAEP SHA-256 con `data/tv-reports-public.pem`; nombre al azar, sin fecha).
- `tv-reports.yml` → `scripts/apply_tv_reports.py` (con el secreto `TV_REPORTS_PRIVATE_KEY`): descifra, suma por URL
  al resumen cifrado `data/tv-stats.enc.json` (últimas 7 fechas, solo URL de `backups.json`) y borra los informes.
  Nada queda en claro: `backups.json` no lleva datos de la TV.
- Ranking: la medición diaria descifra el resumen y lo pone al vuelo (`load_tv_into`, `strip_tv` antes de escribir).
  Lo que abrió en la TV no va a la papelera ni al final aunque GitHub no lo abra; lo que en la TV solo falló (≥ 2,
  ninguna apertura) pierde 25 puntos; el tiempo hasta la imagen de la TV reemplaza al de GitHub.
- Rotar la llave: nuevo par RSA 3072, la pública en `data/tv-reports-public.pem` y `TvReportCrypto.PUBLIC_KEY` (app),
  la privada en el secreto; el resumen viejo se borra.

## HEVC/H.265 y penalización del blur (2027-01-01)

- **HEVC/H.265:** `tools/probe_bitrate.py` ya devuelve `video_codec`; `scripts/measure_backup_quality.py`
  lo guarda en cada medición (`video_codec`). `scripts/backup_ranking.py` multiplica por
  `HEVC_QUALITY_MULTIPLIER` = 1,05 el puntaje de calidad (tope 100) cuando el códec es
  `hevc`/`h265`/`h.265`, incluidas las fechas guardadas en `calidad.dias`; el promedio mostrado
  (`calidad.puntaje`) no cambia y las mediciones sin `video_codec` no reciben el multiplicador.
- **Blur:** `tools/probe_visual_quality.py` sube `BLUR_STEP` de 8 a 12 y
  `MOTION_BLUR_MAX_PENALTY` de 15 a 25 puntos. Aplica a las mediciones nuevas: la próxima corrida
  de `backup-quality` vuelve a medir las señales. Pruebas: `tests/test_visual_quality.py`,
  `tests/test_backup_ranking.py` y `tests/test_measure_backup_quality.py`.
