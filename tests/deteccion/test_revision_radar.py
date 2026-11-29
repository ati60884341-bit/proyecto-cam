"""Radar, revision final: lo que el revisor independiente encontro (redirecciones, XAddr hostiles, UTF-16, suplantacion de IP,
constructor ONVIF, textos que no caben en la BD...). Cada test fallaba antes del arreglo."""
import socket

import pytest

from app.deteccion import escaneo, perfil_onvif as po, ws_discovery as ws
from app.deteccion.catalogo import validar
from app.deteccion.perfil_onvif import ErrorAutenticacion, ErrorPerfil, enmascarar_url

CLAVE = "ZZ-CLAVE-ZZ"
F = "https://ejemplo.org/doc"
CAT = validar({"version": 1, "generado": "2026-11-29", "avisos": [], "oui": {},
               "marcas": {"Hikvision": {"alias": ["hikvision"], "puertos": [{"puerto": 8000, "fuente": F}]}}})

INFO = (
    '<?xml version="1.0"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
    'xmlns:t="http://www.onvif.org/ver10/device/wsdl"><s:Body><t:GetDeviceInformationResponse>'
    "<t:Manufacturer>Hikvision</t:Manufacturer><t:Model>DS-2CD</t:Model><t:FirmwareVersion>V5</t:FirmwareVersion>"
    "</t:GetDeviceInformationResponse></s:Body></s:Envelope>")
XADDR = "http://192.168.1.10/onvif/device_service"


class Respuesta:
    def __init__(self, estado=200, contenido=INFO.encode("utf-8")):
        self.status_code, self.content = estado, contenido


def info_sin_clave(respuesta, xaddr=XADDR, ip="192.168.1.10"):
    llamadas = []

    def enviar(url, **k):
        llamadas.append((url, k))
        return respuesta

    return escaneo.RedReal(enviar_http=enviar).onvif_info_sin_clave(ip, xaddr), llamadas


# ---------------- #1: GetDeviceInformation sin clave no sale de la red privada ----------------

class SesionFalsa:
    instancias = []

    def __init__(self):
        self.trust_env, self.llamadas = True, []
        SesionFalsa.instancias.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, **k):
        self.llamadas.append((url, k))
        return Respuesta()


def test_el_envio_por_defecto_no_sigue_redirecciones_ni_usa_el_proxy_del_sistema(monkeypatch):
    SesionFalsa.instancias = []
    monkeypatch.setattr(escaneo.requests, "Session", SesionFalsa)

    info = escaneo.RedReal().onvif_info_sin_clave("192.168.1.10", XADDR)

    sesion = SesionFalsa.instancias[0]
    assert sesion.trust_env is False and sesion.llamadas[0][1]["allow_redirects"] is False
    assert sesion.llamadas[0][1].get("stream") is True and info["Manufacturer"] == "Hikvision"


@pytest.mark.parametrize("estado", [301, 302, 307, 308])
def test_una_respuesta_de_redireccion_nunca_es_informacion(estado):
    info, _ = info_sin_clave(Respuesta(estado))

    assert info is None


class Flujo:
    status_code = 200

    def __init__(self):
        self.leidos = 0

    def iter_content(self, tamano):
        while self.leidos < 10_000_000:
            self.leidos += tamano
            yield b"x" * tamano


def test_una_respuesta_sin_fin_se_corta_al_llegar_al_tope():
    flujo = Flujo()

    assert escaneo._leer_acotado(flujo) is None
    assert flujo.leidos <= escaneo.MAXIMO_RESPUESTA_ONVIF + 8192


@pytest.mark.parametrize("crudo", [INFO.encode("utf-16"), INFO.encode("utf-16-le"), b"\x00" + INFO.encode()])
def test_onvif_sin_clave_rechaza_utf16_y_nulos(crudo):
    info, _ = info_sin_clave(Respuesta(200, crudo))

    assert info is None


# ---------------- #8: el descubrimiento obedece a cancelar ----------------

def ws_resultado(ip):
    return {"ip": ip, "xaddrs": [f"http://{ip}/onvif/device_service"], "scopes": [], "tipos": ["NetworkVideoTransmitter"]}


class RedBase:
    def __init__(self, acepta_cancelar):
        self.cancelar_en_ws = None
        if acepta_cancelar:
            def descubrir(cancelar=lambda: False):
                self.cancelar_en_ws = cancelar
                return [ws_resultado("192.168.1.10")]
        else:
            def descubrir():
                return [ws_resultado("192.168.1.10")]
        self.descubrir_onvif = descubrir

    def tabla_arp(self):
        return {}

    def barrer(self, hosts, puertos, cancelar, progreso):
        return {"192.168.1.10": [554]}

    def http(self, ip, puerto):
        return None

    def rtsp(self, ip, puerto):
        return None

    def onvif_info_sin_clave(self, ip, xaddr):
        return None


def test_escanear_le_pasa_cancelar_al_descubrimiento_si_lo_acepta():
    red, senal = RedBase(True), (lambda: False)

    escaneo.escanear("192.168.1.0/24", CAT, red, cancelar=senal)

    assert red.cancelar_en_ws is senal


def test_escanear_sigue_funcionando_con_un_descubrimiento_sin_argumentos():
    assert len(escaneo.escanear("192.168.1.0/24", CAT, RedBase(False))) == 1


# ---------------- #11 y #12: WS-Discovery ----------------

VALIDO = (
    '<?xml version="1.0"?><e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" '
    'xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing">'
    "<e:Body><d:ProbeMatches><d:ProbeMatch><d:Types>dn:NetworkVideoTransmitter</d:Types><d:Scopes>onvif://www.onvif.org/name/X"
    "</d:Scopes><d:XAddrs>http://192.168.1.10/onvif/device_service</d:XAddrs></d:ProbeMatch></d:ProbeMatches></e:Body></e:Envelope>")


def test_un_datagrama_en_utf16_o_con_nulos_se_descarta_aunque_traiga_doctype():
    assert ws.interpretar_respuesta(VALIDO.encode("utf-16")) is None
    assert ws.interpretar_respuesta(("<!DOCTYPE x [<!ENTITY a 'Hikvision'>]>" + VALIDO).encode("utf-16-le")) is None
    assert ws.interpretar_respuesta(b"\x00" + VALIDO.encode("utf-8")) is None
    assert ws.interpretar_respuesta(VALIDO.encode("utf-8")) is not None


class SocketFalso:
    def __init__(self, respuestas, reloj):
        self.respuestas, self.reloj, self.cerrado = list(respuestas), reloj, False

    def setsockopt(self, *a):
        pass

    def settimeout(self, v):
        pass

    def sendto(self, datos, destino):
        pass

    def recvfrom(self, n):
        if self.respuestas:
            return self.respuestas.pop(0)
        self.reloj.t += 1.0
        raise socket.timeout()

    def close(self):
        self.cerrado = True


class Reloj:
    t = 0.0

    def __call__(self):
        return self.t


def test_la_ip_del_equipo_es_la_del_remitente_no_la_que_dice_su_xaddr():
    reloj = Reloj()
    falso = SocketFalso([(VALIDO.encode(), ("192.168.1.50", 3702))], reloj)      # el .50 dice ser el .10

    resultado = ws.descubrir_onvif(lambda *a, **k: falso, espera=2.0, reloj=reloj, nuevo_id=lambda: "1")

    assert resultado == []


def test_descubrir_se_detiene_en_cuanto_se_cancela():
    reloj, llamadas = Reloj(), []
    falso = SocketFalso([], reloj)

    def cancelar():
        llamadas.append(1)
        return len(llamadas) > 1

    resultado = ws.descubrir_onvif(lambda *a, **k: falso, espera=3.0, reloj=reloj, nuevo_id=lambda: "1", cancelar=cancelar)

    assert resultado == [] and reloj.t < 3.0 and falso.cerrado is True


# ---------------- #2, #4: el cliente ONVIF real ----------------

class CamaraBase:
    def __init__(self, ip, puerto, usuario, clave, **k):
        self.transport = k.get("transport")
        self.xaddrs = {"http://www.onvif.org/ver10/media/wsdl": "http://203.0.113.5:8080/onvif/media",
                       "http://www.onvif.org/ver20/ptz/wsdl": "http://192.168.1.99/onvif/ptz"}


def test_las_direcciones_de_servicio_que_dicta_el_equipo_se_fuerzan_a_su_propia_ip(monkeypatch):
    monkeypatch.setattr(po, "_camara_onvif", lambda: CamaraBase)

    cliente = po.ClienteOnvifReal("192.168.1.30", 80, "admin", CLAVE)

    assert cliente._cam.xaddrs == {"http://www.onvif.org/ver10/media/wsdl": "http://192.168.1.30:8080/onvif/media",
                                   "http://www.onvif.org/ver20/ptz/wsdl": "http://192.168.1.30/onvif/ptz"}


def test_el_transporte_no_usa_el_proxy_del_sistema_y_tiene_tiempo_limite(monkeypatch):
    monkeypatch.setattr(po, "_camara_onvif", lambda: CamaraBase)

    cliente = po.ClienteOnvifReal("192.168.1.30", 80, "admin", CLAVE)

    assert cliente._cam.transport.session.trust_env is False
    assert cliente._cam.transport.operation_timeout == po.TIEMPO_LIMITE_SEG


def test_una_clave_equivocada_se_traduce_tambien_cuando_falla_el_constructor(monkeypatch):
    def fabrica():
        def camara(*a, **k):
            raise Exception("Sender not Authorized")
        return camara

    monkeypatch.setattr(po, "_camara_onvif", fabrica)

    with pytest.raises(ErrorAutenticacion):
        po.ClienteOnvifReal("192.168.1.30", 80, "admin", CLAVE)


# ---------------- #9, #10, #16: perfil ----------------

class Cliente:
    def __init__(self, uri="rtsp://192.168.1.10:554/x", info=None):
        self.uri = uri
        self.informacion = info or {"Manufacturer": "Hikvision", "Model": "DS", "FirmwareVersion": "V1"}

    def info(self):
        return self.informacion

    def servicios(self):
        return ["media"]

    def perfiles(self):
        return [{"token": "p", "nombre": "m", "ancho": 1, "alto": 1}]

    def fuentes_video(self):
        return 1

    def stream_uri(self, token):
        return self.uri

    def nodos_ptz(self):
        return []

    def fecha_hora(self):
        return None


def perfilar(**k):
    return po.perfilar("192.168.1.10", 80, "admin", CLAVE, cliente_fabrica=lambda *a: Cliente(**k))


def test_marca_y_firmware_largos_se_recortan_a_lo_que_cabe_en_la_bd():
    p = perfilar(info={"Manufacturer": "M" * 90, "Model": "X", "FirmwareVersion": "F" * 90})

    assert len(p.marca) == 60 and len(p.firmware) == 60 and len(p.capacidades.firmware) == 60


@pytest.mark.parametrize("uri", ["rtsp://1.2.3.4:99999/x", "http://1.2.3.4/x", "javascript:alert(1)", "", "rtsp://"])
def test_una_uri_de_video_invalida_es_un_error_de_perfil_tipado(uri):
    with pytest.raises(ErrorPerfil) as e:
        perfilar(uri=uri)

    assert CLAVE not in str(e.value)


def test_enmascarar_oculta_tambien_claves_con_caracteres_sin_citar():
    assert enmascarar_url("rtsp://admin:ab#c@10.0.0.5/x") == "rtsp://***:***@10.0.0.5/x"
    assert enmascarar_url("rtsp://admin:a/b@10.0.0.5:554/x?y=1") == "rtsp://***:***@10.0.0.5:554/x?y=1"
    assert "ab" not in enmascarar_url("rtsp://admin:ab#c@10.0.0.5/x")
