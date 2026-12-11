from app.database.conexion_bd import query, execute


# IdDispositivo/Canal/Dispositivo*: a que DVR/NVR pertenece la camara (NULL si es independiente): el Centro de Monitoreo las
# agrupa por grabador
_BASE = ("c.IdCamara, c.IdZona, z.Nombre AS Zona, c.Nombre, c.Marca, c.TipoConexion, c.UrlConexion, c.Estado, c.TienePTZ, "
         "c.IdDispositivo, c.Canal, d.Nombre AS Dispositivo, d.Tipo AS DispositivoTipo, d.Marca AS DispositivoMarca, "
         "d.IP AS DispositivoIP")
_PERFIL = ", c.Modelo, c.Ip, c.Mac, c.Categoria, c.Firmware, c.Acceso, c.Capacidades, c.IdEquipoPadre"


def listar(incluir_inactivas=False):
    """Por defecto solo trae camaras Activas: una camara "quitada" (Estado =
    Inactiva) no debe reaparecer en el Centro de Monitoreo ni en la lista de
    la pestana Camaras, para que el administrador pueda agregar una nueva
    de una vez. incluir_inactivas=True es para auditoria/depuracion.

    Trae tambien las columnas del perfil (script 08: modelo, categoria, acceso, capacidades...). Si la BD aun no las tiene
    cae a la consulta de siempre."""
    filtro = "" if incluir_inactivas else "WHERE c.Estado = N'Activa'"
    resto = (f"FROM cam.Camaras c JOIN cam.Zonas z ON z.IdZona = c.IdZona "
             f"LEFT JOIN cam.DispositivosDVR d ON d.IdDispositivo = c.IdDispositivo {filtro} "
             "ORDER BY c.IdDispositivo, c.Canal, c.IdCamara")
    try:
        camaras = query(f"SELECT {_BASE}{_PERFIL} {resto}")
    except Exception as error:
        if "invalid column name" not in str(error).lower():
            raise
        camaras = query(f"SELECT {_BASE} {resto}")
    # "Clave" identifica a cada camara en el Centro de Monitoreo (un recuadro
    # por camara): es su nombre, salvo que datos viejos repitan un nombre
    usadas = set()
    for c in camaras:
        nombre = c.get("Nombre")
        clave = nombre if nombre not in usadas else f"{nombre} #{c.get('IdCamara')}"
        usadas.add(clave)
        c["Clave"] = clave
    return camaras


def actualizar_estado(id_camara, estado):
    execute("UPDATE cam.Camaras SET Estado = ? WHERE IdCamara = ?", (estado, id_camara))


def crear(id_zona, nombre, marca, tipo_conexion, url_conexion, id_dispositivo=None, canal=None, tiene_ptz=False):
    """Registra una camara nueva. Cualquier marca es compatible: RTSP sirve
    para Hikvision/Dahua/Tapo/cualquier IP generica, USB para webcams.
    id_dispositivo/canal solo se usan cuando la camara viene de un canal de
    la pestana "NVR / DVR" (alta masiva); para una camara independiente
    quedan en NULL. tiene_ptz es una capacidad POR CAMARA, no por marca:
    una misma marca vende tanto domos PTZ como camaras fijas."""
    return execute(
        "INSERT INTO cam.Camaras (IdZona, Nombre, Marca, TipoConexion, UrlConexion, IdDispositivo, Canal, TienePTZ) "
        "OUTPUT INSERTED.IdCamara VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (id_zona, nombre, marca, tipo_conexion, url_conexion, id_dispositivo, canal, tiene_ptz),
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


def guardar_ficha_radar(id_camara, ip, mac, modelo, firmware, categoria, acceso, capacidades_json):
    """Guarda lo que el radar supo de la camara (script 17). Si la BD aun no tiene esas columnas no pasa nada: la camara
    ya quedo registrada y se comporta como siempre."""
    try:
        execute(
            "UPDATE cam.Camaras SET Ip = ?, Mac = ?, Modelo = ?, Firmware = ?, Categoria = ?, Acceso = ?, Capacidades = ? "
            "WHERE IdCamara = ?",
            (ip, mac, modelo, firmware, categoria, acceso, capacidades_json, id_camara),
        )
        return True
    except Exception as error:
        if "invalid column name" in str(error).lower():
            return False
        raise


def actualizar_ip(id_camara, ip, url_conexion):
    """Guarda la IP nueva de una camara y su URL. Si la BD aun no tiene la columna Ip (script 17), actualiza solo la URL."""
    try:
        execute("UPDATE cam.Camaras SET Ip = ?, UrlConexion = ? WHERE IdCamara = ?", (ip, url_conexion, id_camara))
    except Exception as error:
        if "invalid column name" not in str(error).lower():
            raise
        execute("UPDATE cam.Camaras SET UrlConexion = ? WHERE IdCamara = ?", (url_conexion, id_camara))
