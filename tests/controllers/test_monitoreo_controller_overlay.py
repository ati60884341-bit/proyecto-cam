import time

import numpy as np

from app.controllers.monitoreo_controller import MonitoreoController, _dibujar_detecciones
from tests.controllers.test_monitoreo_controller_amenaza import _DetectorAmenazaFalso, _VistaFalsa


def test_dibujar_detecciones_no_falla_y_conserva_tamano():
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    resultado = _dibujar_detecciones(frame, [{"clase": "cuchillo", "confianza": 0.8, "caja": (10, 10, 50, 50)}])

    assert resultado.shape == frame.shape


def test_on_frame_dibuja_solo_detecciones_recientes(monkeypatch):
    monkeypatch.setattr("app.controllers.monitoreo_controller.DetectorAmenazaThread", _DetectorAmenazaFalso)
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])  # __init__ llama esto; evita tocar la BD real

    vista = _VistaFalsa()
    controlador = MonitoreoController(vista, {"IdUsuario": 1}, [], lambda: None)
    llamadas = []
    monkeypatch.setattr("app.controllers.monitoreo_controller._dibujar_detecciones",
                         lambda frame, d: llamadas.append(d) or frame)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)

    controlador._ultimas_detecciones["Ingreso"] = (
        time.time(), [{"clase": "pistola", "confianza": 0.9, "caja": (0, 0, 1, 1)}]
    )
    controlador._on_frame("Ingreso", frame)
    assert len(llamadas) == 1

    controlador._ultimas_detecciones["Ingreso"] = (
        time.time() - 5, [{"clase": "pistola", "confianza": 0.9, "caja": (0, 0, 1, 1)}]
    )
    controlador._on_frame("Ingreso", frame)
    assert len(llamadas) == 1  # vencida: no se vuelve a llamar
