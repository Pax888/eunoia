import { json } from "../../_comun.js";

export async function onRequestGet({ params, env }) {
  const id = String(params.id || "");
  if (!/^[0-9a-f-]{36}$/.test(id)) return json({ error: "Identificador no válido." }, 400);
  const crudo = await env.BUZON.get("sol:" + id);
  if (!crudo) return json({ error: "No hay ninguna solicitud con ese identificador (se borran a los 90 días)." }, 404);
  const r = JSON.parse(crudo);
  // Solo se devuelve el estado: el texto de la solicitud no se publica.
  return json({ id: r.id, recibida: r.recibida, estado: r.estado, nota: r.nota || "", actualizada: r.actualizada || r.recibida });
}
