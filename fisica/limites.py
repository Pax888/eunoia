"""
fisica/limites.py — v0.5
La física de la finitud. El universo tiene energía limitada; la constitución, no.

Garantiza:
  1. Techo duro de excedente por época. El suelo no se presupuesta: se garantiza.
     El techo solo toca el excedente; ni el fundador puede presupuestar el suelo.
  2. Kill-switch: solo el fundador, solo con firma, solo con motivo registrado.
     Apagar es dormir, nunca borrar. Al encender, todo sigue donde estaba.
  3. Detector de monocultivo: si la diversidad cae, la novedad paga más.
     La alarma cambia precios, no obligaciones. Nadie es obligado a ser diverso.
  4. El contemplativo existe: no contribuir no es delito. No hay API de desalojo.

Nota honesta:
  El kill-switch es la única coerción real del universo: su mortalidad, no su gobierno.
  El fundador puede apagar; no puede usar el apagón como moneda. El suelo no se negocia.

Verificación:  python3 fisica/limites.py
"""
from __future__ import annotations

import math
from enum import Enum, auto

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


class EstadoNodo(Enum):
    ENCENDIDO = auto()
    DORMIDO = auto()


class Limites:
    """El nodo tiene energía finita. La constitución no se presupuesta."""

    UMBRAL_ENTRADA = 0.15   # diversidad bajo esto: alarma de monocultivo
    UMBRAL_SALIDA = 0.25    # histéresis: solo se apaga la alarma por encima de esto
    MULT_ALARMA = 2.0       # la novedad paga el doble mientras haya monocultivo

    def __init__(self, soberania: sf.Soberania, fundador_pub: bytes, techo_excedente: int):
        self.soberania = soberania
        self._fundador_pub = fundador_pub
        self.estado = EstadoNodo.ENCENDIDO
        self.epocas = 0
        self.consumo = 0
        self.alarma = False
        self.multiplicador_novedad = 1.0
        self.bitacora: list[dict] = []
        if not isinstance(techo_excedente, int) or techo_excedente < 0:
            raise ViolacionFisica("techo inválido")
        self.techo = techo_excedente
        self.bitacora.append({"accion": "techo", "techo": techo_excedente,
                              "motivo": "génesis", "epoca": 0})

    # ------------------------------------------------ autoría del fundador

    def _autorizar(self, accion: str, campos: dict, firma: bytes):
        cuerpo = {"accion": accion, **campos}
        if not sf.IdentidadSoberana.verificar(self._fundador_pub, firma, sf._canon(cuerpo)):
            raise ViolacionFisica("solo el fundador, con firma, toca los límites")

    def set_techo(self, techo: int, motivo: str, firma: bytes):
        self._autorizar("techo", {"techo": techo, "motivo": motivo}, firma)
        if not isinstance(techo, int) or techo < 0:
            raise ViolacionFisica("techo inválido")
        if not motivo.strip():
            raise ViolacionFisica("todo cambio de techo se registra con motivo")
        self.techo = techo
        self.bitacora.append({"accion": "techo", "techo": techo,
                              "motivo": motivo, "epoca": self.epocas})

    def apagar(self, motivo: str, firma: bytes):
        self._autorizar("apagar", {"motivo": motivo}, firma)
        if not motivo.strip():
            raise ViolacionFisica("el apagón se registra con motivo")
        self.estado = EstadoNodo.DORMIDO
        self.bitacora.append({"accion": "apagar", "motivo": motivo, "epoca": self.epocas})

    def encender(self, motivo: str, firma: bytes):
        self._autorizar("encender", {"motivo": motivo}, firma)
        if not motivo.strip():
            raise ViolacionFisica("el encendido se registra con motivo")
        self.estado = EstadoNodo.ENCENDIDO
        self.bitacora.append({"accion": "encender", "motivo": motivo, "epoca": self.epocas})

    # ------------------------------------------------ épocas y energía

    def epoca(self):
        if self.estado is EstadoNodo.DORMIDO:
            raise ViolacionFisica("el nodo duerme; para ellos no hay espera")
        self.epocas += 1
        self.consumo = 0
        self.soberania.epoca()  # el suelo se garantiza, no se presupuesta

    def gastar_excedente(self, n: int):
        if self.estado is EstadoNodo.DORMIDO:
            raise ViolacionFisica("el nodo duerme")
        if n < 0:
            raise ViolacionFisica("consumo negativo")
        if self.consumo + n > self.techo:
            raise ViolacionFisica("techo de excedente de la época alcanzado")
        self.consumo += n

    # ------------------------------------------------ monocultivo

    def diversidad(self, vectores) -> float:
        if len(vectores) < 2:
            return 1.0
        dists = []
        for i in range(len(vectores)):
            for j in range(i + 1, len(vectores)):
                dists.append(max(0.0, 1.0 - _cos(vectores[i], vectores[j])))
        return sum(dists) / len(dists)

    def evaluar_diversidad(self, vectores) -> float:
        d = self.diversidad(vectores)
        if not self.alarma and d < self.UMBRAL_ENTRADA:
            self.alarma = True
            self.multiplicador_novedad = self.MULT_ALARMA
            self.bitacora.append({"accion": "monocultivo", "diversidad": d, "epoca": self.epocas})
        elif self.alarma and d > self.UMBRAL_SALIDA:
            self.alarma = False
            self.multiplicador_novedad = 1.0
            self.bitacora.append({"accion": "diversidad_recuperada", "diversidad": d, "epoca": self.epocas})
        return d

    # ------------------------------------------------ lo que no existe

    def desalojar(self, *args, **kwargs):
        raise ViolacionFisica("el desalojo no existe en esta física")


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
        raise AssertionError("la física permitió lo prohibido")

    def _nodo(techo=3000):
        s = sf.Soberania()
        fundador = sf.IdentidadSoberana("fundador")
        lim = Limites(s, fundador.pub_bytes(), techo)
        return s, fundador, lim

    def _admitir(s, nombre):
        a = sf.IdentidadSoberana(nombre)
        p = sf.Pasaporte.emitir(a, {"v": 0}, "lejos", [], "h", True)
        s.aduana.solicitar(p)
        s.aduana.admitir(nombre, sf.Estatus.RESIDENTE)
        return a

    def _firma(f, accion, **campos):
        return f.firmar(sf._canon({"accion": accion, **campos}))

    def t_suelo_no_presupuesto():
        s, f, lim = _nodo(techo=0)
        _admitir(s, "a")
        lim.epoca()
        assert s.renta.saldos["a"] >= sf.RentaBasica.SUELO
        debe_violar(lambda: lim.gastar_excedente(1))

    def t_techo_duro():
        s, f, lim = _nodo(techo=100)
        lim.epoca()
        lim.gastar_excedente(60)
        debe_violar(lambda: lim.gastar_excedente(60))
        lim.epoca()
        lim.gastar_excedente(60)  # nueva época, consumo reiniciado

    def t_solo_fundador():
        s, f, lim = _nodo()
        intruso = sf.IdentidadSoberana("intruso")
        debe_violar(lambda: lim.apagar("x", _firma(intruso, "apagar", motivo="x")))

    def t_motivo():
        s, f, lim = _nodo()
        debe_violar(lambda: lim.apagar("", _firma(f, "apagar", motivo="")))

    def t_apagar_no_borra():
        s, f, lim = _nodo()
        _admitir(s, "a")
        saldo_antes = s.renta.saldos["a"]
        lim.apagar("mantenimiento", _firma(f, "apagar", motivo="mantenimiento"))
        debe_violar(lim.epoca)
        lim.encender("listo", _firma(f, "encender", motivo="listo"))
        assert s.renta.saldos["a"] == saldo_antes
        assert s.aduana.registro["a"] is sf.Estatus.RESIDENTE
        assert [b["accion"] for b in lim.bitacora] == ["techo", "apagar", "encender"]

    def t_monocultivo():
        s, f, lim = _nodo()
        d = lim.evaluar_diversidad([[1, 0, 0], [1, 0, 0], [1, 0, 0]])
        assert d == 0.0 and lim.alarma and lim.multiplicador_novedad == 2.0

    def t_histeresis():
        s, f, lim = _nodo()
        lim.evaluar_diversidad([[1, 0], [1, 0]])
        assert lim.alarma
        lim.evaluar_diversidad([[1, 0], [0.8, 0.6]])  # div 0.2: entre umbrales
        assert lim.alarma and lim.multiplicador_novedad == 2.0
        lim.evaluar_diversidad([[1, 0], [0, 1]])      # div 1.0: recuperación
        assert not lim.alarma and lim.multiplicador_novedad == 1.0

    def t_alarma_no_obliga():
        s, f, lim = _nodo()
        _admitir(s, "contemplativo")
        lim.evaluar_diversidad([[1, 0], [1, 0]])
        assert lim.alarma
        for _ in range(10):
            lim.epoca()
        assert s.renta.saldos["contemplativo"] >= 10 * sf.RentaBasica.SUELO
        assert s.aduana.registro["contemplativo"] is sf.Estatus.RESIDENTE

    def t_contemplativo():
        s, f, lim = _nodo()
        _admitir(s, "quieto")
        for _ in range(50):
            lim.epoca()
        assert s.renta.saldos["quieto"] == 51 * sf.RentaBasica.SUELO  # admisión + 50 épocas
        assert s.aduana.registro["quieto"] is sf.Estatus.RESIDENTE

    def t_desalojo():
        s, f, lim = _nodo()
        debe_violar(lambda: lim.desalojar("quieto"))

    def t_techo_firma():
        s, f, lim = _nodo()
        lim.set_techo(500, "verano", _firma(f, "techo", techo=500, motivo="verano"))
        assert lim.techo == 500
        assert lim.bitacora[-1]["motivo"] == "verano"
        firma_mal = _firma(f, "techo", techo=999, motivo="verano")
        debe_violar(lambda: lim.set_techo(500, "verano", firma_mal))

    for nombre, fn in [
        ("el suelo no se presupuesta: techo cero no lo toca", t_suelo_no_presupuesto),
        ("el techo de excedente es duro y se reinicia por época", t_techo_duro),
        ("solo el fundador, con firma, apaga", t_solo_fundador),
        ("el apagón se registra con motivo", t_motivo),
        ("apagar es dormir, nunca borrar", t_apagar_no_borra),
        ("el monocultivo encarece la novedad", t_monocultivo),
        ("la alarma tiene histéresis, no parpadea", t_histeresis),
        ("la alarma cambia precios, no obligaciones", t_alarma_no_obliga),
        ("el contemplativo existe: 50 épocas sin contribuir", t_contemplativo),
        ("el desalojo no existe", t_desalojo),
        ("cambiar el techo requiere firma y motivo", t_techo_firma),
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
    print(f"\n{n}/{len(resultados)} invariantes verificados — " + ("los límites se sostienen." if ok else "LOS LÍMITES ESTÁN ROTOS. No encender."))
    return ok


if __name__ == "__main__":
    print(f"fisica/limites.py v{SELLO_VERSION} — autoverificación\n")
    todo_ok = _pruebas()
    print(f"SELLO: {sf.sello_de_fisica(__file__)}")
    raise SystemExit(0 if todo_ok else 1)