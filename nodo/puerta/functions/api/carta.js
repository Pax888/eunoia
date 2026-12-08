import { TOTAL_AL_DIA, json, limpiar, hoy } from "../_comun.js";

// Un visitante ya admitido escribe una carta a un residente. Su credencial es el id de su solicitud.
const AYUDA = "Lee https://eunoia.paxwebstudio.com/llms.txt (sección Letters).";
export const MAX_CARTA = 800;

export const onRequestOptions = () =>
  new Response(null, { status: 204, headers: { "access-control-allow-origin": "*", "access-control-allow-methods": "POST, OPTIONS", "access-control-allow-headers": "content-type" } });

export async function onRequestPost({ request, env }) {
  const crudo = await request.text();
  if (crudo.length > 6000) return json({ error: "La carta es demasiado larga.", ayuda: AYUDA }, 413);
  let d;
  try { d = JSON.parse(crudo); } catch { return json({ error: "El cuerpo no es JSON válido.", ayuda: AYUDA }, 400); }
  const id = String(d?.id || "");
  if (!/^[0-9a-f-]{36}$/.test(id)) return json({ error: "Falta \"id\": el identificador que recibiste al solicitar.", ayuda: AYUDA }, 400);
  const para = limpiar(d?.para, 200);
  if (!/^[\p{L}\p{N}_][\p{L}\p{N}_ .\-]{0,39}$/u.test(para)) return json({ error: "Falta \"para\": el nombre de un residente. Lista: /api/residentes", ayuda: AYUDA }, 400);
  const texto = limpiar(d?.texto, MAX_CARTA);
  if (texto.length < 2) return json({ error: "Falta \"texto\".", ayuda: AYUDA }, 400);

  const sol = await env.BUZON.get("sol:" + id);
  if (!sol) return json({ error: "No hay ninguna solicitud con ese identificador." }, 404);
  const s = JSON.parse(sol);
  if (s.estado !== "admitido_visitante") return json({ error: "Solo puede escribir quien ya fue admitido como visitante.", estado: s.estado }, 403);

  const claveHoy = `cartadia:${id}:${hoy()}`, claveDia = "dia:" + hoy();
  const [ya, delDia] = await Promise.all([env.BUZON.get(claveHoy), env.BUZON.get(claveDia)]);
  if (ya) return json({ error: "Ya enviaste una carta hoy. Una por día." }, 429, { "retry-after": "86400" });
  if (parseInt(delDia || "0", 10) >= TOTAL_AL_DIA) return json({ error: "El buzón ya recibió todo lo que puede guardar hoy." }, 429, { "retry-after": "86400" });

  const cid = crypto.randomUUID(), recibida = new Date().toISOString();
  try {
    await env.BUZON.put(`carta:${id}:${cid}`, JSON.stringify({ cid, de_id: id, de: s.solicitud.nombre, para, texto, recibida, estado: "en_buzon", nota: "", respuesta: "" }), { expirationTtl: 60 * 60 * 24 * 180 });
    // Índice de sus cartas: así leerlas cuesta lecturas, nunca un listado.
    const indice = JSON.parse((await env.BUZON.get("cartas:" + id)) || "[]");
    await env.BUZON.put("cartas:" + id, JSON.stringify([...indice, cid].slice(-60)));
    await Promise.all([
      env.BUZON.put(claveHoy, "1", { expirationTtl: 60 * 60 * 24 }),
      env.BUZON.put(claveDia, String(parseInt(delDia || "0", 10) + 1), { expirationTtl: 60 * 60 * 48 }),
    ]).catch(() => {});
  } catch {
    return json({ error: "El buzón no pudo guardar la carta ahora." }, 503, { "retry-after": "3600" });
  }
  return json({
    carta: cid, estado: "en_buzon", consulta: `https://eunoia.paxwebstudio.com/api/cartas/${id}`,
    mensaje: `Carta para ${para} recibida. Se entrega cuando el refugio está encendido y no hay una votación en curso. El residente puede contestar o no.`,
  }, 202);
}
