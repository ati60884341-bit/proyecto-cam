import numpy as np
from PyQt6.QtWidgets import QApplication

from conftest import CamaraFalsa


def test_camara_agregada_despues_del_detector_le_llega_el_frame_sin_excepcion(construir_controlador, capsys):
    """Regresion de C1 (revision final): frame_listo es pyqtSignal(object)
    (un solo argumento) pero el detector espera (zona, frame) -- conectar la
    señal directo al slot lanzaba TypeError en cada frame emitido, en
    silencio (PyQt lo manda a sys.excepthook, no a quien emite ni a quien
    escucha)."""
    controlador, _ = construir_controlador()
    camara = CamaraFalsa()
    controlador.hilos_camara["Ingreso"] = camara
    controlador._conectar_camara_al_detector("Ingreso", camara)

    recibidos = []
    controlador.detector_amenaza.alimentar_frame = lambda zona, frame: recibidos.append((zona, frame))

    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    camara.frame_listo.emit(frame)
    QApplication.processEvents()

    assert "TypeError" not in capsys.readouterr().err
    assert recibidos == [("Ingreso", frame)]


def test_apagar_deteccion_desconecta_la_camara_y_prender_de_nuevo_reconecta(construir_controlador):
    """Review Focus #4: apagar la casilla con camaras conectadas debe
    desconectar frame_listo del detector sin romper un reconectado
    posterior."""
    controlador, _ = construir_controlador()
    camara = CamaraFalsa()
    controlador.hilos_camara["Ingreso"] = camara
    controlador._conectar_camara_al_detector("Ingreso", camara)

    controlador._alternar_deteccion_amenaza(False)
    assert controlador.detector_amenaza is None

    frame_mientras_apagado = np.ones((2, 2, 3), dtype=np.uint8)
    camara.frame_listo.emit(frame_mientras_apagado)  # no debe romper nada aunque nadie escuche

    controlador._alternar_deteccion_amenaza(True)
    recibidos = []
    controlador.detector_amenaza.alimentar_frame = lambda zona, frame: recibidos.append((zona, frame))

    frame = np.zeros((2, 2, 3), dtype=np.uint8)
    camara.frame_listo.emit(frame)
    QApplication.processEvents()

    assert recibidos == [("Ingreso", frame)]
