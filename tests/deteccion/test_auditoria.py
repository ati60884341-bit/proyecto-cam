"""Radar Fase 2A: auditoria pasiva. Red simulada: ni un paquete real, y nunca una clave."""
import re

import pytest

from app.deteccion import auditoria
from app.deteccion.red import RangoNoPermitido

IP = "192.168.1.30"


class RedFalsa:
    def __init__(self, abiertos=(), rtsp=None, http=None, onvif=None):
        self.abiertos, self._rtsp, self._http, self._onvif = list(abiertos), rtsp, http, onvif
        self.llamadas = []

    def barrer(self, hosts, puertos, cancelar, progreso):
        self.llamadas.append(("barrer", list(hosts), list(puertos)))
        return {hosts[0]: sorted(self.abiertos)} if self.abiertos else {}

    def rtsp(self, ip, puerto):
        self.llamadas.append(("rtsp", ip, puerto))
        return self._rtsp

    def http(self, ip, puerto):
        self.llamadas.append(("http", ip, puerto))
        return self._http

    def onvif_info_sin_clave(self, ip, xaddr):
        self.llamadas.append(("onvif", ip, xaddr))
        return self._onvif


def codigos(hallazgos):
    return {h.codigo: h.gravedad for h in hallazgos}


def test_rtsp_que_entrega_video_sin_clave_es_gravedad_alta():
    red = RedFalsa([554], rtsp={"codigo": 200, "server": "x", "sin_clave": True})

    assert codigos(auditoria.auditar(IP, red=red)) == {"rtsp_sin_clave": "alta"}


def test_telnet_abierto_es_gravedad_alta():
    assert codigos(auditoria.auditar(IP, red=RedFalsa([23, 443]))) == {"telnet_abierto": "alta"}


def test_ftp_abierto_es_gravedad_media():
    assert codigos(auditoria.auditar(IP, red=RedFalsa([21, 443]))) == {"ftp_abierto": "media"}


def test_administracion_web_solo_por_http_es_gravedad_baja():
    red = RedFalsa([80], http={"codigo": 200, "server": "x", "titulo": "", "www_authenticate": ""})

    assert codigos(auditoria.auditar(IP, red=red)) == {"web_solo_http": "baja"}


def test_web_con_https_disponible_no_es_hallazgo():
    red = RedFalsa([80, 443], http={"codigo": 200, "server": "x", "titulo": "", "www_authenticate": ""})

    assert auditoria.auditar(IP, red=red) == []


def test_onvif_que_responde_sin_clave_es_informativo_solo_si_se_conoce_su_puerto():
    red = RedFalsa([443], onvif={"Manufacturer": "X", "Model": "Y"})

    assert codigos(auditoria.auditar(IP, puerto_onvif=2020, red=red)) == {"onvif_sin_clave": "info"}
    assert ("onvif", IP, f"http://{IP}:2020/onvif/device_service") in red.llamadas
    assert auditoria.auditar(IP, red=RedFalsa([443], onvif={"Manufacturer": "X"})) == []


def test_equipo_limpio_no_devuelve_hallazgos():
    red = RedFalsa([443, 554], rtsp={"codigo": 401, "server": "x", "sin_clave": False})

    assert auditoria.auditar(IP, puerto_onvif=80, red=red) == []


def test_solo_barre_los_puertos_de_la_auditoria_y_esa_ip():
    red = RedFalsa()

    auditoria.auditar(IP, red=red)

    assert red.llamadas[0] == ("barrer", [IP], [21, 23, 80, 443, 554, 8080, 8443])


def test_una_ip_publica_se_rechaza_antes_de_tocar_la_red():
    red = RedFalsa()

    with pytest.raises(RangoNoPermitido):
        auditoria.auditar("8.8.8.8", red=red)

    assert red.llamadas == []


def test_un_banner_hostil_no_llega_a_ningun_campo_del_hallazgo():
    hostil = chr(27) + "[31m<script>alert(1)</script>"
    red = RedFalsa([554], rtsp={"codigo": 200, "server": hostil, "sin_clave": True})

    for hallazgo in auditoria.auditar(IP, red=red):
        for texto in hallazgo.a_dict().values():
            assert not re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", texto) and "script" not in texto


def test_nunca_se_envia_una_clave_solo_ip_puerto_y_direccion_del_equipo():
    red = RedFalsa([554, 80], rtsp={"codigo": 200, "server": "x", "sin_clave": True},
                   http={"codigo": 200, "server": "x", "titulo": "", "www_authenticate": ""}, onvif={"Model": "Y"})

    auditoria.auditar(IP, puerto_onvif=80, red=red)

    for llamada in red.llamadas:
        assert all(not isinstance(a, str) or "@" not in a for a in llamada)
