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
