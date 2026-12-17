import pytest

from app.views.UI.tarjeta_confirmacion import TarjetaConfirmacion
from app.views.main_window import MainWindow


def test_nace_oculta_y_mostrar_pone_el_texto_exacto():
    tarjeta = TarjetaConfirmacion()
    assert tarjeta.isHidden() is True

    tarjeta.mostrar("Apagar la detección de amenazas", 15)

    assert tarjeta.isHidden() is False
    assert tarjeta.lbl_texto.text() == "Apagar la detección de amenazas — ¿lo hago? (15 s)"


def test_actualizar_segundos_cambia_solo_el_numero_y_ocultar_la_oculta():
    tarjeta = TarjetaConfirmacion()
    tarjeta.mostrar("Apagar la detección de amenazas", 15)

    tarjeta.actualizar_segundos(7)
    assert tarjeta.lbl_texto.text() == "Apagar la detección de amenazas — ¿lo hago? (7 s)"

    tarjeta.ocultar()
    assert tarjeta.isHidden() is True


def test_los_botones_emiten_una_vez():
    tarjeta = TarjetaConfirmacion()
    aceptadas, canceladas = [], []
    tarjeta.aceptada.connect(lambda: aceptadas.append(1))
    tarjeta.cancelada.connect(lambda: canceladas.append(1))

    tarjeta.btn_aceptar.click()
    assert (len(aceptadas), len(canceladas)) == (1, 0)
    tarjeta.btn_cancelar.click()
    assert (len(aceptadas), len(canceladas)) == (1, 1)


def test_actualizar_segundos_sin_haber_mostrado_no_la_muestra():
    tarjeta = TarjetaConfirmacion()

    tarjeta.actualizar_segundos(5)

    assert tarjeta.isHidden() is True


@pytest.mark.parametrize("clave", ["dashboard", "incidencias", "evidencias", "turnos", "camaras", "telegram",
                                   "reportes"])
def test_la_tarjeta_es_visible_desde_cualquier_pantalla(clave):
    ventana = MainWindow({"NombreCompleto": "A", "Rol": "Administrador", "IdUsuario": 1}, [])
    assert ventana.tarjeta_confirmacion.isHidden() is True
    ventana.tarjeta_confirmacion.mostrar("x", 15)

    ventana.mostrar_seccion(clave)

    assert ventana.tarjeta_confirmacion.isHidden() is False
    capa = ventana.centralWidget().layout().itemAt(1).layout().itemAt(1).layout()  # tras la barra superior y el menu
    indices = {capa.itemAt(i).widget(): i for i in range(capa.count())}
    assert indices[ventana.tarjeta_confirmacion] < indices[ventana.stack]
