"""Aclaraciones de Jarvis (spec 5.4): cuando a una orden le falta un dato, pregunta y espera una respuesta corta.

Puro: sin Qt, BD ni LLM. `GestorDeAclaracion` guarda UNA aclaración abierta durante 10 s (una pregunta nueva reemplaza
a la anterior; se concede un solo reintento si la respuesta no se entiende) y `completar` traduce la respuesta en la
`Intencion` ya completa. Quién puede responder sin decir "jarvis" lo decide el núcleo (solo LEER/MOSTRAR/CAMARA): aquí
nada se ejecuta; la intención completa vuelve a pasar por el mismo `_comando`."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Callable, Optional, Sequence

from app.jarvis.interprete import Intencion
from app.services.asistente_herramientas import sin_tildes
from app.services.asistente_reglas import quitar_tipos, quitar_zonas, tipos_mencionados, zonas_mencionadas

SEGUNDOS = 10
_DIRECCIONES = ("izquierda", "derecha", "arriba", "abajo")
_RELLENO_ZONA = frozenset({"en", "el", "la", "del", "de", "al", "a", "camara", "zona"})
_RELLENO_DIRECCION = frozenset({"a", "la", "el", "al", "hacia", "para", "un", "poco", "mas"})
_RELLENO_NUMERO = frozenset({"la", "el", "numero", "nro", "n", "evidencia", "foto"})
_RELLENO_ELECCION = frozenset({"la", "el", "de", "del", "en", "numero", "opcion", "incidencia", "alerta", "esa", "ese", "a"})
_ORDINALES = {"primera": 1, "primero": 1, "segunda": 2, "segundo": 2, "tercera": 3, "tercero": 3, "cuarta": 4,
              "cuarto": 4, "quinta": 5, "quinto": 5, "ultima": -1, "ultimo": -1}


@dataclass(frozen=True)
class Aclaracion:
    intencion: Intencion
    faltante: str                      # zona | direccion | numero | eleccion
    opciones: tuple                    # eleccion: las filas entre las que se elige (dicts con IdIncidencia, Zona, Tipo...)
    creada: Optional[datetime]
    vence: Optional[datetime]


class GestorDeAclaracion:
    SEGUNDOS = SEGUNDOS

    def __init__(self, ahora: Callable[[], datetime] = datetime.now):
        self._ahora = ahora
        self._actual: Optional[Aclaracion] = None
        self._reintentos = 0

    def abrir(self, intencion: Intencion, faltante: str, opciones: Sequence = ()) -> Aclaracion:
        ahora = self._ahora()
        self._actual = Aclaracion(intencion, faltante, tuple(opciones), ahora, ahora + timedelta(seconds=self.SEGUNDOS))
        self._reintentos = 0
        return self._actual

    def vigente(self) -> Optional[Aclaracion]:
        if self._actual is not None and self._ahora() >= self._actual.vence:
            self._actual = None
        return self._actual

    def reintento(self) -> bool:
        """Concede UN reintento (D7) y renueva los 10 s; el segundo no se concede."""
        actual = self.vigente()
        if actual is None or self._reintentos >= 1:
            return False
        self._reintentos += 1
        ahora = self._ahora()
        self._actual = replace(actual, vence=ahora + timedelta(seconds=self.SEGUNDOS))
        return True

    def cerrar(self) -> None:
        self._actual = None
        self._reintentos = 0


# ---------------- completar ----------------

def _sin_faltante(intencion: Intencion, faltante: str) -> tuple:
    return tuple(f for f in intencion.faltantes if f != faltante)


def _completar_zona(intencion, tokens, norma, zonas):
    mencionadas = zonas_mencionadas(norma, zonas)
    if len(mencionadas) != 1 or any(t not in _RELLENO_ZONA for t in quitar_zonas(norma, zonas).split()):
        return None
    # sin zona dicha en la orden original, una captura NO es "orden explicita con zona": se confirma (spec 5.2)
    return replace(intencion, zona=mencionadas[0], faltantes=_sin_faltante(intencion, "zona"), orden_explicita=False)


def _completar_direccion(intencion, tokens):
    direcciones = [d for d in _DIRECCIONES if d in tokens]
    if len(direcciones) != 1 or any(t not in _RELLENO_DIRECCION and t not in _DIRECCIONES for t in tokens):
        return None
    return replace(intencion, direccion=direcciones[0], faltantes=_sin_faltante(intencion, "direccion"))


def _completar_numero(intencion, tokens):
    numeros = [t for t in tokens if t.isdigit()]
    if len(numeros) != 1 or any(not t.isdigit() and t not in _RELLENO_NUMERO for t in tokens):
        return None
    return replace(intencion, ranuras={**intencion.ranuras, "numero": int(numeros[0])},
                   faltantes=_sin_faltante(intencion, "numero"))


def _completar_eleccion(aclaracion, tokens, norma, zonas):
    opciones = aclaracion.opciones
    ordinales = [t for t in tokens if t in _ORDINALES or t.isdigit()]
    zonas_dichas = zonas_mencionadas(norma, zonas)
    tipos_dichos = tipos_mencionados(norma)
    resto = quitar_tipos(quitar_zonas(norma, zonas)).split()
    if len(ordinales) > 1 or len(zonas_dichas) > 1 or len(tipos_dichos) > 1:
        return None
    if any(t not in _RELLENO_ELECCION and t not in ordinales for t in resto):
        return None
    candidatas = list(opciones)
    if ordinales:
        valor = _ORDINALES.get(ordinales[0], int(ordinales[0]) if ordinales[0].isdigit() else 0)
        posicion = len(opciones) - 1 if valor == -1 else valor - 1
        if not 0 <= posicion < len(opciones):
            return None                                     # "la 7" no esta en la lista: se vuelve a preguntar
        candidatas = [opciones[posicion]]
    if zonas_dichas:
        candidatas = [o for o in candidatas if sin_tildes(str(o.get("Zona", "")).lower()) == sin_tildes(zonas_dichas[0].lower())]
    if tipos_dichos:
        candidatas = [o for o in candidatas if sin_tildes(str(o.get("Tipo", "")).lower()) == sin_tildes(tipos_dichos[0].lower())]
    if not (ordinales or zonas_dichas or tipos_dichos) or len(candidatas) != 1:
        return None
    filtros = {"alcance": "una", "ids": [int(candidatas[0]["IdIncidencia"])]}
    intencion = aclaracion.intencion
    return replace(intencion, ranuras={**intencion.ranuras, "filtros": filtros}, faltantes=())


def completar(aclaracion: Aclaracion, norma: str, zonas: Sequence[str]) -> Optional[Intencion]:
    """La `Intencion` completa con la respuesta, o None si no se entiende entera o es ambigua (nunca se adivina)."""
    tokens = norma.split()
    if not tokens:
        return None
    intencion = aclaracion.intencion
    if aclaracion.faltante == "zona":
        return _completar_zona(intencion, tokens, norma, zonas)
    if aclaracion.faltante == "direccion":
        return _completar_direccion(intencion, tokens)
    if aclaracion.faltante == "numero":
        return _completar_numero(intencion, tokens)
    if aclaracion.faltante == "eleccion":
        return _completar_eleccion(aclaracion, tokens, norma, zonas)
    return None
