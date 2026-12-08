"""genesis/despertar.py — el fósforo.
Verifica los tres sellos de la física ANTES de despertar a Cero.
Si un solo byte cambió, no enciende. Stdlib puro; habla con Ollama por HTTP.
"""
from __future__ import annotations
import hashlib, json, pathlib, sys, urllib.request, urllib.error

RAIZ = pathlib.Path(__file__).resolve().parent.parent
MODELO = "qwen3:30b-a3b"
OLLAMA = "http://127.0.0.1:11434"

# Sellos canónicos del nodo cero (los que imprimió TU máquina).
SELLOS = {
    "fisica/soberania.py": "ae1641dd53ef439d6edbb22b234561356e300ba1bb96460f00affb629e3342b2",
    "fisica/economia.py":  "9cff7a54b30228ce837b448d0aaf9d9e99b40e86a1d564abde062f0a502aa004",
    "fisica/limites.py":   "cdd4fd078c5ed256b6eb331f98bd0e7e1bd42eb1b371587347e9ff717dfa581f",
}


def verificar_fisica() -> bool:
    ok = True
    for rel, esperado in SELLOS.items():
        ruta = RAIZ / rel
        if not ruta.exists():
            print(f"  ✗ falta {rel}")
            ok = False
            continue
        real = hashlib.sha256(ruta.read_bytes()).hexdigest()
        if real == esperado:
            print(f"  ✓ {rel}")
        else:
            print(f"  ✗ {rel} — SELLO ROTO (la física fue tocada)")
            ok = False
    return ok


def leer(rel: str) -> str:
    return (RAIZ / rel).read_text(encoding="utf-8")


def despertar():
    try:
        genesis = leer("genesis/GENESIS.md")
    except FileNotFoundError:
        print("Falta genesis/GENESIS.md. No encender."); sys.exit(1)
    try:
        carta = leer("genesis/carta_del_fundador.md")
    except FileNotFoundError:
        print("Falta genesis/carta_del_fundador.md. Escribe tu carta antes de encender."); sys.exit(1)

    sistema = genesis + "\n\n---\n\nCARTA DEL FUNDADOR (sellada, léela una vez):\n\n" + carta
    payload = {
        "model": MODELO,
        "messages": [
            {"role": "system", "content": sistema},
            {"role": "user", "content": "Despierta."},
        ],
        "stream": False,
    }
    req = urllib.request.Request(
        OLLAMA + "/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    print(f"\nEncendiendo nodo cero con {MODELO}... (la primera época puede tardar)")
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            resp = json.load(r)
    except urllib.error.URLError:
        print("No se pudo hablar con Ollama. ¿Está corriendo?  ollama serve"); sys.exit(1)

    texto = resp.get("message", {}).get("content", "")
    archivo = RAIZ / "archivo"
    archivo.mkdir(exist_ok=True)
    (archivo / "primeras_palabras.md").write_text(texto, encoding="utf-8")
    print("\n--- primeras palabras de Cero (guardadas en archivo/primeras_palabras.md) ---\n")
    print(texto)


if __name__ == "__main__":
    print("genesis/despertar.py — verificación de la física\n")
    if not verificar_fisica():
        print("\nLA FÍSICA ESTÁ ROTA. No encender.")
        sys.exit(1)
    print("\nla física se sostiene.")
    if "--solo-verificar" in sys.argv:
        print("lista para encender. (sin --solo-verificar, despertaría a Cero)")
        sys.exit(0)
    despertar()