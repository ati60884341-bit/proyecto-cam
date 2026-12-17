"""Pantalla de Inicio: lo primero que se ve al entrar. Un respiro antes del
monitoreo, con la escena nocturna animada de fondo, un saludo y mensajes
que acompanan al vigilante (para que no sienta que esta solo en el turno)."""
import time

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtWidgets import QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.views.UI.fondo_nocturno import FondoNocturno
from app.views.UI.iconos import pixmap_icono

DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]

ESTILO_TARJETA = (
    "QFrame, QWidget#tarjetaInicio { background: rgba(14, 20, 30, 170); border: 1px solid rgba(127, 214, 232, 60);"
    " border-radius: 14px; }"
)


def saludo_por_hora(hora):
    if hora < 12:
        return "Buenos dias"
    if hora < 19:
        return "Buenas tardes"
    return "Buenas noches"


def mensajes_de_compania(total_camaras):
    primero = (
        f"Hoy tienes {total_camaras} camara{'s' if total_camaras != 1 else ''} cuidando el lugar contigo."
        if total_camaras else "Todavia no hay camaras: agregalas en la pestana \"Camaras\" o \"NVR / DVR\"."
    )
    return [
        primero,
        "Respira tranquilo: si alguien tapa una camara, la alarma te avisa al instante.",
        "Tomate un cafe. Yo sigo vigilando mientras tanto.",
        "No estas solo en este turno: el sistema te acompana.",
        "Cada foto de evidencia queda firmada: nadie puede alterarla.",
        "Al empezar el turno, escribele \"inicio turno\" al bot de WhatsApp.",
        "¿Necesitas ver una camara rapido? Manten el microfono y di \"camara 1 ampliar\".",
    ]


# clave, icono, titulo, descripcion, seccion a la que lleva
TARJETAS = [
    ("dashboard", "dashboard", "Centro de monitoreo", "Mira tus camaras en vivo", "dashboard"),
    ("incidencias", "incidencias", "Incidencias", "Sabotajes, panico y avisos", "incidencias"),
    ("evidencias", "evidencias", "Evidencias", "Fotos firmadas e intocables", "evidencias"),
    ("turnos", "turnos", "Turnos", "Abre y cierra tu turno", "turnos"),
    ("reportes", "reportes", "Reportes", "Resumenes para tu jefe", "reportes"),
    ("jarvis", "jarvis", "Jarvis", "Hablale: \"camara 1 ampliar\"", "dashboard"),
]


class _Tarjeta(QWidget):
    """Tarjeta del panel de control: icono en cajita, titulo, dato en vivo y descripcion. Se pulsa entera."""
    clic = Signal()

    def __init__(self, icono, titulo, detalle):
        super().__init__()
        self.setObjectName("tarjetaInicio")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(ESTILO_TARJETA)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        fila = QHBoxLayout(self)
        fila.setContentsMargins(16, 14, 16, 14)
        fila.setSpacing(14)
        caja = QLabel()
        caja.setFixedSize(52, 52)
        caja.setAlignment(Qt.AlignmentFlag.AlignCenter)
        caja.setStyleSheet("background: rgba(54, 214, 201, 34); border: 1px solid rgba(54, 214, 201, 90);"
                           " border-radius: 12px;")
        self.icono = caja
        caja.setPixmap(pixmap_icono(icono, "#36d6c9", 30))
        fila.addWidget(caja)
        texto = QVBoxLayout()
        texto.setSpacing(2)
        self.lbl_titulo = QLabel(titulo)
        self.lbl_titulo.setStyleSheet("color: #9aa6b3; font-size: 12px; background: transparent; border: none;")
        self.valor = QLabel("")
        self.valor.setStyleSheet("color: #e7e9ee; font-size: 17px; font-weight: bold; background: transparent;"
                                 " border: none;")
        self.lbl_detalle = QLabel(detalle)
        self.lbl_detalle.setStyleSheet("color: #7f93a0; font-size: 11px; background: transparent; border: none;")
        for etiqueta in (self.lbl_titulo, self.valor, self.lbl_detalle):
            texto.addWidget(etiqueta)
        self.valor.setVisible(False)
        fila.addLayout(texto, stretch=1)

    def set_valor(self, texto, color="#e7e9ee"):
        self.valor.setText(texto)
        self.valor.setStyleSheet(
            f"color: {color}; font-size: 17px; font-weight: bold; background: transparent; border: none;"
        )
        self.valor.setVisible(bool(texto))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clic.emit()
        super().mouseReleaseEvent(event)


class InicioView(FondoNocturno):
    ir_a = Signal(str)  # seccion a la que lleva la tarjeta pulsada

    INTERVALO_MENSAJE_MS = 7000

    def __init__(self, usuario, parent=None):
        super().__init__(parent, animado=True, opacidad_superposicion=0.45)
        self._nombre = usuario.get("NombreCompleto") or "vigilante"
        self._mensajes = mensajes_de_compania(0)
        self._indice_mensaje = 0

        externo = QVBoxLayout(self)
        externo.setContentsMargins(40, 30, 40, 40)
        externo.addStretch(2)

        self.lbl_fecha = QLabel()
        self.lbl_fecha.setStyleSheet(
            "color: #7fd6e8; font-size: 13px; background: rgba(14, 20, 30, 150);"
            " border: 1px solid rgba(127, 214, 232, 70); border-radius: 12px; padding: 5px 14px;"
        )
        externo.addWidget(self.lbl_fecha, alignment=Qt.AlignmentFlag.AlignHCenter)
        externo.addSpacing(16)

        self.lbl_saludo = QLabel()
        self.lbl_saludo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_saludo.setWordWrap(True)
        self.lbl_saludo.setStyleSheet("color: white; font-size: 34px; font-weight: bold; background: transparent;")
        externo.addWidget(self.lbl_saludo)

        self.lbl_mensaje = QLabel()
        self.lbl_mensaje.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_mensaje.setWordWrap(True)
        self.lbl_mensaje.setMinimumHeight(48)
        self.lbl_mensaje.setStyleSheet("color: #cfe9ef; font-size: 17px; background: transparent;")
        self._opacidad = QGraphicsOpacityEffect(self.lbl_mensaje)
        self.lbl_mensaje.setGraphicsEffect(self._opacidad)
        externo.addWidget(self.lbl_mensaje)
        externo.addSpacing(28)

        rejilla = QGridLayout()
        rejilla.setSpacing(16)
        self.tarjetas = {}
        for i, (clave, icono, titulo, detalle, destino) in enumerate(TARJETAS):
            tarjeta = _Tarjeta(icono, titulo, detalle)
            tarjeta.clic.connect(lambda d=destino: self.ir_a.emit(d))
            rejilla.addWidget(tarjeta, i // 3, i % 3)
            self.tarjetas[clave] = tarjeta
        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")
        contenedor.setLayout(rejilla)
        contenedor.setMaximumWidth(980)
        externo.addWidget(contenedor, alignment=Qt.AlignmentFlag.AlignHCenter)
        externo.addStretch(3)

        self._reloj = QTimer(self)
        self._reloj.timeout.connect(self._actualizar_reloj)
        self._reloj.start(1000)
        self._rotador = QTimer(self)
        self._rotador.timeout.connect(self._siguiente_mensaje)
        self._actualizar_reloj()
        self._mostrar_mensaje()

    # ---------------- reloj y saludo ----------------
    def _actualizar_reloj(self):
        ahora = time.localtime()
        self.lbl_fecha.setText(
            f"{DIAS[ahora.tm_wday].capitalize()} {ahora.tm_mday} de {MESES[ahora.tm_mon - 1]}  ·  {time.strftime('%H:%M', ahora)}"
        )
        self.lbl_saludo.setText(f"{saludo_por_hora(ahora.tm_hour)}, {self._nombre}")

    # ---------------- mensajes que van cambiando ----------------
    def set_mensajes(self, mensajes):
        self._mensajes = mensajes
        self.lbl_mensaje.setText(mensajes[self._indice_mensaje % len(mensajes)])

    def _mostrar_mensaje(self):
        self.lbl_mensaje.setText(self._mensajes[self._indice_mensaje % len(self._mensajes)])
        animacion = QPropertyAnimation(self._opacidad, b"opacity", self)
        animacion.setDuration(700)
        animacion.setStartValue(0.0)
        animacion.setEndValue(1.0)
        animacion.setEasingCurve(QEasingCurve.Type.OutCubic)
        animacion.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def _siguiente_mensaje(self):
        self._indice_mensaje += 1
        self._mostrar_mensaje()

    # solo se anima mientras se ve: en el monitoreo no gasta nada
    def showEvent(self, event):
        super().showEvent(event)
        self._rotador.start(self.INTERVALO_MENSAJE_MS)

    def hideEvent(self, event):
        super().hideEvent(event)
        self._rotador.stop()

    # ---------------- resumen ----------------
    def set_resumen(self, en_linea, total, incidencias_hoy):
        color = "#36d6a0" if total and en_linea == total else ("#f0c060" if en_linea else "#ff8a8a")
        self.tarjetas["dashboard"].set_valor(f"{en_linea} de {total} en línea", color)
        hoy = f"{incidencias_hoy} hoy" if str(incidencias_hoy).isdigit() else str(incidencias_hoy)
        self.tarjetas["incidencias"].set_valor(hoy)

    def set_turno(self, texto):
        self.tarjetas["turnos"].set_valor(texto or "Sin turno abierto")
