"""Clasificador de preguntas por reglas (sin LLM): decide que herramienta de
lectura corresponde a una pregunta y con que argumentos.

Nace del spike: el modelo local no sabia elegir funciones (0/12), asi que
esa decision se hace aqui, de forma determinista y evaluable. El LLM solo
redacta la respuesta con los datos ya obtenidos."""
import re
from datetime import datetime

from app.services.asistente_herramientas import sin_tildes

MINUTOS_MAXIMOS = 525600  # un anio: mas que eso es casi seguro un error de transcripcion

_NUMEROS = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
            "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12}
_UNIDADES = {"minuto": 1, "hora": 60, "dia": 1440}

_CANTIDAD_UNIDAD = re.compile(
    r"\b(\d+|" + "|".join(_NUMEROS) + r")\s+(minutos?|horas?|dias?)\b")
_MEDIA_HORA = re.compile(r"\bmedia hora\b")
_ULTIMA_HORA = re.compile(r"\bultim[oa] hora\b")
_ULTIMO_DIA = re.compile(r"\bultimo dia\b")
_HOY = re.compile(r"\bhoy\b")
_TIEMPO_NO_SOPORTADO = re.compile(
    r"\b(ayer|anteayer|anoche|semanas?|mes|meses|manana|madrugada)\b")

_HISTORIAL = re.compile(r"\b(turnos?|guardias?)\b")
_EVIDENCIAS = re.compile(r"\b(fotos?|fotografias?|videos?|imagenes|imagen|evidencias?)\b")
_POR_ZONA = re.compile(r"\b(zonas?|donde)\b")
_CONTEO = re.compile(
    r"\b(cuant[oa]s?|cuenta|conteo|desglose)\b|\btotal de\b|\bpor tipo\b|\bcada tipo\b")
_DOMINIO = re.compile(
    r"\b(incidencias?|incidentes?|alertas?|eventos?|alarmas?|pasa|paso|ocurri\w*|sucedi\w*|sucede|"
    r"hubo|sabotajes?|panicos?|amenazas?|novedad(es)?|algo raro|registr\w*)\b")


def _minutos_atras(plano, ahora):
    """Devuelve (minutos | None, soportado). 'soportado' es False cuando la
    pregunta pide un tiempo que no se sabe traducir: ignorarlo devolveria
    todo el historial como si respondiera a la pregunta."""
    if _TIEMPO_NO_SOPORTADO.search(plano):
        return None, False
    explicito = _CANTIDAD_UNIDAD.search(plano)
    if explicito:
        cantidad = explicito.group(1)
        cantidad = int(cantidad) if cantidad.isdigit() else _NUMEROS[cantidad]
        minutos = cantidad * _UNIDADES[explicito.group(2).rstrip("s")]
        return (minutos, True) if 0 < minutos <= MINUTOS_MAXIMOS else (None, False)
    if _MEDIA_HORA.search(plano):
        return 30, True
    if _ULTIMA_HORA.search(plano):
        return 60, True
    if _ULTIMO_DIA.search(plano):
        return 1440, True
    if _HOY.search(plano):
        medianoche = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
        return max(1, int((ahora - medianoche).total_seconds() // 60)), True
    return None, True


def _zonas_mencionadas(plano, zonas):
    return [z for z in zonas if re.search(r"\b" + re.escape(sin_tildes(z.lower())) + r"\b", plano)]


def interpretar_pregunta(texto, zonas, ahora=None):
    """(herramienta, argumentos) o None si no es una pregunta que el sistema
    sepa responder. `zonas` son los nombres de zona de la BD."""
    ahora = ahora or datetime.now()
    plano = sin_tildes(texto.lower()).strip()
    if not plano:
        return None

    minutos, soportado = _minutos_atras(plano, ahora)
    mencionadas = _zonas_mencionadas(plano, zonas)
    if not soportado or len(mencionadas) > 1:
        return None
    zona = mencionadas[0] if mencionadas else None

    if _HISTORIAL.search(plano):
        herramienta = "listar_historial_turnos"
    elif _EVIDENCIAS.search(plano):
        herramienta = "listar_evidencias"
    elif zona is None and _POR_ZONA.search(plano):
        herramienta = "contar_incidencias_por_zona"
    elif _CONTEO.search(plano):
        herramienta = "contar_incidencias_por_tipo"
    elif _DOMINIO.search(plano):
        herramienta = "listar_incidencias"
    else:
        return None

    argumentos = {}
    if zona and herramienta not in ("listar_historial_turnos", "contar_incidencias_por_zona"):
        argumentos["zona"] = zona
    if minutos:
        argumentos["minutos_atras"] = minutos
    return herramienta, argumentos
