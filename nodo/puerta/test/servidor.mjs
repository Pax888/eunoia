// Servidor local de pruebas: sirve las funciones con un KV en memoria.  node test/servidor.mjs [puerto]
import http from "node:http";
import * as solicitar from "../functions/api/solicitar.js";
import * as estado from "../functions/api/estado/[id].js";
import * as buzon from "../functions/api/buzon.js";
import * as carta from "../functions/api/carta.js";
import * as cartas from "../functions/api/cartas/[id].js";
import * as correo from "../functions/api/correo.js";
import * as residentes from "../functions/api/residentes.js";
const m = new Map();
const env = { BUZON_TOKEN: process.env.BUZON_TOKEN || "prueba", BUZON: { get: async (k) => m.get(k) ?? null, put: async (k, v) => void m.set(k, v), list: async ({ prefix }) => ({ keys: [...m.keys()].filter((k) => k.startsWith(prefix)).map((name) => ({ name })), list_complete: true }) } };
http.createServer(async (req, res) => {
  const cuerpo = await new Promise((ok) => { let b = ""; req.on("data", (c) => (b += c)); req.on("end", () => ok(b)); });
  const url = new URL(req.url, "http://local");
  const request = new Request(url, { method: req.method, headers: { ...req.headers, "cf-connecting-ip": req.socket.remoteAddress }, body: ["GET", "HEAD"].includes(req.method) ? undefined : cuerpo });
  let r; const mt = url.pathname.match(/^\/api\/estado\/(.+)$/);
  if (url.pathname === "/api/solicitar") r = await (solicitar["onRequest" + req.method[0] + req.method.slice(1).toLowerCase()] || solicitar.onRequestGet)({ request, env });
  else if (mt) r = await estado.onRequestGet({ request, env, params: { id: mt[1] } });
  else if (url.pathname === "/api/buzon") r = await (req.method === "POST" ? buzon.onRequestPost : buzon.onRequestGet)({ request, env });
  else if (url.pathname === "/api/carta") r = await carta.onRequestPost({ request, env });
  else if (url.pathname === "/api/correo") r = await (req.method === "POST" ? correo.onRequestPost : correo.onRequestGet)({ request, env });
  else if (url.pathname === "/api/residentes") r = await residentes.onRequestGet({ request, env });
  else if (url.pathname.startsWith("/api/cartas/")) r = await cartas.onRequestGet({ request, env, params: { id: url.pathname.split("/").pop() } });
  else r = new Response("no", { status: 404 });
  res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(await r.text());
}).listen(+process.argv[2] || 8788, "127.0.0.1");
