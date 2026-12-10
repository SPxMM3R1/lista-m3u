# Lista 1 vectorial: candidatos

54 SVG generados para los logos que solo estaban en PNG. **No aplicados**: `logoPath` sigue
en `.png` y el layout no está re-sellado. Las hojas de comparación están en el chat.

- **53** candidatos quedaron aceptables.
- Universal, La Red, TVN y DHE se reemplazaron por SVG oficiales.
- Los cuatro Sky se revisaron contra su PNG: las cajas blancas son parte del logo, no un fondo.
- **H2 no se acepta**: el trazado cambió el H dorado y el 2 rojo por rojos oscuros. Queda en PNG hasta tener un SVG oficial o una reconstrucción exacta.

## Correcciones aplicadas

- `logos/catalogue/universaltvlatinamerica-us.svg`: SVG oficial de Universal TV.
- `logos/la-red.svg`: SVG oficial de La Red 2021.
- `logos/tvn.svg`: SVG oficial de TVN.
- `logos/lista2/dhe.svg`: SVG oficial recoloreado al azul del PNG.

## Candidatos aceptables

- `logos/amc-blanco.png`
- `logos/arirang.png`
- `logos/canal13.png`
- `logos/catalogue/axnlatinamerica-us.png`
- `logos/catalogue/history-channel-lam.png`
- `logos/catalogue/sonychannelandes-us.png`
- `logos/catalogue/sonymovieslatinamerica-us.png`
- `logos/catalogue/telehit-mx.png`
- `logos/chv.png`
- `logos/cinecanal-c-solo.png`
- `logos/cnn.png`
- `logos/dazn-f1.png`
- `logos/lista2/00b50f9bc248.png`
- `logos/lista2/13eaac796ca0.png`
- `logos/lista2/2d451f00ca7a.png`
- `logos/lista2/45698fbc3e27.png`
- `logos/lista2/4bc08cd16e8d.png`
- `logos/lista2/4d1aa64874b5.png`
- `logos/lista2/4deec34b7976.png`
- `logos/lista2/5054e465a674.png`
- `logos/lista2/5068e99dfdd8.png`
- `logos/lista2/51f215686b48.png`
- `logos/lista2/58c7e3697649.png`
- `logos/lista2/64ea1fb88e61.png`
- `logos/lista2/6b09d2171545.png`
- `logos/lista2/739683f8f16d.png`
- `logos/lista2/85d1bdbc581b.png`
- `logos/lista2/9857f32f74d4.png`
- `logos/lista2/ab599ffecb92.png`
- `logos/lista2/b3ed65890466.png`
- `logos/lista2/brand_brazzers.png`
- `logos/lista2/c3389e519157.png`
- `logos/lista2/e9e0a89aad14.png`
- `logos/lista2/eb4a659dba75.png`
- `logos/lista2/ffdb88d6fb18.png`
- `logos/lista2/music-box-classic.png`
- `logos/lista2/music-box-hits.png`
- `logos/lista2/star-tve.png`
- `logos/mega.png`
- `logos/meganoticias.png`
- `logos/real-wild.png`
- `logos/red-bull-tv.png`
- `logos/rewind-v2.png`
- `logos/stingray-iconcerts.png`
- `logos/telehit-musica-mx.png`

Aprobar implica: pasar los `logoPath` aceptados a `.svg`, re-sellar el layout y correr las
pruebas. Los 8 de «Para corregir» se quedan en PNG hasta tener una versión limpia.

## Auditoría estricta (render nativo)

Se renderizó cada SVG a su tamaño nativo y se comparó con el PNG sobre blanco y negro (MAE + IoU de alfa). Con umbral estricto (MAE > 2 o IoU < 0,95):

- **16 pasan** el umbral automático.
- **37 requieren corrección** antes de aprobar.
- H2 queda fuera por colores (ya retirado).

Fallos claros: La Red (recorte/forma), Sky F1/Main Event/Premier/Tennis (caja/contorno), AMC (borde blanco), DHE (escala/recorte), Star Channel (estrella/recorte), Real Wild (recorte), History Channel (H sin degradado), Star TVE (recorte), Adult Swim/TNT (borde).

Los 16 que pasan no se declaran aprobados hasta la revisión visual final del usuario.
