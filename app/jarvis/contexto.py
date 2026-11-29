"""Contexto de diálogo de Jarvis (spec 5.4): de qué se estaba hablando.

Memoria en proceso (se pierde al cerrar sesión). Guarda la última zona, la última acción repetible, las incidencias
mostradas o nombradas (ids) y la última consulta de datos. TODO caduca a los 5 minutos del último `recordar_*`;
pasado ese tiempo no se devuelve nada, y lo caducado no reaparece aunque luego se recuerde otra cosa. Sin Qt, BD ni LLM:
el contexto solo AYUDA a resolver una frase, nunca la ejecuta ni sube su riesgo (eso lo decide el núcleo)."""
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Callable, Optional

VIGENCIA_SEG = 300
_CAMPOS_DE_INCIDENCIA = ("IdIncidencia", "Zona", "Tipo", "FechaHora")


class Contexto:
    def __init__(self, ahora: Callable[[], datetime] = datetime.now, vigencia_seg: int = VIGENCIA_SEG):
        self._ahora = ahora
        self._vigencia = timedelta(seconds=vigencia_seg)
        self._tocado: Optional[datetime] = None
        self._vaciar()

    def _vaciar(self):
        self._zona = None
        self._accion = None
        self._incidencias = ()
        self._consulta = None
        self._consulta_zona = None
        self._ultimo = None

    # ---- vigencia ----
    def _vigente(self) -> bool:
        return self._tocado is not None and self._ahora() - self._tocado <= self._vigencia

    def _tocar(self):
        """Todo `recordar_*` pasa por aqui: lo caducado se borra ANTES de guardar, y la vigencia se renueva."""
        if not self._vigente():
            self._vaciar()
        self._tocado = self._ahora()

    def limpiar(self) -> None:
        self._vaciar()
        self._tocado = None

    # ---- recordar ----
    def recordar_zona(self, zona: Optional[str]) -> None:
        self._tocar()
        self._zona = zona

    def recordar_accion(self, intencion) -> None:
        self._tocar()
        self._accion = intencion
        self._ultimo = "accion"

    def olvidar_accion(self) -> None:
        """Lo que se hizo despues no es repetible: 'otra vez' ya no debe volver a una accion ANTERIOR."""
        self._accion = None
        if self._ultimo == "accion":
            self._ultimo = None

    def recordar_incidencias(self, filas) -> None:
        """Copia solo los campos que se usan y las deja inmutables: mutar la lista original no cambia lo guardado."""
        self._tocar()
        guardadas = []
        for fila in filas or ():
            try:
                id_ = int(fila["IdIncidencia"])
            except (KeyError, TypeError, ValueError):
                continue
            copia = {campo: fila.get(campo) for campo in _CAMPOS_DE_INCIDENCIA if campo in fila}
            copia["IdIncidencia"] = id_
            guardadas.append(MappingProxyType(copia))
        self._incidencias = tuple(guardadas)

    def recordar_consulta(self, texto: Optional[str], zona: Optional[str] = None) -> None:
        self._tocar()
        self._consulta = texto
        self._consulta_zona = zona
        self._ultimo = "consulta"

    # ---- leer (solo lectura) ----
    @property
    def ultimo(self) -> Optional[str]:
        """Lo más reciente que se recordó: "accion" o "consulta" (para saber de qué habla un 'y en el ingreso')."""
        return self._ultimo if self._vigente() else None

    @property
    def zona(self) -> Optional[str]:
        return self._zona if self._vigente() else None

    @property
    def accion(self):
        return self._accion if self._vigente() else None

    @property
    def incidencias(self) -> tuple:
        return self._incidencias if self._vigente() else ()

    @property
    def consulta(self) -> Optional[str]:
        return self._consulta if self._vigente() else None

    @property
    def consulta_zona(self) -> Optional[str]:
        return self._consulta_zona if self._vigente() else None
