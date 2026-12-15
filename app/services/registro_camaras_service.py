"""Registro de las camaras que el radar descubre: con o sin credenciales, canales de un DVR/NVR y capacidades.

Una camara registrada SIN credenciales queda `Acceso="sin_credenciales"` y sin URL de video: no arranca hilo ni aparece en el
dashboard hasta que el administrador le da usuario y clave (`dar_credenciales`). La clave solo vive en la URL RTSP, que es
donde ya vive hoy en la BD (decision del usuario)."""
import json
from typing import Optional

from app.deteccion.modelos import Capacidades, Dispositivo, limpiar_texto, nombre_equipo
from app.deteccion.actualizacion import cargar_catalogo
from app.models import camara_model, zona_model

MAXIMO_CANALES = 64
MAXIMO_MARCA = 60            # tamano de Marca en cam.Camaras


def _catalogo():
    """El catalogo vigente (cache firmada o incluido) en este momento: no se guarda, para que una actualizacion se note sin
    reiniciar."""
    try:
        return cargar_catalogo()
    except Exception:
        return None


def _marca_normalizada(cruda: str) -> str:
    """'HIKVISION' o 'TP-Link' (lo que dice el equipo) -> la marca del catalogo ('Hikvision', 'Tapo'); si no se reconoce, el texto tal cual."""
    catalogo = _catalogo()
    coinciden = catalogo.marcas_por_alias(cruda) if catalogo else []
    return coinciden[0] if coinciden else cruda


def requiere_video(camara: dict) -> bool:
    """False para una camara detectada que aun no tiene credenciales (no hay video que arrancar)."""
    return camara.get("Acceso") != "sin_credenciales"


def capacidades_de(camara: dict) -> Optional[Capacidades]:
    """Las capacidades guardadas de la fila (JSON o dict), o None si no hay o estan rotas (camara anterior al radar)."""
    valor = camara.get("Capacidades")
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except ValueError:
            return None
    if not isinstance(valor, dict) or "ptz" not in valor:         # {} o algo ajeno: no se sabe nada
        return None
    try:
        return Capacidades.desde_dict(valor)
    except (TypeError, ValueError, AttributeError):
        return None


def _categoria(dispositivo: Dispositivo, caps: Optional[Capacidades]) -> str:
    if caps is None or dispositivo.categoria == "canal_dvr":
        return dispositivo.categoria
    if caps.ptz:
        return "ptz"
    if caps.canales > 1:
        return dispositivo.categoria if dispositivo.categoria in ("nvr", "dvr") else "nvr"
    return "fija"


def _datos(dispositivo: Dispositivo, perfil):
    caps = perfil.capacidades if perfil else None
    marca = _marca_normalizada(limpiar_texto(perfil.marca, MAXIMO_MARCA)) if perfil and perfil.marca else dispositivo.marca
    modelo = (perfil.modelo if perfil and perfil.modelo else dispositivo.modelo) or None
    return caps, limpiar_texto(marca, MAXIMO_MARCA) or "Desconocida", modelo


def registrar(dispositivo: Dispositivo, zona: str, nombre: Optional[str] = None, perfil=None,
              id_equipo_padre: Optional[int] = None, canal: Optional[int] = None) -> dict:
    """Guarda la camara detectada en `zona` (se crea si no existe) y devuelve la fila con las claves de `camara_model.listar`."""
    caps, marca, modelo = _datos(dispositivo, perfil)
    z = zona_model.obtener_o_crear(zona)
    nombre = limpiar_texto(nombre) or limpiar_texto(nombre_equipo(marca, modelo or dispositivo.ip))
    url = perfil.url_rtsp if perfil else None
    acceso = "completo" if perfil else "sin_credenciales"
    categoria = _categoria(dispositivo, caps)
    caps_json = json.dumps(caps.a_dict()) if caps else None
    firmware = perfil.firmware if perfil else None
    id_camara = camara_model.crear_detectada(
        z["IdZona"], nombre, marca, modelo, dispositivo.ip, dispositivo.mac, categoria, acceso, url, caps_json,
        firmware=firmware, id_equipo_padre=id_equipo_padre, canal=canal)
    return {"IdCamara": id_camara, "IdZona": z["IdZona"], "Zona": z["Nombre"], "Nombre": nombre, "Marca": marca,
            "TipoConexion": "RTSP", "UrlConexion": url, "Estado": "Activa", "Modelo": modelo, "Ip": dispositivo.ip,
            "Mac": dispositivo.mac, "Categoria": categoria, "Firmware": firmware, "Acceso": acceso,
            "Capacidades": caps_json, "IdEquipoPadre": id_equipo_padre, "Canal": canal}


def dar_credenciales(camara: dict, perfil) -> dict:
    """Completa una camara `sin_credenciales` con el perfil leido con las credenciales del usuario; devuelve la fila nueva."""
    dispositivo = Dispositivo(ip=camara.get("Ip") or "", marca=camara.get("Marca") or "Desconocida",
                              categoria=camara.get("Categoria") or "camara")
    caps, marca, modelo = _datos(dispositivo, perfil)
    categoria = _categoria(dispositivo, caps)
    caps_json = json.dumps(caps.a_dict()) if caps else None
    camara_model.actualizar_perfil(camara["IdCamara"], perfil.url_rtsp, modelo, perfil.firmware, categoria, caps_json,
                                   "completo")
    return {**camara, "Marca": marca, "UrlConexion": perfil.url_rtsp, "Modelo": modelo, "Categoria": categoria,
            "Firmware": perfil.firmware, "Acceso": "completo", "Capacidades": caps_json}


def canales_de(equipo: dict, perfil) -> list:
    """Un `Dispositivo` por canal de un DVR/NVR (las camaras analogicas aparecen como canales de su grabador); vacio si el
    equipo tiene un solo canal. `equipo` es una fila de camara o un dict del radar (claves Ip/ip, Modelo/modelo...)."""
    n = perfil.capacidades.canales
    if n <= 1:
        return []
    n = min(n, MAXIMO_CANALES)                  # un equipo hostil no puede llenar la tabla con miles de filas
    ip = equipo.get("Ip") or equipo.get("ip") or ""
    modelo = perfil.modelo or equipo.get("Modelo") or equipo.get("modelo") or ""
    marca = perfil.marca or equipo.get("Marca") or equipo.get("marca") or "Desconocida"
    return [Dispositivo(ip=ip, marca=marca, modelo=modelo or None, categoria="canal_dvr", confianza="alta",
                        acceso="completo", canales=1, motivos={"canal": f"canal {i} de {modelo}".strip()})
            for i in range(1, n + 1)]
