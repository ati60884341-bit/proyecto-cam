from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

_ESTILO = """
QFrame#barraEstado { background: #0b1622; border-top: 1px solid rgba(54, 214, 201, 50); }
QFrame#barraEstado QLabel { color: #8fa3ad; font-size: 12px; background: transparent; }
QPushButton#btnSilenciarAlarma { padding: 4px 14px; border-radius: 12px; }
"""
_ESTILO_ALARMA = "background:#c0392b; color:white; font-weight:bold; border:2px solid #ff6b5b; padding:4px 14px;"
_JARVIS = {"reposo": "en reposo", "escuchando": "escuchando", "pensando": "pensando", "hablando": "hablando",
           "apagado": "apagado"}


class BarraEstado(QFrame):
    """Barra de abajo, visible en todas las pantallas: estado general, estado de Jarvis y 'Silenciar alarma'."""
    silenciar = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("barraEstado")
        self.setStyleSheet(_ESTILO)
        self.setFixedHeight(34)
        fila = QHBoxLayout(self)
        fila.setContentsMargins(14, 0, 14, 0)
        fila.setSpacing(14)
        self.lbl_estado = QLabel("Todo en orden")
        fila.addWidget(self.lbl_estado)
        fila.addStretch(1)
        self.lbl_jarvis = QLabel("Jarvis: en reposo")
        fila.addWidget(self.lbl_jarvis)
        self.btn_silenciar = QPushButton("Silenciar alarma")
        self.btn_silenciar.setObjectName("btnSilenciarAlarma")
        self.btn_silenciar.setEnabled(False)
        self.btn_silenciar.clicked.connect(self.silenciar.emit)
        fila.addWidget(self.btn_silenciar)

    def set_alarma(self, sonando, zonas=()):
        if sonando:
            zonas = ", ".join(zonas)
            self.btn_silenciar.setText(f"SILENCIAR ALARMA - camara tapada: {zonas}")
            self.btn_silenciar.setStyleSheet(_ESTILO_ALARMA)
            self.lbl_estado.setText(f"Alarma: camara tapada en {zonas}")
        else:
            self.btn_silenciar.setText("Silenciar alarma")
            self.btn_silenciar.setStyleSheet("")
            self.lbl_estado.setText("Todo en orden")
        self.btn_silenciar.setEnabled(sonando)

    def set_jarvis(self, estado):
        self.lbl_jarvis.setText(f"Jarvis: {_JARVIS.get(estado, estado)}")
