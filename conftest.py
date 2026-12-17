import pathlib
import types
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])

# Los tests de la rama "main" son SCRIPTS ("Correr con: python tests/xxx.py"): al importarlos corren y hasta cierran el
# proceso (os._exit). pytest no los importa; tests/test_scripts_de_main.py los ejecuta uno por uno en un proceso aparte.
collect_ignore = [
    str(p) for p in (pathlib.Path(__file__).parent / "tests").glob("test_*.py")
    if "Correr con" in p.read_text(encoding="utf-8")[:200]
]


class CamaraFalsa(QObject):
    """Stand-in de CamaraThread con las mismas señales reales (misma
    aridad) -- un QObject de verdad, no un SimpleNamespace, para que un
    mismatch de conexión como el de la revisión final (C1: frame_listo
    conectado directo a un slot que esperaba dos argumentos) quede
    atrapado por un test en vez de pasar inadvertido."""

    frame_listo = Signal(object)
    estado_cambiado = Signal(str)
    sabotaje_detectado = Signal(str, str, str, bool)
    sin_vision = Signal(bool)

    def __init__(self, exportar_evidencia=None):
        super().__init__()
        self._exportar_evidencia = exportar_evidencia or (lambda prefijo: (None, None))

    def exportar_evidencia(self, prefijo, jpgs=None, es_simulacro=False):
        return self._exportar_evidencia(prefijo)

    def confirmar_entrega(self):
        pass

    def capturar_snapshot(self):
        return None

    def forzar_reconexion(self):
        self.reconexiones = getattr(self, "reconexiones", 0) + 1


class NavegadorFalso:
    """Mismo contrato que NavegadorDeApp: guarda lo que se le pide abrir."""

    def __init__(self):
        self.abiertas = []

    def abrir(self, pantalla, filtros):
        self.abiertas.append((pantalla, dict(filtros)))
        return f"Abriendo {pantalla}."

    def filas_incidencias(self):
        """Lo que la pantalla Incidencias acaba de cargar (el adaptador se lo pasa al contexto de Jarvis)."""
        return list(getattr(self, "filas", []))


class TurnosFalso:
    """Mismo contrato que TurnoController para el adaptador."""

    def __init__(self, id_turno_actual=None, fecha_inicio_actual=None):
        self.id_turno_actual = id_turno_actual
        self.fecha_inicio_actual = fecha_inicio_actual
        self.llamadas = []

    def abrir(self):
        self.llamadas.append("abrir")

    def cerrar(self):
        self.llamadas.append("cerrar")


class EtiquetaFalsa:
    """QLabel falso: guarda el ultimo texto."""

    def __init__(self):
        self.texto = ""

    def setText(self, texto):
        self.texto = texto


class VistaFalsa(QObject):
    capturar_evidencia = Signal(str)
    ampliar_zona = Signal(str)
    reconectar_zona = Signal(str)
    comando_manual_enviado = Signal(str)
    asistente_voz_alternado = Signal(bool, object)
    deteccion_gesto_alternada = Signal(bool)
    deteccion_amenaza_alternada = Signal(bool)
    resumen_solicitado = Signal()
    panico_manual = Signal()
    fatiga_confirmada = Signal()
    voz_silenciada = Signal(bool)
    calibracion_solicitada = Signal()
    hablar_presionado = Signal()
    hablar_soltado = Signal()
    alarma_silenciada = Signal()
    ocultar_zona = Signal(str)
    mostrar_zona = Signal(str)

    def __init__(self):
        super().__init__()
        self.eventos = []
        self.lbl_voz_parcial = EtiquetaFalsa()
        self.lbl_estado_gesto = EtiquetaFalsa()
        self.ptz_disponible = []
        self.lbl_estado_voz = EtiquetaFalsa()
        self.lbl_escucho = EtiquetaFalsa()
        self.lbl_calibracion = EtiquetaFalsa()
        self.lbl_estado_amenaza = types.SimpleNamespace(setText=lambda texto: None)
        self.deteccion_amenaza_marcada = []
        self.silencio_marcado = []
        self.estados_jarvis = []
        self.preguntas, self.acepta_cambio_ip = [], True

    def registrar_evento(self, texto):
        self.eventos.append(texto)

    def confirmar_cambio_ip(self, zona, anterior, nueva):
        self.preguntas.append((zona, anterior, nueva))
        return self.acepta_cambio_ip

    def set_deteccion_amenaza(self, activo):
        self.deteccion_amenaza_marcada.append(activo)

    def set_silencio(self, silenciado):
        self.silencio_marcado.append(silenciado)

    def set_estado_jarvis(self, estado):
        self.estados_jarvis.append(estado)

    def set_nivel_jarvis(self, nivel):
        self.nivel_jarvis = nivel

    @property
    def estado_jarvis(self):
        return self.estados_jarvis[-1] if self.estados_jarvis else None

    def zona_widget(self, zona):
        return None

    def set_zona_oculta(self, zona, oculta):
        pass

    def actualizar_disponibilidad_ptz(self, zonas):
        self.ptz_disponible = list(zonas)

    def camaras_para_voz(self):
        return []

    def microfono_seleccionado(self):
        return None

    def set_alarma_sonando(self, sonando, zonas=()):
        pass

    def set_boton_confirmar_urgente(self, urgente):
        pass


class AsistenteVozFalso(QObject):
    """Reemplaza AsistenteVozThread: mismas senales (misma aridad) y los parametros de conexion con el gestor de voz."""

    hipotesis_reconocidas = Signal(object)
    error_reconocimiento = Signal(str)
    escuchando = Signal(bool)
    nivel = Signal(float)
    no_entendido = Signal()
    descartado_por_voz_propia = Signal()
    started = Signal()
    finished = Signal()
    instancias = []

    def __init__(self, device_index=None, esta_hablando=None, hablo_desde=None, parent=None):
        super().__init__(parent)
        self.device_index = device_index
        self.esta_hablando = esta_hablando
        self.hablo_desde = hablo_desde
        self.corriendo = False
        self.detenido = False
        AsistenteVozFalso.instancias.append(self)

    def start(self):
        self.corriendo = True

    def isRunning(self):
        return self.corriendo

    def detener(self):
        self.detenido = True

    def wait(self, msecs=0):
        return True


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

    respuesta_lista = Signal(str, bool)
    no_disponible = Signal(str)
    started = Signal()
    finished = Signal()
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


class RelojFalso:
    """Reloj inyectable para el controlador y Jarvis: `avanzar(segundos)` mueve el tiempo."""

    def __init__(self):
        self.t = datetime(2026, 11, 27, 12, 0, 0)

    def __call__(self):
        return self.t

    def avanzar(self, segundos):
        self.t += timedelta(seconds=segundos)


class GestorDeVozFalso:
    """Mismo contrato que GestorDeVoz sin audio ni hilos: guarda lo que se le pide decir."""

    def __init__(self):
        self.dichas = []
        self.silenciado = False
        self.hablando = False
        self.habla_en_la_ventana = False
        self.consultas_de_ventana = []
        self.detenido = False

    def decir(self, texto):
        if not self.silenciado:
            self.dichas.append(texto)

    def silenciar(self, silenciado):
        self.silenciado = bool(silenciado)

    def hablo_desde(self, t0):
        self.consultas_de_ventana.append(t0)
        return self.habla_en_la_ventana

    def detener(self):
        self.detenido = True


class TarjetaFalsa(QObject):
    """Mismas senales y metodos que TarjetaConfirmacion; guarda lo ultimo que se le mostro."""

    aceptada = Signal()
    cancelada = Signal()

    def __init__(self):
        super().__init__()
        self.visible = False
        self.descripcion = None
        self.segundos = None

    def mostrar(self, descripcion, segundos):
        self.visible, self.descripcion, self.segundos = True, descripcion, segundos

    def actualizar_segundos(self, segundos):
        if self.visible:
            self.segundos = segundos

    def ocultar(self):
        self.visible, self.descripcion, self.segundos = False, None, None


@pytest.fixture
def construir_controlador(monkeypatch, tmp_path):
    """Fabrica un MonitoreoController listo para pruebas. Depende
    explícitamente de `monkeypatch` para que, al terminar el test, ESTE
    fixture se desarme antes que monkeypatch (orden inverso al de
    construcción): así la cola de eventos Qt se vacía -- y el
    AuditorFatiga se detiene -- mientras los parches de la clase falsa
    todavía están activos, no después."""
    monkeypatch.setattr("app.controllers.monitoreo_controller.DetectorAmenazaThread", DetectorAmenazaFalso)
    monkeypatch.setattr("app.controllers.monitoreo_controller.AsistenteThread", AsistenteFalso)
    AsistenteFalso.instancias = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.AsistenteVozThread", AsistenteVozFalso)
    AsistenteVozFalso.instancias = []
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])
    calentamientos = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.iniciar_calentamiento",
                        lambda *a, **k: calentamientos.append(1))

    from app.controllers.monitoreo_controller import MonitoreoController

    controladores = []

    def _construir(camaras=None, usuario=None, **extra):
        vista = VistaFalsa()
        # el gestor de voz, la tarjeta y el archivo de alias son falsos/temporales: ningun test toca audio ni el
        # jarvis_config.json real
        parametros = dict(gestor_voz=GestorDeVozFalso(), tarjeta=TarjetaFalsa(),
                          ruta_alias=str(tmp_path / "jarvis_config.json"))
        parametros.update(extra)
        controlador = MonitoreoController(vista, usuario or {"IdUsuario": 1}, camaras or [], lambda: None,
                                          **parametros)
        controladores.append(controlador)
        # el arranque del detector esta diferido (QTimer.singleShot) para no
        # competir con el arranque de las camaras; se procesa de una vez
        # para que el test no tenga que acordarse de hacerlo
        QApplication.processEvents()
        return controlador, vista

    _construir.calentamientos = calentamientos
    yield _construir

    QApplication.processEvents()
    for controlador in controladores:
        controlador.fatiga.detener()
        controlador._timer_confirmacion.stop()
        controlador._timer_ronda.stop()


@pytest.fixture(autouse=True)
def _alias_de_zona_limpios(monkeypatch):
    """Los alias de zona son estado global del asistente (Tanda 2): ningun test debe heredar los de otro, y ninguno
    toca la BD real al cargarlos (el test que los necesita sustituye `zona_alias_model.listar`)."""
    from app.services.asistente_reglas import configurar_alias

    monkeypatch.setattr("app.models.zona_alias_model.listar", lambda: [])
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])       # cargar_en_asistente tambien lee las zonas
    configurar_alias({})
    yield
    configurar_alias({})


@pytest.fixture(autouse=True)
def _sin_api_para_la_app_movil(monkeypatch):
    """AppController levanta la API de la app movil en el puerto 8765: ningun test debe abrir un servidor real ni chocar con
    una app abierta (el servidor de verdad se prueba en tests/test_api_service.py, que es un script aparte)."""
    monkeypatch.setattr("app.services.api_service.iniciar_api", lambda *args, **kwargs: None)


class DialogoFalsoBase:
    """Para los dialogos falsos de los tests de ampliar zona: el dialogo real trae senales (linea virtual, IA de personas,
    zonas, calibracion); cualquier atributo que el falso no defina responde como un MagicMock (sus .connect no hacen nada)."""

    def __getattr__(self, nombre):
        from unittest.mock import MagicMock

        if nombre.startswith("__"):
            raise AttributeError(nombre)
        valor = MagicMock()
        setattr(self, nombre, valor)
        return valor
