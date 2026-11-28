"""Respuestas sensibles del asistente (spec 6.2).

El pánico silencioso existe para no delatar al operador: una respuesta que menciona incidencias de
Pánico o Amenaza se muestra SOLO en pantalla y la voz dice algo neutro. Cuenta como sensible:
- un listado cuyas filas incluyen una incidencia de Panico o Amenaza;
- evidencias cuyo NOMBRE de archivo empieza por `panico_` o `amenaza_` (como las nombra el controlador);
- un conteo POR TIPO (y el resumen de cierre de turno) donde Panico o Amenaza tienen total mayor que 0.
NO cuenta un conteo por zona: 'Patio 5' no nombra ningun tipo."""
import os

MENSAJE_SENSIBLE_VOZ = "La información está en pantalla."

_TIPOS_SENSIBLES = frozenset({"panico", "amenaza"})
_PREFIJOS_EVIDENCIA = ("panico_", "amenaza_")
_CONTEOS_POR_TIPO = frozenset({"contar_incidencias_por_tipo", "resumen_turno"})
_HERRAMIENTAS_DE_INCIDENCIAS = frozenset(
    {"listar_incidencias", "contar_incidencias_por_tipo", "contar_incidencias_por_zona"})


def _tipo(fila):
    return str(fila.get("Tipo") or "").strip().lower()


def _nombre_de_archivo(ruta):
    return os.path.basename(str(ruta or "").replace("\\", "/")).lower()


def _total(fila):
    total = fila.get("Total")
    return total if isinstance(total, (int, float)) else 0


def es_sensible(herramienta, filas, argumentos=None):
    """`argumentos` son los de la consulta. Una consulta FILTRADA por Panico/Amenaza es sensible aunque las
    filas no nombren el tipo ('cuantos panicos hubo por zona' -> Ingreso 2) y aunque no haya filas: si 'sin
    registros' se hablara y 'hay registros' no, quien escucha sabria si hubo un panico."""
    if herramienta in _HERRAMIENTAS_DE_INCIDENCIAS and argumentos:
        if str(argumentos.get("tipo") or "").strip().lower() in _TIPOS_SENSIBLES:
            return True
    if herramienta == "listar_incidencias":
        return any(_tipo(f) in _TIPOS_SENSIBLES for f in filas)
    if herramienta == "listar_evidencias":
        return any(_nombre_de_archivo(f.get("RutaArchivo")).startswith(_PREFIJOS_EVIDENCIA) for f in filas)
    if herramienta in _CONTEOS_POR_TIPO:
        return any(_tipo(f) in _TIPOS_SENSIBLES and _total(f) > 0 for f in filas)
    return False
