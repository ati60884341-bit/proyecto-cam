"""Radar, Tarea 9: el boton «Buscar camaras (Radar)» de la pestana Camaras y la apertura del radar (solo Administrador)."""
import pytest
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QMessageBox

from app.controllers import camara_controller as modulo
from app.controllers.camara_controller import CamaraController
from app.views.camaras_view import CamarasView


class DialogoFalso(QObject):
    cerrado = pyqtSignal()
    instancias = []

    def __init__(self, padre=None):
        super().__init__()
        self.vista = object()
        self.mostrado, self.cerrado_llamado = False, False
        DialogoFalso.instancias.append(self)

    def show(self):
        self.mostrado = True

    def close(self):
        self.cerrado_llamado = True
        self.cerrado.emit()


class RadarFalso:
    creados = []

    def __init__(self, vista, usuario, **k):
        self.vista, self.usuario, self.k, self.detenido = vista, usuario, k, False
        RadarFalso.creados.append(self)

    def detener(self):
        self.detenido = True


@pytest.fixture
def entorno(monkeypatch):
    DialogoFalso.instancias, RadarFalso.creados = [], []
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, titulo, texto, *a, **k: avisos.append((titulo, texto)))
    monkeypatch.setattr(modulo.zona_model, "listar", lambda: [])
    monkeypatch.setattr(modulo.camara_model, "listar", lambda **k: [])
    monkeypatch.setattr(modulo, "RadarDialog", DialogoFalso)
    monkeypatch.setattr(modulo, "RadarController", RadarFalso)
    agregadas, avisos_radar = [], []

    def construir(rol):
        vista = CamarasView()
        c = CamaraController(vista, {"IdUsuario": 1, "Rol": rol}, agregadas.append, lambda z: None,
                             on_aviso=avisos_radar.append)
        return vista, c

    return type("E", (), dict(avisos=avisos, agregadas=agregadas, avisos_radar=avisos_radar,
                              construir=staticmethod(construir)))


def test_el_boton_del_radar_existe_y_emite(entorno):
    vista, _ = entorno.construir("Administrador")
    emitidas = []
    vista.radar_solicitado.connect(lambda: emitidas.append(1))

    vista.btn_radar.click()

    assert emitidas == [1] and vista.btn_radar.text().startswith("Buscar cámaras")


def test_el_administrador_abre_el_radar_con_sus_callbacks(entorno):
    vista, c = entorno.construir("Administrador")

    vista.btn_radar.click()

    dialogo, radar = DialogoFalso.instancias[0], RadarFalso.creados[0]
    assert dialogo.mostrado is True and radar.vista is dialogo.vista and radar.usuario["Rol"] == "Administrador"
    radar.k["on_camara_agregada"]({"IdCamara": 1})
    radar.k["on_aviso"]("hola")
    assert entorno.agregadas == [{"IdCamara": 1}] and entorno.avisos_radar == ["hola"]
    assert radar.k["al_cambiar"] == c.cargar


def test_cerrar_el_dialogo_detiene_el_radar(entorno):
    vista, _ = entorno.construir("Administrador")
    vista.btn_radar.click()

    DialogoFalso.instancias[0].close()

    assert RadarFalso.creados[0].detenido is True


def test_abrir_otra_vez_con_el_radar_abierto_no_crea_otro(entorno):
    vista, _ = entorno.construir("Administrador")
    vista.btn_radar.click()
    vista.btn_radar.click()

    assert len(DialogoFalso.instancias) == 1


def test_se_puede_reabrir_tras_cerrarlo(entorno):
    vista, _ = entorno.construir("Administrador")
    vista.btn_radar.click()
    DialogoFalso.instancias[0].close()

    vista.btn_radar.click()

    assert len(DialogoFalso.instancias) == 2


def test_un_operador_no_ve_el_boton_y_si_abre_el_radar_por_codigo_se_le_niega(entorno):
    vista, c = entorno.construir("Operador")

    c.abrir_radar()

    assert vista.btn_radar.isHidden() is True and DialogoFalso.instancias == []
    assert entorno.avisos == [("Permiso denegado", "Solo un administrador puede buscar cámaras con el radar.")]


def test_cerrar_el_radar_de_la_sesion_lo_detiene(entorno):
    vista, c = entorno.construir("Administrador")
    vista.btn_radar.click()

    c.cerrar_radar()

    assert RadarFalso.creados[0].detenido is True and DialogoFalso.instancias[0].cerrado_llamado is True
    c.cerrar_radar()                                                 # sin radar abierto: no hace nada
