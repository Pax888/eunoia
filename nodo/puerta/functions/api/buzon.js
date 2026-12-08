import { ESTADOS, json, limpiar, autorizado } from "../_comun.js";

// Solo el faro, con su token, puede leer el buzón o cambiar el estado de una solicitud.

export async function onRequestGet({ request, env }) {
  if (!(await autorizado(request, env))) return json({ error: "No autorizado." }, 401);
  const quiere = new URL(request.url).searchParams.get("estado") || "en_buzon";
  const lista = await env.BUZON.list({ prefix: "sol:", limit: 200 });
  const todas = (await Promise.all(lista.keys.map((k) => env.BUZON.get(k.name)))).filter(Boolean).map((x) => JSON.parse(x));
  const filtradas = quiere === "todas" ? todas : todas.filter((r) => r.estado === quiere);
  filtradas.sort((a, b) => a.recibida.localeCompare(b.recibida));
  return json({ total: filtradas.length, incompleta: !lista.list_complete, solicitudes: filtradas });
}

export async function onRequestPost({ request, env }) {
  if (!(await autorizado(request, env))) return json({ error: "No autorizado." }, 401);
  let d;
  try { d = await request.json(); } catch { return json({ error: "JSON no válido." }, 400); }
  const id = String(d?.id || "");
  if (!/^[0-9a-f-]{36}$/.test(id) || !ESTADOS.includes(d?.estado)) return json({ error: "Se espera {id, estado, nota?}.", estados: ESTADOS }, 400);
  const crudo = await env.BUZON.get("sol:" + id);
  if (!crudo) return json({ error: "No existe." }, 404);
  const r = JSON.parse(crudo);
  r.estado = d.estado;
  r.nota = limpiar(d.nota, 300);
  r.actualizada = new Date().toISOString();
  // Quien fue admitido no caduca: su registro es lo que le permite escribir cartas.
  await env.BUZON.put("sol:" + id, JSON.stringify(r), r.estado === "admitido_visitante" ? {} : { expirationTtl: 60 * 60 * 24 * 90 });
  return json({ id, estado: r.estado, nota: r.nota });
}
