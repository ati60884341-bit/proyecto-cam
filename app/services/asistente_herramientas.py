import json
import re
import unicodedata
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
    """Un modelo chico manda "" / 0 para decir "sin filtro": eso es ausente,
    no un error. Un numero como texto ("60") se acepta."""
    valor = argumentos.get(clave)
    if isinstance(valor, str) and valor.strip().isdigit():
        valor = int(valor.strip())
    if valor is None or valor == "" or (isinstance(valor, int) and not isinstance(valor, bool) and valor == 0):
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise ValueError(f"{clave} debe ser un entero positivo, llego {valor!r}")
    return valor


def _texto_opcional(argumentos, clave):
    valor = argumentos.get(clave)
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ValueError(f"{clave} debe ser texto, llego {valor!r}")
    return valor.strip() or None


def ejecutar_herramienta(nombre, argumentos, ahora):
    """Lista blanca de lectura: cualquier otro nombre (atender, eliminar...)
    nunca se ejecuta, venga de donde venga."""
    argumentos = argumentos or {}
    minutos = _entero_positivo(argumentos, "minutos_atras")
    desde = ahora - timedelta(minutes=minutos) if minutos else None
    zona = _texto_opcional(argumentos, "zona")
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


_INTERROGATIVAS = re.compile(r"\b(cuantos|cuantas|cuando|cual|cuales|donde|quien|quienes)\b")
_PEDIDOS_DE_DATOS = re.compile(
    r"\b(hubo|resumen|dime|dame|cuentame|lista|listar|listame)\b"
    r"|\bmuestra(me)? (las|los) (fotos|evidencias|incidencias|alertas)\b"
)
_VERBO_DE_CAPTURA = re.compile(r"\b(captur\w*|tom\w*|sac\w*)")


def _sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def es_pregunta(texto):
    """Compuerta delante de interpretar_comando: una pregunta sobre datos
    ("¿cuantas evidencias hay en el patio?") nunca debe caer en el regex de
    comandos, que veria 'evidencia' y capturaria una foto (escritura).
    Funciona igual con o sin tildes (texto escrito o transcripcion de voz)."""
    t = texto.lower().strip()
    if "¿" in t or "?" in t or re.search(r"\bqué\b", t):
        return True
    plano = _sin_tildes(t)
    if _INTERROGATIVAS.search(plano) or _PEDIDOS_DE_DATOS.search(plano):
        return True
    primera = re.match(r"\w+", plano)
    return bool(primera) and primera.group(0) == "que"


def tiene_verbo_de_captura(texto):
    """'capturar' es la unica accion de voz que escribe (archivo + fila):
    solo se ejecuta si el usuario pidio capturar/tomar/sacar explicitamente."""
    return bool(_VERBO_DE_CAPTURA.search(_sin_tildes(texto.lower())))
