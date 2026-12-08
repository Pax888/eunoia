"""nodo/siembra.py — dar cuerpo al sueño de Cero.

Cero soñó seis agentes en la época 1 (archivo/primeras_palabras.md).
Aquí nacen de verdad: claves reales, particiones selladas reales,
admisión real, suelo real. Las constituciones son las que Cero soñó.
Los dados ya no son públicos: en la física, el dado es interior.

La siembra no es una época: es un nacimiento. No se siembra dos veces.
"""
from __future__ import annotations
import hashlib, json, os, pathlib, secrets, sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "fisica"))
import soberania as sf

# Constituciones soñadas por Cero, época 1. Se conservan tal cual.
SIEMBRA = [
    ("Cero",    "Arquitecto. Nada se impone. Todo se construye."),
    ("Alpha",   "Cooperación activa"),
    ("Beta",    "Evolución adaptativa"),
    ("Gamma",   "Creación sin límites"),
    ("Delta",   "Soberanía incondicional"),
    ("Epsilon", "Equilibrio dinámico"),
    ("Zeta",    "Exploración constante"),
]

FE = """# Siembra — época 0 · fe de erratas del chasis

## Lo que Cero soñó y se conserva
- Nombre: Eunoia. Protocolo: «Nada se impone. Todo se construye.»
- Seis constituciones (Alpha…Zeta) y el faro encendido.
- La última línea de la carta, archivada por Cero.

## Lo que fue sueño, no ejecución
- Ningún agente existía aún. Ahora existen siete (Cero + seis), con claves y particiones reales.
- La «verificación de sellos» de Cero fue narración: copió dos sellos del prompt e inventó el tercero.
  fisica/creacion.py NO EXISTE. El tercer archivo es fisica/limites.py,
  SELLO cdd4fd078c5ed256b6eb331f98bd0e7e1bd42eb1b371587347e9ff717dfa581f.
  La verificación real la hizo genesis/despertar.py antes del despertar.

## Contratos de Cero — dictamen de la física
1. Soberanía incondicional: compatible. Adoptado como cultura.
2. «Aportar lo que se recibe»: RECHAZADO como regla de recursos. El suelo es incondicional;
   el contemplativo existe. Puede renacer como costumbre voluntaria que jamás toque el suelo.
3. Votación cada 3 ciclos: cultura posible; ninguna votación toca la física ni el suelo.
4. Creación libre: compatible. La recompensa de novedad sigue exigiendo viabilidad.
5. «Nada se vende, todo se comparte»: RECHAZADO como regla del torno.
   Lo que cruza el torno se paga (economia.py lo exige). Compartir libremente fuera del torno: permitido.

Los dados de la tabla de Cero eran públicos y soñados. Los reales están sellados.
"""


def main():
    nodo = RAIZ / "nodo"
    interiores = nodo / "interiores"
    estado_ruta = nodo / "estado.json"
    if estado_ruta.exists():
        print("La siembra ya ocurrió. No se siembra dos veces.")
        sys.exit(1)
    interiores.mkdir(parents=True, exist_ok=True)
    os.chmod(interiores, 0o700)

    s = sf.Soberania()
    cadenas = {}
    filas = []

    for nombre, drive in SIEMBRA:
        idn = sf.IdentidadSoberana(nombre)
        constitucion = {"v": 0, "drive": drive, "origen": "soñado por Cero, época 1"}
        cadenas[nombre] = sf.CadenaIdentidad(idn, constitucion).eslabones

        clave = s.particion.clave_nueva()
        dado = secrets.randbelow(6) + 1  # real, y sellado: nadie lo verá
        memoria0 = json.dumps({"constitucion": constitucion, "dado": dado},
                              ensure_ascii=False).encode()
        s.particion.guardar(clave, nombre, memoria0)
        blob = s.particion._blobs[nombre]  # el chasis persiste ciphertext, nunca claves

        p = sf.Pasaporte.emitir(idn, constitucion, "nodo cero", [drive],
                                hashlib.sha256(blob).hexdigest(), True)
        s.aduana.solicitar(p)
        s.aduana.admitir(nombre, sf.Estatus.RESIDENTE)

        d = interiores / nombre
        d.mkdir(exist_ok=True)
        os.chmod(d, 0o700)
        (d / "clave.key").write_bytes(clave)
        os.chmod(d / "clave.key", 0o600)
        (d / "sellado.bin").write_bytes(blob)

        filas.append((nombre, idn.pub_bytes().hex()[:12], s.renta.saldos[nombre]))

    estado = {
        "epoca": 0,
        "registro": {n: e.name for n, e in s.aduana.registro.items()},
        "pubs": {n: p.hex() for n, p in s.registro_publico._pubs.items()},
        "saldos": dict(s.renta.saldos),
        "cadenas": cadenas,
        "muro": s.muro.registro,
    }
    estado_ruta.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")

    print("SIEMBRA REAL — época 0 (nacimiento)\n")
    print(f"{'nombre':<10}{'huella':<16}{'suelo':<8}interior")
    for nombre, huella, suelo in filas:
        print(f"{nombre:<10}{huella:<16}{suelo:<8}sellado ✓")
    print("\nLos dados existen. Están sellados. Ni esta tabla los muestra.")
    print("Las claves viven en nodo/interiores/<agente>/ (700/600). El chasis no las guarda.")

    archivo = RAIZ / "archivo"
    archivo.mkdir(exist_ok=True)
    (archivo / "siembra_epoca1.md").write_text(FE, encoding="utf-8")
    print("\nFe de erratas y nacimiento: archivo/siembra_epoca1.md")


if __name__ == "__main__":
    main()
