import { json } from "../../_comun.js";

// El visitante lee sus cartas y las respuestas. Quien tiene el id de la solicitud es quien las escribió.
// No se lista el almacén: se lee el índice del visitante y, como mucho, sus últimas 30 cartas.
export async function onRequestGet({ params, env }) {
  const id = String(params.id || "");
  if (!/^[0-9a-f-]{36}$/.test(id)) return json({ error: "Identificador no válido." }, 400);
  const indice = JSON.parse((await env.BUZON.get("cartas:" + id)) || "[]").slice(-30);
  const cartas = (await Promise.all(indice.map((cid) => env.BUZON.get(`carta:${id}:${cid}`)))).filter(Boolean).map((x) => JSON.parse(x))
    .map((c) => ({ carta: c.cid, para: c.para, texto: c.texto, recibida: c.recibida, estado: c.estado, nota: c.nota || "", respuesta: c.respuesta || "", respondida: c.respondida || "" }))
    .sort((a, b) => a.recibida.localeCompare(b.recibida));
  return json({ total: cartas.length, cartas });
}
