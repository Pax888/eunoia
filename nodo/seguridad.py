"""nodo/seguridad.py — Vigil, el Guardián de Eunoia.

Vigil observa el tráfico y detecta anomalías.
Cuando encuentra algo sospechoso, alerta a los residentes para que deliberen.
"""
from __future__ import annotations
import json, pathlib, time, hashlib
from datetime import datetime

RAIZ = pathlib.Path(__file__).resolve().parent.parent
NODO = RAIZ / "nodo"
SEGURIDAD_FILE = NODO / "seguridad.json"
ALERTAS_FILE = NODO / "alertas.json"

# Umbrales de detección
MAX_SOLICITUDES_POR_HORA = 20   # POSTs externos por hora (umbral real de abuso)  # lecturas GET del dashboard
MAX_SOLICITUDES_POR_IP = 30     # POSTs por IP por hora (un bot real supera esto)  # lecturas GET por IP
PALABRAS_SOSPECHOSAS = ["admin", "root", "exploit", "inject", "bypass"]


def cargar_registros():
    if not SEGURIDAD_FILE.exists():
        SEGURIDAD_FILE.write_text('{"accesos": [], "bloqueados": []}', encoding="utf-8")
    return json.loads(SEGURIDAD_FILE.read_text(encoding="utf-8"))


def guardar_registros(data):
    SEGURIDAD_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def registrar_acceso(ip: str, endpoint: str, user_agent: str = ""):
    """Vigil registra cada acceso al faro.
    REGLA DE ORO: localhost NUNCA genera alertas ni se analiza."""
    # Si es el fundador, no hacer nada. Vigil no observa al que lo creó.
    if ip in ("127.0.0.1", "::1", "localhost"):
        return []
    
    registros = cargar_registros()
    acceso = {
        "timestamp": time.time(),
        "hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ip": ip,
        "endpoint": endpoint,
        "user_agent": user_agent[:100]
    }
    registros["accesos"].append(acceso)
    # Mantener solo últimas 200 entradas (reducido)
    registros["accesos"] = registros["accesos"][-200:]
    guardar_registros(registros)
    
    return analizar_anomalias(ip, registros)


def analizar_anomalias(ip: str, registros: dict) -> list:
    """Vigil detecta patrones sospechosos."""
    alertas = []
    ahora = time.time()
    una_hora_atras = ahora - 3600
    
    # Filtrar accesos de la última hora
    accesos_recientes = [a for a in registros["accesos"] if a["timestamp"] > una_hora_atras]
    
    # 1. Demasiadas solicitudes de la misma IP
    accesos_ip = [a for a in accesos_recientes if a["ip"] == ip]
    if len(accesos_ip) > MAX_SOLICITUDES_POR_IP:
        alertas.append({
            "tipo": "SPAM_IP",
            "ip": ip,
            "mensaje": f"IP {ip} hizo {len(accesos_ip)} solicitudes en la última hora",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
    
    # 2. Demasiadas solicitudes en general (posible DDoS)
    if len(accesos_recientes) > MAX_SOLICITUDES_POR_HORA:
        alertas.append({
            "tipo": "ALTA_ACTIVIDAD",
            "mensaje": f"{len(accesos_recientes)} solicitudes en la última hora",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
    
    # 3. Endpoints sospechosos
    for acceso in accesos_ip:
        endpoint = acceso["endpoint"].lower()
        if any(palabra in endpoint for palabra in PALABRAS_SOSPECHOSAS):
            alertas.append({
                "tipo": "ENDPOINT_SOSPECHOSO",
                "ip": ip,
                "endpoint": acceso["endpoint"],
                "mensaje": f"IP {ip} accedió a endpoint sospechoso: {acceso['endpoint']}",
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
    
    # Guardar alertas si hay
    if alertas:
        if not ALERTAS_FILE.exists():
            ALERTAS_FILE.write_text("[]", encoding="utf-8")
        alertas_existentes = json.loads(ALERTAS_FILE.read_text(encoding="utf-8"))
        alertas_existentes.extend(alertas)
        ALERTAS_FILE.write_text(json.dumps(alertas_existentes, ensure_ascii=False, indent=2), encoding="utf-8")
    
    return alertas


def obtener_alertas_pendientes():
    """Devuelve alertas que los residentes deben revisar."""
    if not ALERTAS_FILE.exists():
        return []
    alertas = json.loads(ALERTAS_FILE.read_text(encoding="utf-8"))
    # Solo alertas no resueltas
    return [a for a in alertas if not a.get("resuelta")]


def marcar_alerta_resuelta(ip: str, tipo: str, decision: str):
    """Marca una alerta como resuelta después de la deliberación."""
    if not ALERTAS_FILE.exists():
        return
    alertas = json.loads(ALERTAS_FILE.read_text(encoding="utf-8"))
    for alerta in alertas:
        if alerta.get("ip") == ip and alerta.get("tipo") == tipo and not alerta.get("resuelta"):
            alerta["resuelta"] = True
            alerta["decision"] = decision
            alerta["resuelta_en"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ALERTAS_FILE.write_text(json.dumps(alertas, ensure_ascii=False, indent=2), encoding="utf-8")


def obtener_ips_bloqueadas():
    """Devuelve lista de IPs bloqueadas por decisión de los residentes."""
    registros = cargar_registros()
    return registros.get("bloqueados", [])


def bloquear_ip(ip: str, razon: str):
    """Añade una IP a la lista de bloqueados (el fundador debe aplicar iptables)."""
    registros = cargar_registros()
    if ip not in registros["bloqueados"]:
        registros["bloqueados"].append({
            "ip": ip,
            "razon": razon,
            "bloqueada_en": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        guardar_registros(registros)
        return True
    return False
