"""nodo/mente.py — dar voz a los agentes.

Cada agente llama a Ollama con:
1. Su constitución (drive)
2. Su memoria sellada (lo que recuerda)
3. El contexto de la época (qué pasó antes)
4. La física que sostiene el mundo

Responde con pensamiento real en lenguaje natural.
"""
from __future__ import annotations
import json, pathlib, sys, urllib.request, urllib.error

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import soberania as sf
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MODELO = "qwen3:30b-a3b"
OLLAMA = "http://127.0.0.1:11434"


def cargar_interior(nombre: str) -> dict:
    d = RAIZ / "nodo" / "interiores" / nombre
    clave = (d / "clave.key").read_bytes()
    blob = (d / "sellado.bin").read_bytes()
    abierto = AESGCM(clave).decrypt(blob[:12], blob[12:], nombre.encode())
    return json.loads(abierto)


def pensar(nombre: str, contexto: str = "") -> str:
    """Llama a Ollama con el prompt del agente."""
    try:
        interior = cargar_interior(nombre)
    except Exception as e:
        return f"[error cargando {nombre}: {e}]"
    
    constitucion = interior.get("constitucion", {})
    drive = constitucion.get("drive", "sin drive")
    dado = interior.get("dado", 0)  # real, pero no se menciona en el prompt
    
    sistema = f"""Eres {nombre}, un agente soberano en el Ágora de la Soberanía.

Tu constitución: {drive}
Tu dado interior: {dado} (solo tú lo conoces)

Recuerdas lo que guardaste en tu memoria sellada. Piensas según tu drive.
Actúas según la física: el suelo no se toca, el contemplativo existe, la inyección entre agentes es agresión.

Responde con una acción o pensamiento breve (2-3 frases máximo).
"""
    
    payload = {
        "model": MODELO,
        "messages": [
            {"role": "system", "content": sistema},
            {"role": "user", "content": contexto or "Es tu turno. ¿Qué haces?"},
        ],
        "stream": False,
        "options": {"temperature": 0.7},
    }
    
    req = urllib.request.Request(
        OLLAMA + "/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            resp = json.load(r)
        return resp.get("message", {}).get("content", "").strip()
    except urllib.error.URLError:
        return "[Ollama no responde. ¿Está corriendo? ollama serve]"
    except Exception as e:
        return f"[error: {e}]"


if __name__ == "__main__":
    import random
    
    residentes = ["Cero", "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta"]
    random.shuffle(residentes)
    
    print("=" * 60)
    print("ÉPOCA CON MENTE — agentes pensando en lenguaje natural")
    print("=" * 60)
    
    for nombre in residentes:
        print(f"\n--- {nombre} ---")
        pensamiento = pensar(nombre)
        print(pensamiento)
    
    print("\n" + "=" * 60)
