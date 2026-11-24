from conftest import CamaraFalsa


def test_on_amenaza_detectada_crea_incidencia_y_evidencia_foto_video(construir_controlador, monkeypatch, tmp_path):
    controlador, _ = construir_controlador()
    controlador.zonas_por_nombre = {"Ingreso": {"IdZona": 1}}
    foto = tmp_path / "f.jpg"; foto.write_bytes(b"x")
    video = tmp_path / "v.avi"; video.write_bytes(b"x")
    controlador.hilos_camara = {
        "Ingreso": CamaraFalsa(exportar_evidencia=lambda prefijo: (str(foto), str(video)))
    }

    llamadas_incidencia = []
    monkeypatch.setattr("app.models.incidencia_model.crear",
                         lambda *a, **k: llamadas_incidencia.append((a, k)) or 99)
    llamadas_evidencia = []
    monkeypatch.setattr("app.models.evidencia_model.crear",
                         lambda *a, **k: llamadas_evidencia.append((a, k)) or 1)
    monkeypatch.setattr("app.services.hash_service.firmar_archivo", lambda ruta: "hash")
    monkeypatch.setattr("app.services.telegram_service.enviar_foto_async", lambda *a, **k: None)

    controlador._on_amenaza_detectada("Ingreso", [{"clase": "pistola", "confianza": 0.9, "caja": (1, 2, 3, 4)}])

    assert llamadas_incidencia[0][0][1] == "Amenaza"
    assert llamadas_incidencia[0][1]["severidad"] == "Critica"
    assert len(llamadas_evidencia) == 2  # Foto + Video


def test_detector_amenaza_arranca_por_defecto_y_se_puede_apagar(construir_controlador):
    controlador, _ = construir_controlador()

    assert controlador.detector_amenaza is not None
    instancia = controlador.detector_amenaza
    controlador._alternar_deteccion_amenaza(False)
    assert controlador.detector_amenaza is None
    assert instancia.detenido
