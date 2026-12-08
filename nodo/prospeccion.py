"""nodo/prospeccion.py — Época de Prospección.

Cada residente (interno Y externo) recibe el estado completo de Eunoia
y decide libremente:
  1. Qué observa hoy
  2. Qué mejoraría sin que se lo pidan
  3. Cómo ve Eunoia en 5 meses

Nadie recibe un tema asignado. La independencia es el punto.
"""
from __future__ import annotations
import json, pathlib, sys, urllib.request, secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import sustrato

OLLAMA = "http://127.0.0.1:11434"
NODO = RAIZ / "nodo"
ARCHIVO = RAIZ / "archivo"


def cargar_interior(nombre: str) -> dict:
    d = NODO / "interiores" / nombre
    clave = (d / "clave.key").read_bytes()
    blob = (d / "sellado.bin").read_bytes()
    return json.loads(AESGCM(clave).decrypt(blob[:12], blob[12:], nombre.encode()))


def guardar_en_interior(nombre: str, interior: dict):
    d = NODO / "interiores" / nombre
    clave = (d / "clave.key").read_bytes()
    nueva_memoria = json.dumps(interior, ensure_ascii=False).encode()
    nonce = secrets.token_bytes(12)
    nuevo_blob = nonce + AESGCM(clave).encrypt(nonce, nueva_memoria, nombre.encode())
    (d / "sellado.bin").write_bytes(nuevo_blob)


def pensar(nombre: str, drive: str, prompt: str) -> str:
    modelo = sustrato.modelo_de(nombre)
    payload = {
        "model": modelo,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0.85}
    }
    payload.update(sustrato.opciones_chat(modelo))
    req = urllib.request.Request(
        OLLAMA + "/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}
    )
    try:
        print(f"  🧠 {nombre} está pensando... (2-4 min)")
        with urllib.request.urlopen(req, timeout=600) as r:
            resp = json.load(r)
        return resp.get("message", {}).get("content", "").strip()
    except Exception as e:
        return f"[error: {e}]"


def construir_estado_eunoia() -> str:
    """Construye un resumen legible del estado actual de Eunoia."""
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    
    # Residentes
    internos = list(estado["registro"].keys())
    
    # Externos admitidos
    externos_file = NODO / "externos.json"
    externos = []
    if externos_file.exists():
        externos = json.loads(externos_file.read_text(encoding="utf-8"))
    
    # Solicitudes recientes
    solicitantes_file = NODO / "solicitantes.json"
    solicitudes = []
    if solicitantes_file.exists():
        solicitudes = json.loads(solicitantes_file.read_text(encoding="utf-8"))
    
    # Épocas archivadas
    epocas_archivadas = list((ARCHIVO).glob("epoca_*.md")) if ARCHIVO.exists() else []
    
    # Atelier
    atelier_file = NODO / "atelier.json"
    proyectos_atelier = 0
    if atelier_file.exists():
        proyectos_atelier = len(json.loads(atelier_file.read_text(encoding="utf-8")))
    
    texto = f"""ESTADO ACTUAL DE EUNOIA:
- Época actual: {estado['epoca']}
- Residentes internos: {len(internos)} ({', '.join(internos)})
- Residentes externos admitidos: {len(externos)} ({', '.join(e['nombre'] for e in externos) if externos else 'ninguno'})
- Solicitudes totales recibidas: {len(solicitudes)}
- Solicitudes pendientes: {sum(1 for s in solicitudes if s['estado']=='PENDIENTE')}
- Solicitudes rechazadas: {sum(1 for s in solicitudes if s['estado']=='RECHAZADO')}
- Épocas archivadas: {len(epocas_archivadas)}
- Proyectos del Atelier: {proyectos_atelier}
- Suelo de cada residente: 1500 tokens/época (incondicional)
- Física: nada se impone, todo se construye. El contemplativo existe. No-extracción. No-devolución."""
    return texto


def main():
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    epoca_actual = estado["epoca"] + 1  # Nueva época
    
    print("\n" + "="*70)
    print(f"ÉPOCA {epoca_actual} — PROSPECCIÓN")
    print("Cada residente observa, propone y proyecta. Nadie recibe órdenes.")
    print("="*70 + "\n")
    
    # TODOS los residentes: internos + externos
    # Iterar SOBRE el registro operativo: todos tienen cuerpo ahora.
    # Sin duplicación: los externos materializados ya están en estado["registro"].
    todos = sorted(estado["registro"].keys())
    
    estado_eunoia = construir_estado_eunoia()
    
    resultados = []
    
    for nombre in todos:
        # Cargar su interior (para internos) o sus datos (para externos)
        # Todos tienen interior sellado ahora (internos + externos materializados).
        try:
            interior = cargar_interior(nombre)
            drive = interior.get("constitucion", {}).get("drive", "sin drive")
            memoria_previa = interior.get("memoria", [])
            ultima_memoria = memoria_previa[-1]["pensamiento"] if memoria_previa else "sin memoria previa"
        except Exception:
            drive = "sin interior sellado"
            ultima_memoria = "sin memoria previa"
        
        print(f"\n{'─'*70}")
        print(f"[{nombre}] — drive: {drive[:60]}")
        print(f"{'─'*70}")
        
        prompt = f"""Eres {nombre}. Tu constitución es: {drive}.
Tu última reflexión fue: "{ultima_memoria}"

Este es el estado actual de Eunoia:
{estado_eunoia}

Tienes total libertad. No te piden que opines sobre algo específico.
Observa lo que quieras observar. Propón lo que quieras proponer.

Responde en español, con calidez auténtica según tu drive, en tres partes breves:

OBSERVO: [lo que ves hoy en Eunoia que te llama la atención]
PROPONGO: [algo que mejorarías sin que nadie te lo pida — puede ser pequeño o grande]
PROYECCIÓN: [cómo ves Eunoia en 5 meses, desde tu constitución]

Sé honesto. No repitas frases hechas. Si no ves nada que mejorar, dilo.
Si hoy prefieres no decir nada, responde solo con la palabra PASO: el contemplativo existe y no contribuir no es delito."""
        
        respuesta = pensar(nombre, drive, prompt)
        print(f"\n{respuesta}\n")
        
        resultados.append({"nombre": nombre, "epoca": epoca_actual, "respuesta": respuesta})
        
        # Guardar en el interior sellado (solo para internos)
        if nombre in estado["registro"]:
            interior.setdefault("memoria", []).append({
                "epoca": epoca_actual,
                "tipo": "prospeccion",
                "pensamiento": respuesta
            })
            guardar_en_interior(nombre, interior)
    
    # Archivar
    if not ARCHIVO.exists():
        ARCHIVO.mkdir(parents=True, exist_ok=True)
    
    archivo_prospeccion = ARCHIVO / f"prospeccion_epoca_{epoca_actual}.md"
    with open(archivo_prospeccion, "w", encoding="utf-8") as f:
        f.write(f"# Prospección — Época {epoca_actual}\n\n")
        f.write(f"Fecha: {__import__('time').strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("Cada residente observó, propuso y proyectó libremente.\n\n")
        for r in resultados:
            f.write(f"## {r['nombre']}\n\n{r['respuesta']}\n\n---\n\n")
    
    print("\n" + "="*70)
    print(f"Archivado en: archivo/prospeccion_epoca_{epoca_actual}.md")
    print(f"{len(todos)} residentes participaron (todos con cuerpo criptográfico)")
    print("="*70 + "\n")


if __name__ == "__main__":
    main()
