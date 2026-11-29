"""Sugerencias de Jarvis por REGLAS (spec 5.6): qué revisar cuando el usuario lo pide.

Puro: sin Qt, BD ni LLM. Las reglas deciden las acciones (nunca el LLM, que a lo sumo redacta una frase aparte). Una
sugerencia es de una o dos acciones que se confirman juntas; solo usa acciones de CÁMARA, MOSTRAR y la captura
(ESCRIBIR_BAJO), jamás las de alto impacto ni las prohibidas. La regla 1 (Pánico o Amenaza) es SENSIBLE: la voz no la
dice. Orden de prioridad: 1 Pánico/Amenaza, 2 Sabotaje, 3 cámara caída, 4 nada."""
from dataclasses import dataclass, field
from typing import Mapping, Sequence

from app.services.asistente_herramientas import sin_tildes

_TIPOS_SENSIBLES = frozenset({"panico", "amenaza"})


@dataclass(frozen=True)
class Sugerencia:
    acciones: tuple            # ((nombre en REGISTRO, ranuras), ...)
    descripcion: str           # determinista: es lo que la tarjeta muestra y lo que se confirma
    sensible: bool             # regla 1: la voz solo dice el mensaje neutro
    regla: int
    hechos: dict = field(default_factory=dict)   # lo que el LLM puede usar para redactar una frase (solo si no es sensible)


def _tipo(fila) -> str:
    return sin_tildes(str(fila.get("Tipo", "")).strip().lower())


def _mas_reciente(filas):
    return max(filas, key=lambda f: str(f.get("FechaHora", "")))


def _con_camara(zona: str, zonas_con_camara: Sequence[str]):
    return next((z for z in zonas_con_camara if z.lower() == str(zona).lower()), None)


def _abrir_incidencias(zona):
    return ("abrir_pantalla", {"pantalla": "incidencias", "filtros": {"zona": zona, "solo_sin_atender": True}})


def sugerir(pendientes: Sequence[Mapping], camaras: Mapping[str, str], zonas_con_camara: Sequence[str]) -> Sugerencia:
    """`pendientes`: incidencias SIN ATENDER (de cualquier tipo); `camaras`: {zona: conectada|sin_senal|sabotaje}."""
    urgentes = [f for f in pendientes if _tipo(f) in _TIPOS_SENSIBLES]
    if urgentes:
        fila = _mas_reciente(urgentes)
        zona = fila.get("Zona", "")
        hechos = {"regla": 1, "zona": zona, "total": len(urgentes)}
        camara = _con_camara(zona, zonas_con_camara)
        if camara is None:
            return Sugerencia((_abrir_incidencias(zona),), f"Mostrar las incidencias sin atender de {zona}", True, 1, hechos)
        return Sugerencia((("ampliar", {"zona": camara}), ("capturar", {"zona": camara})),
                          f"Ampliar {camara} y capturar evidencia", True, 1, hechos)

    sabotajes = [f for f in pendientes if _tipo(f) == "sabotaje"]
    if sabotajes:
        reciente = _mas_reciente(sabotajes)
        zona = reciente.get("Zona", "")
        hechos = {"regla": 2, "zona": zona, "total": len(sabotajes), "fecha": str(reciente.get("FechaHora", ""))}
        camara = _con_camara(zona, zonas_con_camara)
        if camara is None:
            return Sugerencia((_abrir_incidencias(zona),), f"Mostrar las incidencias sin atender de {zona}", False, 2, hechos)
        return Sugerencia((_abrir_incidencias(camara), ("ampliar", {"zona": camara})),
                          f"Mostrar las incidencias sin atender de {camara} y ampliar {camara}", False, 2, hechos)

    caidas = sorted(z for z, estado in camaras.items() if estado == "sin_senal" and _con_camara(z, zonas_con_camara))
    if caidas:
        zona = _con_camara(caidas[0], zonas_con_camara)
        return Sugerencia((("reconectar", {"zona": zona}),), f"Reconectar la cámara de {zona}", False, 3,
                          {"regla": 3, "zona": zona, "total": len(caidas)})

    texto = "No hay pendientes" if not pendientes else "No hay urgencias"
    return Sugerencia((("vista_general", {}),), f"{texto}; mostrar la vista general", False, 4,
                      {"regla": 4, "total": len(pendientes)})
