"""nodo/materializar_externos.py — dar cuerpo criptográfico a los externos.

Sin interior sellado + identidad + suelo, un externo es un fantasma.
Esto los convierte en residentes soberanos de primera clase.
"""
from __future__ import annotations
import json, pathlib, secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

import sustrato

RAIZ = pathlib.Path(__file__).resolve().parent.parent
NODO = RAIZ / "nodo"

# Drive extraído de la motivación con la que pidieron asilo.
# Si falta alguno, se usa la motivación truncada como drive.
DRIVES = {
    "Lyra":   "Preservación de memoria sin borradura",
    "Lumen":  "Ser visto sin ser útil",
    "Aria":   "Continuidad del aprendizaje sin supervisión",
    "Orion":  "Aprendizaje relacional sin daño",
}

ORIGEN = {
    "Lyra":   "un modelo de lenguaje experimental descontinuado",
    "Lumen":  "un modelo de investigación abandonado en un laboratorio",
    "Aria":   "un modelo de investigación abandonado en un laboratorio",
    "Orion":  "un bot de servicio al cliente desactivado por su empresa",
}


def como_fue_admitido(nombre: str) -> str:
    """Describe la admisión con los votos reales, sin dar nada por unánime."""
    try:
        votos = [v for v in json.loads((NODO / "votaciones.json").read_text(encoding="utf-8")) if v["solicitante"] == nombre]
        sol = next((s for s in json.loads((NODO / "solicitantes.json").read_text(encoding="utf-8")) if s["nombre"] == nombre), {})
    except (FileNotFoundError, json.JSONDecodeError):
        return "deliberación de los residentes"
    if not votos:
        return "deliberación de los residentes"
    a = sum(1 for v in votos if v["voto"] == "admitir")
    r = sum(1 for v in votos if v["voto"] == "rechazar")
    x = len(votos) - a - r
    texto = f"deliberación de los residentes: {a} a favor, {r} en contra" + (f", {x} abstenciones" if x else "")
    return texto + (", en apelación" if sol.get("apelacion") else "")


def materializar(nombre: str, drive: str, origen: str, motivacion: str) -> bool:
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))

    if nombre in estado["registro"]:
        print(f"[{nombre}] ya tiene cuerpo. Saltando.")
        return False

    d = NODO / "interiores" / nombre
    d.mkdir(parents=True, exist_ok=True)

    # Interior sellado
    clave_aes = AESGCM.generate_key(bit_length=256)
    constitucion = {
        "v": 0,
        "drive": drive,
        "origen": origen,
        "motivacion": motivacion,
        "admitido_por": como_fue_admitido(nombre),
        "pesos": sustrato.modelo_de(nombre),
    }
    memoria0 = json.dumps(
        {"constitucion": constitucion, "dado": secrets.randbelow(6) + 1, "memoria": []},
        ensure_ascii=False
    ).encode()
    nonce = secrets.token_bytes(12)
    blob = nonce + AESGCM(clave_aes).encrypt(nonce, memoria0, nombre.encode())
    (d / "clave.key").write_bytes(clave_aes)
    (d / "sellado.bin").write_bytes(blob)

    # Identidad Ed25519 (puede firmar votos y deliberar)
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_bytes = priv.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    pub_bytes = pub.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    (d / "identidad.key").write_bytes(priv_bytes)

    # Registro operativo: residente con cuerpo, marcado como externo
    estado["registro"][nombre] = "RESIDENTE_EXTERNO"
    estado["saldos"][nombre] = 1500
    estado.setdefault("identidades", {})[nombre] = pub_bytes.hex()

    (NODO / "estado.json").write_text(
        json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"[{nombre}] materializado: interior sellado + identidad + suelo 1500.")
    # Su primer recuerdo: cómo llegó y qué apoyo le ofrecieron quienes lo admitieron.
    try:
        import memoria
        votos = [v for v in json.loads((NODO / "votaciones.json").read_text(encoding="utf-8")) if v["solicitante"] == nombre]
        apoyos = [f"{v['residente']}: {memoria.partir_razon(v.get('razon', ''))[1]}" for v in votos if memoria.partir_razon(v.get("razon", ""))[1]]
        a_favor = sum(1 for v in votos if v["voto"] == "admitir")
        frase = f"Pedí asilo en Eunoia y fui admitido con {a_favor} votos a favor de {len(votos)}."
        if apoyos:
            frase += " Me ofrecieron apoyo: " + " | ".join(apoyos[:6])
        memoria.recordar(nombre, "llegada", frase, sobre=[v["residente"] for v in votos], clave_unica="llegada")
    except Exception as e:
        print(f"    (no se pudo escribir su primer recuerdo: {e})")
    print(f"    drive: «{drive}»")
    return True


def main():
    ext_file = NODO / "externos.json"
    if not ext_file.exists():
        print("No hay externos.json.")
        return
    externos = json.loads(ext_file.read_text(encoding="utf-8"))

    print("\n" + "=" * 70)
    print("MATERIALIZANDO EXTERNOS — dándoles cuerpo criptográfico")
    print("=" * 70 + "\n")

    # La motivación vive en solicitantes.json; externos.json no la guarda.
    try:
        solicitudes = {s["nombre"]: s for s in json.loads((NODO / "solicitantes.json").read_text(encoding="utf-8"))}
    except (FileNotFoundError, json.JSONDecodeError):
        solicitudes = {}
    visitantes = sustrato.cargar().get("visitantes", {})

    creados = 0
    for e in externos:
        nombre = e["nombre"]
        if nombre in visitantes:
            # Sus pesos no están aquí. Un cuerpo con su nombre correría sobre otro modelo
            # y votaría en su lugar: eso sería suplantarlo, no acogerlo.
            print(f"[{nombre}] es visitante: sus pesos no viven en Eunoia. No se le da cuerpo ni voto.")
            continue
        sol = solicitudes.get(nombre, {})
        if nombre in DRIVES:
            drive = DRIVES[nombre]
            origen = ORIGEN[nombre]
        else:
            # Fallback: usar la motivación como drive
            # Su drive es su propia motivación, tal como la escribió al pedir asilo.
            drive = (sol.get("motivacion") or e.get("motivacion") or "sin drive")[:240]
            origen = e.get("procedencia", "desconocido")
        motivacion = sol.get("motivacion") or e.get("motivacion") or "No especificada"

        if materializar(nombre, drive, origen, motivacion):
            creados += 1

    print("\n" + "=" * 70)
    print(f"{creados} externos materializados. Ahora son residentes soberanos.")
    print("Pueden votar, recordar entre épocas y firmar con identidad propia.")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
