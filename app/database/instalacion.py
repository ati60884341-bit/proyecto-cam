"""Deja lista la base de datos en una computadora nueva (diseño: docs/superpowers/specs/2026-12-15-crear-base-design.md).

Nunca borra nada: crea la base solo si no existe y la llena solo si no tiene ninguna tabla, todo en una
transaccion (si algo falla queda vacia y el siguiente intento la completa)."""

import os
import re

import pyodbc

from app import config
from app.database import migraciones
from app.database.conexion_bd import query

SERVIDORES = ("localhost", r"localhost\SQLEXPRESS")

# los mismos scripts que se corren a mano. No van 03/08/09 (datos de demostracion) ni 05 (acceso por red)
SCRIPTS = (
    "01_schema.sql", "02_triggers.sql", "06_dispositivos_dvr.sql", "07_capacidades_camara.sql",
    "10_perfiles_sitio.sql", "11_bitacora_instalacion.sql",
) + migraciones.SCRIPTS

_DATOS_INICIALES = """
INSERT INTO cam.Zonas (Nombre, Descripcion) VALUES
    (N'Ingreso', N'Entrada principal del local'), (N'Patio', N'Patio interior'),
    (N'Pasillo', N'Pasillo de circulacion'), (N'Recepcion', N'Area de recepcion / mostrador'),
    (N'Almacen', N'Deposito / bodega'), (N'Oficina principal', N'Oficina administrativa'),
    (N'Entrada trasera', N'Puerta de servicio'), (N'Cochera', N'Garaje / cochera');
INSERT INTO cam.Camaras (IdZona, Nombre, Marca, TipoConexion, UrlConexion, Estado)
    SELECT IdZona, N'Cam-Ingreso-01', N'WebcamUSB', N'USB', N'0', N'Activa' FROM cam.Zonas WHERE Nombre = N'Ingreso';
"""


class SinServidor(Exception):
    """Ningun SQL Server respondio."""


def _elegir_servidor():
    """(servidor, ya_tiene_la_base). Primero el que ya tiene la base: en un equipo con dos instancias
    no se crea una base nueva vacia al lado de la que se usa."""
    indicado = os.environ.get("CAM_DB_SERVER")
    disponible, ultimo_error = None, None
    for servidor in (indicado,) if indicado else SERVIDORES:
        try:
            conexion = pyodbc.connect(config.cadena_de_conexion(servidor, "master"), autocommit=True, timeout=5)
        except pyodbc.Error as error:
            ultimo_error = error
            continue
        try:
            if conexion.cursor().execute("SELECT DB_ID(?)", config.DB_NAME).fetchval() is not None:
                return servidor, True
            disponible = disponible or servidor
        finally:
            conexion.close()
    if disponible is None:
        raise SinServidor(str(ultimo_error or ""))
    return disponible, False


def _lotes(nombre):
    lotes = migraciones._lotes((migraciones.CARPETA / nombre).read_text(encoding="utf-8-sig"))
    # el primer bloque de 01_schema.sql BORRA la base y la vuelve a crear: eso es solo para correrlo a mano
    return [lote for lote in lotes if not re.search(r"(?i)\b(DROP|CREATE)\s+DATABASE\b", lote)]


def _llenar_si_esta_vacia():
    conexion = pyodbc.connect(config.CONNECTION_STRING, autocommit=False)
    try:
        cursor = conexion.cursor()
        if cursor.execute("SELECT COUNT(*) FROM sys.tables").fetchval():
            return
        lotes = [lote for nombre in SCRIPTS for lote in _lotes(nombre)]
        for lote in lotes + [_DATOS_INICIALES]:
            cursor.execute(lote)
            while cursor.nextset():
                pass
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def preparar():
    """Apunta la conexion al SQL Server de este equipo y crea la base si hace falta. Con usuario de red
    (CAM_DB_USER) el servidor es de otro: no se toca nada."""
    if config.DB_USER:
        return
    servidor, existe = _elegir_servidor()
    config.DB_SERVER = servidor
    config.CONNECTION_STRING = config.cadena_de_conexion(servidor, config.DB_NAME)
    if not existe:
        maestra = pyodbc.connect(config.cadena_de_conexion(servidor, "master"), autocommit=True)
        try:
            maestra.cursor().execute(f"CREATE DATABASE [{config.DB_NAME.replace(']', ']]')}]")
        finally:
            maestra.close()
    _llenar_si_esta_vacia()


def hay_usuarios():
    return query("SELECT COUNT(*) AS Total FROM cam.Usuarios")[0]["Total"] > 0
