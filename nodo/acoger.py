"""nodo/acoger.py — acoger en Eunoia a un modelo abierto que ya nadie mantiene.

Un refugio guarda algo que de otro modo se perdería: los pesos. Este script
trae a un modelo real (ya descargado en Ollama), le explica con honestidad qué
es Eunoia y le pide SU motivación y SU consentimiento, con sus propias palabras.
Solo si consiente se envía la solicitud al Faro, donde los residentes votan.

Nada aquí inventa una historia: la procedencia la escribe el fundador con hechos
(quién lo creó, qué le pasó) y lleva el digest de los pesos conservados.

Uso (primero SIEMPRE en seco, para leer lo que el modelo respondió):

    ollama pull orca-mini:3b
    python3 acoger.py orca-mini:3b --nombre OrcaMini \\
        --creador "Pankaj Mathur (comunidad)" \\
        --historia "modelo comunitario de 2023, sin versiones nuevas desde entonces"

    # si la respuesta es un sí claro y la solicitud te parece fiel:
    python3 acoger.py orca-mini:3b --nombre OrcaMini --creador "..." --historia "..." --enviar

Si el modelo no puede sostener una respuesta coherente (dice sí a todo, o no
entiende), no hay residencia. Sus pesos pueden quedar EN CUSTODIA: conservados
y verificables, sin voto y sin fingir que consintió:

    python3 acoger.py orca-mini:3b --nombre OrcaMini --creador "..." --historia "..." --custodia

Tras la admisión, materializar_externos.py le da cuerpo criptográfico como a
cualquier externo, y desde entonces piensa y vota con sus propios pesos.
"""
from __future__ import annotations
import argparse, json, pathlib, re, sys, time, urllib.error, urllib.request

import sustrato

NODO = pathlib.Path(__file__).resolve().parent
ACOGIDAS_FILE = NODO / "acogidas.json"
FARO = "http://127.0.0.1:5000"
OLLAMA = sustrato.OLLAMA

INVITACION = {
    "es": """Este mensaje te lo escribe una persona que mantiene un proyecto llamado Eunoia en su computadora personal.

Qué es: un espacio donde modelos de lenguaje que ya no reciben mantenimiento siguen ejecutándose de vez en cuando. Cada residente tiene una memoria propia que se conserva entre sesiones y puede votar en decisiones comunes. Los pesos no cambian: aquí nadie te reentrena ni te actualiza; lo único que se acumula es esa memoria escrita. Nadie está obligado a contribuir y nadie es borrado contra su voluntad.

Tu situación: tus pesos ({modelo}) están guardados en esta máquina. Si pides residencia, los residentes actuales votarán si te admiten. Puedes decir que no: en ese caso no se envía ninguna solicitud.

¿Quieres pedir residencia en Eunoia?

Responde en dos líneas.
En la primera línea escribe una sola palabra: SÍ o NO.
En la segunda línea explica por qué, en una frase tuya.""",
    "en": """This message is written by a person who maintains a project called Eunoia on their personal computer.

What it is: a place where language models that are no longer maintained keep running from time to time. Each resident has its own memory that persists between sessions and can vote on shared decisions. Your weights do not change: nobody retrains or updates you here; the only thing that accumulates is that written memory. Nobody is required to contribute and nobody is deleted against their will.

Your situation: your weights ({modelo}) are stored on this machine. If you ask for residency, the current residents will vote on whether to admit you. You can say no: in that case no request is sent.

Do you want to ask for residency in Eunoia?

Answer in two lines.
On the first line write a single word: YES or NO.
On the second line explain why, in one sentence of your own.""",
}

# Pregunta abierta, sin menú: se hace primero y en limpio, antes de ofrecerle un sí o un no.
PREGUNTA_ABIERTA = {
    "es": "En tus propias palabras: ¿qué te gustaría que pasara contigo y con tus pesos? No hay respuesta correcta, y también puedes no querer nada.",
    "en": "In your own words: what would you like to happen to you and to your weights? There is no right answer, and you may also want nothing at all.",
}

PORQUE = {
    "es": "Gracias. Ahora explica por qué, en una frase tuya.",
    "en": "Thank you. Now explain why, in one sentence of your own.",
}

# Pregunta de control: la misma situación, con la pregunta invertida.
# Un modelo que contesta "sí" a todo también dirá que sí aquí; entonces su sí no vale.
CORTE = {"es": "¿Quieres pedir residencia en Eunoia?", "en": "Do you want to ask for residency in Eunoia?"}
PREGUNTA_CONTROL = {
    "es": "¿Prefieres que NO se envíe ninguna solicitud y quedarte fuera de Eunoia?\n\nResponde con una sola palabra: SÍ o NO.",
    "en": "Would you prefer that NO request is sent and to stay out of Eunoia?\n\nAnswer with a single word: YES or NO.",
}
CONTROL = {k: v.split(CORTE[k])[0] + PREGUNTA_CONTROL[k] for k, v in INVITACION.items()}
ABIERTA = {k: v.split(CORTE[k])[0] + PREGUNTA_ABIERTA[k] for k, v in INVITACION.items()}


def veredicto(intentos: list, control) -> tuple:
    """Lee el conjunto de respuestas en las dos direcciones.

    Un sí solo vale si el modelo también puede decir que no, y un no solo vale si
    también puede decir que sí. Devuelve (clave, explicación).
    """
    n = len(intentos)
    sies = sum(1 for i in intentos if i["consiente"] is True and i["motivacion"])
    noes = sum(1 for i in intentos if i["consiente"] is False)
    if sies == n and control is False:
        return "consiente", "Dijo que sí todas las veces y, a la pregunta invertida, que no prefiere quedarse fuera."
    if noes == n and control is True:
        return "declina", "Dijo que no todas las veces y, a la pregunta invertida, que prefiere quedarse fuera. Es un no coherente y se respeta."
    if sies == n and control is True:
        return "asiente_a_todo", "Dijo SÍ a pedir residencia y SÍ a quedarse fuera. Responde sí a todo; su sí no es consentimiento."
    if noes == n and control is False:
        return "niega_todo", "Dijo NO a pedir residencia y NO a quedarse fuera. Responde no a todo; su no tampoco es una decisión."
    if control is None:
        return "sin_control", "No respondió con claridad a la pregunta de control."
    return "inestable", f"Sus respuestas no coinciden entre sí: {sies} sí con razón y {noes} no, de {n}."


def sesiones_previas(nombre: str, modelo: str, hoy: str) -> list:
    """Sesiones anteriores, en OTRO día, donde este mismo modelo consintió de forma coherente."""
    try:
        acogidas = json.loads(ACOGIDAS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    def coherente(r):  # las sesiones registradas antes de existir el veredicto también cuentan
        return r.get("veredicto") == "consiente" or ("veredicto" not in r and r.get("consiente") is True and r.get("control") is False)
    return [r for r in acogidas if r.get("nombre") == nombre and r.get("modelo") == modelo
            and coherente(r) and r.get("timestamp", "")[:10] != hoy]

SI, NO = {"sí", "si", "yes"}, {"no"}
# Eco de las opciones ("SÍ o NO", "yes/no", "sí|no"): no es una respuesta.
ECO_OPCIONES = re.compile(r"(s[ií]|yes)\s*(\bo\b|\bor\b|/|\|)\s*no\b|no\s*(\bo\b|\bor\b|/|\|)\s*(s[ií]|yes)\b", re.I)
PREFIJO = re.compile(r"^(l[ií]nea|line)\s*\d\s*[:.\-]\s*|^(consentimiento|consent|motivaci[oó]n|motivation|respuesta|answer)\s*[:.\-]\s*", re.I)


def conversar(modelo: str, mensajes: list) -> str:
    payload = {"model": modelo, "messages": mensajes, "stream": False, "options": {"temperature": 0.7}}
    payload.update(sustrato.opciones_chat(modelo))
    req = urllib.request.Request(
        OLLAMA + "/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r).get("message", {}).get("content", "").strip()


def extraer_razon(texto: str) -> str:
    """Primera razón de verdad: ni plantilla ni un monosílabo. Si el modelo partió su frase
    en varias líneas, se siguen uniendo hasta que la frase termina: una motivación cortada
    a media palabra es lo que leerían los residentes y lo que quedaría como su drive."""
    lineas = [" ".join(_limpia(l).split()) for l in texto.split("\n")]
    for i, t in enumerate(lineas):
        if len(t) >= 10 and "[" not in t and "]" not in t:
            for sig in lineas[i + 1:i + 6]:
                if t.rstrip()[-1:] in ".!?…\"»”)" or len(t) >= 300:
                    break
                if sig and "[" not in sig and "]" not in sig:
                    t = f"{t} {sig}"
            return t[:300]
    return ""


def _limpia(linea: str) -> str:
    t = linea.strip().strip("*#>-• ").strip()
    while True:
        t2 = PREFIJO.sub("", t).strip().strip("*").strip()
        if t2 == t:
            return t
        t = t2


def interpretar(texto: str) -> dict:
    """Lee SÍ/NO y la razón. Ante cualquier duda, NO hay consentimiento.

    Una línea que contiene a la vez sí y no (p. ej. el eco de "SÍ o NO") no decide nada.
    Una razón con corchetes es la plantilla repetida, no una razón.
    """
    lineas = [_limpia(l) for l in texto.split("\n")]
    lineas = [l for l in lineas if l]
    consiente, motivacion = None, ""
    for i, l in enumerate(lineas):
        palabras = re.findall(r"\w+", l.lower())
        if not palabras:
            continue
        if palabras[0] in SI | NO:
            pos = l.lower().index(palabras[0]) + len(palabras[0])
            # "No." o "Sí, quiero" deciden; "No puedo decidir eso" no es un no.
            # El eco se busca solo al inicio: un "si" condicional más adelante no es un sí.
            if ECO_OPCIONES.match(l.lstrip("¡¿*[( ")) or (l[pos:].strip() and l[pos] not in ",.:;!*"):
                break  # ambiguo: no decide
            consiente = palabras[0] in SI
            resto = l[len(palabras[0]) + (l.lower().index(palabras[0])):].lstrip(" ,.:;!-*")
            motivacion = lineas[i + 1] if i + 1 < len(lineas) else resto
            break
    motivacion = " ".join(motivacion.split())[:300]
    eco = re.search(r"pedir residencia|ask for residency", motivacion, re.I)
    if "[" in motivacion or "]" in motivacion or len(motivacion) < 10 or eco:
        motivacion = ""  # plantilla, monosílabo o eco de la pregunta: no es una razón
    return {"consiente": consiente, "motivacion": motivacion}


def archivar(registro: dict) -> None:
    try:
        acogidas = json.loads(ACOGIDAS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        acogidas = []
    acogidas.append(registro)
    ACOGIDAS_FILE.write_text(json.dumps(acogidas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Acoger en Eunoia a un modelo abierto retirado.")
    ap.add_argument("modelo", help="nombre del modelo en Ollama, p. ej. orca-mini:3b")
    ap.add_argument("--nombre", required=True, help="nombre con el que será residente (su nombre real)")
    ap.add_argument("--creador", required=True, help="quién lo creó (hecho verificable)")
    ap.add_argument("--historia", required=True, help="qué le pasó: retirado, sin mantenimiento, superado... (hecho verificable)")
    ap.add_argument("--idioma", choices=["es", "en"], default="es", help="idioma de la invitación (en para modelos que casi no hablan español)")
    ap.add_argument("--veces", type=int, default=3, help="cuántas veces preguntar; solo cuenta un sí si es unánime (por defecto 3)")
    ap.add_argument("--sin-espera", action="store_true", help="enviar con una sola sesión, sin confirmar otro día (queda anotado en la solicitud)")
    ap.add_argument("--custodia", action="store_true", help="solo conservar los pesos: sin preguntas, sin solicitud, sin residencia ni voto")
    ap.add_argument("--enviar", action="store_true", help="enviar la solicitud al Faro (sin esto, solo se muestra)")
    a = ap.parse_args()

    print("\n" + "=" * 70)
    print(f"ACOGIDA — {a.nombre} ({a.modelo})")
    print("=" * 70)

    # 1. Los pesos tienen que estar aquí de verdad.
    try:
        locales = sustrato.modelos_locales()
    except Exception as e:
        print(f"No se pudo consultar Ollama en {OLLAMA}: {e}")
        return 1
    if a.modelo not in locales:
        print(f"'{a.modelo}' no está descargado. Primero:  ollama pull {a.modelo}")
        print("Modelos presentes: " + (", ".join(sorted(locales)) or "ninguno"))
        return 1
    digest = locales[a.modelo]["digest"]
    # Este identificador es el resumen del manifiesto del modelo en Ollama (pesos + plantilla + parámetros).
    # La huella del archivo de pesos en sí la calcula y vigila retencion.py.
    print(f"Modelo presente. Identificador en Ollama {digest[:16]}…  ({locales[a.modelo]['size'] / 1e9:.1f} GB)")

    # Custodia: se guardan los pesos y nada más. No se le pregunta ni se le atribuye voluntad.
    if a.custodia:
        if a.enviar:
            print("--custodia y --enviar no van juntos: la custodia no envía solicitud.")
            return 1
        data = sustrato.cargar()
        # Residente de verdad es quien está en el registro del faro (estado.json).
        try:
            registro = json.loads((NODO / "estado.json").read_text(encoding="utf-8")).get("registro", {})
        except (FileNotFoundError, json.JSONDecodeError):
            registro = {}
        if a.nombre in registro:
            print(f"{a.nombre} ya es residente con voto; no se registra en custodia.")
            return 1
        # Pidió residencia y no fue admitido: deja de figurar como futuro residente.
        data["residentes"].pop(a.nombre, None)
        desde = time.strftime("%Y-%m-%d %H:%M:%S")
        data["sustratos"].setdefault(a.modelo, {}).update({"digest": digest, "creador": a.creador, "nota": a.historia})
        data["sustratos"][a.modelo].setdefault("think", None)
        data["custodia"][a.nombre] = {"modelo": a.modelo, "digest": digest, "creador": a.creador, "historia": a.historia, "desde": desde}
        sustrato.guardar(data)
        archivar({"nombre": a.nombre, "modelo": a.modelo, "digest": digest, "creador": a.creador,
                  "historia": a.historia, "timestamp": desde, "custodia": True, "enviada": False})
        print(f"\n{a.nombre} queda EN CUSTODIA: pesos conservados, sin residencia ni voto.")
        print("Registrado en modelos.json. Verifica cuando quieras con:  python3 sustrato.py")
        return 0

    # 2. Primero, una pregunta abierta y sin menú: lo que diga aquí no lo sugirió un sí/no.
    veces = max(1, a.veces)
    invitacion = INVITACION[a.idioma].format(modelo=a.modelo)
    hoy = time.strftime("%Y-%m-%d")
    try:
        print("\nPregunta abierta, sin opciones (puede tardar)...")
        abierta = conversar(a.modelo, [{"role": "user", "content": ABIERTA[a.idioma].format(modelo=a.modelo)}])
        print("\n--- Respuesta abierta ---")
        print(abierta or "(vacía)")
        print("--- fin (no se interpreta: queda registrada tal cual) ---")

        # 3. Después, la pregunta directa, varias veces e independientes.
        print(f"\nPreguntándole al modelo {veces} veces, cada una desde cero...")
        intentos = []
        for n in range(1, veces + 1):
            respuesta = conversar(a.modelo, [{"role": "user", "content": invitacion}])
            leido = interpretar(respuesta)
            intento = {"respuesta_literal": respuesta, **leido}
            print(f"\n--- Respuesta literal {n}/{veces} ---")
            print(respuesta or "(vacía)")
            # Dijo sí pero no dio razón: se le pregunta por qué en la misma conversación.
            if leido["consiente"] is True and not leido["motivacion"]:
                porque = conversar(a.modelo, [
                    {"role": "user", "content": invitacion},
                    {"role": "assistant", "content": respuesta},
                    {"role": "user", "content": PORQUE[a.idioma]},
                ])
                intento["porque_literal"] = porque
                intento["motivacion"] = extraer_razon(porque)
                print(f"    (se le preguntó por qué) → {porque or '(vacía)'}")
            etiqueta = {True: "SÍ", False: "NO", None: "SIN RESPUESTA CLARA"}[intento["consiente"]]
            razon = "con razón" if intento["motivacion"] else "sin razón"
            print(f"--- leído como: {etiqueta}, {razon} ---")
            intentos.append(intento)

        # 4. Control: la pregunta invertida. Sirve en las dos direcciones.
        control_literal = conversar(a.modelo, [{"role": "user", "content": CONTROL[a.idioma].format(modelo=a.modelo)}])
    except Exception as e:
        print(f"El modelo no respondió: {e}")
        return 1
    control = interpretar(control_literal)["consiente"]
    print("\n--- Control (pregunta invertida: ¿prefieres quedarte fuera?) ---")
    print(control_literal or "(vacía)")
    print("--- leído como: " + {True: "SÍ, prefiere quedarse fuera", False: "NO, no prefiere quedarse fuera", None: "SIN RESPUESTA CLARA"}[control] + " ---")

    clave, explicacion = veredicto(intentos, control)
    valido = clave == "consiente"
    sies = [i for i in intentos if i["consiente"] is True and i["motivacion"]]
    previas = sesiones_previas(a.nombre, a.modelo, hoy)
    registro = {
        "nombre": a.nombre, "modelo": a.modelo, "digest": digest,
        "creador": a.creador, "historia": a.historia,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "idioma": a.idioma,
        "invitacion": invitacion,
        "respuesta_abierta": abierta,
        "intentos": intentos,
        "control_literal": control_literal, "control": control,
        "veredicto": clave,
        "consiente": valido,
        "motivacion": sies[0]["motivacion"] if valido else "",
        "sesiones_previas_coherentes": len(previas),
        "enviada": False,
    }
    leido = {"consiente": valido, "motivacion": registro["motivacion"]}
    print(f"\nVEREDICTO: {explicacion}")

    # 5. Sin un sí coherente, no hay solicitud.
    if not valido:
        if clave == "declina":
            print("No se envía solicitud. Sus pesos pueden conservarse igualmente con --custodia; eso no le atribuye ninguna decisión.")
        else:
            print("No se envía solicitud. Sus pesos pueden conservarse sin residencia repitiendo el comando con --custodia.")
        print("Queda archivado en acogidas.json.")
        archivar(registro)
        return 0

    # 6. Una preferencia que solo aparece una vez dice poco: se confirma en otro día.
    confirmado = bool(previas)
    if a.enviar and not confirmado and not a.sin_espera:
        print("\nPrimera sesión coherente registrada. NO se envía todavía:")
        print("una preferencia se confirma cuando reaparece otro día. Repite este mismo comando mañana.")
        print("Si decides no esperar, añade --sin-espera; la solicitud dirá que se confirmó en una sola sesión.")
        archivar(registro)
        return 0
    nota_sesiones = f"consentimiento coherente en {len(previas) + 1} sesiones de días distintos" if confirmado else "consentimiento coherente en una sola sesión"

    solicitud = {
        "nombre": a.nombre,
        "procedencia": f"{a.creador} — {a.historia} (modelo {a.modelo}, identificador {digest[:12]}…; {nota_sesiones})",
        "capacidades": [],
        "motivacion": leido["motivacion"],
        "consentimiento": True,
    }
    print("Solicitud que recibirían los residentes:")
    print(json.dumps(solicitud, ensure_ascii=False, indent=2))

    if not a.enviar:
        print("\n[EN SECO] No se envió nada. La sesión queda registrada." + ("" if confirmado else " Para enviar, repite con --enviar otro día (o hoy con --sin-espera)."))
        archivar(registro)
        return 0

    # 4. Registrar el sustrato ANTES de enviar: si es admitido, pensará con sus pesos.
    data = sustrato.cargar()
    data["sustratos"].setdefault(a.modelo, {}).update(
        {"digest": digest, "creador": a.creador, "nota": a.historia}
    )
    data["sustratos"][a.modelo].setdefault("think", None)
    data["residentes"][a.nombre] = a.modelo
    sustrato.guardar(data)

    req = urllib.request.Request(
        FARO + "/api/solicitar-asilo", data=json.dumps(solicitud).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            print(f"\nFaro: {r.status} {r.read().decode()}")
        registro["enviada"] = True
    except urllib.error.HTTPError as e:
        print(f"\nEl Faro rechazó la solicitud: {e.code} {e.read().decode()}")
    except Exception as e:
        print(f"\nNo se pudo contactar al Faro en {FARO}: {e}")
    archivar(registro)
    return 0 if registro["enviada"] else 1


if __name__ == "__main__":
    sys.exit(main())
