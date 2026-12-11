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


# ---------------- menores 1C: la carrera del arranque diferido del detector ----------------

import pytest as _pytest

from conftest import DetectorAmenazaFalso as _Detector


@_pytest.fixture
def arranque_diferido(construir_controlador, monkeypatch):
    """Controlador cuyo arranque del detector (QTimer.singleShot) aun NO se ejecuto."""
    diferidos = []
    _Detector.instancias = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.QTimer.singleShot", lambda ms, f: diferidos.append(f))
    controlador, vista = construir_controlador()
    return type("D", (), dict(c=controlador, v=vista, diferidos=diferidos))


def test_antes_del_arranque_diferido_la_deteccion_cuenta_como_activa(arranque_diferido):
    assert arranque_diferido.c.detector_amenaza is None
    assert arranque_diferido.c.deteccion_amenaza_activa is True


def test_activar_antes_del_arranque_no_crea_un_segundo_detector(arranque_diferido):
    texto = arranque_diferido.c.entorno.amenaza(True)

    assert texto == "La detección de amenazas ya estaba activa"
    arranque_diferido.diferidos[0]()                       # corre el arranque diferido
    assert len(_Detector.instancias) == 1


def test_apagar_antes_del_arranque_lo_cancela(arranque_diferido):
    texto = arranque_diferido.c.entorno.amenaza(False)

    assert texto == "Detección de amenazas apagada"
    assert arranque_diferido.c.deteccion_amenaza_activa is False
    arranque_diferido.diferidos[0]()                       # el arranque diferido ya no arranca nada
    assert arranque_diferido.c.detector_amenaza is None and _Detector.instancias == []


def test_apagar_y_volver_a_activar_antes_del_arranque_arranca_uno_solo(arranque_diferido):
    arranque_diferido.c.entorno.amenaza(False)
    arranque_diferido.c.entorno.amenaza(True)
    for diferido in list(arranque_diferido.diferidos):
        diferido()

    assert len(_Detector.instancias) == 1 and arranque_diferido.c.deteccion_amenaza_activa is True


def test_detener_antes_del_arranque_diferido_lo_cancela(arranque_diferido):
    arranque_diferido.c.hilos_camara.clear()

    arranque_diferido.c.detener()
    arranque_diferido.diferidos[0]()                       # el temporizador corre DESPUES de cerrar la sesion

    assert arranque_diferido.c.detector_amenaza is None and _Detector.instancias == []


def test_amenaza_no_disponible_desconecta_las_camaras_del_detector(construir_controlador):
    controlador, _ = construir_controlador()
    camara = CamaraFalsa()
    controlador._conectar_camara_al_detector("Ingreso", camara)

    controlador._on_amenaza_no_disponible("sin modelo")
    camara.frame_listo.emit(object())            # antes del arreglo esto llamaba al detector ya en None

    assert controlador.detector_amenaza is None
    assert controlador._conexiones_amenaza == {}
