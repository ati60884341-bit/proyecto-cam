from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton


class TarjetaConfirmacion(QFrame):
    """Tarjeta global de la ventana principal: lo que Jarvis propone hacer, la cuenta regresiva y los botones
    Aceptar / Cancelar (spec 5.3). No decide nada: el controlador la muestra, la actualiza y la oculta."""

    aceptada = pyqtSignal()
    cancelada = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._descripcion = None
        self.setObjectName("tarjetaConfirmacion")
        self.setStyleSheet(
            "#tarjetaConfirmacion { background: #ffe9a8; border-bottom: 2px solid #c79100; }"
            "#tarjetaConfirmacion QLabel { color: #3d2c00; font-weight: bold; }"
        )
        layout = QHBoxLayout(self)
        self.lbl_texto = QLabel("")
        layout.addWidget(self.lbl_texto, stretch=1)
        self.btn_aceptar = QPushButton("Aceptar")
        self.btn_aceptar.setStyleSheet("background: #2e7d32; color: white; font-weight: bold; padding: 6px 14px;")
        self.btn_aceptar.clicked.connect(self.aceptada.emit)
        layout.addWidget(self.btn_aceptar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setStyleSheet("background: #e0e0e0; color: #222; padding: 6px 14px;")
        self.btn_cancelar.clicked.connect(self.cancelada.emit)
        layout.addWidget(self.btn_cancelar)
        self.hide()

    def mostrar(self, descripcion, segundos):
        self._descripcion = descripcion
        self._poner_texto(segundos)
        self.show()

    def actualizar_segundos(self, segundos):
        if self._descripcion is not None and not self.isHidden():
            self._poner_texto(segundos)

    def ocultar(self):
        self._descripcion = None
        self.hide()

    def _poner_texto(self, segundos):
        self.lbl_texto.setText(f"{self._descripcion} — ¿lo hago? ({segundos} s)")
