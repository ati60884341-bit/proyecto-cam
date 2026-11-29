"""Modo ronda (Tanda 2): UNA vuelta por las zonas con camara, en orden, unos segundos por zona. Pura: sin Qt ni
temporizadores (los mueve el controlador de monitoreo) y sin acceso a la BD ni a la red."""
from typing import Optional, Sequence

SEGUNDOS_POR_RONDA = 10


class Ronda:
    def __init__(self, zonas: Sequence[str], segundos: int = SEGUNDOS_POR_RONDA):
        self.segundos = segundos
        self.actual: Optional[str] = None
        self._pendientes = list(zonas)
        self._fin = False

    def siguiente(self) -> Optional[str]:
        """La proxima zona, o None cuando la vuelta termino (y sigue en None: una ronda no se reinicia sola)."""
        if self._pendientes:
            self.actual = self._pendientes.pop(0)
            return self.actual
        self.actual, self._fin = None, True
        return None

    @property
    def terminada(self) -> bool:
        return self._fin

    @property
    def restantes(self) -> list:
        return list(self._pendientes)
