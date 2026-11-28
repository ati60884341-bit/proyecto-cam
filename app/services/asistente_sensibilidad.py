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


def _tipo(fila):
    return str(fila.get("Tipo") or "").strip().lower()


def _nombre_de_archivo(ruta):
    return os.path.basename(str(ruta or "").replace("\\", "/")).lower()


def _total(fila):
    total = fila.get("Total")
    return total if isinstance(total, (int, float)) else 0


def es_sensible(herramienta, filas):
    if herramienta == "listar_incidencias":
        return any(_tipo(f) in _TIPOS_SENSIBLES for f in filas)
    if herramienta == "listar_evidencias":
        return any(_nombre_de_archivo(f.get("RutaArchivo")).startswith(_PREFIJOS_EVIDENCIA) for f in filas)
    if herramienta in _CONTEOS_POR_TIPO:
        return any(_tipo(f) in _TIPOS_SENSIBLES and _total(f) > 0 for f in filas)
    return False
