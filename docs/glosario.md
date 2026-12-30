# Glosario mínimo

Términos que se usan en `ESTADO.md`, `AGENTS.md` y la operación diaria, definidos en un solo
lugar. Si un término no está acá, se busca en el doc del tema antes de asumir.

- **ZX / Z / IXP**: marcas de origen de señales espejo de paneles que llevaban el nombre pegado
  («ZXTelehit»). Por pedido del usuario entraron tras su canal base en Lista 1 (2026-12-06); al
  revisión posterior la mayoría volvió a `backups.json` como respaldos. Detalle y lista actual:
  `docs/decisiones-por-canal.md` § «Señales ZX, Z e IXP en Lista 1».
- **Bases Z**: Animal Planet, Cartoonito, Discovery Home & Health y TCM. Son los canales base
  dados de alta en Lista 1 porque las señales «Z …» de Lista 2 eran el mismo feed e identidad
  de catálogo; los Z duplicados salieron de Lista 2. Que una señal se llame «Z …» no la hace
  «Zona TV Plus» (esa no es señal Z).
- **Panel**: servidor o lista IPTV de un proveedor no oficial (inventario de hosts). Las
  «señales nuevas de paneles» son filas directas candidatas que viven en
  `data/lista2-nuevas.m3u` hasta su publicación como canal o respaldo.
- **es2**: feed EPG de respaldo español (`oscarbc96.github.io/epg-spain`, Movistar/Orange).
  Muerto desde 2026-11-06 (sin programas futuros): sigue configurado para DAZN F1 y Eurosport
  pero no aporta. Un feed así cuenta como fuente fallida, no como guía vacía aceptable.
- **Clon**: señal con el mismo contenido que otra, confirmado por fotograma simultáneo y audio
  correlacionado ≥0,6 (dos pasadas). Nunca se declara clon por el nombre o la URL.
- **Papelera** tiene dos sentidos según el contexto:
  - En el layout/la app: filas marcadas borradas (`state=deleted`) que la app no muestra; la
    papelera de la app deja pedidos `trash`/`promote-backup` en `data/app-requests/`.
  - En `backups.json`: `papelera` **del canal** = copias que la app no prueba (7 días sin
    señal, o fuera de la regla ESPN), pero la medición diaria sí sigue probando; vuelven a
    `backups[]` el día que abren (y cumplen la regla, en un ESPN).
- **Principal / respaldo**: la principal es la señal que la app abre primero (su URL manda vía
  layout o `stream-overrides.json`, conservando siempre el mismo `tvg-id`); los respaldos se
  prueban en orden si falla. Quién es quién lo decide la medición diaria por puntaje (ver
  `docs/respaldos.md`), salvo canal con `orden_fijo: true` o principal elegida a mano en la app.
- **5.1 (`audio_51` / `audio_channels`)**: el bono de +5 del ranking lo da cualquier pista de audio
  con 6 o más canales (`audio_51`), en cualquier idioma; `audio_channels` sigue siendo el de la
  primera pista y solo sirve de respaldo para mediciones viejas. Ver `docs/respaldos.md`.
- **Candidata** (campo legado): copia que había ganado claro (+10) a la principal en una medición;
  desde 2026-12-30 la principal se elige por puntaje esperado con margen de evidencia (y, si la
  diferencia es chica, se remide cara a cara en la misma corrida; ver `docs/respaldos.md`). El
  campo viejo se limpia al ordenar. Ya no se guarda.
- **Evidencia / cerca**: en el ranking, la diferencia entre puntajes se compara con la
  incertidumbre de las muestras (`evidence_margin`). Si el aspirante no alcanza el margen o lo
  supera por ≤3 puntos, la corrida lo remide cara a cara; el informe de auditoría lo llama
  «cerca». Una copia con estabilidad <60 no puede aspirar a principal.
- **Trial**: fila publicada pero fuera del mantenimiento, de la EPG y de la compuerta EPG
  (salvo override explícito). Es un estado editorial, no garantía de guía ni de logo.
- **Release `datos`**: release fijo de GitHub donde viven la guía y el catálogo publicados
  (`epg.xml`, `epg-2.xml`, `channel-catalog.m3u`, estado de guía). En el checkout hay copias
  stale en limpieza: no editarlas ni commitearlas (ver `docs/recetas.md`).
- **Roberto** (en `ESTADO.md` de VibeM3U): el usuario. Así lo nombran sus propios reportes en
  los issues #107/#109 (resolución sin tope y descargas colgadas); no es un integrante más del
  equipo.
- **95 SVG / 101 filas** (logos): en la rama `logos-vectoriales-preview` hay 95 archivos SVG
  únicos disponibles en `logos/` para 101 filas activas de Lista 1, con 31 de 37 logos auditados
  cerrados. **Nada de eso está aplicado**: el layout publicado sigue apuntando mayormente a PNG
  (84 PNG, 17 SVG publicados y 1 fila sin `logoPath` en `app-layout.json`: TVE Internacional),
  sin re-sello ni release. Estado vivo: `docs/lista1-vectorial-candidatos.md`.
- **Pantallas / Pulso**: nombres del selector «Fuentes y calidades» de la app —calidades como
  contornos anidados y señales directas como barras, respectivamente—. Definición visual
  completa en `DISENO.md` de VibeM3U.
