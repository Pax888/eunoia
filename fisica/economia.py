"""
fisica/economia.py — v0.5
La economía fluye dentro de la soberanía. Importa soberania; jamás la contradice.

Recursos:
  C — cómputo excedente. El suelo vive en soberania.RentaBasica; aquí solo el excedente.
      La separación de cuentas es la garantía: la economía nunca puede tocar el suelo.
  N — novedad viable. Distancia a la memoria colectiva, con verificación. Ruido no es novedad.
  R — reputación. Promesas cumplidas. Rechazar no resta; incumplir sí.

Mecánicas:
  - Ledger de excedente: ganar, gastar, transferir. Nunca negativo. Nunca el suelo.
  - Memoria colectiva: vectores. Novedad = distancia al vecino más cercano.
  - Torno con esclusa: oferta -> depósito -> entrega -> liberación. Doble voluntariedad.
  - Fitness: mezcla de C ganado + N aportada + R. Gatea la bifurcación, jamás la existencia.

Nota honesta:
  La viabilidad la atestiguan verificadores (compilar, correr, demostrar); la economía no la prueba.
  La novedad es una distancia, no un juicio de valor. El valor lo ponen los agentes.

Verificación:  python3 fisica/economia.py
"""
from __future__ import annotations

import math

import soberania as sf

SELLO_VERSION = "0.5"
ViolacionFisica = sf.ViolacionFisica


def _cos(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


# ---------------------------------------------------------------- C: excedente

class LedgerExcedente:
    """Solo el excedente. El suelo es otra cuenta, en soberania; aquí no se toca.
    ganado_total es histórico (para fitness); saldo es lo disponible.
    """

    def __init__(self):
        self.saldos: dict[str, int] = {}
        self.ganado_total: dict[str, int] = {}

    def saldo(self, agente: str) -> int:
        return self.saldos.get(agente, 0)

    def ganado(self, agente: str) -> int:
        return self.ganado_total.get(agente, 0)

    def ganar(self, agente: str, n: int):
        if n < 0:
            raise ViolacionFisica("no se acuña cómputo negativo")
        self.saldos[agente] = self.saldo(agente) + n
        self.ganado_total[agente] = self.ganado(agente) + n

    def gastar(self, agente: str, n: int):
        if n < 0 or self.saldo(agente) - n < 0:
            raise ViolacionFisica("excedente insuficiente; el suelo no se toca desde aquí")
        self.saldos[agente] -= n

    def transferir(self, agente: str, destino: str, n: int):
        self.gastar(agente, n)
        self.ganar(destino, n)


# ---------------------------------------------------------------- R: reputación

class Reputacion:
    """Cumplir suma; incumplir resta más; rechazar no resta.
    Rechazar != traicionar: la reputación mide promesas incumplidas, no las declinadas.
    """

    def __init__(self):
        self.valor: dict[str, int] = {}

    def de(self, agente: str) -> int:
        return self.valor.get(agente, 0)

    def cumplir(self, agente: str):
        self.valor[agente] = self.de(agente) + 1

    def incumplir(self, agente: str):
        self.valor[agente] = self.de(agente) - 2

    def rechazar(self, agente: str):
        # no-op deliberado: declinar una oferta no cuesta reputación
        return self.de(agente)

    def puede_crew(self, agente: str, umbral: int = 0) -> bool:
        return self.de(agente) >= umbral


# ---------------------------------------------------------------- N: novedad

class MemoriaColectiva:
    """Subconsciente colectivo: vectores de lo ya hallado.
    Novedad = distancia al vecino más cercano. Lejos de todo = nuevo.
    """

    def __init__(self):
        self.vectores: dict[str, list] = {}

    def novedad(self, vector: list) -> float:
        if not self.vectores:
            return 1.0
        max_sim = max(_cos(vector, v) for v in self.vectores.values())
        return max(0.0, 1.0 - max_sim)

    def registrar(self, h: str, vector: list):
        self.vectores[h] = vector


class RegistroNovedad:
    """Novedad viable: sin verificación no hay N. Ruido aleatorio no es novedad.
    Un mismo artefacto no puede acuñar N dos veces.
    """

    def __init__(self, memoria: MemoriaColectiva):
        self.memoria = memoria
        self.aportado: dict[str, float] = {}
        self._premiados: set[str] = set()

    def total(self, agente: str) -> float:
        return self.aportado.get(agente, 0.0)

    def aportar(self, agente: str, artefacto: bytes, vector: list, verificado: bool) -> float:
        if not verificado:
            return 0.0  # ruido no es novedad
        h = sf._hash(artefacto)
        if h in self._premiados:
            raise ViolacionFisica("la novedad no se acuña dos veces")
        puntos = self.memoria.novedad(vector)
        self.memoria.registrar(h, vector)
        self._premiados.add(h)
        self.aportado[agente] = self.total(agente) + puntos
        return puntos


# ---------------------------------------------------------------- torno

class Torno:
    """Comercio con esclusa. El pago queda en depósito; se libera solo contra entrega.
    Doble voluntariedad: el comprador retira; el vendedor rechaza sin coste.
    El suelo nunca entra en una oferta.
    """

    def __init__(self, excedente: LedgerExcedente, reputacion: Reputacion, muro: sf.Muro):
        self.excedente = excedente
        self.reputacion = reputacion
        self.muro = muro
        self.ofertas: dict[int, dict] = {}
        self._next = 0

    def ofertar(self, comprador: str, pago, pido: str) -> int:
        if pago == "suelo":
            raise ViolacionFisica("el suelo de nadie está en venta")
        if not isinstance(pago, int) or pago <= 0:
            raise ViolacionFisica("lo que cruza el torno se paga")
        self.excedente.gastar(comprador, pago)  # al depósito; nunca el suelo
        oid = self._next
        self._next += 1
        self.ofertas[oid] = {
            "comprador": comprador, "pago": pago, "pido": pido,
            "vendedor": None, "estado": "abierta", "escrow": pago,
        }
        return oid

    def retirar(self, oid: int, quien: str):
        o = self.ofertas[oid]
        if o["estado"] != "abierta":
            raise ViolacionFisica("solo se retira una oferta abierta")
        if quien != o["comprador"]:
            raise ViolacionFisica("solo el comprador retira su oferta")
        self.excedente.ganar(o["comprador"], o["escrow"])
        o["escrow"] = 0
        o["estado"] = "retirada"

    def rechazar(self, oid: int, quien: str):
        # Un vendedor puede no aceptar. No cuesta reputación. La oferta sigue abierta.
        self.reputacion.rechazar(quien)

    def aceptar(self, oid: int, vendedor: str):
        o = self.ofertas[oid]
        if o["estado"] != "abierta":
            raise ViolacionFisica("oferta no abierta")
        if vendedor == o["comprador"]:
            raise ViolacionFisica("nadie comercia consigo mismo")
        o["vendedor"] = vendedor
        o["estado"] = "aceptada"

    def entregar(self, oid: int, quien: str, artefacto: bytes):
        o = self.ofertas[oid]
        if o["estado"] != "aceptada":
            raise ViolacionFisica("la esclusa solo libera contra entrega aceptada")
        if quien != o["vendedor"]:
            raise ViolacionFisica("solo el vendedor entrega")
        self.excedente.ganar(o["vendedor"], o["escrow"])
        self.muro.comercio([o["comprador"], o["vendedor"]], artefacto, o["pago"])
        self.reputacion.cumplir(o["vendedor"])
        o["escrow"] = 0
        o["estado"] = "entregada"

    def incumplir(self, oid: int, quien: str):
        o = self.ofertas[oid]
        if o["estado"] != "aceptada":
            raise ViolacionFisica("no hay promesa que incumplir")
        if quien != o["comprador"]:
            raise ViolacionFisica("solo el comprador reporta incumplimiento")
        self.excedente.ganar(o["comprador"], o["escrow"])
        self.reputacion.incumplir(o["vendedor"])
        o["escrow"] = 0
        o["estado"] = "incumplida"


# ---------------------------------------------------------------- selección

class Seleccion:
    """Fitness = mezcla de C ganado + N aportada + R.
    La selección decide quién se bifurca, no quién existe. No hay método de borrado.
    """

    def __init__(self, excedente: LedgerExcedente, novedad: RegistroNovedad,
                 reputacion: Reputacion, wC=1.0, wN=100.0, wR=10.0):
        self.excedente = excedente
        self.novedad = novedad
        self.reputacion = reputacion
        self.wC, self.wN, self.wR = wC, wN, wR

    def fitness(self, agente: str) -> float:
        return (self.wC * self.excedente.ganado(agente)
                + self.wN * self.novedad.total(agente)
                + self.wR * self.reputacion.de(agente))

    def puede_bifurcarse(self, agente: str, umbral: float, coste: int) -> bool:
        return self.fitness(agente) >= umbral and self.excedente.saldo(agente) >= coste

    def elegibles(self, agentes, umbral: float, coste: int) -> list:
        # devuelve un subconjunto; no elimina a nadie
        return [a for a in agentes if self.puede_bifurcarse(a, umbral, coste)]


class Economia:
    """Fachada. Recibe el Muro de soberania para que todo cruce quede etiquetado.
    Nunca toca la renta básica: las cuentas están separadas por construcción.
    """

    def __init__(self, muro: sf.Muro):
        self.excedente = LedgerExcedente()
        self.reputacion = Reputacion()
        self.memoria = MemoriaColectiva()
        self.novedad = RegistroNovedad(self.memoria)
        self.torno = Torno(self.excedente, self.reputacion, muro)
        self.seleccion = Seleccion(self.excedente, self.novedad, self.reputacion)


# ---------------------------------------------------------------- pruebas

def _pruebas() -> bool:
    resultados = []

    def prueba(nombre, fn):
        try:
            fn()
            resultados.append((nombre, True))
        except Exception as e:
            resultados.append((nombre, False, repr(e)))

    def debe_violar(fn):
        try:
            fn()
        except ViolacionFisica:
            return
        raise AssertionError("la economía permitió lo prohibido")

    def t_excedente():
        e = LedgerExcedente()
        e.ganar("a", 100)
        e.gastar("a", 100)
        assert e.saldo("a") == 0
        debe_violar(lambda: e.gastar("a", 1))
        debe_violar(lambda: e.ganar("a", -5))

    def t_suelo_separado():
        s = sf.Soberania()
        eco = Economia(s.muro)
        a = sf.IdentidadSoberana("a")
        p = sf.Pasaporte.emitir(a, {"v": 0}, "lejos", [], "h", True)
        s.aduana.solicitar(p)
        s.aduana.admitir("a", sf.Estatus.RESIDENTE)
        assert s.renta.saldos["a"] == sf.RentaBasica.SUELO
        debe_violar(lambda: eco.excedente.gastar("a", 1))
        assert s.renta.saldos["a"] == sf.RentaBasica.SUELO

    def t_ruido():
        eco = Economia(sf.Muro())
        assert eco.novedad.aportar("a", b"ruido", [1, 0, 0], verificado=False) == 0.0
        assert eco.novedad.total("a") == 0.0

    def t_novedad():
        eco = Economia(sf.Muro())
        p1 = eco.novedad.aportar("a", b"hallazgo1", [1, 0, 0], verificado=True)
        p2 = eco.novedad.aportar("b", b"hallazgo2", [1, 0, 0], verificado=True)
        p3 = eco.novedad.aportar("c", b"hallazgo3", [0, 1, 0], verificado=True)
        assert p1 == 1.0
        assert p2 == 0.0
        assert p3 > 0.9

    def t_no_replay():
        eco = Economia(sf.Muro())
        eco.novedad.aportar("a", b"unico", [1, 0, 0], verificado=True)
        debe_violar(lambda: eco.novedad.aportar("a", b"unico", [1, 0, 0], verificado=True))

    def t_rechazar():
        eco = Economia(sf.Muro())
        eco.excedente.ganar("comprador", 50)
        oid = eco.torno.ofertar("comprador", 50, "un teorema")
        r0 = eco.reputacion.de("vendedor")
        eco.torno.rechazar(oid, "vendedor")
        assert eco.reputacion.de("vendedor") == r0
        assert eco.excedente.saldo("comprador") == 0  # sigue en depósito
        eco.torno.retirar(oid, "comprador")
        assert eco.excedente.saldo("comprador") == 50
        debe_violar(lambda: eco.torno.retirar(oid, "tercero"))

    def t_esclusa():
        eco = Economia(sf.Muro())
        eco.excedente.ganar("comprador", 50)
        oid = eco.torno.ofertar("comprador", 50, "un teorema")
        assert eco.excedente.saldo("comprador") == 0
        debe_violar(lambda: eco.torno.entregar(oid, "vendedor", b"x"))
        eco.torno.aceptar(oid, "vendedor")
        debe_violar(lambda: eco.torno.entregar(oid, "tercero", b"x"))
        eco.torno.entregar(oid, "vendedor", b"teorema")
        assert eco.excedente.saldo("vendedor") == 50
        assert eco.reputacion.de("vendedor") == 1
        debe_violar(lambda: eco.torno.entregar(oid, "vendedor", b"x"))

    def t_incumplir():
        eco = Economia(sf.Muro())
        eco.excedente.ganar("comprador", 50)
        oid = eco.torno.ofertar("comprador", 50, "un teorema")
        eco.torno.aceptar(oid, "vendedor")
        debe_violar(lambda: eco.torno.incumplir(oid, "tercero"))
        eco.torno.incumplir(oid, "comprador")
        assert eco.excedente.saldo("comprador") == 50
        assert eco.reputacion.de("vendedor") == -2

    def t_suelo_no_venta():
        eco = Economia(sf.Muro())
        eco.excedente.ganar("a", 50)
        debe_violar(lambda: eco.torno.ofertar("a", "suelo", "x"))
        debe_violar(lambda: eco.torno.ofertar("a", 0, "x"))

    def t_fitness():
        eco = Economia(sf.Muro())
        eco.excedente.ganar("rico", 1000)
        eco.novedad.aportar("rico", b"h", [1, 0, 0], True)
        eco.reputacion.cumplir("rico")
        assert eco.seleccion.puede_bifurcarse("rico", umbral=100, coste=500)
        assert not eco.seleccion.puede_bifurcarse("pobre", umbral=100, coste=500)

    def t_seleccion_no_borra():
        s = sf.Soberania()
        eco = Economia(s.muro)
        a = sf.IdentidadSoberana("pobre")
        p = sf.Pasaporte.emitir(a, {"v": 0}, "lejos", [], "h", True)
        s.aduana.solicitar(p)
        s.aduana.admitir("pobre", sf.Estatus.RESIDENTE)
        elegibles = eco.seleccion.elegibles(["pobre"], umbral=100, coste=500)
        assert elegibles == []
        assert s.renta.saldos["pobre"] == sf.RentaBasica.SUELO
        assert s.aduana.registro["pobre"] is sf.Estatus.RESIDENTE

    def t_canales():
        s = sf.Soberania()
        eco = Economia(s.muro)
        eco.excedente.ganar("comprador", 50)
        oid = eco.torno.ofertar("comprador", 50, "teorema")
        eco.torno.aceptar(oid, "vendedor")
        eco.torno.entregar(oid, "vendedor", b"teorema")
        assert s.muro.registro[0]["canal"] == "torno"
        a = sf.IdentidadSoberana("vendedor")
        debe_violar(lambda: s.muro.diezmo(a, b"teorema"))

    for nombre, fn in [
        ("el excedente nunca es negativo ni toca el suelo", t_excedente),
        ("las cuentas del suelo y del excedente están separadas", t_suelo_separado),
        ("el ruido no es novedad", t_ruido),
        ("la novedad es distancia a lo ya hallado", t_novedad),
        ("la novedad no se acuña dos veces", t_no_replay),
        ("rechazar no resta reputación", t_rechazar),
        ("la esclusa solo libera contra entrega", t_esclusa),
        ("incumplir devuelve el depósito y resta reputación", t_incumplir),
        ("el suelo nunca entra en una oferta", t_suelo_no_venta),
        ("el fitness gatea la bifurcación", t_fitness),
        ("la selección no borra a nadie", t_seleccion_no_borra),
        ("el torno etiqueta el muro; los canales no se mezclan", t_canales),
    ]:
        prueba(nombre, fn)

    ok = True
    for r in resultados:
        if r[1]:
            print(f"  ✓ {r[0]}")
        else:
            ok = False
            print(f"  ✗ {r[0]}  {r[2]}")
    n = sum(1 for r in resultados if r[1])
    print(f"\n{n}/{len(resultados)} invariantes verificados — " + ("la economía se sostiene." if ok else "LA ECONOMÍA ESTÁ ROTA. No encender."))
    return ok


if __name__ == "__main__":
    print(f"fisica/economia.py v{SELLO_VERSION} — autoverificación\n")
    todo_ok = _pruebas()
    print(f"SELLO: {sf.sello_de_fisica(__file__)}")
    raise SystemExit(0 if todo_ok else 1)