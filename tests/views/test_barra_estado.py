from PySide6.QtWidgets import QApplication

from app.views.UI.barra_estado import BarraEstado
from app.views.main_window import MainWindow

QApplication.instance() or QApplication([])
USUARIO = {"NombreCompleto": "Alejandro Rioja", "Rol": "Administrador", "IdUsuario": 1}
_VENTANAS = []  # no se destruyen: ver test_main_window_barra


def _barra():
    barra = BarraEstado()
    _VENTANAS.append(barra)
    return barra


def _ventana():
    ventana = MainWindow(USUARIO, [])
    _VENTANAS.append(ventana)
    return ventana


def test_sin_alarma_el_boton_esta_apagado_y_el_estado_es_tranquilo():
    barra = _barra()

    assert not barra.btn_silenciar.isEnabled() and barra.btn_silenciar.text() == "Silenciar alarma"
    assert barra.lbl_estado.text() == "Todo en orden"


def test_con_alarma_el_boton_se_enciende_y_dice_que_camara_es():
    barra = _barra()

    barra.set_alarma(True, ["Patio", "Bodega"])

    assert barra.btn_silenciar.isEnabled()
    assert barra.btn_silenciar.text() == "SILENCIAR ALARMA - camara tapada: Patio, Bodega"
    assert "Patio" in barra.lbl_estado.text()


def test_al_apagarse_la_alarma_vuelve_a_lo_tranquilo():
    barra = _barra()
    barra.set_alarma(True, ["Patio"])

    barra.set_alarma(False)

    assert not barra.btn_silenciar.isEnabled() and barra.lbl_estado.text() == "Todo en orden"


def test_pulsar_el_boton_avisa_para_silenciar():
    barra = _barra()
    barra.set_alarma(True, ["Patio"])
    avisos = []
    barra.silenciar.connect(lambda: avisos.append(True))

    barra.btn_silenciar.click()

    assert avisos == [True]


def test_el_estado_de_jarvis_se_dice_en_palabras():
    barra = _barra()

    for estado, texto in [("reposo", "en reposo"), ("escuchando", "escuchando"), ("pensando", "pensando"),
                          ("hablando", "hablando"), ("apagado", "apagado")]:
        barra.set_jarvis(estado)
        assert barra.lbl_jarvis.text() == f"Jarvis: {texto}"


def test_la_ventana_tiene_la_barra_de_estado_abajo_en_todas_las_pantallas():
    ventana = _ventana()
    capa = ventana.centralWidget().layout()

    assert capa.itemAt(capa.count() - 1).widget() is ventana.barra_estado
    ventana.mostrar_seccion("incidencias")
    assert not ventana.barra_estado.isHidden()


def test_la_alarma_del_centro_de_monitoreo_llega_a_la_barra_y_silenciar_vuelve_al_controlador():
    ventana = _ventana()
    avisos = []
    ventana.dashboard_view.alarma_silenciada.connect(lambda: avisos.append(True))

    ventana.dashboard_view.set_alarma_sonando(True, ["Patio"])
    assert ventana.barra_estado.btn_silenciar.isEnabled()
    ventana.barra_estado.btn_silenciar.click()
    ventana.dashboard_view.set_alarma_sonando(False)

    assert avisos == [True] and not ventana.barra_estado.btn_silenciar.isEnabled()


def test_el_estado_de_jarvis_del_centro_de_monitoreo_llega_a_la_barra():
    ventana = _ventana()

    ventana.dashboard_view.set_estado_jarvis("pensando")

    assert ventana.barra_estado.lbl_jarvis.text() == "Jarvis: pensando"
