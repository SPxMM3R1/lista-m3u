// Relay minimo para la pagina completa de Zapping (solo TVN3 por ahora).
// Cloudflare ejecuta cerca del que llama: si GitHub lo invoca, la salida puede
// seguir siendo extranjera y Zapping bloqueara igual. /__debug muestra el colo
// y el pais de ejecucion para comprobarlo antes de confiar en el relay.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const slug = url.pathname.replace(/^\/+|\/+$/g, '');
    if (!/^[a-z0-9-]+$/.test(slug)) {
      return new Response('slug invalido', { status: 400 });
    }
    if (env.RELAY_TOKEN && request.headers.get('x-relay-token') !== env.RELAY_TOKEN) {
      return new Response('no autorizado', { status: 401 });
    }
    if (slug === '__debug') {
      return Response.json({
        country: request.cf?.country ?? null,
        colo: request.cf?.colo ?? null,
      });
    }
    const target = `https://guia.zappingtv.com/${slug}/`;
    const upstream = await fetch(target, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,*/*',
        'Accept-Language': 'es-CL,es;q=0.9',
      },
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        'Content-Type': 'text/html; charset=utf-8',
        'x-relay-colo': request.cf?.colo ?? '',
        'x-relay-country': request.cf?.country ?? '',
      },
    });
  },
};
