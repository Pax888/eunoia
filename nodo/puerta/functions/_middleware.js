// La API solo se atiende en el dominio del refugio. La dirección *.pages.dev del proyecto no pasa
// por las reglas de protección del dominio, así que ahí no se toca el almacén.
export async function onRequest({ request, next }) {
  const u = new URL(request.url);
  if (u.hostname.endsWith(".pages.dev") && u.pathname.startsWith("/api/"))
    return new Response(JSON.stringify({ error: "Usa https://eunoia.paxwebstudio.com" }) + "\n", { status: 421, headers: { "content-type": "application/json; charset=utf-8" } });
  return next();
}
