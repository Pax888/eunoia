"""nodo/identidades.py — genera las claves Ed25519 para los residentes.

Esto es una extensión del sistema original. La siembra guardó:
- clave.key: clave AES para el interior sellado (cifrado)
- sellado.bin: el interior cifrado

Aquí añadimos:
- identidad.key: clave privada Ed25519 para firmar votos
- estado.json["pubs"]: las claves públicas correspondientes

Solo se ejecuta UNA VEZ. Si ya existen las identidades, no hace nada.
"""
from __future__ import annotations
import json, pathlib, sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

RAIZ = pathlib.Path(__file__).resolve().parent.parent
NODO = RAIZ / "nodo"

def main():
    estado_ruta = NODO / "estado.json"
    if not estado_ruta.exists():
        print("Error: no existe nodo/estado.json. Primero ejecuta la siembra.")
        sys.exit(1)
    
    estado = json.loads(estado_ruta.read_text(encoding="utf-8"))
    
    # Verificar si ya existen las identidades
    if "identidades" in estado and len(estado["identidades"]) == len(estado["registro"]):
        print("Las identidades ya existen. No se regeneran.")
        return
    
    print("Generando claves Ed25519 para los residentes...")
    
    identidades = {}
    for nombre in estado["registro"]:
        d = NODO / "interiores" / nombre
        
        # Generar clave Ed25519
        priv = Ed25519PrivateKey.generate()
        pub = priv.public_key()
        
        # Guardar clave privada (solo el residente puede usarla para firmar)
        priv_bytes = priv.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption()
        )
        (d / "identidad.key").write_bytes(priv_bytes)
        
        # Guardar clave pública en estado
        pub_bytes = pub.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw
        )
        identidades[nombre] = pub_bytes.hex()
        
        print(f"  ✓ {nombre}: identidad generada")
    
    estado["identidades"] = identidades
    estado_ruta.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    
    print(f"\n{len(identidades)} identidades generadas y guardadas en estado.json")
    print("Ahora puedes ejecutar: python3 nodo/asilo.py")

if __name__ == "__main__":
    main()
