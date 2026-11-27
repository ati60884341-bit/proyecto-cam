"""Guardarrail de la narracion del asistente.

Medido: el LLM local de 1.5B redacta bien con una fila o con conteos, pero
omite filas, mezcla categorias y a veces escribe basura en listas largas. Este
modulo (a) comprueba lo comprobable de su respuesta y (b) ofrece una plantilla
determinista de respaldo, que el codigo usa si la comprobacion falla o si el
LLM no esta disponible.

Es un filtro HEURISTICO, no una prueba de verdad. Lo que SI rechaza: cifras,
horas o fechas que no estan en los DATOS (la pregunta del usuario no cuenta
como dato); hechos clave ausentes (tipos, zonas, totales, duraciones de las
primeras filas, mas el total cuando hay filas sin detallar); negaciones
(siempre hay al menos un registro); afirmaciones sobre estado o gravedad que
no se pueden comprobar ("ya atendido", "leve", "falsa alarma"); marcado HTML y
enlaces; texto muy largo; letras sueltas.
Lo que NO comprueba: que cada hecho este asociado a la fila correcta ("dos
videos y una foto" cuando es uno de cada), numeros escritos con letras fuera
del total, ni la calidad de la prosa."""
import re
from datetime import datetime

from app.services.asistente_herramientas import LIMITE_FILAS_HERRAMIENTA, sin_tildes

LIMITE_HECHOS = 3  # filas cuyos hechos se exigen y que la plantilla detalla
LONGITUD_MAXIMA_RESPUESTA = 400  # se muestra, se habla por TTS y se registra

_TOKEN_NUMERICO = re.compile(r"\d+[:/]\d+|\d+")
_NUMEROS_EN_LETRAS = {
    1: ("un", "uno", "una"), 2: ("dos",), 3: ("tres",), 4: ("cuatro",), 5: ("cinco",), 6: ("seis",),
    7: ("siete",), 8: ("ocho",), 9: ("nueve",), 10: ("diez",), 11: ("once",), 12: ("doce",),
    13: ("trece",), 14: ("catorce",), 15: ("quince",), 16: ("dieciseis",), 17: ("diecisiete",),
    18: ("dieciocho",), 19: ("diecinueve",), 20: ("veinte",),
}
_LISTADOS = {"listar_incidencias": "incidencia", "listar_evidencias": "evidencia"}
# una consonante sola (excepto h y x, que pueden ser unidades) no es una palabra del espanol
_MARCADO = re.compile(r"[<>]|https?://|www\.", re.IGNORECASE)
_NEGACION = re.compile(r"\b(no|ningun[oa]?|nunca|tampoco|sin)\b")
_AFIRMACION_NO_VERIFICABLE = re.compile(
    r"\b(atendid[oa]s?|resuelt[oa]s?|solucionad[oa]s?|controlad[oa]s?|falsas? alarmas?|sin importancia|"
    r"leves?|menor(es)?)\b")
_LETRA_SUELTA = re.compile(r"(?<![\w/:])([b-df-gj-np-tv-wz])(?![\w/:])")


def plano(texto):
    return sin_tildes(str(texto).lower())


def numeros_inventados(respuesta, fuente):
    """Cifras (y horas/fechas completas) de `respuesta` que no estan, tal cual,
    en `fuente`. Se compara por token: '11' no se da por bueno solo porque
    aparezca dentro de '27/11' o '11:20'."""
    conocidos = set(_TOKEN_NUMERICO.findall(fuente))
    return sorted({n for n in _TOKEN_NUMERICO.findall(respuesta) if n not in conocidos})


def _menciona_numero(texto_plano, numero):
    if re.search(rf"(?<![\d:/]){numero}(?![\d:/])", texto_plano):
        return True
    return any(re.search(rf"\b{p}\b", texto_plano) for p in _NUMEROS_EN_LETRAS.get(numero, ()))


def _hechos_clave(herramienta, filas):
    """(textos, numeros) que toda respuesta correcta debe mencionar."""
    primeras = filas[:LIMITE_HECHOS]
    textos, numeros = [], []
    if herramienta in ("listar_incidencias", "listar_evidencias"):
        campo = "Tipo" if herramienta == "listar_incidencias" else "TipoArchivo"
        textos = [f[c] for f in primeras for c in (campo, "Zona") if f.get(c)]
        if len(filas) > LIMITE_HECHOS:
            numeros = [len(filas)]
    elif herramienta in ("contar_incidencias_por_tipo", "resumen_turno"):
        textos = [f["Tipo"] for f in filas if f.get("Tipo")]
        numeros = [f["Total"] for f in filas if isinstance(f.get("Total"), int)]
    elif herramienta == "contar_incidencias_por_zona":
        textos = [f["Zona"] for f in filas if f.get("Zona")]
        numeros = [f["Total"] for f in filas if isinstance(f.get("Total"), int)]
    elif herramienta == "listar_historial_turnos":
        numeros = [f["DuracionMinutos"] for f in primeras if isinstance(f.get("DuracionMinutos"), int)]
    return list(dict.fromkeys(textos)), list(dict.fromkeys(numeros))


def problemas(respuesta, filas, herramienta, fuente):
    """Lista de razones por las que `respuesta` no es confiable (vacia = valida)."""
    if not respuesta or not respuesta.strip():
        return ["respuesta vacia"]
    razones = []
    if len(respuesta) > LONGITUD_MAXIMA_RESPUESTA:
        razones.append(f"respuesta demasiado larga ({len(respuesta)} caracteres)")
    if _MARCADO.search(respuesta):
        razones.append("marcado o enlaces no permitidos")
    ajenas = numeros_inventados(respuesta, fuente)
    if ajenas:
        razones.append("cifras ajenas a los datos: " + ", ".join(ajenas))
    texto = plano(respuesta)
    if _NEGACION.search(texto):
        razones.append("negacion o contradiccion (siempre hay al menos un registro)")
    if _AFIRMACION_NO_VERIFICABLE.search(texto):
        razones.append("afirmacion no verificable sobre estado o gravedad")
    razones += [f"texto corrupto: letra suelta '{m.group(1)}'" for m in _LETRA_SUELTA.finditer(texto)][:1]
    textos, numeros = _hechos_clave(herramienta, filas)
    razones += [f"falta mencionar {t}" for t in textos if plano(t) not in texto]
    razones += [f"falta mencionar la cifra {n}" for n in numeros if not _menciona_numero(texto, n)]
    return razones


# ---------------- plantillas ----------------

def _fecha(valor):
    return f"{valor:%d/%m %H:%M}" if isinstance(valor, datetime) else str(valor)


def _listado(filas, sustantivo, texto_fila):
    n = len(filas)
    cantidad = f"al menos {n}" if n >= LIMITE_FILAS_HERRAMIENTA else str(n)
    cabecera = f"Hay {cantidad} {sustantivo if n == 1 else sustantivo + 's'}."
    detalle = "; ".join(texto_fila(f) for f in filas[:LIMITE_HECHOS])
    return f"{cabecera} {'Las más recientes' if n > LIMITE_HECHOS else 'Detalle'}: {detalle}."


def _categorias(filas, campo):
    return ", ".join(f"{f[campo]} {f['Total']}" for f in filas)


def plantilla(herramienta, filas):
    """Respuesta determinista, sin LLM, con los mismos datos."""
    if herramienta == "listar_incidencias":
        return _listado(filas, "incidencia", lambda f: f"{f['Tipo']} en {f['Zona']} el {_fecha(f['FechaHora'])}")
    if herramienta == "listar_evidencias":
        return _listado(filas, "evidencia",
                        lambda f: f"{f['TipoArchivo']} en {f['Zona']} el {_fecha(f['FechaCaptura'])}")
    if herramienta == "contar_incidencias_por_tipo":
        return f"Incidencias por tipo: {_categorias(filas, 'Tipo')}."
    if herramienta == "contar_incidencias_por_zona":
        return f"Incidencias por zona: {_categorias(filas, 'Zona')}."
    if herramienta == "resumen_turno":
        return f"Resumen del turno: {sum(f['Total'] for f in filas)} incidencias. {_categorias(filas, 'Tipo')}."
    if herramienta == "listar_historial_turnos":
        detalle = "; ".join(
            f"{f['Usuario']}, {f['DuracionMinutos']} min, cierre {_fecha(f['FechaCierre'])}" for f in filas[:LIMITE_HECHOS])
        return f"Turnos cerrados ({len(filas)}): {detalle}."
    raise ValueError(f"sin plantilla para {herramienta!r}")
