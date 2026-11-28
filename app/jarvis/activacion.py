"""Palabra de activacion de Jarvis.

La voz la exige (un tercero cerca del microfono no debe ejecutar nada); el texto escrito no.
Las variantes base salen de transcripciones MEDIDAS (docs/resultados/medicion_voz_y_latencia.md):
'jarvis' pronunciado en ingles se transcribe siempre 'Charles'. Los alias de calibracion se suman
a la lista base. Se compara por token, sin tildes ni mayusculas: nunca por subcadena.
No es un control de acceso: quien diga 'Charles, toma una foto' ejecuta."""
import re
from typing import Iterable, Optional, Sequence

from app.services.asistente_herramientas import sin_tildes

VARIANTES_BASE = frozenset({"jarvis", "yarvis", "harvis", "jarbis", "yarbis", "charles"})

_PALABRA = re.compile(r"\w+")

# La palabra solo activa al principio (precedida unicamente de saludos y cortesias) o al final ('acerca el patio,
# jarvis'). Nombrar a jarvis en medio de una frase ('dile a jarvis que si') no lo activa.
_ANTES = frozenset({"hola", "oye", "hey", "ok", "okay", "buenas", "buenos", "dias", "tardes", "noches", "por", "favor",
                    "porfa", "disculpa", "perdona", "perdon", "mira", "eh", "bueno", "entonces", "me", "puedes",
                    "podrias", "podria", "quiero", "necesito", "quisiera", "gustaria", "que", "ahora", "ya", "si"})
_DESPUES = frozenset({"por", "favor", "porfa", "gracias", "ahora", "ya"})


def _plano(token):
    return sin_tildes(token.lower())


def _tokens(texto):
    return [_plano(m.group()) for m in _PALABRA.finditer(texto)]


def _secuencias_de_alias(alias):
    return [t for t in (_tokens(a) for a in alias) if t]


def _posicion_valida(tokens, primero, ultimo):
    antes = [t[2] for t in tokens[:primero]]
    despues = [t[2] for t in tokens[ultimo + 1:]]
    return all(t in _ANTES for t in antes) or all(t in _DESPUES for t in despues) or len(despues) <= 1


def _spans(texto, alias):
    """Tramos (inicio, fin) del texto original que son la palabra de activacion (en una posicion valida)."""
    tokens = [(m.start(), m.end(), _plano(m.group())) for m in _PALABRA.finditer(texto)]
    secuencias = _secuencias_de_alias(alias)
    encontrados, i = [], 0
    while i < len(tokens):
        if tokens[i][2] in VARIANTES_BASE:
            if _posicion_valida(tokens, i, i):
                encontrados.append((tokens[i][0], tokens[i][1]))
            i += 1
            continue
        for sec in secuencias:
            if [t[2] for t in tokens[i:i + len(sec)]] == sec:
                if _posicion_valida(tokens, i, i + len(sec) - 1):
                    encontrados.append((tokens[i][0], tokens[i + len(sec) - 1][1]))
                i += len(sec) - 1
                break
        i += 1
    return encontrados


def contiene_palabra(texto: str, alias: Iterable[str] = ()) -> bool:
    return bool(_spans(texto, alias))


def elegir_hipotesis(hipotesis: Sequence[str], alias: Iterable[str] = ()) -> Optional[str]:
    """La PRIMERA hipotesis del reconocedor (en el orden recibido) que contiene la palabra;
    si ninguna la tiene, None. Una hipotesis sin la palabra nunca se elige."""
    alias = list(alias)
    return next((h for h in hipotesis if contiene_palabra(h, alias)), None)


def quitar_palabra(texto: str, alias: Iterable[str] = ()) -> str:
    """Quita la palabra (y la coma o espacios pegados) y conserva el resto tal cual."""
    resultado, cursor = [], 0
    for inicio, fin in _spans(texto, alias):
        resultado.append(texto[cursor:inicio])
        cola = re.match(r"[,;:]*\s*", texto[fin:])
        cursor = fin + cola.end()
    resultado.append(texto[cursor:])
    return re.sub(r"\s+", " ", "".join(resultado)).strip()
