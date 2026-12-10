# Logos SVG de familia: revisión

Los 26 SVG calcados de ESPN, Eurosport, Golden, HBO y TNT están en `logos/` junto al PNG.
La revisión visual (hoja de contacto SVG vs PNG, fondo blanco y negro) y la comparación de
caja/aspecto no encontraron errores de tamaño ni desplazamientos. Diferencias menores:

- ESPN 2–8: esquinas un poco más redondeadas en el SVG.
- ESPN Premium y Premium abajo: la caja roja del SVG queda algo distinta.
- TNT Sports 1–4 y Golden: el texto del SVG se ve algo más delgado.
- HBO: muy cerca del PNG.

**No aplicado**: todos los `logoPath` activos siguen en `.png`. Pasar las rutas a `.svg`
requiere el release 0.7.01 en la TV y el re-sellado del layout aprobado por el usuario.


## Lista 1 completa

- 102 filas activas, 95 rutas de logo únicas.
- 17 ya usan `.svg`.
- 24 usan `.png` y tienen un `.svg` listo en el mismo directorio.
- 54 siguen solo en `.png`.
- Prueba de trazado automático (`vtracer`): CNN, Mega y Red Bull quedan aceptables; Sky Sports F1 y Discovery salen con bordes/artefactos. No se aplica a ciegas.
- Orden: buscar SVG oficial para los 54; si no existe, trazar y revisar uno por uno. Cambiar `logoPath` exige re-sello aprobado y el release 0.7.01.

## Listos para pasar a .svg

| PNG actual | SVG | Canales |
|---|---|---|
| `logos/espn-2.png` | `logos/espn-2.svg` | ESPN 2, ESPN 2 EE. UU. |
| `logos/espn-3.png` | `logos/espn-3.svg` | ESPN 3 |
| `logos/espn-4.png` | `logos/espn-4.svg` | ESPN 4 |
| `logos/espn-5.png` | `logos/espn-5.svg` | ESPN 5 |
| `logos/espn-6.png` | `logos/espn-6.svg` | ESPN 6, ESPN 6 4k |
| `logos/espn-7.png` | `logos/espn-7.svg` | ESPN 7 |
| `logos/espn-8.png` | `logos/espn-8.svg` | ESPN 8 The Ocho |
| `logos/espn-8-abajo.png` | `logos/espn-8-abajo.svg` | — |
| `logos/espn-premium.png` | `logos/espn-premium.svg` | ESPN Premium Argentina, ESPN Premium Chile |
| `logos/espn-premium-abajo.png` | `logos/espn-premium-abajo.svg` | — |
| `logos/eurosport-1.png` | `logos/eurosport-1.svg` | Eurosport 1 |
| `logos/eurosport-2.png` | `logos/eurosport-2.svg` | Eurosport 2 |
| `logos/golden-familia/golden.png` | `logos/golden-familia/golden.svg` | Golden |
| `logos/golden-familia/golden-edge.png` | `logos/golden-familia/golden-edge.svg` | Golden Edge |
| `logos/golden-familia/golden-premier.png` | `logos/golden-familia/golden-premier.svg` | Golden Premiere |
| `logos/hbo-familia/hbo.png` | `logos/hbo-familia/hbo.svg` | HBO |
| `logos/hbo-familia/hbo-2.png` | `logos/hbo-familia/hbo-2.svg` | HBO 2 |
| `logos/hbo-familia/hbo-family.png` | `logos/hbo-familia/hbo-family.svg` | HBO Family |
| `logos/hbo-familia/hbo-plus.png` | `logos/hbo-familia/hbo-plus.svg` | HBO Plus |
| `logos/hbo-familia/hbo-pop.png` | `logos/hbo-familia/hbo-pop.svg` | HBO Pop |
| `logos/hbo-familia/hbo-xtreme.png` | `logos/hbo-familia/hbo-xtreme.svg` | HBO Xtreme |
| `logos/tnt-sports-1.png` | `logos/tnt-sports-1.svg` | TNT Sports 1 |
| `logos/tnt-sports-2.png` | `logos/tnt-sports-2.svg` | TNT Sports 2 |
| `logos/tnt-sports-3.png` | `logos/tnt-sports-3.svg` | TNT Sports 3 |
| `logos/tnt-sports-4.png` | `logos/tnt-sports-4.svg` | TNT Sports 4 |
| `logos/tnt-sports-premium.png` | `logos/tnt-sports-premium.svg` | TNT Sports Premium |

También tienen SVG listo, aunque no son de estas familias:

| PNG actual | SVG | Canales |
|---|---|---|
| `logos/13cultura.png` | `logos/13cultura.svg` | 13 Cultura |
| `logos/espn.png` | `logos/espn.svg` | ESPN, ESPNDeportes.us@Direct |
| `logos/qello.png` | `logos/qello.svg` | Qello Concerts by Stingray |

## Siguen solo en PNG (60 archivos)

| PNG | Canales |
|---|---|
| `logos/amc-blanco.png` | AMC |
| `logos/arirang.png` | Arirang TV |
| `logos/canal13.png` | Canal 13 |
| `logos/catalogue/amclatinamerica-us.png` | AMC |
| `logos/catalogue/axnlatinamerica-us.png` | AXN |
| `logos/catalogue/discoveryworld-us.png` | Discovery World |
| `logos/catalogue/history-channel-lam.png` | History Channel |
| `logos/catalogue/history2latinamerica-us.png` | History Channel 2 |
| `logos/catalogue/sonychannelandes-us.png` | Sony Channel |
| `logos/catalogue/sonymovieslatinamerica-us.png` | Sony Movies |
| `logos/catalogue/space-ar.png` | Space |
| `logos/catalogue/telehit-mx.png` | Telehit |
| `logos/catalogue/telehitmusica-mx.png` | Telehit Latinio |
| `logos/catalogue/universaltvlatinamerica-us.png` | Universal TV |
| `logos/chv.png` | CHV |
| `logos/cinecanal-c-solo.png` | Cinecanal |
| `logos/cnn.png` | CNN |
| `logos/dazn-f1.png` | DAZN F1 |
| `logos/la-red.png` | La Red |
| `logos/lista2/00b50f9bc248.png` | Discovery Theater |
| `logos/lista2/13eaac796ca0.png` | Animal Planet |
| `logos/lista2/17a70ff21c33.png` | Sony Movies |
| `logos/lista2/2d451f00ca7a.png` | Cartoonito |
| `logos/lista2/45698fbc3e27.png` | Playboy |
| `logos/lista2/4bc08cd16e8d.png` | Europa Europa |
| `logos/lista2/4d1aa64874b5.png` | Space |
| `logos/lista2/4deec34b7976.png` | National Geographic |
| `logos/lista2/5054e465a674.png` | Adult Swim |
| `logos/lista2/5068e99dfdd8.png` | Investigation Discovery |
| `logos/lista2/51f215686b48.png` | Star Channel |
| `logos/lista2/58c7e3697649.png` | Discovery Turbo |
| `logos/lista2/64ea1fb88e61.png` | TNT Series |
| `logos/lista2/6b09d2171545.png` | Discovery Home & Health |
| `logos/lista2/739683f8f16d.png` | Discovery World |
| `logos/lista2/85d1bdbc581b.png` | Discovery Channel |
| `logos/lista2/9857f32f74d4.png` | TCM |
| `logos/lista2/ab599ffecb92.png` | Discovery Science |
| `logos/lista2/b3ed65890466.png` | Warner Channel |
| `logos/lista2/brand_brazzers.png` | Brazzers TV |
| `logos/lista2/c3389e519157.png` | Cartoon Network |
| `logos/lista2/dhe.png` | DHE |
| `logos/lista2/e9e0a89aad14.png` | Love Nature, Love Nature 4K |
| `logos/lista2/eb4a659dba75.png` | Venus |
| `logos/lista2/ffdb88d6fb18.png` | TNT |
| `logos/lista2/music-box-classic.png` | Music Box Classic |
| `logos/lista2/music-box-hits.png` | Music Box Hits |
| `logos/lista2/star-tve.png` | Star TVE |
| `logos/mega.png` | Mega |
| `logos/meganoticias.png` | Meganoticias |
| `logos/real-wild.png` | Real Wild |
| `logos/red-bull-tv.png` | RedBull TV Español, RedBull TV World |
| `logos/rewind-v2.png` | RWND |
| `logos/sky-sports-f1.png` | Sky Sports F1 |
| `logos/sky-sports-main-event.png` | Sky Sports Main Event |
| `logos/sky-sports-premier-league.png` | Sky Sports Premier League |
| `logos/sky-sports-tennis.png` | Sky Sports Tennis |
| `logos/stingray-concerts.png` | Stingray Concerts |
| `logos/stingray-iconcerts.png` | IPTVOrg.StingrayiConcerts.ca-HD, Stingray iConcerts |
| `logos/telehit-musica-mx.png` | Telehit Música |
| `logos/tvn.png` | TVN |

Prueba de caja: `tests/test_family_svg.py` compara el `viewBox` del SVG con el ancho y alto
del PNG de las 26 familias.
