"""Aplica al iniciar sesion los scripts db/12 a db/17 que le falten a la base:
quien actualiza el programa conserva su base vieja y, sin ellos, no abre.
Los scripts son los mismos que se corren a mano (viajan dentro del .exe)."""

import logging
import pathlib
import re

from app.database.conexion_bd import get_connection, query

CARPETA = pathlib.Path(__file__).resolve().parents[2] / "db"

SCRIPTS = (
    "12_tipo_grabador.sql", "13_tipo_simulacro.sql", "14_alter_amenaza.sql",
    "15_auditoria_comandos.sql", "16_alias_zonas.sql", "17_camaras_perfil.sql",
)
# sin estos se cae el monitoreo o se pierden incidencias; los demas solo apagan una funcion
_NECESARIOS = ("12", "13", "14")

# 1 = ya aplicado. 13 y 14 se marcan como faltantes solo si la definicion SE VE y es la vieja: un usuario
# sin permiso VIEW DEFINITION (cam_app, ver db/05) recibe NULL y no debe quedar bloqueado por eso
_ESTADO = """
SELECT
    CASE WHEN COL_LENGTH(N'cam.DispositivosDVR', N'Tipo') IS NULL THEN 0 ELSE 1 END AS s12,
    CASE WHEN EXISTS (SELECT 1 FROM sys.check_constraints
                      WHERE parent_object_id = OBJECT_ID(N'cam.Incidencias')
                        AND definition LIKE N'%Panico%' AND definition NOT LIKE N'%Simulacro%') THEN 0 ELSE 1 END AS s13,
    CASE WHEN OBJECT_DEFINITION(OBJECT_ID(N'cam.trg_RegistroNuevaIncidencia')) NOT LIKE N'%Amenaza%'
         THEN 0 ELSE 1 END AS s14,
    CASE WHEN COL_LENGTH(N'cam.ComandosVoz', N'Origen') IS NULL
           OR COL_LENGTH(N'cam.ComandosVoz', N'ConfirmadaPor') IS NULL THEN 0 ELSE 1 END AS s15,
    CASE WHEN OBJECT_ID(N'cam.ZonaAlias', N'U') IS NULL THEN 0 ELSE 1 END AS s16,
    CASE WHEN COL_LENGTH(N'cam.Camaras', N'IdEquipoPadre') IS NULL
           OR COL_LENGTH(N'cam.Camaras', N'Canal') IS NULL
           OR COL_LENGTH(N'cam.Camaras', N'Marca') < 120 THEN 0 ELSE 1 END AS s17
"""


def _pendientes():
    estado = query(_ESTADO)[0]
    return [nombre for nombre in SCRIPTS if not estado[f"s{nombre[:2]}"]]


def _lotes(texto):
    """Parte un script por sus lineas GO y quita el USE: la conexion ya apunta a la base configurada."""
    texto = re.sub(r"(?im)^\s*USE\s+\w+\s*;?\s*$", "", texto)
    return [lote for lote in re.split(r"(?im)^\s*GO\s*$", texto) if lote.strip()]


def _ejecutar(nombre, lotes):
    with get_connection() as conexion:
        cursor = conexion.cursor()
        for lote in lotes:
            cursor.execute(lote)
            while cursor.nextset():     # el error de una sentencia posterior solo aparece al avanzar
                pass


def aplicar_pendientes():
    """Lanza RuntimeError (con lo que hay que ejecutar a mano) si queda sin aplicar algo necesario."""
    faltan = _pendientes()
    if not faltan:
        return
    errores = []
    for nombre in faltan:
        try:
            _ejecutar(nombre, _lotes((CARPETA / nombre).read_text(encoding="utf-8-sig")))
            logging.info("Base de datos actualizada con db/%s", nombre)
        except Exception as error:
            logging.exception("No se pudo aplicar db/%s", nombre)
            errores.append(str(error))
    faltan = _pendientes()
    if any(nombre[:2] in _NECESARIOS for nombre in faltan):
        raise RuntimeError(
            "La base de datos necesita actualizarse y este usuario no pudo hacerlo.\n"
            "Pida al administrador de la base que ejecute, en orden, estos scripts de la carpeta db del programa:\n"
            + ", ".join(SCRIPTS) + (f"\n\nDetalle: {errores[0]}" if errores else "")
        )
