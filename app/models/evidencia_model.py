import pyodbc
from app.database.conexion_bd import query, query_one, execute


def crear(id_zona, ruta_archivo, tipo_archivo, hash_sha256, id_usuario=None, id_incidencia=None):
    return execute(
        "INSERT INTO cam.Evidencias (IdIncidencia, IdZona, IdUsuario, RutaArchivo, TipoArchivo, HashSHA256) "
        "OUTPUT INSERTED.IdEvidencia VALUES (?, ?, ?, ?, ?, ?)",
        (id_incidencia, id_zona, id_usuario, ruta_archivo, tipo_archivo, hash_sha256),
        return_id=True,
    )


def listar(limite=200, zona=None, desde=None, hasta=None, tipo_archivo=None):
    condiciones, params = [], []
    if zona is not None:
        condiciones.append("z.Nombre = ?")
        params.append(zona)
    if desde is not None:
        condiciones.append("e.FechaCaptura >= ?")
        params.append(desde)
    if hasta is not None:
        condiciones.append("e.FechaCaptura <= ?")
        params.append(hasta)
    if tipo_archivo is not None:
        condiciones.append("e.TipoArchivo = ?")
        params.append(tipo_archivo)
    where = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""
    return query(
        "SELECT TOP (?) e.IdEvidencia, z.Nombre AS Zona, e.TipoArchivo, e.RutaArchivo, e.HashSHA256, "
        "e.FechaCaptura, u.NombreCompleto AS Usuario, i.Tipo AS TipoIncidencia "
        "FROM cam.Evidencias e JOIN cam.Zonas z ON z.IdZona = e.IdZona "
        "LEFT JOIN cam.Usuarios u ON u.IdUsuario = e.IdUsuario "
        "LEFT JOIN cam.Incidencias i ON i.IdIncidencia = e.IdIncidencia"
        + where + " ORDER BY e.FechaCaptura DESC",
        (limite, *params),
    )


def obtener(id_evidencia):
    return query_one(
        "SELECT e.IdEvidencia, z.Nombre AS Zona, e.TipoArchivo, e.RutaArchivo, e.HashSHA256, e.FechaCaptura, "
        "i.Tipo AS TipoIncidencia "
        "FROM cam.Evidencias e JOIN cam.Zonas z ON z.IdZona = e.IdZona "
        "LEFT JOIN cam.Incidencias i ON i.IdIncidencia = e.IdIncidencia WHERE e.IdEvidencia = ?",
        (id_evidencia,),
    )


def eliminar(id_evidencia):
    """Returns (ok: bool, mensaje: str). A trigger blocks this while a panic alert is active."""
    try:
        execute("DELETE FROM cam.Evidencias WHERE IdEvidencia = ?", (id_evidencia,))
        return True, "Evidencia eliminada correctamente."
    except pyodbc.Error as exc:
        return False, str(exc)
