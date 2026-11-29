"""Clasificador de preguntas por reglas (sin LLM): decide que herramienta de
lectura corresponde a una pregunta y con que argumentos.

Nace del spike: el modelo local no sabia elegir funciones (0/12), asi que
esa decision se hace aqui, de forma determinista y evaluable. El LLM solo
redacta la respuesta con los datos ya obtenidos.

Politica central (revision final): si una parte de la pregunta no se sabe
traducir a un filtro (un tiempo raro, dos zonas, dos intenciones...), se
devuelve None. Ignorarla en silencio devolveria MAS datos de los pedidos
presentados como si respondieran la pregunta."""
import re
from datetime import datetime

from app.services.asistente_herramientas import sin_tildes

MINUTOS_MAXIMOS = 525600  # un anio: mas que eso es casi seguro un error de transcripcion

_BASE = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
    "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
    "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiun": 21,
    "veintiuno": 21, "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
    "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90,
}
_DECENAS = "treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa"
_UNIDADES = "un|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve"
_TODAS = "|".join(sorted(_BASE, key=len, reverse=True))
_NUMERO = rf"\d+|(?:{_DECENAS})(?: y (?:{_UNIDADES}))?|{_TODAS}"
_MINUTOS_POR_UNIDAD = {"m": 1, "h": 60, "d": 1440}

_DURACION = re.compile(rf"\b({_NUMERO})\s*(minutos?|mins?|horas?|hrs?|h|dias?)\b")
_HACE_N_DIAS = re.compile(rf"\bhace\s+({_NUMERO})\s*dias?\b")
_Y_MEDIA = re.compile(r"\s*y media\b")
_CUANTIFICADOR = re.compile(r"\b(mas de|menos de|casi|aproximadamente|unos|unas|alrededor de|mas o menos)\b")
_MEDIA_HORA = re.compile(r"\bmedia hora\b")
_ULTIMO = re.compile(r"\bultim[oa] (minuto|hora|dia)\b")
_HOY = re.compile(r"\bhoy\b")
_TIEMPO_NO_SOPORTADO = re.compile(
    r"\b(ayer|anteayer|anoche|semanas?|mes|meses|manana|madrugada|tardes?|noches?|rato|poco|recien|"
    r"anos?|segundos?|segs?|lunes|martes|miercoles|jueves|viernes|sabado|domingo|enero|febrero|marzo|"
    r"abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\b"
    r"|\bultim[oa]s (minutos|horas|dias)\b"
    r"|\b(a las|a la|entre las|desde las|desde la|hasta las|antes de las|despues de las) "
    r"(\d+|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)\b"
    r"|\b\d{1,2}(:\d{2})?\s*(am|pm)\b")

_NOMBRES_DE_TIPO = {"Sabotaje": r"sabotajes?", "Panico": r"panicos?", "Amenaza": r"amenazas?", "Fatiga": r"fatigas?"}
_SINONIMOS_DE_ZONA = {
    "ingreso": ("entrada", "acceso", "puerta principal"),
    "estacionamiento": ("parqueo", "parqueadero", "cochera"),
    "pasillo": ("corredor",),
}
_ZONA_DESCONOCIDA = re.compile(r"\bzonas?\s+(norte|sur|este|oeste|centro|central|alta|baja|\d+)\b")

_HISTORIAL = re.compile(r"\b(turnos?|guardias?)\b")
_CONFLICTO_CON_TURNO = re.compile(
    r"\b(incidenc\w*|alertas?|eventos?|sabotajes?|panicos?|amenazas?|pasa|paso|ocurri\w*|sucedi\w*|sucede|"
    r"novedad(es)?|resumen)\b")
_EVIDENCIAS = re.compile(r"\b(fotos?|fotografias?|videos?|imagenes|imagen|evidencias?)\b")
_ENTIDAD_INCIDENCIA = re.compile(r"\b(incidencias?|incidentes?|alertas?|eventos?)\b")
_RANKING_DE_ZONAS = re.compile(r"\b(por zonas?|cada zona|que zona|cual zona|zonas)\b")
_POR_ZONA = re.compile(r"\bzonas?\b|\bdonde\b.*\bmas\b|\bmas\b.*\bdonde\b")
_CONTEO = re.compile(
    r"\b(cuant[oa]s?|cuenta|conteo|desglose)\b|\btotal de\b|\bpor tipo\b|\bcada tipo\b")
_DOMINIO = re.compile(
    r"\b(incidencias?|incidentes?|alertas?|eventos?|alarmas?|pasa|paso|ocurri\w*|sucedi\w*|sucede|"
    r"hubo|sabotajes?|panicos?|amenazas?|fatigas?|novedad(es)?|algo raro|registr\w*)\b")

_SIN_ZONA = frozenset({"listar_historial_turnos", "contar_incidencias_por_zona"})
_SOLO_INCIDENCIAS = frozenset({"listar_incidencias", "contar_incidencias_por_tipo", "contar_incidencias_por_zona"})


def _valor(numero):
    return int(numero) if numero.isdigit() else sum(_BASE[parte] for parte in numero.split(" y "))


def _minutos_atras(plano, ahora):
    """Devuelve (minutos | None, soportado). 'soportado' es False cuando la
    pregunta pide un tiempo que no se sabe traducir bien."""
    if _TIEMPO_NO_SOPORTADO.search(plano) or _HACE_N_DIAS.search(plano):
        return None, False
    duraciones = list(_DURACION.finditer(plano))
    if duraciones or _MEDIA_HORA.search(plano):
        if _CUANTIFICADOR.search(plano):
            return None, False  # "hace mas de una hora" pide lo contrario de "la ultima hora"
        minutos = sum(_valor(d.group(1)) * _MINUTOS_POR_UNIDAD[d.group(2)[0]] for d in duraciones)
        if duraciones and duraciones[-1].group(2)[0] == "h" and _Y_MEDIA.match(plano, duraciones[-1].end()):
            minutos += 30
        if not duraciones:
            minutos = 30
        return (minutos, True) if 0 < minutos <= MINUTOS_MAXIMOS else (None, False)
    ultimo = _ULTIMO.search(plano)
    if ultimo:
        return {"minuto": 1, "hora": 60, "dia": 1440}[ultimo.group(1)], True
    if _HOY.search(plano):
        medianoche = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
        return max(1, int((ahora - medianoche).total_seconds() // 60)), True
    return None, True


_ALIAS_CONFIGURADOS = {}   # zona (sin tildes, minusculas) -> alias ya normalizados que el Administrador le dio


def configurar_alias(alias_por_zona):
    """Registra los alias de zona (Tanda 2). REEMPLAZA el conjunto anterior (no acumula); {} lo vacia. Se suman a los
    sinonimos de codigo, que no se tocan."""
    global _ALIAS_CONFIGURADOS
    _ALIAS_CONFIGURADOS = {sin_tildes(zona.lower()): tuple(alias) for zona, alias in alias_por_zona.items()}


def alias_configurados():
    """Una copia de los alias en memoria (para restaurarlos si una recarga falla a medias)."""
    return {zona: tuple(alias) for zona, alias in _ALIAS_CONFIGURADOS.items()}


def alias_de_zona(zona):
    """Los otros nombres de una zona: sinonimos de codigo + alias configurados."""
    plano = sin_tildes(zona.lower())
    return _SINONIMOS_DE_ZONA.get(plano, ()) + _ALIAS_CONFIGURADOS.get(plano, ())


def _patron_de_zona(zona):
    plano = sin_tildes(zona.lower())
    variantes = sorted([plano, *alias_de_zona(zona)], key=len, reverse=True)   # la mas larga primero
    return r"\b(?:" + "|".join(re.escape(v) + r"(?:e?s)?" for v in variantes) + r")\b"


def zonas_mencionadas(plano, zonas):
    return [z for z in zonas if re.search(_patron_de_zona(z), plano)]


def _tipos_mencionados(plano):
    return [tipo for tipo, patron in _NOMBRES_DE_TIPO.items() if re.search(rf"\b{patron}\b", plano)]


def _herramienta(plano, zona):
    """Herramienta segun la intencion, o None si hay ambiguedad o no hay dominio."""
    if _HISTORIAL.search(plano):
        # turnos por zona no existe; "que paso en el turno" son incidencias, no el historial
        if zona or _CONFLICTO_CON_TURNO.search(plano) or _RANKING_DE_ZONAS.search(plano):
            return None
        return "listar_historial_turnos"
    if _EVIDENCIAS.search(plano):
        # no hay conteo de evidencias por zona, y "incidencias y fotos" son dos preguntas
        if _RANKING_DE_ZONAS.search(plano) or _ENTIDAD_INCIDENCIA.search(plano):
            return None
        return "listar_evidencias"
    if zona is None and _POR_ZONA.search(plano):
        return "contar_incidencias_por_zona"
    if _CONTEO.search(plano) and _DOMINIO.search(plano):
        # "cuanto es quince por cuatro" no es un conteo de incidencias: hace falta contexto del sistema
        return "contar_incidencias_por_tipo"
    if _DOMINIO.search(plano):
        return "listar_incidencias"
    return None


def interpretar_pregunta(texto, zonas, ahora=None):
    """(herramienta, argumentos) o None si no es una pregunta que el sistema
    sepa responder. `zonas` son los nombres de zona de la BD."""
    ahora = ahora or datetime.now()
    plano = sin_tildes(texto.lower()).strip()
    if not plano:
        return None

    minutos, soportado = _minutos_atras(plano, ahora)
    mencionadas = zonas_mencionadas(plano, zonas)
    if not soportado or len(mencionadas) > 1:
        return None
    if not mencionadas and _ZONA_DESCONOCIDA.search(plano):
        return None
    zona = mencionadas[0] if mencionadas else None

    herramienta = _herramienta(plano, zona)
    if herramienta is None:
        return None

    tipos = _tipos_mencionados(plano)
    if tipos and herramienta not in _SOLO_INCIDENCIAS:
        return None  # las evidencias y los turnos no se filtran por tipo de incidencia
    if len(tipos) > 1 and herramienta != "contar_incidencias_por_tipo":
        return None  # el conteo por tipo ya muestra todos los tipos; un listado no admite dos

    argumentos = {}
    if zona and herramienta not in _SIN_ZONA:
        argumentos["zona"] = zona
    if len(tipos) == 1:
        argumentos["tipo"] = tipos[0]
    if minutos:
        argumentos["minutos_atras"] = minutos
    return herramienta, argumentos


# ---- API publica para el interprete de Jarvis (navegacion con filtros) ----

def ventana_minutos(plano, ahora):
    """(minutos | None, soportado): el tiempo de una frase; 'soportado' es False si no se sabe traducir bien."""
    return _minutos_atras(plano, ahora)


def tipos_mencionados(plano):
    return _tipos_mencionados(plano)


def quitar_zonas(plano, zonas):
    """El texto sin las menciones de zona (incluidos sus sinonimos de varias palabras)."""
    for zona in zonas:
        plano = re.sub(_patron_de_zona(zona), " ", plano)
    return plano


def quitar_tipos(plano):
    for patron in _NOMBRES_DE_TIPO.values():
        plano = re.sub(rf"\b{patron}\b", " ", plano)
    return plano


def sustituir_zona(plano, zona_vieja, zona_nueva, zonas):
    """La pregunta con otra zona ('¿y en el ingreso?'): cambia la mención de la zona vieja (o la única que haya) y, si
    no hay ninguna, agrega 'en el <zona>' al final. `plano` ya va sin tildes y en minúsculas."""
    nueva = sin_tildes(zona_nueva.lower())
    plano = " ".join(re.sub(r"[¿?¡!]", " ", plano).split())
    if zona_vieja is None:
        presentes = zonas_mencionadas(plano, zonas)
        zona_vieja = presentes[0] if len(presentes) == 1 else None
    if zona_vieja is not None:
        sustituida = re.sub(_patron_de_zona(zona_vieja), nueva, plano, count=1)
        if sustituida != plano:
            return sustituida
    return f"{plano.rstrip('.')} en el {nueva}"
