import { json, limpiar, autorizado } from "../_comun.js";

// Solo el faro: recoge cartas pendientes, publica respuestas y la lista de residentes.
const ESTADOS_CARTA = ["en_buzon", "recogida", "no_entregada", "respondida", "sin_respuesta"];

export async function onRequestGet({ request, env }) {
  if (!(await autorizado(request, env))) return json({ error: "No autorizado." }, 401);
  const lista = await env.BUZON.list({ prefix: "carta:", limit: 200 });
  const cartas = (await Promise.all(lista.keys.map(async (k) => { const v = await env.BUZON.get(k.name); return v ? { clave: k.name, ...JSON.parse(v) } : null; })))
    .filter((c) => c && c.estado === "en_buzon").sort((a, b) => a.recibida.localeCompare(b.recibida));
  return json({ total: cartas.length, incompleta: !lista.list_complete, cartas });
}

export async function onRequestPost({ request, env }) {
  if (!(await autorizado(request, env))) return json({ error: "No autorizado." }, 401);
  let d;
  try { d = await request.json(); } catch { return json({ error: "JSON no válido." }, 400); }
  if (Array.isArray(d?.residentes)) {
    const nombres = d.residentes.filter((n) => typeof n === "string").map((n) => limpiar(n, 40)).filter(Boolean).slice(0, 100);
    const nuevo = JSON.stringify(nombres), actual = await env.BUZON.get("residentes");
    if (!actual || JSON.stringify(JSON.parse(actual).residentes) !== nuevo)
      await env.BUZON.put("residentes", JSON.stringify({ residentes: nombres, actualizada: new Date().toISOString() }));
    return json({ residentes: nombres.length });
  }
  const clave = String(d?.clave || "");
  if (!/^carta:[0-9a-f-]{36}:[0-9a-f-]{36}$/.test(clave) || !ESTADOS_CARTA.includes(d?.estado)) return json({ error: "Se espera {clave, estado, nota?, respuesta?} o {residentes:[...]}.", estados: ESTADOS_CARTA }, 400);
  const crudo = await env.BUZON.get(clave);
  if (!crudo) return json({ error: "No existe." }, 404);
  const c = JSON.parse(crudo);
  c.estado = d.estado; c.nota = limpiar(d.nota, 300); c.respuesta = limpiar(d.respuesta, 600); c.respondida = new Date().toISOString();
  await env.BUZON.put(clave, JSON.stringify(c), { expirationTtl: 60 * 60 * 24 * 180 });
  return json({ clave, estado: c.estado });
}
