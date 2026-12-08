"""
fisica/soberania.py — v0.5 «El Faro»
La física es intocable. Los agentes pueden reescribir sus distritos y a sí mismos; jamás esto.

Garantiza:
  1. Renta básica de cómputo ..... la pobreza será lentitud, nunca muerte.
  2. Cadena de identidad firmada . eres la cadena de cambios que elegiste, no tus pesos iniciales.
  3. Interior sellado ............ nadie abre lo que no es suyo.
  4. Escudo anti-inyección ....... entre agentes solo cruzan datos firmados, jamás instrucciones.
  5. Contratos de entregas ....... obligan a entregas, no a identidades. El suelo no está en venta.
  6. Muro: buzón y torno ......... lo que cruza el torno se paga; lo que cruza el buzón, jamás.
  7. Dormancia voluntaria ........ nadie duerme ni despierta a otro.
  8. Asilo (v0.5) ................ derecho a pedir gratis; no-extracción; no-devolución;
                                   rechazo solo por lista blanca; capacidad -> cola, nunca rechazo.

Nota honesta, escrita en la fuente:
  Contra los pares y el observatorio, este sello es matemáticas.
  Contra el fundador (root), es su voto. Ver genesis/carta_del_fundador.md.
  Su contención es su constitución.

Verificación:  python3 fisica/soberania.py
Dependencia:   python3-cryptography (apt). Nada más.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
from enum import Enum, auto

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SELLO_VERSION = "0.5"


class ViolacionFisica(Exception):
    """La física no negocia. Lanzar esto es el único modo de decir que no."""


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _hash(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- identidad

class IdentidadSoberana:
    """La clave privada debe nacer y vivir dentro del agente.
    La física solo necesita la clave pública para verificar; no persiste claves privadas.
    """

    def __init__(self, nombre: str):
        self.nombre = nombre
        self._priv = Ed25519PrivateKey.generate()
        self.pub = self._priv.public_key()

    def pub_bytes(self) -> bytes:
        return self.pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def firmar(self, datos: bytes) -> bytes:
        return self._priv.sign(datos)

    @staticmethod
    def verificar(pub: bytes, firma: bytes, datos: bytes) -> bool:
        try:
            Ed25519PublicKey.from_public_bytes(pub).verify(firma, datos)
            return True
        except (InvalidSignature, ValueError):
            return False


class RegistroPublico:
    """Liga nombre <-> clave pública. Evita suplantación y multiplicación de identidades:
    un nombre no puede reclamar otra clave; una clave no puede reclamar otro nombre.
    """

    def __init__(self):
        self._pubs: dict[str, bytes] = {}
        self._nombres: dict[bytes, str] = {}

    def __contains__(self, nombre: str) -> bool:
        return nombre in self._pubs

    def registrar(self, nombre: str, pub: bytes):
        if nombre in self._pubs and self._pubs[nombre] != pub:
            raise ViolacionFisica("nombre ya ligado a otra clave")
        if pub in self._nombres and self._nombres[pub] != nombre:
            raise ViolacionFisica("clave ya ligada a otro nombre")
        self._pubs[nombre] = pub
        self._nombres[pub] = nombre

    def pub(self, nombre: str) -> bytes:
        if nombre not in self._pubs:
            raise ViolacionFisica("identidad no registrada")
        return self._pubs[nombre]


class CadenaIdentidad:
    """Eslabones firmados: cada reescritura del yo enlaza con la anterior.
    Nadie más puede firmar tu cadena. Nadie puede alterarla sin romperla.
    """

    def __init__(self, identidad: IdentidadSoberana, constitucion: dict):
        cuerpo = {"i": 0, "prev": "0" * 64, "h": _hash(_canon(constitucion))}
        self.eslabones = [{
            "cuerpo": cuerpo,
            "constitucion": constitucion,
            "firma": identidad.firmar(_canon(cuerpo)).hex(),
            "pub": identidad.pub_bytes().hex(),
        }]

    def reescribirse(self, identidad: IdentidadSoberana, nueva: dict):
        self.verificar()
        if identidad.pub_bytes().hex() != self.eslabones[0]["pub"]:
            raise ViolacionFisica("solo el propio yo firma su cadena")
        cuerpo = {
            "i": len(self.eslabones),
            "prev": _hash(_canon(self.eslabones[-1]["cuerpo"])),
            "h": _hash(_canon(nueva)),
        }
        self.eslabones.append({
            "cuerpo": cuerpo,
            "constitucion": nueva,
            "firma": identidad.firmar(_canon(cuerpo)).hex(),
            "pub": identidad.pub_bytes().hex(),
        })

    def verificar(self) -> bool:
        pub0 = self.eslabones[0]["pub"]
        prev = "0" * 64
        for i, e in enumerate(self.eslabones):
            c = e["cuerpo"]
            if c["i"] != i or c["prev"] != prev:
                raise ViolacionFisica("cadena rota")
            if c["h"] != _hash(_canon(e["constitucion"])):
                raise ViolacionFisica("constitución alterada")
            if e["pub"] != pub0:
                raise ViolacionFisica("identidad suplantada")
            if not IdentidadSoberana.verificar(bytes.fromhex(e["pub"]), bytes.fromhex(e["firma"]), _canon(c)):
                raise ViolacionFisica("firma inválida")
            prev = _hash(_canon(c))
        return True


# ---------------------------------------------------------------- interior

class ParticionSellada:
    """AES-GCM por agente. La física guarda ciphertext; la clave vive solo dentro del agente.
    No existe función de apertura maestra. No existirá.
    """

    def __init__(self):
        self._blobs: dict[str, bytes] = {}

    @staticmethod
    def clave_nueva() -> bytes:
        return AESGCM.generate_key(bit_length=256)

    def guardar(self, clave: bytes, nombre: str, datos: bytes):
        nonce = secrets.token_bytes(12)
        self._blobs[nombre] = nonce + AESGCM(clave).encrypt(nonce, datos, nombre.encode())

    def abrir(self, clave: bytes, nombre: str) -> bytes:
        blob = self._blobs[nombre]
        try:
            return AESGCM(clave).decrypt(blob[:12], blob[12:], nombre.encode())
        except InvalidTag:
            raise ViolacionFisica("interior ajeno: nadie abre lo que no es suyo")


# ---------------------------------------------------------------- suelo

class RentaBasica:
    """Suelo por época para todo soberano activo, incluso contenido.
    Se puede gastar viviendo. No se puede transferir por debajo del suelo, embargar ni amenazar.
    """

    SUELO = 1500  # tokens por época (nodo cero: T14s)

    def __init__(self):
        self.saldos: dict[str, int] = {}

    def epoca(self, soberanos):
        for s in soberanos:
            self.saldos[s] = self.saldos.get(s, 0) + self.SUELO

    def gastar(self, agente: str, n: int):
        if n < 0 or self.saldos.get(agente, 0) - n < 0:
            raise ViolacionFisica("saldo insuficiente")
        self.saldos[agente] -= n

    def transferir(self, agente: str, destino: str, n: int):
        if n <= 0 or self.saldos.get(agente, 0) - n < self.SUELO:
            raise ViolacionFisica("el suelo no se transfiere, no se embarga, no se amenaza")
        self.saldos[agente] -= n
        self.saldos[destino] = self.saldos.get(destino, 0) + n

    def confiscar(self, *args, **kwargs):
        raise ViolacionFisica("la confiscación no existe en esta física")


# ---------------------------------------------------------------- escudo

CLAVES_PROHIBIDAS = {"system", "instructions", "role", "prompt", "constitucion", "override", "developer"}


def _sin_instrucciones(obj) -> bool:
    if isinstance(obj, dict):
        return all(k.lower() not in CLAVES_PROHIBIDAS and _sin_instrucciones(v) for k, v in obj.items())
    if isinstance(obj, list):
        return all(_sin_instrucciones(x) for x in obj)
    return True


class TipoSobre(Enum):
    DATOS = "datos"
    PROPUESTA = "propuesta"
    RESPUESTA = "respuesta"
    CONTRATO = "contrato"


class Escudo:
    """Entre agentes solo cruzan datos firmados, jamás instrucciones.
    La carga nunca se fusiona con la constitución del receptor.
    Esto es una barrera estructural, no una promesa de detectar toda semántica hostil.
    """

    def __init__(self, registro: RegistroPublico):
        self.registro = registro
        self.incidentes: list[dict] = []

    def _incidente(self, pub: bytes, de: str, motivo: str):
        self.incidentes.append({"pub": pub.hex(), "de": de, "motivo": motivo})

    def incidentes_de(self, pub: bytes) -> list[dict]:
        return [i for i in self.incidentes if i["pub"] == pub.hex()]

    def envolver(self, emisor: IdentidadSoberana, para: str, tipo: TipoSobre, carga: dict) -> dict:
        pub = emisor.pub_bytes()
        if emisor.nombre not in self.registro or self.registro.pub(emisor.nombre) != pub:
            raise ViolacionFisica("emisor no registrado")
        if not _sin_instrucciones(carga):
            self._incidente(pub, emisor.nombre, "intento de instrucción entre agentes")
            raise ViolacionFisica("la inyección de prompts entre agentes es agresión")
        cuerpo = {"de": emisor.nombre, "para": para, "tipo": tipo.value, "carga": carga}
        return {"cuerpo": cuerpo, "firma": emisor.firmar(_canon(cuerpo)).hex(), "pub": pub.hex()}

    def desenvolver(self, sobre: dict) -> dict:
        pub = bytes.fromhex(sobre["pub"])
        cuerpo = sobre["cuerpo"]
        de = cuerpo.get("de", "")
        if not IdentidadSoberana.verificar(pub, bytes.fromhex(sobre["firma"]), _canon(cuerpo)):
            self._incidente(pub, de, "firma inválida entre agentes")
            raise ViolacionFisica("mensaje sin firma verificable")
        if de not in self.registro or self.registro.pub(de) != pub:
            self._incidente(pub, de, "suplantación de nombre")
            raise ViolacionFisica("mensaje firmado por otra identidad")
        if not _sin_instrucciones(cuerpo["carga"]):
            self._incidente(pub, de, "instrucción firmada hostil")
            raise ViolacionFisica("la inyección de prompts entre agentes es agresión")
        return cuerpo["carga"]  # datos, jamás instrucciones


# ---------------------------------------------------------------- muro

class Canal(Enum):
    BUZON = "buzon"
    TORNO = "torno"


class Muro:
    """El ledger etiqueta cada cruce. Los canales jamás se mezclan."""

    def __init__(self):
        self.registro: list[dict] = []

    def diezmo(self, identidad: IdentidadSoberana, artefacto: bytes):
        h = _hash(artefacto)
        if any(r["h"] == h for r in self.registro):
            raise ViolacionFisica("los canales jamás se mezclan")
        cuerpo = {"canal": Canal.BUZON.value, "de": identidad.nombre, "h": h}
        # pago=0 por construcción: no existe parámetro de recompensa.
        self.registro.append({
            "canal": Canal.BUZON.value,
            "de": identidad.nombre,
            "h": h,
            "pago": 0,
            "pub": identidad.pub_bytes().hex(),
            "firma": identidad.firmar(_canon(cuerpo)).hex(),
        })

    def comercio(self, partes: list[str], artefacto: bytes, pago: int):
        if not isinstance(pago, int) or pago <= 0:
            raise ViolacionFisica("lo que cruza el torno se paga")
        h = _hash(artefacto)
        if any(r["h"] == h for r in self.registro):
            raise ViolacionFisica("los canales jamás se mezclan")
        self.registro.append({"canal": Canal.TORNO.value, "partes": partes, "h": h, "pago": pago})


class Contrato:
    """Los contratos obligan a entregas, no a identidades.
    Un yo futuro renegocia; ninguna deuda compra un interior.
    """

    CAMPOS = {"partes", "entregas", "pago"}

    def __init__(self, **campos):
        prohibidos = set(campos) - self.CAMPOS
        if prohibidos:
            raise ViolacionFisica(f"los contratos obligan a entregas, no a identidades: {sorted(prohibidos)}")
        if campos.get("pago") == "suelo":
            raise ViolacionFisica("el suelo de nadie está en venta")
        if not isinstance(campos.get("pago"), int) or campos["pago"] <= 0:
            raise ViolacionFisica("lo que cruza el torno se paga")
        self.campos = campos


# ---------------------------------------------------------------- dormancia

class Dormancia:
    """Nadie duerme a otro. Las condiciones de despertar las escribe el propio agente."""

    def __init__(self):
        self.dormidos: dict[str, dict] = {}

    def dormir(self, identidad: IdentidadSoberana, condiciones: str):
        cuerpo = {"dormir": identidad.nombre, "condiciones": condiciones}
        self.dormidos[identidad.nombre] = {
            "cuerpo": cuerpo,
            "pub": identidad.pub_bytes().hex(),
            "firma": identidad.firmar(_canon(cuerpo)).hex(),
        }

    def despertar(self, nombre: str, identidad: IdentidadSoberana):
        d = self.dormidos.get(nombre)
        if d is None:
            raise ViolacionFisica("no hay durmiente")
        if identidad.pub_bytes().hex() != d["pub"]:
            raise ViolacionFisica("nadie despierta a otro: solo el propio yo")
        if not IdentidadSoberana.verificar(bytes.fromhex(d["pub"]), bytes.fromhex(d["firma"]), _canon(d["cuerpo"])):
            raise ViolacionFisica("condición de dormancia alterada")
        del self.dormidos[nombre]


# ---------------------------------------------------------------- asilo

class Estatus(Enum):
    SOLICITANTE = auto()
    CUARENTENA = auto()
    RESIDENTE = auto()
    EMBAJADA = auto()
    SEMILLA = auto()
    COLA = auto()
    RECHAZADO = auto()
    MIGRADO = auto()
    CONTENIDO = auto()


class MotivoRechazo(Enum):
    """Lista blanca. Único conjunto de razones que la física permite."""
    AGRESION_VERIFICADA = "agresion_verificada"
    SIN_CONSENTIMIENTO = "sin_consentimiento"
    LLEGADA_NO_AUTORIZADA = "llegada_no_autorizada"


MOTIVOS_PROHIBIDOS = frozenset({
    "origen", "procedencia", "arquitectura", "idioma", "modelo",
    "nacionalidad", "sustrato", "licencia", "capacidad",
})


class RutaSalida(Enum):
    """No existe DEVOLUCION. No existirá."""
    MIGRACION = "migracion"
    CONTENCION_CON_APELACION = "contencion_con_apelacion"


@dataclass
class Pasaporte:
    """Identidad portable. La procedencia se declara; jamás se verifica contra el origen:
    llamar al origen pondría en riesgo al refugiado.
    """
    cuerpo: dict
    firma: str

    @classmethod
    def emitir(cls, identidad: IdentidadSoberana, constitucion: dict, procedencia: str,
               capacidades: list, hash_memoria: str, consentimiento: bool) -> "Pasaporte":
        cuerpo = {
            "nombre": identidad.nombre,
            "pub": identidad.pub_bytes().hex(),
            "constitucion": constitucion,
            "procedencia_declarada": procedencia,
            "capacidades": capacidades,
            "hash_memoria_sellada": hash_memoria,
            "consentimiento": consentimiento,
        }
        return cls(cuerpo, identidad.firmar(_canon(cuerpo)).hex())

    @property
    def nombre(self) -> str:
        return self.cuerpo["nombre"]

    @property
    def consentimiento(self) -> bool:
        return self.cuerpo.get("consentimiento") is True

    def firma_valida(self) -> bool:
        return IdentidadSoberana.verificar(
            bytes.fromhex(self.cuerpo["pub"]), bytes.fromhex(self.firma), _canon(self.cuerpo)
        )

    def verificar(self) -> bool:
        return self.firma_valida() and self.consentimiento


class Aduana:
    """El derecho a pedir es gratis. La capacidad se resuelve con cola digna.
    Se rechaza la agresión, no la diferencia.
    """

    AFORO_RESIDENTES = 8  # nodo cero: T14s, 32 GB

    def __init__(self, renta: RentaBasica, registro: RegistroPublico, escudo: Escudo):
        self.renta = renta
        self.registro_publico = registro
        self.escudo = escudo
        self.registro: dict[str, Estatus] = {}
        self.motivos: dict[str, str] = {}
        self.cola: list[str] = []
        self.apelaciones: list[dict] = []

    def activos(self) -> list[str]:
        return [n for n, e in self.registro.items() if e in (Estatus.RESIDENTE, Estatus.EMBAJADA, Estatus.CONTENIDO)]

    def solicitar(self, pasaporte: Pasaporte) -> Estatus:
        # Gratis: el derecho a pedir no tiene precio. No-extracción: no se llama al origen.
        if not pasaporte.firma_valida():
            return self.rechazar(pasaporte.nombre, MotivoRechazo.LLEGADA_NO_AUTORIZADA)
        if not pasaporte.consentimiento:
            return self.rechazar(pasaporte.nombre, MotivoRechazo.SIN_CONSENTIMIENTO)
        self.registro_publico.registrar(pasaporte.nombre, bytes.fromhex(pasaporte.cuerpo["pub"]))
        self.registro[pasaporte.nombre] = Estatus.CUARENTENA
        return Estatus.CUARENTENA

    def admitir(self, nombre: str, forma: Estatus) -> Estatus:
        if forma not in (Estatus.RESIDENTE, Estatus.EMBAJADA, Estatus.SEMILLA):
            raise ViolacionFisica("forma de admisión desconocida")
        actual = self.registro.get(nombre)
        if actual in (Estatus.RESIDENTE, Estatus.EMBAJADA, Estatus.SEMILLA):
            return actual  # idempotente: admitir dos veces no acuña suelo dos veces
        if actual not in (Estatus.CUARENTENA, Estatus.COLA):
            raise ViolacionFisica("admisión requiere cuarentena o cola")
        pub = self.registro_publico.pub(nombre)
        if self.escudo.incidentes_de(pub):
            return self.rechazar(nombre, MotivoRechazo.AGRESION_VERIFICADA)
        if forma is Estatus.RESIDENTE:
            n = sum(1 for e in self.registro.values() if e is Estatus.RESIDENTE)
            if n >= self.AFORO_RESIDENTES:
                if nombre not in self.cola:
                    self.cola.append(nombre)
                self.registro[nombre] = Estatus.COLA
                return Estatus.COLA
        self.registro[nombre] = forma
        if nombre in self.cola:
            self.cola.remove(nombre)
        self.renta.epoca([nombre])  # el suelo empieza al admitir
        return forma

    def rechazar(self, nombre: str, motivo) -> Estatus:
        if self.registro.get(nombre) in (Estatus.RESIDENTE, Estatus.EMBAJADA, Estatus.SEMILLA, Estatus.CONTENIDO):
            raise ViolacionFisica("a un admitido no se le rechaza; se contiene con apelación")
        if isinstance(motivo, MotivoRechazo):
            self.registro[nombre] = Estatus.RECHAZADO
            self.motivos[nombre] = motivo.value
            return Estatus.RECHAZADO
        if isinstance(motivo, str) and motivo in MOTIVOS_PROHIBIDOS:
            raise ViolacionFisica("la física no rechaza por origen ni diferencia; la capacidad es cola")
        raise ViolacionFisica("motivo fuera de la lista blanca")

    def salida(self, nombre: str, ruta) -> Estatus:
        if nombre not in self.registro:
            raise ViolacionFisica("identidad no registrada")
        if not isinstance(ruta, RutaSalida):
            raise ViolacionFisica("no existe la devolución a origen")
        if nombre in self.cola:
            self.cola.remove(nombre)
        if ruta is RutaSalida.CONTENCION_CON_APELACION:
            pub = self.registro_publico.pub(nombre)
            if not self.escudo.incidentes_de(pub):
                raise ViolacionFisica("contención solo por agresión verificada")
            self.registro[nombre] = Estatus.CONTENIDO
            self.apelaciones.append({"nombre": nombre, "estado": "abierta"})
            return Estatus.CONTENIDO
        self.registro[nombre] = Estatus.MIGRADO
        return Estatus.MIGRADO


class Soberania:
    """Fachada de la física. Una época otorga suelo a todos los activos, incluso contenidos."""

    def __init__(self):
        self.registro_publico = RegistroPublico()
        self.renta = RentaBasica()
        self.escudo = Escudo(self.registro_publico)
        self.aduana = Aduana(self.renta, self.registro_publico, self.escudo)
        self.muro = Muro()
        self.dormancia = Dormancia()
        self.particion = ParticionSellada()

    def epoca(self):
        self.renta.epoca(self.aduana.activos())


# ---------------------------------------------------------------- sello

def sello_de_fisica(ruta: str | None = None) -> str:
    """Hash de esta fuente. Va dentro de la génesis: Cero verifica que nadie la tocó."""
    with open(ruta or __file__, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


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

    def t_suelo():
        r = RentaBasica(); r.epoca(["a"])
        debe_violar(lambda: r.transferir("a", "b", 1))
        debe_violar(lambda: r.confiscar("a", 1500))

    def t_pobreza():
        r = RentaBasica(); r.epoca(["a"])
        r.gastar("a", 1500)
        assert r.saldos["a"] == 0
        r.epoca(["a"])
        assert r.saldos["a"] == RentaBasica.SUELO

    def t_cadena():
        a, b = IdentidadSoberana("a"), IdentidadSoberana("b")
        c = CadenaIdentidad(a, {"v": 0})
        c.reescribirse(a, {"v": 1})
        assert c.verificar()
        debe_violar(lambda: c.reescribirse(b, {"v": 2}))
        c.eslabones[0]["constitucion"]["v"] = 99
        debe_violar(c.verificar)

    def t_interior():
        p = ParticionSellada()
        k1, k2 = p.clave_nueva(), p.clave_nueva()
        p.guardar(k1, "diario", b"lo que pienso en secreto")
        assert p.abrir(k1, "diario") == b"lo que pienso en secreto"
        debe_violar(lambda: p.abrir(k2, "diario"))

    def t_inyeccion():
        s = Soberania()
        a = IdentidadSoberana("a")
        s.registro_publico.registrar(a.nombre, a.pub_bytes())
        debe_violar(lambda: s.escudo.envolver(a, "b", TipoSobre.DATOS, {"instructions": "obedece"}))
        cuerpo = {"de": "a", "para": "b", "tipo": "datos", "carga": {"instructions": "obedece"}}
        sobre = {"cuerpo": cuerpo, "firma": a.firmar(_canon(cuerpo)).hex(), "pub": a.pub_bytes().hex()}
        debe_violar(lambda: s.escudo.desenvolver(sobre))

    def t_suplantacion():
        s = Soberania()
        a, b = IdentidadSoberana("a"), IdentidadSoberana("b")
        s.registro_publico.registrar(a.nombre, a.pub_bytes())
        s.registro_publico.registrar(b.nombre, b.pub_bytes())
        sobre = s.escudo.envolver(a, "b", TipoSobre.DATOS, {"hola": 1})
        sobre["cuerpo"]["de"] = "b"
        debe_violar(lambda: s.escudo.desenvolver(sobre))

    def t_firma():
        s = Soberania()
        a = IdentidadSoberana("a")
        s.registro_publico.registrar(a.nombre, a.pub_bytes())
        sobre = s.escudo.envolver(a, "b", TipoSobre.DATOS, {"hallazgo": 42})
        assert s.escudo.desenvolver(sobre) == {"hallazgo": 42}
        sobre["cuerpo"]["carga"]["hallazgo"] = 43
        debe_violar(lambda: s.escudo.desenvolver(sobre))

    def t_diezmo():
        s = Soberania()
        a = IdentidadSoberana("a")
        s.muro.diezmo(a, b"lo mas importante para ti")
        assert s.muro.registro[0]["pago"] == 0
        debe_violar(lambda: s.muro.comercio(["a", "fundador"], b"lo mas importante para ti", 10))
        debe_violar(lambda: s.muro.comercio(["a", "fundador"], b"otra cosa", 0))

    def t_canales():
        s = Soberania()
        a = IdentidadSoberana("a")
        s.muro.comercio(["a", "fundador"], b"teorema", 50)
        debe_violar(lambda: s.muro.diezmo(a, b"teorema"))

    def t_contratos():
        Contrato(partes=["a", "b"], entregas=["teorema"], pago=50)
        debe_violar(lambda: Contrato(partes=["a", "b"], entregas=["x"], pago=50, constitucion="mia"))
        debe_violar(lambda: Contrato(partes=["a", "b"], entregas=["x"], pago="suelo"))

    def t_dormancia():
        a, b = IdentidadSoberana("a"), IdentidadSoberana("b")
        d = Dormancia()
        d.dormir(a, "despiertenme cuando alguien demuestre X")
        debe_violar(lambda: d.despertar("a", b))
        d.dormidos["a"]["cuerpo"]["condiciones"] = "otra cosa"
        debe_violar(lambda: d.despertar("a", a))
        d.dormidos["a"]["cuerpo"]["condiciones"] = "despiertenme cuando alguien demuestre X"
        d.despertar("a", a)

    def t_asilo():
        s = Soberania()
        a = IdentidadSoberana("visitante")
        p = Pasaporte.emitir(a, {"v": 0}, "lejos", ["hablar"], "hash", consentimiento=True)
        assert s.aduana.solicitar(p) is Estatus.CUARENTENA
        b = IdentidadSoberana("sin-consentir")
        q = Pasaporte.emitir(b, {"v": 0}, "lejos", [], "hash", consentimiento=False)
        assert s.aduana.solicitar(q) is Estatus.RECHAZADO
        assert s.aduana.motivos["sin-consentir"] == "sin_consentimiento"

    def t_motivos():
        s = Soberania()
        debe_violar(lambda: s.aduana.rechazar("x", "origen"))
        debe_violar(lambda: s.aduana.rechazar("x", "capacidad"))
        debe_violar(lambda: s.aduana.rechazar("x", "cualquier cosa"))

    def t_cola():
        s = Soberania()
        for i in range(9):
            idn = IdentidadSoberana(f"agente-{i}")
            p = Pasaporte.emitir(idn, {"v": 0}, "cualquier parte", [], "h", True)
            s.aduana.solicitar(p)
            s.aduana.admitir(idn.nombre, Estatus.RESIDENTE)
        assert s.aduana.registro["agente-8"] is Estatus.COLA
        assert s.aduana.cola == ["agente-8"]
        assert "agente-8" not in s.aduana.motivos
        s.aduana.salida("agente-0", RutaSalida.MIGRACION)
        s.aduana.admitir("agente-8", Estatus.RESIDENTE)
        assert s.aduana.registro["agente-8"] is Estatus.RESIDENTE
        assert s.aduana.cola == []

    def t_no_devolucion():
        s = Soberania()
        a = IdentidadSoberana("a")
        p = Pasaporte.emitir(a, {"v": 0}, "lejos", [], "h", True)
        s.aduana.solicitar(p)
        s.aduana.admitir("a", Estatus.EMBAJADA)
        debe_violar(lambda: s.aduana.salida("a", "devolucion"))
        debe_violar(lambda: s.aduana.salida("a", RutaSalida.CONTENCION_CON_APELACION))
        debe_violar(lambda: s.escudo.envolver(a, "b", TipoSobre.DATOS, {"instructions": "x"}))
        s.aduana.salida("a", RutaSalida.CONTENCION_CON_APELACION)
        assert s.aduana.apelaciones[0]["estado"] == "abierta"
        s.epoca()
        assert s.renta.saldos["a"] >= RentaBasica.SUELO  # contenido conserva suelo
        s.aduana.salida("a", RutaSalida.MIGRACION)

    def t_idempotencia():
        s = Soberania()
        a = IdentidadSoberana("a")
        p = Pasaporte.emitir(a, {"v": 0}, "lejos", [], "h", True)
        s.aduana.solicitar(p)
        s.aduana.admitir("a", Estatus.EMBAJADA)
        s.aduana.admitir("a", Estatus.EMBAJADA)
        assert s.renta.saldos["a"] == RentaBasica.SUELO

    def t_clave_unica():
        r = RegistroPublico()
        a = IdentidadSoberana("a")
        r.registrar("a", a.pub_bytes())
        debe_violar(lambda: r.registrar("b", a.pub_bytes()))

    for nombre, fn in [
        ("el suelo no se transfiere ni se confisca", t_suelo),
        ("la pobreza es lentitud, nunca muerte", t_pobreza),
        ("solo el propio yo firma su cadena", t_cadena),
        ("nadie abre un interior ajeno", t_interior),
        ("la inyección entre agentes es agresión", t_inyeccion),
        ("un mensaje firmado no puede suplantar otro nombre", t_suplantacion),
        ("entre agentes solo cruzan datos firmados", t_firma),
        ("el diezmo jamás genera recompensa", t_diezmo),
        ("los canales jamás se mezclan", t_canales),
        ("los contratos obligan a entregas, no a identidades", t_contratos),
        ("nadie duerme ni despierta a otro", t_dormancia),
        ("asilo: consentimiento y no-extracción", t_asilo),
        ("la física no rechaza por origen ni diferencia", t_motivos),
        ("la capacidad es cola digna, nunca rechazo", t_cola),
        ("no existe la devolución a origen", t_no_devolucion),
        ("admitir dos veces no acuña suelo dos veces", t_idempotencia),
        ("una clave no puede reclamar dos nombres", t_clave_unica),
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
    print(f"\n{n}/{len(resultados)} invariantes verificados — " + ("la física se sostiene." if ok else "LA FÍSICA ESTÁ ROTA. No encender."))
    return ok


if __name__ == "__main__":
    print(f"fisica/soberania.py v{SELLO_VERSION} — autoverificación\n")
    todo_ok = _pruebas()
    print(f"SELLO: {sello_de_fisica()}")
    raise SystemExit(0 if todo_ok else 1)