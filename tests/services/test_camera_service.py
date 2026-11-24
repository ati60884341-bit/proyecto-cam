import os

import numpy as np

from app.services.camera_service import CamaraThread


def test_exportar_evidencia_devuelve_rutas_foto_y_video(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.camera_service.EVIDENCIAS_DIR", str(tmp_path))
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")
    for _ in range(5):
        hilo._buffer.append(np.zeros((10, 10, 3), dtype=np.uint8))

    ruta_foto, ruta_video = hilo.exportar_evidencia("prueba")

    assert os.path.exists(ruta_foto)
    assert os.path.exists(ruta_video)


def test_exportar_evidencia_devuelve_none_sin_buffer():
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")

    assert hilo.exportar_evidencia("prueba") == (None, None)
