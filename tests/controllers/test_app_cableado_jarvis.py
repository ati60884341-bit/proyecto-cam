"""Integracion: la ventana principal REAL y el controlador de monitoreo armado como lo arma AppController, con
los hilos, el audio, la red y la BD reemplazados por falsos. Es la prueba de que las piezas estan cableadas entre si."""
import pytest
from PySide6.QtWidgets import QApplication

from app.controllers.app_controller import crear_controlador_de_monitoreo
from app.jarvis.nucleo import MENSAJE_PROHIBIDA
from app.views.main_window import MainWindow
from conftest import AsistenteFalso, AsistenteVozFalso, DetectorAmenazaFalso, GestorDeVozFalso


@pytest.fixture
def armado(monkeypatch):
    modulo = "app.controllers.monitoreo_controller"
    monkeypatch.setattr(f"{modulo}.DetectorAmenazaThread", DetectorAmenazaFalso)
    monkeypatch.setattr(f"{modulo}.AsistenteThread", AsistenteFalso)
    monkeypatch.setattr(f"{modulo}.AsistenteVozThread", AsistenteVozFalso)
    monkeypatch.setattr(f"{modulo}.GestorDeVoz", GestorDeVozFalso)
    monkeypatch.setattr(f"{modulo}.iniciar_calentamiento", lambda *a, **k: None)
    monkeypatch.setattr(f"{modulo}.cargar_alias", lambda *a, **k: [])
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [{"Nombre": "Patio", "IdZona": 3}])
    auditoria = []
    monkeypatch.setattr(
        f"{modulo}.comando_model.registrar",
        lambda id_usuario, comando, resultado, origen=None, confirmada_por=None: auditoria.append(
            (comando, origen, confirmada_por)))
    DetectorAmenazaFalso.instancias = []
    AsistenteFalso.instancias = []
    ventana = MainWindow({"NombreCompleto": "A", "Rol": "Administrador", "IdUsuario": 1}, [])
    controlador = crear_controlador_de_monitoreo(ventana, {"IdUsuario": 1}, [], lambda: None)
    QApplication.processEvents()          # el arranque del detector esta diferido con un QTimer
    yield type("Armado", (), dict(w=ventana, c=controlador, auditoria=auditoria))
    controlador.detener()
    QApplication.processEvents()


def _escribir(armado, texto):
    armado.w.dashboard_view.comando_manual_enviado.emit(texto)


def test_apagar_la_deteccion_de_amenazas_se_confirma_con_el_boton_de_la_tarjeta_real(armado):
    assert armado.c.deteccion_amenaza_activa is True

    _escribir(armado, "apaga la detección de amenazas")
    assert armado.w.tarjeta_confirmacion.isHidden() is False
    assert armado.c.deteccion_amenaza_activa is True

    armado.w.tarjeta_confirmacion.btn_aceptar.click()

    assert armado.c.deteccion_amenaza_activa is False
    assert armado.w.tarjeta_confirmacion.isHidden() is True
    assert armado.w.dashboard_view.chk_amenaza.isChecked() is False
    assert armado.auditoria[-1][1:] == ("boton", "boton")


def test_cancelar_con_el_boton_deja_la_deteccion_encendida(armado):
    _escribir(armado, "apaga la detección de amenazas")

    armado.w.tarjeta_confirmacion.btn_cancelar.click()

    assert armado.c.deteccion_amenaza_activa is True
    assert armado.w.tarjeta_confirmacion.isHidden() is True


def test_la_tarjeta_se_ve_desde_otra_pantalla_y_vista_general_vuelve_al_dashboard(armado):
    armado.w.mostrar_seccion("incidencias")
    _escribir(armado, "apaga la detección de amenazas")
    assert armado.w.tarjeta_confirmacion.isHidden() is False
    armado.w.tarjeta_confirmacion.btn_cancelar.click()

    _escribir(armado, "vista general")

    assert armado.w.stack.currentWidget() is armado.w.dashboard_view


def test_una_orden_prohibida_no_toca_nada_y_queda_en_la_bitacora(armado):
    _escribir(armado, "elimina las evidencias del patio")

    assert MENSAJE_PROHIBIDA in armado.w.dashboard_view.texto_log.toPlainText()
    assert armado.c.deteccion_amenaza_activa is True and AsistenteFalso.instancias == []


def test_detener_deja_los_temporizadores_parados(armado):
    _escribir(armado, "apaga la detección de amenazas")

    armado.c.detener()

    assert armado.c._timer_confirmacion.isActive() is False
