from app.services.amenaza_service import DetectorAmenazaThread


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
