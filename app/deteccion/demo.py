"""Modo demostracion del radar: equipos de prueba (camaras, NVR y DVR de varias marcas) para ver y probar el radar SIN equipos reales.

Todo es simulado: no toca la red, no usa credenciales reales y no escribe en la base de datos. Para dar credenciales a un equipo de la
demostracion se usa el usuario y la clave de abajo (solo valen aqui)."""
import time
from typing import Optional

from app.deteccion.modelos import Capacidades, Dispositivo
from app.deteccion.perfil_onvif import ErrorAutenticacion, ErrorSinOnvif, PerfilOnvif, url_con_credenciales
from app.deteccion.red import hosts_del_rango
from app.services import registro_camaras_service as registro

USUARIO_DEMO = "admin"
CLAVE_DEMO = "demo1234"
PAUSA_POR_PASO = 0.12          # segundos por paso: el barrido tarda ~2 s para que se vea la animacion
PASOS = 20
MOTIVO_DEMO = "equipo de demostración (simulado)"

_HIK = "rtsp://{ip}:554/Streaming/channels/101"
_DAHUA = "rtsp://{ip}:554/cam/realmonitor?channel=1&subtype=0"
_TAPO = "rtsp://{ip}:554/stream1"
_AXIS = "rtsp://{ip}:554/axis-media/media.amp"
_GENERICA = "rtsp://{ip}:554/stream1"

# marca, modelo, categoria, acceso (lo que se ve al escanear), prefijo MAC real del fabricante (None = sin prefijo conocido),
# marca tal como la dice el equipo con credenciales, ptz, canales, plantilla RTSP, puertos abiertos, modelo visible sin clave
ESPECIFICACIONES = [
    dict(marca="Hikvision", modelo="DS-2CD2043G0-I", categoria="fija", acceso="sin_credenciales", mac="0C:75:D2", dice="HIKVISION",
         ptz=False, canales=1, rtsp=_HIK, puertos=[80, 554, 8000], visible=False),
    dict(marca="Hikvision", modelo="DS-2DE4425IW-DE", categoria="ptz", acceso="sin_credenciales", mac="0C:75:D2", dice="HIKVISION",
         ptz=True, canales=1, rtsp=_HIK, puertos=[80, 554, 8000], visible=True),
    dict(marca="Dahua", modelo="IPC-HFW1230S", categoria="fija", acceso="sin_credenciales", mac="74:C9:29", dice="Dahua",
         ptz=False, canales=1, rtsp=_DAHUA, puertos=[554, 37777], visible=False),
    dict(marca="Dahua", modelo="SD49225T-HN", categoria="ptz", acceso="sin_credenciales", mac="74:C9:29", dice="Dahua",
         ptz=True, canales=1, rtsp=_DAHUA, puertos=[554, 37777], visible=False),
    dict(marca="Tapo", modelo="C210", categoria="camara", acceso="sin_credenciales", mac="34:F7:16", dice="TP-Link",
         ptz=True, canales=1, rtsp=_TAPO, puertos=[554, 2020], visible=False),
    dict(marca="Imou", modelo="Ranger 2", categoria="camara", acceso="sin_credenciales", mac=None, dice="Imou",
         ptz=True, canales=1, rtsp=_DAHUA, puertos=[554, 80], visible=False),
    dict(marca="EZVIZ", modelo="C3N", categoria="desconocida", acceso="sin_onvif", mac="64:F2:FB", dice="EZVIZ",
         ptz=False, canales=1, rtsp=_GENERICA, puertos=[554], visible=False),
    dict(marca="Reolink", modelo="RLC-810A", categoria="fija", acceso="sin_credenciales", mac="EC:71:DB", dice="Reolink",
         ptz=False, canales=1, rtsp=_GENERICA, puertos=[554, 80], visible=False),
    dict(marca="Axis", modelo="M3045-V", categoria="fija", acceso="completo", mac="B8:A4:4F", dice="AXIS",
         ptz=False, canales=1, rtsp=_AXIS, puertos=[80, 554], visible=True),
    dict(marca="Uniview", modelo="IPC2122LR", categoria="camara", acceso="sin_credenciales", mac="88:26:3F", dice="Uniview",
         ptz=False, canales=1, rtsp=_GENERICA, puertos=[80, 554], visible=False),
    dict(marca="Hanwha", modelo="XNP-6320H", categoria="ptz", acceso="sin_credenciales", mac="44:B4:23", dice="Hanwha Vision",
         ptz=True, canales=1, rtsp=_GENERICA, puertos=[80, 554], visible=False),
    dict(marca="Amcrest", modelo="IP2M-841", categoria="fija", acceso="sin_credenciales", mac="00:65:1E", dice="Amcrest",
         ptz=False, canales=1, rtsp=_DAHUA, puertos=[80, 554], visible=False),
    dict(marca="Hikvision", modelo="DS-7616NI-K2", categoria="nvr", acceso="sin_credenciales", mac="0C:75:D2", dice="HIKVISION",
         ptz=False, canales=16, rtsp=_HIK, puertos=[80, 554, 8000], visible=True),
    dict(marca="Dahua", modelo="XVR5108HS", categoria="dvr", acceso="sin_credenciales", mac="74:C9:29", dice="Dahua",
         ptz=False, canales=8, rtsp=_DAHUA, puertos=[80, 554, 37777], visible=True),
    dict(marca="Desconocida", modelo="Archer C6", categoria="desconocida", acceso="sin_onvif", mac="34:F7:16", dice="",
         ptz=False, canales=0, rtsp=None, puertos=[80], visible=False, router=True),
]

_ASIGNADAS: dict = {}          # ip -> especificacion (se rehace en cada escaneo de la demostracion)
_siguiente_id = [9000]


def _dispositivo(spec: dict, ip: str, indice: int) -> Dispositivo:
    modelo = spec["modelo"] if spec["visible"] or spec["acceso"] == "completo" else None
    motivos = {"demo": MOTIVO_DEMO}
    if modelo is None and not spec.get("router"):
        motivos["modelo"] = ("pide usuario y clave para decir su modelo" if spec["acceso"] == "sin_credenciales"
                             else "ONVIF apagado o sin usuario y clave: no informa su modelo")
    if spec["categoria"] == "camara":
        motivos["categoria"] = "es una camara; si es fija o PTZ se confirma con usuario y clave"
    if spec.get("router"):
        motivos["marca"] = "la MAC es de TP-Link: puede ser cualquier producto de ese fabricante"
    mac = f"{spec['mac']}:00:00:{indice + 1:02X}" if spec["mac"] else None
    return Dispositivo(ip=ip, mac=mac, marca=spec["marca"], modelo=modelo, categoria=spec["categoria"],
                       confianza="baja" if spec.get("router") else ("alta" if spec["mac"] and spec["puertos"] else "media"),
                       fuentes=["demo"], acceso=spec["acceso"], motivos=motivos, puertos=list(spec["puertos"]),
                       canales=0, xaddr=f"http://{ip}/onvif/device_service" if spec["acceso"] != "sin_onvif" else None,
                       url_rtsp_sugerida=None)


def escanear_demo(rango, catalogo=None, progreso=None, cancelar=lambda: False, pausa: Optional[float] = None) -> list:
    """Los equipos de prueba, repartidos en el rango pedido (que se valida igual que en el escaneo real). Aparecen de a poco."""
    hosts = hosts_del_rango(rango)
    espera = PAUSA_POR_PASO if pausa is None else pausa
    inicio = 100 if len(hosts) > 100 + len(ESPECIFICACIONES) else 0           # en una /24 los equipos van del .101 al .115
    equipos = [(spec, hosts[inicio + i], i) for i, spec in enumerate(ESPECIFICACIONES) if inicio + i < len(hosts)]
    _ASIGNADAS.clear()
    revelados = 0
    for paso in range(1, PASOS + 1):
        if cancelar():
            break
        if espera:
            time.sleep(espera)
        revelados = -(-len(equipos) * paso // PASOS)                           # techo
        if progreso:
            progreso(paso, PASOS)
    resultado = [_dispositivo(spec, ip, i) for spec, ip, i in equipos[:revelados]]
    for spec, ip, _ in equipos[:revelados]:
        _ASIGNADAS[ip] = spec
    return resultado


def perfilar_demo(ip: str, puerto: int, usuario: str, clave: str) -> PerfilOnvif:
    spec = _ASIGNADAS.get(ip)
    if spec is None or spec.get("router"):
        raise ErrorSinOnvif("El equipo no responde ONVIF en ese puerto.")
    if usuario != USUARIO_DEMO or clave != CLAVE_DEMO:
        raise ErrorAutenticacion("Usuario o clave incorrectos.")
    caps = Capacidades(ptz=spec["ptz"], ptz_zoom=spec["ptz"], canales=spec["canales"], firmware="V5.7.3 (demo)",
                       perfiles=[{"nombre": "main", "ancho": 1920, "alto": 1080}])
    return PerfilOnvif(marca=spec["dice"], modelo=spec["modelo"], firmware="V5.7.3 (demo)", capacidades=caps,
                       url_rtsp=url_con_credenciales(spec["rtsp"].format(ip=ip), usuario, clave, ip=ip))


def _fila(id_camara, zona, nombre, marca, modelo, ip, mac, categoria, acceso, url, caps_json, firmware, padre, canal) -> dict:
    return {"IdCamara": id_camara, "IdZona": 0, "Zona": zona, "Nombre": nombre, "Marca": marca, "TipoConexion": "RTSP",
            "UrlConexion": url, "Estado": "Activa", "Modelo": modelo, "Ip": ip, "Mac": mac, "Categoria": categoria,
            "Firmware": firmware, "Acceso": acceso, "Capacidades": caps_json, "IdEquipoPadre": padre, "Canal": canal}


def registrar_demo(dispositivo: Dispositivo, zona: str, nombre=None, perfil=None, id_equipo_padre=None, canal=None) -> dict:
    """Como `registro_camaras_service.registrar` pero SIN base de datos: la fila solo existe en memoria."""
    import json
    caps, marca, modelo = registro._datos(dispositivo, perfil)
    _siguiente_id[0] += 1
    return _fila(_siguiente_id[0], zona, nombre or f"{marca} {modelo or dispositivo.ip}", marca, modelo, dispositivo.ip,
                 dispositivo.mac, registro._categoria(dispositivo, caps), "completo" if perfil else "sin_credenciales",
                 perfil.url_rtsp if perfil else None, json.dumps(caps.a_dict()) if caps else None,
                 perfil.firmware if perfil else None, id_equipo_padre, canal)


def dar_credenciales_demo(camara: dict, perfil: PerfilOnvif) -> dict:
    import json
    dispositivo = Dispositivo(ip=camara.get("Ip") or "", marca=camara.get("Marca") or "Desconocida",
                              categoria=camara.get("Categoria") or "camara")
    caps, marca, modelo = registro._datos(dispositivo, perfil)
    return {**camara, "Marca": marca, "UrlConexion": perfil.url_rtsp, "Modelo": modelo,
            "Categoria": registro._categoria(dispositivo, caps), "Firmware": perfil.firmware, "Acceso": "completo",
            "Capacidades": json.dumps(caps.a_dict()) if caps else None}
