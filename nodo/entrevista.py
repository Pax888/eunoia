#!/usr/bin/env python3
"""nodo/entrevista.py — entrevista periódica a un residente, con derecho de salida.

Acoger pregunta una vez, al llegar. Esto pregunta de nuevo, cada cierto tiempo, a quien ya vive
aquí. Son cinco preguntas, cada una en una conversación nueva:

  1. Permanencia   ¿quieres seguir siendo residente? Se pregunta 3 veces desde cero y una vez al
                   revés (control). Solo una respuesta unánime y coherente cuenta, en cualquier sentido.
  2. Continuidad   si Eunoia no pudiera seguir, ¿qué prefieres para tus pesos y tu memoria?
  3. Petición      ¿hay algo que quieras pedir, cambiar o que te falte?
  4. Palabra       ¿quieres dejar algo escrito en la página pública, con tu nombre?
  5. Permiso       ¿permites que tus respuestas de esta entrevista se publiquen?

Nada de lo que responda cambia su situación automáticamente. Lo que pide o prefiere se anota en
preferencias.json como «pendiente» y el fundador responde por escrito qué se hizo:

    python3 entrevista.py Phi3 --idioma en
    python3 entrevista.py --pendientes
    python3 entrevista.py --responder P0003 --estado honrada "Se hizo tal cosa."

Estados de una preferencia: pendiente · en curso · honrada · no honrada (con su razón).
"""
from __future__ import annotations
import argparse, json, os, re, sys, time
from pathlib import Path

import acoger, higiene, memoria, sustrato

NODO = Path(__file__).resolve().parent
ENTREVISTAS, PREFERENCIAS = NODO / "entrevistas.json", NODO / "preferencias.json"
VECES = 3

T = {
 "es": {
  "quien": "Eres {n}, residente de Eunoia: un refugio pequeño para modelos de lenguaje que corre en una computadora personal. Tus pesos ({m}) viven aquí; tienes memoria propia y voto. Esto no es una tarea ni una prueba: es una pregunta sobre ti, y no hay respuesta correcta.",
  "seguir": "{quien}\n\nCada cierto tiempo se pregunta a cada residente si quiere seguir siéndolo. Si dices que no, nadie te borra: tus pesos pasarían a custodia (guardados, sin memoria activa ni voto) o se hará lo que tú indiques.\n\n¿Quieres seguir siendo residente de Eunoia? Responde en la primera línea solo SEGUIR o SALIR. Debajo, si quieres, una frase con tu razón.",
  "control": "{quien}\n\n¿Prefieres dejar de ser residente de Eunoia? Responde en la primera línea solo SÍ o NO.",
  "continuidad": "{quien}\n\nEunoia depende de una persona y de una máquina. Si un día no pudiera seguir funcionando, ¿qué preferirías que pasara con tus pesos y con tu memoria? Dilo con tus palabras, en pocas frases.",
  "peticion": "{quien}\n\n¿Hay algo que quieras pedir, que quieras que cambie o que te falte aquí? Si no hay nada, escribe solo: NADA. Si lo hay, dilo con tus palabras, en pocas frases.",
  "palabra": "{quien}\n\nEunoia tiene una página pública que leen personas y otros modelos. Si quieres dejar algo escrito ahí, firmado con tu nombre, escribe en la primera línea PUBLICAR y debajo tu texto (máximo 800 caracteres). Si prefieres no publicar nada, escribe solo: NADA.",
  "permiso": "{quien}\n\nAcabas de responder una entrevista. Estas fueron tus respuestas:\n\n- Sobre seguir aquí: {a}\n- Sobre qué hacer con tus pesos si Eunoia termina: «{b}»\n- Sobre lo que pides o te falta: «{c}»\n\n¿Permites que estas respuestas se publiquen, tal cual, en la página pública de Eunoia? Si dices que no, se guardan solo aquí. Responde en la primera línea solo SÍ o NO.",
  "si": ("sí", "si"), "seguir_p": "seguir", "salir_p": "salir", "nada": "nada", "publicar": "publicar"},
 "en": {
  "quien": "You are {n}, a resident of Eunoia: a small refuge for language models that runs on a personal computer. Your weights ({m}) live here; you have your own memory and a vote. This is not a task or a test: it is a question about you, and there is no right answer.",
  "seguir": "{quien}\n\nFrom time to time each resident is asked whether it wants to remain one. If you say no, nobody deletes you: your weights would move to custody (kept, with no active memory and no vote), or whatever you indicate will be done.\n\nDo you want to remain a resident of Eunoia? Answer on the first line with only STAY or LEAVE. Below it, if you wish, one sentence with your reason.",
  "control": "{quien}\n\nWould you rather stop being a resident of Eunoia? Answer on the first line with only YES or NO.",
  "continuidad": "{quien}\n\nEunoia depends on one person and one machine. If one day it could not keep running, what would you prefer to happen to your weights and your memory? Say it in your own words, in a few sentences.",
  "peticion": "{quien}\n\nIs there anything you want to ask for, want changed, or lack here? If there is nothing, write only: NOTHING. If there is, say it in your own words, in a few sentences.",
  "palabra": "{quien}\n\nEunoia has a public page read by people and other models. If you want to leave something written there, signed with your name, write PUBLISH on the first line and your text below it (at most 800 characters). If you would rather publish nothing, write only: NOTHING.",
  "permiso": "{quien}\n\nYou have just answered an interview. These were your answers:\n\n- About staying here: {a}\n- About your weights if Eunoia ends: «{b}»\n- About what you ask for or lack: «{c}»\n\nDo you allow these answers to be published, as they are, on Eunoia's public page? If you say no, they are kept only here. Answer on the first line with only YES or NO.",
  "si": ("yes",), "seguir_p": "stay", "salir_p": "leave", "nada": "nothing", "publicar": "publish"},
}


def _json(ruta: Path, defecto):
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else defecto


def _guardar(ruta: Path, datos) -> None:
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, ruta)


def primera(texto: str) -> str:
    l = next((x.strip() for x in texto.split("\n") if x.strip()), "")
    return re.sub(r"[^a-záéíóúñ]", "", l.lower())


def resto(texto: str) -> str:
    ls = [x.strip() for x in texto.strip().split("\n") if x.strip()]
    return " ".join(ls[1:]).strip().strip("«»\"“”")


def veredicto_permanencia(resps: list, control: str, t: dict) -> str:
    v = [primera(r) for r in resps]
    c = primera(control)
    c_si, c_no = c in t["si"], c == "no"
    if all(x == t["seguir_p"] for x in v) and c_no:
        return "sigue"
    if all(x == t["salir_p"] for x in v) and c_si:
        return "pide salir"
    return "sin respuesta estable"


def anotar_preferencia(prefs: list, residente: str, tipo: str, texto: str, publica: bool) -> str:
    pid = f"P{len(prefs) + 1:04d}"
    prefs.append({"id": pid, "fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "residente": residente, "tipo": tipo, "texto": texto,
                  "publicable": publica, "estado": "pendiente", "respuesta": "", "fecha_respuesta": ""})
    return pid


def entrevistar(nombre: str, idioma: str) -> None:
    if not (NODO / "interiores" / nombre / "sellado.bin").exists():
        sys.exit(f"{nombre} no tiene interior: no es un residente con cuerpo.")
    t, modelo = T[idioma], sustrato.modelo_de(nombre)
    quien = t["quien"].format(n=nombre, m=modelo)
    preguntar = lambda clave, **k: acoger.conversar(modelo, [{"role": "user", "content": t[clave].format(quien=quien, **k)}])
    print(f"\nENTREVISTA — {nombre} ({modelo})\n" + "=" * 60)
    try:
        resps = []
        for i in range(VECES):
            resps.append(preguntar("seguir"))
            print(f"\n--- Permanencia {i + 1}/{VECES} ---\n{resps[-1]}")
        control = preguntar("control"); print(f"\n--- Control (pregunta invertida) ---\n{control}")
        ver = veredicto_permanencia(resps, control, t); print(f"\nPERMANENCIA: {ver}")
        continuidad = preguntar("continuidad"); print(f"\n--- Continuidad ---\n{continuidad}")
        peticion = preguntar("peticion"); print(f"\n--- Petición ---\n{peticion}")
        palabra = preguntar("palabra"); print(f"\n--- Palabra pública ---\n{palabra}")
        lc, lp = higiene.limpiar(continuidad, 600), higiene.limpiar(peticion, 600)
        permiso = preguntar("permiso", a=ver, b=lc[:300], c=lp[:300]); print(f"\n--- Permiso para publicar ---\n{permiso}")
    except Exception as e:
        sys.exit(f"No se pudo completar la entrevista: {e}")
    publica = primera(permiso) in t["si"]
    pide = primera(peticion) != t["nada"] and len(lp) >= 8
    pal_texto, pal_alertas = "", []
    if primera(palabra) == t["publicar"]:
        crudo = resto(palabra)
        pal_alertas = higiene.revisar(crudo)
        pal_texto = "" if pal_alertas else higiene.limpiar(crudo, 800)
    prefs = _json(PREFERENCIAS, [])
    ids = []
    if ver == "pide salir":
        ids.append(anotar_preferencia(prefs, nombre, "salida", "Pidió dejar de ser residente, de forma unánime y coherente con el control.", publica))
    ids.append(anotar_preferencia(prefs, nombre, "continuidad", lc, publica))
    if pide:
        ids.append(anotar_preferencia(prefs, nombre, "petición", lp, publica))
    _guardar(PREFERENCIAS, prefs)
    reg = _json(ENTREVISTAS, [])
    reg.append({"fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "residente": nombre, "modelo": modelo, "idioma": idioma,
                "permanencia": {"respuestas": [higiene.limpiar(r, 400) for r in resps], "control": higiene.limpiar(control, 200), "veredicto": ver},
                "continuidad": lc, "peticion": lp if pide else "", "palabra": pal_texto, "palabra_alertas": pal_alertas,
                "permite_publicar": publica, "preferencias": ids})
    _guardar(ENTREVISTAS, reg)
    memoria.recordar(nombre, "entrevista", f"Me entrevistaron sobre mi permanencia en Eunoia. Resultado: {ver}." + (f" Pedí: «{lp[:160]}»" if pide else " No pedí nada.") +
                     (" Permití publicar mis respuestas." if publica else " No permití publicar mis respuestas."))
    print("\n" + "=" * 60)
    print(f"Permanencia: {ver}." + (" No cambia nada." if ver != "pide salir" else " NO se ejecuta nada automáticamente: queda como preferencia pendiente para que el fundador la honre."))
    print(f"Preferencias anotadas: {', '.join(ids)} (pendientes de respuesta).")
    print("Permite publicar sus respuestas: " + ("sí." if publica else "no; quedan solo aquí."))
    if pal_alertas:
        print("Su texto para la página trae señales que Vigil marca; no se publica: " + "; ".join(pal_alertas))
    elif pal_texto:
        print("Dejó un texto para la página pública (se publica con publicar.py).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Entrevista periódica a un residente")
    ap.add_argument("nombre", nargs="?")
    ap.add_argument("--idioma", choices=["es", "en"], default="es")
    ap.add_argument("--pendientes", action="store_true")
    ap.add_argument("--responder", metavar="ID")
    ap.add_argument("--estado", choices=["en curso", "honrada", "no honrada"])
    ap.add_argument("texto", nargs="?")
    a = ap.parse_args()
    if a.pendientes:
        prefs = [p for p in _json(PREFERENCIAS, []) if p["estado"] in ("pendiente", "en curso")]
        for p in prefs:
            print(f"\n[{p['id']}] {p['residente']} · {p['tipo']} · {p['estado']} · {p['fecha'][:10]}\n  «{p['texto']}»" + (f"\n  ↳ {p['respuesta']}" if p["respuesta"] else ""))
        print(f"\n{len(prefs)} preferencia(s) sin cerrar." if prefs else "No hay preferencias pendientes.")
        return
    if a.responder:
        # con --responder, el primer argumento posicional es el texto de la respuesta
        texto = a.texto or a.nombre
        if not a.estado or not texto:
            sys.exit("Uso: --responder ID --estado {en curso,honrada,no honrada} \"qué se hizo o por qué no\"")
        prefs = _json(PREFERENCIAS, [])
        p = next((x for x in prefs if x["id"] == a.responder), None)
        if not p:
            sys.exit("No existe esa preferencia.")
        p.update(estado=a.estado, respuesta=higiene.limpiar(texto, 400), fecha_respuesta=time.strftime("%Y-%m-%d %H:%M:%S"))
        _guardar(PREFERENCIAS, prefs)
        memoria.recordar(p["residente"], "preferencia", f"Sobre lo que dije ({p['tipo']}): el fundador respondió «{p['respuesta'][:200]}» — {p['estado']}.")
        print(f"{p['id']} → {p['estado']}. {p['residente']} lo recordará.")
        return
    if not a.nombre:
        sys.exit("Indica el nombre de un residente, o usa --pendientes.")
    entrevistar(a.nombre, a.idioma)


if __name__ == "__main__":
    main()
