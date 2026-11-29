"""Radar, Tarea 10: Jarvis se adapta a lo que cada camara puede hacer (una fija no se mueve) sin romper las camaras de siempre."""
import json

import pytest
from PyQt6.QtCore import QObject, pyqtSignal

from app.controllers.entorno_monitoreo import EntornoMonitoreo
from conftest import CamaraFalsa

CAMARA = {"IdCamara": 1, "Zona": "Patio", "TipoConexion": "RTSP", "Marca": "Tapo", "UrlConexion": "rtsp://a:b@10.0.0.5/s"}


class HiloPtzFalso(QObject):
    resultado = pyqtSignal(bool, str)
    finished = pyqtSignal()
    creados = 0

    def __init__(self, url, marca, direccion, parent=None):
        super().__init__()
        HiloPtzFalso.creados += 1
        self.direccion = direccion

    def start(self):
        pass

    def deleteLater(self):
        pass


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    HiloPtzFalso.creados = 0
    monkeypatch.setattr("app.controllers.monitoreo_controller.MovimientoPTZThread", HiloPtzFalso)
    controlador, vista = construir_controlador()
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.zonas_por_nombre["Patio"] = {"IdZona": 1, "Nombre": "Patio"}      # Jarvis conoce la zona

    def con(**campos):
        controlador.camaras_por_zona["Patio"] = {**CAMARA, **campos}
        return controlador.entorno

    return type("Ctx", (), dict(c=controlador, v=vista, con=staticmethod(con)))


def caps(**k):
    base = {"ptz": False, "ptz_zoom": False, "canales": 1, "firmware": None, "hora_camara_utc": None, "perfiles": []}
    base.update(k)
    return json.dumps(base)


@pytest.mark.parametrize("campos", [
    {"Categoria": "fija"}, {"Categoria": "canal_dvr"}, {"Capacidades": caps(ptz=False)},
    {"Capacidades": caps(ptz=False), "Categoria": "camara"}, {"Capacidades": json.loads(caps(ptz=False))},
])
def test_una_camara_que_no_gira_responde_que_no_se_mueve_sin_lanzar_el_hilo(ctx, campos):
    e = ctx.con(**campos)

    assert e.mover("Patio", "derecha") == "La cámara de Patio no se mueve (es fija)."
    assert HiloPtzFalso.creados == 0 and ctx.c.hilo_ptz is None


@pytest.mark.parametrize("campos", [
    {"Capacidades": caps(ptz=True)}, {"Categoria": "ptz"},
    {},                                                       # camara anterior al radar: como siempre
    {"Capacidades": "{roto"}, {"Capacidades": "{}"}, {"Capacidades": None}, {"Categoria": None, "Acceso": None},
    {"Categoria": "camara"}, {"Categoria": "desconocida"}, {"Categoria": "nvr"},
    {"Capacidades": caps(ptz=True), "Categoria": "fija"},      # lo que la camara dijo con credenciales manda
])
def test_con_ptz_o_sin_datos_se_comporta_como_siempre(ctx, campos):
    e = ctx.con(**campos)

    texto = e.mover("Patio", "derecha")

    assert texto == "Moviendo camara de Patio hacia derecha..." and HiloPtzFalso.creados == 1


def test_una_camara_usb_sigue_diciendo_que_no_soporta_ptz(ctx):
    e = ctx.con(TipoConexion="USB", Categoria="fija")

    assert "no soporta movimiento PTZ" in e.mover("Patio", "derecha") or "no se mueve" in e.mover("Patio", "derecha")
    assert HiloPtzFalso.creados == 0


def test_una_zona_sin_camara_registrada_sigue_como_antes(ctx):
    ctx.c.camaras_por_zona.pop("Patio", None)

    assert ctx.c.entorno.mover("Patio", "derecha") == "Indique una zona valida para mover la camara"


def test_de_punta_a_punta_la_orden_de_voz_a_una_fija_dice_que_no_se_mueve(ctx):
    ctx.con(Categoria="fija")

    ctx.v.comando_manual_enviado.emit("mueve la cámara del patio a la derecha")

    assert any("no se mueve" in e for e in ctx.v.eventos) and HiloPtzFalso.creados == 0


def test_de_punta_a_punta_a_una_ptz_la_mueve(ctx):
    ctx.con(Capacidades=caps(ptz=True))

    ctx.v.comando_manual_enviado.emit("mueve la cámara del patio a la derecha")

    assert HiloPtzFalso.creados == 1
