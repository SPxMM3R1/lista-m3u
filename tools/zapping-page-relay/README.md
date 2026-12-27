# Relay de la página de Zapping (prueba, solo TVN3)

La página completa de `guia.zappingtv.com` responde solo desde Chile (107
programas hoy+mañana) y da 502 a los runners de GitHub; el bloqueo es por IP
de origen, no por headers (probado: `X-Forwarded-For` no mueve nada).

Este Worker reenvía solo `guia.zappingtv.com/tvn3/` (1 pedido por corrida de
EPG). El riesgo conocido: Cloudflare ejecuta cerca de quien llama, así que
invocado desde GitHub puede salir por un colo extranjero y ser bloqueado
igual. **Hay que medirlo antes de confiar**: el workflow manual
`zapping-relay-test.yml` consulta `/__debug` desde Actions y muestra el país
y colo de ejecución.

## Despliegue (una vez, con tu cuenta Cloudflare)

```bash
cd tools/zapping-page-relay
npx wrangler login
npx wrangler secret put RELAY_TOKEN   # opcional pero recomendado
npx wrangler deploy
```

Queda una URL `https://lista-m3u-zapping-relay.<tu-subdominio>.workers.dev`.

## Prueba desde GitHub

Actions → `zapping-relay-test` → *Run workflow* con la URL del Worker (y el
token si lo pusiste). Si `country` es `CL` y devuelve items, el relay sirve;
si es otro país o 502, no sirve y se borra el Worker sin tocar producción.

## Activación en el runner (solo tras probar que sale CL)

Variable de repo (Settings → Secrets and variables → Actions → Variables):

- `ZAPPING_PAGE_RELAY_URL` = URL del Worker
- `ZAPPING_PAGE_RELAY_TOKEN` = el mismo token (si lo usaste)

Con eso, `fetch_zapping_page_bytes` intenta primero el relay **solo para el
slug `tvn3`**; si falla, sigue el flujo actual (directo → frontales → `nowplaying`).
Sin las variables, el runner se comporta exactamente como hoy.
