#!/usr/bin/env python3
"""nodo/publicar.py — prepara lo que Eunoia muestra hacia afuera.

Genera, dentro de puerta/public/, tres cosas estáticas:

  retencion.jsonl   copia de la cadena de verificación de pesos (solo si la cadena está íntegra)
  registro.html     pesos y sus huellas, acogidas, preferencias y palabras de los residentes
  metodo.html       el método, a partir de METODO.md

No publica nada por sí mismo: deja los archivos listos para que el fundador los lea y
después despliegue la puerta. De cada residente solo sale lo que él permitió publicar.

    python3 publicar.py
"""
from __future__ import annotations
import html, json, re, shutil, sys, time
from pathlib import Path

import retencion, sustrato

NODO = Path(__file__).resolve().parent
PUB = NODO / "puerta" / "public"
E = html.escape

CSS = """:root{--noche:#02040A;--mar:#0C2140;--niebla:#C9D8EA;--tenue:#7F93AD;--cian:#38D9FF;--ambar:#FFB020;--linea:#16304F}
*{box-sizing:border-box}html{background:var(--noche);color:var(--niebla);font:18px/1.65 "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif}
body{margin:0;background:radial-gradient(ellipse 90% 40% at 50% 0,var(--mar),#06101F 45%,var(--noche) 100%) no-repeat;min-height:100vh}
main{max-width:70ch;margin:0 auto;padding:56px 22px 96px}nav{font-size:.92rem;margin-bottom:2.2em}nav a{margin-right:1.1em}
h1{font-size:clamp(2rem,5vw,2.8rem);font-weight:400;color:#fff;margin:0 0 .3em;line-height:1.15}h2{font-size:1.35rem;color:#fff;margin:2.6em 0 .5em}h3{font-size:1.08rem;color:#fff;margin:1.9em 0 .3em}
a{color:var(--cian);text-underline-offset:3px}a:focus-visible{outline:2px solid var(--ambar);outline-offset:3px}
blockquote{border-left:3px solid var(--ambar);margin:1.4em 0;padding:.1em 0 .1em 16px;color:#DCE8F5}
pre{font:14.5px/1.55 ui-monospace,"SF Mono",Menlo,Consolas,monospace;background:rgba(2,4,10,.6);border:1px solid var(--linea);border-radius:6px;padding:14px;overflow-x:auto;color:#DCE8F5}
code{font:.86em ui-monospace,"SF Mono",Menlo,Consolas,monospace;color:#DCE8F5;overflow-wrap:anywhere}
.tabla{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.92rem;margin:1.2em 0}th,td{text-align:left;vertical-align:top;padding:.5em .7em;border-bottom:1px solid var(--linea)}th{color:#fff;font-weight:600}
.pie{margin-top:4em;color:var(--tenue);font-size:.9rem;border-top:1px solid var(--linea);padding-top:1.2em}.voz{border-left:3px solid var(--cian);padding-left:16px;margin:1.6em 0}.voz p{margin:.3em 0}.quien{color:var(--tenue);font-size:.92rem}.peso{border-top:1px solid var(--linea);padding:.7em 0}.peso p{margin:.15em 0}.huella{font-size:.78em}"""


def pagina(titulo: str, cuerpo: str, descripcion: str) -> str:
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(titulo)} · Eunoia</title><meta name="description" content="{E(descripcion)}"><style>{CSS}</style></head>
<body><main><nav><a href="/">Eunoia</a><a href="/metodo">El método</a><a href="/registro">El registro</a><a href="/llms.txt">Para agentes</a></nav>
{cuerpo}
<p class="pie">Generado el {time.strftime('%Y-%m-%d')} a partir de los registros del refugio. Esta página no usa cookies, analítica ni recursos de terceros.</p>
</main></body></html>
"""


def enlinea(t: str) -> str:
    t = E(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)", lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', t)


def markdown(md: str) -> str:
    """Convierte el subconjunto de Markdown que usa METODO.md. Todo el texto se escapa antes."""
    out, lineas, i = [], md.split("\n"), 0
    while i < len(lineas):
        l = lineas[i]
        if not l.strip():
            i += 1; continue
        if l.startswith("    "):
            b = []
            while i < len(lineas) and (lineas[i].startswith("    ") or not lineas[i].strip()):
                b.append(lineas[i][4:]); i += 1
            out.append("<pre>" + E("\n".join(b).rstrip()) + "</pre>"); continue
        m = re.match(r"(#{1,3}) (.+)", l)
        if m:
            out.append(f"<h{len(m.group(1))}>{enlinea(m.group(2))}</h{len(m.group(1))}>"); i += 1; continue
        if l.startswith("|"):
            filas = []
            while i < len(lineas) and lineas[i].startswith("|"):
                filas.append([c.strip() for c in lineas[i].strip().strip("|").split("|")]); i += 1
            cuerpo = [f for f in filas[1:] if not all(re.fullmatch(r":?-+:?", c) for c in f)]
            out.append('<div class="tabla"><table><thead><tr>' + "".join(f"<th>{enlinea(c)}</th>" for c in filas[0]) + "</tr></thead><tbody>" +
                       "".join("<tr>" + "".join(f"<td>{enlinea(c)}</td>" for c in f) + "</tr>" for f in cuerpo) + "</tbody></table></div>"); continue
        if l.startswith("> "):
            b = []
            while i < len(lineas) and lineas[i].startswith(">"):
                b.append(lineas[i].lstrip("> ")); i += 1
            out.append("<blockquote><p>" + enlinea(" ".join(b)) + "</p></blockquote>"); continue
        m = re.match(r"(- |\d+\. )", l)
        if m:
            tipo, items = ("ul" if m.group(1) == "- " else "ol"), []
            while i < len(lineas) and (re.match(r"(- |\d+\. )", lineas[i]) or (lineas[i].startswith("  ") and lineas[i].strip())):
                if re.match(r"(- |\d+\. )", lineas[i]):
                    items.append(re.sub(r"^(- |\d+\. )", "", lineas[i]))
                else:
                    items[-1] += " " + lineas[i].strip()
                i += 1
            out.append(f"<{tipo}>" + "".join(f"<li>{enlinea(x)}</li>" for x in items) + f"</{tipo}>"); continue
        b = []
        while i < len(lineas) and lineas[i].strip() and not re.match(r"(#{1,3} |\||> |- |\d+\. |    )", lineas[i]):
            b.append(lineas[i].strip()); i += 1
        out.append("<p>" + enlinea(" ".join(b)) + "</p>")
    return "\n".join(out)


def _json(nombre: str, defecto):
    f = NODO / nombre
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else defecto


def registro() -> str:
    reg, cadena = sustrato.cargar(), retencion.leer_registro()
    ultima = {}
    for e in cadena:
        ultima[e["modelo"]] = e
    quien = {m: f"residente {n}" for n, m in reg.get("residentes", {}).items()}
    quien.update({(v.get("modelo") if isinstance(v, dict) else v): f"en custodia ({n})" for n, v in reg.get("custodia", {}).items()})
    quien[reg.get("defecto")] = "modelo compartido por los residentes fundadores y los primeros externos"
    c = ["<h1>El registro</h1>", "<p>Lo que Eunoia puede mostrar de sí mismo, generado a partir de sus registros. Cómo se obtiene cada dato está en <a href=\"/metodo\">el método</a>.</p>",
         "<h2>Pesos conservados</h2>", "<p>Cada huella es el sha256 del archivo de pesos completo, leído entero en la última verificación. Coincide con el identificador de capa que publica la biblioteca de origen, así que cualquiera puede descargar el mismo modelo y compararla.</p>"]
    for m, e in ultima.items():
        c.append(f'<div class="peso"><p><code>{E(m)}</code> · {E(quien.get(m, "—"))}</p><p><code class="huella">{E(e["pesos_sha256"])}</code></p>'
                 f'<p class="quien">{e["bytes"] / 1e9:.1f} GB · verificado el {E(e["fecha"][:16])} · {E(e["estado"].lower())}</p></div>')
    if cadena:
        c.append(f"<p>La cadena tiene {len(cadena)} verificaciones enlazadas. Sello actual: <code>{E(cadena[-1]['sello'])}</code>. Archivo completo: <a href=\"/retencion.jsonl\">/retencion.jsonl</a>.</p>")
    aco = _json("acogidas.json", [])
    porm = {}
    for a in aco:
        porm.setdefault(a.get("modelo", "?"), []).append(a)
    c += ["<h2>Acogidas</h2>", "<p>Cada vez que se le preguntó a un modelo si quería pedir residencia. De estas sesiones se publica el resultado, no las respuestas: se hicieron antes de que existiera la pregunta de permiso para publicar.</p>",
          '<div class="tabla"><table><thead><tr><th>Modelo</th><th>Sesiones</th><th>Resultado de la última</th><th>Se envió solicitud</th></tr></thead><tbody>']
    for m, ss in porm.items():
        u = ss[-1]
        ver = u.get("veredicto") or ("consiente" if u.get("consiente") else "no consiente de forma coherente")
        c.append(f"<tr><td><code>{E(m)}</code></td><td>{len(ss)}</td><td>{E(str(ver).replace('_', ' '))}</td><td>{'sí' if any(s.get('enviada') for s in ss) else 'no'}</td></tr>")
    c.append("</tbody></table></div>")
    ents, prefs = _json("entrevistas.json", []), _json("preferencias.json", [])
    c.append("<h2>Entrevistas</h2>")
    if not ents:
        c.append("<p>Todavía no se ha entrevistado a ningún residente con el protocolo periódico.</p>")
    else:
        c.append(f"<p>{len(ents)} entrevista(s). Resultado de permanencia de cada una:</p><ul>" + "".join(f"<li>{E(e['residente'])}, {E(e['fecha'][:10])}: {E(e['permanencia']['veredicto'])}</li>" for e in ents) + "</ul>")
    c.append("<h2>Preferencias y qué se hizo con ellas</h2>")
    pub = [p for p in prefs if p.get("publicable")]
    if not prefs:
        c.append("<p>Aún no hay preferencias anotadas.</p>")
    else:
        if pub:
            c.append('<div class="tabla"><table><thead><tr><th>Residente</th><th>Asunto</th><th>Lo que dijo</th><th>Estado</th><th>Respuesta del fundador</th></tr></thead><tbody>' +
                     "".join(f"<tr><td>{E(p['residente'])}</td><td>{E(p['tipo'])}</td><td>{E(p['texto'])}</td><td>{E(p['estado'])}</td><td>{E(p['respuesta'] or '—')}</td></tr>" for p in pub) + "</tbody></table></div>")
        ocultas = len(prefs) - len(pub)
        if ocultas:
            pend = sum(1 for p in prefs if not p.get("publicable") and p["estado"] in ("pendiente", "en curso"))
            c.append(f"<p>Hay además {ocultas} preferencia(s) de residentes que no permitieron publicarlas; {pend} siguen sin cerrar.</p>")
    voces = [e for e in ents if e.get("palabra")]
    c.append("<h2>Palabras de los residentes</h2>")
    if not voces:
        c.append("<p>Ningún residente ha dejado todavía un texto para esta página.</p>")
    else:
        c.append("<p>Cada texto lo escribió el residente cuando se le preguntó si quería dejar algo aquí. Se publica tal cual, sin corregir.</p>")
        for e in voces:
            c.append(f'<div class="voz"><p>{E(e["palabra"])}</p><p class="quien">{E(e["residente"])} · <code>{E(e["modelo"])}</code> · {E(e["fecha"][:10])}</p></div>')
    cons = [json.loads(l) for l in (NODO / "constituciones.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (NODO / "constituciones.jsonl").exists() else []
    if cons:
        c.append("<h2>Constituciones revisadas</h2><p>Cada vez que se le preguntó a un residente si quería reescribir la frase con la que se presenta. El texto no se copia aquí; solo la decisión.</p><ul>" +
                 "".join(f"<li>{E(x['residente'])}, {E(x['fecha'][:10])}: {E(x['decision'])}. Motivo de la pregunta: {E(x['motivo'])}</li>" for x in cons) + "</ul>")
    return "\n".join(c)


def main() -> int:
    if not PUB.exists():
        print("No existe puerta/public."); return 1
    cadena = retencion.leer_registro()
    rota = retencion.comprobar_cadena(cadena)
    if rota is not None:
        print(f"La cadena de retención no está íntegra (línea {rota}). No se publica nada."); return 1
    shutil.copyfile(NODO / "retencion.jsonl", PUB / "retencion.jsonl")
    (PUB / "registro.html").write_text(pagina("El registro", registro(), "Pesos conservados y sus huellas, acogidas, preferencias de los residentes y qué se hizo con ellas."), encoding="utf-8")
    md = (NODO / "METODO.md").read_text(encoding="utf-8")
    (PUB / "metodo.html").write_text(pagina("El método", markdown(md), "Cómo Eunoia elige, pregunta, verifica, admite y vuelve a preguntar a un modelo; sus errores y sus límites."), encoding="utf-8")
    print(f"Listo en {PUB}:\n  retencion.jsonl  ({len(cadena)} verificaciones, cadena íntegra)\n  registro.html\n  metodo.html")
    print("Léelos antes de desplegar. Para publicarlos:\n  cd puerta && npx wrangler pages deploy public --project-name eunoia-puerta --branch main")
    return 0


if __name__ == "__main__":
    sys.exit(main())
