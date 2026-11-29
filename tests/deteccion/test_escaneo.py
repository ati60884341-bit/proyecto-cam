"""Radar, Tarea 7: el orquestador del escaneo (red simulada: ni un paquete real)."""
import inspect

import pytest

from app.deteccion import escaneo
from app.deteccion.catalogo import validar
from app.deteccion.red import RangoNoPermitido

F = "https://ejemplo.org/doc"
CAT = validar({
    "version": 1, "generado": "2026-11-29", "avisos": [],
    "oui": {"A41437": "Hikvision", "3CE36B": "Dahua", "34F716": "Tapo"},
    "marcas": {
        "Hikvision": {"alias": ["hikvision"], "puertos": [{"puerto": 8000, "fuente": F}],
                      "modelos": [{"patron": "^DS-2DE", "categoria": "ptz", "fuente": F}]},
        "Dahua": {"alias": ["dahua"], "puertos": [{"puerto": 37777, "fuente": F}]},
        "Tapo": {"alias": ["tapo"], "oui_generico": True, "fabricante_oui": "TP-Link", "puerto_onvif": 2020,
                 "puertos": [{"puerto": 2020, "fuente": F}]},
    },
})


def ws(ip, hardware="", tipos=("NetworkVideoTransmitter",), nombre=""):
    scopes = [f"onvif://www.onvif.org/hardware/{hardware}"] if hardware else []
    if nombre:
        scopes.append(f"onvif://www.onvif.org/name/{nombre}")
    return {"ip": ip, "xaddrs": [f"http://{ip}/onvif/device_service"], "scopes": scopes, "tipos": list(tipos)}


class RedFalsa:
    def __init__(self, descubiertos=None, puertos=None, arp=None, rtsp=None, http=None, info=None, falla=()):
        self.descubiertos = descubiertos or []
        self.puertos, self.arp, self.rtsp_resp, self.http_resp = puertos or {}, arp or {}, rtsp or {}, http or {}
        self.info, self.falla = info or {}, set(falla)
        self.llamadas, self.argumentos_info, self.cancelar_recibido = 0, [], None

    def descubrir_onvif(self):
        self.llamadas += 1
        if "ws" in self.falla:
            raise OSError("sin multicast")
        return list(self.descubiertos)

    def tabla_arp(self):
        self.llamadas += 1
        if "arp" in self.falla:
            raise OSError("sin arp")
        return dict(self.arp)

    def barrer(self, hosts, puertos, cancelar, progreso):
        self.llamadas += 1
        self.cancelar_recibido = cancelar
        total = len(hosts) * len(puertos)
        for i in range(1, total + 1):
            if progreso and (i % 50 == 0 or i == total):
                progreso(i, total)
        return {ip: p for ip, p in self.puertos.items() if ip in hosts}

    def http(self, ip, puerto):
        self.llamadas += 1
        return self.http_resp.get(ip)

    def rtsp(self, ip, puerto):
        self.llamadas += 1
        return self.rtsp_resp.get(ip)

    def onvif_info_sin_clave(self, ip, xaddr):
        self.llamadas += 1
        self.argumentos_info.append((ip, xaddr))
        return self.info.get(ip)


def red_de_cinco():
    return RedFalsa(
        descubiertos=[ws("192.168.1.10", "DS-2DE4425IW-DE", nombre="HIKVISION"),
                      ws("192.168.1.40", tipos=("NetworkVideoRecorder",))],
        puertos={"192.168.1.10": [80, 554, 8000], "192.168.1.20": [554, 37777], "192.168.1.30": [554, 2020],
                 "192.168.1.40": [80, 554, 8000]},
        arp={"192.168.1.10": "A4:14:37:00:00:10", "192.168.1.20": "11:22:33:44:55:20", "192.168.1.30": "34:F7:16:00:00:30",
             "192.168.1.40": "A4:14:37:00:00:40", "192.168.1.50": "AA:BB:CC:00:00:50"},
        rtsp={"192.168.1.20": {"codigo": 401, "server": "Dahua Rtsp Server", "sin_clave": False}},
    )


def por_ip(dispositivos):
    return {d.ip: d for d in dispositivos}


def test_encuentra_los_equipos_de_video_y_ignora_un_host_que_solo_esta_en_arp():
    r = por_ip(escaneo.escanear("192.168.1.0/24", CAT, red_de_cinco()))

    assert sorted(r) == ["192.168.1.10", "192.168.1.20", "192.168.1.30", "192.168.1.40"]
    assert (r["192.168.1.10"].marca, r["192.168.1.10"].categoria, r["192.168.1.10"].modelo) == \
        ("Hikvision", "ptz", "DS-2DE4425IW-DE")
    assert r["192.168.1.20"].marca == "Dahua" and r["192.168.1.30"].marca == "Tapo"
    assert r["192.168.1.40"].categoria == "nvr" and r["192.168.1.10"].mac == "A4:14:37:00:00:10"


@pytest.mark.parametrize("rango", ["8.8.8.0/24", "192.168.0.0/16", "127.0.0.0/24", "abc", ""])
def test_un_rango_no_permitido_falla_antes_de_tocar_la_red(rango):
    red = red_de_cinco()

    with pytest.raises(RangoNoPermitido):
        escaneo.escanear(rango, CAT, red)

    assert red.llamadas == 0


def test_dos_respuestas_de_la_misma_ip_y_la_misma_mac_en_dos_ip_no_duplican():
    red = RedFalsa(
        descubiertos=[ws("192.168.1.10", "DS-2DE4425IW-DE"), ws("192.168.1.10", "DS-2DE4425IW-DE")],
        puertos={"192.168.1.10": [554, 8000], "192.168.1.11": [554, 8000]},
        arp={"192.168.1.10": "A4:14:37:00:00:10", "192.168.1.11": "A4:14:37:00:00:10"})

    r = escaneo.escanear("192.168.1.0/24", CAT, red)

    assert len(r) == 1 and r[0].ip == "192.168.1.10"


def test_cancelar_devuelve_lo_hecho_sin_lanzar_y_se_lo_pasa_al_barrido():
    red = red_de_cinco()

    r = escaneo.escanear("192.168.1.0/24", CAT, red, cancelar=lambda: True)

    assert isinstance(r, list) and red.cancelar_recibido() is True


def test_el_progreso_crece_y_termina_en_total_total():
    avances = []

    escaneo.escanear("192.168.1.0/24", CAT, red_de_cinco(), progreso=lambda hechos, total: avances.append((hechos, total)))

    assert avances and avances[-1][0] == avances[-1][1]
    assert [a[0] for a in avances] == sorted(a[0] for a in avances)


def test_una_fuente_que_falla_no_impide_el_resultado_y_queda_como_motivo():
    red = red_de_cinco()
    red.falla = {"ws"}

    r = por_ip(escaneo.escanear("192.168.1.0/24", CAT, red))

    assert "192.168.1.20" in r and "192.168.1.30" in r
    assert all("descubrimiento" in d.motivos for d in r.values())


def test_un_fallo_del_arp_deja_a_los_equipos_sin_mac_pero_los_encuentra():
    red = red_de_cinco()
    red.falla = {"arp"}

    r = por_ip(escaneo.escanear("192.168.1.0/24", CAT, red))

    assert r["192.168.1.20"].mac is None and all("arp" in d.motivos for d in r.values())


def test_mas_candidatos_que_el_maximo_se_recortan():
    puertos = {f"192.168.1.{i}": [554, 8000] for i in range(10, 30)}

    r = escaneo.escanear("192.168.1.0/24", CAT, RedFalsa(puertos=puertos), maximo=3)

    assert len(r) == 3 and [d.ip for d in r] == ["192.168.1.10", "192.168.1.11", "192.168.1.12"]


def test_si_onvif_responde_sin_clave_el_equipo_queda_con_acceso_completo():
    red = red_de_cinco()
    red.info = {"192.168.1.10": {"Manufacturer": "Hikvision", "Model": "DS-2DE4425IW-DE", "FirmwareVersion": "V5"}}

    r = por_ip(escaneo.escanear("192.168.1.0/24", CAT, red))

    assert r["192.168.1.10"].acceso == "completo" and r["192.168.1.40"].acceso == "sin_credenciales"


def test_el_escaneo_nunca_recibe_ni_usa_credenciales():
    red = red_de_cinco()
    escaneo.escanear("192.168.1.0/24", CAT, red)

    assert not {"usuario", "clave", "password", "credenciales"} & set(inspect.signature(escaneo.escanear).parameters)
    assert red.argumentos_info and all(len(a) == 2 and a[1].startswith("http://") for a in red.argumentos_info)


# ---------------- GetDeviceInformation sin credenciales ----------------

RESPUESTA_INFO = (
    '<?xml version="1.0"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
    'xmlns:t="http://www.onvif.org/ver10/device/wsdl"><s:Body><t:GetDeviceInformationResponse>'
    "<t:Manufacturer>Hikvision</t:Manufacturer><t:Model>DS-2CD2043G0-I</t:Model>"
    "<t:FirmwareVersion>V5.5.82</t:FirmwareVersion><t:SerialNumber>XYZ</t:SerialNumber>"
    "</t:GetDeviceInformationResponse></s:Body></s:Envelope>")


class RespuestaHttp:
    def __init__(self, estado=200, texto=RESPUESTA_INFO):
        self.status_code, self.content = estado, texto.encode("utf-8")


def info_con(respuesta, ip="192.168.1.10", xaddr="http://192.168.1.10/onvif/device_service"):
    llamadas = []

    def enviar(url, **k):
        llamadas.append((url, k))
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    return RedReal_info(ip, xaddr, enviar), llamadas


def RedReal_info(ip, xaddr, enviar):
    return escaneo.RedReal(enviar_http=enviar).onvif_info_sin_clave(ip, xaddr)


def test_onvif_sin_clave_lee_fabricante_modelo_y_firmware_pero_no_la_serie():
    info, llamadas = info_con(RespuestaHttp())

    assert info == {"Manufacturer": "Hikvision", "Model": "DS-2CD2043G0-I", "FirmwareVersion": "V5.5.82"}
    assert llamadas and "authorization" not in str(llamadas[0][1]).lower()


@pytest.mark.parametrize("respuesta", [
    RespuestaHttp(401, ""), RespuestaHttp(200, "no es xml"), RespuestaHttp(200, "<a>sin datos</a>"),
    RespuestaHttp(500, "<Fault>NotAuthorized</Fault>"), RespuestaHttp(200, "<!DOCTYPE x>" + RESPUESTA_INFO),
    RespuestaHttp(200, "<!ENTITY x 'y'>" + RESPUESTA_INFO), OSError("sin red"),
    RespuestaHttp(200, RESPUESTA_INFO + " " * 70000),
])
def test_onvif_sin_clave_devuelve_none_si_pide_autenticacion_o_la_respuesta_es_mala(respuesta):
    info, _ = info_con(respuesta)

    assert info is None


def test_onvif_sin_clave_no_llama_a_un_host_distinto_del_equipo_ni_a_uno_publico():
    for xaddr in ("http://192.168.1.99/onvif/device_service", "http://8.8.8.8/onvif/device_service", "ftp://192.168.1.10/x"):
        info, llamadas = info_con(RespuestaHttp(), xaddr=xaddr)
        assert info is None and llamadas == []
