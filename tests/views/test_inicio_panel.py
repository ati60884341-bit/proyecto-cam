from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.views.inicio_view import InicioView

QApplication.instance() or QApplication([])
CLAVES = ["dashboard", "incidencias", "evidencias", "turnos", "reportes", "jarvis"]
_VISTAS = []  # no se destruyen: ver test_main_window_barra


def _vista():
    vista = InicioView({"NombreCompleto": "Alejandro", "Rol": "Administrador"})
    _VISTAS.append(vista)
    return vista


def test_el_inicio_tiene_seis_tarjetas_con_icono_titulo_y_descripcion():
    vista = _vista()

    assert list(vista.tarjetas) == CLAVES
    for tarjeta in vista.tarjetas.values():
        assert tarjeta.lbl_titulo.text() and tarjeta.lbl_detalle.text()
        assert not tarjeta.icono.pixmap().isNull()


def test_pulsar_una_tarjeta_lleva_a_su_seccion():
    vista = _vista()
    destinos = []
    vista.ir_a.connect(destinos.append)

    for clave in CLAVES:
        QTest.mouseClick(vista.tarjetas[clave], Qt.MouseButton.LeftButton, pos=QPoint(5, 5))

    assert destinos == ["dashboard", "incidencias", "evidencias", "turnos", "reportes", "dashboard"]


def test_el_resumen_pone_camaras_en_linea_e_incidencias_de_hoy():
    vista = _vista()

    vista.set_resumen(9, 9, 3)

    assert vista.tarjetas["dashboard"].valor.text() == "9 de 9 en línea"
    assert vista.tarjetas["incidencias"].valor.text() == "3 hoy"


def test_si_el_conteo_de_incidencias_aun_no_llega_se_muestra_tal_cual():
    vista = _vista()

    vista.set_resumen(0, 0, "...")

    assert vista.tarjetas["incidencias"].valor.text() == "..."


def test_la_tarjeta_de_turnos_muestra_el_turno_abierto_o_que_no_hay():
    vista = _vista()

    vista.set_turno("Turno 02:14")
    assert vista.tarjetas["turnos"].valor.text() == "Turno 02:14"
    vista.set_turno(None)
    assert vista.tarjetas["turnos"].valor.text() == "Sin turno abierto"


def test_ya_no_hay_tarjeta_de_alertas_al_celular_ni_boton_aparte():
    vista = _vista()

    assert not hasattr(vista, "tarjeta_alertas") and not hasattr(vista, "btn_entrar")
