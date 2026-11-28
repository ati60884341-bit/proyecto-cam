import types

import pytest
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])


class CamaraFalsa(QObject):
    """Stand-in de CamaraThread con las mismas señales reales (misma
    aridad) -- un QObject de verdad, no un SimpleNamespace, para que un
    mismatch de conexión como el de la revisión final (C1: frame_listo
    conectado directo a un slot que esperaba dos argumentos) quede
    atrapado por un test en vez de pasar inadvertido."""

    frame_listo = pyqtSignal(object)
    estado_cambiado = pyqtSignal(str)
    sabotaje_detectado = pyqtSignal(str, str, str)

    def __init__(self, exportar_evidencia=None):
        super().__init__()
        self._exportar_evidencia = exportar_evidencia or (lambda prefijo: (None, None))

    def exportar_evidencia(self, prefijo):
        return self._exportar_evidencia(prefijo)

    def capturar_snapshot(self):
        return None


class VistaFalsa(QObject):
    capturar_evidencia = pyqtSignal(str)
    ampliar_zona = pyqtSignal(str)
    reconectar_zona = pyqtSignal(str)
    comando_manual_enviado = pyqtSignal(str)
    asistente_voz_alternado = pyqtSignal(bool, object)
    deteccion_gesto_alternada = pyqtSignal(bool)
    deteccion_amenaza_alternada = pyqtSignal(bool)
    resumen_solicitado = pyqtSignal()
    panico_manual = pyqtSignal()
    fatiga_confirmada = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.eventos = []
        self.lbl_estado_amenaza = types.SimpleNamespace(setText=lambda texto: None)
        self.deteccion_amenaza_marcada = []

    def registrar_evento(self, texto):
        self.eventos.append(texto)

    def set_deteccion_amenaza(self, activo):
        self.deteccion_amenaza_marcada.append(activo)

    def zona_widget(self, zona):
        return None


class DetectorAmenazaFalso:
    """Reemplaza DetectorAmenazaThread en los tests. __init__ programa su
    arranque con un QTimer.singleShot de 0ms sobre la QApplication
    compartida -- si un test no lo monkeypatchea o deja la cola de
    eventos sin vaciar, ese timer pendiente sobrevive al test y se
    dispara mas tarde en otro, posiblemente contra la clase real."""

    instancias = []

    def __init__(self):
        self.detenido = False
        DetectorAmenazaFalso.instancias.append(self)

    def start(self):
        pass

    def detener(self):
        self.detenido = True

    def deleteLater(self):
        pass

    def alimentar_frame(self, zona, frame):
        pass

    def wait(self, msecs=0):
        return True

    amenaza_detectada = types.SimpleNamespace(connect=lambda *a: None)
    detecciones_actualizadas = types.SimpleNamespace(connect=lambda *a: None)
    no_disponible = types.SimpleNamespace(connect=lambda *a: None)
    started = types.SimpleNamespace(connect=lambda *a: None)
    finished = types.SimpleNamespace(connect=lambda *a: None)


class AsistenteFalso(QObject):
    """Reemplaza AsistenteThread: mismas senales reales (respuesta_lista con
    (str, bool) y no_disponible con UN str) y las de QThread que el controlador conecta
    (started/finished sin argumentos). No ejecuta la tarea: el test la
    llama a mano para controlar cuando y con que resultado."""

    respuesta_lista = pyqtSignal(str, bool)
    no_disponible = pyqtSignal(str)
    started = pyqtSignal()
    finished = pyqtSignal()
    instancias = []

    def __init__(self, tarea, parent=None):
        super().__init__(parent)
        self.tarea = tarea
        self.corriendo = False
        self.terminado = False
        AsistenteFalso.instancias.append(self)

    def start(self):
        self.corriendo = True

    def isRunning(self):
        return self.corriendo

    def wait(self, msecs=0):
        return not self.corriendo

    def terminate(self):
        self.corriendo = False
        self.terminado = True


@pytest.fixture
def construir_controlador(monkeypatch):
    """Fabrica un MonitoreoController listo para pruebas. Depende
    explícitamente de `monkeypatch` para que, al terminar el test, ESTE
    fixture se desarme antes que monkeypatch (orden inverso al de
    construcción): así la cola de eventos Qt se vacía -- y el
    AuditorFatiga se detiene -- mientras los parches de la clase falsa
    todavía están activos, no después."""
    monkeypatch.setattr("app.controllers.monitoreo_controller.DetectorAmenazaThread", DetectorAmenazaFalso)
    monkeypatch.setattr("app.controllers.monitoreo_controller.AsistenteThread", AsistenteFalso)
    AsistenteFalso.instancias = []
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])

    from app.controllers.monitoreo_controller import MonitoreoController

    controladores = []

    def _construir(camaras=None, usuario=None):
        vista = VistaFalsa()
        controlador = MonitoreoController(vista, usuario or {"IdUsuario": 1}, camaras or [], lambda: None)
        controladores.append(controlador)
        # el arranque del detector esta diferido (QTimer.singleShot) para no
        # competir con el arranque de las camaras; se procesa de una vez
        # para que el test no tenga que acordarse de hacerlo
        QApplication.processEvents()
        return controlador, vista

    yield _construir

    QApplication.processEvents()
    for controlador in controladores:
        controlador.fatiga.detener()
