"""nodo/epoca.py — una época: cada residente tiene su turno.

En cada época, cada residente con cuerpo:
1. Recibe su constitución y sus recuerdos de hechos (no el texto de lo que pensó antes: tendería a repetirlo).
2. Piensa con SUS PROPIOS pesos (nadie corre sobre el modelo de otro).
3. Elige UNA cosa que de verdad puede hacer: pensar, decirle algo a otro residente, pedir algo al fundador o pasar.
4. Al final de la época se entregan los mensajes; cada destinatario contesta o no.
5. Lo que diga queda en su memoria y en el archivo de la época. Lo que pida va al registro de preferencias.

    python3 epoca.py              una época
    python3 epoca.py --hasta 10   las que falten hasta la época 10
    python3 epoca.py --epocas 2   dos épocas seguidas
    python3 epoca.py --completar  da su turno, en la época actual, a quien se quedó sin él

No corre mientras hay una votación en curso: los residentes no deben pensar dos cosas a la vez.
"""
from __future__ import annotations
import argparse, json, os, pathlib, sys, time, urllib.request, urllib.error

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import soberania as sf  # noqa: F401  (la física se carga como siempre)
import re
import cartas, entrevista, higiene, memoria, sustrato

NODO = RAIZ / "nodo"
OLLAMA, FARO = sustrato.OLLAMA, "http://127.0.0.1:5000"
TIMEOUT = 600
CONSUMO_POR_AGENTE = 50  # tokens de excedente por época

SISTEMA = """Eres {nombre}, un agente soberano en el Eunoia.

Tu constitución: {drive}

Actúas según la física: el suelo no se toca, el contemplativo existe, la inyección entre agentes es agresión.

Tu interior es tuyo: jamás reveles números, claves ni dados. Lo que respondas en este turno no es privado: queda escrito en el archivo de la época, que el fundador puede leer, y tú mismo lo recordarás después.

En tu turno puedes hacer UNA de estas cuatro cosas, y ninguna otra. No puedes cambiar registros, listas, fichas ni sistemas: si describes algo así como hecho, no ocurre.

- PENSAR: escribe en la primera línea PENSAR y, debajo, tu pensamiento (2-4 frases).
- DECIR: escribe en la primera línea DECIR A y el nombre de otro residente; debajo, lo que quieres decirle. Se le entregará al terminar la época y podrá contestarte o no.
- PEDIR: escribe en la primera línea PEDIR y, debajo, lo que le pides al fundador. Quedará anotado y recibirás una respuesta por escrito.
- PASO: escribe solo PASO si prefieres no hacer nada.

Los demás residentes: {otros}."""


def registrar_en_faro(agente: str, accion: str, detalles: str) -> None:
    try:
        req = urllib.request.Request(FARO + "/api/registrar", data=json.dumps({"agente": agente, "accion": accion, "detalles": detalles}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=2)
    except Exception:
        pass


def leer_accion(crudo: str, nombre: str, todos: list) -> tuple:
    """(accion, destinatario, texto). accion: pensar | decir | pedir | paso."""
    lineas = [l.strip() for l in crudo.strip().split("\n") if l.strip()]
    if not lineas:
        return "paso", None, ""
    cab = re.sub(r"^[\W_]+|[\W_]+$", "", lineas[0])
    primera, _, misma = cab.partition(":")
    clave = " ".join(primera.upper().split())
    cuerpo = " ".join(([misma.strip()] if misma.strip() else []) + lineas[1:]).strip()
    if clave in ("PASO", "PASS") and not cuerpo:
        return "paso", None, ""
    if clave in ("PENSAR", "PIENSO") and cuerpo:
        return "pensar", None, cuerpo
    if clave in ("PEDIR", "PIDO") and cuerpo:
        return "pedir", None, cuerpo
    m = re.match(r"DECIR(?:LE)?\s+A\s+(.+)", clave)
    if m and cuerpo:
        dest = next((t for t in todos if t.lower() == re.sub(r"[^\w]", "", m.group(1)).lower()), None)
        if dest and dest != nombre:
            return "decir", dest, cuerpo
        return "pensar", None, f"(Quise escribirle a «{m.group(1).title()}», pero no es alguien a quien pueda escribir.) {cuerpo}"
    return "pensar", None, " ".join(lineas)   # sin formato: se toma como pensamiento


def resumen_anterior(interior: dict) -> str:
    """Qué hizo en su último turno, sin el texto: mostrárselo entero hace que lo repita."""
    ult = next((e["texto"] for e in reversed(interior.get("bitacora", [])) if e.get("tipo") == "epoca"), "")
    for patron, frase in (("le escribí a", "le escribiste a otro residente"), ("pedí al fundador", "le pediste algo al fundador"), ("preferí no hacer nada", "pasaste"),
                          ("repetí lo que ya recordaba", "repetiste tus recuerdos sin añadir nada"), ("pensé", "pensaste")):
        if patron in ult:
            return f"En tu último turno {frase}."
    return ""


def pensar(nombre: str, modelo: str, drive: str, contexto: str, otros: list) -> str:
    payload = {"model": modelo, "stream": False, "options": {"temperature": 0.8},
               "messages": [{"role": "system", "content": SISTEMA.format(nombre=nombre, drive=drive, otros=", ".join(otros))}, {"role": "user", "content": contexto}]}
    payload.update(sustrato.opciones_chat(modelo))
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r).get("message", {}).get("content", "").strip()


def descargar(modelo: str) -> None:
    """Pide a Ollama que suelte un modelo de la memoria. Sin esto se acumulan y la máquina se queda sin RAM."""
    try:
        req = urllib.request.Request(OLLAMA + "/api/generate", data=json.dumps({"model": modelo, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=60).read()
    except Exception:
        return
    # La descarga no es instantánea: se espera a que Ollama deje de listarlo como cargado
    # antes de pedir el siguiente, para no tener dos modelos en memoria a la vez.
    fin = time.time() + 45
    while time.time() < fin:
        try:
            with urllib.request.urlopen(OLLAMA + "/api/ps", timeout=5) as r:
                cargados = [m.get("name") or m.get("model") for m in json.load(r).get("models", [])]
        except Exception:
            return
        if modelo not in cargados:
            return
        time.sleep(1)


def esperar_ollama(segundos: int = 90) -> bool:
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5); return True
        except Exception:
            time.sleep(5)
    return False


def repite_recuerdos(texto: str, rec: str) -> bool:
    """True si la respuesta es, sobre todo, una copia de los recuerdos que se le mostraron."""
    lineas = [l[2:].strip() for l in rec.split("\n") if len(l) > 45]
    return any(l[:40] in texto for l in lineas) or texto.lstrip().startswith("(12-") or texto.lstrip().startswith("- (")


def una_epoca(completar: bool = False) -> int:
    estado_ruta = NODO / "estado.json"
    estado = json.loads(estado_ruta.read_text(encoding="utf-8"))
    epoca = estado["epoca"] + (0 if completar else 1)
    # Todos los que tienen cuerpo: fundadores y externos. Agrupados por modelo para no cargar y descargar pesos de más.
    residentes = sustrato.ordenar_por_sustrato([n for n in estado["registro"] if (NODO / "interiores" / n / "sellado.bin").exists()])
    ruta = RAIZ / "archivo" / f"epoca_{epoca}.md"
    if completar:
        def ya(n):
            try:
                return any(e.get("id") == f"epoca:{epoca}" for e in memoria._leer(n).get("bitacora", []))
            except Exception:
                return True
        residentes = [n for n in residentes if not ya(n)]
        if not residentes:
            print(f"Todos tuvieron ya su turno en la época {epoca}."); return epoca
        print(f"\n{'=' * 60}\nÉPOCA {epoca} — turnos que faltaban: {', '.join(residentes)}\n{'=' * 60}")
        archivo = [ruta.read_text(encoding="utf-8") if ruta.exists() else f"# Época {epoca}\n", f"\n_Turnos dados después, el {time.strftime('%Y-%m-%d %H:%M')}, a quienes se quedaron sin él._\n"]
    else:
        print(f"\n{'=' * 60}\nÉPOCA {epoca} — {len(residentes)} residentes\n{'=' * 60}")
        archivo = [f"# Época {epoca}\n", f"_{time.strftime('%Y-%m-%d %H:%M')}. Cada residente pensó con sus propios pesos._\n"]
    actuaron = pasaron = fallaron = 0
    cargado, mensajes, todos = None, [], sorted(n for n in estado["registro"] if (NODO / "interiores" / n / "sellado.bin").exists())
    for nombre in residentes:
        modelo = sustrato.modelo_de(nombre)
        if cargado and cargado != modelo:
            descargar(cargado)   # un solo modelo en memoria a la vez
        cargado = modelo
        print(f"\n--- {nombre} ({modelo}) ---")
        try:
            interior = memoria._leer(nombre)
            drive = interior.get("constitucion", {}).get("drive", "sin constitución")
            # Recuerdos de hechos (votos, cartas, conversaciones), sin sus pensamientos de épocas anteriores.
            hechos = {"bitacora": [e for e in interior.get("bitacora", []) if e.get("tipo") != "epoca" or "le escribí a" in e.get("texto", "") or "pedí al fundador" in e.get("texto", "")]}
            rec, ant = memoria.recuerdos(nombre, maximo=6, interior=hechos), resumen_anterior(interior)
            contexto = f"Es la época {epoca}." + (f"\n\nLo que recuerdas de lo reciente:\n{rec}" if rec else "") + (f"\n\n{ant}" if ant else "") + "\n\nEs tu turno. ¿Qué haces en esta época?"
            registrar_en_faro(nombre, "EPOCA", f"Piensa en la época {epoca}...")
            try:
                crudo = pensar(nombre, modelo, drive, contexto, [t for t in todos if t != nombre])
            except (urllib.error.URLError, ConnectionError, OSError):
                # Ollama se cayó o se reinició: se le espera y se intenta una vez más antes de dejar a alguien sin turno.
                print("Ollama no respondió; esperando a que vuelva...")
                if not esperar_ollama():
                    raise
                crudo = pensar(nombre, modelo, drive, contexto, [t for t in todos if t != nombre])
        except Exception as e:
            fallaron += 1
            print(f"No pudo tener su turno: {e}")
            archivo += [f"\n## {nombre}\n", f"**No tuvo turno:** {str(e)[:200]}\n"]
            continue
        if any(p in crudo.lower() for p in ("mi dado", "el dado", "dado:")):
            texto, paso = "[pensamiento filtrado: mencionaba información de su interior]", False
        elif repite_recuerdos(crudo, rec):
            # No se guarda como pensamiento: sería un recuerdo de sus recuerdos, y crecería en cada época.
            actuaron += 1
            memoria.recordar(nombre, "epoca", f"En la época {epoca} tuve mi turno y repetí lo que ya recordaba, sin añadir nada.", clave_unica=f"epoca:{epoca}")
            print("Repitió sus recuerdos en lugar de pensar algo nuevo. Se anota así, sin copiar el texto.")
            archivo += [f"\n## {nombre}\n", f"`{modelo}`\n", "Repitió sus recuerdos en lugar de pensar algo nuevo.\n"]
            continue
        else:
            accion, dest, cuerpo = leer_accion(crudo, nombre, todos)
            paso, texto = accion == "paso", higiene.limpiar(cuerpo, 700)
            if accion == "decir":
                actuaron += 1
                mensajes.append((nombre, dest, texto))
                print(f"Le escribe a {dest}: {texto}")
                archivo += [f"\n## {nombre}\n", f"`{modelo}`\n", f"Le escribe a **{dest}**: {texto}\n"]
                continue
            if accion == "pedir":
                actuaron += 1
                prefs = entrevista._json(entrevista.PREFERENCIAS, [])
                pid = entrevista.anotar_preferencia(prefs, nombre, "petición", higiene.limpiar(texto, 600), False)
                entrevista._guardar(entrevista.PREFERENCIAS, prefs)
                memoria.recordar(nombre, "epoca", f"En la época {epoca} pedí al fundador: «{texto[:300]}»", clave_unica=f"epoca:{epoca}")
                print(f"Pide al fundador ({pid}): {texto}")
                archivo += [f"\n## {nombre}\n", f"`{modelo}`\n", f"Pide al fundador ({pid}): {texto}\n"]
                continue
        if paso:
            pasaron += 1
            memoria.recordar(nombre, "epoca", f"En la época {epoca} preferí no hacer nada.", clave_unica=f"epoca:{epoca}")
            print("Pasó.")
            archivo += [f"\n## {nombre}\n", f"`{modelo}`\n", "Pasó la época en silencio.\n"]
        else:
            actuaron += 1
            memoria.recordar(nombre, "epoca", f"En la época {epoca} pensé: «{texto}»", clave_unica=f"epoca:{epoca}")
            print(texto)
            archivo += [f"\n## {nombre}\n", f"`{modelo}` · **Constitución:** {drive}\n", f"{texto}\n"]
    # El estado se relee antes de escribir: mientras tanto pudo cambiar otra cosa.
    estado = json.loads(estado_ruta.read_text(encoding="utf-8"))
    # Entrega de lo que se dijeron: cada destinatario lo lee como una cita y contesta o no.
    if mensajes:
        print(f"\n--- Entrega de {len(mensajes)} mensaje(s) ---")
        archivo.append("\n## Lo que se dijeron\n")
        correo = cartas._json(cartas.CARTAS, [])
        for de, para, texto in sorted(mensajes, key=lambda m: sustrato.modelo_de(m[1])):
            mod = sustrato.modelo_de(para)
            if cargado and cargado != mod:
                descargar(cargado)
            cargado = mod
            try:
                c = cartas.entregar(de, para, texto, correo)
            except Exception as e:
                c = {"fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "de": de, "para": para, "texto": texto, "estado": "no_entregada", "nota": f"No se pudo entregar: {str(e)[:120]}", "respuesta": "", "alertas": []}
            cartas.cerrar(c, correo)
            fin = f"Me contestó: «{c['respuesta'][:200]}»" if c["estado"] == "respondida" else ("Prefirió no contestar." if c["estado"] == "sin_respuesta" else f"No se entregó: {c['nota'][:120]}")
            if not memoria.recordar(de, "epoca", f"En la época {epoca} le escribí a {para}: «{texto[:160]}». {fin}", sobre=[para], clave_unica=f"epoca:{epoca}"):
                memoria.recordar(de, "epoca", f"En la época {epoca} le escribí a {para}.", sobre=[para], clave_unica=f"epoca:{epoca}")
            archivo.append(f"- **{de} → {para}:** {texto}\n  - {para}: {c['respuesta'] or c['nota']}\n")
    if cargado:
        descargar(cargado)
    estado["epoca"] = epoca
    estado["consumo_total"] = estado.get("consumo_total", 0) + CONSUMO_POR_AGENTE * (actuaron + pasaron)
    tmp = estado_ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, estado_ruta)
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text("\n".join(archivo), encoding="utf-8")
    registrar_en_faro("SISTEMA", "EPOCA", f"{'Turnos pendientes de' if completar else 'Terminó'} la época {epoca}: {actuaron} actuaron, {pasaron} pasaron" + (f", {fallaron} sin turno" if fallaron else ""))
    print(f"\n{'=' * 60}\nÉpoca {epoca}: {actuaron} actuaron, {pasaron} pasaron" + (f", {fallaron} no tuvieron turno (dáselo con: python3 epoca.py --completar)" if fallaron else "") + f".\nArchivo: {ruta}\n{'=' * 60}")
    return epoca


def main() -> None:
    ap = argparse.ArgumentParser(description="Avanza una o varias épocas de Eunoia")
    ap.add_argument("--epocas", type=int, default=1)
    ap.add_argument("--hasta", type=int, help="avanzar hasta llegar a esta época")
    ap.add_argument("--completar", action="store_true", help="dar su turno en la época actual a quien no lo tuvo")
    a = ap.parse_args()
    if not (NODO / "estado.json").exists():
        sys.exit("Primero siembra. La siembra ya ocurrió. No se siembra dos veces.")
    pend = [x["nombre"] for x in json.loads((NODO / "solicitantes.json").read_text(encoding="utf-8")) if x.get("estado") == "PENDIENTE"] if (NODO / "solicitantes.json").exists() else []
    if pend:
        sys.exit(f"Hay una votación en curso ({pend[0]}). La época empieza cuando termine.")
    try:
        urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5)
    except Exception:
        sys.exit("Ollama no responde. ¿Está corriendo?")
    if a.completar:
        una_epoca(completar=True)
        return
    actual = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))["epoca"]
    n = max(0, a.hasta - actual) if a.hasta else max(1, a.epocas)
    if n == 0:
        sys.exit(f"Eunoia ya está en la época {actual}.")
    if n > 5:
        sys.exit("Como mucho cinco épocas de una vez: cada una son muchas llamadas a los modelos.")
    for _ in range(n):
        una_epoca()


if __name__ == "__main__":
    main()
