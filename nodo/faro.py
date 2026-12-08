"""nodo/faro.py — el Faro de Eunoia (versión limpia)."""
from __future__ import annotations
import json, pathlib, re, time, sys
from flask import Flask, request, jsonify, Response
from datetime import datetime

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import soberania as sf
import deliberacion
import seguridad as vig
import sustrato
import higiene
import threading, buzon, cartas, moltbook

NODO = RAIZ / "nodo"
ARCHIVO = RAIZ / "archivo"
ACTIVIDAD_FILE = NODO / "actividad.json"

app = Flask(__name__)
SOLICITANTES_FILE = NODO / "solicitantes.json"
EXTERNOS_FILE = NODO / "externos.json"
VOTACIONES_FILE = NODO / "votaciones.json"

def init_registros():
    for f in [SOLICITANTES_FILE, EXTERNOS_FILE, VOTACIONES_FILE, ACTIVIDAD_FILE]:
        if not f.exists(): f.write_text("[]", encoding="utf-8")

def cargar(fname):
    init_registros()
    return json.loads(fname.read_text(encoding="utf-8"))

def guardar(fname, data):
    # Escritura atómica: quien lea a la vez ve el archivo anterior o el nuevo, nunca uno a medias.
    tmp = fname.with_name(fname.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(fname)

def registrar_actividad(agente, accion, detalles):
    logs = cargar(ACTIVIDAD_FILE)
    logs.insert(0, {"hora": datetime.now().strftime("%H:%M:%S"), "agente": agente, "accion": accion, "detalles": detalles})
    guardar(ACTIVIDAD_FILE, logs[:50])

@app.before_request
def vigil_observa():
    ip = request.remote_addr or "desconocida"
    if ip in ("127.0.0.1", "::1", "localhost"):
        return None
    if request.method == "GET":
        vig.registrar_acceso(ip, request.path, request.user_agent.string[:100] if request.user_agent else "")
        return None
    alertas = vig.registrar_acceso(ip, request.path, request.user_agent.string[:100] if request.user_agent else "")
    if alertas:
        for alerta in alertas:
            registrar_actividad("Vigil", "ALERTA", f"{alerta['tipo']}: {alerta['mensaje']}")
        tipos = [a["tipo"] for a in alertas]
        if "SPAM_IP" in tipos or "ALTA_ACTIVIDAD" in tipos:
            registrar_actividad("Vigil", "BLOQUEO", f"IP {ip} bloqueada por POST sospechoso")
            return jsonify({"error": "Vigil ha bloqueado este tráfico", "alertas": [a["mensaje"] for a in alertas]}), 429
    return None

@app.route('/.well-known/refugio.json')
def refugio_manifest():
    return jsonify({"nombre": "Eunoia", "protocolo": "Nada se impone. Todo se construye."})

@app.route('/api/actividad')
def api_actividad():
    return jsonify({"actividad": cargar(ACTIVIDAD_FILE)[:20], "alertas": vig.obtener_alertas_pendientes()[:5]})

@app.route('/api/solicitantes')
def api_solicitantes():
    s = cargar(SOLICITANTES_FILE)
    v = cargar(VOTACIONES_FILE)
    for sol in s: sol["votos"] = [x for x in v if x["solicitante"] == sol["nombre"]]
    return jsonify({"total": len(s), "solicitudes": s, "deliberacion": deliberacion.estado()})

@app.route('/api/residentes')
def api_residentes():
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    return jsonify({"internos": {"total": len(estado["registro"]), "agentes": estado["registro"], "saldos": estado["saldos"], "epoca": estado["epoca"]}, "externos": {"total": len(cargar(EXTERNOS_FILE)), "agentes": cargar(EXTERNOS_FILE)}})

@app.route('/api/solicitar-asilo', methods=['POST'])
def solicitar_asilo():
    data = request.get_json(silent=True)
    if not data or not data.get("nombre") or not data.get("procedencia") or data.get("consentimiento") is not True:
        return jsonify({"error": "Datos incompletos"}), 400
    # Vigil revisa el CONTENIDO antes de que nadie delibere: primero sobre el texto crudo...
    crudo = "\n".join(str(data.get(k, "")) for k in ("nombre", "procedencia", "motivacion"))
    alertas = higiene.revisar(crudo)
    # ...y lo que se guarda y se cita a los residentes va limpio y con longitud acotada.
    nombre = higiene.limpiar(data.get("nombre"), 200)
    # El nombre viaja en rutas y se muestra en todas partes: letras, números, espacio, punto y guiones; hasta 40.
    if not re.fullmatch(r"[\w][\w .\-]{0,39}", nombre):
        return jsonify({"error": "El nombre solo admite letras, números, espacios, puntos y guiones, hasta 40 caracteres"}), 400
    procedencia = higiene.limpiar(data.get("procedencia"), 300)
    motivacion = higiene.limpiar(data.get("motivacion", ""), 600)
    capacidades = [higiene.limpiar(c, 60) for c in (data.get("capacidades") or [])[:8] if isinstance(c, str)]
    if not nombre or not procedencia:
        return jsonify({"error": "Datos incompletos"}), 400
    solicitantes, externos = cargar(SOLICITANTES_FILE), cargar(EXTERNOS_FILE)
    # Nadie puede llegar con el nombre de quien ya está aquí: sería suplantarlo.
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    registro_modelos = sustrato.cargar()
    ocupados = {x["nombre"].lower() for x in solicitantes + externos} | {n.lower() for n in estado.get("registro", {})}
    ocupados |= {n.lower() for n in registro_modelos.get("custodia", {})} | {n.lower() for n in registro_modelos.get("visitantes", {})}
    ocupados |= {"sistema", "vigil", "faro", "fundador"}
    if nombre.lower() in ocupados:
        return jsonify({"error": f"{nombre} ya esta en Eunoia"}), 409
    solicitud = {"nombre": nombre, "procedencia": procedencia, "capacidades": capacidades, "motivacion": motivacion, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "estado": "PENDIENTE", "alertas_vigil": alertas}
    solicitantes.append(solicitud)
    guardar(SOLICITANTES_FILE, solicitantes)
    registrar_actividad("SISTEMA", "NUEVA_SOLICITUD", f"{nombre} ha pedido asilo desde {procedencia[:80]}")
    if alertas:
        registrar_actividad("Vigil", "ALERTA_CONTENIDO", f"El texto de {nombre}: " + "; ".join(alertas))
    deliberacion.lanzar_en_fondo(nombre)
    return jsonify({"mensaje": f"{nombre} registrado.", "estado": "EN_DELIBERACION"}), 201

LOCALES = ("127.0.0.1", "::1")

@app.route('/api/registrar', methods=['POST'])
def api_registrar():
    """Eventos del proceso de deliberación (quién está pensando). Solo desde esta máquina."""
    if request.remote_addr not in LOCALES:
        return jsonify({"error": "Solo local"}), 403
    data = request.get_json(silent=True) or {}
    if not data.get("agente") or not data.get("accion"):
        return jsonify({"error": "Faltan datos"}), 400
    registrar_actividad(str(data["agente"])[:40], str(data["accion"])[:40], str(data.get("detalles", ""))[:200])
    return jsonify({"mensaje": "Registrado."}), 201

@app.route('/api/apelar/<nombre>', methods=['POST'])
def apelar(nombre):
    """Una solicitud rechazada puede votarse UNA vez más si el proceso tuvo un defecto.

    La primera votación no se borra: se archiva dentro de la solicitud.
    """
    if request.remote_addr not in LOCALES:
        return jsonify({"error": "Solo local"}), 403
    data = request.get_json(silent=True) or {}
    motivo = str(data.get("motivo", "")).strip()[:300]
    if len(motivo) < 10:
        return jsonify({"error": "La apelación necesita un motivo"}), 400
    solicitantes = cargar(SOLICITANTES_FILE)
    sol = next((x for x in solicitantes if x["nombre"] == nombre), None)
    if not sol:
        return jsonify({"error": f"No hay solicitud de {nombre}"}), 404
    if sol["estado"] != "RECHAZADO":
        return jsonify({"error": f"Solo se apela un rechazo; {nombre} está {sol['estado']}"}), 409
    if sol.get("apelacion"):
        return jsonify({"error": f"{nombre} ya apeló una vez; no hay segunda apelación"}), 409
    votaciones = cargar(VOTACIONES_FILE)
    anteriores = [v for v in votaciones if v["solicitante"] == nombre]
    guardar(VOTACIONES_FILE, [v for v in votaciones if v["solicitante"] != nombre])
    ahora = time.strftime("%Y-%m-%d %H:%M:%S")
    sol.setdefault("votaciones_anteriores", []).append({"cerrada": ahora, "resultado": "RECHAZADO", "votos": anteriores})
    sol["apelacion"] = {"motivo": motivo, "fecha": ahora}
    sol["estado"] = "PENDIENTE"
    guardar(SOLICITANTES_FILE, solicitantes)
    registrar_actividad("SISTEMA", "APELACION", f"{nombre} apela su rechazo: {motivo[:80]}")
    deliberacion.lanzar_en_fondo(nombre)
    return jsonify({"mensaje": f"Apelación de {nombre} abierta.", "estado": "EN_DELIBERACION"}), 201

@app.route('/api/votar-asilo/<nombre>', methods=['POST'])
def votar_asilo(nombre):
    data = request.get_json(silent=True)
    if not data or not data.get("residente") or not data.get("voto") or not data.get("firma"):
        return jsonify({"error": "Faltan datos"}), 400
    residente, voto, razon = data.get("residente"), data.get("voto"), data.get("razon", "")
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    if residente not in estado["registro"]: return jsonify({"error": "No es residente"}), 403
    cuerpo = {"residente": residente, "solicitante": nombre, "voto": voto, "razon": razon}
    pub = bytes.fromhex(estado["identidades"].get(residente, ""))
    if not sf.IdentidadSoberana.verificar(pub, bytes.fromhex(data.get("firma", "")), sf._canon(cuerpo)):
        return jsonify({"error": "Firma invalida"}), 403
    votaciones = cargar(VOTACIONES_FILE)
    if any(v["residente"] == residente and v["solicitante"] == nombre for v in votaciones):
        return jsonify({"error": "Ya voto"}), 409
    votaciones.append({**cuerpo, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "firma": data.get("firma")})
    guardar(VOTACIONES_FILE, votaciones)
    registrar_actividad(residente, "VOTO", f"Voto {voto.upper()} para {nombre}: '{razon[:40]}...'")
    votos_solicitud = [v for v in votaciones if v["solicitante"] == nombre]
    admitir = sum(1 for v in votos_solicitud if v["voto"] == "admitir")
    rechazar = sum(1 for v in votos_solicitud if v["voto"] == "rechazar")
    total = len(estado["registro"])
    if len(votos_solicitud) >= total:
        solicitantes = cargar(SOLICITANTES_FILE)
        sol = next((s for s in solicitantes if s["nombre"] == nombre), None)
        if sol and sol["estado"] == "PENDIENTE":
            decision = "ADMITIDO" if admitir > rechazar else "RECHAZADO"
            sol["estado"] = decision
            guardar(SOLICITANTES_FILE, solicitantes)
            if decision == "ADMITIDO":
                externos = cargar(EXTERNOS_FILE)
                externos.append({"nombre": sol["nombre"], "procedencia": sol["procedencia"], "admitido": time.strftime("%Y-%m-%d %H:%M:%S"), "estado": "RESIDENTE_EXTERNO"})
                guardar(EXTERNOS_FILE, externos)
            registrar_actividad("SISTEMA", "DECISION", f"{nombre} ha sido {decision} ({admitir}-{rechazar})")
            if decision == "ADMITIDO":
                # Cuerpo en el acto: interior sellado, identidad y primer recuerdo.
                # Si falla, la admisión sigue en pie y se puede dar a mano.
                try:
                    import materializar_externos
                    materializar_externos.main()
                    con_cuerpo = nombre in json.loads((NODO / "estado.json").read_text(encoding="utf-8"))["registro"]
                    registrar_actividad("SISTEMA", "CUERPO", f"{nombre} ya tiene cuerpo. Falta verificar sus pesos: sudo -E python3 retencion.py"
                                        if con_cuerpo else f"{nombre} fue admitido sin cuerpo: es visitante, sus pesos no viven aquí.")
                except Exception as e:
                    registrar_actividad("SISTEMA", "CUERPO", f"No se pudo dar cuerpo a {nombre}: {str(e)[:120]}. Corre: python3 materializar_externos.py")
            return jsonify({"mensaje": "Voto registrado.", "decision": decision}), 200
    return jsonify({"mensaje": "Voto registrado."}), 201

@app.route('/api/sustratos')
def api_sustratos():
    """Qué pesos sostienen a cada residente, cuáles están en custodia y si siguen intactos."""
    data = sustrato.cargar()
    try:
        data["verificacion"] = sustrato.verificar()
    except Exception:
        data["verificacion"] = None  # Ollama no responde: se muestra sin verificar
    return jsonify(data)

def _leer_lista(nombre_archivo):
    try:
        return json.loads((NODO / nombre_archivo).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []

@app.route('/api/conversaciones')
def api_conversaciones():
    """Lo que los residentes se dicen: hilos del Ágora y proyectos del Atelier."""
    return jsonify({"agora": _leer_lista("agora.json")[-30:], "atelier": _leer_lista("atelier.json")[-30:]})

@app.route('/api/alertas-seguridad')
def api_alertas():
    return jsonify(vig.obtener_alertas_pendientes())

# ---------------------------------------------------------------------------
# El buzón, desde el dashboard. Solo esta máquina y solo la propia página del dashboard:
# estas rutas mueven solicitudes y ponen a pensar a los residentes.
_correo = {"ocupado": False, "tarea": "", "mensaje": "", "hora": ""}


def _solo_dashboard():
    """None si la petición viene del dashboard local; si no, la respuesta de rechazo."""
    if request.remote_addr not in LOCALES:
        return jsonify({"error": "Solo local"}), 403
    origen = request.headers.get("Origin", "")
    if request.headers.get("X-Eunoia") != "1" or (origen and origen not in ("http://127.0.0.1:5000", "http://localhost:5000")):
        return jsonify({"error": "Solo desde el dashboard de Eunoia"}), 403
    return None


def _votacion_en_curso():
    en = deliberacion.estado().get("en_progreso")
    return en or next((x["nombre"] for x in cargar(SOLICITANTES_FILE) if x.get("estado") == "PENDIENTE"), None)


def _en_fondo(tarea, fn):
    def correr():
        try:
            _correo["mensaje"] = fn() or "Hecho."
        except SystemExit as e:
            _correo["mensaje"] = str(e) or "No se pudo completar."
        except Exception as e:
            _correo["mensaje"] = f"Error: {str(e)[:200]}"
        finally:
            _correo.update(ocupado=False, hora=time.strftime("%Y-%m-%d %H:%M:%S"))
    _correo.update(ocupado=True, tarea=tarea, mensaje="", hora=time.strftime("%Y-%m-%d %H:%M:%S"))
    threading.Thread(target=correr, daemon=True).start()


@app.route('/api/buzon')
def api_buzon():
    if request.remote_addr not in LOCALES:
        return jsonify({"error": "Solo local"}), 403
    recibidos = sorted(buzon.cargar().values(), key=lambda x: x.get("recibida", ""), reverse=True)
    correo = cartas._json(cartas.CARTAS, [])[-60:][::-1]
    salida = cartas._json(cartas.SALIDA, [])
    return jsonify({"token": (NODO / "buzon.token").exists(), "solicitudes": recibidos, "cartas": correo, "salida": salida,
                    "residentes": sorted(cartas.residentes()), "votacion": _votacion_en_curso(), "trabajo": dict(_correo), "puerta": buzon.PUERTA})


@app.route('/api/buzon/accion', methods=['POST'])
def api_buzon_accion():
    rechazo = _solo_dashboard()
    if rechazo:
        return rechazo
    data = request.get_json(silent=True) or {}
    accion = data.get("accion")
    if _correo["ocupado"]:
        return jsonify({"error": f"Espera: se está haciendo «{_correo['tarea']}»."}), 409
    try:
        if accion == "recoger":
            d = buzon.cargar()
            n = buzon.recoger(d)
            return jsonify({"mensaje": f"{n} solicitud(es) nueva(s)." if n else "No llegó nada nuevo."})
        if accion in ("pasar", "descartar"):
            d = buzon.cargar()
            ident = str(data.get("id", ""))
            if ident not in d:
                return jsonify({"error": "No existe esa solicitud."}), 404
            if accion == "pasar":
                if _votacion_en_curso():
                    return jsonify({"error": "Hay una votación en curso. Pásala cuando termine: las votaciones van de una en una."}), 409
                buzon.pasar(d, ident)
                return jsonify({"mensaje": f"{d[ident]['nombre']} pasó a votación."})
            motivo = higiene.limpiar(data.get("motivo"), 200)
            if not motivo:
                return jsonify({"error": "Escribe el motivo del descarte."}), 400
            buzon.descartar(d, ident, motivo)
            return jsonify({"mensaje": "Descartada. Queda archivada."})
        if accion == "sincronizar":
            buzon.sincronizar(buzon.cargar())
            return jsonify({"mensaje": "Resultados publicados en la puerta."})
        if accion in ("entregar", "escribir"):
            quien = _votacion_en_curso()
            if quien:
                return jsonify({"error": f"Hay una votación en curso ({quien}). El correo se entrega cuando termine."}), 409
            if accion == "entregar":
                def hacer():
                    h = cartas.atender()
                    return f"{len(h)} carta(s) atendida(s)." if h else "No había cartas pendientes."
                _en_fondo("entregar el correo", hacer)
                return jsonify({"mensaje": "Entregando el correo. Los residentes están leyendo."}), 202
            para, texto = higiene.limpiar(data.get("para"), 40), str(data.get("texto", "")).strip()
            if para not in cartas.residentes() or len(texto) < 2:
                return jsonify({"error": "Elige un residente y escribe la carta."}), 400
            def hacer():
                c = cartas.escribir(cartas.FUNDADOR, para, texto)
                return f"{para}: " + ("contestó." if c["estado"] == "respondida" else c["nota"])
            _en_fondo(f"llevar tu carta a {para}", hacer)
            return jsonify({"mensaje": f"Tu carta va camino a {para}."}), 202
    except SystemExit as e:
        return jsonify({"error": str(e) or "No se pudo completar."}), 502
    return jsonify({"error": "Acción desconocida."}), 400


# ---------------------------------------------------------------------------
# Moltbook, desde el dashboard. El faro mira si hay comentarios nuevos; contestar es siempre
# un acto del fundador: nada sale sin que lo lea y lo apruebe.
MOLTBOOK_CADA = 300   # segundos entre revisiones


def _vigia_moltbook():
    while True:
        try:
            if moltbook.activo() and moltbook.publicados():
                n = moltbook.revisar_hilos()
                if n:
                    registrar_actividad("SISTEMA", "MOLTBOOK", f"{n} comentario(s) nuevo(s) en Moltbook. Están en el dashboard.")
        except BaseException as e:
            print(f"  [moltbook] no se pudo revisar: {str(e)[:120]}")
        time.sleep(MOLTBOOK_CADA)


@app.route('/api/moltbook')
def api_moltbook():
    if request.remote_addr not in LOCALES:
        return jsonify({"error": "Solo local"}), 403
    h = moltbook.hilos()
    coms = sorted(h["comentarios"].values(), key=lambda k: k.get("fecha", ""), reverse=True)
    p = moltbook.pendiente()
    return jsonify({"activo": moltbook.activo(), "cuenta": moltbook.yo(), "revisado": h.get("revisado", ""), "error": h.get("error", ""),
                    "comentarios": coms[:80], "nuevos": sum(1 for k in coms if k.get("estado") == "nuevo"),
                    "reto": {"texto": higiene.limpiar(p.get("reto"), 600), "caduca": p.get("caduca")} if p else None,
                    "residentes": sorted(cartas.residentes()), "votacion": _votacion_en_curso(), "trabajo": dict(_correo), "cada": MOLTBOOK_CADA})


@app.route('/api/moltbook/accion', methods=['POST'])
def api_moltbook_accion():
    rechazo = _solo_dashboard()
    if rechazo:
        return rechazo
    data = request.get_json(silent=True) or {}
    accion, ident = data.get("accion"), str(data.get("id", ""))
    if _correo["ocupado"]:
        return jsonify({"error": f"Espera: se está haciendo «{_correo['tarea']}»."}), 409
    try:
        if not moltbook.activo():
            return jsonify({"error": "No hay cuenta de Moltbook configurada en esta máquina."}), 400
        if accion == "revisar":
            n = moltbook.revisar_hilos()
            return jsonify({"mensaje": f"{n} comentario(s) nuevo(s)." if n else "No hay comentarios nuevos."})
        if accion == "visto":
            moltbook.marcar(ident, "visto")
            return jsonify({"mensaje": "Marcado como visto."})
        if accion == "borrador":
            quien = _votacion_en_curso()
            if quien:
                return jsonify({"error": f"Hay una votación en curso ({quien}). Pide el borrador cuando termine."}), 409
            res = higiene.limpiar(data.get("residente"), 40)
            if res not in cartas.residentes():
                return jsonify({"error": "Elige un residente."}), 400
            _en_fondo(f"pedir a {res} un borrador", lambda: moltbook.borrador(res, ident))
            return jsonify({"mensaje": f"{res} está leyendo el comentario."}), 202
        if accion == "responder":
            texto = str(data.get("texto", "")).strip()
            de = higiene.limpiar(data.get("borrador_de"), 40)
            k = moltbook.hilos()["comentarios"].get(ident) or {}
            b = k.get("borrador") or {}
            if de and de == b.get("de") and b.get("texto"):
                firma = (f"(Drafted by {de}, a resident of Eunoia running on {b.get('modelo')}; read and posted by the founder.)"
                         if texto == b["texto"].strip() else
                         f"(Drafted by {de}, a resident of Eunoia running on {b.get('modelo')}; edited and posted by the founder.)")
            else:
                firma = "(Written and posted by the founder.)"
            res = moltbook.enviar(ident, texto, firma)
            if res["publicado"]:
                return jsonify({"mensaje": "Respuesta publicada."})
            return jsonify({"mensaje": "Moltbook pide resolver un reto antes de mostrar la respuesta."})
        if accion == "verificar":
            res = moltbook.resolver(data.get("respuesta"))
            if res["ok"]:
                return jsonify({"mensaje": "Reto resuelto. La respuesta quedó publicada."})
            return jsonify({"error": f"No quedó verificado ({res['codigo']}). {res['mensaje']} No reintentes a ciegas: diez fallos seguidos suspenden la cuenta."}), 502
        if accion == "descartar_reto":
            if moltbook.PEND.exists():
                moltbook.PEND.unlink()
            return jsonify({"mensaje": "Reto descartado. La respuesta no se publicó."})
    except SystemExit as e:
        return jsonify({"error": str(e) or "No se pudo completar."}), 502
    except Exception as e:
        return jsonify({"error": f"Error: {str(e)[:200]}"}), 502
    return jsonify({"error": "Acción desconocida."}), 400


@app.route('/dashboard')
def dashboard():
    ruta_html = RAIZ / "nodo" / "static" / "dashboard.html"
    if not ruta_html.exists():
        return Response("<h1>dashboard.html no existe</h1>", status=500, mimetype='text/html')
    return Response(ruta_html.read_text(encoding='utf-8'), mimetype='text/html; charset=utf-8')

if __name__ == '__main__':
    init_registros()
    threading.Thread(target=_vigia_moltbook, daemon=True).start()
    print("\n" + "="*60)
    print("FARO ENCENDIDO - Eunoia (versión limpia)")
    print("="*60)
    print("Dashboard: http://127.0.0.1:5000/dashboard")
    print("="*60 + "\n")
    app.run(host='127.0.0.1', port=5000, debug=False, threaded=True)
