import types

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

from app.controllers.monitoreo_controller import MonitoreoController


class _VistaFalsa(QObject):
    capturar_evidencia = pyqtSignal(str)
    ampliar_zona = pyqtSignal(str)
    reconectar_zona = pyqtSignal(str)
    comando_manual_enviado = pyqtSignal(str)
    asistente_voz_alternado = pyqtSignal(bool, object)
    deteccion_gesto_alternada = pyqtSignal(bool)
    deteccion_amenaza_alternada = pyqtSignal(bool)
    panico_manual = pyqtSignal()
    fatiga_confirmada = pyqtSignal()

    def registrar_evento(self, texto):
        pass

    def zona_widget(self, zona):
        return None


class _DetectorAmenazaFalso:
    """Reemplaza DetectorAmenazaThread en los tests: __init__ programa su
    arranque con un QTimer.singleShot de 0ms sobre la QApplication compartida
    (ver conftest.py) -- si un test no lo monkeypatchea, ese timer pendiente
    sigue vivo para el siguiente test que llame processEvents() y terminaria
    arrancando un hilo nativo real. Por eso TODOS los tests que construyen un
    MonitoreoController monkeypatchean DetectorAmenazaThread, aunque no les
    interese su arranque."""

    instancias = []

    def __init__(self):
        self.detenido = False
        _DetectorAmenazaFalso.instancias.append(self)

    def start(self):
        pass

    def detener(self):
        self.detenido = True

    def deleteLater(self):
        pass

    def alimentar_frame(self, zona, frame):
        pass

    amenaza_detectada = types.SimpleNamespace(connect=lambda *a: None)
    no_disponible = types.SimpleNamespace(connect=lambda *a: None)
    finished = types.SimpleNamespace(connect=lambda *a: None)


def test_on_amenaza_detectada_crea_incidencia_y_evidencia_foto_video(monkeypatch, tmp_path):
    monkeypatch.setattr("app.controllers.monitoreo_controller.DetectorAmenazaThread", _DetectorAmenazaFalso)
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])  # __init__ llama esto; evita tocar la BD real
    vista = _VistaFalsa()
    controlador = MonitoreoController(vista, {"IdUsuario": 1}, [], lambda: None)
    controlador.zonas_por_nombre = {"Ingreso": {"IdZona": 1}}
    foto = tmp_path / "f.jpg"; foto.write_bytes(b"x")
    video = tmp_path / "v.avi"; video.write_bytes(b"x")
    hilo_falso = types.SimpleNamespace(
        exportar_evidencia=lambda prefijo: (str(foto), str(video)),
        frame_listo=types.SimpleNamespace(connect=lambda *a: None),
    )
    controlador.hilos_camara = {"Ingreso": hilo_falso}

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

    # vacia el QTimer.singleShot del arranque serializado mientras el
    # monkeypatch de DetectorAmenazaThread de ESTE test todavia esta activo:
    # el teardown de `monkeypatch` corre antes que el de un fixture autouse,
    # asi que si se deja pendiente, se dispara mas tarde contra la clase
    # real (no la falsa) y crashea el proceso
    QApplication.processEvents()


def test_detector_amenaza_arranca_por_defecto_y_se_puede_apagar(monkeypatch):
    monkeypatch.setattr("app.controllers.monitoreo_controller.DetectorAmenazaThread", _DetectorAmenazaFalso)
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])  # __init__ llama esto; evita tocar la BD real

    vista = _VistaFalsa()
    controlador = MonitoreoController(vista, {"IdUsuario": 1}, [], lambda: None)
    QApplication.processEvents()  # corre el QTimer.singleShot del arranque serializado

    assert controlador.detector_amenaza is not None
    instancia = controlador.detector_amenaza
    controlador._alternar_deteccion_amenaza(False)
    assert controlador.detector_amenaza is None
    assert instancia.detenido
