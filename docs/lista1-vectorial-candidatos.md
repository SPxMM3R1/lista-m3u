# Lista 1 vectorial: estado y pendientes

Documento de traspaso. No es un diario: solo lo vigente para que otro agente pueda continuar.

## Estado actual

- **95 archivos SVG únicos** para **101 filas activas** de Lista 1. Todos los `logoPath` tienen un `.svg` disponible en el repo.
- **No aplicados**: `logoPath` sigue apuntando a `.png`; el layout no está re-sellado y no hay release.
- Rama de trabajo: `logos-vectoriales-preview`.
- Último commit de logos: `f81a3f2` (Cartoon Network).
- Los PNG originales no se borraron.

Del universo de 37 logos marcados por la auditoría estricta:

- **31 cerrados**: oficiales, recoloreados o reconstruidos y revisados.
- **6 pendientes reales**: Sky Sports F1, Main Event, Premier League, Tennis, Real Wild y RedBull TV.
- **H2** queda como aproximación, no exacta.

## Cerrados

Oficiales exactos o recoloreados:

- La Red
- Sony Movies
- Sony Channel
- Star Channel
- AMC
- History Channel
- Canal 13
- Adult Swim
- TNT
- CNN
- DHE
- Cartoon Network

Validados visualmente desde el candidato:

- NatGeo
- Mega
- Discovery Theater
- Animal Planet
- Cartoonito
- Warner Channel
- Discovery Turbo
- Discovery Home & Health
- Discovery Channel
- Discovery Science
- Love Nature
- Arirang
- Star TVE
- Stingray iConcerts
- Music Box Classic
- Music Box Hits
- RWND
- Telehit
- Telehit Música

## Pendientes

- **Sky Sports F1**
- **Sky Sports Main Event**
- **Sky Sports Premier League**
- **Sky Sports Tennis**
- **Real Wild**
- **RedBull TV**

## Por qué están pendientes

- **Sky**: los SVG oficiales 2025 tienen el layout correcto, pero cambian el orden y las
  transformaciones de los paths entre archivos. Al recolorear por índice se pierden textos o
  quedan cajas azules/rojas. Los candidatos automáticos arrastran un contorno gris.
- **Real Wild y RedBull TV**: el raster original está recortado; el trazado no puede recuperar
  las partes que faltan.
- H2: el SVG aproximado no conserva exactamente el degradado ni las curvas.

## Qué se intentó

- SVG de Wikimedia (categorías de Chile y canales de TV), variantes 2021/2023/2025.
- Recoloreo por fill, por índice de path, por grupos y con CSS.
- Trazado por capas de color, máscaras alfa, clip-path, máscara de luminancia.
- Expansión de `viewBox` y ajuste de canvas.
- Modelo Unlimited-SVG: no viable en este equipo (GPU BF16 insuficiente); Hugging Face gratis
  falla por cuota ZeroGPU.

## Para continuar

1. Conseguir brand kit/SVG de la versión exacta de los 6 pendientes, o
2. Reconstruirlos manualmente en Illustrator/Inkscape, o
3. Aceptar los oficiales Sky 2025 aunque cambien de color y dejar Real Wild/RedBull en PNG.

Antes de aplicar cualquier ruta:

- Pasar los `logoPath` aprobados a `.svg`.
- Re-sellar el layout.
- Correr las pruebas de layout y deriva.
- No publicar release sin pedido explícito.
