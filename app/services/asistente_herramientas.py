import json
import re
import unicodedata
from datetime import timedelta

from app.models import evidencia_model, incidencia_model, turno_model

LIMITE_FILAS_HERRAMIENTA = 20

# Lista blanca: solo funciones de LECTURA. Nunca atender/eliminar/cerrar.
NOMBRES_HERRAMIENTAS = frozenset({
    "listar_incidencias", "listar_evidencias", "contar_incidencias_por_tipo",
    "contar_incidencias_por_zona", "listar_historial_turnos",
})

# Los del CHECK de cam.Incidencias.Tipo (db/01_schema.sql).
TIPOS_INCIDENCIA = frozenset({"Sabotaje", "Panico", "Fatiga", "Manual", "ComandoVoz", "Amenaza"})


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


def _tipo_opcional(argumentos):
    """Normaliza el tipo contra los del CHECK de la BD (sin tildes ni
    mayusculas); cualquier otro valor es un error, nunca llega al SQL."""
    texto = _texto_opcional(argumentos, "tipo")
    if texto is None:
        return None
    for tipo in TIPOS_INCIDENCIA:
        if sin_tildes(tipo.lower()) == sin_tildes(texto.lower()):
            return tipo
    raise ValueError(f"tipo de incidencia desconocido: {texto!r}")


def ejecutar_herramienta(nombre, argumentos, ahora):
    """Lista blanca de lectura: cualquier otro nombre (atender, eliminar...)
    nunca se ejecuta, venga de donde venga."""
    argumentos = argumentos or {}
    minutos = _entero_positivo(argumentos, "minutos_atras")
    desde = ahora - timedelta(minutes=minutos) if minutos else None
    zona = _texto_opcional(argumentos, "zona")
    tipo = _tipo_opcional(argumentos)
    limite = _entero_positivo(argumentos, "limite") or LIMITE_FILAS_HERRAMIENTA
    limite = min(limite, LIMITE_FILAS_HERRAMIENTA)

    if nombre == "listar_incidencias":
        filas = incidencia_model.listar(limite=limite, zona=zona, tipo=tipo, desde=desde, hasta=None)
    elif nombre == "listar_evidencias":
        filas = evidencia_model.listar(limite=limite, zona=zona, desde=desde, hasta=None)
    elif nombre == "contar_incidencias_por_tipo":
        filas = incidencia_model.conteo_por_tipo(zona=zona, tipo=tipo, desde=desde, hasta=None)
    elif nombre == "contar_incidencias_por_zona":
        filas = incidencia_model.conteo_por_zona(tipo=tipo, desde=desde, hasta=None)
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
# El verbo debe llevar pegado el objeto a capturar: "toma nota de las evidencias" no es una
# orden de captura (medido: ejecuto una captura real). Es la unica accion que escribe.
_VERBO_DE_CAPTURA = re.compile(
    r"\b(captur\w*|(?:tom|sac)\w*\s+(?:(?:una|la|el|un|otra|unas|las|los)\s+)?"
    r"(?:foto|fotos|fotografia|fotografias|captura|capturas|imagen|imagenes|evidencia|evidencias)\b)")


def sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def es_pregunta(texto):
    """Compuerta delante de interpretar_comando: una pregunta sobre datos
    ("¿cuantas evidencias hay en el patio?") nunca debe caer en el regex de
    comandos, que veria 'evidencia' y capturaria una foto (escritura).
    Funciona igual con o sin tildes (texto escrito o transcripcion de voz)."""
    t = texto.lower().strip()
    if "¿" in t or "?" in t or re.search(r"\bqué\b", t):
        return True
    plano = sin_tildes(t)
    if _INTERROGATIVAS.search(plano) or _PEDIDOS_DE_DATOS.search(plano):
        return True
    primera = re.match(r"\w+", plano)
    return bool(primera) and primera.group(0) == "que"


def tiene_verbo_de_captura(texto):
    """'capturar' es la unica accion de voz que escribe (archivo + fila):
    solo se ejecuta si el usuario pidio capturar/tomar/sacar explicitamente."""
    return bool(_VERBO_DE_CAPTURA.search(sin_tildes(texto.lower())))


def debe_derivarse_al_asistente(texto, accion):
    """Decide si una frase va al asistente de datos (True) o se ejecuta como
    comando (False). `accion` es lo que devolvio interpretar_comando. Una pregunta
    (o una frase que ningun comando reconoce) va al asistente; las preguntas se
    desvian ANTES del regex de comandos para que "cuantas evidencias hay" nunca
    dispare una captura. 'capturar' es la unica accion que escribe: sin una orden
    explicita de capturar ("hay evidencias en el patio") se trata como consulta."""
    sin_orden_de_captura = accion == "capturar" and not tiene_verbo_de_captura(texto)
    return es_pregunta(texto) or accion == "desconocido" or sin_orden_de_captura
