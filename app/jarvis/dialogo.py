"""Resolución de frases que dependen del contexto (spec 5.4): pronombres, repeticiones y elipsis.

Puro: sin Qt, sin BD, sin LLM. Solo DEVUELVE una `Intencion`; es el núcleo quien la pasa por `_comando` (riesgo,
confirmación, sensibilidad). Regla de oro: lo resuelto con contexto se marca `inferida=True` y NUNCA sube de nivel; una
acción que escribe (la captura) con algo inferido va siempre a confirmación. Sin contexto vigente (caduca a los 5
minutos) o con una frase que no se entiende entera, devuelve None y la frase sigue su camino normal (datos)."""
import re
from dataclasses import replace
from typing import Optional, Sequence

from app.jarvis.acciones import REGISTRO, Riesgo
from app.jarvis.contexto import Contexto
from app.jarvis.interprete import Intencion
from app.services.asistente_herramientas import sin_tildes
from app.services.asistente_reglas import quitar_zonas, sustituir_zona, zonas_mencionadas

_MAS = frozenset({"mas", "un poco mas", "otro poco mas", "otro poco", "mas todavia", "todavia mas"})
_MAS_HACIA = re.compile(r"^(?:un poco )?mas (?:(?:a|hacia|para) )?(?:la |el )?(izquierda|derecha|arriba|abajo)$")
_DESHACER = frozenset({"regresar", "devolver", "devuelve", "devuelvelo", "devuelvela", "dejalo como estaba",
                       "dejala como estaba", "dejar como estaba", "deshacer", "deshazlo", "deshazla"})
_REPETIR = frozenset({"otra vez", "de nuevo", "repetir", "otra", "otra mas", "una vez mas", "repetir otra vez",
                      "repetir de nuevo"})
_RELLENO_ELIPSIS = frozenset({"en", "el", "la", "del", "de", "al", "a"})
_OPUESTA = {"izquierda": "derecha", "derecha": "izquierda", "arriba": "abajo", "abajo": "arriba"}
_CON_ZONA = frozenset({"zoom_in", "zoom_out", "zoom_reset", "mover", "ampliar", "capturar", "reconectar"})


def _deshacer(accion: Intencion) -> Intencion:
    if accion.accion in ("zoom_in", "zoom_out"):
        return replace(accion, accion="zoom_reset", direccion=None, inferida=True)
    if accion.accion == "mover" and accion.direccion in _OPUESTA:
        return replace(accion, direccion=_OPUESTA[accion.direccion], inferida=True)
    # no hay un "inverso" claro (una captura no se deshace, una pantalla tampoco): se pregunta, nunca se adivina
    return Intencion("comando", accion="deshacer", faltantes=("deshacer",))


def _elipsis(norma, tokens, zonas, contexto: Contexto) -> Optional[Intencion]:
    """'¿y en el ingreso?': la MISMA acción de cámara (o la misma consulta) con otra zona. Solo cambia la zona."""
    mencionadas = zonas_mencionadas(norma, zonas)
    if len(mencionadas) != 1:
        return None                       # dos zonas, una desconocida o ninguna: no es una elipsis que se entienda
    if any(t not in _RELLENO_ELIPSIS for t in quitar_zonas(" ".join(tokens[1:]), zonas).split()):
        return None                       # 'y ayer', 'y que mas': cambiar el tiempo o el tipo no se entiende (D1)
    nueva = mencionadas[0]
    if contexto.ultimo == "accion":
        accion = contexto.accion
        if accion is None or accion.accion not in _CON_ZONA:
            return None
        return replace(accion, zona=nueva, faltantes=(), inferida=True)
    if contexto.ultimo == "consulta" and contexto.consulta:
        consulta = sustituir_zona(sin_tildes(contexto.consulta.lower()), contexto.consulta_zona, nueva, zonas)
        return Intencion("datos", ranuras={"consulta": consulta})
    return None


def resolver(norma: str, tokens: Sequence[str], zonas: Sequence[str], contexto: Contexto) -> Optional[Intencion]:
    """Para frases que el intérprete deja en `datos`: la Intencion que el contexto les da, o None."""
    if not tokens:
        return None
    if tokens[0] == "y":
        return _elipsis(norma, tokens, zonas, contexto)
    if contexto.ultimo != "accion" or contexto.accion is None:
        return None                       # los pronombres hablan de la ULTIMA accion, no de una consulta
    accion = contexto.accion
    if norma in _MAS:
        return replace(accion, inferida=True) if accion.accion in ("zoom_in", "zoom_out") else None
    coincide = _MAS_HACIA.match(norma)
    if coincide:
        return replace(accion, direccion=coincide.group(1), inferida=True) if accion.accion == "mover" else None
    if norma in _DESHACER:
        return _deshacer(accion)
    if norma in _REPETIR:
        return replace(accion, inferida=True)       # nunca directa: una captura repetida pide confirmacion
    return None


def completar_zona(intencion: Intencion, contexto: Contexto) -> Intencion:
    """'acércalo', 'toma una foto' sin zona: usa la del contexto y lo MARCA como inferido. Solo si lo único que falta es
    la zona (un mover sin dirección sigue preguntando) y la acción no es de alto impacto."""
    if intencion.tipo != "comando" or intencion.faltantes != ("zona",) or intencion.zona is not None:
        return intencion
    zona = contexto.zona
    registro = REGISTRO.get(intencion.accion)
    if zona is None or registro is None or registro.riesgo in (Riesgo.ESCRIBIR_ALTO, Riesgo.EXTERNO):
        return intencion
    return replace(intencion, zona=zona, faltantes=(), inferida=True)
