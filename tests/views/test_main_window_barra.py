from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from app.controllers.app_controller import actualizar_barra
from app.views.main_window import GRUPOS_MENU, MainWindow

app = QApplication.instance() or QApplication([])
USUARIO = {"NombreCompleto": "Alejandro Rioja", "Rol": "Administrador", "IdUsuario": 1}


def test_el_menu_esta_en_tres_grupos_con_las_secciones_en_su_sitio():
    assert [(titulo, claves) for titulo, claves in GRUPOS_MENU] == [
        ("VIGILAR", ["inicio", "dashboard", "mapa", "radar"]),
        ("REGISTRO", ["incidencias", "evidencias", "turnos", "reportes", "busqueda"]),
        ("CONFIGURAR", ["camaras", "dvr", "telegram", "manuales"]),
    ]


def test_todas_las_secciones_siguen_teniendo_su_boton_y_los_titulos_estan_en_la_barra():
    ventana = MainWindow(USUARIO, [])

    assert set(ventana.botones) == {c for _, claves in GRUPOS_MENU for c in claves}
    titulos = [e.text() for e in ventana.barra_lateral.findChildren(QLabel) if e.objectName() == "navGrupo"]
    assert titulos == ["VIGILAR", "REGISTRO", "CONFIGURAR"]


def test_la_barra_lateral_se_ve_tambien_en_inicio():
    ventana = MainWindow(USUARIO, [])

    assert ventana._seccion_actual == "inicio" and not ventana.barra_lateral.isHidden()
    ventana.mostrar_seccion("incidencias")
    assert not ventana.barra_lateral.isHidden()
    ventana.mostrar_seccion("inicio")
    assert not ventana.barra_lateral.isHidden()


def test_la_cuenta_y_cerrar_sesion_estan_en_la_barra_superior_y_no_en_el_menu():
    ventana = MainWindow(USUARIO, [])

    assert "Alejandro Rioja" in ventana.barra_superior.chip_usuario.text()
    assert ventana.accion_salir is ventana.barra_superior.accion_salir
    assert not ventana.barra_lateral.findChildren(QLabel, "lblUsuario")


_VENTANAS = []  # se guardan: destruir un MainWindow en plena suite aborta Qt si otros tests dejaron animaciones vivas


@pytest.fixture(autouse=True)
def _conservar_ventanas(monkeypatch):
    original = MainWindow.__init__

    def init(self, *a, **k):
        original(self, *a, **k)
        _VENTANAS.append(self)

    monkeypatch.setattr(MainWindow, "__init__", init)


class _Monitoreo:
    def resumen_camaras(self):
        return 3, 4


class _Turnos:
    def __init__(self, inicio):
        self.fecha_inicio_actual = inicio


def test_la_barra_se_actualiza_con_las_camaras_y_el_turno_en_curso():
    ventana = MainWindow(USUARIO, [])
    ahora = datetime(2026, 12, 17, 21, 40)

    actualizar_barra(ventana.barra_superior, _Monitoreo(), _Turnos(ahora - timedelta(hours=2, minutes=5)), ahora)

    assert ventana.barra_superior.lbl_camaras.text() == "3 de 4 en línea"
    assert ventana.barra_superior.lbl_turno.text() == "Turno 02:05"


def test_sin_turno_la_barra_no_muestra_el_chip_de_turno():
    ventana = MainWindow(USUARIO, [])
    actualizar_barra(ventana.barra_superior, _Monitoreo(), _Turnos(None), datetime(2026, 12, 17, 21, 40))
    assert ventana.barra_superior.chip_turno.isHidden()
