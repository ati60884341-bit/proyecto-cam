"""La camara que no ve nada se avisa en pantalla y en la bitacora, sin sirena ni incidencia."""
from PySide6.QtCore import QObject, Signal

from app.views.UI.zona_frame import ZonaFrame


def test_el_controlador_registra_el_aviso_y_la_tarjeta_lo_muestra(construir_controlador):
    controlador, vista = construir_controlador()
    tarjeta = ZonaFrame("Patio", "Cam-Patio")
    vista.zona_widget = lambda zona: tarjeta
    alarmas = []
    controlador._activar_alarma = lambda *a, **k: alarmas.append(1)

    controlador._on_sin_vision("Patio", True)

    assert any("Patio" in e and "no ve nada" in e for e in vista.eventos)
    assert "no ve nada" in tarjeta.estado_label.text()
    assert alarmas == [] and not controlador._zonas_en_sabotaje

    controlador._on_sin_vision("Patio", False)

    assert any("Patio" in e and "vuelve a ver" in e for e in vista.eventos)
    assert tarjeta.estado_label.text() == "Estado: en linea"


def test_una_zona_oculta_no_registra_el_aviso(construir_controlador):
    controlador, vista = construir_controlador()
    controlador._zonas_ocultas.add("Patio")

    controlador._on_sin_vision("Patio", True)

    assert vista.eventos == []
