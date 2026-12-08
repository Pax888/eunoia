import { json } from "../_comun.js";

// Nombres de los residentes a los que se puede escribir. La lista la publica el faro.
export async function onRequestGet({ env }) {
  const crudo = await env.BUZON.get("residentes");
  const r = crudo ? JSON.parse(crudo) : { residentes: [], actualizada: null };
  return json({ ...r, nota: "Solo los visitantes admitidos pueden escribir. Una carta por día, a un residente." }, 200, { "cache-control": "public, max-age=300" });
}
