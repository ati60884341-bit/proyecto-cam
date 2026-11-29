from app.database.conexion_bd import query, query_one, execute

# Nunca se atienden por voz (spec 5.2): el modelo lo impone aunque el llamador no lo pida
TIPOS_NO_ATENDIBLES_POR_VOZ = ("Panico", "Amenaza")
MAXIMO_ATENDER_A_LA_VEZ = 50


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


def _filtros(zona, desde, hasta, tipo=None, atendida=None, excluir_tipos=()):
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
    if atendida is False:
        condiciones.append("i.Atendida = 0")
    if excluir_tipos:
        condiciones.append("i.Tipo NOT IN (" + ", ".join("?" for _ in excluir_tipos) + ")")
        params.extend(excluir_tipos)
    where = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""
    return where, params


def listar(limite=200, zona=None, desde=None, hasta=None, tipo=None, atendida=None, excluir_tipos=()):
    where, params = _filtros(zona, desde, hasta, tipo, atendida, tuple(excluir_tipos))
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


def atender_varias(ids, excluir_tipos=()):
    """Atiende las incidencias de `ids` que SIGAN sin atender y devuelve los ids realmente actualizados. Panico y
    Amenaza quedan excluidos siempre (`excluir_tipos` solo puede agregar tipos): es el ultimo seguro de la
    regla 'eso se atiende a mano'."""
    ids = [int(i) for i in ids]
    if not ids:
        return []
    if len(ids) > MAXIMO_ATENDER_A_LA_VEZ:
        raise ValueError(f"se pueden atender hasta {MAXIMO_ATENDER_A_LA_VEZ} incidencias a la vez")
    tipos = tuple(dict.fromkeys(TIPOS_NO_ATENDIBLES_POR_VOZ + tuple(excluir_tipos)))
    filas = query(
        "SET NOCOUNT ON; "
        "DECLARE @out TABLE(id INT); "
        "UPDATE cam.Incidencias SET Atendida = 1, FechaAtencion = SYSDATETIME() "
        "OUTPUT INSERTED.IdIncidencia INTO @out "
        "WHERE IdIncidencia IN (" + ", ".join("?" for _ in ids) + ") AND Atendida = 0 "
        "AND Tipo NOT IN (" + ", ".join("?" for _ in tipos) + "); "
        "SELECT id FROM @out;",
        (*ids, *tipos),
    )
    return [fila["id"] for fila in filas]


def conteo_por_tipo(zona=None, desde=None, hasta=None, tipo=None):
    where, params = _filtros(zona, desde, hasta, tipo, excluir_tipos=("Simulacro",))
    return query(
        "SELECT i.Tipo, COUNT(*) AS Total FROM cam.Incidencias i "
        "JOIN cam.Zonas z ON z.IdZona = i.IdZona"
        + where + " GROUP BY i.Tipo ORDER BY Total DESC",
        tuple(params),
    )


def conteo_por_zona(desde=None, hasta=None, tipo=None):
    where, params = _filtros(None, desde, hasta, tipo, excluir_tipos=("Simulacro",))
    return query(
        "SELECT z.Nombre AS Zona, COUNT(*) AS Total FROM cam.Incidencias i "
        "JOIN cam.Zonas z ON z.IdZona = i.IdZona"
        + where + " GROUP BY z.Nombre ORDER BY Total DESC",
        tuple(params),
    )


def contar_hoy(incluir_simulacros=False):
    filtro_tipo = "" if incluir_simulacros else " AND Tipo <> 'Simulacro'"
    fila = query_one(
        "SELECT COUNT(*) AS Total FROM cam.Incidencias "
        "WHERE CAST(FechaHora AS DATE) = CAST(SYSDATETIME() AS DATE)" + filtro_tipo
    )
    return fila["Total"] if fila else 0
