"""Calibracion de la palabra de activacion (spec 5.2).

El usuario dice "Jarvis" REPETICIONES veces; cada vez el reconocedor devuelve varias hipotesis. Las
transcripciones que se repiten en al menos MINIMO_COINCIDENCIAS repeticiones (p. ej. 'ya hardy') pasan a
ser alias de la palabra de activacion. Como un alias activa la voz, NUNCA puede ser una palabra comun, un
verbo de comando, una zona ni una palabra de confirmacion ('toma', 'patio', 'si'...): la validacion se
aplica al calcular, al guardar y al cargar (un archivo editado a mano tambien se filtra).
Sin Qt ni base de datos."""
import json
import os
import re
import tempfile
from dataclasses import dataclass
from typing import Iterable, Sequence

from app.config import RUTA_CONFIG_JARVIS
from app.jarvis.activacion import VARIANTES_BASE, contiene_palabra
from app.jarvis.confirmacion import PALABRAS_DE_CONFIRMACION
from app.jarvis.normalizador import VERBOS_CONOCIDOS
from app.services.asistente_herramientas import sin_tildes

REPETICIONES = 5
MINIMO_COINCIDENCIAS = 2
MAXIMO_PALABRAS = 3

_PALABRA = re.compile(r"\w+")

_ZONAS = frozenset({"ingreso", "patio", "estacionamiento", "pasillo",
                    "ingresos", "patios", "estacionamientos", "pasillos"})

# articulos, preposiciones, conjunciones, cortesias y los sustantivos/adverbios de las ordenes. No incluye 'ya':
# 'ya hardy' es justo lo medido.
_COMUNES = frozenset({
    "el", "la", "los", "las", "un", "una", "unos", "unas", "lo", "al", "del", "de", "a", "en", "con", "sin", "por",
    "para", "y", "o", "u", "e", "que", "se", "me", "te", "le", "mi", "tu", "su", "es", "son", "hay", "esta", "este",
    "esto", "eso", "ese", "mas", "menos", "muy", "como", "cuando", "donde", "hola", "oye", "buenas", "buenos", "dias",
    "tardes", "noches", "favor", "porfa", "puedes", "podrias", "quiero", "necesito",
    "camara", "camaras", "foto", "fotos", "fotografia", "evidencia", "evidencias", "captura", "capturas", "zoom",
    "vista", "general", "todo", "toda", "pantalla", "completa", "derecha", "izquierda", "arriba", "abajo",
})

# Palabras que, SOLAS, no pueden ser la palabra de activacion: 'ya' suelto activaria a Jarvis en cualquier charla
# ('ya me voy') y haria que 'ya si' confirmara una accion pendiente. Dentro de una frase ('ya hardy') si valen.
_MULETILLAS = frozenset({
    "ya", "ok", "okey", "okay", "vale", "bueno", "buena", "bien", "pues", "eh", "ah", "ay", "uy", "hey", "oiga", "oigan",
    "ahora", "ahorita", "claro", "listo", "lista", "perfecto", "entonces", "mira", "mire", "gracias", "adios", "aja",
    "aqui", "ahi", "alla", "nada", "algo", "nadie", "todo", "toda", "siempre", "nunca", "tambien", "ademas",
})
MINIMO_LETRAS_PALABRA_SUELTA = 4

RESERVADAS = frozenset(VERBOS_CONOCIDOS | _ZONAS | PALABRAS_DE_CONFIRMACION | _COMUNES)


def _palabras(texto):
    return [m.group() for m in _PALABRA.finditer(sin_tildes(texto.lower()))]


def _normalizar_alias(valor):
    """El alias en su forma canonica ('ya hardy') o None si no es un alias admisible."""
    if not isinstance(valor, str):
        return None
    palabras = _palabras(valor)
    if not palabras or len(palabras) > MAXIMO_PALABRAS:
        return None
    if len("".join(palabras)) < 2:
        return None
    if any(p in RESERVADAS for p in palabras):
        return None
    if len(palabras) == 1 and (len(palabras[0]) < MINIMO_LETRAS_PALABRA_SUELTA or palabras[0] in _MULETILLAS):
        return None
    return " ".join(palabras)


def calcular_alias(repeticiones: Sequence[Sequence[str]], base=VARIANTES_BASE) -> list:
    """Cada repeticion es la lista de hipotesis de UNA vez que se dijo 'jarvis'. Una transcripcion cuenta una
    vez por repeticion. Ordenados por frecuencia y luego alfabeticamente."""
    cuenta = {}
    for hipotesis in repeticiones:
        candidatos = set()
        for h in hipotesis:
            alias = _normalizar_alias(h)
            if alias is not None and not any(p in base for p in alias.split()):
                candidatos.add(alias)
        for alias in candidatos:
            cuenta[alias] = cuenta.get(alias, 0) + 1
    elegidos = [(a, n) for a, n in cuenta.items() if n >= MINIMO_COINCIDENCIAS]
    return [a for a, _ in sorted(elegidos, key=lambda par: (-par[1], par[0]))]


def _filtrar(valores: Iterable) -> list:
    vistos, resultado = set(), []
    for v in valores:
        alias = _normalizar_alias(v)
        if alias is not None and alias not in vistos:
            vistos.add(alias)
            resultado.append(alias)
    return resultado


def cargar_alias(ruta=RUTA_CONFIG_JARVIS) -> list:
    """Nunca lanza: un archivo ausente, corrupto o de otra forma equivale a 'sin alias'."""
    try:
        with open(ruta, encoding="utf-8") as archivo:
            datos = json.load(archivo)
        if not isinstance(datos, dict) or not isinstance(datos.get("alias"), list):
            return []
        return _filtrar(datos["alias"])
    except Exception:        # OSError, JSON corrupto, RecursionError por un JSON muy anidado...: sin alias
        return []


def guardar_alias(alias: Iterable[str], ruta=RUTA_CONFIG_JARVIS) -> None:
    """Escritura atomica: archivo temporal en la misma carpeta y reemplazo. Si algo falla lanza OSError y el
    archivo anterior queda intacto (sin temporales sobrantes)."""
    contenido = json.dumps({"alias": _filtrar(alias)}, ensure_ascii=False, indent=2)
    carpeta = os.path.dirname(os.path.abspath(ruta))
    descriptor, temporal = tempfile.mkstemp(dir=carpeta, prefix=".jarvis_config_", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            archivo.write(contenido)
            archivo.flush()
            os.fsync(archivo.fileno())          # un corte de luz no debe dejar el archivo vacio tras el reemplazo
        os.replace(temporal, ruta)
    except BaseException:
        try:
            os.remove(temporal)
        except OSError:
            pass
        raise


MINIMO_RECONOCIDAS_SIN_ALIAS = 3


@dataclass(frozen=True)
class ResultadoCalibracion:
    alias: list           # alias nuevos (sin los de la lista base)
    reconocidas: int      # repeticiones en que la lista BASE ya habria reconocido la palabra
    total: int

    def resumen(self) -> str:
        if self.alias:
            return (f"Calibrado: además aceptaré {', '.join(self.alias)}. "
                    f"Reconocí «jarvis» en {self.reconocidas} de {self.total} intentos.")
        if self.reconocidas >= MINIMO_RECONOCIDAS_SIN_ALIAS:
            return f"No hacen falta alias: reconocí «jarvis» en {self.reconocidas} de {self.total} intentos."
        return (f"No logré reconocer bien la palabra ({self.reconocidas} de {self.total}). Prueba otro micrófono, "
                "habla más cerca o en un lugar más silencioso.")


class SesionDeCalibracion:
    """Las repeticiones de una calibracion en curso: cada una es la lista de hipotesis de UNA vez que el usuario
    dijo 'jarvis' (vacia si el reconocedor no entendio nada)."""

    def __init__(self, repeticiones: int = REPETICIONES):
        self._total = repeticiones
        self._repeticiones = []

    @property
    def restantes(self) -> int:
        return self._total - len(self._repeticiones)

    def agregar(self, hipotesis: Sequence[str]) -> bool:
        """Devuelve True cuando ya estan todas las repeticiones; lo que llegue despues se ignora."""
        if self.restantes > 0:
            self._repeticiones.append(list(hipotesis))
        return self.restantes <= 0

    def resultado(self) -> ResultadoCalibracion:
        reconocidas = sum(1 for r in self._repeticiones if any(contiene_palabra(h) for h in r))
        return ResultadoCalibracion(calcular_alias(self._repeticiones), reconocidas, len(self._repeticiones))
