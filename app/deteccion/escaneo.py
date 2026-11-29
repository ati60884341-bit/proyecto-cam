"""Orquestador del escaneo: valida el rango, junta las pistas de cada fuente y devuelve los `Dispositivo` identificados.

NO usa credenciales (no tiene parametros para ellas): lo unico que pide a un equipo es lo que responde sin autenticarse. Una
fuente que falla no tumba a las demas: queda como motivo en cada dispositivo."""
import inspect
import ipaddress
import threading
from typing import Optional
from urllib.parse import urlparse
from xml.etree import ElementTree

import requests

from app.deteccion import huella, sondas, ws_discovery
from app.deteccion.catalogo import Catalogo
from app.deteccion.modelos import Dispositivo
from app.deteccion.red import es_privada, hosts_del_rango

PUERTOS_BASE = (554, 80, 443, 8000, 8080, 8899, 2020, 37777)
PUERTOS_DE_VIDEO = frozenset({554, 8000, 8899, 2020, 37777})     # un host con alguno es candidato a equipo de video
PUERTOS_WEB = (80, 8080, 443)
MAXIMO_RESPUESTA_ONVIF = 65536

_SOLICITUD_INFO = (
    '<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope">'
    '<s:Body><GetDeviceInformation xmlns="http://www.onvif.org/ver10/device/wsdl"/></s:Body></s:Envelope>')


class ErrorEscaneo(Exception):
    """El escaneo no pudo empezar (por ejemplo, sin catalogo)."""


def _local(etiqueta: str) -> str:
    return etiqueta.rsplit("}", 1)[-1]


def _leer_acotado(respuesta) -> Optional[bytes]:
    """El cuerpo de la respuesta SIN pasarse del tope (un equipo hostil puede mandar sin fin); None si lo excede."""
    if not hasattr(respuesta, "iter_content"):
        cuerpo = respuesta.content
        return cuerpo if cuerpo is not None and len(cuerpo) <= MAXIMO_RESPUESTA_ONVIF else None
    recibido = b""
    for trozo in respuesta.iter_content(4096):
        recibido += trozo
        if len(recibido) > MAXIMO_RESPUESTA_ONVIF:
            return None
    return recibido


class _Cuerpo:
    def __init__(self, estado, contenido):
        self.status_code, self.content = estado, contenido


def _post_seguro(url, **kwargs):
    """POST que NO sigue redirecciones (una camara no puede mandarnos a otro host), ignora el proxy del sistema y lee un
    maximo de bytes."""
    with requests.Session() as sesion:
        sesion.trust_env = False
        respuesta = sesion.post(url, allow_redirects=False, stream=True, **kwargs)
        return _Cuerpo(respuesta.status_code, _leer_acotado(respuesta))


class RedReal:
    """La red de verdad: cada metodo delega en las sondas. Se sustituye entera por una falsa en los tests."""

    def __init__(self, enviar_http=_post_seguro):
        self._enviar_http = enviar_http

    def descubrir_onvif(self, cancelar=lambda: False):
        return ws_discovery.descubrir_onvif(cancelar=cancelar)

    def tabla_arp(self):
        return sondas.leer_tabla_arp()

    def barrer(self, hosts, puertos, cancelar, progreso):
        return sondas.barrer_puertos(hosts, puertos, cancelar=cancelar, progreso=progreso)

    def http(self, ip, puerto):
        return sondas.leer_banner_http(ip, puerto)

    def rtsp(self, ip, puerto):
        return sondas.leer_banner_rtsp(ip, puerto)

    def onvif_info_sin_clave(self, ip: str, xaddr: str) -> Optional[dict]:
        """GetDeviceInformation SIN credenciales. None si el equipo pide autenticacion o no contesta bien. Solo se llama a la
        direccion de servicio del propio equipo (misma IP, red privada)."""
        try:
            partes = urlparse(xaddr)
            if partes.scheme not in ("http", "https") or partes.hostname != ip or not es_privada(ip):
                return None
            r = self._enviar_http(xaddr, data=_SOLICITUD_INFO.encode("utf-8"), timeout=3,
                                  headers={"Content-Type": "application/soap+xml; charset=utf-8"})
            contenido = _leer_acotado(r)
            if r.status_code != 200 or contenido is None or not ws_discovery.es_texto_seguro(contenido):
                return None
            campos = {_local(e.tag): (e.text or "") for e in ElementTree.fromstring(contenido).iter()}
            info = {k: campos[k] for k in ("Manufacturer", "Model", "FirmwareVersion") if campos.get(k)}
            return info if "Manufacturer" in info or "Model" in info else None
        except Exception:
            return None


def _orden_ip(ip: str):
    try:
        return int(ipaddress.ip_address(ip))
    except ValueError:
        return 0


def escanear(rango: str, catalogo: Catalogo, red=None, progreso=None, cancelar=lambda: False,
             maximo: int = 512) -> list:
    """Los dispositivos de video del rango (por IP, ordenados). Lanza RangoNoPermitido ANTES de tocar la red."""
    if catalogo is None:
        raise ErrorEscaneo("No hay catalogo de huellas.")
    hosts = hosts_del_rango(rango)
    red = red or RedReal()
    fallos: dict = {}

    resultado_ws: list = []

    acepta_cancelar = bool(inspect.signature(red.descubrir_onvif).parameters)

    def _descubrir():
        try:
            resultado_ws.extend(red.descubrir_onvif(cancelar) if acepta_cancelar else red.descubrir_onvif())
        except Exception as error:
            fallos["descubrimiento"] = f"no se pudo usar WS-Discovery ({type(error).__name__})"

    hilo_ws = threading.Thread(target=_descubrir, daemon=True)
    hilo_ws.start()
    try:
        abiertos = red.barrer(hosts, list(PUERTOS_BASE), cancelar, progreso) or {}
    except Exception as error:
        abiertos, fallos["barrido"] = {}, f"no se pudo barrer los puertos ({type(error).__name__})"
    hilo_ws.join()
    try:
        arp = red.tabla_arp() or {}
    except Exception as error:
        arp, fallos["arp"] = {}, f"no se pudo leer la tabla ARP ({type(error).__name__})"

    permitidos = set(hosts)
    descubiertos = {}
    for r in resultado_ws:
        if r.get("ip") in permitidos and r["ip"] not in descubiertos:
            descubiertos[r["ip"]] = r
    candidatos = sorted(set(descubiertos) | {ip for ip, p in abiertos.items() if PUERTOS_DE_VIDEO & set(p)},
                        key=_orden_ip)

    crudos = {}
    for ip in candidatos:
        d = descubiertos.get(ip, {})
        crudo = {"ip": ip, "mac": arp.get(ip), "puertos": abiertos.get(ip, []), "scopes": d.get("scopes", []),
                 "tipos": d.get("tipos", []), "xaddr": (d.get("xaddrs") or [None])[0]}
        crudos[ip] = crudo
    # un mismo equipo con dos IP (misma MAC) cuenta una vez: se queda con el que tiene mas datos (y la IP menor)
    por_mac: dict = {}
    for ip in candidatos:
        mac = crudos[ip]["mac"]
        if mac:
            actual = por_mac.get(mac)
            if actual is None or (bool(crudos[ip]["xaddr"]), -_orden_ip(ip)) > (bool(crudos[actual]["xaddr"]), -_orden_ip(actual)):
                por_mac[mac] = ip
    candidatos = [ip for ip in candidatos if not crudos[ip]["mac"] or por_mac[crudos[ip]["mac"]] == ip][:maximo]

    dispositivos = []
    for ip in candidatos:
        crudo = crudos[ip]
        if not cancelar():
            _completar(crudo, red)
        d = huella.identificar(crudo, catalogo)
        d.motivos.update(fallos)
        if crudo.get("_motivo_banner"):
            d.motivos["banner"] = crudo["_motivo_banner"]
        dispositivos.append(d)
    if progreso:
        progreso(len(hosts) * len(PUERTOS_BASE), len(hosts) * len(PUERTOS_BASE))
    return dispositivos


def _completar(crudo: dict, red) -> None:
    """Banners HTTP/RTSP y, si hay direccion ONVIF, la informacion que el equipo da sin clave."""
    ip, puertos = crudo["ip"], set(crudo["puertos"])
    try:
        puerto_web = next((p for p in PUERTOS_WEB if p in puertos), None)
        if puerto_web:
            crudo["http"] = red.http(ip, puerto_web)
        if 554 in puertos:
            crudo["rtsp"] = red.rtsp(ip, 554)
    except Exception as error:
        crudo["_motivo_banner"] = f"no se pudo leer el banner ({type(error).__name__})"
    if crudo.get("xaddr"):
        try:
            info = red.onvif_info_sin_clave(ip, crudo["xaddr"])
        except Exception:
            info = None
        if info:
            crudo["onvif_info"] = info
        else:
            crudo["onvif_auth"] = True
