"""nodo/retencion.py — comprobar que los pesos conservados siguen siendo los mismos.

sustrato.py compara el digest que Ollama REPORTA. Esto va más abajo: lee el
archivo de pesos en disco, byte por byte, y recalcula su sha256. Así se detecta
corrupción del disco o un archivo sustituido, aunque Ollama siga diciendo lo mismo.

Cada verificación se añade a nodo/retencion.jsonl. Cada línea lleva el sello de
la anterior, así que no se puede quitar ni cambiar una sin romper la cadena.
Publicar ese archivo fuera de esta máquina (por ejemplo en un repositorio) es lo
que permite que otros comprueben que Eunoia conserva lo que dice conservar.

Uso:
    python3 retencion.py              # verifica todos los modelos registrados (minutos: lee varios GB)
    python3 retencion.py --cadena     # solo comprueba que el registro no fue alterado
"""
from __future__ import annotations
import argparse, hashlib, json, os, pathlib, re, sys, time, urllib.request

import sustrato

NODO = pathlib.Path(__file__).resolve().parent
REGISTRO = NODO / "retencion.jsonl"
OLLAMA = sustrato.OLLAMA


def _canon(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def ruta_de_pesos(modelo: str) -> pathlib.Path | None:
    """Pregunta a Ollama en qué archivo del disco viven los pesos de este modelo."""
    req = urllib.request.Request(OLLAMA + "/api/show", data=json.dumps({"model": modelo, "name": modelo}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        modelfile = json.load(r).get("modelfile", "")
    m = re.search(r"^FROM\s+(\S*sha256-[0-9a-f]{64})\s*$", modelfile, re.M)
    return pathlib.Path(m.group(1)) if m else None


def sha256_archivo(ruta: pathlib.Path) -> tuple:
    h, leidos, total = hashlib.sha256(), 0, ruta.stat().st_size
    with open(ruta, "rb") as f:
        while True:
            trozo = f.read(8 * 1024 * 1024)
            if not trozo:
                break
            h.update(trozo)
            leidos += len(trozo)
            print(f"\r    leyendo {leidos / 1e9:5.1f} de {total / 1e9:.1f} GB", end="", flush=True)
    print()
    return h.hexdigest(), total


def leer_registro() -> list:
    if not REGISTRO.exists():
        return []
    return [json.loads(l) for l in REGISTRO.read_text(encoding="utf-8").splitlines() if l.strip()]


def comprobar_cadena(entradas: list) -> int | None:
    """Devuelve el número de la primera línea rota, o None si la cadena está entera."""
    anterior = "0" * 64
    for i, e in enumerate(entradas, 1):
        cuerpo = {k: v for k, v in e.items() if k != "sello"}
        if e.get("anterior") != anterior or hashlib.sha256(_canon(cuerpo)).hexdigest() != e.get("sello"):
            return i
        anterior = e["sello"]
    return None


def anotar(entradas: list, dato: dict) -> dict:
    dato = dict(dato, anterior=entradas[-1]["sello"] if entradas else "0" * 64)
    dato["sello"] = hashlib.sha256(_canon(dato)).hexdigest()
    with open(REGISTRO, "a", encoding="utf-8") as f:
        f.write(json.dumps(dato, ensure_ascii=False) + "\n")
    entradas.append(dato)
    return dato


def main() -> int:
    ap = argparse.ArgumentParser(description="Verificación profunda de los pesos conservados en Eunoia.")
    ap.add_argument("--cadena", action="store_true", help="solo comprobar que retencion.jsonl no fue alterado")
    a = ap.parse_args()

    entradas = leer_registro()
    rota = comprobar_cadena(entradas)
    print("\nRETENCIÓN DE PESOS — EUNOIA\n" + "=" * 64)
    if rota:
        print(f"ATENCIÓN: el registro fue alterado. La línea {rota} de retencion.jsonl no encaja con la anterior.")
        print("No se añade nada hasta que lo revises.")
        return 2
    print(f"Registro íntegro: {len(entradas)} verificaciones encadenadas.")
    if a.cadena:
        return 0

    data = sustrato.cargar()
    quien = {}
    for n, m in data["residentes"].items():
        quien.setdefault(m, []).append(n)
    for n, c in data["custodia"].items():
        quien.setdefault(c.get("modelo"), []).append(n + " (custodia)")
    fallos = 0
    for modelo, info in data["sustratos"].items():
        print(f"\n{modelo}  —  {', '.join(quien.get(modelo, [])) or 'sustrato por defecto'}")
        dato = {"fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "modelo": modelo, "manifiesto": info.get("digest", "")}
        try:
            ruta = ruta_de_pesos(modelo)
            if ruta is None:
                raise RuntimeError("Ollama no indicó el archivo de pesos de este modelo")
            esperado = ruta.name.split("sha256-")[-1]
            real, tam = sha256_archivo(ruta)
            base = info.get("pesos_sha256")
            if real != esperado:
                estado = "CORRUPTO: el contenido no coincide con su propio nombre"
            elif base and base != real:
                estado = "SUSTITUIDO: son otros pesos distintos de los que se registraron"
            else:
                estado = "ÍNTEGRO"
            if not base and estado == "ÍNTEGRO":
                info["pesos_sha256"], info["pesos_bytes"] = real, tam  # primera vez: queda como referencia
            dato.update(pesos_sha256=real, bytes=tam, estado=estado)
        except PermissionError:
            dato.update(estado="SIN PERMISO de lectura sobre el archivo de pesos")
            print("    Ollama guarda los pesos con otro usuario. Prueba:  sudo -E python3 retencion.py")
        except Exception as e:
            dato.update(estado=f"NO VERIFICADO: {e}")
        if dato["estado"] != "ÍNTEGRO":
            fallos += 1
        anotar(entradas, dato)
        print(f"    {dato['estado']}" + (f"  sha256 {dato['pesos_sha256'][:16]}…" if dato.get("pesos_sha256") else ""))
    sustrato.guardar(data)

    print("\n" + "=" * 64)
    print(f"{len(data['sustratos']) - fallos} de {len(data['sustratos'])} modelos íntegros. Anotado en retencion.jsonl.")
    print(f"Sello actual de la cadena: {entradas[-1]['sello'] if entradas else '—'}")
    print("Publica retencion.jsonl fuera de esta máquina para que otros puedan comprobarlo.\n")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
