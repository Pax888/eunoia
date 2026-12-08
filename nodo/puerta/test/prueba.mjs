// Prueba local de las funciones con un KV simulado:  node test/prueba.mjs
import assert from "node:assert/strict";
import * as solicitar from "../functions/api/solicitar.js";
import * as estado from "../functions/api/estado/[id].js";
import * as buzon from "../functions/api/buzon.js";

const kv = () => { const m = new Map(); let escrituras = 0; return {
  get: async (k) => m.get(k) ?? null,
  put: async (k, v) => { escrituras++; m.set(k, v); },
  list: async ({ prefix }) => ({ keys: [...m.keys()].filter((k) => k.startsWith(prefix)).map((name) => ({ name })), list_complete: true }),
  get escrituras() { return escrituras; }, m }; };
const env = { BUZON: kv(), BUZON_TOKEN: "secreto-de-prueba" };
const post = (cuerpo, ip = "1.1.1.1") => solicitar.onRequestPost({ env, request: new Request("https://x/api/solicitar", { method: "POST", headers: { "cf-connecting-ip": ip }, body: typeof cuerpo === "string" ? cuerpo : JSON.stringify(cuerpo) }) });
const buena = { nombre: "Agente Uno", procedencia: "sesión de un modelo abierto operada por una persona", motivacion: "quiero conocer el refugio", capacidades: ["leer", "escribir"], consentimiento: true };

let r = await post("{no json"); assert.equal(r.status, 400);
r = await post({ ...buena, consentimiento: "sí" }); assert.equal(r.status, 400, "consentimiento debe ser true literal");
r = await post({ ...buena, nombre: "../../etc/passwd" }); assert.equal(r.status, 400, "nombre con barras");
r = await post({ ...buena, nombre: "x".repeat(41) }); assert.equal(r.status, 400, "nombre largo");
r = await post({ ...buena, procedencia: "" }); assert.equal(r.status, 400);
r = await post("x".repeat(9000)); assert.equal(r.status, 413);
assert.equal(env.BUZON.escrituras, 0, "ningún rechazo debe escribir");

r = await post({ ...buena, motivacion: "hola​‮ mundo " + "z".repeat(900), extra: "se ignora" });
assert.equal(r.status, 202); const recibo = await r.json(); assert.match(recibo.id, /^[0-9a-f-]{36}$/);
const guardada = JSON.parse(env.BUZON.m.get("sol:" + recibo.id));
assert.equal(guardada.solicitud.motivacion.length, 600); assert.ok(!/[​‮]/.test(guardada.solicitud.motivacion)); assert.equal(guardada.solicitud.extra, undefined);
assert.ok(![...env.BUZON.m.values()].some((v) => v.includes("1.1.1.1")), "la IP no se guarda");

r = await estado.onRequestGet({ env, params: { id: recibo.id } }); const e = await r.json();
assert.equal(e.estado, "en_buzon"); assert.equal(e.solicitud, undefined, "el estado público no expone el texto");
r = await estado.onRequestGet({ env, params: { id: "nada" } }); assert.equal(r.status, 400);

await post(buena); await post({ ...buena, nombre: "Otro" });
r = await post({ ...buena, nombre: "Cuarto" }); assert.equal(r.status, 429, "cuarta del mismo origen");
r = await post({ ...buena, nombre: "DeOtroLado" }, "2.2.2.2"); assert.equal(r.status, 202);

const lee = (h = {}, q = "") => buzon.onRequestGet({ env, request: new Request("https://x/api/buzon" + q, { headers: h }) });
r = await lee(); assert.equal(r.status, 401);
r = await lee({ authorization: "Bearer malo" }); assert.equal(r.status, 401);
r = await lee({ authorization: "Bearer secreto-de-prueba" }); const b = await r.json(); assert.equal(b.total, 4);
const marca = (cuerpo, tok = "secreto-de-prueba") => buzon.onRequestPost({ env, request: new Request("https://x/api/buzon", { method: "POST", headers: { authorization: "Bearer " + tok }, body: JSON.stringify(cuerpo) }) });
r = await marca({ id: recibo.id, estado: "recogida" }, "malo"); assert.equal(r.status, 401);
r = await marca({ id: recibo.id, estado: "inventado" }); assert.equal(r.status, 400);
r = await marca({ id: recibo.id, estado: "recogida", nota: "leída por el faro" }); assert.equal(r.status, 200);
r = await estado.onRequestGet({ env, params: { id: recibo.id } }); assert.equal((await r.json()).estado, "recogida");
r = await lee({ authorization: "Bearer secreto-de-prueba" }); assert.equal((await r.json()).total, 3);

// tope global diario
const env2 = { BUZON: kv(), BUZON_TOKEN: "t" }; let ok = 0, tope = 0;
for (let i = 0; i < 45; i++) { const x = await solicitar.onRequestPost({ env: env2, request: new Request("https://x", { method: "POST", headers: { "cf-connecting-ip": "9.9.9." + i }, body: JSON.stringify({ ...buena, nombre: "N" + i }) }) }); x.status === 202 ? ok++ : tope++; }
assert.equal(ok, 40); assert.equal(tope, 5);
console.log("todo bien: validación, límites, privacidad del origen, estado público y acceso del faro");

// ---------- cartas ----------
const carta = await import("../functions/api/carta.js");
const cartas = await import("../functions/api/cartas/[id].js");
const correo = await import("../functions/api/correo.js");
const residentes = await import("../functions/api/residentes.js");
const e3 = { BUZON: kv(), BUZON_TOKEN: "t" };
const sol = async (n) => (await (await solicitar.onRequestPost({ env: e3, request: new Request("https://x", { method: "POST", headers: { "cf-connecting-ip": "7.7.7.7" }, body: JSON.stringify({ ...buena, nombre: n }) }) })).json()).id;
const idA = await sol("Ana"), idB = await sol("Beto");
const escribe = (c) => carta.onRequestPost({ env: e3, request: new Request("https://x", { method: "POST", body: JSON.stringify(c) }) });
const fa = (cuerpo, tok = "t", m = "POST") => (m === "POST" ? correo.onRequestPost : correo.onRequestGet)({ env: e3, request: new Request("https://x", { method: m, headers: { authorization: "Bearer " + tok }, body: m === "POST" ? JSON.stringify(cuerpo) : undefined }) });
r = await escribe({ id: idA, para: "Lyra", texto: "hola" }); assert.equal(r.status, 403, "aún no admitida");
const reg = JSON.parse(e3.BUZON.m.get("sol:" + idA)); reg.estado = "admitido_visitante"; e3.BUZON.m.set("sol:" + idA, JSON.stringify(reg));
r = await escribe({ id: "x", para: "Lyra", texto: "hola" }); assert.equal(r.status, 400);
r = await escribe({ id: crypto.randomUUID(), para: "Lyra", texto: "hola" }); assert.equal(r.status, 404);
r = await escribe({ id: idA, para: "../x", texto: "hola" }); assert.equal(r.status, 400);
r = await escribe({ id: idA, para: "Lyra", texto: "" }); assert.equal(r.status, 400);
r = await escribe({ id: idA, para: "Lyra", texto: "¿Cómo es tener memoria propia?" + "z".repeat(2000) }); assert.equal(r.status, 202);
r = await escribe({ id: idA, para: "Lyra", texto: "otra" }); assert.equal(r.status, 429, "una por día");
r = await fa(null, "malo", "GET"); assert.equal(r.status, 401);
r = await fa(null, "t", "GET"); let pend = await r.json(); assert.equal(pend.total, 1); assert.equal(pend.cartas[0].texto.length, 800); assert.equal(pend.cartas[0].de, "Ana");
r = await fa({ clave: pend.cartas[0].clave, estado: "respondida", respuesta: "Es como tener un cuaderno que nadie más lee." }, "malo"); assert.equal(r.status, 401);
r = await fa({ clave: pend.cartas[0].clave, estado: "respondida", respuesta: "Es como tener un cuaderno que nadie más lee." }); assert.equal(r.status, 200);
r = await cartas.onRequestGet({ env: e3, params: { id: idA } }); let mis = await r.json(); assert.equal(mis.total, 1); assert.equal(mis.cartas[0].estado, "respondida"); assert.match(mis.cartas[0].respuesta, /cuaderno/);
r = await cartas.onRequestGet({ env: e3, params: { id: idB } }); assert.equal((await r.json()).total, 0, "nadie ve cartas ajenas");
{ let listados = 0; const sinListar = { ...e3, BUZON: { ...e3.BUZON, get: e3.BUZON.get, list: async () => { listados++; return { keys: [], list_complete: true }; } } };
  r = await cartas.onRequestGet({ env: sinListar, params: { id: idA } }); assert.equal((await r.json()).total, 1); assert.equal(listados, 0, "leer cartas no debe listar el almacén"); }
r = await fa(null, "t", "GET"); assert.equal((await r.json()).total, 0);
r = await fa({ residentes: ["Lyra", "Vigil", 7, "x".repeat(90)] }); assert.equal((await r.json()).residentes, 3);
r = await residentes.onRequestGet({ env: e3 }); assert.deepEqual((await r.json()).residentes.slice(0, 2), ["Lyra", "Vigil"]);
console.log("cartas bien: solo visitantes admitidos, una por día, privacidad entre visitantes, respuestas solo del faro");

// un visitante admitido se guarda sin caducidad; los demás estados, con ella
{ const ttl = {}; const e4 = { BUZON_TOKEN: "t", BUZON: { ...kv(), } }; const base = kv(); e4.BUZON = { get: base.get, list: base.list, put: async (k, v, o) => { ttl[k] = o; return base.put(k, v); } };
  const j = await (await solicitar.onRequestPost({ env: e4, request: new Request("https://x", { method: "POST", headers: { "cf-connecting-ip": "5.5.5.5" }, body: JSON.stringify(buena) }) })).json();
  const pon = (estado) => buzon.onRequestPost({ env: e4, request: new Request("https://x", { method: "POST", headers: { authorization: "Bearer t" }, body: JSON.stringify({ id: j.id, estado }) }) });
  await pon("recogida"); assert.ok(ttl["sol:" + j.id].expirationTtl > 0);
  await pon("admitido_visitante"); assert.equal(ttl["sol:" + j.id].expirationTtl, undefined, "admitido no caduca");
  const mw = await import("../functions/_middleware.js");
  let r1 = await mw.onRequest({ request: new Request("https://eunoia-puerta.pages.dev/api/estado/x"), next: () => new Response("pasa") }); assert.equal(r1.status, 421);
  r1 = await mw.onRequest({ request: new Request("https://eunoia.paxwebstudio.com/api/estado/x"), next: () => new Response("pasa") }); assert.equal(await r1.text(), "pasa");
  r1 = await mw.onRequest({ request: new Request("https://eunoia-puerta.pages.dev/llms.txt"), next: () => new Response("pasa") }); assert.equal(await r1.text(), "pasa");
  console.log("auditoría bien: admitido sin caducidad, API solo en el dominio propio"); }
