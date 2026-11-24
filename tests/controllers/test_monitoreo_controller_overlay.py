import time

import numpy as np

from app.controllers.monitoreo_controller import _dibujar_detecciones


def test_dibujar_detecciones_no_falla_y_conserva_tamano():
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    resultado = _dibujar_detecciones(frame, [{"clase": "cuchillo", "confianza": 0.8, "caja": (10, 10, 50, 50)}])

    assert resultado.shape == frame.shape


def test_on_frame_dibuja_solo_detecciones_recientes(construir_controlador, monkeypatch):
    controlador, _ = construir_controlador()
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


def test_on_detecciones_actualizadas_cachea_y_limpia_sin_cooldown(construir_controlador):
    """I1 (revision final): el recuadro se actualiza con CADA inferencia,
    no solo cuando se dispara una incidencia (eso lo filtra el cooldown,
    pero el recuadro no deberia depender de el)."""
    controlador, _ = construir_controlador()

    controlador._on_detecciones_actualizadas(
        "Ingreso", [{"clase": "pistola", "confianza": 0.9, "caja": (0, 0, 1, 1)}]
    )
    assert "Ingreso" in controlador._ultimas_detecciones

    controlador._on_detecciones_actualizadas("Ingreso", [])
    assert "Ingreso" not in controlador._ultimas_detecciones
