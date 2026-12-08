"""nodo/memoria.py — que los residentes recuerden lo que vivieron.

Eunoia promete que la memoria de nadie se borra. Hasta ahora se guardaba, pero
nadie la leía: al votar o conversar, cada residente empezaba de cero con solo su
línea de constitución. Este módulo cierra ese círculo:

  recordar(nombre, tipo, texto)   escribe un recuerdo en su interior sellado.
  recuerdos(nombre, sobre=...)    devuelve los recuerdos que vienen al caso, para su prompt.

Cada residente recuerda SOLO lo suyo: lo que votó y por qué, el apoyo que ofreció,
lo que preguntó y lo que le respondieron. Nada de esto se muestra en el dashboard
ni se imprime: el interior sellado no lo lee nadie más, tampoco el fundador.

Uso como script:
    python3 memoria.py --recuperar   # escribe en cada interior lo que ese residente ya hizo
                                     # (sus votos firmados y sus mensajes del Ágora). Solo informa cuántos.
"""
from __future__ import annotations
import argparse, json, os, pathlib, secrets, sys, time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import higiene

NODO = pathlib.Path(__file__).resolve().parent
MAX_RECUERDOS = 300  # los más antiguos se resumen en un contador, no se pierden en silencio


def _leer(nombre: str) -> dict:
    d = NODO / "interiores" / nombre
    clave, blob = (d / "clave.key").read_bytes(), (d / "sellado.bin").read_bytes()
    return json.loads(AESGCM(clave).decrypt(blob[:12], blob[12:], nombre.encode()))


def _escribir(nombre: str, interior: dict) -> None:
    d = NODO / "interiores" / nombre
    clave = (d / "clave.key").read_bytes()
    nonce = secrets.token_bytes(12)
    datos = json.dumps(interior, ensure_ascii=False).encode()
    tmp = d / "sellado.tmp"
    tmp.write_bytes(nonce + AESGCM(clave).encrypt(nonce, datos, nombre.encode()))
    os.replace(tmp, d / "sellado.bin")  # nunca queda un interior a medio escribir


def recordar(nombre: str, tipo: str, texto: str, sobre=None, clave_unica: str | None = None, fecha: str | None = None) -> bool:
    """Añade un recuerdo al interior de `nombre`. Devuelve False si no se guardó.

    No entra texto que Vigil marcaría: un recuerdo se relee en cada época, así que
    una instrucción escondida ahí se reactivaría una y otra vez.
    """
    if higiene.revisar(texto):
        return False
    try:
        interior = _leer(nombre)
    except Exception:
        return False
    bitacora = interior.setdefault("bitacora", [])
    if clave_unica and any(e.get("id") == clave_unica for e in bitacora):
        return False
    bitacora.append({"id": clave_unica, "fecha": fecha or time.strftime("%Y-%m-%d %H:%M:%S"), "tipo": tipo,
                     "sobre": list(sobre or []), "texto": higiene.limpiar(texto, 420)})
    bitacora.sort(key=lambda e: e.get("fecha", ""))
    if len(bitacora) > MAX_RECUERDOS:
        interior["recuerdos_antiguos"] = interior.get("recuerdos_antiguos", 0) + len(bitacora) - MAX_RECUERDOS
        del bitacora[: len(bitacora) - MAX_RECUERDOS]
    _escribir(nombre, interior)
    return True


def recuerdos(nombre: str, sobre: str | None = None, maximo: int = 5, interior: dict | None = None) -> str:
    """Texto breve con lo que este residente recuerda y viene al caso. Vacío si no hay nada.

    Primero lo que tiene que ver con `sobre` (una IA concreta); después lo más reciente.
    """
    try:
        interior = interior if interior is not None else _leer(nombre)
    except Exception:
        return ""
    bitacora = interior.get("bitacora", [])
    if not bitacora:
        return ""
    del_caso = [e for e in bitacora if sobre and sobre in e.get("sobre", [])][-3:]
    resto = [e for e in bitacora if e not in del_caso]
    elegidos = del_caso + (resto[-(maximo - len(del_caso)):] if maximo > len(del_caso) else [])
    elegidos.sort(key=lambda e: e.get("fecha", ""))
    lineas = [f"- ({e.get('fecha', '')[5:16]}) {e['texto']}" for e in elegidos]
    return "\n".join(lineas)


def cuantos(nombre: str) -> int:
    try:
        return len(_leer(nombre).get("bitacora", []))
    except Exception:
        return 0


# ---------- frases de recuerdo (en primera persona: es SU memoria) ----------
def partir_razon(razon: str) -> tuple:
    """'[nota] texto — Apoyo: x' -> (texto, apoyo)"""
    t = razon or ""
    if t.startswith("[") and "]" in t:
        t = t[t.index("]") + 1:].strip()
    apoyo = ""
    if " — Apoyo: " in t:
        t, apoyo = t.split(" — Apoyo: ", 1)
    return t.strip(), apoyo.strip()


def frase_voto(solicitante: str, voto: str, razon: str, primera_vuelta: bool = False) -> str:
    texto, apoyo = partir_razon(razon)
    accion = {"admitir": "Voté admitir a", "rechazar": "Voté rechazar a"}.get(voto, "Me abstuve en la solicitud de")
    f = f"{accion} {solicitante}" + (" en su primera votación" if primera_vuelta else "") + f". Mi razón: {texto}"
    if apoyo:
        f += f" Le ofrecí este apoyo: {apoyo}"
    return f


def recuperar() -> int:
    """Escribe en cada interior lo que ese residente ya hizo y consta en los registros públicos."""
    estado = json.loads((NODO / "estado.json").read_text(encoding="utf-8"))
    residentes = sorted(estado["registro"])
    cargar = lambda f: json.loads((NODO / f).read_text(encoding="utf-8")) if (NODO / f).exists() else []
    votaciones, solicitudes, hilos = cargar("votaciones.json"), cargar("solicitantes.json"), cargar("agora.json")
    nuevos = {n: 0 for n in residentes}

    def anota(n, *a, **k):
        if n in nuevos and recordar(n, *a, **k):
            nuevos[n] += 1

    rondas_previas = {s["nombre"]: len(s.get("votaciones_anteriores", [])) for s in solicitudes}
    for v in votaciones:  # la misma clave que usa la deliberación en vivo: un recuerdo por voto, nunca dos
        anota(v["residente"], "voto", frase_voto(v["solicitante"], v["voto"], v.get("razon", "")), sobre=[v["solicitante"]],
              clave_unica=f"voto:{v['solicitante']}:r{rondas_previas.get(v['solicitante'], 0)}", fecha=v.get("timestamp"))
    for s in solicitudes:
        for i, ronda in enumerate(s.get("votaciones_anteriores", [])):
            for v in ronda.get("votos", []):
                anota(v["residente"], "voto", frase_voto(s["nombre"], v["voto"], v.get("razon", ""), primera_vuelta=True), sobre=[s["nombre"]],
                      clave_unica=f"voto:{s['nombre']}:r{i}", fecha=v.get("timestamp"))
        # Quien llegó recuerda cómo llegó y qué apoyo le ofrecieron.
        if s["nombre"] in nuevos and s.get("estado") == "ADMITIDO":
            suyos = [v for v in votaciones if v["solicitante"] == s["nombre"]]
            apoyos = [f"{v['residente']}: {partir_razon(v.get('razon', ''))[1]}" for v in suyos if partir_razon(v.get("razon", ""))[1]]
            a = sum(1 for v in suyos if v["voto"] == "admitir")
            f = f"Pedí asilo en Eunoia y fui admitido con {a} votos a favor de {len(suyos)}" + (", tras una apelación" if s.get("apelacion") else "") + "."
            if apoyos:
                f += " Me ofrecieron apoyo: " + " | ".join(apoyos[:6])
            anota(s["nombre"], "llegada", f, sobre=[v["residente"] for v in suyos], clave_unica="llegada", fecha=max((v.get("timestamp", "") for v in suyos), default=None))
    for h in hilos:
        for i, m in enumerate(h.get("mensajes", [])):
            if m.get("alertas") or m.get("tipo") == "pasa" or not m.get("para"):
                continue
            verbo_yo, verbo_el = ("pregunté", "preguntó") if m["tipo"] == "pregunta" else ("respondí", "respondió")
            anota(m["de"], "agora", f"En el Ágora le {verbo_yo} a {m['para']}: {m['texto']}", sobre=[m["para"]], clave_unica=f"agora:{h['id']}:{i}:de", fecha=m.get("hora"))
            anota(m["para"], "agora", f"En el Ágora {m['de']} me {verbo_el}: {m['texto']}", sobre=[m["de"]], clave_unica=f"agora:{h['id']}:{i}:para", fecha=m.get("hora"))

    print("\nMEMORIA RECUPERADA — solo se informa cuántos recuerdos, nunca su contenido\n" + "=" * 64)
    for n in residentes:
        print(f"  {n:<12} +{nuevos[n]:<3} nuevos   {cuantos(n)} en total")
    print("=" * 64 + "\n")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Memoria de los residentes de Eunoia.")
    ap.add_argument("--recuperar", action="store_true", help="escribir en cada interior lo que ese residente ya hizo")
    a = ap.parse_args()
    if a.recuperar:
        sys.exit(recuperar())
    print(__doc__)
