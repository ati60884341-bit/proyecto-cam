"""Interprete de intenciones de Jarvis: comando, datos o prohibida.

La CABEZA de la frase (su primer verbo, ya en infinitivo gracias al normalizador) decide la accion y
el resto llena las ranuras (zona, direccion). Todo lo que no sea un comando reconocido es 'datos': el
asistente de datos ya responde 'no entendi' cuando no sabe. Ante duda sobre una accion que escribe
(dos zonas, sin zona) NUNCA se adivina: se marca la ranura como faltante."""
from dataclasses import dataclass, field
from typing import Optional, Sequence

from app.jarvis.acciones import es_prohibida
from app.jarvis.activacion import quitar_palabra
from app.jarvis.normalizador import normalizar
from app.services.asistente_reglas import zonas_mencionadas


@dataclass(frozen=True)
class Intencion:
    tipo: str                      # "comando" | "datos" | "prohibida"
    accion: Optional[str] = None   # zoom_in | zoom_out | zoom_reset | mover | ampliar | vista_general | capturar |
                                   # amenaza_on | amenaza_off
    zona: Optional[str] = None
    direccion: Optional[str] = None
    orden_explicita: bool = False
    faltantes: tuple = ()
    ranuras: dict = field(default_factory=dict)   # ranuras extra (pantalla, filtros, numero...)


_DIRECCIONES = ("izquierda", "derecha", "arriba", "abajo")
_VERBOS_MOVER = {"mover", "girar", "voltear", "rotar", "apuntar", "inclinar"}
_VERBOS_REINICIAR = {"regresar", "restablecer", "quitar", "resetear", "volver", "devolver"}
_VERBOS_VER = {"mostrar", "ver"}
_VERBOS_ENCENDER = {"activar", "encender", "prender"}
_VERBOS_APAGAR = {"apagar", "desactivar"}
_VERBOS_CAPTURA = {"tomar", "sacar", "capturar", "hacer"}
_TODO = {"todo", "todas", "todos", "general"}
_DATOS = {"foto", "fotos", "fotografia", "fotografias", "evidencia", "evidencias", "incidencia", "incidencias",
          "alerta", "alertas", "evento", "eventos", "turno", "turnos", "resumen", "imagen", "imagenes"}
# Solo el objeto en SINGULAR es una orden de capturar: "toma las fotos / fotos del patio" pide fotos que ya existen.
_OBJETOS_CAPTURA = {"foto", "fotografia", "captura", "imagen", "evidencia"}
_ARTICULOS = {"una", "la", "el", "un", "otra"}
# referencias al pasado o a lo ya guardado: la frase es una consulta, no una orden de capturar ("la
# captura es la unica accion que escribe")
_REFERENCIA_AL_PASADO = {"ayer", "anoche", "anteayer", "carpeta", "guardada", "guardadas", "guardado", "guardados",
                         "anterior", "anteriores", "pasado", "pasada", "paso"}
_NECESITAN_ZONA = {"zoom_in", "zoom_out", "zoom_reset", "mover", "ampliar", "capturar"}


def _comando(accion, zona, direccion=None, orden_explicita=False, zona_ambigua=False):
    faltantes = []
    if accion in _NECESITAN_ZONA and (zona is None or zona_ambigua):
        faltantes.append("zona")
    if accion == "mover" and direccion is None:
        faltantes.append("direccion")
    return Intencion("comando", accion=accion, zona=None if zona_ambigua else zona, direccion=direccion,
                     orden_explicita=orden_explicita, faltantes=tuple(faltantes))


def _objeto_pegado_al_verbo(tokens):
    """'tomar una foto' / 'sacar captura' si; 'tomar nota de evidencias' no: el objeto va pegado."""
    i = 1
    if len(tokens) > i and tokens[i] in _ARTICULOS:
        i += 1
    return len(tokens) > i and tokens[i] in _OBJETOS_CAPTURA


def interpretar(texto: str, zonas: Sequence[str], ahora=None) -> Intencion:
    # el nucleo ya quita la palabra de activacion; aqui tambien (es idempotente) para que la
    # frase se pueda interpretar sola
    norma = normalizar(quitar_palabra(texto))
    tokens = norma.split()
    if not tokens:
        return Intencion("datos")
    if es_prohibida(norma):
        return Intencion("prohibida")

    cabeza, palabras = tokens[0], set(tokens)
    mencionadas = zonas_mencionadas(norma, zonas)
    zona = mencionadas[0] if len(mencionadas) == 1 else None
    ambigua = len(mencionadas) > 1

    def comando(accion, direccion=None, orden_explicita=False):
        return _comando(accion, zona, direccion, orden_explicita, ambigua)

    if palabras & {"amenaza", "amenazas"}:
        if cabeza in _VERBOS_ENCENDER:
            return Intencion("comando", accion="amenaza_on")
        if cabeza in _VERBOS_APAGAR:
            return Intencion("comando", accion="amenaza_off")

    if "vista general" in norma or (cabeza in _VERBOS_VER and palabras & _TODO and not mencionadas):
        return _comando("vista_general", None)
    if cabeza in _VERBOS_VER and palabras & _DATOS:
        return Intencion("datos")

    if "zoom" in palabras and (cabeza in _VERBOS_REINICIAR or palabras & {"normal", "original"}
                               or "sin" in palabras):
        return comando("zoom_reset")
    if cabeza == "alejar" or (cabeza == "zoom" and "out" in palabras):
        return comando("zoom_out")
    if cabeza == "acercar" or (cabeza in ("hacer", "zoom") and "zoom" in palabras):
        return comando("zoom_in")

    if cabeza in _VERBOS_MOVER:
        direcciones = [d for d in _DIRECCIONES if d in palabras]
        # dos direcciones distintas ("a la derecha no a la izquierda") son ambiguas: nunca gana una por azar
        return comando("mover", direccion=direcciones[0] if len(direcciones) == 1 else None)

    if cabeza == "ampliar" or "pantalla completa" in norma or (cabeza in _VERBOS_VER and mencionadas):
        return comando("ampliar")

    if not palabras & _REFERENCIA_AL_PASADO and (
            cabeza == "capturar" or (cabeza in _VERBOS_CAPTURA and _objeto_pegado_al_verbo(tokens))):
        return comando("capturar", orden_explicita=True)

    return Intencion("datos")
