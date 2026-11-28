"""Confirmacion pendiente (spec 5.3).

Una sola a la vez: una nueva REEMPLAZA a la anterior. Vence a los 15 s y NUNCA se ejecuta al vencer.
Un 'si' o 'no' sin pendiente no significa nada. La frase de respuesta debe ser solo eso (con un
'por favor' a lo sumo): 'si el patio' o 'no se' no confirman ni cancelan."""
from dataclasses import dataclass
from types import MappingProxyType
from datetime import datetime, timedelta
from typing import Callable, Optional

_ACEPTAR = frozenset({"si", "dale", "confirmo", "hazlo", "ejecutalo", "ejecuta", "adelante", "acepto"})
_CANCELAR = frozenset({"no", "cancelar", "olvidalo"})
_CORTESIA = frozenset({"por", "favor", "porfa", "porfavor"})
PALABRAS_DE_CONFIRMACION = _ACEPTAR | _CANCELAR | _CORTESIA     # publico: la calibracion no las acepta de alias


def clasificar_respuesta(texto_normalizado: str) -> Optional[str]:
    """'aceptar' | 'cancelar' | None segun la frase, haya o no algo pendiente. El nucleo la usa para
    IGNORAR un 'si' o un 'no' sueltos cuando no hay nada que confirmar."""
    palabras = [p for p in texto_normalizado.split() if p not in _CORTESIA]
    if not palabras or len(palabras) > 3:       # 'no no no' / 'si si' valen; mas palabras ya es otra frase
        return None
    if all(p in _ACEPTAR for p in palabras):
        return "aceptar"
    if all(p in _CANCELAR for p in palabras):
        return "cancelar"
    return None


def _congelar(valor):
    """Copia profunda de solo lectura: un dict -> MappingProxyType, una lista -> tupla."""
    if isinstance(valor, dict):
        return MappingProxyType({k: _congelar(v) for k, v in valor.items()})
    if isinstance(valor, (list, tuple)):
        return tuple(_congelar(v) for v in valor)
    return valor


@dataclass(frozen=True)
class Pendiente:
    acciones: tuple          # ((nombre en REGISTRO, ranuras), ...)
    origen: str              # "alto_impacto" | "sugerencia" | "ambigua"
    descripcion: str
    creada: datetime
    vence: datetime
    sensible: bool = False    # la VOZ no dice su contenido (sugerencia de la regla 1)


class GestorDeConfirmacion:
    SEGUNDOS = 15

    def __init__(self, ahora: Callable[[], datetime] = datetime.now):
        self._ahora = ahora
        self._pendiente: Optional[Pendiente] = None
        self._vencida: Optional[Pendiente] = None
        self.reemplazada: Optional[Pendiente] = None

    def proponer(self, acciones, origen: str, descripcion: str, sensible: bool = False) -> Pendiente:
        self.pendiente()  # si la anterior ya vencio, queda como vencida y no cuenta como reemplazada
        self.reemplazada = self._pendiente
        creada = self._ahora()
        # lo que se confirma es lo que se mostro: una copia congelada, ajena a quien la propuso
        self._pendiente = Pendiente(tuple((nombre, _congelar(ranuras)) for nombre, ranuras in acciones), origen,
                                    descripcion, creada,
                                    creada + timedelta(seconds=self.SEGUNDOS), sensible)
        return self._pendiente

    def pendiente(self) -> Optional[Pendiente]:
        if self._pendiente is not None and self._ahora() >= self._pendiente.vence:
            self._vencida, self._pendiente = self._pendiente, None
        return self._pendiente

    def respuesta(self, texto_normalizado: str) -> Optional[str]:
        if self.pendiente() is None:
            return None
        return clasificar_respuesta(texto_normalizado)

    def aceptar(self) -> Optional[Pendiente]:
        pendiente = self.pendiente()
        self._pendiente = None
        return pendiente

    def cancelar(self) -> Optional[Pendiente]:
        return self.aceptar()

    def tomar_vencida(self) -> Optional[Pendiente]:
        self.pendiente()  # actualiza el vencimiento
        vencida, self._vencida = self._vencida, None
        return vencida
