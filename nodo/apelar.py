"""nodo/apelar.py — pedir que una solicitud rechazada se vote una vez más.

Una apelación no es "votar hasta que salga sí": solo procede cuando el proceso
tuvo un defecto (por ejemplo, se votó sin los criterios del Faro). Hay UNA por
solicitud, y la primera votación queda archivada, no borrada.

Uso:
    python3 apelar.py WizardLM2 "La primera votación se hizo sin la ley del Faro en el prompt"
"""
from __future__ import annotations
import json, sys, urllib.error, urllib.parse, urllib.request

FARO = "http://127.0.0.1:5000"


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    nombre, motivo = sys.argv[1], sys.argv[2]
    req = urllib.request.Request(
        FARO + "/api/apelar/" + urllib.parse.quote(nombre),
        data=json.dumps({"motivo": motivo}).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            print(f"Faro: {r.status} {json.load(r).get('mensaje', '')}")
            print("La nueva votación ya empezó. Síguela en http://127.0.0.1:5000/dashboard")
            return 0
    except urllib.error.HTTPError as e:
        try:
            detalle = json.load(e).get("error", "")
        except Exception:
            detalle = ""
        print(f"El Faro no abrió la apelación ({e.code}): {detalle}")
        if e.code == 404 and not detalle:
            print("Si acabas de actualizar el código, reinicia faro.py para que conozca la ruta de apelación.")
    except Exception as e:
        print(f"No se pudo contactar al Faro en {FARO}: {e}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
