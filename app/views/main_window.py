from PySide6.QtCore import Qt, QRect, QTimer, QPropertyAnimation, QEasingCurve, QSize
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QPushButton, QLabel, QStackedWidget,
    QGraphicsOpacityEffect,
)

from app.views.dashboard_view import DashboardView
from app.views.incidencias_view import IncidenciasView
from app.views.evidencias_view import EvidenciasView
from app.views.turnos_view import TurnosView
from app.views.reportes_view import ReportesView
from app.views.camaras_view import CamarasView
from app.views.UI.tarjeta_confirmacion import TarjetaConfirmacion
from app.views.dvr_view import DvrView
from app.views.radar_view import RadarView
from app.views.mapa_view import MapaView
from app.views.busqueda_view import BusquedaView
from app.views.alertas_view import AlertasView
from app.views.inicio_view import InicioView
from app.views.manuales_view import ManualesView
from app.views.UI.pantalla import tamano_adaptado
from app.views.UI.fondo_nocturno import FondoNocturno
from app.views.UI.iconos import icono
from app.views.UI.barra_superior import BarraSuperior
from app.views.UI.barra_estado import BarraEstado

_COLOR_ICONO_INACTIVO = "#9aa6b3"
_COLOR_ICONO_ACTIVO = "#36d6c9"

_ESTILO_NAV = """
QPushButton#navBoton {
    color: #c7cdd6; background: transparent; border: none;
    padding: 11px 14px; text-align: left; font-size: 13px; border-radius: 10px;
    margin: 2px 10px;
}
QPushButton#navBoton:hover { background: rgba(255, 255, 255, 22); color: #ffffff; }
QPushButton#navBoton[activo="true"] {
    background: rgba(54, 214, 201, 36); color: #ffffff; font-weight: 600;
}
QLabel#navGrupo { color: #6f8794; font-size: 10px; font-weight: 700; padding: 10px 24px 2px; }
"""

# el menu en tres grupos: (titulo, secciones en orden)
GRUPOS_MENU = [
    ("VIGILAR", ["inicio", "dashboard", "mapa", "radar"]),
    ("REGISTRO", ["incidencias", "evidencias", "turnos", "reportes", "busqueda"]),
    ("CONFIGURAR", ["camaras", "dvr", "telegram", "manuales"]),
]
_TEXTOS_MENU = {
    "inicio": "Inicio", "dashboard": "Centro de monitoreo", "mapa": "Mapa del lugar", "radar": "Radar de camaras",
    "incidencias": "Incidencias", "evidencias": "Evidencias", "turnos": "Turnos", "reportes": "Reportes",
    "busqueda": "Busqueda de personas", "camaras": "Camaras", "dvr": "NVR / DVR",
    "telegram": "Alertas al celular", "manuales": "Manuales",
}


class MainWindow(QMainWindow):
    """Ventana principal: barra lateral (QFrame) de navegacion + contenido
    en un QStackedWidget, tal como especifica la propuesta del proyecto."""

    def __init__(self, usuario, camaras, parent=None):
        super().__init__(parent)
        self.usuario = usuario
        self.setWindowTitle("CAM - Centro de Monitoreo Inteligente")
        # 1280x800 es el tamano ideal, pero en una laptop con pantalla chica
        # (ej. 1366x768, muy comun) se ajusta para que entre completa
        self.resize(*tamano_adaptado(1280, 800))

        contenedor = QWidget()
        self.setCentralWidget(contenedor)
        layout_total = QVBoxLayout(contenedor)
        layout_total.setContentsMargins(0, 0, 0, 0)
        layout_total.setSpacing(0)
        self.barra_superior = BarraSuperior(usuario)
        self.accion_salir = self.barra_superior.accion_salir
        layout_total.addWidget(self.barra_superior)
        layout_raiz = QHBoxLayout()
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(0)
        layout_total.addLayout(layout_raiz, stretch=1)

        # -------- barra lateral --------
        # misma escena nocturna del splash/login, pero QUIETA: animada (GIF +
        # estrellas repintando ~16 veces por segundo) bajaba la webcam de
        # ~17 a ~11 fps con 9 camaras (medido). El splash/login si se animan.
        # overlay 0.4: a mas oscuro, mas "aplastaba" el detalle de la imagen
        # (colinas/arbol) hasta verse borroso en vez de nitido
        barra = FondoNocturno(animado=False, opacidad_superposicion=0.4)
        barra.setObjectName("barraLateral")
        barra.setFixedWidth(210)
        barra.setStyleSheet(_ESTILO_NAV)
        layout_barra = QVBoxLayout(barra)
        layout_barra.setContentsMargins(0, 14, 0, 14)
        layout_barra.setSpacing(2)

        # indicador de seccion activa: una barrita angosta que se DESLIZA
        # (QPropertyAnimation) hasta el boton elegido en vez de aparecer de
        # golpe - ver _mover_indicador
        self.indicador_activo = QFrame(barra)
        self.indicador_activo.setStyleSheet("background: #36d6c9; border-radius: 2px;")
        self.indicador_activo.hide()

        self.botones = {}
        for titulo, claves in GRUPOS_MENU:
            encabezado = QLabel(titulo)
            encabezado.setObjectName("navGrupo")
            layout_barra.addWidget(encabezado)
            for clave in claves:
                boton = QPushButton(_TEXTOS_MENU[clave])
                boton.setObjectName("navBoton")
                boton.setProperty("activo", "false")
                boton.setIcon(icono(clave, color=_COLOR_ICONO_INACTIVO, tamano=19))
                boton.setIconSize(QSize(19, 19))
                boton.clicked.connect(lambda _checked, k=clave: self.mostrar_seccion(k))
                layout_barra.addWidget(boton)
                self.botones[clave] = boton

        layout_barra.addStretch()

        self.barra_lateral = barra
        layout_raiz.addWidget(barra)

        # -------- contenido (QStackedWidget) --------
        self.stack = QStackedWidget()
        self.inicio_view = InicioView(usuario)
        self.dashboard_view = DashboardView(camaras)
        self.incidencias_view = IncidenciasView()
        self.evidencias_view = EvidenciasView()
        self.turnos_view = TurnosView()
        self.radar_view = RadarView()
        self.mapa_view = MapaView()
        self.busqueda_view = BusquedaView()
        self.camaras_view = CamarasView()
        self.dvr_view = DvrView()
        self.alertas_view = AlertasView()
        self.telegram_view = self.alertas_view.telegram_view
        self.reportes_view = ReportesView()
        self.manuales_view = ManualesView()

        for clave, vista in [
            ("inicio", self.inicio_view),
            ("dashboard", self.dashboard_view),
            ("incidencias", self.incidencias_view),
            ("evidencias", self.evidencias_view),
            ("turnos", self.turnos_view),
            ("radar", self.radar_view),
            ("mapa", self.mapa_view),
            ("busqueda", self.busqueda_view),
            ("camaras", self.camaras_view),
            ("dvr", self.dvr_view),
            ("telegram", self.alertas_view),
            ("reportes", self.reportes_view),
            ("manuales", self.manuales_view),
        ]:
            self.stack.addWidget(vista)

        # la tarjeta de confirmacion de Jarvis va ENCIMA del contenido: se ve desde cualquier pantalla
        self.tarjeta_confirmacion = TarjetaConfirmacion()
        columna_derecha = QVBoxLayout()
        columna_derecha.setContentsMargins(0, 0, 0, 0)
        columna_derecha.setSpacing(0)
        columna_derecha.addWidget(self.tarjeta_confirmacion)
        columna_derecha.addWidget(self.stack, stretch=1)
        layout_raiz.addLayout(columna_derecha, stretch=1)

        self.barra_estado = BarraEstado()
        layout_total.addWidget(self.barra_estado)
        # la alarma y el estado de Jarvis del Centro de monitoreo se ven (y se silencia) desde cualquier pantalla
        self.dashboard_view.alarma_cambio.connect(self.barra_estado.set_alarma)
        self.dashboard_view.jarvis_cambio.connect(self.barra_estado.set_jarvis)
        self.barra_estado.silenciar.connect(self.dashboard_view.alarma_silenciada)

        self._seccion_actual = None
        self._animacion_indicador = None
        self._animacion_fade = None
        self.mostrar_seccion("inicio")
        # al construirse, los botones del sidebar todavia no tienen una
        # geometria real (no hubo layout ni se mostro la ventana): se ubica
        # el indicador una vez que el bucle de eventos ya hizo ese primer
        # layout, sin animacion (es la posicion inicial, no una transicion)
        QTimer.singleShot(0, lambda: self._mover_indicador(animado=False))

    def mostrar_seccion(self, clave):
        vistas = {
            "inicio": self.inicio_view,
            "dashboard": self.dashboard_view,
            "incidencias": self.incidencias_view,
            "evidencias": self.evidencias_view,
            "turnos": self.turnos_view,
            "radar": self.radar_view,
            "mapa": self.mapa_view,
            "busqueda": self.busqueda_view,
            "camaras": self.camaras_view,
            "dvr": self.dvr_view,
            "telegram": self.alertas_view,
            "reportes": self.reportes_view,
            "manuales": self.manuales_view,
        }
        self.stack.setCurrentWidget(vistas[clave])
        self._seccion_actual = clave
        barra_estaba_oculta = not self.barra_lateral.isVisible()

        for k, boton in self.botones.items():
            activo = k == clave
            boton.setProperty("activo", "true" if activo else "false")
            boton.style().unpolish(boton)
            boton.style().polish(boton)
            boton.setIcon(icono(k, color=(_COLOR_ICONO_ACTIVO if activo else _COLOR_ICONO_INACTIVO), tamano=19))

        if barra_estaba_oculta and self.barra_lateral.isVisible():
            # la barra recien se volvio visible: el layout de sus botones
            # todavia no se recalculo en este mismo tick (boton.height()
            # da un valor viejo/grande), asi que el indicador se ubica
            # sin animar una vez que el bucle de eventos lo termine de
            # acomodar - evita que se vea gigante un instante
            QTimer.singleShot(0, lambda: self._mover_indicador(animado=False))
        else:
            self._mover_indicador(animado=True)
        self._iniciar_fade_contenido()

    def _mover_indicador(self, animado=True):
        boton = self.botones.get(self._seccion_actual)
        if boton is None or boton.height() <= 0:
            # todavia no hay layout real: pasa al mostrar la barra lateral
            # por primera vez (en Inicio arranca oculta) - se reintenta
            # apenas el bucle de eventos la termine de acomodar
            QTimer.singleShot(0, lambda: self._mover_indicador(animado=False))
            return
        destino = QRect(0, boton.y() + 6, 3, boton.height() - 12)
        if not animado or not self.indicador_activo.isVisible():
            self.indicador_activo.setGeometry(destino)
            self.indicador_activo.show()
            return
        animacion = QPropertyAnimation(self.indicador_activo, b"geometry", self.indicador_activo)
        animacion.setDuration(220)
        animacion.setEasingCurve(QEasingCurve.Type.OutCubic)
        animacion.setStartValue(self.indicador_activo.geometry())
        animacion.setEndValue(destino)
        animacion.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._animacion_indicador = animacion

    def _iniciar_fade_contenido(self):
        """Pequeno fundido (180ms) al cambiar de pestana - el efecto se
        retira apenas termina (DeleteWhenStopped + quitar el graphics
        effect) para no dejarlo puesto sobre el Centro de Monitoreo, donde
        las camaras en vivo ya repintan varias veces por segundo y no les
        conviene pasar encima por un QGraphicsOpacityEffect permanente."""
        efecto = QGraphicsOpacityEffect(self.stack)
        self.stack.setGraphicsEffect(efecto)
        animacion = QPropertyAnimation(efecto, b"opacity", self.stack)
        animacion.setDuration(180)
        animacion.setStartValue(0.0)
        animacion.setEndValue(1.0)
        animacion.finished.connect(lambda: self.stack.setGraphicsEffect(None))
        animacion.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._animacion_fade = animacion
