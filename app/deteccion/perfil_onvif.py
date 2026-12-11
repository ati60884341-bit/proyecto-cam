"""Perfil ONVIF con las credenciales que el USUARIO escribe: modelo, firmware, capacidades (PTZ, zoom, canales) y URL RTSP.

Es el unico modulo del radar que usa usuario y clave. La clave vive solo en `url_rtsp` (donde ya vive hoy en la BD, decision
del usuario); nunca en `repr`, `str`, `a_dict()`, mensajes de error ni logs. `ClienteOnvifReal` NO se probo contra hardware
real (no hay equipos): se prueba con un cliente falso y queda en la guia de prueba manual."""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from urllib.parse import quote, urlparse

import requests

from app.deteccion.modelos import Capacidades, limpiar_texto


TIEMPO_LIMITE_SEG = 8          # sin limite, un equipo que acepta la conexion y no contesta congelaria la app
MAXIMO_BD = 60                 # tamano de Marca y Firmware en cam.Camaras


class ErrorAutenticacion(Exception):
    """El equipo rechazo el usuario o la clave."""


class ErrorSinOnvif(Exception):
    """El equipo no responde ONVIF en ese puerto (apagado, otro puerto o no es ONVIF)."""


class ErrorPerfil(Exception):
    """Cualquier otro fallo al leer el perfil."""


@dataclass
class PerfilOnvif:
    marca: str
    modelo: str
    firmware: Optional[str]
    capacidades: Capacidades
    url_rtsp: str = field(repr=False, default="")

    def a_dict(self) -> dict:
        return {"marca": self.marca, "modelo": self.modelo, "firmware": self.firmware,
                "capacidades": self.capacidades.a_dict(), "url_rtsp_enmascarada": enmascarar_url(self.url_rtsp)}


def enmascarar_url(url: str) -> str:
    """La URL sin usuario ni clave (`rtsp://***:***@host/...`) para mostrarla o registrarla."""
    if not url or "@" not in url:
        return url or ""
    esquema = url.split("://", 1)[0] + "://" if "://" in url else ""
    return f"{esquema}***:***@{url.rsplit('@', 1)[1]}"           # tambien oculta claves con # o / sin citar


def url_con_credenciales(url: str, usuario: str, clave: str, ip: Optional[str] = None) -> str:
    """La URL con las credenciales citadas (caracteres especiales). Si se da `ip`, es el host: algunos equipos devuelven
    0.0.0.0 o una direccion interna en su propia URI."""
    partes = urlparse(url)
    host = ip or partes.hostname or ""
    puerto = f":{partes.port}" if partes.port else ""
    ruta = partes.path + (f"?{partes.query}" if partes.query else "")
    return f"{partes.scheme}://{quote(usuario, safe='')}:{quote(clave, safe='')}@{host}{puerto}{ruta}"


_CANAL_HIKVISION = re.compile(r"(/streaming/channels/)\d+", re.IGNORECASE)       # N01 = canal N, flujo principal
_CANAL_DAHUA = re.compile(r"(channel=)\d+")


def url_de_canal(url: str, canal: int) -> Optional[str]:
    """La URL RTSP del canal N de un grabador, deducida SOLO de las plantillas documentadas del catalogo (Hikvision
    `/Streaming/channels/N01` y Dahua `channel=N`); None si la URL no sigue ninguna."""
    if not url or canal < 1:
        return None
    if _CANAL_HIKVISION.search(url):
        return _CANAL_HIKVISION.sub(lambda m: f"{m.group(1)}{canal}01", url, count=1)
    if _CANAL_DAHUA.search(url):
        return _CANAL_DAHUA.sub(lambda m: f"{m.group(1)}{canal}", url, count=1)
    return None


def _con_host(url: str, ip: str) -> str:
    """La misma URL pero apuntando a `ip` (conserva el puerto)."""
    try:
        partes = urlparse(url)
        netloc = ip + (f":{partes.port}" if partes.port else "")
    except ValueError:
        return url
    return partes._replace(netloc=netloc).geturl()


def _transporte():
    """Transporte de zeep sin el proxy del sistema y con tiempo limite."""
    from zeep.transports import Transport
    sesion = requests.Session()
    sesion.trust_env = False
    return Transport(session=sesion, timeout=TIEMPO_LIMITE_SEG, operation_timeout=TIEMPO_LIMITE_SEG)


def _sin_clave(texto: str, clave: str) -> str:
    return texto.replace(clave, "***") if clave else texto


def _camara_onvif():
    from onvif import ONVIFCamera
    return ONVIFCamera


def _nombre_de_servicio(namespace: str) -> str:
    partes = [p for p in namespace.rstrip("/").split("/") if p]
    return partes[-2].lower() if len(partes) >= 2 and partes[-1].lower() == "wsdl" else (partes[-1].lower() if partes else "")


class ClienteOnvifReal:
    """Adaptador sobre `onvif-zeep`. Traduce sus fallos a ErrorAutenticacion / ErrorSinOnvif / ErrorPerfil. SIN PROBAR en
    hardware real."""

    def __init__(self, ip, puerto, usuario, clave, ajustar_hora=False):
        self._clave = clave
        try:
            camara = _camara_onvif()
        except ImportError:
            raise ErrorPerfil("onvif-zeep no esta instalado") from None
        # el constructor de onvif-zeep YA autentica (GetCapabilities): sus fallos tambien se traducen
        extra = {"adjust_time": True} if ajustar_hora else {}       # camaras con la hora desfasada rechazan la autenticacion
        self._cam = self._llamar(lambda: camara(ip, puerto, usuario, clave, transport=_transporte(), **extra))
        self._forzar_xaddrs(ip)
        self._media = None

    def _forzar_xaddrs(self, ip):
        """Las direcciones de servicio las dicta el EQUIPO: se fuerzan a su propia IP para que ni el usuario ni el digest de
        la clave viajen a otro host."""
        xaddrs = getattr(self._cam, "xaddrs", None)
        if isinstance(xaddrs, dict):
            for servicio, url in list(xaddrs.items()):
                xaddrs[servicio] = _con_host(str(url), ip)

    def _traducir(self, error: Exception):
        texto = str(error).lower()
        if any(p in texto for p in ("not authorized", "notauthorized", "unauthorized", "401", "sender not")):
            return ErrorAutenticacion("Usuario o clave incorrectos.")
        if isinstance(error, (ConnectionRefusedError, ConnectionResetError)) or "connection refused" in texto:
            return ErrorSinOnvif("El equipo no responde ONVIF en ese puerto.")
        return ErrorPerfil(f"No se pudo leer el perfil ONVIF ({type(error).__name__}).")

    def _llamar(self, funcion):
        try:
            return funcion()
        except (ErrorAutenticacion, ErrorSinOnvif, ErrorPerfil):
            raise
        except Exception as error:
            raise self._traducir(error) from None

    def _servicio_media(self):
        if self._media is None:
            self._media = self._cam.create_media_service()
        return self._media

    def info(self) -> dict:
        r = self._llamar(self._cam.devicemgmt.GetDeviceInformation)
        return {"Manufacturer": getattr(r, "Manufacturer", None), "Model": getattr(r, "Model", None),
                "FirmwareVersion": getattr(r, "FirmwareVersion", None)}

    def servicios(self) -> list:
        servicios = self._llamar(lambda: self._cam.devicemgmt.GetServices({"IncludeCapability": False}))
        return [_nombre_de_servicio(str(getattr(s, "Namespace", ""))) for s in servicios]

    def perfiles(self) -> list:
        perfiles = self._llamar(lambda: self._servicio_media().GetProfiles())
        salida = []
        for p in perfiles:
            resolucion = getattr(getattr(p, "VideoEncoderConfiguration", None), "Resolution", None)
            salida.append({"token": p.token, "nombre": getattr(p, "Name", ""),
                           "ancho": getattr(resolucion, "Width", None), "alto": getattr(resolucion, "Height", None)})
        return salida

    def fuentes_video(self) -> int:
        return len(self._llamar(lambda: self._servicio_media().GetVideoSources()))

    def stream_uri(self, token) -> str:
        r = self._llamar(lambda: self._servicio_media().GetStreamUri(
            {"StreamSetup": {"Stream": "RTP-Unicast", "Transport": {"Protocol": "RTSP"}}, "ProfileToken": token}))
        return str(r.Uri)

    def nodos_ptz(self) -> list:
        nodos = self._llamar(lambda: self._cam.create_ptz_service().GetNodes())
        salida = []
        for n in nodos:
            espacios = getattr(n, "SupportedPTZSpaces", None)
            pan_tilt = any(getattr(espacios, a, None) for a in (
                "ContinuousPanTiltVelocitySpace", "AbsolutePanTiltPositionSpace", "RelativePanTiltTranslationSpace"))
            zoom = any(getattr(espacios, a, None) for a in (
                "ContinuousZoomVelocitySpace", "AbsoluteZoomPositionSpace", "RelativeZoomTranslationSpace"))
            salida.append({"pan_tilt": bool(pan_tilt), "zoom": bool(zoom)})
        return salida

    def fecha_hora(self) -> Optional[datetime]:
        r = self._llamar(self._cam.devicemgmt.GetSystemDateAndTime)
        f, h = r.UTCDateTime.Date, r.UTCDateTime.Time
        return datetime(f.Year, f.Month, f.Day, h.Hour, h.Minute, h.Second)

    def fijar_hora(self, utc: datetime) -> None:
        """Pone la hora de la camara (UTC) a mano. Solo se llama cuando el Administrador lo pide."""
        self._llamar(lambda: self._cam.devicemgmt.SetSystemDateAndTime({
            "DateTimeType": "Manual", "DaylightSavings": False,
            "UTCDateTime": {"Date": {"Year": utc.year, "Month": utc.month, "Day": utc.day},
                            "Time": {"Hour": utc.hour, "Minute": utc.minute, "Second": utc.second}}}))


def perfilar(ip: str, puerto: int, usuario: str, clave: str, cliente_fabrica=None) -> PerfilOnvif:
    """Lee el perfil del equipo con las credenciales dadas. Nunca prueba otras: un fallo de autenticacion se informa."""
    fabrica = cliente_fabrica or ClienteOnvifReal
    try:
        cliente = fabrica(ip, puerto, usuario, clave)
        info = cliente.info()
        servicios = [s.lower() for s in cliente.servicios()]
        nodos = cliente.nodos_ptz() if "ptz" in servicios else []
        perfiles = cliente.perfiles()
        if not perfiles:
            raise ErrorPerfil("El equipo no informa ningun perfil de video.")
        canales = max(1, int(cliente.fuentes_video()))
        uri = cliente.stream_uri(perfiles[0]["token"])
        partes = urlparse(uri or "")
        if partes.scheme != "rtsp" or not partes.hostname or (partes.port or 0) < 0:      # .port lanza ValueError si es invalido
            raise ErrorPerfil("El equipo devolvio una direccion de video no valida.")
        url_video = url_con_credenciales(uri, usuario, clave, ip=ip)
        try:
            hora = cliente.fecha_hora()
        except Exception:
            hora = None
    except (ErrorAutenticacion, ErrorSinOnvif, ErrorPerfil) as error:
        raise type(error)(_sin_clave(str(error), clave)) from None
    except (ConnectionRefusedError, ConnectionResetError) as error:
        raise ErrorSinOnvif(_sin_clave(f"El equipo no responde ONVIF en {ip}:{puerto}.", clave)) from None
    except Exception as error:
        raise ErrorPerfil(_sin_clave(f"No se pudo leer el perfil ONVIF ({type(error).__name__}).", clave)) from None
    ptz = bool(nodos) and any(n.get("pan_tilt") for n in nodos)
    ptz_zoom = ptz and any(n.get("zoom") for n in nodos)
    firmware = limpiar_texto(info.get("FirmwareVersion"), MAXIMO_BD) or None
    capacidades = Capacidades(
        ptz=ptz, ptz_zoom=ptz_zoom, canales=canales, firmware=firmware, hora_camara_utc=hora,
        perfiles=[{"nombre": limpiar_texto(p.get("nombre")), "ancho": p.get("ancho"), "alto": p.get("alto")}
                  for p in perfiles[:8]])
    return PerfilOnvif(marca=limpiar_texto(info.get("Manufacturer"), MAXIMO_BD), modelo=limpiar_texto(info.get("Model")),
                       firmware=firmware, capacidades=capacidades, url_rtsp=url_video)
