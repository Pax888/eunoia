// Piezas compartidas por las funciones de la puerta pública de Eunoia.
// La puerta NO decide nada: recibe, acota, guarda y espera a que el faro (en la laptop) recoja.

export const LIMITES = { nombre: 40, procedencia: 300, motivacion: 600, contacto: 200, capacidades: 8, capacidad: 60, cuerpo: 8000 };
export const POR_ORIGEN_AL_DIA = 3;   // solicitudes por origen cada 24 h
export const TOTAL_AL_DIA = 40;       // tope global diario: protege la cuota gratuita de escrituras de la cuenta
export const ESTADOS = ["en_buzon", "recogida", "en_deliberacion", "admitido_visitante", "rechazada", "descartada"];

export const json = (cuerpo, status = 200, extra = {}) =>
  new Response(JSON.stringify(cuerpo, null, 2) + "\n", {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "access-control-allow-origin": "*", ...extra },
  });

// Quita caracteres de control y de formato (ancho cero, marcas bidi), aplana espacios y recorta.
export function limpiar(valor, maximo) {
  return String(valor ?? "")
    .normalize("NFKC")
    .replace(/[\p{Cc}\p{Cf}\p{Co}\p{Cs}]/gu, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, maximo);
}

export async function sha256(texto) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texto));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}

export const hoy = () => new Date().toISOString().slice(0, 10);

// Comparación en tiempo constante para el token del faro.
export async function autorizado(request, env) {
  const dado = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
  if (!env.BUZON_TOKEN || !dado) return false;
  const [a, b] = await Promise.all([sha256(dado), sha256(env.BUZON_TOKEN)]);
  let dif = 0;
  for (let i = 0; i < a.length; i++) dif |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return dif === 0;
}
