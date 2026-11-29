"""Lo que el radar descubrio de una camara (modelo, tipo, si gira) se guarda al agregarla desde «Usar en Camaras»,
para que Jarvis se adapte a ella."""
import json

import pytest
from PySide6.QtWidgets import QMessageBox

from app.controllers.camara_controller import CamaraController
from app.models import camara_model
from app.views.camaras_view import CamarasView

FICHA_PTZ = {"ip": "192.168.1.30", "mac": "AA:BB", "marca": "Hikvision", "marca_app": "Hikvision", "modelo": "DS-2DE",
             "firmware": "V5", "canales_detectados": 1, "categoria": "ptz", "acceso": "completo", "tiene_ptz": True,
             "usuario": "admin", "clave": "secreta"}


@pytest.fixture
def ctx(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    guardadas, agregadas = [], []
    monkeypatch.setattr(camara_model, "listar", lambda *a, **k: [])
    monkeypatch.setattr(camara_model, "crear", lambda *a, **k: 41)
    monkeypatch.setattr(camara_model, "guardar_ficha_radar", lambda *a: guardadas.append(a) or True)
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])
    monkeypatch.setattr("app.models.zona_model.obtener_o_crear", lambda nombre: {"IdZona": 3, "Nombre": nombre})
    monkeypatch.setattr("app.models.zona_alias_model.listar", lambda: [])
    vista = CamarasView()
    controlador = CamaraController(vista, {"Rol": "Administrador"}, agregadas.append, lambda *a: None)
    return type("Ctx", (), dict(v=vista, c=controlador, guardadas=guardadas, agregadas=agregadas))


def agregar(ctx, ficha):
    ctx.v.prellenar_desde_radar(ficha)
    ctx.v.campo_nombre.setText("Camara del patio")
    ctx.v._emitir_agregar()


def test_la_camara_agregada_desde_el_radar_guarda_su_ficha_y_la_lleva_al_monitoreo(ctx):
    agregar(ctx, FICHA_PTZ)

    (id_camara, ip, mac, modelo, firmware, categoria, acceso, capacidades), = ctx.guardadas
    assert (id_camara, ip, mac, modelo, categoria, acceso) == (41, "192.168.1.30", "AA:BB", "DS-2DE", "ptz", "completo")
    assert json.loads(capacidades)["ptz"] is True
    nueva = ctx.agregadas[0]
    assert nueva["Categoria"] == "ptz" and nueva["Modelo"] == "DS-2DE" and nueva["Acceso"] == "completo"


def test_la_clave_del_radar_nunca_se_guarda_en_la_ficha(ctx):
    agregar(ctx, FICHA_PTZ)

    assert "secreta" not in repr(ctx.guardadas) and "secreta" not in repr(ctx.agregadas[0].get("Capacidades"))


def test_una_ficha_sin_credenciales_no_inventa_capacidades(ctx):
    agregar(ctx, dict(FICHA_PTZ, acceso="sin_credenciales", modelo="Desconocido", categoria="camara", tiene_ptz=None))

    _, _, _, modelo, _, categoria, acceso, capacidades = ctx.guardadas[0][0], *ctx.guardadas[0][1:]
    assert modelo is None and capacidades is None and acceso == "sin_credenciales"


def test_si_se_cambia_la_ip_a_mano_la_ficha_del_radar_no_se_aplica(ctx):
    ctx.v.prellenar_desde_radar(FICHA_PTZ)
    ctx.v.campo_ip.setText("192.168.1.99")
    ctx.v.campo_nombre.setText("Otra")
    ctx.v._emitir_agregar()

    assert ctx.guardadas == []


def test_sin_radar_todo_sigue_como_siempre(ctx):
    ctx.v.campo_ip.setText("192.168.1.50")
    ctx.v.campo_url.setText("rtsp://admin:abc@192.168.1.50:554/stream1")
    ctx.v.campo_nombre.setText("Manual")
    ctx.v._emitir_agregar()

    assert ctx.guardadas == [] and len(ctx.agregadas) == 1 and "Categoria" not in ctx.agregadas[0]


def test_una_bd_sin_el_script_17_no_rompe_el_alta(monkeypatch):
    def execute(sql, params=(), return_id=False):
        raise Exception("Invalid column name 'Ip'")

    monkeypatch.setattr(camara_model, "execute", execute)

    assert camara_model.guardar_ficha_radar(1, "1.1.1.1", None, None, None, "fija", "completo", None) is False
