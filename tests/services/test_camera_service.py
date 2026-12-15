import os

import cv2
import numpy as np

from app.services.camera_service import CamaraThread


def test_exportar_evidencia_devuelve_rutas_foto_y_video(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.camera_service.EVIDENCIAS_DIR", str(tmp_path))
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")
    for _ in range(5):                       # el buffer guarda cuadros JPG (ocupan menos memoria), como el real
        hilo._buffer.append(cv2.imencode(".jpg", np.zeros((10, 10, 3), dtype=np.uint8))[1])

    ruta_foto, ruta_video = hilo.exportar_evidencia("prueba")

    assert os.path.exists(ruta_foto)
    assert os.path.exists(ruta_video)


def test_exportar_evidencia_devuelve_none_sin_buffer():
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")

    assert hilo.exportar_evidencia("prueba") == (None, None)


def test_poner_ganancia_no_muere_si_el_driver_lanza_cv2_error():
    class CapturaQueLanza:
        def set(self, prop, valor):
            raise cv2.error("driver")

    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")

    assert hilo._poner_ganancia(CapturaQueLanza(), 10) is False


class CapturaFalsa:
    def __init__(self, ganancia):
        self.ganancia, self.puestos = ganancia, []

    def get(self, prop):
        return self.ganancia if prop == cv2.CAP_PROP_GAIN else 0.0

    def set(self, prop, valor):
        self.puestos.append((prop, valor))
        return True


def test_webcam_sin_control_de_ganancia_conserva_la_exposicion_automatica():
    """Sin ganancia, en un cuarto oscuro solo se podia alargar la exposicion (1/8 s): imagen oscura y ~8 cuadros/s, y si la app
    moria la camara quedaba en manual y negra. La exposicion automatica de la camara rinde mejor y no queda trabada."""
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")
    captura = CapturaFalsa(ganancia=-1.0)

    hilo._iniciar_exposicion_webcam(captura)
    hilo._ajustar_exposicion_webcam(captura, np.zeros((64, 64, 3), dtype=np.uint8))       # cuadro oscuro: antes tocaba la exposicion

    assert captura.puestos == []


def test_webcam_con_control_de_ganancia_sigue_en_exposicion_manual():
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")
    captura = CapturaFalsa(ganancia=40.0)

    hilo._iniciar_exposicion_webcam(captura)

    assert (cv2.CAP_PROP_AUTO_EXPOSURE, 0.25) in captura.puestos
    assert any(prop == cv2.CAP_PROP_EXPOSURE for prop, _ in captura.puestos)
