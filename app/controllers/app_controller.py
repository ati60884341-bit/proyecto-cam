from app.models import camara_model
from app.views.main_window import MainWindow
from app.controllers.monitoreo_controller import MonitoreoController
from app.controllers.incidencia_controller import IncidenciaController
from app.controllers.evidencia_controller import EvidenciaController
from app.controllers.turno_controller import TurnoController
from app.controllers.reporte_controller import ReporteController
from app.controllers.camara_controller import CamaraController
from app.controllers.telegram_controller import TelegramController


def crear_controlador_de_monitoreo(main_window, usuario, camaras, obtener_turno_actual):
    """Arma el controlador de monitoreo con la ventana real: la tarjeta de confirmacion de Jarvis vive en la
    cabecera de la ventana y 'vista general' vuelve al dashboard."""
    return MonitoreoController(
        main_window.dashboard_view, usuario, camaras, obtener_turno_actual,
        tarjeta=main_window.tarjeta_confirmacion,
        ir_a_dashboard=lambda: main_window.mostrar_seccion("dashboard"),
    )


class AppController:
    """Arma la ventana principal y conecta cada vista con su controlador,
    siguiendo el patron MVC: Modelo (app.models) - Vista (app.views) -
    Controlador (app.controllers)."""

    def __init__(self, usuario):
        self.usuario = usuario
        camaras = camara_model.listar()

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
        self.monitoreo_controller = crear_controlador_de_monitoreo(
            self.main_window, usuario, camaras,
            obtener_turno_actual=lambda: self.turno_controller.id_turno_actual,
        )
        self.camara_controller = CamaraController(
            self.main_window.camaras_view, usuario,
            on_camara_agregada=self.monitoreo_controller.agregar_camara,
            on_camara_quitada=self.monitoreo_controller.quitar_camara,
        )
        self.telegram_controller = TelegramController(self.main_window.telegram_view)

    def show(self):
        self.main_window.show()

    def detener(self):
        self.monitoreo_controller.detener()
