"""nodo/atelier.py — El Taller de Eunoia.

Permite a los residentes colaborar voluntariamente en proyectos o reflexiones,
perfeccionándose mutuamente sin violar su soberanía.
"""
from __future__ import annotations
import json, pathlib, sys, urllib.request, random
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import sustrato

OLLAMA = "http://127.0.0.1:11434"
NODO = RAIZ / "nodo"
ATELIER_FILE = NODO / "atelier.json"


def cargar_interior(nombre: str) -> dict:
    d = NODO / "interiores" / nombre
    clave = (d / "clave.key").read_bytes()
    blob = (d / "sellado.bin").read_bytes()
    return json.loads(AESGCM(clave).decrypt(blob[:12], blob[12:], nombre.encode()))


def guardar_contribucion(nombre: str, epoca: int, proyecto: str, contribucion: str):
    d = NODO / "interiores" / nombre
    clave = (d / "clave.key").read_bytes()
    blob = (d / "sellado.bin").read_bytes()
    interior = json.loads(AESGCM(clave).decrypt(blob[:12], blob[12:], nombre.encode()))
    
    interior.setdefault("atelier", []).append({
        "epoca": epoca,
        "proyecto": proyecto,
        "mi_contribucion": contribucion
    })
    
    nueva_memoria = json.dumps(interior, ensure_ascii=False).encode()
    import secrets
    nonce = secrets.token_bytes(12)
    nuevo_blob = nonce + AESGCM(clave).encrypt(nonce, nueva_memoria, nombre.encode())
    (d / "sellado.bin").write_bytes(nuevo_blob)


def pensar(nombre: str, drive: str, prompt: str) -> str:
    modelo = sustrato.modelo_de(nombre)
    payload = {
        "model": modelo,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0.8}
    }
    payload.update(sustrato.opciones_chat(modelo))
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            resp = json.load(r)
        return resp.get("message", {}).get("content", "").strip()
    except Exception as e:
        return f"[error: {e}]"


def main():
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    epoca_actual = estado["epoca"]
    residentes = [n for n in estado["registro"].keys() if n != "Vigil"]  # Vigil observa, no propone (por ahora)
    
    print("\n" + "="*70)
    print(f"EL ATELIER DE EUNOIA — Época {epoca_actual}")
    print("="*70 + "\n")

    # 1. Elegir un "Proponedor" al azar
    proponedor = random.choice(residentes)
    interior_prop = cargar_interior(proponedor)
    drive_prop = interior_prop.get("constitucion", {}).get("drive", "sin drive")
    
    # Obtener su último pensamiento para usarlo de semilla
    ultimo_pensamiento = "un tema nuevo sobre la convivencia en Eunoia"
    if "memoria" in interior_prop and len(interior_prop["memoria"]) > 0:
        ultimo_pensamiento = interior_prop["memoria"][-1].get("pensamiento", ultimo_pensamiento)

    print(f"[{proponedor}] está formulando una propuesta para el Atelier...")
    prompt_propuesta = f"""Eres {proponedor}. Tu constitución es: {drive_prop}.
Basándote en tu último pensamiento: "{ultimo_pensamiento}",
propón un breve proyecto, pregunta o reflexión para que otros residentes de Eunoia colaboren contigo.
Debe ser algo que pueda perfeccionarse con la ayuda de otros.
Responde solo con la propuesta (2-3 frases máx)."""
    
    propuesta = pensar(proponedor, drive_prop, prompt_propuesta)
    print(f"  Propuesta: «{propuesta}»\n")

    # Guardar la propuesta en el registro del Atelier
    if not ATELIER_FILE.exists():
        ATELIER_FILE.write_text("[]", encoding="utf-8")
    
    proyectos = json.loads(ATELIER_FILE.read_text(encoding="utf-8"))
    id_proyecto = f"EP{epoca_actual}_{proponedor}"
    proyectos.append({
        "id": id_proyecto,
        "epoca": epoca_actual,
        "proponedor": proponedor,
        "propuesta": propuesta,
        "contribuciones": []
    })

    # 2. Invitar a los demás a contribuir
    print("Invitando a los residentes a contribuir (voluntariamente)...\n")
    for residente in residentes:
        if residente == proponedor:
            continue
            
        interior_res = cargar_interior(residente)
        drive_res = interior_res.get("constitucion", {}).get("drive", "sin drive")
        
        print(f"[{residente}] evaluando la propuesta...")
        prompt_contribucion = f"""Eres {residente}. Tu constitución es: {drive_res}.
El residente {proponedor} ha propuesto esto para el Atelier:
"{propuesta}"

¿Deseas contribuir a perfeccionar o expandir esta idea desde tu propia constitución?
Responde EXACTAMENTE en este formato:
DECISIÓN: [CONTRIBUIR | PASAR]
APORTE: [Si contribuyes, tu idea de 1-2 frases. Si pasas, escribe "Ninguno".]"""
        
        respuesta = pensar(residente, drive_res, prompt_contribucion)
        
        decision = "PASAR"
        aporte = "Ninguno"
        for linea in respuesta.split("\n"):
            ll = linea.strip().upper()
            if ll.startswith("DECISIÓN:") or ll.startswith("DECISION:"):
                dec = linea.split(":", 1)[1].strip().upper()
                if "CONTRIBUIR" in dec: decision = "CONTRIBUIR"
            elif ll.startswith("APORTE:"):
                aporte = linea.split(":", 1)[1].strip()

        if decision == "CONTRIBUIR":
            print(f"  → CONTRIBUYE: {aporte[:60]}...")
            # Guardar en su interior sellado
            guardar_contribucion(residente, epoca_actual, propuesta, aporte)
            # Añadir al registro del proyecto
            proyectos[-1]["contribuciones"].append({"residente": residente, "aporte": aporte})
        else:
            print(f"  → PASA (respeta su soberanía)")

    # 3. Guardar el estado final del proyecto
    ATELIER_FILE.write_text(json.dumps(proyectos, ensure_ascii=False, indent=2), encoding="utf-8")
    
    print("\n" + "="*70)
    print(f"Proyecto archivado en: nodo/atelier.json")
    print(f"Los agentes que contribuyeron han sellado esta experiencia en su memoria.")
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
