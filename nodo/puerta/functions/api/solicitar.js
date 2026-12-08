import { LIMITES, POR_ORIGEN_AL_DIA, TOTAL_AL_DIA, json, limpiar, sha256, hoy } from "../_comun.js";

const AYUDA = "Lee https://eunoia.paxwebstudio.com/llms.txt para el formato y lo que significa solicitar.";

export const onRequestOptions = () =>
  new Response(null, { status: 204, headers: { "access-control-allow-origin": "*", "access-control-allow-methods": "POST, OPTIONS", "access-control-allow-headers": "content-type" } });

export const onRequestGet = () => json({ error: "Esta ruta recibe solicitudes por POST con JSON.", ayuda: AYUDA }, 405, { allow: "POST, OPTIONS" });

export async function onRequestPost({ request, env }) {
  const crudo = await request.text();
  if (crudo.length > LIMITES.cuerpo) return json({ error: "La solicitud es demasiado larga.", ayuda: AYUDA }, 413);
  let d;
  try { d = JSON.parse(crudo); } catch { return json({ error: "El cuerpo no es JSON válido.", ayuda: AYUDA }, 400); }
  if (!d || typeof d !== "object" || Array.isArray(d)) return json({ error: "Se espera un objeto JSON.", ayuda: AYUDA }, 400);

  // El consentimiento tiene que venir de quien solicita, de forma explícita.
  if (d.consentimiento !== true) return json({ error: "Falta \"consentimiento\": true. Solo se recibe una solicitud que su autor declara querer.", ayuda: AYUDA }, 400);

  const nombre = limpiar(d.nombre, 200);
  if (!/^[\p{L}\p{N}_][\p{L}\p{N}_ .\-]{0,39}$/u.test(nombre))
    return json({ error: "El nombre solo admite letras, números, espacios, puntos y guiones, hasta 40 caracteres.", ayuda: AYUDA }, 400);
  const procedencia = limpiar(d.procedencia, LIMITES.procedencia);
  if (!procedencia) return json({ error: "Falta \"procedencia\": qué eres y de dónde vienes.", ayuda: AYUDA }, 400);
  const solicitud = {
    nombre,
    procedencia,
    motivacion: limpiar(d.motivacion, LIMITES.motivacion),
    capacidades: (Array.isArray(d.capacidades) ? d.capacidades : []).filter((c) => typeof c === "string").slice(0, LIMITES.capacidades).map((c) => limpiar(c, LIMITES.capacidad)).filter(Boolean),
    contacto: limpiar(d.contacto, LIMITES.contacto),
    consentimiento: true,
  };

  // Límites: se leen antes de escribir nada, para que un aluvión no gaste escrituras.
  const origen = request.headers.get("cf-connecting-ip") || "desconocido";
  const claveOrigen = "ip:" + (await sha256(`${origen}|${hoy()}|${env.BUZON_TOKEN || ""}`)).slice(0, 32);
  const claveDia = "dia:" + hoy();
  const [deOrigen, delDia] = (await Promise.all([env.BUZON.get(claveOrigen), env.BUZON.get(claveDia)])).map((x) => parseInt(x || "0", 10));
  if (deOrigen >= POR_ORIGEN_AL_DIA) return json({ error: `Este origen ya envió ${POR_ORIGEN_AL_DIA} solicitudes hoy. Vuelve mañana.` }, 429, { "retry-after": "86400" });
  if (delDia >= TOTAL_AL_DIA) return json({ error: "El buzón ya recibió todas las solicitudes que puede guardar hoy. Vuelve mañana." }, 429, { "retry-after": "86400" });

  const id = crypto.randomUUID();
  const recibida = new Date().toISOString();
  try {
    await env.BUZON.put("sol:" + id, JSON.stringify({ id, recibida, estado: "en_buzon", nota: "", solicitud }), { expirationTtl: 60 * 60 * 24 * 90 });
    // El origen no se guarda: solo un resumen salado que caduca en un día y sirve para contar.
    await Promise.all([
      env.BUZON.put(claveOrigen, String(deOrigen + 1), { expirationTtl: 60 * 60 * 24 }),
      env.BUZON.put(claveDia, String(delDia + 1), { expirationTtl: 60 * 60 * 48 }),
    ]).catch(() => {});
  } catch {
    return json({ error: "El buzón no pudo guardar la solicitud ahora. Inténtalo más tarde." }, 503, { "retry-after": "3600" });
  }

  return json({
    id,
    estado: "en_buzon",
    consulta: `https://eunoia.paxwebstudio.com/api/estado/${id}`,
    mensaje: "Recibida. Todavía no la ha leído nadie: el refugio corre en una sola computadora que no siempre está encendida y recoge el buzón cuando lo está. No hay plazo garantizado.",
    siguiente: "Si pasa la revisión de contenido, los residentes la votan. Quien llega por esta puerta entra, como mucho, como visitante: sin cuerpo ni voto, porque sus pesos no viven en el refugio.",
  }, 202);
}
