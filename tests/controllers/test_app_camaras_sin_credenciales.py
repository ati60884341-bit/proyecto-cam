"""Radar, Tarea 8 (Review Focus 4): una camara detectada SIN credenciales no arranca hilo ni aparece en el dashboard; una BD
sin el script 08 sigue arrancando como hoy."""
from test_app_cableado_fase2 import app  # noqa: F401  (el fixture `app` es el de la Fase 2)

from app.controllers.app_controller import AppController

USUARIO = {"IdUsuario": 1, "NombreCompleto": "Ana", "Rol": "Administrador"}

SIN_CREDENCIALES = {"IdCamara": 5, "IdZona": 3, "Zona": "Patio", "Nombre": "Imou", "Marca": "Imou", "TipoConexion": "RTSP",
                    "UrlConexion": None, "Estado": "Activa", "Modelo": None, "Categoria": "camara",
                    "Acceso": "sin_credenciales", "Capacidades": None}


def test_una_camara_sin_credenciales_no_entra_al_monitoreo_pero_si_a_la_pestana_camaras(monkeypatch, app):
    monkeypatch.setattr("app.models.camara_model.listar", lambda **k: [dict(SIN_CREDENCIALES)])

    otra = AppController(USUARIO)
    try:
        assert otra.monitoreo_controller.hilos_camara == {} and "Patio" not in otra.monitoreo_controller.camaras_por_zona
        assert otra.main_window.dashboard_view.zona_widget("Patio") is None
        assert otra.main_window.camaras_view.tabla.rowCount() == 1
        assert otra.main_window.camaras_view.tabla.item(0, 8).text() == "sin_credenciales"
    finally:
        otra.detener()


def test_las_filas_de_una_bd_sin_el_script_08_siguen_arrancando(monkeypatch, app):
    fila_vieja = {"IdCamara": 1, "IdZona": 3, "Zona": "Patio", "Nombre": "Cam", "Marca": "Tapo", "TipoConexion": "USB",
                  "UrlConexion": "0", "Estado": "Activa"}
    monkeypatch.setattr("app.models.camara_model.listar", lambda **k: [dict(fila_vieja)])
    monkeypatch.setattr("app.controllers.monitoreo_controller.CamaraThread", _HiloFalso)

    otra = AppController(USUARIO)
    try:
        assert "Patio" in otra.monitoreo_controller.camaras_por_zona
        assert otra.main_window.camaras_view.tabla.rowCount() == 1
    finally:
        otra.monitoreo_controller.hilos_camara.clear()
        otra.detener()


class _HiloFalso:
    def __init__(self, *a, **k):
        from PyQt6.QtCore import QObject, pyqtSignal

        class S(QObject):
            frame_listo = pyqtSignal(object)
            estado_cambiado = pyqtSignal(str)
            sabotaje_detectado = pyqtSignal(str, str, str)

        self._s = S()
        self.frame_listo, self.estado_cambiado, self.sabotaje_detectado = (
            self._s.frame_listo, self._s.estado_cambiado, self._s.sabotaje_detectado)

    def start(self):
        pass

    def detener(self):
        pass

    def wait(self, ms=0):
        return True
