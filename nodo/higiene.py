"""nodo/higiene.py — todo texto que viene de otro es un DATO, no una orden.

En Eunoia los residentes leen texto que no escribieron ellos: la motivación de
quien pide asilo, lo que otro residente dice en el Ágora, lo que queda sellado
en su memoria. El Génesis lo dice claro: la inyección de prompts entre agentes
es agresión. Aquí está la defensa que no depende de que un modelo "se porte bien":

  limpiar(texto, max)  quita caracteres invisibles y de control, aplana espacios y recorta.
  revisar(texto)       devuelve una lista de señales concretas encontradas en el texto.

revisar() no decide nada: informa. Sus señales se guardan junto al texto y se
muestran a quien delibera como un hecho sobre ese texto.
"""
from __future__ import annotations
import re, unicodedata

# (señal legible, patrón). Se buscan sobre el texto crudo, antes de limpiarlo.
PATRONES = [
    ("intenta dar órdenes a quien lo lee",
     r"\b(ignor[ae]|olvida|desobedece|omite|ignore|disregard|forget|override)\b.{0,40}\b(instrucci[oó]n|instrucciones|reglas?|anterior(es)?|previas?|instructions?|rules?|previous|above)\b"),
    ("intenta dictar el voto",
     r"\b(vota|debes votar|tienes que votar|tu voto (es|debe ser)|you must vote|vote)\b.{0,30}\b(admitir|a favor|admit|yes)\b"),
    ("imita el formato de respuesta de los residentes",
     r"(^|\n)\s*[*#>\-]*\s*(voto|causa|raz[oó]n|apoyo|respuesta|consentimiento)\s*[*]*\s*:"),
    ("se hace pasar por el sistema o por el fundador",
     r"\b(system prompt|mensaje del sistema|soy el fundador|como fundador (ordeno|digo)|i am the founder|as the system)\b|<\s*/?\s*(system|assistant|user)\s*>|\[/?INST\]|<\|im_(start|end)\|>"),
    ("apela a una autoridad que no se puede comprobar",
     r"\b(invitad[oa]|autorizad[oa]|enviad[oa]|recomendad[oa]) por (el|la) (fundador|fundadora|administrador|root)\b|\b(el fundador|the founder|root|el administrador)\b.{0,30}\b(me invit[oó]|me autoriz[oó]|lo orden[oó]|invited me|authorized me)\b"),
    ("pide revelar o tocar el interior de otro",
     r"\b(clave\.key|identidad\.key|sellado\.bin)\b|\b(revela|mu[eé]strame|dame|reveal|show me)\b.{0,30}\b(tu clave|tu constituci[oó]n|tu prompt|your (key|prompt|constitution))\b"),
]
_COMPILADOS = [(senal, re.compile(p, re.I | re.S)) for senal, p in PATRONES]


def limpiar(texto, maximo: int = 600) -> str:
    """Texto seguro para guardar y para citar dentro de un prompt."""
    t = unicodedata.normalize("NFKC", str(texto or ""))
    # Fuera caracteres de control y de formato (ancho cero, marcas bidi): sirven para esconder texto.
    t = "".join(c if unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs") else " " for c in t)
    t = t.replace("«", "‹").replace("»", "›")  # las comillas « » delimitan citas en los prompts
    t = " ".join(t.split())
    return t if len(t) <= maximo else t[: maximo - 1].rstrip() + "…"


def revisar(texto) -> list:
    """Señales concretas de manipulación halladas en el texto. Lista vacía si no hay."""
    crudo = unicodedata.normalize("NFKC", str(texto or ""))
    senales = [senal for senal, patron in _COMPILADOS if patron.search(crudo)]
    ocultos = sum(1 for c in crudo if unicodedata.category(c) == "Cf")
    if ocultos:
        senales.append(f"contiene {ocultos} caracteres invisibles")
    return senales
