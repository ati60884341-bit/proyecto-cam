import time

from PySide6.QtWidgets import QApplication

from app.views.login_view import LoginView


def _esperar(condicion, segundos=3):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite and not condicion():
        QApplication.processEvents()
        time.sleep(0.01)
    return condicion()


def test_nace_en_carga_sin_formulario_ni_boton():
    vista = LoginView(espera_minima_ms=0)

    assert vista.contenedor_tarjeta.isHidden() is True
    assert vista.accion.currentIndex() == 0


def test_al_estar_listo_aparece_el_boton_iniciar_sesion_y_el_formulario_sigue_oculto():
    vista = LoginView(espera_minima_ms=0)

    vista.listo()

    assert _esperar(lambda: vista.accion.currentIndex() == 1)
    assert vista.btn_iniciar.text() == "Iniciar sesión"
    assert vista.contenedor_tarjeta.isHidden() is True


def test_pulsar_iniciar_sesion_muestra_el_formulario_y_el_login_sigue_funcionando():
    vista = LoginView(espera_minima_ms=0)
    vista.listo()
    _esperar(lambda: vista.accion.currentIndex() == 1)
    intentos = []
    vista.intento_login.connect(lambda usuario, clave: intentos.append((usuario, clave)))

    vista.btn_iniciar.click()

    assert vista.contenedor_tarjeta.isHidden() is False
    vista.campo_usuario.setText("admin")
    vista.campo_clave.setText("123456")
    vista.btn_ingresar.click()
    assert intentos == [("admin", "123456")]


def test_el_boton_respeta_la_espera_minima():
    vista = LoginView(espera_minima_ms=400)

    vista.listo()
    QApplication.processEvents()

    assert vista.accion.currentIndex() == 0
    assert _esperar(lambda: vista.accion.currentIndex() == 1)
