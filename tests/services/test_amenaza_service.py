import queue

from app.services.amenaza_service import DetectorAmenazaThread, _filtrar_amenazas


def test_en_cooldown_bloquea_disparos_repetidos_misma_zona():
    detector = DetectorAmenazaThread()

    assert not detector._en_cooldown("Ingreso")
    detector._marcar_disparo("Ingreso")
    assert detector._en_cooldown("Ingreso")
    assert not detector._en_cooldown("Patio")


def test_alimentar_frame_descarta_el_mas_viejo_cuando_la_cola_esta_llena():
    detector = DetectorAmenazaThread()
    maxsize = detector._cola.maxsize

    for i in range(maxsize):
        detector.alimentar_frame("Ingreso", i)
    detector.alimentar_frame("Ingreso", "nuevo")

    vistos = [detector._cola.get_nowait() for _ in range(maxsize)]
    vistos_frames = [frame for _zona, frame in vistos]

    assert "nuevo" in vistos_frames
    assert len(vistos) == maxsize


def test_no_disponible_si_ultralytics_no_instalado(monkeypatch):
    monkeypatch.setattr("app.services.amenaza_service.DISPONIBLE", False)
    detector = DetectorAmenazaThread()
    mensajes = []
    detector.no_disponible.connect(mensajes.append)

    detector.run()

    assert len(mensajes) == 1


def test_filtrar_amenazas_descarta_clases_que_no_son_amenaza():
    """Regresion de C2 (revision final): el dataset trae clases como
    'person' que no deberian disparar una incidencia critica."""
    detecciones = [
        {"clase": "person", "confianza": 0.9, "caja": (0, 0, 1, 1)},
        {"clase": "pistol", "confianza": 0.8, "caja": (0, 0, 1, 1)},
    ]

    filtradas = _filtrar_amenazas(detecciones)

    assert filtradas == [{"clase": "pistol", "confianza": 0.8, "caja": (0, 0, 1, 1)}]


class _ModeloFalso:
    """Reemplaza YOLO(ruta) en los tests: simula la forma de un modelo
    ultralytics real (modelo(frame, ...) -> [resultado]) con cajas fijas."""

    names = {0: "person", 1: "pistol"}

    def __init__(self, cajas_por_llamada):
        self._cajas_por_llamada = iter(cajas_por_llamada)
        self.llamadas = 0

    def __call__(self, frame, conf=None, verbose=None):
        self.llamadas += 1
        cajas = next(self._cajas_por_llamada)
        if isinstance(cajas, Exception):
            raise cajas
        resultado = type("Resultado", (), {"boxes": cajas})()
        return [resultado]


class _CajaDetectada:
    """Imita una Boxes de ultralytics para UNA caja: int(caja.cls) y
    float(caja.conf) funcionan como con un tensor de un solo elemento;
    caja.xyxy[0] da la tupla de coordenadas."""

    def __init__(self, idx_clase, confianza, caja):
        self.cls = idx_clase
        self.conf = confianza
        self.xyxy = [caja]


def _detener_tras_una_vuelta(detector):
    def _marcar(*_a, **_k):
        detector._activo = False
    return _marcar


def test_run_emite_detecciones_actualizadas_siempre_y_amenaza_solo_fuera_de_cooldown(monkeypatch, tmp_path):
    pesos = tmp_path / "pesos.pt"
    pesos.write_bytes(b"x")
    monkeypatch.setattr("app.services.amenaza_service.RUTA_MODELO_AMENAZAS", str(pesos))

    caja_persona = [_CajaDetectada(0, 0.9, (0, 0, 1, 1))]
    caja_pistola = [_CajaDetectada(1, 0.8, (0, 0, 1, 1))]
    modelo_falso = _ModeloFalso([caja_persona, caja_pistola])

    detector = DetectorAmenazaThread(cargador_modelo=lambda ruta: modelo_falso)
    detector._cola.put(("Ingreso", "frame1"))
    detector._cola.put(("Ingreso", "frame2"))

    actualizaciones = []
    incidencias = []
    detector.detecciones_actualizadas.connect(lambda z, d: actualizaciones.append((z, d)))
    detector.amenaza_detectada.connect(lambda z, d: (incidencias.append((z, d)), _detener_tras_una_vuelta(detector)()))

    detector.run()

    # 2 inferencias -> 2 actualizaciones (persona filtrada queda lista vacia)
    assert actualizaciones == [("Ingreso", []), ("Ingreso", [{"clase": "pistol", "confianza": 0.8, "caja": (0, 0, 1, 1)}])]
    assert len(incidencias) == 1
    assert incidencias[0][1][0]["clase"] == "pistol"


def test_run_sigue_vivo_si_la_inferencia_de_un_frame_falla(monkeypatch, tmp_path):
    pesos = tmp_path / "pesos.pt"
    pesos.write_bytes(b"x")
    monkeypatch.setattr("app.services.amenaza_service.RUTA_MODELO_AMENAZAS", str(pesos))

    modelo_falso = _ModeloFalso([RuntimeError("fallo de inferencia"), []])
    detector = DetectorAmenazaThread(cargador_modelo=lambda ruta: modelo_falso)
    detector._cola.put(("Ingreso", "frame_malo"))
    detector._cola.put(("Ingreso", "frame_bueno"))

    actualizaciones = []
    detector.detecciones_actualizadas.connect(lambda z, d: (actualizaciones.append((z, d)), setattr(detector, "_activo", False)))

    detector.run()  # no debe lanzar, aunque el primer frame falle

    assert modelo_falso.llamadas == 2
    assert actualizaciones == [("Ingreso", [])]
