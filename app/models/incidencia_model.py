from app.database.conexion_bd import query, execute


def crear(id_zona, tipo, descripcion, id_camara=None, id_turno=None, severidad="Normal"):
    # Incidencias tiene triggers AFTER INSERT: SQL Server no permite
    # "OUTPUT INSERTED.col" simple en una tabla con un trigger para la misma
    # operacion, hay que mandarlo a una tabla variable y leerlo de ahi
    return execute(
        "SET NOCOUNT ON; "
        "DECLARE @out TABLE(id INT); "
        "INSERT INTO cam.Incidencias (IdZona, IdCamara, IdTurno, Tipo, Severidad, Descripcion) "
        "OUTPUT INSERTED.IdIncidencia INTO @out "
        "VALUES (?, ?, ?, ?, ?, ?); "
        "SELECT id FROM @out;",
        (id_zona, id_camara, id_turno, tipo, severidad, descripcion),
        return_id=True,
    )


def _filtros(zona, desde, hasta, tipo=None):
    condiciones, params = [], []
    if zona is not None:
        condiciones.append("z.Nombre = ?")
        params.append(zona)
    if tipo is not None:
        condiciones.append("i.Tipo = ?")
        params.append(tipo)
    if desde is not None:
        condiciones.append("i.FechaHora >= ?")
        params.append(desde)
    if hasta is not None:
        condiciones.append("i.FechaHora <= ?")
        params.append(hasta)
    where = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""
    return where, params


def listar(limite=200, zona=None, desde=None, hasta=None, tipo=None):
    where, params = _filtros(zona, desde, hasta, tipo)
    return query(
        "SELECT TOP (?) i.IdIncidencia, z.Nombre AS Zona, i.Tipo, i.Severidad, i.Descripcion, "
        "i.FechaHora, i.Atendida "
        "FROM cam.Incidencias i JOIN cam.Zonas z ON z.IdZona = i.IdZona"
        + where + " ORDER BY i.FechaHora DESC",
        (limite, *params),
    )


def atender(id_incidencia):
    execute(
        "UPDATE cam.Incidencias SET Atendida = 1, FechaAtencion = SYSDATETIME() WHERE IdIncidencia = ?",
        (id_incidencia,),
    )


def conteo_por_tipo(zona=None, desde=None, hasta=None, tipo=None):
    where, params = _filtros(zona, desde, hasta, tipo)
    return query(
        "SELECT i.Tipo, COUNT(*) AS Total FROM cam.Incidencias i "
        "JOIN cam.Zonas z ON z.IdZona = i.IdZona"
        + where + " GROUP BY i.Tipo ORDER BY Total DESC",
        tuple(params),
    )


def conteo_por_zona(desde=None, hasta=None, tipo=None):
    where, params = _filtros(None, desde, hasta, tipo)
    return query(
        "SELECT z.Nombre AS Zona, COUNT(*) AS Total FROM cam.Incidencias i "
        "JOIN cam.Zonas z ON z.IdZona = i.IdZona"
        + where + " GROUP BY z.Nombre ORDER BY Total DESC",
        tuple(params),
    )
