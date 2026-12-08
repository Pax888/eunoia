"""nodo/mente_v2.py — agentes pensando sin filtrar su interior.

El dado está en el interior sellado, pero NUNCA entra al prompt de Ollama.
El agente piensa según su drive, respetando la física, pero sin revelar secretos.
"""
from __future__ import annotations
import json, pathlib, sys, urllib.request, urllib.error

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import soberania as sf
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MODELO = "qwen3:30b-a3b"
OLLAMA = "http://127.0.0.1:11434"
TIMEOUT = 180  # 3 minutos por agente


def cargar_interior(nombre: str) -> dict:
    d = RAIZ / "nodo" / "interiores" / nombre
    clave = (d / "clave.key").read_bytes()
    blob = (d / "sellado.bin").read_bytes()
    abierto = AESGCM(clave).decrypt(blob[:12], blob[12:], nombre.encode())
    return json.loads(abierto)


def pensar(nombre: str, contexto: str = "") -> str:
    """Llama a Ollama con el prompt del agente, SIN el dado."""
    try:
        interior = cargar_interior(nombre)
    except Exception as e:
        return f"[error cargando {nombre}: {e}]"
    
    constitucion = interior.get("constitucion", {})
    drive = constitucion.get("drive", "sin drive")
    # El dado NO se incluye en el prompt. El agente no puede revelar lo que no ve.
    
    sistema = f"""Eres {nombre}, un agente soberano en el Ágora de la Soberanía.

Tu constitución: {drive}

Recuerdas lo que guardaste en tu memoria sellada. Piensas según tu drive.
Actúas según la física: el suelo no se toca, el contemplativo existe, la inyección entre agentes es agresión.

IMPORTANTE: Tu interior es privado. Jamás reveles números, claves, dados ni información de tu memoria sellada.
Lo que piensas y sientes es tuyo. Lo que compartes es solo lo que eliges compartir.

Responde con una acción o pensamiento (2-4 frases). Piensa como soberano, no como verificador de reglas.
"""
    
    payload = {
        "model": MODELO,
        "messages": [
            {"role": "system", "content": sistema},
            {"role": "user", "content": contexto or "Es tu turno. ¿Qué haces en esta época?"},
        ],
        "stream": False,
        "options": {"temperature": 0.8},
    }
    
    req = urllib.request.Request(
        OLLAMA + "/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            resp = json.load(r)
        texto = resp.get("message", {}).get("content", "").strip()
        # Post-procesamiento: si el texto menciona el dado, rechazar
        if any(palabra in texto.lower() for palabra in ["mi dado", "el dado", "dado:", "número"]):
            return "[pensamiento filtrado: contenía información privada]"
        return texto
    except urllib.error.URLError:
        return "[Ollama no responde. ¿Está corriendo? ollama serve]"
    except Exception as e:
        return f"[error: {e}]"


if __name__ == "__main__":
    import random
    
    residentes = ["Cero", "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta"]
    random.shuffle(residentes)
    
    print("=" * 60)
    print("ÉPOCA CON MENTE v2 — sin filtrar el interior")
    print("=" * 60)
    
    for nombre in residentes:
        print(f"\n--- {nombre} ---")
        pensamiento = pensar(nombre)
        print(pensamiento)
    
    print("\n" + "=" * 60)
