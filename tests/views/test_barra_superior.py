from datetime import datetime, timedelta

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication

from app.views.UI.barra_superior import BarraSuperior, texto_turno

QApplication.instance() or QApplication([])
USUARIO = {"NombreCompleto": "Alejandro Rioja", "Rol": "Administrador"}


def test_el_turno_se_muestra_como_horas_y_minutos():
    ahora = datetime(2026, 12, 17, 21, 40)
    assert texto_turno(ahora - timedelta(hours=2, minutes=14, seconds=50), ahora) == "Turno 02:14"
    assert texto_turno(ahora - timedelta(minutes=5), ahora) == "Turno 00:05"


def test_sin_turno_abierto_no_hay_texto():
    assert texto_turno(None, datetime(2026, 12, 17, 21, 40)) is None


def test_el_chip_de_cuenta_muestra_nombre_y_rol():
    barra = BarraSuperior(USUARIO)
    assert "Alejandro Rioja" in barra.chip_usuario.text() and "Administrador" in barra.chip_usuario.text()


def test_cerrar_sesion_esta_en_el_menu_de_la_cuenta_y_avisa_al_activarse():
    barra = BarraSuperior(USUARIO)
    avisos = []
    barra.accion_salir.triggered.connect(lambda: avisos.append(True))

    assert isinstance(barra.accion_salir, QAction) and barra.accion_salir.text() == "Cerrar sesión"
    assert barra.accion_salir in barra.chip_usuario.menu().actions()
    barra.accion_salir.trigger()

    assert avisos == [True]


def test_las_camaras_en_linea_cambian_de_texto_y_de_estado():
    barra = BarraSuperior(USUARIO)

    barra.set_camaras(9, 9)
    assert barra.lbl_camaras.text() == "9 de 9 en línea" and barra.estado_camaras == "ok"
    barra.set_camaras(7, 9)
    assert barra.lbl_camaras.text() == "7 de 9 en línea" and barra.estado_camaras == "parcial"
    barra.set_camaras(0, 9)
    assert barra.estado_camaras == "sin_senal"
    barra.set_camaras(0, 0)
    assert barra.lbl_camaras.text() == "Sin cámaras" and barra.estado_camaras == "sin_senal"


def test_el_turno_aparece_solo_si_hay_uno_abierto():
    barra = BarraSuperior(USUARIO)
    assert barra.chip_turno.isHidden()

    barra.set_turno("Turno 02:14")
    assert not barra.chip_turno.isHidden() and barra.lbl_turno.text() == "Turno 02:14"
    barra.set_turno(None)
    assert barra.chip_turno.isHidden()
