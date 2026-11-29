from app.models import camara_model
from app.services import alias_zona_service, registro_camaras_service
from app.views.main_window import MainWindow
from app.controllers.monitoreo_controller import MonitoreoController
from app.controllers.incidencia_controller import IncidenciaController
from app.controllers.evidencia_controller import EvidenciaController
from app.controllers.turno_controller import TurnoController
from app.controllers.reporte_controller import ReporteController
from app.controllers.camara_controller import CamaraController
from app.controllers.telegram_controller import TelegramController


class NavegadorDeApp:
    """Abre una pantalla de la ventana principal aplicando los filtros pedidos (lo usa Jarvis: 'abre incidencias del
    patio sin atender'). Solo Incidencias y Evidencias admiten filtros."""

    NOMBRES = {"incidencias": "Incidencias", "evidencias": "Evidencias", "turnos": "Turnos", "reportes": "Reportes",
               "camaras": "Camaras", "telegram": "Telegram"}
    _FILTROS = ("zona", "tipo", "solo_sin_atender", "minutos", "seleccionar")

    def __init__(self, main_window, incidencia_controller, evidencia_controller):
        self._ventana = main_window
        self._incidencias = incidencia_controller
        self._evidencias = evidencia_controller

    def abrir(self, pantalla, filtros):
        if pantalla not in self.NOMBRES:
            return "No conozco esa pantalla."
        filtros = {k: v for k, v in (filtros or {}).items() if k in self._FILTROS}
        if pantalla == "incidencias":
            self._incidencias.aplicar_filtros(**filtros)
        elif pantalla == "evidencias":
            self._evidencias.aplicar_filtros(**filtros)
        self._ventana.mostrar_seccion(pantalla)
        # NO se dice cuantas filas hay: la voz lo diria, y 'abre incidencias sin atender' -> '(1)' delataria que hay un
        # panico (spec 6.2). La cuenta se ve en la tabla.
        return f"Abriendo {self.NOMBRES[pantalla]}."

    def filas_incidencias(self):
        """Las filas que la pantalla Incidencias muestra ahora (el adaptador las pasa al contexto de Jarvis)."""
        return list(self._incidencias.filas)


def crear_controlador_de_monitoreo(main_window, usuario, camaras, obtener_turno_actual, navegador=None, turnos=None):
    """Arma el controlador de monitoreo con la ventana real: la tarjeta de confirmacion de Jarvis vive en la
    cabecera de la ventana, 'vista general' vuelve al dashboard, el navegador abre pantallas con filtros y los
    turnos se abren y cierran con el controlador de turnos."""
    return MonitoreoController(
        main_window.dashboard_view, usuario, camaras, obtener_turno_actual,
        tarjeta=main_window.tarjeta_confirmacion,
        ir_a_dashboard=lambda: main_window.mostrar_seccion("dashboard"),
        navegador=navegador, turnos=turnos,
    )


class AppController:
    """Arma la ventana principal y conecta cada vista con su controlador,
    siguiendo el patron MVC: Modelo (app.models) - Vista (app.views) -
    Controlador (app.controllers)."""

    def __init__(self, usuario, camaras=None):
        self.usuario = usuario
        camaras = camara_model.listar() if camaras is None else camaras
        # una camara detectada y aun sin credenciales no tiene video: se ve en la pestana Camaras, no en el monitoreo
        camaras = [c for c in camaras if registro_camaras_service.requiere_video(c)]
        # los alias de zona se cargan ANTES de armar el monitoreo: asi la primera orden hablada ya los entiende
        alias_zona_service.cargar_en_asistente()

        self.main_window = MainWindow(usuario, camaras)

        self.turno_controller = TurnoController(
            self.main_window.turnos_view, usuario,
            # se resuelve al cerrar el turno, no al construir: el
            # MonitoreoController se crea despues del TurnoController
            al_cerrar_turno=lambda inicio, fin: self.monitoreo_controller.generar_resumen(inicio, fin),
        )
        self.incidencia_controller = IncidenciaController(self.main_window.incidencias_view)
        self.evidencia_controller = EvidenciaController(self.main_window.evidencias_view, usuario)
        self.reporte_controller = ReporteController(self.main_window.reportes_view)
        self.navegador = NavegadorDeApp(self.main_window, self.incidencia_controller, self.evidencia_controller)
        self.monitoreo_controller = crear_controlador_de_monitoreo(
            self.main_window, usuario, camaras,
            obtener_turno_actual=lambda: self.turno_controller.id_turno_actual,
            navegador=self.navegador, turnos=self.turno_controller,
        )
        self.camara_controller = CamaraController(
            self.main_window.camaras_view, usuario,
            on_camara_agregada=self.monitoreo_controller.agregar_camara,
            on_camara_quitada=self.monitoreo_controller.quitar_camara,
            on_aviso=lambda texto: self.main_window.dashboard_view.registrar_evento(f"[CAMARA] {texto}"),
        )
        self.telegram_controller = TelegramController(self.main_window.telegram_view)

    def show(self):
        self.main_window.show()

    def detener(self):
        self.camara_controller.cerrar_radar()
        self.monitoreo_controller.detener()
