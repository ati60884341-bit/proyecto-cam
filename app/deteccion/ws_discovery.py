"""Sonda WS-Discovery (ONVIF): un datagrama UDP al grupo multicast 239.255.255.250:3702 y lectura de las respuestas.

Es la fuente que mas datos da SIN credenciales: tipo de equipo, nombre, hardware y direccion de servicio. Todo lo que llega
es hostil: tamano maximo, sin DOCTYPE/ENTITY (XML bombs), solo XAddrs de IP privada, textos recortados y sin control."""
import re
import socket
import time
import uuid
from typing import Optional
from urllib.parse import unquote, urlparse
from xml.etree import ElementTree

from app.deteccion.modelos import limpiar_texto
from app.deteccion.red import es_privada

GRUPO = ("239.255.255.250", 3702)
MAXIMO_DATAGRAMA = 65536
_PELIGRO = re.compile(rb"<!\s*(doctype|entity)", re.IGNORECASE)
_PREFIJO_ONVIF = "onvif://www.onvif.org/"

_PROBE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" '
    'xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
    'xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" '
    'xmlns:dn="http://www.onvif.org/ver10/network/wsdl" xmlns:tds="http://www.onvif.org/ver10/device/wsdl">'
    '<e:Header><w:MessageID>{id}</w:MessageID><w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>'
    '<w:Action e:mustUnderstand="true">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>'
    '<e:Body><d:Probe><d:Types>{tipo}</d:Types></d:Probe></e:Body></e:Envelope>'
)


def construir_probe(id_mensaje: str, tipo: str = "dn:NetworkVideoTransmitter") -> bytes:
    return _PROBE.format(id=id_mensaje, tipo=tipo).encode("utf-8")


def es_texto_seguro(datos) -> bool:
    """Un datagrama/respuesta que se puede parsear sin riesgo: bytes de tamano acotado, UTF-8 puro (nada de UTF-16 ni
    nulos, que esquivarian el filtro) y sin DOCTYPE/ENTITY (XML bombs)."""
    if not isinstance(datos, (bytes, bytearray)) or not datos or len(datos) > MAXIMO_DATAGRAMA or b"\x00" in datos:
        return False
    try:
        bytes(datos).decode("utf-8")
    except UnicodeDecodeError:
        return False
    return not _PELIGRO.search(datos)


def _local(etiqueta: str) -> str:
    return etiqueta.rsplit("}", 1)[-1]


def interpretar_respuesta(datos: bytes) -> Optional[dict]:
    """{"ip","xaddrs","scopes","tipos"} de una respuesta ProbeMatches, o None si no es una respuesta valida y segura."""
    if not es_texto_seguro(datos):
        return None
    try:
        raiz = ElementTree.fromstring(bytes(datos))
    except ElementTree.ParseError:
        return None
    coincidencia = next((e for e in raiz.iter() if _local(e.tag) == "ProbeMatch"), None)
    if coincidencia is None:
        return None
    campos = {_local(e.tag): (e.text or "") for e in coincidencia.iter()}
    xaddrs = []
    for candidato in campos.get("XAddrs", "").split():
        try:
            host = urlparse(candidato).hostname
        except ValueError:
            continue
        if host and es_privada(host):
            xaddrs.append(candidato[:300])
    if not xaddrs:
        return None
    scopes = [s[:300] for s in campos.get("Scopes", "").split()[:200]]
    tipos = [limpiar_texto(t.rsplit(":", 1)[-1]) for t in campos.get("Types", "").split()[:20]]
    return {"ip": urlparse(xaddrs[0]).hostname, "xaddrs": xaddrs, "scopes": scopes, "tipos": tipos}


def parsear_scopes(scopes) -> dict:
    """{"name","hardware","location","type": []} de los scopes `onvif://www.onvif.org/<clave>/<valor>`."""
    resultado = {"name": "", "hardware": "", "location": "", "type": []}
    for scope in scopes or []:
        if not isinstance(scope, str) or not scope.startswith(_PREFIJO_ONVIF):
            continue
        clave, _, valor = scope[len(_PREFIJO_ONVIF):].partition("/")
        valor = limpiar_texto(unquote(valor, errors="replace"))
        if clave == "type":
            if valor:
                resultado["type"].append(valor)
        elif clave in ("name", "hardware", "location") and not resultado[clave]:
            resultado[clave] = valor
    return resultado


def descubrir_onvif(abrir_socket=socket.socket, espera: float = 3.0, reloj=time.monotonic,
                    nuevo_id=uuid.uuid4, cancelar=lambda: False) -> list:
    """Envia las sondas y reune, durante `espera` segundos, un resultado por IP (el primero que llega)."""
    s = None
    try:
        s = abrir_socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        s.settimeout(0.5)
        for tipo in ("dn:NetworkVideoTransmitter", "tds:Device"):
            s.sendto(construir_probe(f"uuid:{nuevo_id()}", tipo), GRUPO)
        limite = reloj() + espera
        encontrados = {}
        while reloj() < limite and not cancelar():
            try:
                datos, origen = s.recvfrom(MAXIMO_DATAGRAMA + 1)
            except socket.timeout:
                continue
            if not es_privada(origen[0]):
                continue
            r = interpretar_respuesta(datos)
            # la IP es la del REMITENTE: un equipo no puede hablar por otro diciendo otra direccion en su XAddr
            if r is not None and r["ip"] == origen[0] and r["ip"] not in encontrados:
                encontrados[r["ip"]] = r
        return list(encontrados.values())
    except OSError:
        return []
    finally:
        if s is not None:
            s.close()
