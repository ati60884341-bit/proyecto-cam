from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

MAXIMO_FICHAS = 6

_ESTILO = """
QFrame#fichaEvento { background: #16202c; border: 1px solid #243242; border-radius: 8px; }
QFrame#fichaEvento[pendiente="true"] { border: 1px solid #d64545; }
QFrame#fichaEvento QLabel { background: transparent; border: none; }
"""


def hace(fecha, ahora):
    """'Ahora', 'Hace 2 min', 'Hace 1 h', 'Hace 3 d'."""
    segundos = max(0, int((ahora - fecha).total_seconds()))
    if segundos < 60:
        return "Ahora"
    if segundos < 3600:
        return f"Hace {segundos // 60} min"
    if segundos < 86400:
        return f"Hace {segundos // 3600} h"
    return f"Hace {segundos // 86400} d"


class _Ficha(QFrame):
    clic = Signal()

    def __init__(self, evento, ahora):
        super().__init__()
        self.setObjectName("fichaEvento")
        self.setProperty("pendiente", "false" if evento["Atendida"] else "true")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 6, 10, 6)
        v.setSpacing(0)
        self.lbl_tipo = QLabel(evento["Tipo"])
        self.lbl_tipo.setStyleSheet("color: #e7e9ee; font-size: 12px; font-weight: bold;")
        self.lbl_zona = QLabel(evento["Zona"])
        self.lbl_zona.setStyleSheet("color: #9aa6b3; font-size: 11px;")
        self.lbl_hora = QLabel(hace(evento["FechaHora"], ahora))
        self.lbl_hora.setStyleSheet("color: #7f93a0; font-size: 11px;")
        for etiqueta in (self.lbl_tipo, self.lbl_zona, self.lbl_hora):
            v.addWidget(etiqueta)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clic.emit()
        super().mouseReleaseEvent(event)


class TiraEventos(QWidget):
    """Los ultimos eventos (incidencias) en una fila sobre las camaras; en rojo los que nadie ha atendido."""
    abrir = Signal()  # pulsar una ficha: ir a la pantalla de Incidencias

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(_ESTILO)
        self.fichas = []
        self._fila = QHBoxLayout(self)
        self._fila.setContentsMargins(0, 0, 0, 0)
        self._fila.setSpacing(8)
        self.lbl_vacio = QLabel("Sin eventos recientes")
        self.lbl_vacio.setStyleSheet("color: #7f93a0; font-size: 12px;")
        self._fila.addWidget(self.lbl_vacio)
        self._fila.addStretch(1)

    def set_eventos(self, eventos, ahora=None):
        ahora = ahora or datetime.now()
        for ficha in self.fichas:
            self._fila.removeWidget(ficha)
            ficha.deleteLater()
        self.fichas = []
        for evento in eventos[:MAXIMO_FICHAS]:
            ficha = _Ficha(evento, ahora)
            ficha.clic.connect(self.abrir.emit)
            self._fila.insertWidget(len(self.fichas), ficha)
            self.fichas.append(ficha)
        self.lbl_vacio.setVisible(not self.fichas)
