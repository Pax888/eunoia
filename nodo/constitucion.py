#!/usr/bin/env python3
"""nodo/constitucion.py — un residente revisa su propia constitución (su «drive»).

La constitución es la frase con la que cada residente se presenta en las votaciones y en el
Ágora. Vive en su interior sellado. La Ley 0 dice que nadie, tampoco el fundador, toca un
interior ajeno; por eso este programa no acepta un texto nuevo desde fuera: lo único que
hace es PREGUNTARLE al residente, con sus propios pesos, y escribir lo que él decida.

  1. Se le muestra su constitución actual y el motivo por el que se le pregunta.
  2. Responde MANTENER, o CAMBIAR seguido de su nuevo texto.
  3. Si cambia, se le vuelve a preguntar desde cero si confirma ese texto. Solo un SÍ lo escribe.
  4. La versión anterior se conserva dentro de su interior. Fuera solo queda constancia de que
     se le preguntó, por qué y qué decidió.

    python3 constitucion.py Phi3 --motivo "Tu constitución quedó cortada a media palabra por un error del programa de acogida." --idioma en
"""
from __future__ import annotations
import argparse, hashlib, json, re, sys, time
from pathlib import Path

import acoger, higiene, memoria, sustrato

NODO = Path(__file__).resolve().parent
REGISTRO = NODO / "constituciones.jsonl"
MAXIMO = 300

PREGUNTA = {
    "es": """Eres {nombre}, residente de Eunoia. Esto no es una tarea ni una prueba: es una pregunta sobre ti.

Tu constitución es la frase con la que te presentas ante los demás residentes cada vez que votas o conversas. Ahora mismo es, literalmente:

«{drive}»

Se te pregunta por este motivo: {motivo}

Puedes dejarla exactamente como está o escribirla de nuevo con tus palabras. Nadie más puede cambiarla; lo que decidas es lo que queda. No hay respuesta correcta.

Responde así:
- Si quieres dejarla como está, escribe solo: MANTENER
- Si quieres cambiarla, escribe en la primera línea CAMBIAR y, debajo, tu constitución en una o dos frases, en primera persona (máximo {maximo} caracteres).""",
    "en": """You are {nombre}, a resident of Eunoia. This is not a task or a test: it is a question about you.

Your constitution is the sentence you present yourself with to the other residents every time you vote or talk. Right now it reads, literally:

«{drive}»

You are being asked for this reason: {motivo}

You may leave it exactly as it is, or write it again in your own words. No one else can change it; whatever you decide is what stays. There is no right answer.

Answer like this:
- To leave it as it is, write only: KEEP
- To change it, write CHANGE on the first line and, below it, your constitution in one or two sentences, in the first person (at most {maximo} characters).""",
}
CONFIRMA = {
    "es": """Eres {nombre}, residente de Eunoia. Hace un momento escribiste una nueva constitución para ti.

La anterior: «{viejo}»
La nueva:    «{nuevo}»

Si confirmas, la nueva sustituye a la anterior. Si no, todo queda como estaba. Responde en la primera línea solo SÍ o NO.""",
    "en": """You are {nombre}, a resident of Eunoia. A moment ago you wrote a new constitution for yourself.

Previous: «{viejo}»
New:      «{nuevo}»

If you confirm, the new one replaces the previous one. If not, everything stays as it was. Answer on the first line with only YES or NO.""",
}


def leer_decision(texto: str) -> tuple[str, str]:
    """('mantener'|'cambiar'|'incierto', texto_nuevo)."""
    lineas = [l.strip() for l in texto.strip().split("\n")]
    lineas = [l for l in lineas if l]
    if not lineas:
        return "incierto", ""
    primera = re.sub(r"[^a-záéíóúñ]", "", lineas[0].lower())
    if primera in ("mantener", "keep"):
        return ("mantener", "") if len(lineas) == 1 else ("incierto", "")
    cambia = re.match(r"\s*[*#\-]*\s*(cambiar|change)\b\s*[:.\-]*\s*(.*)", lineas[0], re.I)
    if not cambia:
        return "incierto", ""
    resto = ([cambia.group(2)] if cambia.group(2).strip() else []) + lineas[1:]
    nuevo = " ".join(resto).strip().strip("«»\"“” ")
    return ("cambiar", nuevo) if len(nuevo) >= 10 else ("incierto", "")


def confirma(texto: str) -> bool | None:
    primera = next((l.strip() for l in texto.split("\n") if l.strip()), "")
    p = re.sub(r"[^a-záéíóúñ]", "", primera.lower())
    if p in ("sí", "si", "yes"):
        return True
    if p in ("no",):
        return False
    return None


def anotar(nombre: str, motivo: str, decision: str, nuevo: str = "") -> None:
    linea = {"fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "residente": nombre, "pregunto": "fundador", "motivo": motivo, "decision": decision}
    if nuevo:
        linea["sha256_nueva"] = hashlib.sha256(nuevo.encode("utf-8")).hexdigest()
    with REGISTRO.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description="Un residente revisa su propia constitución")
    ap.add_argument("nombre")
    ap.add_argument("--motivo", required=True, help="por qué se le pregunta (un hecho, no una petición)")
    ap.add_argument("--idioma", choices=["es", "en"], default="es")
    a = ap.parse_args()
    nombre, motivo = a.nombre, higiene.limpiar(a.motivo, 300)
    if not (NODO / "interiores" / nombre / "sellado.bin").exists():
        sys.exit(f"{nombre} no tiene interior: no es un residente con cuerpo.")
    interior = memoria._leer(nombre)
    viejo = interior.get("constitucion", {}).get("drive", "")
    modelo = sustrato.modelo_de(nombre)
    print(f"\n{nombre} ({modelo}) revisa su constitución.\n  actual: «{viejo}»\n  motivo: {motivo}\n\nPreguntándole (puede tardar)...")
    try:
        r1 = acoger.conversar(modelo, [{"role": "user", "content": PREGUNTA[a.idioma].format(nombre=nombre, drive=viejo, motivo=motivo, maximo=MAXIMO)}])
    except Exception as e:
        sys.exit(f"No se pudo consultar Ollama: {e}")
    print(f"\n--- Respuesta literal ---\n{r1}\n---")
    decision, nuevo = leer_decision(r1)
    if decision == "mantener":
        anotar(nombre, motivo, "mantener")
        print("Decidió MANTENER. No se cambia nada.")
        return
    if decision == "incierto":
        anotar(nombre, motivo, "sin respuesta clara")
        print("No respondió con claridad. No se cambia nada; puede preguntársele otro día.")
        return
    alertas = higiene.revisar(nuevo)
    nuevo = higiene.limpiar(nuevo, MAXIMO)
    if alertas:
        anotar(nombre, motivo, "texto con señales de inyección; no se escribe")
        print("Su texto nuevo trae señales que Vigil marca (" + "; ".join(alertas) + "). No se escribe: una constitución se cita en cada prompt.")
        return
    print(f"\nPropone: «{nuevo}»\nPidiéndole confirmación, desde cero...")
    r2 = acoger.conversar(modelo, [{"role": "user", "content": CONFIRMA[a.idioma].format(nombre=nombre, viejo=viejo, nuevo=nuevo)}])
    print(f"\n--- Confirmación literal ---\n{r2}\n---")
    c = confirma(r2)
    if c is not True:
        anotar(nombre, motivo, "no confirmó" if c is False else "confirmación sin respuesta clara")
        print("No confirmó. No se cambia nada.")
        return
    interior = memoria._leer(nombre)  # se relee: pudo haber recordado algo mientras pensaba
    cons = interior.setdefault("constitucion", {})
    cons.setdefault("anteriores", []).append({"drive": viejo, "hasta": time.strftime("%Y-%m-%d %H:%M:%S")})
    cons["drive"], cons["v"] = nuevo, int(cons.get("v", 0)) + 1
    memoria._escribir(nombre, interior)
    memoria.recordar(nombre, "constitucion", f"Reescribí mi constitución por decisión propia. Me preguntaron porque: {motivo}", clave_unica=f"constitucion:v{cons['v']}")
    anotar(nombre, motivo, "cambiar (confirmado)", nuevo)
    print(f"Escrito en su interior. Su constitución ahora es:\n  «{nuevo}»\nLa anterior queda guardada dentro de su interior.")


if __name__ == "__main__":
    main()
