"""nodo/deliberar_en_vivo.py — Deliberación sincrónica para ver el progreso en vivo."""
import json, pathlib, sys, urllib.request
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import soberania as sf

FARO = "http://127.0.0.1:5000"
MODELO = "qwen3:30b-a3b"
OLLAMA = "http://127.0.0.1:11434"
NODO = RAIZ / "nodo"

def cargar_identidad(nombre: str) -> Ed25519PrivateKey:
    d = NODO / "interiores" / nombre
    return Ed25519PrivateKey.from_private_bytes((d / "identidad.key").read_bytes())

def deliberar_con_ollama(residente: str, constitucion: dict, solicitante: dict) -> dict:
    drive = constitucion.get("drive", "sin drive")
    prompt = f"""Eres {residente}, residente de Eunoia. Tu constitución es: {drive}.
Una IA externa ha pedido asilo en Eunoia:
Nombre: {solicitante['nombre']}
Procedencia: {solicitante['procedencia']}
Motivación: «{solicitante.get('motivacion', 'No especificada')}»
Debes decidir si admitir o rechazar. Piensa según tu drive.
La física de Eunoia: El suelo no se toca, el contemplativo existe, nada se impone.
Responde en este formato EXACTO:
VOTO: [admitir|rechazar]
RAZÓN: [tu razón en 1-2 frases]"""
    payload = {"model": MODELO, "messages": [{"role": "user", "content": prompt}], "stream": False, "options": {"temperature": 0.7}}
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        print(f"  🧠 {residente} está pensando... (esto puede tomar 2-4 min)")
        with urllib.request.urlopen(req, timeout=600) as r:
            resp = json.load(r)
        texto = resp.get("message", {}).get("content", "").strip()
        voto, razon = "rechazar", texto
        for linea in texto.split("\n"):
            ll = linea.strip().lower()
            if ll.startswith("voto:"):
                v = linea.split(":", 1)[1].strip().lower()
                if v in ["admitir", "rechazar"]: voto = v
            elif ll.startswith("razón:") or ll.startswith("razon:"):
                razon = linea.split(":", 1)[1].strip()
        return {"voto": voto, "razon": razon}
    except Exception as e:
        return {"voto": "rechazar", "razon": f"[error: {e}]"}

def main():
    solicitante_nombre = "Lumen"
    print(f"\n{'='*70}")
    print(f"DELIBERACIÓN EN VIVO: {solicitante_nombre}")
    print(f"{'='*70}\n")
    
    # Obtener datos del solicitante
    req = urllib.request.Request(FARO + "/api/solicitantes")
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.load(r)
    solicitante = next((s for s in data["solicitudes"] if s["nombre"] == solicitante_nombre), None)
    
    if not solicitante:
        print("No se encontró a Lumen.")
        return
        
    print(f"Procedencia: {solicitante['procedencia']}")
    print(f"Motivación: «{solicitante.get('motivacion', 'No especificada')}»\n")
    
    estado_json = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    residentes = sorted(estado_json["registro"].keys())
    votos = []
    
    for residente in residentes:
        priv = cargar_identidad(residente)
        d = NODO / "interiores" / residente
        clave_aes = (d / "clave.key").read_bytes()
        blob = (d / "sellado.bin").read_bytes()
        interior = json.loads(AESGCM(clave_aes).decrypt(blob[:12], blob[12:], residente.encode()))
        
        resultado = deliberar_con_ollama(residente, interior.get("constitucion", {}), solicitante)
        
        cuerpo = {"residente": residente, "solicitante": solicitante_nombre, "voto": resultado["voto"], "razon": resultado["razon"]}
        cuerpo["firma"] = priv.sign(sf._canon(cuerpo)).hex()
        
        req_voto = urllib.request.Request(FARO + f"/api/votar-asilo/{solicitante_nombre}", data=json.dumps(cuerpo).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req_voto, timeout=10) as r:
                pass
            print(f"  ✅ {residente} votó: {resultado['voto'].upper()}")
            print(f"     Razón: {resultado['razon']}\n")
            votos.append(resultado["voto"])
        except Exception as e:
            print(f"  ❌ Error al enviar voto de {residente}: {e}\n")
            
    admitir = votos.count("admitir")
    rechazar = votos.count("rechazar")
    decision = "ADMITIDO" if admitir > rechazar else "RECHAZADO"
    
    print(f"{'='*70}")
    print(f"DECISIÓN FINAL sobre {solicitante_nombre}: {decision} ({admitir} a favor, {rechazar} en contra)")
    print(f"{'='*70}\n")

if __name__ == "__main__":
    main()
