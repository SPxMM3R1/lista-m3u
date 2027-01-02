# Decisiones vigentes por canal

> Movidas desde `AGENTS.md` el 2026-10-31 sin cambiar el texto (pedido del usuario: dejar `AGENTS.md` corto). **Siguen vigentes**: antes de tocar un canal, busca aquí su nombre o tvg-id. Cada bloque conserva la sección de `AGENTS.md` de la que salió.

## Qué es este repositorio

- **Limpieza de etiquetas visibles (2026-10-15)**: `displayName`/`presentation-overrides.json` quitan del título mostrado los marcadores de origen/posición Nauta, IP, IXP, EZ-TRA, ENVIO, SRT, MPTS 2, clone, señal 2 y números entre paréntesis. Son 436 nombres (158 filas activas y 278 eliminadas); los nombres originales se conservan salvo la petición explícita de quitar `(145)` del ESPN `PublicDirect.dcd8868ec2ff980d13c48e61`. Los IDs, localizadores, resolutores y URLs siguen intactos. Después de cualquier limpieza, correr `python targeted_update.py --mode presentation` para que las M3U generadas queden sincronizadas.
- **Candidatos restaurados por identidad (2026-10-15)**: seleccionar o validar `RESTORED_EXTERNAL_CHANNELS` por `tvg-id`, no por nombre visible. Una limpieza editorial puede hacer coincidir una fila directa (por ejemplo, ESPN 3) con el nombre de una fila TvVoo; eso no debe cambiar la pertenencia a la lista externa. Mantener `test_restored_research_candidates_stay_in_external_catalogue` basado en `RESTORED_EXTERNAL_CHANNEL_IDS`.

## Excepción editorial puntual

- *(Reemplazada el 2026-11-21: History usa la parrilla de Chile sin desfase; ver «Movidas desde ESTADO.md».)* **History Channel #092: corrección provisional de EPG (2026-11-15)**: `PublicDirect.8da65ba545fa9fd2512f9901` (Lista 1, señal Alcatel) usa `pa1 / Canal.History.(Panamá).pa` con respaldo Claro Colombia. A las 15:48 (Chile) el usuario veía «Gigantes de la industria: Mega marcas» y la EPG aún mostraba «Derrochadores Ancestrales» hasta las 15:55. Se aplica `shift_minutes: -10` solo a la fuente principal: Gigantes pasa a las 15:45. Es **provisional** porque no se comprobó la hora de comienzo con fotogramas; verificar la próxima transición y ajustar o retirar el desplazamiento si no es estable. No cambiar señal, nombre, logo, número, EPG de History 2 ni otras fuentes.

- **Logo blanco de Studio Universal (2026-10-20)**: las tres filas activas `PublicDirect.8b604de41196cd4fe991d551` (#66, Lista 1), `Nauta.b9df5eea317035bd5bda31cf@Nauta` (#1019, Lista 2) y `PublicDirect.52f6bff32710f7c83abeda34` (#1026, Lista 2) usan la variante local `logos/catalogue/studiouniversallatinamerica-white.png`. Es un recolor exacto del arte oscuro, conservando dimensiones y alfa; la variante oscura original se conserva para el resto del inventario y candidatos no seleccionados. Mantener la comprobación en `tests/test_studio_universal_white_logo.py` y la expectativa Alcatel en `tests/test_alcatel_lista1.py`.
- **Categoría «Series» (2026-10-21)**: a pedido («Series y ficcion, dejalo solo como Series»), las 4 filas con `group` «Series y ficción» (AXN, Sony Channel, Universal TV, USA Network) pasan a «Series» (layout e `info_lines`).
- **Categoría «Música» y RWND primero (2026-10-21)**: a pedido del usuario («La categoría música y conciertos, déjalo como solo música. El canal 54, déjalo como el primero de la categoría música»), las 14 filas con `group` «Música y conciertos» pasan a «Música» (layout e `info_lines`), y RWND (`RewindTV.cl@SD`) pasa del #54 al #41, primero de Música; XITE…Stingray Classica bajan un número (Telehit #49, Telehit Música #50).
- **Logo de Telehit Música (2026-10-21)**: a pedido del usuario («Para el 49 usa el 1»), la fila `TelehitMusica.mx@SD` (#50 desde el 21-10; antes #49) usa `logos/telehit-musica-mx.png`, el logo blanco «TELEHIT MÚSICA» que se usaba hasta el 20-10 (copia local del de tv-logo). El negro `logos/catalogue/telehitmusica-mx.png` casi no se ve sobre la TV y queda para las filas retiradas; `telehit-mx.png` sigue para Telehit general (#49).
- **ESPN directo con guía chilena (2026-10-15)**: `ESPN.co@Direct181` se presenta como «ESPN» en Lista 1, puesto #33, inmediatamente después de TNT Sports 4 #32. Su identidad y URL no cambian. La guía explícita es `cl / Canal.ESPN.(Chile).cl`, no `co1 / ESPN.co`. Mantener las regresiones en `tests/test_channel_quality_backups.py` y `tests/test_tvn_epg.py`; al mover una fila, actualizar el layout y las órdenes generadas preservando los demás números existentes si el nuevo número estaba libre.
- **ESPN 2 directo después de ESPN (2026-10-15)**: `PublicDirect.d6cca6d4aa23a69d50439c22` (antes #464, «ESPN 2 HD») se presenta como «ESPN 2» en el #34, inmediatamente después de `ESPN.co@Direct181` #33. El #34 estaba libre: preservar la identidad, URL, logo y EPG originales y no renumerar los demás canales. Mantener la regresión en `tests/test_channel_quality_backups.py`.
- **Logos de familia exactos (2026-10-19)**: ESPN (`espn.svg`, `espn-{2,3,4,5,7}.png`), TNT Sports (`tnt-sports-{1,2,3,4}.png`) y Eurosport (`eurosport-{1,2}.png`) comparten lienzo y marca en la misma posición; solo cambia el número (ESPN deja el hueco). La app recorta los bordes transparentes de los PNG (`ALPHA_TRIM_THRESHOLD = 2`): cada PNG de familia lleva un píxel alfa 4 en las cuatro esquinas para que el recorte no lo reencuadre. Un logo nuevo de estas familias debe seguir la misma plantilla y las mismas marcas.
- **Coletilla de ESPN 3–7 revertida (2026-12-01, pregunta del usuario «¿no debería ser sur quizá?»)**: «ESPN 5 Paraguay», «ESPN 4 Sur», «ESPN 3 Chile», «ESPN 6/7 Colombia» eran suposiciones de la guía (Claro Paraguay, EPG de Chile), no feeds confirmados por fotograma. Vuelven a «ESPN 3», «ESPN 4», «ESPN 5», «ESPN 6», «ESPN 7» (el nombre que ya tenían, sin «Sur», como pidió el usuario el 2026-10-19). Confirmados y sin cambio: ESPN Chile (#21), ESPN 2 Chile (#22), ESPN Premium Chile (#28) y ESPN Premium Argentina (#29). Un «Sur» para ESPN 5 solo si alguien confirma el feed con un fotograma.
- **Nombres visibles ESPN 3/4/5 (2026-10-19)**: el usuario pidió quitar «Sur» y «HD»: #37 «ESPN 3», #38 «ESPN 4», #39 «ESPN 5». No volver a los nombres anteriores.
- **ESPN 4 después de ESPN 3 Sur (2026-10-15)**: `ESPN4.co@Direct181` pasa de #166 a #37, después de `WinSports.co@Direct181` («ESPN 3 Sur» #36). El #37 estaba libre; conservar los demás números, dejar libre el #166 y mantener identidad, nombre, URL, logo y EPG. Actualizar también `order`, las órdenes de presentación y las M3U generadas. Mantener `Espn4PlacementTest` en `tests/test_channel_quality_backups.py`.
- **Grupo ESPN 7 en Lista 1 con 8 respaldos (2026-10-19)**: a pedido del usuario, el bloque `PublicDirect` «ESPN 7» de Lista 2 pasó completo a Lista 1: principal `PublicDirect.ac1fca2303c88b6a69359958` (#64, definitivo, logo `logos/espn-7.png`; guía UY1 `[ESPN7SS].ESPN.7.uy` con relleno UY1 `ESPN.7.HD.uy` desde 2026-10-19 — CO1 `ESPN.7.HD.co` daba «ESPN 7 Sur» genérico y bloques de 8 h que no coincidían con la señal) con `backupm3u` hacia 8 filas (`415f7d17…`, `41918e20…`, `6719ac9d…`, `846158e9…`, `8e879e47…`, `9fda7750…`, `e8b9807d…`, `f7fc1cb9…`) que quedan en Lista 1 con `trial:true` (la app las oculta y las prueba en orden; no entran al mantenimiento ni a la compuerta EPG). Límite del mecanismo: **8 respaldos**. Tres filas del bloque ya estaban en papelera desde la app (`60556c84…`, `e909c324…`, `f0130027…`) y no se reactivan. Registro `contracts/espn7-lista1-20261019.json`.
- **ESPN 6 en Lista 1 (2026-10-19)**: `ESPN7.co@Direct181` (feed `play/ch21` del server Total Conexión `181.78.12.119:16123`; emite el bug «ESPN 6», verificado por fotogramas contra el Premier Padel Milán P1 que anuncia co1 `ESPN.6.HD.co`) pasa a Lista 1 como «ESPN 6» en el **#40**, entre ESPN 5 (#39) y ESPN 7 (#41): definitivo, logo `logos/espn-6.png` (familia exacta, solo cambia el número) y guía co1 `ESPN.6.HD.co`. Conservar su `tvg-id`. No confundir con `PublicDirect.b570149d…` («ESPN EXTRA» #657, que emite con bug «ESPN 4»). Registro `contracts/espn6-lista1-20261019.json`.
- **Marcador numérico `(145)` (2026-10-15)**: el usuario aclaró que debía eliminarse también del campo `name`, no solo del nombre visible. Se quitó del nombre de origen de `PublicDirect.dcd8868ec2ff980d13c48e61` (ESPN #487) en layout e inventario canónico y de `presentation-overrides.info_lines`; `tvg-id`, URL e IP se preservan. No extrapolar a nombres exactos de proveedor Nauta/Highfly/TvVoo ni a otros metadatos técnicos sin instrucción.

## Límites

- **Respaldo EPG español (2026-10-20; `es2` retirado el 2026-12-28)**: EPGShare ES1 puede quedar sin futuro para señales españolas; `AlJazeera.qa` usa `de`/`Al.Jazeera.de`. `es2` (`oscarbc96.github.io/epg-spain`) murió el 2026-11-06 y se quitó de `EPG_SOURCES`, `EPGSHARE_BACKUP_CHANNELS` y `epg-l2-map.json`. Regresión `tests/test_epg_es_backups.py`.

## Cómo trabajar

- **Respaldos directos de Canal 13 (2026-10-20)**: el usuario autorizó
  `0107` Canal 13 → `PublicDirect.11c6a7fffcaf7ba1d61e1186`,
  `PublicDirect.12d30345143460844b8f968c`, `PublicDirect.2be182422f69d962afae4053`,
  `PublicDirect.711575de282125c84171bbee`, `PublicDirect.79f8514f8e1ffebfaf54d33c` y
  `PublicDirect.8baa0cba55b71f39a6480ef5`. Los seis Canal 13 mostraron en fotograma la
  misma transmisión que el principal; siguen activos/en prueba y vinculados al principal en Lista 1.
  Se movieron desde Lista 2 para que estén disponibles al seleccionar respaldos en VibeM3U,
  incluso cuando el usuario no carga Lista 2. Mantener la señal oficial como principal y no
  mostrar los seis IDs como canales independientes. No recrear antiguos respaldos Canal 13 que
  fueron eliminados. El vínculo Telehit Música del contrato histórico
  `contracts/canal13-telehit-backups-20261020.json` fue sustituido por la instrucción posterior
  del 2026-10-20: la fuente comprobada del antiguo #099 ahora es la única fuente del ID estable
  `TelehitMusica.mx@SD`; #099 queda `deleted`, fuera de Lista 2 y sin `backupm3u`. Estado vigente:
  `contracts/telehit-musica-only-source-20261020.json`. Publicado: editorial `c694e103`,
  dirigido `39512268589`, runner `39512268649` → `0e4b4826`, EPG `39513260968` → `4ee02186`;
  Raw en `4ee02186` confirma Lista 1=117, Lista 2=1.175, orden #49/#50, #099 excluido,
  origen transferido, logo HTTP 200 e ID de EPG presente. Suites: 406 Python (19 skips), 58 JS.
  Prueba Canal 13: `tests/test_channel_quality_backups.py`.

- **Canales Alcatel trasladados a Lista 1 (2026-10-20)**: se movieron los IDs
  `PublicDirect.a247897d9a490d19fa633661` (AXN), `PublicDirect.39057ce89326a34e33998e2e`
  (History Channel 2), `PublicDirect.8da65ba545fa9fd2512f9901` (History Channel),
  `PublicDirect.9c28a0d10a09856e98930cdc` (Sony Channel),
  `PublicDirect.376c74e4d0452f743fd2c811` (Sony Movies),
  `PublicDirect.8b604de41196cd4fe991d551` (Studio Universal),
  `PublicDirect.12addda8ba8591c579cdebfa` (Telehit),
  `PublicDirect.bf407e29eec656d628dfa2d7` (Universal TV) y
  `PublicDirect.1701b6c4abbcc431fb481536` (USA Network) desde Lista 2. Tras el cambio posterior,
  Telehit ocupa #49 y `TelehitMusica.mx@SD` #50; los otros ocho al final del bloque
  visible de Lista 1. Las siete filas salvo AXN y Sony Movies tienen guía exacta por EPGShare
  y salen de prueba; AXN/Sony Movies conservan `trial:true` y sin EPG porque sus fotogramas
  identifican el canal, pero no verifican una parrilla exacta. No asignarles guía solo por logo,
  marca o similitud. El `PublicDirect.a8ae71c151a6f81599bff876` (#099, Telehit Música) ya no está
  activo ni en Lista 2: conserva su identidad en el inventario como `deleted`, mientras su fuente
  comprobada se asigna al ID estable Telehit Música #50. Se conservan el logo histórico
  `logos/catalogue/telehitmusica-mx.png` y la EPG; no queda relación `backupm3u`. Estado vigente:
  `contracts/telehit-musica-only-source-20261020.json`. Fuentes exactas,
  logos, prueba y cobertura están en `contracts/alcatel-lista1-20261020.json` y
  `tests/test_alcatel_lista1.py`. Logo USA Network: SVG local de Wikimedia Commons; respetar
  su atribución en el contrato. No inferir una orden para el #087: la mención quedó mezclada
  con audio de la TV y no identificó inequívocamente el canal. Publicado en `main` como
  `10b0f615`; luego el runner `39504518968` publicó `b1d69f8d` y EPG `39505567288` publicó
  `ebf8e006`. En esa publicación inicial GitHub Raw confirmó 117 filas en Lista 1, 1.176 en Lista 2,
  los nueve IDs en la primera y el #099 aún en la externa; ese estado fue supersedido por el cambio
  `c694e103` y sus publicaciones posteriores, descritos arriba. Las siete guías nuevas tienen cobertura continua de
  más de 12 h. `Publicar cambios dirigidos` (`39505004472`) marcó error porque su modo parcial
  no admite cambios de membresía EPG; el workflow EPG completo sí terminó y publicó. El run
  de canales iniciado por el push se canceló antes de jobs por coincidir con la ventana
  programada; esta última completó correctamente, así que no despachar otro runner sin una
  necesidad nueva.

- **Lifetime fuera de Lista 2 (2026-10-20)**: el pedido retiró las 6 filas activas y movió también 1 fila ya oculta a la papelera reversible; 6 Lifetime ya estaban en papelera. Las 13 identidades quedan en `state=deleted` y `presentation-overrides.json` → `excluded_m3u`; no purgar del inventario canónico ni reactivarlas sin pedido. IDs movidos ahora: `PublicDirect.56754519b208272f813efa8b`, `PublicDirect.168172718097d5c2e389e80b`, `PublicDirect.36a879c02cd2241bb94ff8dc`, `PublicDirect.70c503824b2b6892277eb898`, `PublicDirect.786426cb935b350b1b1e0fd3`, `PublicDirect.41e25f3499c794eeaef6a163`, `PublicDirect.2825c7ecdabfa5cbd36dc05a`. Aplicar con `setRowState` → `normalizeLists` → `buildPresentationOverrides` → `python targeted_update.py --mode presentation`, sellando `approval=chat`. Lista 2 bajó de 1.197 a 1.191; Lista 1, EPG y resolutores no cambian.
- **Alias de Lifetime en Lista 2 (2026-10-20)**: la revisión posterior detectó la fila activa `PublicDirect.c34a1a8f5d57352e3d6b4bf1` (#856), cuyo nombre de origen es `LIFE TIME-IXP [IP ...]` y nombre visible `LIFE TIME`. También va a la papelera reversible (`state=deleted`), conservando el inventario canónico. Al pedir retirar todos los Lifetime, incluir grafías con y sin espacio. Tras `targeted_update.py --mode presentation`, Lista 2 queda en 1.190 entradas; Lista 1, EPG y resolutores no cambian.
- **Guía de canales de la misma marca (2026-10-24)**: Telehit y Telehit Música comparten marca pero no parrilla; antes de dar una guía, comprobar que el programa de ahora no sea igual al del canal vecino (Telehit y Telehit Música tenían «Rainbowlist» a la misma hora). TV World usa `en_CL` de redbull.tv (no la API global).
- **Logos sin ™ ni ® (2026-10-26)**: a pedido del usuario («a todos los logos, sácales TM o R»), ningún logo publicado lleva marca ™/®. Al sumar un logo nuevo, quitar la marca antes de publicarlo (borrar solo esa pieza; si toca el dibujo, revisar los píxeles a mano). Si el logo figura en `contracts/trial-officialization-20261013.json`, actualizar `sha256`/`bytes` y anotar `edited`.
- **Star Channel de Lista 2 pasa a mx1 (2026-10-26)**: la familia Claro Argentina 762301 dejó de ser la guía de Star Channel porque su feed mostró «O'Dessa» y «Los Simpson» dentro de un bloque «no molestar» en el 681 (fragmento `PublicDirect.389f219…`). Las 25 filas Star (incluido Nauta y Star Colombia) usan `mx1 / Canal.Star.Channel.(México).mx` con confianza `mx1-familia`, sin respaldo Claro. Excepción a la regla de una familia por clave Claro: la comprobación visual de la fuente nueva se hace con capturas del canal antes de volver a mapear.
- **Eurosport España tras TNT Sports (2026-10-17)**: los TvVoo `Eurosport 1`/`Eurosport 2 España` viven en Lista 1 como filas de proveedor en los números 33/34 (tras TNT Sports 4); cualquier inserción de números corre +2 a los activos ≥33 (ESPN y siguientes). El orden editorial usa resecuencia global con el bloque insertado tras TNT Sports 4. Registro: `contracts/eurosport-placement-20261017.json`; regresiones de posición en `tests/test_channel_quality_backups.py`.
- **TvVoo fuera de Lista 2 (2026-10-20)**: a pedido del usuario («2»), las 23 entradas TvVoo del complemento que no tenían fila en el editor (Sky Sport/Eurosport de Alemania, Italia, UK) pasan a `EXTERNAL_TVVOO_COMPLEMENT_BLOCK_IDS` (40 ids). Antes quedaban al final de `m3u-externa.m3u`. Test `test_tvvoo_european_complement_block_stays_out_of_list_two` ajustado a 40.
- **RWND a la hora en punto (2026-10-11)**: mantener su única entrada de guía como `Live`, sin
  programa real ni metadatos. `replace_rewind_live_schedule` reconstruye bloques contiguos
  desde la hora actual hasta el buffer redondeado hacia arriba, en tramos de máximo seis horas;
  `validate_main_playlist_epg` rechaza límites con minutos o segundos. Regresiones en
  `tests/test_rwnd_continuity.py` y `tests/test_tvn_epg.py`.

- **TVN (#001) y Canal 13 (#004), solo señal oficial (2026-10-13)**: las filas `0104` y `0107` no deben tener `preferredM3u`, `backupm3u` ni `backupTvVoo`; TVN conserva su fila con `x-resolver="tvn"` y Canal 13 su señal DPS oficial. Las referencias anteriores de respaldo (`TVN.cl@Direct38b`, `TVN.cl@Direct45`, `Canal13.cl@Direct187`, `T13EnVivo.cl@DPS`) se eliminaron permanentemente del layout, del inventario y de las dos M3U de Lista 1; sus IDs están tombstoneados en ambos manifiestos y en `PERMANENTLY_REMOVED_CHANNEL_IDS` para que el runner no las regenere. No restaurarlas sin una solicitud explícita. Cambio publicado en `d090808`; runner de canales `38486142891` y EPG `38486253013` terminaron `success`; GitHub Raw confirmó cero referencias retiradas en las tres M3U y conserva una sola entrada para cada señal oficial.

## Publicación automática

- **France 24 inglés después del español (2026-10-06)**: mover fila existente `France24.fr@English`, activa/en prueba, del 62 al 19 mediante `assignChannelPosition`; Español conserva 18, Al Jazeera pasa a 20, BBC a 21. Todos los demás activos con número anterior >=19 suben uno, incluyendo proveedores y respaldo T13 (217 histórico → 218 actual). Se conserva estado en prueba (sin EPG/mantenimiento), membresía, identidad, logo y URL; no oficializar sin orden. Layout/presentación/Lista 1/alias/inventario sincronizados; selección Highfly/TvVoo idéntica. Registro independiente `contracts/channel-position-change-20261006-france24.json`; históricos de bajas/altas intactos, tests de números aplican la inserción posterior. 312 Python/41 JS, bundle temporal, contrato y proyección real de app 0.5.73 (`94dd35b`): 77 visibles, sin descartes de proveedor, T13 respaldado. Solo Lista M3U; sin APK ni commit hermano nuevo. Publicar y verificar catálogos remotos/runner.
- **Rwnd, fuente nueva del reproductor oficial (2026-11-13)**: el enlace del CDN `https://tls-cl.cdnz.cl/rewindtv/live/playlist.m3u8` devuelve **404** de nginx (cuerpo vacío, GET y HEAD, cualquier User-Agent) desde después del 2026-11-06 23:35 UTC, el último chequeo sano del runner. Se reemplaza por `https://www.rewindmusic.cl/stream/hls/playlist.m3u8`, el manifiesto que usa el reproductor de la portada del sitio: master 1920×1080 h264 + AAC, variante `chunklist_w<N>.m3u8` y segmentos `media_w<N>_<seq>.ts`. No pide cookies ni `Referer` y responde 200 con UA de VLC, Chrome, VibeM3U y ExoPlayer, desde Chile y desde GitHub Actions (master, variante y segmento con sincronía TS `0x47`). Comprobado con ffmpeg: 332 cuadros en 12 s y fotograma con el logo RWND. El `error code: 1010` es el bloqueo de *browser integrity* de Cloudflare por User-Agent, no un login; el 502 no se reprodujo. `/distribucion` es un formulario B2B (SRT/HLS/RTMP «a medida») y `/tv` vincula un televisor a una cuenta de la plataforma interactiva: no hay acceso documentado para terceros ni tokens, así que **no se escribe resolutor**. Se conservan identidad, número #43, grupo Música, logo y la regla de guía (solo continuidad `Live`). Si Rewind retira este endpoint, el reemplazo se pide por `/distribucion`. Registro `contracts/rwnd-fuente-20261113.json`.
- **Rwnd, solo continuidad (2026-10-06)**: `RewindTV.cl@SD` no usa ninguna fuente EPG ni fallback publicado; retirado el mapa incorrecto `us2 / Rewind.TV.us2`. Únicamente bloques `Live`, sin `<desc>`, subtítulos, categorías ni otros metadatos de programa. La normalización limpia también la guía reutilizada; donantes de sinopsis y bloqueos manuales excluyen esta identidad. Cinco regresiones en `tests/test_rwnd_continuity.py`, 309 Python/41 JS. Solo runner/tests/docs; preservar canal/logo/número/resolutor y app 0.5.73 `94dd35b`, sin APK ni commit hermano nuevo. Publicar código, regenerar EPG y verificar XML remoto + lector real de app antes de cerrar.
- **EPG ESPN 2 Sur (2026-10-06)**: canal 32 de TvVoo, alias ES/AR de la misma identidad. Fuente exacta `uy1 / [ESP2LS].ESPN.2.uy`: a las 17:45–18:45 Chile describe la final masculina de Rotterdam (Tapia/Coello–Stupaczuk/Sanz en foto del usuario a las 18:20; torneo y primer set 6–3 corroborados por FIP). CL anuncia fútbol y `ESPN.2.HD.uy` tenis: el sufijo HD no identifica el feed. Comparados 51 registros ESPN de seis guías regionales, 14 entradas ESPN 2 (3 sin programa en esa franja); BO representada en AR1, sin guía propia PY. No inferir país exclusivo ni desplazamiento horario. Retirado respaldo Bolivia no confirmado, se conserva fallback publicado. `tests/test_espn2_epg.py` cubre ambos IDs heredados, guía fresca/desc/horas y alias estable de la app; 304 Python/41 JS. Solo runner/test/docs, sin stream/layout/logos/app ni APK; contraparte existente VibeM3U `94dd35b` / 0.5.73. Regenerar EPG y comprobar XML remoto/lector real antes de declarar publicado. La primera comparación del chat omitió la descripción de ESPN Compact; la coincidencia ya estaba en el XML, no apareció por actualización de fuente.
- **EPG ESPN 5 corregida (2026-10-06 UTC)**: canal 35 `WinPlusFutbol.co@Direct181` usa `uy1 / ESPN.5.HD.uy`, no `[ESPN5SD].ESPN.5.uy` (esa entrada trae títulos portugueses/programación brasileña). Dos programas observados por usuario y guías UY1/CO1 coinciden: Francia–Bélgica 21–23 y Rumanía–Suecia 23–01 Chile; fotograma real muestra ESPN 5/previa de Rumanía en español. No inferir país exclusivo ni mover horarios por el nombre SD/HD. Dos regresiones protegen mapeo y reemplazo de EPG vieja equivocada por fuente fresca sin cambiar ID/horas; 301 Python/41 JS. Solo runner/test/docs, sin stream/logo/número/layout/selección/Lista 2/app ni APK nuevo; contraparte VibeM3U existente `94dd35b` / 0.5.73. Publicar main, disparar EPG `fuentes=epgshare` y verificar XML remoto real antes de afirmar corregido en app.

## Reglas funcionales vigentes

- **Categorías y orden de Lista 1 (2026-10-20)**: los 68 visibles usan las 12 categorías de `PROPUESTA_CATEGORIAS_LISTA1_20261020.md` y el orden 1–68; 44 cambios de `group` y 59 de número. Los 52 respaldos de Lista 1 no cambian de identidad, grupo, orden relativo ni vínculos. La app arma los filtros con `channel.getGroup()` (sin APK); la M3U se alinea con 68 `info_lines`. Registro `contracts/lista1-categorias-orden-20261020.json`. Las categorías se llaman `Nacionales` e `Internacional` (sin la palabra «generalista»). No reordenar/recategorizar sin una propuesta nueva.

- **Complemento TvVoo sin las 17 filas con falla repetida (2026-10-19)**: a pedido del usuario («Haz que no se vean, pero solo esas. que no se agregen es la solucion, mas que excluiras») el runner no agrega a Lista 2 las 17 filas TvVoo del complemento que fallaron en el doble sondeo (`contracts/lista2-ocultos-sondeo-20261019.json` las dejó como no aplicables por no tener fila en el layout). La regla es la constante cerrada `EXTERNAL_TVVOO_COMPLEMENT_BLOCK_IDS` en `update_m3u.external_publication_channel_ids`; **no** se usa `presentation.excluded_m3u` ni `layout.excludedM3u`, y las identidades siguen en `channel-catalog.m3u` para reintentos. Las otras 24 filas del bloque siguen publicadas. Regresión: `tests/test_playlist_order.py::test_tvvoo_european_complement_block_stays_out_of_list_two`; registro `contracts/tvvoo-complement-17-20261019.json`. No ampliar el bloque a las 41 sin pedido explícito.

- **Respaldos ESPN 60 fps (2026-10-19; corregido)**: a pedido del usuario se revisaron los ESPN activos de Lista 2 con ffprobe y capturas (`outputs/espn-l2-backups-20261019/`, local): solo se aceptaron **59.94/60 fps** y coincidencia por rótulo OSD (ESPN/ESPN2/ESPN3/ESPN5/ESPN6). Se excluyeron **todos los 1080p**; quedan **38 filas 720p60** en Lista 1 en prueba, enlazadas con `backupm3u` en #35 ESPN (11), #36 ESPN 2 (9), #37 ESPN 3 (7), #39 ESPN 5 (4) y #40 ESPN 6 (7). Tope repo-side: **16**. La verificación final fue con **framemd5** sobre 6 s decodificados: se descartaron 29.97, 404 y 25.23 reales. **ESPN 7**: se revisaron sus 8 respaldos actuales (1280x720 @ 59.94, OSD ESPN7) y se conservan; no hay filas ESPN 7 activas en Lista 2. ESPN 4 #38 no tuvo candidatos 60 fps. No usar `ESPN2.co@Direct181` como respaldo de #36: sigue independiente por la decisión del 2026-10-16. **VibeM3U 0.6.23+ (`MAX_DIRECT_BACKUPS = 16`) ya usa los 16**; APK v0.6.23 publicado. Registro `contracts/espn-l2-backups-20261019.json`; la prueba `test_espn_2_feeds_are_independent_at_36_and_in_list_2` admite respaldos pero exige esa independencia.

- **Bloque ESPN y MTV Live (2026-10-12, publicado y verificado)**: registro de IDs, números, EPG/logo y relaciones en `contracts/channel-position-change-20261012-espn-mtv.json`. ESPN 1 Argentina (`Nauta.4dec2794ee77cb450b79aa5b@Nauta`) ocupa #33 definitiva y tiene los respaldos Nauta Sur/Chile; ESPN 1 México (`Nauta.267720adcfe18e0c87fca46c@Nauta`) ocupa #34 definitiva; ESPN 7 queda en #39, definitiva. La entrada trasladada desde la antigua posición #150 es Fox Sports 2 HD (`Nauta.7b8890eac450f9cc89b06b84@Nauta`), queda en #40, en prueba y sin EPG; ESPN HD es otra identidad (`Nauta.7437112a4b992980a550d16a@Nauta`) y permanece en #151, en prueba. MTV Live (`Nauta.d6c4cf31e1a88709b605ac8f@Nauta`) queda definitiva en #52, justo antes de MTV Biggest Pop, con logo y EPG US2 `MTVLIVE.us2`. El APK 0.5.93+ oculta las filas Nauta vinculadas y resuelve sus referencias. Editor `77a025b`; corrección de allowlist Python `5841348`; runner `38281677079` success con salida `eb29cc8`; EPG `38281825821` success con XML `f44b295`. Raw EPG SHA-256 `7be7b3234896a7148f99b87c2841df512c54a1d92fc82bfbc11b7eb986af6f34`; 5.062 programas/72 IDs, ESPN 1 Argentina 66, ESPN 1 México 62, ESPN 7 40 y MTV Live 70, ninguno pendiente. Lista 1 98 IDs; Lista 2 0 IDs; cero IDs EPG en Lista 2. RWND mantiene cuatro bloques `Live` sin descripción/subtítulo/categoría, a horas cerradas y de hasta seis horas. La prueba no demuestra reproducción en la TV.
- **France 24 English: ocultar el marcador de idioma de la guía (2026-10-12)**: para la identidad exacta `France24.fr@English`, `normalize_main_epg_schedule` quita `(EN)` sin distinguir mayúsculas/minúsculas de los campos XMLTV visibles `title`, `sub-title`, `desc` y `category`, incluso al conservar/renovar una guía ya publicada. No aplica a France 24 Español ni a otras señales. Regresión en `tests/test_france24_english_epg_marker.py`. Publicado en `5a80c19`; EPG completa `38293029014` success, salida `d6d5a20`. El Raw verificado tiene 291 programas France 24 English y cero marcadores (SHA-256 `be53165bcb250cf3186a238e3a58bd7eb3cf34e3265bffe3240a9dece87af558`).
- **Adultos en Lista 1 después de Música (2026-10-24)**: los canales de adultos (grupo «Adultos»: Playboy, Brazzers y Venus; sin Adult Swim) van en Lista 1 justo después de Música (hoy 55–76). La app los oculta sin clave y corre la numeración para que no quede hueco. Un Venus nuevo también va al grupo «Adultos» y a `adultos.json`.
- **Adultos en Lista 2 retirados (2026-10-26, pedido del usuario)**: Brazzers TV pasó a Lista 1 (grupo «Adultos», 63) y el resto de «Adultos» de Lista 2 fue a la papelera. La regla de abajo ya no aplica a Lista 2; no volver a cerrar Lista 2 con adultos sin pedido nuevo.
- **Adultos de mejor calidad al final de Lista 2 (2026-10-25)**: por pedido explícito, las copias de adultos de mayor resolución que no son la señal principal van al **final de Lista 2**, con `group: "Adultos"` y `trial: true`. Hoy son Brazzers TV #905 (1080p50), Venus Tv #906 (1080p25), VENUS RADIO TV #907 (1080p25) y ADULTOS 1–10 #908–917 (720p25). Esta excepción manda sobre el orden por bitrate de Lista 2 y sobre «adultos tras Música» para esas copias: la prueba de orden de Lista 2 deja el grupo «Adultos» fuera del chequeo de bitrate y exige que cierre Lista 2. Comparar señales de adultos **solo por huella de fotograma** (framemd5 o aHash 8x8 en gris), nunca mirando el contenido: Venus Tv 1080p y VENUS RADIO TV son señales distintas de la Venus #56 de Lista 1. Todo canal del grupo «Adultos» debe estar en `adultos.json` (`tests/test_adultos_json.py`); si no, se vería sin clave.
- **History 2 (066) en Claro Argentina (2026-10-24)**: Colombia dejó de traer programas de HISTORY 2 en la ventana cercana; usar `claro:argentina:762263` (misma parrilla que Paraguay). Verificar con fotograma antes de cambiar una guía de Claro.
- **Títulos Red Bull sin «EN VIVO» (2026-10-24)**: la marca «en vivo» (prefijo, con o sin dos puntos, o en medio) se quita en `normalize_red_bull_schedule` vía `clean_red_bull_title`; aplica a todas las fuentes Red Bull, no solo a TV World. Prueba: `tests/test_red_bull_titles.py`.

## Agregado el 2026-10-31

- **480p con copia mejor (2026-10-31, aclaración del usuario)**: «copia en mejor calidad» es en Lista 1 **o** Lista 2. Una copia de Lista 2 en 480p o menos va a la papelera si el mismo canal está en Lista 1 en más resolución (medir ambos; comprobar identidad por fotograma si el nombre difiere). Si Lista 1 está igual o peor, la copia de Lista 2 se queda. Registro `contracts/lista2-480p-con-lista1-20261031.json`.
- **Bajo 720p a la papelera (2026-12-26, «Todo lo confirmado sub mándalo a papelera»)**: 171 señales de Lista 2, 73 respaldos y 9 principales medidos bajo 720p. Salieron de Lista 1 ESPN Norte, HBO Chile, HBO 2 Sur, Space Chile, Space México, Warner Sur, USA Network +1 y Venus (sin copia de 720p o más que abriera); ESPN 2 Chile sigue con su copia 720p60. Lo que no se pudo medir no se tocó.
- **Lista 2: nada de 540p o menos (2026-10-31, pedido del usuario)**: «Elimina todo lo que sea 480 o 540p, independiente si están con mayor calidad o no». Reemplaza a la regla anterior en Lista 2: una copia medida a 540 líneas o menos no entra ni se queda, tenga o no copia mejor. Se mide la **mayor** variante: leer las `RESOLUTION=` de la lista maestra (ffprobe con `-select_streams v:0` toma solo la primera y, aun sin ese filtro, a veces no abre todas; con eso se dijo por error que Mega, DW o los XITE eran de 540p o menos). Lista 1 no entra en esta regla. Registro `contracts/lista2-540p-o-menos-20261031.json`.
- **Lista 2 sin Univision, UniMás, Telemundo, Pasiones ni novelas (2026-10-18, reiterado 2026-10-31)**: no se publican en Lista 2. Si se vuelve a recuperar la papelera, excluirlos (el 2026-10-28 volvieron 95 copias por esa vía). Registro `contracts/lista2-univision-telemundo-20261031.json`.

## Movidas desde ESTADO.md (2026-11-29)

> Decisiones de canal que estaban en «Hoy» de `ESTADO.md`, resumidas al reescribirlo sin diario.
> El texto completo, con mediciones y fotogramas, está en `docs/archivo/ESTADO-hasta-2026-11-29.md`
> y en el campo `verified` de `epg-overrides.json`.

### Logos

- Discovery Channel: `logos/lista2/85d1bdbc581b.png` (la palabra «Discovery» en blanco, no la «D» con el globo). Pedido del usuario: el logo de la palabra.
  Discovery Science conserva su logo anterior.
- Cinecanal: `logos/cinecanal-c-solo.png` (solo la C en círculo, sin la palabra).
- HBO: familia en `logos/hbo-familia/`, recortada a las letras: `hbo.png` mide 266×110 (las letras HBO
  llenan el archivo), `hbo-2.png` 370×110 y `hbo-plus.png` 345×110 (mismas letras en 0–265 y el sufijo a la
  derecha), y `hbo-family`/`hbo-pop`/`hbo-xtreme` 266×206/194/181 (letras en las filas 0–109, texto desde la
  fila 123/130/131; el texto family/POP/XTREME es el de los SVG oficiales de Wikimedia, 2026-12-06,
  que termina en la última fila para que el recorte no la quite). VibeM3U ≥ 0.6.94 los trata como familia (letras del mismo alto y en el mismo lugar); no
  cambiar estas medidas sin cambiar `LogoFit` en la app. El «2» de HBO 2 es el de `hbo2-usuario-blanco.png`
  suavizado; HBO Plus lleva un «+» de una captura del oficial de 2019. No el rojo `logos/lista2/fdba246778ca.png`.
- ESPN de Lista 1 al píxel: `espn.png` (ESPN Chile, solo letras), `espn-2.png` a `espn-8.png` y
  `espn-premium.png` tienen las letras ESPN copiadas byte a byte de `espn-7.png` (columnas 0–399, filas
  0–96). ESPN 8 y Premium son familia exacta 512×97 como ESPN 7; lo de abajo va aparte en
  `espn-8-abajo.png` (512×50) y `espn-premium-abajo.png` (512×75), con 28 px de hueco (VibeM3U ≥ 0.6.96). Al cambiar un
  ESPN, copiar las letras de `espn-7.png`, no redibujarlas. El «3» de `espn-3.png` se ensanchó (2026-12-06) al ancho de los otros números (borde derecho ≈507, trazo como el «8»). `espn.svg` ya no se usa en filas activas.
- Golden, Golden Edge y Golden Premiere (Lista 1) al píxel: `logos/golden-familia/golden*.png`, lienzo 509×198
  con puntos alfa 12 en las esquinas; la G (columnas 0–214) es byte a byte la de `golden-blanco.png` y solo
  cambia el texto (EDGE de `lista2/9aa8194ea952.png`, PREMIER reescalado de `lista2/brand_golden_premier.png`).
  La app los mide como familia (VibeM3U ≥ 0.7.1). Al cambiar uno, copiar la G, no redibujarla.
- ESPN Premium (Chile y Argentina): `logos/espn-premium.png` (mismas letras que `espn.png`, pero en blanco: lo pidió el usuario el 2026-12-06; solo cambia el color, el alfa es idéntico) y la caja PREMIUM en
  `espn-premium-abajo.png` (caja centrada bajo las letras, centro en la columna 196 como en el oficial; 2026-12-06). Las filas «ESPN», «ESPN 1» y «ESPN 2 EE. UU.»
  de Lista 2 usan `logos/espn.png` y `logos/espn-2.png` (antes logos sueltos de `lista2/` y `catalogue/`).
- Golden: `logos/golden-blanco.png` (círculo con G + «GOLDEN», sin «HD»).
- Golden Edge (canal 59 de Lista 1 y sus filas): `logos/lista2/9aa8194ea952.png`, logo oficial
  (círculo con G + «EDGE», de tv-logos) en lienzo 509×198 como Golden; el emblema va en x 0–198,
  y 0–197 en ambos para no moverse al zapear. Layout y presentation-overrides no cambiaron.
- AMC: `logos/amc-blanco.png` (el oficial pasado a blanco). Stingray iConcerts:
  `logos/stingray-iconcerts.png` (no el de Qello).

### Guía (fuente principal → respaldo)

- TNT América Latina `PublicDirect.ef0023b214fe77f7918ee36f`: EPGShare SV1
  `Canal.TNT.(Centroamérica.y.Caribe).sv`, PA1 `Canal.TNT.(Panamá).pa` de respaldo, sin desfase.
  El 2026-12-30 la guía anterior (Claro Dominicana 1109660) daba «Un Jefe En Pañales» 15:00–16:50
  mientras el directo pasaba los créditos de «Barbie» (13:39–15:44) y «Son como niños 2»
  (15:44–17:29), como SV1; PA1, CR1 y DO1 coinciden. Antes: CO1 y PA1.
- TNT Argentina `PublicDirect.458bdf6e3fd3491c8bea5f6b`: EPGShare AR1
  `Canal.TNT.(Argentina).ar`, SV1 `Canal.TNT.(Sur).sv` de respaldo, sin desfase. El 2026-12-30
  la fuente anterior (UY1 `TNT.HD.uy`) daba «La mejor de mis bodas» 14:32–16:20 y «Son como niños»
  16:20, pero el directo emitía «Jurassic Park», como AR1 y SV1 Sur (14:06–16:27; luego «El mundo
  perdido: Jurassic Park» 16:27–18:49).
- TNT Series `PublicDirect.1e188ecfa187cff642af518c`: EPGShare PA1
  `Canal.TNT.Series.(Panamá).pa`, sin respaldo. El 2026-12-30 el directo mostraba «Ya comienza
  CSI S03E12» hasta las 15:45 CL; PA1, CR1 y DO1 dan CSI S03E12 «Got Murder» de 15:44 a 16:52 CL,
  mientras la fuente anterior (CO1 `TNT.Series.co`) lo daba desde las 15:27, ≈17 min adelantado.
- History `PublicDirect.8da65ba545fa9fd2512f9901`: parrilla de Chile (Zapping `history` + CL1
  `Canal.History.(Chile).cl`), Colombia de respaldo, sin el −10 provisional. History 2 suma Zapping `h2`.
- TVN `0104`: GatoTV `tvn_chile` con `"primary": true` (la oficial da 404; Zapping erraba).
- ESPN de Lista 1: Zapping Chile (nowplaying) solo para ESPN y ESPN 2 Chile, los feeds de Chile
  verificados; `epg-overrides.json` rellena el resto. ESPN 2: CL1 `Canal.ESPN.2.(Chile).cl`,
  Bolivia (AR1) de respaldo. ESPN 3 Sur `WinSports.co@Direct181`: CO1 `ESPN.3.co`, Claro de
  respaldo. ESPN 4 América Latina `ESPN4.co@Direct181`: Claro Argentina `claro:argentina:888068`
  con `primary`; CO1 `ESPN.4.co` de respaldo. ESPN 5 Chile `WinPlusFutbol.co@Direct181`: Claro
  Paraguay `claro:paraguay:952450`, CO1 de respaldo. ESPN 6 `ESPN7.co@Direct181`: CO1
  `ESPN.6.HD.co`, SV1 Centroamérica de respaldo. ESPN 7 `PublicDirect.ac1fca2303c88b6a69359958`:
  CO1 `ESPN.7.HD.co`, Claro Paraguay de respaldo. Claro Chile no sirve para ESPN (horarios corridos).
- ESPN Premium (dos, en prueba): Chile GatoTV `espn_premium_chile`; Argentina Claro `888160`.
- HBO 2 `PublicDirect.0812ad5e7a912f09fdebd000`: MX1 `Canal.HBO.2.Latinoamérica.mx`, UY1 de
  respaldo. HBO Family `PublicDirect.c9a179f36540c93c7e6a67b6`: Claro Colombia `792165`
  (variante Este: «Cómo entrenar a tu dragón 3» 22:01–23:49 CL el 30-12; fotogramas 22:52 CL),
  CO1 `HBO.Family.co` y UY1 `[HBOFAME].HBO.Family.uy` de respaldo; GatoTV/AR1/CL1/MX1 traen
  la variante Latinoamérica/Oeste («Dolittle» 22:00–23:44) y no coinciden. Los demás HBO
  (Latinoamérica, Plus y Pop) siguen con GatoTV (GatoTV solo trae sinopsis de algunas películas).
- Universal TV `PublicDirect.bf407e29eec656d628dfa2d7`: EPGShare PA1 `Canal.Universal.TV.(Panamá).pa`,
  GatoTV panregional de respaldo (2026-12-24; CO1 `Universal.TV.co` solo traía «Será anunciado»).
- Discovery Turbo `PublicDirect.7e4fe7ff47c91a001130c27b`: Claro Colombia 790838, MX1 de respaldo.
- Europa Europa: AR1, MX1 de respaldo. Music Box Hits/Classic: EPGShare CZ1 (`Music.Box.*.cz`).
- NTV: Claro Chile 908362 como primaria. Stingray iConcerts: PT1 `Stingray.iConcerts.HD.pt` sin
  desfase (2026-12-30; ver «Stingray iConcerts: sin desfase»).
- Red Bull TV World (`RedBullWorldEnglish.int`): API global, relay nzxmltv (10001) y CZ1
  `Red.Bull.TV.cz` de respaldo (la API da 404 desde Actions). Red Bull TV Español: página es_CL.
- Autentic History: WhaleTV+ por la API v2 firmada (~120 h), con Samsung TV Plus GB
  `GB3200005SO` de respaldo (parte `fast`, confirmada con fotograma). Al Jazeera English: ES1 con respaldo DE1.
- Eurosport 1 (directa `IPTVOrg.Eurosport1.fr-Spain`): `es`/`Eurosport.1.es` y la oficial de Movistar Plus (`es2` retirado).
- DAZN F1 y Eurosport 1/2 de España: también la parrilla directa de Movistar Plus.

### Señales y respaldos

- **Sky Sports F1 apuntaba a Darts por el slug (2026-12-28)**: Highfly ya no publica Sky
  Sports F1 en su catálogo; sus dos hojas de Sky Sports Darts tienen slugs terminados en `-f1`
  (`now-sky-sports45545-f1`, `now-sky-sp54545orts-f1`), y `parse_highfly_live_resolver_map` los
  tomaba como F1. El mapa ahora clasifica solo por el nombre del meta, nunca por el slug.
  `SkySportsF1.uk` (#46) y `SkySportsF1UHD.uk` (borrado) conservan sus últimos slugs reales
  (`now-344343`, `now-4344344`); la app intenta Highfly y pasa a su respaldo TvVoo. Sin alta,
  baja, número ni identidad nuevos. Regresión en `tests/test_highfly_resolver.py`; el host HLS
  de Highfly se lee del JSON de streams en VibeM3U.
  Comprobación en VibeTV (2026-12-29): la app 0.7.18 abrió los demás Highfly, pero F1 pasó a su
  respaldo TvVoo (3 versiones, 720p50 H.265) con el cuadro verde; la EPG de Sky mostró «World
  Darts Championship» y su listado oficial tiene `sid 3835 = SkySp DartsHD`, sin Sky Sports F1.
  No dar F1 por operativo; revisar cuando Sky reponga la señal y decidir mientras tanto si la
  fila se oculta.

- Lista 1 sin coletilla de feed (2026-12-05, pedido del usuario): se quitó el país de 60 nombres
  visibles. Las filas TvVoo/Highfly (Sky, TNT Sports, DAZN F1, Eurosport 2) mantienen en el texto
  del M3U el nombre que busca `TVVOO_STREAM_RESOLVER_IDS`; el nombre corto va en `displayName`.

- Mega `0105`: la señal VTR/Claro de siempre; `PublicDirect.f4e53f…` (45.173.231.22) es respaldo.
  La guía oficial, Zapping, Claro y el logo de Mega están amarrados a `0105`: no cambiar su tvg-id.
  Su HLS publica el audio AAC español en una representación aparte (`EXT-X-MEDIA`); el probe lo lee
  de la lista maestra y no debe marcarlo sin audio (2026-12-28).
- **Europa Europa: recuperada por la variante directa (2026-12-28)**: la app había promovido
  `IPTVOrg.EuropaEuropa.ar-SD` (181.78.106.127) en lugar de la señal MP2 de
  `iptv.bitred.cl/EUROPAEUROPA_HD`. El master `index.m3u8` declara solo `CODECS="avc1.640029"` y la
  app no activa audio aunque el TS traiga MP2. En `VibeTV`, con la app local 0.7.17 instalada
  limpia, la variante directa `tracks-v1a1/mono.ts.m3u8` decodificó MP2 por software, dejó
  `AudioTrack` activo y reprodujo 75 s sin cortes ni errores; una prueba previa tuvo un 404 puntual
  que se recuperó solo. Queda como principal en `stream-overrides.json`; el respaldo AAC vuelve a
  `backups.json`. La URL master no se usa ni queda en `backups.papelera`.
- National Geographic: principal `PublicDirect.5fa93eee31589e2105958c0e` (1080p 59,94); los otros
  tres (`f753ad9e`, `8a5d0371`, `956ee9e1`) son respaldos en `backups.json`.
- ESPN y ESPN 2 tienen que ser la señal de Chile (pedido del usuario). ESPN `ESPN.co@Direct181`
  conserva tvg-id, guía y número con la URL de su ex respaldo `PublicDirect.101f497805f32d1b12b1553d`
  (`181.78.197.59:8000/play/a0ff`, F Show Chile) en `stream-overrides.json`; la URL Norte
  (`181.78.12.119:16123/play/ch16`) no se usa.
- ESPN 2 de Lista 1: señal 45.173.231.22 (`PublicDirect.42095e66…`) con respaldo `ESPN2.co@Direct181`.
- ESPN 3: sin `backupTvVoo`; solo sus copias directas de `backups.json`.
- Eurosport 1: la directa es la principal y la fila TvVoo España queda como `backupTvVoo` con sus
  `backupCountries` (el editor acepta ambos en una fila).
- Love Nature (español) `PublicDirect.edc3a37181c9a6915fb578c6`, Love Nature 4K
  `IPTVOrg.LoveNature.ca-4K`, MTV Classic `IPTVOrg.MTVClassic.us-BR`: las señales elegidas.
- Al Jazeera English: respaldo TvVoo `unitedkingdom|AL JAZEERA` (1080p).
- RWND: `https://www.rewindmusic.cl/senal/m3u/playlist.m3u8` (en `stream-overrides.json`), la señal
  que Rewind da a las listas M3U (la publica m3u.cl). Media playlist 1080p h264+AAC, sin cookies,
  token, cabeceras ni resolutor. `/stream/hls/playlist.m3u8` es la del reproductor web: desde
  2026-12-09 da 502 de Cloudflare a todo cliente que no sea navegador (curl, ffmpeg, la TV).
- Red Bull TV World (`RedBullWorldEnglish.int`): usa el feed internacional en inglés
  `https://freqsyndlin.redbull.com/1723/rbtv/hls/master/playlist.m3u8` (en `stream-overrides.json`).
  El 2026-12-28 el antiguo `rbmn-live.../BoRB-AT` seguía devolviendo master 200, pero sus seis
  variantes daban 404; el canal llevaba 61 chequeos fallidos desde el 2026-12-08 15:02 UTC. El
  feed 1723 coincide con la API global de EPG; el 644 de EE. UU. tiene otra parrilla y el 957 es
  el español. Se conservan nombre e identidad.
- Lista 2: 16 filas que no abren y no se publican (14 «HBO», Telehit Latino, Band Sports).

### Adultos (Lista 2)

- Las copias de adultos de más resolución que no son la principal de Lista 1 van al final de Lista 2
  con `group: "Adultos"` y `trial: true` (Brazzers TV, Venus Tv, VENUS RADIO TV, ADULTOS 1–10), junto
  con las 50 de `cdn.adultiptv.net` y `live.mycamtv.com` (sin logo ni EPG; registro
  `contracts/adultos-foros-20261025.json`).

## Señales ZX, Z e IXP en Lista 1 (2026-12-06)

- Pedido del usuario: «Todos los que dice zx pásalos a lista 1 después del canal correspondiente.
  Ejemplo zxtelehit después del Telehit», luego «Los que dice z haz lo mismo» y «Los que dice ixp
  también». 16 filas quedan en Lista 1 justo después de su canal, con `trial: true`, el `group` y
  el logo de su canal, nombre «<canal> ZX/Z/IXP» y en `epg-overrides.json` la guía de su canal
  (ESPN 5 IXP conserva su guía propia confirmada por fotograma).
- ZX: Sony Movies, Golden, Golden Edge, AXN, Sony Channel, History Channel 2 y Telehit. Z:
  Discovery Channel. IXP: ESPN, ESPN 5, ESPN 6, HBO Xtreme, AMC, AXN y USA Network (×2, una es
  «clone»). Adult Swim IXP no: minutos antes había pasado a respaldo de Adult Swim por pedido. Se reactivaron sus filas del layout (mismo tvg-id y URL del catálogo) y
  se quitaron sus duplicados de `data/lista2-nuevas.m3u`; las 10 que eran respaldo en
  `backups.json` dejaron de serlo (ahora son canales visibles).
- 2026-12-06 (pedido «revisa cuáles son clones»): 11 de las 16 vuelven a `backups.json` y salen de Lista 1: los 10 que ya eran respaldo y ESPN 6 IXP (confirmado por video). Quedan visibles ESPN IXP, ESPN 5 IXP, AMC IXP, AXN IXP y Discovery Channel Z: la comparación de 30 s no los confirmó clones.
- 2026-12-07 (pedido «1 y 5»): ESPN IXP, ESPN 5 IXP, AMC IXP, AXN IXP y Discovery Channel Z también vuelven a `backups.json` y salen de Lista 1, aunque la comparación de 30 s no los había confirmado como clones.
- 2026-12-07 (pedido «1 y revisa duplicados»): las 4 Z de Lista 2 son el mismo feed e identidad de catálogo que Animal Planet, Cartoonito, Discovery Home & Health y TCM. Se dieron de alta esas bases en Lista 1 al final (122–125) y se sacaron los Z duplicados de Lista 2.
- 2026-12-07 (auditoría de identidades): no hay `tvg-id` duplicados en Lista 1, Lista 2 ni papelera. Se sacó el ESPN de Lista 2 (#139) porque usa la misma URL que `ESPN.co@Direct181` de Lista 1. Los 5 XITE comparten el feed general de Rakuten a propósito (no hay feeds por canal).
- 2026-12-07 (pedido «analiza la lista 2 y manda a papelera los que no abran»): se probaron los 476 canales dos veces con ffmpeg y los fallos con ffprobe; 210 no abrieron (6 con fila, 204 del bloque) y salieron. Registro: `contracts/lista2-caidos-20261207.json`. Disney Jr se salvó por ffprobe.
- Sin canal correspondiente en Lista 1, siguen en Lista 2: Z Animal Planet, Z Cartoonito,
  Z Discovery Home Health, Z TCM, Claro Sports 2 IXP, Fox Sports 2 IXP, Golden Premiere 2 IXP,
  Universal Premiere IXP y Universal Premiere 2 IXP. ID Channel IXP (sería tras Investigation
  Discovery) no tiene fila en el catálogo: queda en Lista 2 hasta darla de alta. Zona TV Plus no
  es una señal «Z».
- **Star Channel: 720p por encima del 1080p pobre (2026-12-10)**: la principal 1080p/2.487 kbps pasó a la copia 720p/3.807 kbps; con el nuevo peso 40% resolución / 60% bitrate, el 720p saca 94,6 contra 82,4. Registro `contracts/star-channel-720-20261210.json`.
- **Nombres de feed: los reales de satélite (2026-12-28)**: pedido del usuario «Los nombres de los
  feed puedes usar los reales, vee páginas de satélites FTA para saberlos». Se revisaron las
  páginas LyngSat/Flysat y se cambiaron solo los `displayName` de los feeds activos de Lista 1:
  ESPN 3 Chile→ESPN 3 Sur, ESPN 4 Chile→ESPN 4 América Latina, ESPN 5 Sudamérica→ESPN 5 América
  Latina, AXN Chile→AXN Andina, AXN Centroamérica→AXN Centro, Sony Channel Chile→Sony Channel
  Andes, Sony Channel Centroamérica→Sony Channel Centro, Discovery Chile→Discovery Channel Chile,
  Discovery Colombia→Discovery Channel Latinoamérica, History Chile→History Atlántico Sur,
  History Centroamérica→History Latinoamérica, Space Colombia→Space, TNT Centroamérica→TNT
  América Latina, TNT Sur→TNT Argentina, HBO México→HBO Latinoamérica, HBO Sur→HBO Chile, HBO 2
  México→HBO 2, Warner Venezuela→Warner Channel Atlántico Sur, Warner Centroamérica→Warner Channel
  Panregional, Warner Colombia→Warner Channel, Universal Premiere México→Universal Premiere,
  Universal Premiere Sur→Universal Premiere +3, Universal TV Centroamérica→Universal TV América
  Latina y Universal TV Colombia→Universal TV América Latina Este. La correspondencia se revisó
  contra las guías y avisos medidos (History Chile es el feed sur, por eso Atlántico Sur; History
  Centroamérica es el norte/Colombia, por eso Latinoamérica; TNT Sur sigue la guía uruguaya, por eso
  TNT Argentina; Universal Premiere +3 es el feed alterno de Universal Premiere, no el mexicano) y
  las páginas `lyngsat.com/tvchannels/us/` (ESPN 3 Sur/4 América Latina/5 América Latina/6
  Chile/7 Chile, AXN Andina/Centro, Sony Channel Andes/Centro, Discovery Channel
  Chile/Latinoamérica, History Latinoamérica/Atlántico Sur, TNT América Latina/Argentina, HBO
  Latinoamérica/Chile, HBO 2 Latinoamérica, Warner Channel Atlántico Sur/Panregional, Universal
  Premiere/Universal Premiere +3, Universal TV América Latina/Este) y `Space Latinoamérica` en
  `tvchannels/ar/`. No cambian `tvg-id`, URLs, logos, EPG, números ni respaldos. Además, a pedido
  del usuario «Los canales que tengan solo 1 déjalos a secas», los canales con una sola señal
  activa en Lista 1 (ESPN 6, ESPN 7, HBO 2 y Space) quedan con el nombre a secas, sin coletilla de
  feed (en `9a2a31b24`, tras la renombrada de `7cb42386d`). Los feeds que ya usaban nombre real
  («ESPN 2 Norte», «ESPN 3 Norte», «ESPN 4 Norte», «ESPN 5 Norte», etc.) quedan igual.
- **Auditoría de nombres multiseñal (2026-12-28)**: 34 de los 37 nombres revisados quedan
  confirmados en LyngSat (30 literales y 4 a secas por tener una sola señal activa); no hay
  discrepancias demostradas. ESPN 2 Norte, ESPN 4 Norte y ESPN 5 Norte no tienen ficha en LyngSat
  y Flysat está cerrado: se mantienen los nombres de operador/guía hasta verificarlos por señal.
  Love Nature (tres filas activas: Love Nature, Love Nature en Español y Love Nature 4K) tampoco
  tiene fichas por feed en LyngSat y se mantiene sin cambios. Sin renombres.
- **Meganoticias: MediaStream movió el endpoint del token (2026-12-28)**: la página `meganoticias.cl/senal-en-vivo/meganoticias/` sigue publicando `VideoSenalEnVivo` con `id` `561430ae330428c223687e1e` y `serverKey`, pero `https://api.mega.cl/api/v1/mdstrm` ahora responde 404. El reproductor oficial (`player-5.0.4.min.js`) usa `https://api-sitios.megamedia.cl/api/v1/mdstrm`: con los mismos parámetros devuelve `access_token` (200) y el master, variante y segmento responden 200/206 con TS válido (`0x47` en 0 y 188). Se actualizó `resolver-catalog.json` (`catalogVersion` 2026.12.28.1) y su validación de hosts en `update_m3u.py`; VibeM3U actualizó su catálogo integrado, la lista permitida y el fallback `API_URL` en `8deb749`, pero la APK pública 0.7.17 todavía usa `api.mega.cl`: falta publicar una versión nueva.
- **RT en Español: guía de operador Claro Colombia (2026-12-28)**: a pedido («Revisa si esos operadores tiene guía», tras ver `actualidad-rt.com/acerca/cobertura`), `PublicDirect.7ccea0e282204a1c47420f10` usa `claro:colombia:1393998` («RT») como principal. La oficial `/schedulejson/28-12-2026` daba 404 a las 02:11 UTC y la del 27 terminaba a las 20:30 UTC; Claro Colombia trae 24 h en bloques de 30 min y coincide con Zapping Chile (`rt`/`rtes`, nowplaying 01:00–03:30: Trimarán IV, Hermandad I, Noticias, Hermandad II, Abjasia) y con los fotogramas de la señal (01:58 Hermandad, 02:08 Noticias). Claro Argentina (`1390361`, «RUSSIAN TODAY») y mi.tv repiten la parrilla del día anterior (Soy tu robot/Mamá en vez de Trimarán); no usarlas. Claro Ecuador, Guatemala, Honduras y Nicaragua publican la misma parrilla vigente que Colombia. Queda como pendiente revisar la coincidencia cuando RT publique `/schedulejson/28-12` (la oficial sigue en la cadena como respaldo).
- **FX: todas las señales a Lista 2 (2026-12-13)**: por pedido del chat («Pasa todas esas a la
  lista 2») 44 de las 45 filas FX de la papelera quedaron activas en Lista 2 (grupo Películas), sin
  filtrar por si abren. Incluye FX [IP 181] (`FX.co@Direct181`, ex Lista 1, sin abrir desde el
  2026-10-17; se quitó su estado de salud viejo para que el validador la publique) y sus 22 ex
  respaldos (se borró su entrada de `backups.json`), más FX 1/FX 2 (Irán), FX EE. UU. y FX Latin America
  (logo FX). Fuera: FX Turquía (baja permanente del runner, `lista2-iptvorg-no-abren`), Radio Fx Net (radio) y la fila oculta FX [IP 181.119.66.28].

## Syfy (#84): identidad corregida (2026-12-17)

- Pedido del usuario en el chat: «SI repara ese», tras la revisión de fotogramas de Lista 1.
- **Syfy B (#84)** (`PublicDirect.852e521d51edf963a6c6cc6d`, `181.78.8.199:8000/play/a09x`) emite **USA Network**: fotograma con logo `usa` y la misma escena que #81. La fila «Syfy» que el usuario mandó a la papelera desde la app el 2026-12-16 (`PublicDirect.3d27c0f7bb50030587fd7cd0`, `play/a0cl`) también es USA Network, igual que el respaldo «SYFY» de USA Network (`PublicDirect.5e1edfeb4161cb6762dd4c44`).
- **Syfy real**: se reactiva `IPTVOrg.SYFY.us-East` en el #84, con `displayName` «Syfy», grupo Series, `trial` fuera y la señal directa del catálogo (`23.237.104.106:8080/USA_SYFY`); abrió tres veces desde Chile el 2026-12-17, 1920×1080 a 59,94 fps, con logo `syfy` en pantalla. Conserva el logo `logos/lista2/b5e1660e4fbf.png`.
- `PublicDirect.852e…` pasa a la papelera y sale de `1.m3u` y de `orders`. Se quita su entrada de `epg-overrides.json` (era la guía de USA Network). Syfy queda sin guía asignada hasta verificarla con fotograma.
- Publicado con sello `chat` (`approval.sha256` del layout) y `presentation-overrides.json` regenerado con `editor-core`; `info_lines["IPTVOrg.SYFY.us-East"]` queda con `group-title="Series"` y nombre Syfy.
- **Syfy B queda como respaldo de USA Network (2026-12-17)**: a pedido del usuario («Pero es usa que cambiaste ponlo de backup del usa que ya hay») se agrega `PublicDirect.852e521d51edf963a6c6cc6d` al final de los respaldos de USA Network (#81) en `backups.json`, con `display_name` «USA Network», el logo y la guía del principal; ya estaba en la papelera desde la corrección de Syfy y sigue protegido en `contracts/respaldos-protegidos.json`.

## Clones con letra de Lista 1 a respaldo (2026-12-18)

- Pedido del usuario: «Revisa todos los que estan con B u otra letra, si cociden con el principal, dejalos como backups de ese». Se midieron los 21 canales activos con sufijo de letra contra su principal con el método del repo (dos pasadas de 70 s de audio simultáneo por par, envolvente RMS de 50 ms con salto de 20 ms, correlación cruzada con desfase ±90 s, clon ≥0,6 en una pasada; `ffprobe` de resolución/fps y fotograma simultáneo en canales no adultos), desde GitHub Actions en ramas temporales.
- **Confirmados y pasados a `backups.json` de su principal** (17 copias; salen de Lista 1, filas a papelera): HBO D, HBO E y HBO I (audio 0,992–1,000; misma película con logo HBO), Cinecanal C (el principal no conecta desde GitHub; coincide con dos respaldos abiertos de Cinecanal: 1,000/0,682 y 0,992/0,980), National Geographic B (0,988/0,991; misma escena y logo), Discovery World C (el principal no conecta; coincide con dos respaldos abiertos: 0,985/0,984 y 0,973/0,999), Venus B, Venus C y Venus D (0,953–0,994), Studio Universal B (misma URL exacta que Studio Universal, principal en papelera), Sony Movies B (el principal se corta desde GitHub; contra respaldo abierto audio 0,994 y tramo 0,996, misma escena con logo Sony Movies), Investigation Discovery C (principal sin conexión; contra dos respaldos abiertos: 1,000/0,861 y 1,000/1,000, fotograma idéntico), Investigation Discovery B y Discovery World B (su servidor 168.196.127.137:6001 corta el audio a los 20–26 s; fotograma idéntico —correlación 1,000, MAE 0,000— contra respaldos abiertos ya confirmados; Discovery World B además idéntico a Discovery World C) y Sextreme C, D y E (coinciden entre sí por audio 0,991–1,000; el principal Sextreme está en papelera y su URL no abre, así que no hubo comparación directa con su señal).
- **No coinciden y quedan activos**: ESPN 7 B (audio 0,373/0,338; además 30 fps contra 59,94 fps del principal; en deportes el mismo evento en vivo no cuenta como clon) y Universal Premiere B (0,369/0,288).
- **Sin medir en este momento y quedan activos**: Discovery Science B y National Geographic C (la copia no abre desde GitHub, 404 en dos rondas).
- Se regeneraron layout con sello `chat`, `presentation-overrides.json`, números de `backups.json` y `contracts/respaldos-protegidos.json`. Registro: `contracts/clones-letras-a-respaldo-20261218.json`.

## Clones internos de Lista 2 (2026-12-28)

- Pedido del usuario: «Ajusta para que soporte Lista 2, aplica la lógica de clones a lo que haya en Lista 2». `backups.json` admite principales de Lista 2; los del bloque `data/lista2-nuevas.m3u` (`Nuevo.…`) llevan fila activa en el layout (`sourceList: 2.m3u`) para que la app VibeM3U les adjunte los respaldos.
- Medición desde GitHub Actions (2 pasadas de 75 s de audio en español, envolvente RMS 50 ms/salto 20 ms, correlación cruzada ±90 s; fotograma por señal): **Claro Sports 3 HD** es clon de **Claro Sports 1 HD** (audio 0.664/0.990, desfase 1.18 s; guía `claro:colombia:1160519` y fotograma TGL); **A&E HD**, **AE [181.78.8.199 a0ct]** y **AE [181.78.8.199 a0al]** de **A&E (PRINCIPAL)** (audio 0.805–0.997; «EL ACOSADOR NOCTURNO» con logo A&E); **Universal Comedy HD** y **UNIVERSAL COMEDY HD** de **UNIVERSAL COMEDY** (audio 0.915–1.000 con desfase; misma escena con logo Universal Comedy); **UNIVERSAL CRIME HD [187.245.231.226]** de **Universal Crime HD** (pista 0 vs pista española: 0.467/0.637, desfase −5.3 s; misma secuencia de pasillo con logo Universal Crime) y **Discoveryhh** y **Home & Health HD** de **Discovery H&H HD** (audio 0.908–0.998; «Historias de peso con el Dr. Now» con logo h&h).
- Las 9 copias salieron de `data/lista2-nuevas.m3u`, `2.m3u`, `m3u-externa.m3u` y `epg-l2-map.json`, quedaron `deleted` en el layout y en `backups.json`; Lista 2 queda en 17 canales (EPG 17/17). **Claro Sports 2 HD** queda independiente (audio 0.300/0.243 contra Claro Sports 1; guía UEFA). Registro: `contracts/clones-lista2-internos-20261228.json`; respaldos nuevos en `contracts/respaldos-protegidos.json`.

## DHE (#78): guía de Claro Colombia (2026-12-28)

- Pedido del usuario: «La guía de DHE está mal, están dando [7500] de un secuestro de un avión, el avión es eco-162, venía de Berlín». A las 18:54–18:55 (hora de Chile) la señal emite **7500** (2019), con logo DHE y subtítulos en español: secuestro de un vuelo Berlín–París.
- La EPG vigente venía de EPGShare CO1 `DHE.HD.co` (con `cl / Canal.DHE.cl` de respaldo) y marcaba «2030» de 18:15 a 19:50. EPGShare CO1/CL/EC1/PA1/UY1 y GatoTV traen «2030» en ese bloque; Claro Colombia (`claro:colombia:778928`, «DHE HD»; también Ecuador 930345 y Perú 816042) y mi.tv traen «7500» a la misma hora. mi.tv lo publica como «7500: avión secuestrado» y llama «Con derecho a roce» a «Amigos con ventaja» (ambas «Playing It Cool», 2014). Claro coincide con EPGShare en el resto de la parrilla (Cover Versions 16:40, Hancock 19:50, Amigos con ventaja 21:30, Nuestro video prohibido 23:10) y encadena ventanas hasta ~4 días.
- Cambio: `PublicDirect.4d0e0db3fdae2beb2450408b` pasa a `claro-guia / claro:colombia:778928` con respaldo `co1 / DHE.HD.co`; `cl / Canal.DHE.cl` queda como segunda copia en `EPG_EXTRA_BACKUP_CHANNELS`. Se retira su entrada vieja de `epg-l2-map.json`. Prueba: `tests/test_epg_dhe.py`.

## Golden Edge: GOLDEN EDGE-IXP como respaldo 5.1 (2026-12-28)

- Pedido del usuario: «Hazlo» (agregar `GOLDEN EDGE-IXP` como respaldo de Golden Edge). `GOLDEN EDGE-IXP [IP 138.59.177.78]` (`PublicDirect.433bb3014fc7bdd5cb0b89b4`, fila n.º 1165 de `2.m3u` en la papelera, `play/a07p`, única pista AC3 5.1 en español) es clon de Golden Edge (#76, `PublicDirect.d232b1eca5d8562c42007165`, `play/a07x`, 5.1 en la 3.ª pista): dos pasadas en paralelo de audio 5.1 en español (tramos continuos de 146,94/147,04 s sin huecos; envolvente RMS 50 ms/salto 20 ms, desfase ±90 s) dieron correlación 1,0000 en ambas (0,9999995/0,9999999) con desfase 0,00 s y PCM 1,0000; los fotogramas simultáneos a 2 fps son idénticos byte a byte (pasada 1: 289/290 pares, solo difiere el último del borde; pasada 2: 291/291) y en la pasada 2 los dos MPEG-TS capturados son idénticos byte a byte. Evidencia: `contracts/clon-golden-edge-ixp-20261228.json` y `contracts/evidencia-golden-edge-ixp-20261228/`.
- Cambio: `GOLDEN EDGE-IXP` entra al final de `backups[]` de Golden Edge con `display_name` «Golden Edge», `source_name` «GOLDEN EDGE-IXP [IP 138.59.177.78]», `from_list` Lista 2, `from_number` 1165, grupo Cine, logo `logos/lista2/9aa8194ea952.png`, guía heredada `uy1 / GOLDEN.EDGE.HD.uy` y sin `quality` (la medirá la próxima corrida de backup-quality). La fila del layout sigue `deleted` (trial) y no entra a listas; respaldo protegido en `contracts/respaldos-protegidos.json`.

## ESPN 2 Sur (n.º 31), ESPN 3 Sur (n.º 32) y ESPN 3 Sur 2 (n.º 33, en prueba) (2026-12-28)

- Pedido del usuario: «Agregalas a lista 1 esas 2» (señales de `181.78.106.127:5000`, `a00i` y `a00g`).
- **ESPN 2 Sur**: la señal `a00i` (1280×720, 59,94 fps reales, H.264, MP2 estéreo español, sin 5.1) entra a Lista 1 en **prueba**, n.º 31 entre ESPN 2 Norte y ESPN 3 Sur. Se reutiliza la ficha directa `PublicDirect.2f94f68563ee3b5cf130751e`, con la URL fijada en `stream-overrides.json`; logo `logos/espn-2.png`. No es clon por audio de ESPN 2 Norte ni de ESPN 2 Chile (correlaciones 0,02 y 0,36). Sin guía verificada por fotograma, así que no tiene EPG asignada; queda pendiente verificarla y oficializar. Ficha nueva en `backups.json` sin copias para que la mida el medidor de calidad.
- **ESPN 3 Sur**: ya era `WinSports.co@Direct181` en Lista 1 (n.º 32). El feed `a00g` cumple 720p60 y coincide en video/OSD con el principal (mismo partido y marcador, reloj 61:56/61:57), pero su audio no correlaciona con el principal (0,27–0,38 en tres pasadas; control principal vs. respaldo de referencia 1,00). Por eso no se agregó como respaldo. Evidencia y fotogramas: `contracts/espn-sur-lista1-20261228.json` y `contracts/evidencia-espn3-sur-20261228.png`.
- **ESPN 3 Sur 2**: por pedido posterior del usuario («Pero agregala igual al lado y yo veo») el feed `a00g` se agregó como **canal aparte en Lista 1**, en prueba, sin EPG, n.º 33 e inmediatamente después de ESPN 3 Sur. Reutiliza la ficha `IPTVOrg.ESPN3LatinAmerica.us-South` con la URL fijada en `stream-overrides.json`, nombre visible «ESPN 3 Sur 2» y logo `logos/espn-3.png`; tiene entrada de principal en `backups.json` sin copias. No es respaldo; el canal original y sus 10 respaldos quedan intactos. Registro: `contracts/espn3-sur-alt-20261228.json`.

## XITE Hits: feed Samsung Alemania (2026-12-30)

- Pedido del usuario: «Los cambios de canales como stingray clone y xite no los publicaste?». XITE Hits (#119, `XITEHits.nl@Germany`) usaba el feed Samsung UK de AMAGI; devolvía 403 y llevaba 33 fallos seguidos, con último ok el 2026-12-20 (`channel-health-state.json`).
- Nuevo feed: `https://xite-samsung-de-tsv2-g31rd.amagi.tv/playlist/xiteaaaaa-xite-samsung-de/playlist.m3u8`, que la lista pública rotula como XITE Hits (Samsung TV Plus Alemania). Responde 200, anuncia video 640×360/848×480/1280×720 y audio AAC, y el fotograma muestra el logo XITE. Sus segmentos pasan por redirecciones publicitarias: `ffmpeg` lo lee con `-extension_picky 0`; `check_hls_first_segment` y `check_channel` del repo lo aceptan.
- Cambio: URL fijada en `stream-overrides.json`, fallback de `KNOWN_STREAM_FALLBACKS` actualizado y `1.m3u`/`m3u.m3u` regenerados con `targeted_update.py --mode stream`. Registro: `contracts/xite-hits-samsung-de-20261230.json`.
- Verificado en VibeTV (VibeM3U 0.7.18): abrió y reprodujo con el feed nuevo (`outcome=playing`, primer cuadro en 4,75 s). El monitor lo marcó `recovered` el 2026-12-30T01:13:10Z y el catálogo del release `datos` ya tiene la URL nueva.

## Pluto TV Shows por Stingray: respaldo de Qello (2026-12-30)

- Pedido del usuario: «y el 125 es clon del 122». Con Lista 1 + Lista 2 activas y adultos ocultos, la app numera **122 = Qello Concerts by Stingray** y **125 = Pluto TV Shows por Stingray**.
- Por indicación expresa del usuario, `IPTVOrg.PlutoTVShowsporStingray.us-BR` sale de Lista 2 (fila `deleted`; `2.m3u` queda solo con ZenLIFE) y queda como respaldo de `QelloConcertsbyStingray.ca` en `backups.json`, con su URL, logo y guía propios (`pluto 604b91e0692f770007d9f33f`). La principal conserva su guía (`plex1 / plex.tv.Qello.Concerts.plex`). Se sella el layout con origen `chat`, se regeneran presentación, `data/app-layout.json`, listas y números de `backups.json`, y se suma la copia a `contracts/respaldos-protegidos.json`.
- **No es un clon validado por audio/fotograma**: el 2026-12-27 se midió ≤0,16/0,43 contra Qello en 150 s, y el 2026-12-30 una comparación simultánea de 90 s dio r ≤0,03; las guías también difieren. Queda como respaldo por pedido del usuario, no por regla de clones. Si no sirve como respaldo, separarlo y devolverlo a Lista 2.
- Registro: `contracts/pluto-qello-respaldo-20261230.json`. Pruebas: `tests/test_xite_stingray_20261230.py` y `tests/test_channel_quality_backups.py`.

## Stingray iConcerts: sin desfase (2026-12-30)

- Reporte del usuario: «iconcerts esta corrida unos minutos». La guía publicada usaba PT1 con `shift_minutes: 60`.
- A las 14:54 UTC (11:54 CL) el directo emitía «Noel Gallagher - Live in London 2012» (fotograma: `contracts/evidencia-iconcerts-20261230.jpg`). La parrilla base de PT1 y las guías EPGShare de BA1, BE2, CH1, CZ1, FI1, HU1, MT1, PL1, RO1, RS1, SK1 y UA1 listan ese concierto a las 14:22–16:02 UTC (11:22–13:02 CL; SK1 y UA1 14:23–16:03; GR1 14:25–16:05). La guía publicada con +60 mostraba «Oasis - Live at Wembley Arena 2008» a esa misma hora; el +60 no corresponde.
- Cambio: se quita `shift_minutes` de `epg-overrides.json`; la fuente sigue siendo PT1. Queda pendiente confirmar si el directo mantiene una deriva de pocos minutos respecto de la parrilla; se medirá al observar el próximo cambio de programa. Registro: `contracts/iconcerts-sin-desfase-20261230.json`; prueba: `tests/test_epg_overrides_20261123.py`.

## Sony Channel: un solo canal (2026-12-30)

- Pedido del usuario: «Los 2 Sony Channel dan lo mismo, fusionaos y eliina la coletilla del feed».
- `PublicDirect.9c28a0d10a09856e98930cdc` (Sony Channel Andes, n.º 89) sigue como principal y pasa a llamarse **Sony Channel**; conserva su señal y su guía (CO1 `Sony.co`, Claro de respaldo). `PublicDirect.d00547e43ee6a8657892ecf3` (Sony Channel Centro, n.º 90, `trial`) pasa a respaldo en `backups.json`, con su URL, su guía PA1 propia y su última medición; su fila del layout queda `deleted` y sale de Lista 1, que queda con **125 canales**.
- Se sella el layout con origen `chat`, se regeneran presentación, `data/app-layout.json`, listas y números de `backups.json`, y se suma la copia a `contracts/respaldos-protegidos.json` (892). La verificación del 2026-12-26 había visto avisos publicitarios distintos (Chile vs. Centroamérica); la fusión es por indicación expresa del usuario, que señala que el contenido es el mismo.
- Registro: `contracts/sony-channel-fusion-20261230.json`. Pruebas: `tests/test_sony_channel_20261230.py`, `tests/test_alcatel_lista1.py`, `tests/test_channel_quality_backups.py` y `tests/test_xite_stingray_20261230.py`.

## Universal TV: un solo canal (2026-12-30)

- Pedido del usuario: «Los 2 Universal TV lo mismo».
- `PublicDirect.bf407e29eec656d628dfa2d7` (Universal TV América Latina, n.º 90) sigue como principal y pasa a llamarse **Universal TV**; conserva su señal y su guía (PA1 `Canal.Universal.TV.(Panamá).pa`, GatoTV de respaldo). `PublicDirect.58ea257f46ae089abc03d60b` (Universal TV América Latina Este, n.º 91, `trial`) pasa a respaldo en `backups.json`, con su URL, su guía CO1 propia y su última medición; su fila del layout queda `deleted` y sale de Lista 1, que queda con **124 canales**.
- Se sella el layout con origen `chat`, se regeneran presentación, `data/app-layout.json`, listas y números de `backups.json`, y se suma la copia a `contracts/respaldos-protegidos.json` (893). La verificación del 2026-12-26 había visto avisos distintos (Médicos Sin Fronteras en pesos colombianos frente a avisos de Honduras y República Dominicana); la fusión es por indicación expresa del usuario, que señala que el contenido es el mismo.
- Registro: `contracts/universal-tv-fusion-20261230.json`. Pruebas: `tests/test_universal_tv_20261230.py`, `tests/test_alcatel_lista1.py`, `tests/test_channel_quality_backups.py`, `tests/test_sony_channel_20261230.py` y `tests/test_xite_stingray_20261230.py`.

## Adultos del escaneo AC3 en Lista 2 (2026-12-30)

- Pedido del usuario: «Esas se incluyeron? si no ponlas en lista 2, con la etiqueta correcta para que queden ocultos a menos que la app las desbloquee».
- Seis señales adultas del escaneo del 2026-12-28 no estaban publicadas: Playboy y VENUS en `181.78.106.127:5000`, y Playboy, PlayBoy Latino, SexTream y VENUS en `138.59.177.78:9999`. Se agregan a Lista 2 en el bloque de nuevas, con `group-title="Adultos"`, `x-vibem3u-block="nuevas"`, fila activa en el layout (n.º 126–131) y entrada en `backups.json` para que el medidor las mida; sus seis `tvg-id` se suman a `adultos.json` (106), que es lo que usa la app para ocultarlas hasta desbloquearlas. No van en Lista 1.
- Las cuatro de `138.59.177.78:9999` daban 404 en el escaneo; se incluyen igual por pedido explícito. Registro: `contracts/adultos-ac3-lista2-20261230.json`; pruebas: `tests/test_adultos_ac3_20261230.py` y `tests/test_adultos_json.py`.

## ESPN 6 y 7: guías corregidas (2026-12-30)

- Pedido del usuario: «Los ESPN Tienen mal la programacion, haz un analisis paso a paso, de calidad de la informacion».
- El análisis de los 17 ESPN activos mostró EPG de 24 h sin huecos y sin pendientes. En capturas de 22:24–22:37 UTC la mayoría coincidía; ESPN 6 y ESPN 7 también coincidían en ese tramo, pero solo porque Zapping (que entrega el programa actual y hasta dos siguientes) pisaba la guía primaria.
- `ESPN7.co@Direct181` (ESPN 6) tenía de primaria UY1 `ESPN.6.HD.uy`, que anunciaba US Open (22:00–00:00), Laver Cup Review Show (00:00–01:00) y ESPN Knockout; la señal mostraba ESPN Compact Bayern Munich–PSG (22:00–23:00) y PSG–Arsenal (23:00–00:00), como CO1 `ESPN.6.HD.co`, SV1 Centroamérica y Zapping `espn6cl`. `PublicDirect.ac1fca2303c88b6a69359958` (ESPN 7) tenía de primaria UY1 `ESPN.7.HD.uy` (Moto 2 de Gran Bretaña y Japón), mientras la señal daba Wimbledon, como CO1 `ESPN.7.HD.co`, `[ESPN7SS].ESPN.7.uy`, SV1 Chile, Claro Paraguay y Zapping `espn7cl`.
- Ambas pasaron a UY1 el 2026-11-01 por coincidencia de parrilla (15/22 y 18/22), sin comprobar la señal; su guía original del 2026-10-19 era CO1 (`contracts/espn6-lista1-20261019.json`, `contracts/espn7-lista1-20261019.json`). Se restauran CO1 `ESPN.6.HD.co` y `ESPN.7.HD.co`, con SV1 Centroamérica y Claro Paraguay de respaldo.
- El mapeo de Zapping se limita a ESPN y ESPN 2 Chile: ESPN 3 Sur, ESPN 4 América Latina, ESPN 6 y ESPN 7 ya no reciben su nowplaying. Registro: `contracts/espn-epg-20261230.json`; pruebas: `tests/test_espn_epg_20261230.py`.

## Space: guía mi.tv con título original (2026-12-30)

- Pedido del usuario: «Para space puedes usar esa? Pero usar el nombre original? por ejemplo donde dice vengador del futuro = Total Recall», con `https://mi.tv/cl/canales/space-hd`.
- `PublicDirect.7af273823473ac60f6ed4a64` (Space, n.º 69) usa mi.tv `cl/space-hd` (`mitv`). La parrilla de mi.tv coincide con la señal y con CO1 `Space.co`: los 26 tramos del 30-12 04:53 al 01-01 05:30 son los mismos, y a las 23:22 UTC la señal daba la película de 1990 con el bug Space, que mi.tv lista 22:29–00:32. CO1 `Space.co` queda de respaldo (es la guía que tenía hasta ahora).
- Se usa el título original que mi.tv trae en el primer `<span class="sub-title">` de las películas: `El vengador del futuro` → `Total Recall`; `El conjuro` → `The Conjuring`. No se aplica a series: «Hollywood One on One» con «Episodio 45» conserva el nombre del programa. Solo las claves de `MITV_ORIGINAL_TITLE_KEYS` usan ese título; ver la sección siguiente.
- Registro: `contracts/space-mitv-20261230.json`; pruebas: `tests/test_mitv_epg.py`.

## Cinecanal, Golden y HBO Xtreme: mi.tv con título original (2026-12-30)

- Pedido del usuario: «Trata de usar esta misma lógica con lo que sea posible».
- Se revisaron los canales activos no-trial de Lista 1 con ficha en mi.tv (sitemaps de Chile, Argentina, México, Colombia y Perú). Se aceptan solo canales de películas donde mi.tv coincide con la guía publicada en todo su horizonte y no cambia series a un nombre localizado.
- Cinecanal `PublicDirect.fd80dec5e49afad511890000`: mi.tv `cl/cinecanal`; CO1 `Cinecanal.co` de respaldo. 21/21 inicios del horizonte publicado; 14 títulos exactos, 4 aproximados y 3 con otro nombre localizado para la misma película; 43 películas y 1 especial en 4 días. Captura 00:16 UTC: rótulo «Estás viendo El viaje más largo», que mi.tv da como El viaje más largo → The Longest Ride.
- Golden `PublicDirect.2f668b9b183e85d1f177f70d`: mi.tv `cl/golden`; se conserva Claro Paraguay `952481` y se suma CO1 `GOLDEN.HD.co`. 44/44 inicios; cl y ar idénticos (67/67); captura 00:16 UTC con The Northman = «El hombre del norte». 54 películas y 2 especiales.
- HBO Xtreme `PublicDirect.e1bd14954343adc40818b7c7`: mi.tv `cl/max-prime`; se conserva Claro Colombia `820471` y se suma CO1 `HBO.XTREME.co`. 25/25 programas reales (20 exactos, 4 aproximados, 1 con otro nombre para Pitch Black); los 7 bloques de relleno «HBO Xtreme» pasan a películas; cl y ar idénticos (62/62).
- Atrescine `PublicDirect.94621245112ef9180accfb2f`: ya usaba mi.tv `ar/a3cine`; se activa el título original de las películas (p. ej. Desafinado → Off Key). 22/22 inicios y títulos.
- Quedan fuera Star Channel, Universal TV, TNT Series, AXN y Sony Channel (mi.tv localiza series que la guía actual da en su nombre original); FX, DHE y HBO Pop (divergen pasadas 24 h); HBO Latinoamérica (mi.tv parte Harry Potter en episodios); y HBO 2, HBO Plus, TNT América Latina, AMC, TCM, Europa Europa, Warner Channel Panregional y Golden Premiere (parrilla o contenido distinto, o sin datos).
- Registro: `contracts/mitv-titulos-originales-20261230.json`; pruebas: `tests/test_mitv_epg.py`, `tests/test_claro_synopsis.py`.

## AXN: un solo canal (2026-12-31)

- Pedido del usuario: «Fusiona Los AXN (el con menos clones al con mas) Y sacale la coletilla del feed».
- AXN Centro tenía menos clones (6 respaldos) que AXN Andina (17 respaldos y 3 en papelera): se absorbe en AXN Andina. `PublicDirect.a247897d9a490d19fa633661` (n.º 80) sigue como principal y pasa a llamarse **AXN**; conserva su señal (`http://177.234.218.66:8084/play/a07m/index.m3u8`) y su guía (CO1 `AXN.co`, GatoTV `axn_andes` de respaldo).
- `PublicDirect.5a22443a3f672adf92312ddb` (AXN Centro, n.º 81, `trial`) pasa a respaldo con su URL, su guía CO1 y su última medición (puntaje 83,9), y sus 6 copias se trasladan también a `backups[]` de AXN con el nombre visible «AXN». Su fila queda `deleted`, sin `trial`, y sale de Lista 1, que queda con **116 canales**. Todas las copias y la papelera de AXN quedan como «AXN».
- Se sella el layout con origen `chat`, se regeneran presentación, `data/app-layout.json`, listas y números de `backups.json`; se remapean las copias protegidas de AXN Centro a AXN en `contracts/respaldos-protegidos.json` (893). Se quita el absorbido de `EPG_TRIAL_GUIDE_IDS` y de `epg-l2-map.json` (693 entradas).
- Registro: `contracts/axn-fusion-20261231.json`. Pruebas: `tests/test_axn_fusion_20261231.py`, `tests/test_alcatel_lista1.py`, `tests/test_backups_json.py`, `tests/test_respaldos_protegidos.py` y `tests/test_epg_l2_map.py`.

## Golden Edge: mi.tv con título original en vez de UY1 (2026-12-31)

- Pedido del usuario: «Golden edge dice justicier 2 pero dan Dantes Peak». La señal activa (`PublicDirect.d232b1eca5d8562c42007165`, `ALCATEL GOLDEN EDGE MD2 [IP 177.234.218.66]`, `play/a07x`) emitía Dante's Peak a las 18:19, 18:21, 18:22, 18:23 y 18:31 CL (mosca EDGE; a las 18:31, Pierce Brosnan), y a las 18:57 pasó a «Guerra Mundial Z»: 18:58:27 en negro, 19:00:14 con los créditos («Screenplay by Matthew Michael Carnahan and Drew Goddard & Damon Lindelof», hormigas), 19:02 y 19:03 escenas de la película. La guía publicada con UY1 `GOLDEN.EDGE.HD.uy` decía «El Justiciero 2» 18:01–20:10 y no corresponde a la señal.
- Comparación de fuentes: Claro Colombia `claro:colombia:1068913` y mi.tv `cl/golden-edge` (idéntico en cl/ar/mx/pe) coinciden con la señal: «La furia de la montaña» → Dante's Peak 17:05–18:57, «Guerra mundial Z» 18:57–20:58, «Terremoto» 20:58–23:00, «2012» 23:00–01:50 y «07:19» 01:50–03:31. EPGShare CL1 `Canal.Golden.Edge.cl`, MX1 `Canal.Golden.Edge.mx`, PA1 `Canal.Golden.Edge.pa`, la otra variante UY1 `[GOLDEDG].Golden.Edge.uy` y GatoTV `golden_edge` marcan Dante 18:07–20:03 y Guerra 20:03–22:08: van ~1 h atrasados (GatoTV 44/44 con CL1) y no se usan. La comprobación de frontera descartó la hipótesis inicial de CL1: a las 18:58 ya había terminado Dante's Peak.
- Cambio: `PublicDirect.d232b1eca5d8562c42007165` pasa a `mitv / mitv:cl/golden-edge`, con `cl/golden-edge` en `MITV_ORIGINAL_TITLE_KEYS` (título original de las películas) y respaldo Claro Colombia `claro:colombia:1068913`. Se retiran UY1 `GOLDEN.EDGE.HD.uy`, CL1/MX1/PA1 y GatoTV. Las filas en papelera «Golden Edge B» (`PublicDirect.6bd78da2d3dbc61fbd3aa141`) y «Golden Edge ZX» (`PublicDirect.876e0605afb2c221254832b4`) llevan la misma guía.
- Registro: `contracts/golden-edge-epg-20261231.json`; pruebas: `tests/test_claro_synopsis.py` y `tests/test_mitv_epg.py`.

## Feeds únicos sin coletilla (2027-01-01)

- Pedido del usuario: «Revisa los canales, ahora debería haber solo una señal por feed (más sus clones) sácales el nombre del feed. excepto ESPN, esos siguen con más de un feed».
- La app mandó a papelera TNT Argentina, Warner Channel Atlántico Sur, Warner Channel, Universal Premiere, History Atlántico Sur y Love Nature en Español; quedan `deleted` con sus propios respaldos en `backups.json`, sin absorberse.
- Quedan con un solo feed y se renombran: `PublicDirect.ef0023b214fe77f7918ee36f` #62 TNT América Latina → **TNT**; `PublicDirect.de3e91d7c885d797352686e1` #64 Warner Channel Panregional → **Warner Channel**; `PublicDirect.3baff060c4b46b169d34e62e` #74 Universal Premiere +3 → **Universal Premiere**; `PublicDirect.8da65ba545fa9fd2512f9901` #89 History Latinoamérica → **History**.
- No cambian `tvg-id`, número, señal ni guía. Se actualizan `display_name`, número y lista de cada entrada y el `display_name` de todas sus copias y papelera en `backups.json`; se re-sella el layout con `chat` y se regeneran presentación, `data/app-layout.json`, `1.m3u` y `m3u.m3u`.
- Siguen con más de un feed activo HBO (Latinoamérica/Chile), Discovery Channel (Latinoamérica/Chile) y Love Nature (base/4K): conservan la coletilla. ESPN mantiene todos sus feeds por la excepción explícita del usuario.
- Registro: `contracts/renombres-feeds-20270101.json`. Pruebas: `tests/test_renombres_feeds_20270101.py` y `tests/test_alcatel_lista1.py`.


## Títulos originales ampliados, solo en Cine y Series; Sportscenter (2027-01-01)

- Pedido del usuario: «Amplia el mapa a toda la parrilla», «Solo en los de películas y series si» y «haz que Sportscenter nunca diga SportsCenter».
- `data/titulos-originales.json` crece de 22 a 327 entradas (326 claves normalizadas; dos variantes de «Jurassic World» comparten valor). Se armaron con los datasets públicos de IMDb `title.akas.tsv.gz`, `title.basics.tsv.gz` y `title.ratings.tsv.gz` (descargados en Actions) cruzados contra los títulos distintos de los 30 canales activos de Cine y Series (24 Cine, 6 Series; 1.829 bloques, 724 títulos distintos, 717 cruzados con IMDb), con revisión manual de sinopsis, remakes y colisiones. Se conservan las 22 entradas previas verificadas.
- Alcance: `apply_original_movie_titles` cambia solo el `<title>` de canales con grupo Cine o Series en `data/channel-editor-layout.json` (y sus alias `data-app-alias-of`), después de `normalize_epg_title`; el valor del mapa también se muestra en «Xxx Xxx Xxx» («The End of Oak Street» → «The End Of Oak Street»). No toca subtítulos, sinopsis, horas ni canales de otros grupos.
- Quedaron sin mapa 39 títulos con candidato principal distinto y 55 sin candidato de IMDb. Se excluyeron por original en español o identidad no resuelta, entre otros, `Frontera`, `Rojo`, `Vecinos`, `Infelices Para Siempre`, `Corazón De León`, `La Gran Apuesta` (TCM; thriller chino, no `The Big Short`), `El Protector`, `El Libro Del Amor`, `La Piscina`, `Pasión`, `Golpe De Suerte` y `El Derecho A La Felicidad`. Se corrigieron falsos positivos del candidato principal: `La Secta` → `A Sacrifice` (no `Red State`), `Sin Rastro` → `Leave No Trace`, `Los Locos Addams 2` → `The Addams Family 2`, `Destino Final 2` → `Final Destination 2`; `Papá A Cargo` → `The Breadwinner` (2026) se confirmó con su sinopsis.
- `Sportscenter`: `normalize_sportscenter_text` reemplaza «SportsCenter» (cualquier mayúscula) por «Sportscenter» en títulos, subtítulos y sinopsis de toda la EPG; se aplica al construir (`normalize_epg_title`, `normalize_epg_description`, `normalize_caps_in_epg_root`) y al unir fragmentos (`normalize_styled_caps_in_epg`). No cambia nombres de canales, horas ni parrilla.
- Registro: `contracts/titulos-originales-ampliados-20270101.json`; pruebas: `tests/test_titulos_originales.py` y `tests/test_epg_title_caps.py`. El contrato inicial `contracts/titulos-originales-20270101.json` queda como histórico.

## Golden Premiere: mi.tv co/golden-premier-hd con horas de 12 h (2027-01-01)

- Pedido del usuario: «Golden Premiere quedó sin EPG».
- La guía publicada no tenía programas para `PublicDirect.2abd3aff445429e27097a124` (fila 69 de Lista 1). GatoTV `golden_premier` traía 15 filas el 29-12, 15 el 30-12 y 13 el 31-12, pero 0 el 01-01, 02-01 y 03-01; la ficha sin fecha tampoco tiene horarios. EPGShare MX1/CL1/PA1/SV1 solo tenía 10 bloques de `Canal.Golden.Premier.*`, todos con inicio el 31-12; CO1, AR1, UY1 y PT1 no lo traen.
- mi.tv `co/golden-premier-hd` publica 15, 15, 13 y 13 bloques del 01-01 al 04-01. Sus 10 inicios del 31-12 coinciden en UTC con EPGShare (07:02, 08:46, 10:32, 12:22, 14:05, 15:29, 17:39, 19:29, 21:18 y 23:00) y con GatoTV, con títulos equivalentes («Almas gemelas»/Equals, «Los días que no estuve», «Rampart», «La gran explosión»/Big Bang, «El rastreador»/Rastro mortal, «Jobs», «Walt, el soñador»/Walt antes de Mickey, «El gran pequeño», «Qué voy a hacer con mi marido», «Educando a mamá»). El bloque previo de GatoTV de las 05:28 UTC calza con mi.tv («Asaltantes eróticos»/Poon Raider).
- La ficha co usa horas de 12 h (`5:28am`, `12:22pm`, `12:35am`). `epg_sources/mitv.py` acepta 12 h y 24 h y conserva el cruce de medianoche; las claves que ya venían en 24 h no cambian.
- Cambio: `PublicDirect.2abd3aff445429e27097a124` pasa a `mitv` / `mitv:co/golden-premier-hd`, con título original de películas (`co/golden-premier-hd` en `MITV_ORIGINAL_TITLE_KEYS`) y respaldo EPGShare MX1 `Canal.Golden.Premier.mx`. Se retira GatoTV como fuente del canal. `epg-l2-map.json` no se toca; los canales de Lista 2 no cambian.
- Registro: `contracts/golden-premiere-epg-20270101.json`; pruebas: `tests/test_mitv_epg.py`.

## Títulos originales desactivados (2027-01-01)

- Pedido del usuario: «Deshace el nombre original de las películas».
- Se borraron `data/titulos-originales.json` y `tests/test_titulos_originales.py`, se vació `MITV_ORIGINAL_TITLE_KEYS`, se quitaron las llamadas a `apply_original_movie_titles` al construir y al unir fragmentos, y `fetch_mitv_epg` volvió al título localizado (`prefer_original=False`). Los canales mi.tv y el resto de la guía conservan sus fuentes y horarios; solo vuelven los títulos localizados. No reactivar sin pedido nuevo.
- Se mantienen «Xxx Xxx Xxx» y «Sportscenter». Los contratos de títulos originales y las entradas anteriores de este documento quedan como histórico.
