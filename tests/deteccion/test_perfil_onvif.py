"""Radar, Tarea 6: el perfil ONVIF con las credenciales que ESCRIBE el usuario. La clave nunca sale en logs ni mensajes."""
import logging
from datetime import datetime

import pytest

from app.deteccion import perfil_onvif as po
from app.deteccion.perfil_onvif import (ErrorAutenticacion, ErrorPerfil, ErrorSinOnvif, enmascarar_url, perfilar,
                                        url_con_credenciales)

CLAVE = "ZZ-CLAVE-ZZ"


class ClienteFalso:
    def __init__(self, ip="192.168.1.10", puerto=80, usuario="admin", clave=CLAVE, *, servicios=("media", "events"),
                 nodos=(), fuentes=1, perfiles=None, uri="rtsp://192.168.1.10:554/Streaming/Channels/101",
                 info=None, hora=None, falla=None):
        self.args = (ip, puerto, usuario, clave)
        self._servicios, self._nodos, self._fuentes, self._uri = list(servicios), list(nodos), fuentes, uri
        self._perfiles = perfiles if perfiles is not None else [{"token": "p1", "nombre": "main", "ancho": 1920, "alto": 1080}]
        self._info = info or {"Manufacturer": "Hikvision", "Model": "DS-2DE4425IW-DE", "FirmwareVersion": "V5.5.800"}
        self._hora, self._falla = hora, falla

    def _revisar(self, donde):
        if self._falla and self._falla[0] == donde:
            raise self._falla[1]

    def info(self):
        self._revisar("info")
        return self._info

    def servicios(self):
        return self._servicios

    def perfiles(self):
        return self._perfiles

    def fuentes_video(self):
        return self._fuentes

    def stream_uri(self, token):
        return self._uri

    def nodos_ptz(self):
        return self._nodos

    def fecha_hora(self):
        if self._hora == "falla":
            raise RuntimeError("sin hora")
        return self._hora


def fabrica(**k):
    return lambda ip, puerto, usuario, clave: ClienteFalso(ip, puerto, usuario, clave, **k)


def prof(**k):
    return perfilar("192.168.1.10", 80, "admin", CLAVE, cliente_fabrica=fabrica(**k))


def test_una_camara_ptz_con_zoom_se_perfila_con_sus_capacidades():
    p = prof(servicios=("media", "ptz"), nodos=[{"pan_tilt": True, "zoom": True}], hora=datetime(2026, 11, 29, 12, 0, 0))

    c = p.capacidades
    assert (c.ptz, c.ptz_zoom, c.canales) == (True, True, 1)
    assert (p.marca, p.modelo, p.firmware) == ("Hikvision", "DS-2DE4425IW-DE", "V5.5.800")
    assert c.firmware == "V5.5.800" and c.hora_camara_utc == datetime(2026, 11, 29, 12, 0, 0)
    assert c.perfiles == [{"nombre": "main", "ancho": 1920, "alto": 1080}]


def test_una_camara_fija_no_tiene_ptz():
    assert prof().capacidades.ptz is False


def test_un_servicio_ptz_sin_movimiento_de_giro_no_cuenta_como_ptz():
    p = prof(servicios=("media", "ptz"), nodos=[{"pan_tilt": False, "zoom": True}])

    assert p.capacidades.ptz is False and p.capacidades.ptz_zoom is False


def test_un_nodo_con_giro_sin_zoom():
    c = prof(servicios=("ptz",), nodos=[{"pan_tilt": True, "zoom": False}]).capacidades

    assert (c.ptz, c.ptz_zoom) == (True, False)


def test_ocho_fuentes_de_video_son_ocho_canales_de_un_grabador():
    assert prof(fuentes=8).capacidades.canales == 8


def test_sin_ningun_perfil_de_video_es_un_error_claro():
    with pytest.raises(ErrorPerfil):
        prof(perfiles=[])


def test_la_url_rtsp_lleva_las_credenciales_citadas_y_el_host_escaneado():
    p = perfilar("192.168.1.10", 80, "ad min", "p@ss:/#?", cliente_fabrica=fabrica(uri="rtsp://0.0.0.0:554/x?a=1&b=2"))

    assert p.url_rtsp == "rtsp://ad%20min:p%40ss%3A%2F%23%3F@192.168.1.10:554/x?a=1&b=2"


def test_enmascarar_y_construir_la_url():
    assert enmascarar_url("rtsp://u:ZZ@10.0.0.5/x") == "rtsp://***:***@10.0.0.5/x"
    assert enmascarar_url("rtsp://10.0.0.5:554/x") == "rtsp://10.0.0.5:554/x"
    assert url_con_credenciales("rtsp://10.0.0.5/x", "a", "b") == "rtsp://a:b@10.0.0.5/x"
    assert url_con_credenciales("rtsp://viejo:clave@10.0.0.5/x", "a", "b") == "rtsp://a:b@10.0.0.5/x"


def test_un_error_de_autenticacion_se_propaga_sin_la_clave():
    with pytest.raises(ErrorAutenticacion) as e:
        prof(falla=("info", ErrorAutenticacion(f"rechazada {CLAVE}")))

    assert CLAVE not in str(e.value)


def test_onvif_apagado_y_otros_fallos_se_distinguen():
    with pytest.raises(ErrorSinOnvif):
        prof(falla=("info", ErrorSinOnvif("no hay servicio")))
    with pytest.raises(ErrorSinOnvif):
        prof(falla=("info", ConnectionRefusedError(f"rechazado {CLAVE}")))
    with pytest.raises(ErrorPerfil) as e:
        prof(falla=("info", TimeoutError(f"se acabo el tiempo {CLAVE}")))
    assert CLAVE not in str(e.value)
    with pytest.raises(ErrorPerfil) as e2:
        prof(falla=("info", ValueError(f"raro {CLAVE}")))
    assert CLAVE not in str(e2.value)


def test_modelo_y_firmware_hostiles_se_recortan_y_limpian():
    p = prof(info={"Manufacturer": "<b>X</b>", "Model": "M" * 5000 + "\x00", "FirmwareVersion": "\x1b[31mV1"})

    assert len(p.modelo) == 100 and "\x00" not in p.modelo and "\x1b" not in p.firmware and p.marca == "<b>X</b>"


def test_una_hora_que_falla_no_impide_el_perfil():
    assert prof(hora="falla").capacidades.hora_camara_utc is None


# ---------------- la clave no sale (Review Focus 1) ----------------

def test_la_clave_no_aparece_en_repr_str_dict_ni_logs(caplog):
    caplog.set_level(logging.DEBUG)
    p = prof(servicios=("ptz",), nodos=[{"pan_tilt": True, "zoom": True}])

    for texto in (repr(p), str(p), repr(p.capacidades), str(p.a_dict())):
        assert CLAVE not in texto
    assert CLAVE in p.url_rtsp                       # donde ya vive hoy (URL de la camara)
    assert CLAVE not in p.a_dict()["url_rtsp_enmascarada"] and CLAVE not in caplog.text


def test_el_perfil_tampoco_filtra_el_usuario_en_su_diccionario_publico():
    assert "admin" not in str(prof().a_dict())


# ---------------- el cliente real (sin hardware: se sustituye ONVIFCamera) ----------------

class _Servicio:
    def __init__(self, error=None):
        self.error = error

    def GetDeviceInformation(self):
        if self.error:
            raise self.error

        class R:
            Manufacturer, Model, FirmwareVersion = "Tapo", "C210", "1.3"
        return R()


class _CamaraFalsa:
    creada = []

    def __init__(self, ip, puerto, usuario, clave, error=None, **k):
        _CamaraFalsa.creada.append((ip, puerto, usuario, clave))
        self.devicemgmt = _Servicio(error)


def test_el_cliente_real_se_construye_con_onvifcamera_y_lee_la_informacion(monkeypatch):
    monkeypatch.setattr(po, "_camara_onvif", lambda: _CamaraFalsa)

    cliente = po.ClienteOnvifReal("192.168.1.30", 2020, "admin", CLAVE)

    assert _CamaraFalsa.creada[-1] == ("192.168.1.30", 2020, "admin", CLAVE)
    assert cliente.info() == {"Manufacturer": "Tapo", "Model": "C210", "FirmwareVersion": "1.3"}


@pytest.mark.parametrize("mensaje", ["Sender not Authorized", "NotAuthorized", "401 Unauthorized"])
def test_el_cliente_real_traduce_un_fallo_de_autenticacion(monkeypatch, mensaje):
    monkeypatch.setattr(po, "_camara_onvif", lambda: (lambda *a, **k: _CamaraFalsa(*a, error=Exception(mensaje))))
    cliente = po.ClienteOnvifReal("192.168.1.30", 80, "admin", CLAVE)

    with pytest.raises(ErrorAutenticacion):
        cliente.info()


def test_el_cliente_real_traduce_una_conexion_rechazada_a_sin_onvif(monkeypatch):
    monkeypatch.setattr(po, "_camara_onvif", lambda: (lambda *a, **k: _CamaraFalsa(*a, error=ConnectionRefusedError("x"))))
    cliente = po.ClienteOnvifReal("192.168.1.30", 80, "admin", CLAVE)

    with pytest.raises(ErrorSinOnvif):
        cliente.info()


def test_si_onvif_zeep_no_esta_instalado_es_un_error_de_perfil(monkeypatch):
    def sin_libreria():
        raise ImportError("onvif")

    monkeypatch.setattr(po, "_camara_onvif", sin_libreria)

    with pytest.raises(ErrorPerfil):
        po.ClienteOnvifReal("192.168.1.30", 80, "admin", CLAVE)


# ---------------- URL de un canal de un grabador ----------------

@pytest.mark.parametrize("url, n, esperado", [
    ("rtsp://u:p@10.0.0.5:554/Streaming/channels/101", 3, "rtsp://u:p@10.0.0.5:554/Streaming/channels/301"),
    ("rtsp://u:p@10.0.0.5:554/Streaming/Channels/101", 12, "rtsp://u:p@10.0.0.5:554/Streaming/Channels/1201"),
    ("rtsp://u:p@10.0.0.5:554/cam/realmonitor?channel=1&subtype=0", 5, "rtsp://u:p@10.0.0.5:554/cam/realmonitor?channel=5&subtype=0"),
    ("rtsp://u:p@10.0.0.5:554/stream1", 2, None), ("", 2, None), ("rtsp://u:p@10.0.0.5/cam/realmonitor?channel=1", 0, None),
])
def test_la_url_de_un_canal_se_deduce_solo_de_las_plantillas_documentadas(url, n, esperado):
    assert po.url_de_canal(url, n) == esperado


def test_el_cliente_real_pide_adjust_time_solo_cuando_se_le_indica(monkeypatch):
    kwargs = []
    monkeypatch.setattr(po, "_camara_onvif", lambda: (lambda *a, **k: kwargs.append(k) or _CamaraFalsa(*a)))

    po.ClienteOnvifReal("10.0.0.5", 80, "u", "p")
    po.ClienteOnvifReal("10.0.0.5", 80, "u", "p", ajustar_hora=True)

    assert not kwargs[0].get("adjust_time") and kwargs[1]["adjust_time"] is True
