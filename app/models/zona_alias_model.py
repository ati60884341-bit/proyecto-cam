from app.database.conexion_bd import query, execute


def listar():
    return query(
        "SELECT a.IdAlias, a.IdZona, z.Nombre AS Zona, a.Alias "
        "FROM cam.ZonaAlias a JOIN cam.Zonas z ON z.IdZona = a.IdZona "
        "ORDER BY z.IdZona, a.Alias"
    )


def agregar(id_zona, alias):
    return execute(
        "INSERT INTO cam.ZonaAlias (IdZona, Alias) OUTPUT INSERTED.IdAlias VALUES (?, ?)",
        (id_zona, alias),
        return_id=True,
    )


def quitar(id_alias):
    execute("DELETE FROM cam.ZonaAlias WHERE IdAlias = ?", (id_alias,))
