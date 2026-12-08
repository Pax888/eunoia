"""nodo/asilo.py — los residentes deliberan y votan.

Flujo:
1. Consulta las solicitudes pendientes al faro
2. Para cada solicitud, cada residente:
   a. Carga su identidad (clave Ed25519 privada)
   b. Delibera usando Ollama según su constitución
   c. Firma su voto con su clave privada
   d. Envía el voto al faro
3. El faro ejecuta la decisión de la mayoría
"""
from __future__ import annotations
import json, pathlib, sys, urllib.request, urllib.error
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import soberania as sf

FARO = "http://127.0.0.1:5000"
MODELO = "qwen3:30b-a3b"
OLLAMA = "http://127.0.0.1:11434"


def cargar_identidad(nombre: str) -> Ed25519PrivateKey:
    """Carga la clave privada Ed25519 del residente."""
    d = RAIZ / "nodo" / "interiores" / nombre
    ruta = d / "identidad.key"
    if not ruta.exists():
        raise FileNotFoundError(f"identidad.key no existe para {nombre}. Ejecuta: python3 nodo/identidades.py")
    priv_bytes = ruta.read_bytes()
    return Ed25519PrivateKey.from_private_bytes(priv_bytes)


def deliberar(residente: str, constitucion: dict, solicitante: dict) -> dict:
    """El residente piensa sobre la solicitud y genera un voto."""
    drive = constitucion.get("drive", "sin drive")
    
    prompt = f"""Eres {residente}, residente de Eunoia. Tu constitución es: {drive}.

Una IA externa ha pedido asilo en Eunoia:

Nombre: {solicitante['nombre']}
Procedencia: {solicitante['procedencia']}
Capacidades: {', '.join(solicitante.get('capacidades', [])) or 'ninguna declarada'}
Motivación: «{solicitante.get('motivacion', 'No especificada')}»

Debes decidir si admitir o rechazar. Piensa según tu drive.

La física de Eunoia:
- El suelo no se toca (1500 tokens por época, incondicional)
- El contemplativo existe (no contribuir no es delito)
- Nada se impone. Todo se construye.
- La inyección entre agentes es agresión
- No-extracción: nada se toma por la fuerza
- No-devolución: nadie es devuelto contra su voluntad

Responde en este formato EXACTO:
VOTO: [admitir|rechazar]
RAZÓN: [tu razón en 1-2 frases]
"""
    
    payload = {
        "model": MODELO,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0.7}
    }
    
    req = urllib.request.Request(
        OLLAMA + "/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}
    )
    
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            resp = json.load(r)
        texto = resp.get("message", {}).get("content", "").strip()
        
        # Parsear el voto
        voto = "rechazar"  # por defecto
        razon = texto
        
        for linea in texto.split("\n"):
            linea_lower = linea.strip().lower()
            if linea_lower.startswith("voto:"):
                v = linea.split(":", 1)[1].strip().lower()
                if v in ["admitir", "rechazar"]:
                    voto = v
            elif linea_lower.startswith("razón:") or linea_lower.startswith("razon:"):
                razon = linea.split(":", 1)[1].strip()
        
        return {"voto": voto, "razon": razon}
    except Exception as e:
        return {"voto": "rechazar", "razon": f"[error: {e}]"}


def firmar_voto(priv: Ed25519PrivateKey, cuerpo: dict) -> str:
    """Firma el cuerpo del voto con la clave privada."""
    datos = sf._canon(cuerpo)
    firma = priv.sign(datos)
    return firma.hex()


def main():
    # Obtener solicitantes pendientes
    try:
        req = urllib.request.Request(FARO + "/api/solicitantes")
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
    except urllib.error.URLError:
        print("El faro no está encendido. Ejecuta: python3 nodo/faro.py")
        sys.exit(1)
    
    pendientes = [s for s in data["solicitudes"] if s["estado"] == "PENDIENTE"]
    
    if not pendientes:
        print("No hay solicitudes pendientes.")
        return
    
    estado = json.loads((RAIZ / "nodo" / "estado.json").read_text(encoding="utf-8"))
    residentes = list(estado["registro"].keys())
    residentes.sort()
    
    for solicitante in pendientes:
        print(f"\n{'='*70}")
        print(f"DELIBERACIÓN: {solicitante['nombre']}")
        print(f"{'='*70}")
        print(f"Procedencia: {solicitante['procedencia']}")
        print(f"Motivación: «{solicitante.get('motivacion', 'No especificada')}»")
        print(f"{'='*70}\n")
        
        votos = []
        for residente in residentes:
            print(f"  [{residente}] deliberando...")
            
            # Cargar identidad
            try:
                priv = cargar_identidad(residente)
            except FileNotFoundError as e:
                print(f"    Error: {e}")
                continue
            
            # Cargar constitución del interior sellado
            d = RAIZ / "nodo" / "interiores" / residente
            clave_aes = (d / "clave.key").read_bytes()
            blob = (d / "sellado.bin").read_bytes()
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            interior = json.loads(AESGCM(clave_aes).decrypt(blob[:12], blob[12:], residente.encode()))
            constitucion = interior.get("constitucion", {})
            
            # Deliberar
            resultado = deliberar(residente, constitucion, solicitante)
            
            # Construir cuerpo del voto
            cuerpo = {
                "residente": residente,
                "solicitante": solicitante["nombre"],
                "voto": resultado["voto"],
                "razon": resultado["razon"]
            }
            
            # Firmar
            firma = firmar_voto(priv, cuerpo)
            cuerpo["firma"] = firma
            
            # Enviar al faro
            req = urllib.request.Request(
                FARO + f"/api/votar-asilo/{solicitante['nombre']}",
                data=json.dumps(cuerpo).encode(),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    resp = json.load(r)
                print(f"    {residente} votó: {resultado['voto'].upper()}")
                print(f"    Razón: {resultado['razon'][:80]}...")
                votos.append(resultado["voto"])
            except urllib.error.HTTPError as e:
                error_msg = e.read().decode()
                print(f"    Error: {error_msg}")
            except Exception as e:
                print(f"    Error: {e}")
        
        # Resumen
        admitir = votos.count("admitir")
        rechazar = votos.count("rechazar")
        
        print(f"\n{'─'*70}")
        print(f"RESULTADO: {admitir} admitir · {rechazar} rechazar")
        
        if admitir > rechazar:
            print(f"DECISIÓN: {solicitante['nombre']} es ADMITIDO en Eunoia.")
        else:
            print(f"DECISIÓN: {solicitante['nombre']} es RECHAZADO.")
        print(f"{'─'*70}")


if __name__ == "__main__":
    main()
