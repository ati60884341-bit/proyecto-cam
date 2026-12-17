import time

from PySide6.QtCore import Qt, Signal, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLineEdit, QPushButton, QLabel, QMessageBox,
    QProgressBar, QStackedWidget, QGraphicsOpacityEffect,
)

from app.views.UI.fondo_nocturno import FondoNocturno
from app.views.UI.pantalla import tamano_adaptado

_ESTILO_TARJETA = """
#tarjetaLogin {
    background: rgba(14, 17, 24, 140);
    border: 1px solid rgba(255, 255, 255, 30);
    border-radius: 18px;
}
QLabel#tituloLogin { color: #ffffff; font-size: 16px; font-weight: 600; }
QLabel#subtituloLogin, QLabel#ayudaLogin { color: #9aa0ac; font-size: 11px; }
QLabel[class="etiquetaCampo"] { color: #9aa0ac; font-size: 11.5px; }
QLineEdit {
    background: #12151d; border: 1px solid #2a303c; border-radius: 9px;
    padding: 9px 11px; color: #e7e9ee; font-size: 13px;
}
QLineEdit:focus { border: 1px solid #36d6c9; }
QPushButton#btnIngresar {
    background: #36d6c9; color: #06201d; border: none; border-radius: 9px;
    padding: 10px; font-weight: 600; font-size: 13.5px;
}
QPushButton#btnIngresar:hover { background: #4fe4d8; }
"""

_ESTILO_MARCA = """
QProgressBar { background: rgba(255,255,255,40); border: none; border-radius: 2px; }
QProgressBar::chunk { background: #36d6c9; border-radius: 2px; }
QLabel#estadoCarga { color: #9aa0ac; font-size: 11px; }
QPushButton#btnIniciar {
    background: #36d6c9; color: #06201d; border: none; border-radius: 9px;
    padding: 10px 26px; font-weight: 600; font-size: 13.5px;
}
QPushButton#btnIniciar:hover { background: #4fe4d8; }
"""

ANCHO_TARJETA = 320


class LoginView(QWidget):
    intento_login = Signal(str, str)  # usuario, clave

    def __init__(self, parent=None, espera_minima_ms=1500):
        super().__init__(parent)
        self.setWindowTitle("CAM - Centro de Monitoreo Inteligente")
        # ancha (panoramica), no angosta: la escena es un paisaje horizontal
        # (como la foto de referencia) - una ventana angosta y alta la
        # obligaba a recortar casi todo menos una tira vertical del medio
        self.resize(*tamano_adaptado(860, 540))

        fondo = FondoNocturno(self, animado=True, opacidad_superposicion=0.35)
        layout_raiz = QVBoxLayout(self)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.addWidget(fondo)

        # al abrir el programa se ve SOLO la marca con la barra de carga; cuando
        # el arranque termina aparece "Iniciar sesion" y recien al pulsarlo
        # entra el formulario a la derecha (la ventana es una sola, la escena
        # no cambia). Si se vuelve a mostrar tras "Cerrar sesion", el formulario
        # ya esta a la vista.
        self._t0 = time.monotonic()
        self._espera_minima_ms = espera_minima_ms
        layout_fondo = QHBoxLayout(fondo)
        layout_fondo.setContentsMargins(40, 0, 40, 0)
        layout_fondo.addStretch(1)
        layout_fondo.addLayout(self._armar_marca())
        layout_fondo.addStretch(1)

        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaLogin")
        tarjeta.setFixedWidth(ANCHO_TARJETA)
        tarjeta.setStyleSheet(_ESTILO_TARJETA)
        layout_tarjeta = QVBoxLayout(tarjeta)
        layout_tarjeta.setContentsMargins(26, 28, 26, 24)
        layout_tarjeta.setSpacing(4)

        titulo = QLabel("Bienvenido")
        titulo.setObjectName("tituloLogin")
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_tarjeta.addWidget(titulo)

        subtitulo = QLabel("Ingresa con tu cuenta para continuar")
        subtitulo.setObjectName("subtituloLogin")
        subtitulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_tarjeta.addWidget(subtitulo)
        layout_tarjeta.addSpacing(18)

        etiqueta_usuario = QLabel("Usuario")
        etiqueta_usuario.setProperty("class", "etiquetaCampo")
        layout_tarjeta.addWidget(etiqueta_usuario)
        self.campo_usuario = QLineEdit()
        self.campo_usuario.setPlaceholderText("admin / vigilante")
        layout_tarjeta.addWidget(self.campo_usuario)
        layout_tarjeta.addSpacing(10)

        etiqueta_clave = QLabel("Contraseña")
        etiqueta_clave.setProperty("class", "etiquetaCampo")
        layout_tarjeta.addWidget(etiqueta_clave)
        self.campo_clave = QLineEdit()
        self.campo_clave.setEchoMode(QLineEdit.EchoMode.Password)
        self.campo_clave.setPlaceholderText("123456")
        layout_tarjeta.addWidget(self.campo_clave)
        layout_tarjeta.addSpacing(16)

        etiqueta_qr = QLabel("Escaneá con la app CAM")
        etiqueta_qr.setObjectName("ayudaLogin")
        etiqueta_qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_tarjeta.addWidget(etiqueta_qr)
        self.lbl_qr = QLabel()
        self.lbl_qr.setFixedSize(110, 110)
        self.lbl_qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_tarjeta.addWidget(self.lbl_qr, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout_tarjeta.addSpacing(16)

        self.btn_ingresar = QPushButton("Ingresar")
        self.btn_ingresar.setObjectName("btnIngresar")
        self.btn_ingresar.clicked.connect(self._emitir_login)
        layout_tarjeta.addWidget(self.btn_ingresar)

        self.campo_clave.returnPressed.connect(self._emitir_login)

        ayuda = QLabel("Usuarios demo: admin / 123456  —  vigilante / 123456")
        ayuda.setObjectName("ayudaLogin")
        ayuda.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ayuda.setWordWrap(True)
        layout_tarjeta.addSpacing(14)
        layout_tarjeta.addWidget(ayuda)

        # la tarjeta va dentro de un contenedor cuyo ancho se anima de 0 al
        # ancho de la tarjeta: asi la marca se desliza sola hacia la izquierda
        self.contenedor_tarjeta = QWidget()
        self.contenedor_tarjeta.setStyleSheet("background: transparent;")
        fila_tarjeta = QHBoxLayout(self.contenedor_tarjeta)
        fila_tarjeta.setContentsMargins(0, 0, 0, 0)
        fila_tarjeta.addWidget(tarjeta, alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.contenedor_tarjeta.hide()
        layout_fondo.addWidget(self.contenedor_tarjeta)

    def _armar_marca(self):
        columna = QVBoxLayout()
        columna.setSpacing(0)
        columna.addStretch(1)
        titulo = QLabel(
            '<span style="color:#ffffff;">C</span>'
            '<span style="color:#36d6c9;">A</span>'
            '<span style="color:#ffffff;">M</span>'
        )
        titulo.setTextFormat(Qt.TextFormat.RichText)
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        titulo.setStyleSheet("font-size: 42px; font-weight: 700; letter-spacing: 6px;")
        columna.addWidget(titulo)
        subtitulo = QLabel("Sistema inteligente de videovigilancia y auditoría")
        subtitulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitulo.setWordWrap(True)
        subtitulo.setFixedWidth(260)
        subtitulo.setStyleSheet("color: #9aa0ac; font-size: 12px;")
        columna.addWidget(subtitulo, alignment=Qt.AlignmentFlag.AlignHCenter)
        columna.addSpacing(26)

        # pagina 0: barra de carga; pagina 1: boton "Iniciar sesion"
        self.accion = QStackedWidget()
        self.accion.setFixedSize(260, 62)
        self.accion.setStyleSheet(_ESTILO_MARCA)
        retener = self.accion.sizePolicy()
        retener.setRetainSizeWhenHidden(True)
        self.accion.setSizePolicy(retener)
        pagina_carga = QWidget()
        v = QVBoxLayout(pagina_carga)
        v.setContentsMargins(0, 18, 0, 0)
        barra = QProgressBar()
        barra.setRange(0, 0)  # indeterminado: no sabemos cuanto tarda el arranque real
        barra.setFixedSize(220, 4)
        barra.setTextVisible(False)
        v.addWidget(barra, alignment=Qt.AlignmentFlag.AlignHCenter)
        estado = QLabel("Preparando el sistema…")
        estado.setObjectName("estadoCarga")
        estado.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(estado)
        self.accion.addWidget(pagina_carga)
        pagina_boton = QWidget()
        v2 = QVBoxLayout(pagina_boton)
        v2.setContentsMargins(0, 8, 0, 0)
        self.btn_iniciar = QPushButton("Iniciar sesión")
        self.btn_iniciar.setObjectName("btnIniciar")
        self.btn_iniciar.setDefault(True)
        self.btn_iniciar.clicked.connect(self._mostrar_formulario)
        v2.addWidget(self.btn_iniciar, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.accion.addWidget(pagina_boton)
        columna.addWidget(self.accion, alignment=Qt.AlignmentFlag.AlignHCenter)
        columna.addStretch(1)
        return columna

    def listo(self):
        """El arranque (base de datos, primera cuenta) ya termino: muestra el
        boton "Iniciar sesion", pero no antes de la espera minima, para que la
        pantalla de carga no parpadee cuando todo ya estaba listo."""
        if not self.contenedor_tarjeta.isHidden():
            return
        espera = max(0, self._espera_minima_ms - int((time.monotonic() - self._t0) * 1000))
        QTimer.singleShot(espera, self._mostrar_boton)

    def _mostrar_boton(self):
        self.accion.setCurrentIndex(1)
        self.btn_iniciar.setFocus()

    def _mostrar_formulario(self):
        self.accion.hide()
        self.contenedor_tarjeta.show()
        efecto = QGraphicsOpacityEffect(self.contenedor_tarjeta)
        self.contenedor_tarjeta.setGraphicsEffect(efecto)
        ancho = QPropertyAnimation(self.contenedor_tarjeta, b"maximumWidth", self)
        ancho.setDuration(450)
        ancho.setEasingCurve(QEasingCurve.Type.OutCubic)
        ancho.setStartValue(0)
        ancho.setEndValue(ANCHO_TARJETA)
        aparecer = QPropertyAnimation(efecto, b"opacity", self)
        aparecer.setDuration(450)
        aparecer.setStartValue(0.0)
        aparecer.setEndValue(1.0)
        aparecer.finished.connect(lambda: self.contenedor_tarjeta.setGraphicsEffect(None))
        aparecer.finished.connect(self.campo_usuario.setFocus)
        ancho.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        aparecer.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._animaciones = (ancho, aparecer)

    def _emitir_login(self):
        self.intento_login.emit(self.campo_usuario.text().strip(), self.campo_clave.text())

    def mostrar_error(self, mensaje):
        QMessageBox.warning(self, "No se pudo iniciar sesion", mensaje)

    def set_codigo_qr(self, png_bytes):
        from PySide6.QtGui import QPixmap
        pixmap = QPixmap()
        pixmap.loadFromData(png_bytes)
        self.lbl_qr.setPixmap(pixmap.scaled(110, 110))
