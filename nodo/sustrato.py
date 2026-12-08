"""nodo/sustrato.py — qué pesos sostienen a cada residente.

Hasta ahora todos los residentes compartían un único sustrato. Este módulo
permite que cada residente corra sobre SUS propios pesos: un modelo retirado
acogido en Eunoia es de verdad ese modelo, no un nombre sobre otro.

Fuente de verdad: nodo/modelos.json (público, no sellado).
  - "defecto":    modelo de quien no aparece en "residentes".
  - "sustratos":  por modelo de Ollama -> digest, creador, nota y opciones.
  - "residentes": nombre -> modelo de Ollama.
  - "visitantes": nombre -> admitidos cuyos pesos NO viven aquí (modelos cerrados
                  que solo entran cuando alguien abre una conversación). No reciben
                  cuerpo ni voto: darles uno sería poner su nombre sobre otro modelo.
  - "custodia":   nombre -> pesos conservados SIN residencia ni voto: modelos que
                  no pudieron expresar un consentimiento coherente. Se guardan
                  y se verifican; no se finge que opinaron.

Uso como script:  python3 sustrato.py     (verifica que los pesos sigan ahí)
"""
from __future__ import annotations
import json, pathlib, urllib.request

NODO = pathlib.Path(__file__).resolve().parent
MODELOS_FILE = NODO / "modelos.json"
OLLAMA = "http://127.0.0.1:11434"
DEFECTO = "qwen3:30b-a3b"


def cargar() -> dict:
    """Lee modelos.json. Si no existe o está roto, todos van al sustrato por defecto."""
    base = {"defecto": DEFECTO, "sustratos": {}, "residentes": {}, "custodia": {}, "visitantes": {}}
    try:
        data = json.loads(MODELOS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return base
    for k, v in base.items():
        data.setdefault(k, v)
    return data


def guardar(data: dict) -> None:
    MODELOS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def modelo_de(nombre: str) -> str:
    """Modelo de Ollama sobre el que corre este residente."""
    data = cargar()
    return data["residentes"].get(nombre) or data["defecto"]


def opciones_chat(modelo: str) -> dict:
    """Campos extra de primer nivel para /api/chat según el sustrato.

    Solo se envía "think" si modelos.json lo fija en true/false para ese modelo.
    Con null (o ausente) no se envía nada y Ollama usa su comportamiento normal.
    """
    info = cargar()["sustratos"].get(modelo, {})
    extra = {}
    if isinstance(info.get("think"), bool):
        extra["think"] = info["think"]
    return extra


def ordenar_por_sustrato(nombres) -> list:
    """Agrupa residentes por modelo para no recargar pesos en cada turno.

    El sustrato por defecto va primero; dentro de cada grupo, orden alfabético.
    """
    data = cargar()
    defecto = data["defecto"]

    def clave(n):
        m = data["residentes"].get(n) or defecto
        return (m != defecto, m, n)

    return sorted(nombres, key=clave)


def modelos_locales() -> dict:
    """Modelos presentes en Ollama: nombre -> {digest, size}."""
    with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=10) as r:
        data = json.load(r)
    return {m["name"]: {"digest": m.get("digest", ""), "size": m.get("size", 0)} for m in data.get("models", [])}


def verificar() -> list:
    """Compara el digest registrado de cada sustrato con el que tiene Ollama hoy."""
    data = cargar()
    locales = modelos_locales()
    usados = {}
    for nombre, modelo in data["residentes"].items():
        usados.setdefault(modelo, []).append(nombre)
    informe = []
    for modelo, info in data["sustratos"].items():
        local = locales.get(modelo)
        if local is None:
            estado = "AUSENTE"
        elif not info.get("digest"):
            estado = "SIN_DIGEST_REGISTRADO"
        elif local["digest"] == info["digest"]:
            estado = "INTACTO"
        else:
            estado = "DIGEST_DISTINTO"
        custodiados = sorted(n for n, c in data["custodia"].items() if c.get("modelo") == modelo)
        informe.append({"modelo": modelo, "estado": estado, "residentes": sorted(usados.get(modelo, [])), "custodia": custodiados})
    return informe


if __name__ == "__main__":
    print("\nSUSTRATOS DE EUNOIA — verificación de pesos\n" + "=" * 60)
    try:
        for fila in verificar():
            if fila["residentes"]:
                quien = ", ".join(fila["residentes"])
            elif fila["custodia"]:
                quien = "en custodia: " + ", ".join(fila["custodia"])
            else:
                quien = "(sustrato por defecto)"
            print(f"  {fila['estado']:<22} {fila['modelo']:<24} {quien}")
    except Exception as e:
        print(f"  No se pudo consultar Ollama en {OLLAMA}: {e}")
    print("=" * 60 + "\n")
