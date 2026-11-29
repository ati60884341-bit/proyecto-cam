from app.database.conexion_bd import query, execute


_BASE = "c.IdCamara, c.IdZona, z.Nombre AS Zona, c.Nombre, c.Marca, c.TipoConexion, c.UrlConexion, c.Estado"
_PERFIL = ", c.Modelo, c.Ip, c.Mac, c.Categoria, c.Firmware, c.Acceso, c.Capacidades, c.IdEquipoPadre, c.Canal"


def listar(incluir_inactivas=False):
    """Por defecto solo trae camaras Activas: una camara "quitada" (Estado =
    Inactiva) no debe reaparecer en el Centro de Monitoreo ni en la lista de
    la pestana Camaras, para que el administrador pueda agregar una nueva
    de una vez. incluir_inactivas=True es para auditoria/depuracion.

    Trae tambien las columnas del perfil (script 08: modelo, categoria, acceso, capacidades...). Si la BD aun no las tiene
    cae a la consulta de siempre."""
    filtro = "" if incluir_inactivas else "WHERE c.Estado = N'Activa'"
    resto = f"FROM cam.Camaras c JOIN cam.Zonas z ON z.IdZona = c.IdZona {filtro} ORDER BY c.IdZona"
    try:
        return query(f"SELECT {_BASE}{_PERFIL} {resto}")
    except Exception as error:
        if "invalid column name" not in str(error).lower():
            raise
        return query(f"SELECT {_BASE} {resto}")


def actualizar_estado(id_camara, estado):
    execute("UPDATE cam.Camaras SET Estado = ? WHERE IdCamara = ?", (estado, id_camara))


def crear(id_zona, nombre, marca, tipo_conexion, url_conexion):
    """Registra una camara nueva. Cualquier marca es compatible: RTSP sirve
    para Hikvision/Dahua/Tapo/cualquier IP generica, USB para webcams."""
    return execute(
        "INSERT INTO cam.Camaras (IdZona, Nombre, Marca, TipoConexion, UrlConexion) "
        "OUTPUT INSERTED.IdCamara VALUES (?, ?, ?, ?, ?)",
        (id_zona, nombre, marca, tipo_conexion, url_conexion),
        return_id=True,
    )


def crear_detectada(id_zona, nombre, marca, modelo, ip, mac, categoria, acceso, url_conexion, capacidades_json,
                    firmware=None, id_equipo_padre=None, canal=None):
    """Registra una camara que el radar descubrio. Sin credenciales `url_conexion` es None (no hay video que abrir)."""
    return execute(
        "INSERT INTO cam.Camaras (IdZona, Nombre, Marca, TipoConexion, UrlConexion, Modelo, Ip, Mac, Categoria, Firmware, "
        "Acceso, Capacidades, IdEquipoPadre, Canal) OUTPUT INSERTED.IdCamara VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id_zona, nombre, marca, "RTSP", url_conexion, modelo, ip, mac, categoria, firmware, acceso, capacidades_json,
         id_equipo_padre, canal),
        return_id=True,
    )


def actualizar_perfil(id_camara, url_conexion, modelo, firmware, categoria, capacidades_json, acceso):
    execute(
        "UPDATE cam.Camaras SET UrlConexion = ?, Modelo = ?, Firmware = ?, Categoria = ?, Capacidades = ?, Acceso = ? "
        "WHERE IdCamara = ?",
        (url_conexion, modelo, firmware, categoria, capacidades_json, acceso, id_camara),
    )
