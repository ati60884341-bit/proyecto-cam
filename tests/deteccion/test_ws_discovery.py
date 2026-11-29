"""Radar, Tarea 3: la sonda WS-Discovery (ONVIF) y su lector, que debe resistir datagramas hostiles de la red."""
import socket
from urllib.parse import urlparse

import pytest

from app.deteccion import ws_discovery as ws


def respuesta(ip="192.168.1.10", scopes=None, tipos="dn:NetworkVideoTransmitter", xaddrs=None, extra=""):
    scopes = scopes if scopes is not None else (
        "onvif://www.onvif.org/type/video_encoder onvif://www.onvif.org/name/Cam%20Patio "
        "onvif://www.onvif.org/hardware/DS-2CD2043G0-I onvif://www.onvif.org/location/country/peru")
    xaddrs = xaddrs if xaddrs is not None else f"http://{ip}:80/onvif/device_service"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://www.w3.org/2003/05/soap-envelope" '
        'xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
        'xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:dn="http://www.onvif.org/ver10/network/wsdl">'
        '<SOAP-ENV:Header><wsa:MessageID>uuid:1</wsa:MessageID>'
        '<wsa:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/ProbeMatches</wsa:Action></SOAP-ENV:Header>'
        '<SOAP-ENV:Body><d:ProbeMatches><d:ProbeMatch>'
        '<wsa:EndpointReference><wsa:Address>urn:uuid:abc</wsa:Address></wsa:EndpointReference>'
        f'<d:Types>{tipos}</d:Types><d:Scopes>{scopes}</d:Scopes><d:XAddrs>{xaddrs}</d:XAddrs>'
        '<d:MetadataVersion>1</d:MetadataVersion></d:ProbeMatch></d:ProbeMatches></SOAP-ENV:Body>'
        f'</SOAP-ENV:Envelope>{extra}').encode("utf-8")


# ---------------- probe ----------------

def test_el_probe_pide_dispositivos_de_video_onvif():
    probe = ws.construir_probe("uuid:1234").decode("utf-8")

    assert "http://schemas.xmlsoap.org/ws/2005/04/discovery" in probe and "NetworkVideoTransmitter" in probe
    assert "uuid:1234" in probe and "Probe" in probe
    assert "tds:Device" in ws.construir_probe("uuid:1", tipo="tds:Device").decode("utf-8")


# ---------------- interpretar_respuesta ----------------

def test_una_respuesta_valida_da_ip_xaddrs_scopes_y_tipos():
    r = ws.interpretar_respuesta(respuesta())

    assert r["ip"] == "192.168.1.10" and r["xaddrs"] == ["http://192.168.1.10:80/onvif/device_service"]
    assert "onvif://www.onvif.org/name/Cam%20Patio" in r["scopes"] and r["tipos"] == ["NetworkVideoTransmitter"]


def test_varios_xaddrs_se_quedan_solo_los_de_ip_privada():
    r = ws.interpretar_respuesta(respuesta(xaddrs="http://8.8.8.8/x http://192.168.1.10/onvif/device_service"))

    assert r["xaddrs"] == ["http://192.168.1.10/onvif/device_service"] and r["ip"] == "192.168.1.10"


@pytest.mark.parametrize("datos", [
    b"no es xml", b"", b"<a><b></a>", b"<Envelope/>",
    respuesta(xaddrs="http://8.8.8.8/onvif/device_service"),                 # IP publica
    respuesta(xaddrs="http://camara.local/onvif/device_service"),            # sin IP
    respuesta(xaddrs=""),
    b"<!DOCTYPE x [<!ENTITY a 'b'>]>" + respuesta(),
    b"<!doctype x>" + respuesta(), b"<!  DOCTYPE x>" + respuesta(),
    respuesta(extra="<!ENTITY lol 'lol'>"), respuesta(extra="<!entity x 'y'>"),
    b"x" * 70000, respuesta(scopes="a " * 40000),
])
def test_un_datagrama_roto_hostil_o_ajeno_se_descarta(datos):
    assert ws.interpretar_respuesta(datos) is None


def test_el_limite_de_tamano_es_65536_bytes():
    justo = respuesta(scopes="onvif://www.onvif.org/name/a")
    relleno = b" " * (65536 - len(justo))

    assert len(justo + relleno) == 65536
    assert ws.interpretar_respuesta(justo + relleno) is not None
    assert ws.interpretar_respuesta(justo + relleno + b" ") is None


# ---------------- scopes ----------------

def test_los_scopes_onvif_se_leen_decodifican_y_se_ignoran_los_ajenos():
    scopes = ["onvif://www.onvif.org/name/Cam%20Patio", "onvif://www.onvif.org/hardware/DS-2CD2043G0-I",
              "onvif://www.onvif.org/type/NetworkVideoTransmitter", "onvif://www.onvif.org/location/Sala%201",
              "http://x/y", "onvif://www.onvif.org/type/video_encoder"]

    r = ws.parsear_scopes(scopes)

    assert r["name"] == "Cam Patio" and r["hardware"] == "DS-2CD2043G0-I" and r["location"] == "Sala 1"
    assert r["type"] == ["NetworkVideoTransmitter", "video_encoder"]


def test_los_scopes_con_porcentaje_invalido_nulos_o_enormes_no_rompen():
    r = ws.parsear_scopes(["onvif://www.onvif.org/name/%ZZ%", None, 5, "onvif://www.onvif.org/hardware/" + "H" * 5000,
                           "onvif://www.onvif.org/name/Ok\x00\x1b"])

    assert len(r["hardware"]) == 100 and "\x00" not in r["name"] and "\x1b" not in r["name"]
    assert ws.parsear_scopes([]) == {"name": "", "hardware": "", "location": "", "type": []}
    assert ws.parsear_scopes(None) == {"name": "", "hardware": "", "location": "", "type": []}


# ---------------- descubrir_onvif ----------------

class SocketFalso:
    def __init__(self, respuestas, reloj, falla_envio=False):
        self.respuestas, self.reloj, self.falla_envio = list(respuestas), reloj, falla_envio
        self.enviados, self.opciones, self.cerrado = [], [], False

    def setsockopt(self, *args):
        self.opciones.append(args)

    def settimeout(self, valor):
        pass

    def bind(self, direccion):
        pass

    def sendto(self, datos, destino):
        if self.falla_envio:
            raise OSError("sin red")
        self.enviados.append((datos, destino))

    def recvfrom(self, tamano):
        if self.respuestas:
            return self.respuestas.pop(0)
        self.reloj.t += 1.0
        raise socket.timeout()

    def close(self):
        self.cerrado = True


class RelojFalso:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def descubrir(respuestas, espera=3.0, falla_envio=False):
    reloj = RelojFalso()
    falso = SocketFalso(respuestas, reloj, falla_envio)
    resultado = ws.descubrir_onvif(lambda *a, **k: falso, espera=espera, reloj=reloj, nuevo_id=lambda: "1")
    return resultado, falso


def test_descubrir_envia_el_probe_al_grupo_multicast_y_reune_equipos_unicos():
    a, b = respuesta("192.168.1.10"), respuesta("192.168.1.11", scopes="onvif://www.onvif.org/name/Otra")
    resultado, falso = descubrir([(a, ("192.168.1.10", 3702)), (b"basura", ("192.168.1.99", 3702)),
                                  (b, ("192.168.1.11", 3702)), (a, ("192.168.1.10", 3702))])

    assert sorted(r["ip"] for r in resultado) == ["192.168.1.10", "192.168.1.11"]
    assert falso.enviados and all(destino == ("239.255.255.250", 3702) for _, destino in falso.enviados)
    assert falso.cerrado is True


def test_descubrir_termina_cuando_se_acaba_el_tiempo_aunque_nadie_responda():
    resultado, falso = descubrir([], espera=2.0)

    assert resultado == [] and falso.cerrado is True


def test_descubrir_con_un_error_de_envio_devuelve_vacio_y_cierra_el_socket():
    resultado, falso = descubrir([(respuesta(), ("192.168.1.10", 3702))], falla_envio=True)

    assert resultado == [] and falso.cerrado is True


def test_descubrir_ignora_respuestas_de_origen_publico():
    resultado, _ = descubrir([(respuesta("192.168.1.10"), ("8.8.8.8", 3702))])

    assert resultado == []


def test_el_ip_de_cada_resultado_es_el_host_del_xaddr():
    r = ws.interpretar_respuesta(respuesta("10.0.0.5"))

    assert urlparse(r["xaddrs"][0]).hostname == r["ip"] == "10.0.0.5"
