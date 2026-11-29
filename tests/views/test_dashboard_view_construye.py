from PySide6.QtWidgets import QComboBox

from app.views.dashboard_view import DashboardView


def test_dashboard_view_se_construye_sin_camaras():
    """Con el PySide6 instalado (6.12.1) la vista no se construia: usaba un nombre de
    enum que ese PySide6 no tiene (AdjustToMinimumContentsLength)."""
    vista = DashboardView([])

    assert vista.combo_microfono.sizeAdjustPolicy() == QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon


def test_dashboard_view_se_construye_con_una_camara():
    camara = {"Zona": "Patio", "Nombre": "Camara Patio"}

    vista = DashboardView([camara])

    assert "Camara Patio" in vista.zona_frames        # cada camara es un recuadro con su nombre como llave


def test_set_deteccion_amenaza_marca_la_casilla_sin_emitir_la_senal():
    vista = DashboardView([])
    emitidas = []
    vista.deteccion_amenaza_alternada.connect(emitidas.append)
    assert vista.chk_amenaza.isChecked() is True

    vista.set_deteccion_amenaza(False)
    assert vista.chk_amenaza.isChecked() is False
    vista.set_deteccion_amenaza(True)
    assert vista.chk_amenaza.isChecked() is True

    assert emitidas == []


def test_dashboard_tiene_lo_escuchado_y_la_casilla_de_silencio():
    vista = DashboardView([])
    emitidas = []
    vista.voz_silenciada.connect(emitidas.append)

    vista.lbl_escucho.setText("Escuché: «hola»")
    vista.chk_silencio.setChecked(True)
    vista.chk_silencio.setChecked(False)

    assert vista.lbl_escucho.text() == "Escuché: «hola»"
    assert emitidas == [True, False]


def test_el_boton_de_calibracion_emite_la_senal_una_vez():
    vista = DashboardView([])
    solicitudes = []
    vista.calibracion_solicitada.connect(lambda: solicitudes.append(1))

    vista.btn_calibrar.click()

    assert solicitudes == [1] and vista.lbl_calibracion.text() == ""


def test_set_silencio_marca_la_casilla_sin_emitir_la_senal():
    vista = DashboardView([])
    emitidas = []
    vista.voz_silenciada.connect(emitidas.append)

    vista.set_silencio(True)
    assert vista.chk_silencio.isChecked() is True
    vista.set_silencio(False)
    assert vista.chk_silencio.isChecked() is False

    assert emitidas == []
