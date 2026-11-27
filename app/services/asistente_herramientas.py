import json
import re
from datetime import timedelta

from app.models import evidencia_model, incidencia_model, turno_model

LIMITE_FILAS_HERRAMIENTA = 20

_PARAM_ZONA = {"type": "string", "description": "Nombre de la zona, p. ej. Ingreso, Patio, Estacionamiento, Pasillo"}
_PARAM_MINUTOS = {"type": "integer", "description": "Ventana de tiempo en minutos hacia atras desde ahora"}
_PARAM_LIMITE = {"type": "integer", "description": "Maximo de filas a devolver"}


def _herramienta(nombre, descripcion, propiedades):
    return {"type": "function", "function": {
        "name": nombre, "description": descripcion,
        "parameters": {"type": "object", "properties": propiedades},
    }}


HERRAMIENTAS = [
    _herramienta("listar_incidencias", "Lista incidencias (sabotaje, panico, amenaza...) registradas, "
                 "opcionalmente de una zona y de los ultimos N minutos.",
                 {"zona": _PARAM_ZONA, "minutos_atras": _PARAM_MINUTOS, "limite": _PARAM_LIMITE}),
    _herramienta("listar_evidencias", "Lista evidencias (fotos/videos firmados) capturadas, "
                 "opcionalmente de una zona y de los ultimos N minutos.",
                 {"zona": _PARAM_ZONA, "minutos_atras": _PARAM_MINUTOS, "limite": _PARAM_LIMITE}),
    _herramienta("contar_incidencias_por_tipo", "Cuenta incidencias agrupadas por tipo, "
                 "opcionalmente de una zona y de los ultimos N minutos.",
                 {"zona": _PARAM_ZONA, "minutos_atras": _PARAM_MINUTOS}),
    _herramienta("contar_incidencias_por_zona", "Cuenta incidencias agrupadas por zona, "
                 "opcionalmente de los ultimos N minutos.",
                 {"minutos_atras": _PARAM_MINUTOS}),
    _herramienta("listar_historial_turnos", "Lista turnos cerrados (quien, duracion, cierre), "
                 "opcionalmente de los ultimos N minutos.",
                 {"minutos_atras": _PARAM_MINUTOS}),
]


def _entero_positivo(argumentos, clave):
    valor = argumentos.get(clave)
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise ValueError(f"{clave} debe ser un entero positivo, llego {valor!r}")
    return valor


def ejecutar_herramienta(nombre, argumentos, ahora):
    """Lista blanca de lectura: cualquier otro nombre (atender, eliminar...)
    nunca se ejecuta, venga de donde venga."""
    argumentos = argumentos or {}
    minutos = _entero_positivo(argumentos, "minutos_atras")
    desde = ahora - timedelta(minutes=minutos) if minutos else None
    zona = argumentos.get("zona")
    limite = _entero_positivo(argumentos, "limite") or LIMITE_FILAS_HERRAMIENTA
    limite = min(limite, LIMITE_FILAS_HERRAMIENTA)

    if nombre == "listar_incidencias":
        filas = incidencia_model.listar(limite=limite, zona=zona, desde=desde, hasta=None)
    elif nombre == "listar_evidencias":
        filas = evidencia_model.listar(limite=limite, zona=zona, desde=desde, hasta=None)
    elif nombre == "contar_incidencias_por_tipo":
        filas = incidencia_model.conteo_por_tipo(zona=zona, desde=desde, hasta=None)
    elif nombre == "contar_incidencias_por_zona":
        filas = incidencia_model.conteo_por_zona(desde=desde, hasta=None)
    elif nombre == "listar_historial_turnos":
        filas = turno_model.listar_historial(desde=desde, hasta=None)
    else:
        raise ValueError(f"herramienta no permitida: {nombre!r}")
    return filas[:LIMITE_FILAS_HERRAMIENTA]


def filas_a_json(filas):
    return json.dumps(filas, default=str, ensure_ascii=False)


_INTERROGATIVAS_CON_TILDE = re.compile(r"\b(qué|cuántos|cuántas|cuándo|cuál|cuáles|dónde|quién|quiénes)\b")
_INTERROGATIVAS_SIN_TILDE = {"que", "cuantos", "cuantas", "cuando", "cual", "cuales", "donde", "quien", "quienes"}
_PEDIDOS_DE_DATOS = re.compile(
    r"\b(hubo|resumen|dime|dame|cuéntame|cuentame|lista|lístame|listame)\b"
    r"|\bmuéstrame (las|los) (fotos|evidencias|incidencias|alertas)\b"
)


def es_pregunta(texto):
    """Compuerta delante de interpretar_comando: una pregunta sobre datos
    ("¿cuantas evidencias hay en el patio?") nunca debe caer en el regex de
    comandos, que veria 'evidencia' y capturaria una foto (escritura)."""
    t = texto.lower().strip()
    if "¿" in t or "?" in t:
        return True
    if _INTERROGATIVAS_CON_TILDE.search(t) or _PEDIDOS_DE_DATOS.search(t):
        return True
    primera = re.match(r"\w+", t)
    return bool(primera) and primera.group(0) in _INTERROGATIVAS_SIN_TILDE
