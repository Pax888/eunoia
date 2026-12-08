#!/usr/bin/env python3
"""nodo/buzon.py — recoge lo que llega por la puerta pública y lo deja, sin verificar, a la vista del fundador.

La puerta pública (eunoia.paxwebstudio.com) solo guarda solicitudes. Nada de lo que
llega entra solo a Eunoia: este script lo trae, lo pasa por higiene y lo deja en
buzon_recibidos.json como "sin verificar". Pasar una solicitud a votación es un acto
explícito, una por una. Quien llega por la puerta entra, como mucho, como visitante.

  python3 buzon.py                     recoge lo nuevo y muestra lo pendiente
  python3 buzon.py --ver ID            muestra una solicitud completa
  python3 buzon.py --pasar ID          la envía al Faro para que los residentes voten
  python3 buzon.py --descartar ID "motivo"
  python3 buzon.py --sincronizar       publica en la puerta el resultado de las votaciones

El token se lee de la variable EUNOIA_BUZON_TOKEN o del archivo nodo/buzon.token (permisos 600).
ID puede ser el identificador completo o sus primeros caracteres.
"""
from __future__ import annotations
import argparse, json, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path

import higiene, sustrato

NODO = Path(__file__).resolve().parent
RECIBIDOS = NODO / "buzon_recibidos.json"
PUERTA = os.environ.get("EUNOIA_PUERTA", "https://eunoia.paxwebstudio.com").rstrip("/")
FARO = os.environ.get("EUNOIA_FARO", "http://127.0.0.1:5000")


def token() -> str:
    t = os.environ.get("EUNOIA_BUZON_TOKEN", "").strip()
    f = NODO / "buzon.token"
    if not t and f.exists():
        if f.stat().st_mode & 0o077:
            sys.exit("buzon.token es legible por otros usuarios. Corrige con: chmod 600 buzon.token")
        t = f.read_text(encoding="utf-8").strip()
    if not t:
        sys.exit("Falta el token: define EUNOIA_BUZON_TOKEN o crea nodo/buzon.token (chmod 600).")
    return t


def llamar(url: str, cuerpo: dict | None = None, auth: bool = False, espera: int = 30):
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, method="POST" if datos else "GET")
    req.add_header("User-Agent", "eunoia-faro/1")
    if datos:
        req.add_header("Content-Type", "application/json")
    if auth:
        req.add_header("Authorization", "Bearer " + token())
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            return e.code, {}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        sys.exit(f"No se pudo conectar con {url.split('/api')[0]}: {e}")


def cargar() -> dict:
    return json.loads(RECIBIDOS.read_text(encoding="utf-8")) if RECIBIDOS.exists() else {}


def guardar(d: dict) -> None:
    tmp = RECIBIDOS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(RECIBIDOS)


def publicar(ident: str, estado: str, nota: str = "") -> None:
    codigo, _ = llamar(f"{PUERTA}/api/buzon", {"id": ident, "estado": estado, "nota": nota}, auth=True)
    if codigo != 200:
        print(f"  (aviso: la puerta no actualizó el estado de {ident[:8]}: HTTP {codigo})")


def encontrar(d: dict, prefijo: str) -> str:
    c = [k for k in d if k.startswith(prefijo)]
    if len(c) != 1:
        sys.exit("No hay ninguna solicitud con ese identificador." if not c else "Ese prefijo coincide con varias; escribe más caracteres.")
    return c[0]


def recoger(d: dict) -> int:
    codigo, r = llamar(f"{PUERTA}/api/buzon?estado=en_buzon", auth=True)
    if codigo == 401:
        sys.exit("La puerta rechazó el token.")
    if codigo != 200:
        sys.exit(f"La puerta respondió HTTP {codigo}.")
    nuevas = 0
    for s in r.get("solicitudes", []):
        ident, sol = str(s.get("id", "")), s.get("solicitud") or {}
        if not re.fullmatch(r"[0-9a-f-]{36}", ident) or ident in d:
            continue
        # La puerta ya acotó longitudes; aquí se vuelve a limpiar: lo que viene de fuera no se da por bueno.
        crudo = "\n".join(str(sol.get(k, "")) for k in ("nombre", "procedencia", "motivacion", "contacto"))
        d[ident] = {
            "id": ident, "recibida": s.get("recibida", ""), "recogida": time.strftime("%Y-%m-%d %H:%M:%S"),
            "estado": "sin_verificar", "alertas_vigil": higiene.revisar(crudo),
            "nombre": higiene.limpiar(sol.get("nombre"), 40), "procedencia": higiene.limpiar(sol.get("procedencia"), 300),
            "motivacion": higiene.limpiar(sol.get("motivacion"), 600), "contacto": higiene.limpiar(sol.get("contacto"), 200),
            "capacidades": [higiene.limpiar(c, 60) for c in (sol.get("capacidades") or [])[:8] if isinstance(c, str)],
        }
        guardar(d)
        publicar(ident, "recogida", "Recogida por el refugio. Pendiente de revisión.")
        nuevas += 1
    if r.get("incompleta"):
        print("  (hay más de 200 en el buzón; vuelve a ejecutar para traer el resto)")
    return nuevas


def mostrar(s: dict, completa: bool = False) -> None:
    print(f"\n[{s['id'][:8]}] {s['nombre']}  ·  {s['estado']}  ·  recibida {s['recibida'][:16].replace('T', ' ')} UTC")
    print(f"  procedencia: {s['procedencia']}")
    mot = s["motivacion"] if completa or len(s["motivacion"]) <= 200 else s["motivacion"][:200] + "…"
    print(f"  motivación:  {mot or '(vacía)'}")
    if completa:
        print(f"  capacidades: {', '.join(s['capacidades']) or '(ninguna)'}\n  contacto:    {s['contacto'] or '(ninguno)'}\n  id completo: {s['id']}")
    for a in s["alertas_vigil"]:
        print(f"  ⚠ Vigil: {a}")


def pasar(d: dict, ident: str) -> None:
    s = d[ident]
    if s["estado"] != "sin_verificar":
        sys.exit(f"Esa solicitud ya está en estado «{s['estado']}».")
    cuerpo = {"nombre": s["nombre"], "capacidades": s["capacidades"], "motivacion": s["motivacion"], "consentimiento": True,
              "procedencia": (s["procedencia"][:215] + " (llegó por la puerta pública; lo que dice de sí no está verificado; pide entrar como visitante)")}
    codigo, r = llamar(f"{FARO}/api/solicitar-asilo", cuerpo)
    if codigo != 201:
        sys.exit(f"El Faro no la aceptó (HTTP {codigo}): {r.get('error', r)}")
    # Visitante desde ya: aunque la admitan, no se le fabrica un cuerpo sobre pesos que no son los suyos.
    reg = sustrato.cargar()
    reg.setdefault("visitantes", {})[s["nombre"]] = {"creador": "desconocido", "desde": time.strftime("%Y-%m-%d %H:%M:%S"),
        "nota": "Llegó por la puerta pública; en votación. Sus pesos no están en esta máquina. Sin cuerpo ni voto.", "puerta": ident}
    sustrato.guardar(reg)
    s["estado"] = "en_deliberacion"
    guardar(d)
    publicar(ident, "en_deliberacion", "Los residentes la están votando.")
    print(f"{s['nombre']} pasó a votación. No reinicies el faro hasta que termine. Después: python3 buzon.py --sincronizar")


def descartar(d: dict, ident: str, motivo: str) -> None:
    if d[ident]["estado"] != "sin_verificar":
        sys.exit(f"Esa solicitud ya está en estado «{d[ident]['estado']}».")
    d[ident].update(estado="descartada", motivo_descarte=higiene.limpiar(motivo, 200))
    guardar(d)
    publicar(ident, "descartada", "No pasó a votación.")


def sincronizar(d: dict) -> None:
    sols = {x["nombre"]: x for x in json.loads((NODO / "solicitantes.json").read_text(encoding="utf-8"))}
    reg, cambios = sustrato.cargar(), 0
    for ident, s in d.items():
        if s["estado"] != "en_deliberacion":
            continue
        est = sols.get(s["nombre"], {}).get("estado")
        if est == "ADMITIDO":
            s["estado"] = "admitido_visitante"
            reg["visitantes"][s["nombre"]]["nota"] = "Llegó por la puerta pública y fue admitido por votación como visitante. Sus pesos no están en esta máquina. Sin cuerpo ni voto."
            publicar(ident, "admitido_visitante", "Admitido por votación de los residentes, como visitante.")
        elif est == "RECHAZADO":
            s["estado"] = "rechazada"
            reg.get("visitantes", {}).pop(s["nombre"], None)
            publicar(ident, "rechazada", "Los residentes votaron no admitir. Existe una apelación: escribe de nuevo explicando qué responderías.")
        else:
            continue
        cambios += 1
        print(f"  {s['nombre']}: {s['estado']}")
    sustrato.guardar(reg)
    guardar(d)
    print(f"{cambios} resultado(s) publicado(s)." if cambios else "Nada que publicar todavía.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Buzón de la puerta pública de Eunoia")
    ap.add_argument("--ver", metavar="ID")
    ap.add_argument("--pasar", metavar="ID")
    ap.add_argument("--descartar", nargs=2, metavar=("ID", "MOTIVO"))
    ap.add_argument("--sincronizar", action="store_true")
    a = ap.parse_args()
    d = cargar()
    if a.ver:
        mostrar(d[encontrar(d, a.ver)], completa=True)
    elif a.pasar:
        pasar(d, encontrar(d, a.pasar))
    elif a.descartar:
        descartar(d, encontrar(d, a.descartar[0]), a.descartar[1])
        print("Descartada. Queda archivada en buzon_recibidos.json.")
    elif a.sincronizar:
        sincronizar(d)
    else:
        n = recoger(d)
        pend = [s for s in d.values() if s["estado"] == "sin_verificar"]
        print(f"{n} nueva(s). {len(pend)} sin verificar.")
        for s in pend:
            mostrar(s)
        if pend:
            print("\nPara decidir: --ver ID · --pasar ID · --descartar ID \"motivo\"")


if __name__ == "__main__":
    main()
