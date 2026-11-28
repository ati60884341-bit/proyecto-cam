from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSpinBox, QWidget

TIPOS_INCIDENCIA = ["Sabotaje", "Panico", "Fatiga", "Manual", "ComandoVoz", "Amenaza"]
MINUTOS_MAXIMOS = 525600


class FiltrosPantalla(QWidget):
    """Fila de filtros de una pantalla (zona, tipo, solo sin atender, ultimos N minutos). `poner` y `set_zonas` NO
    emiten `cambiado`: solo lo emite un cambio del usuario (asi Jarvis puede fijar los filtros sin recargar dos
    veces)."""

    cambiado = pyqtSignal()

    def __init__(self, con_tipo=False, con_sin_atender=False, parent=None):
        super().__init__(parent)
        self._quieto = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Zona"))
        self.combo_zona = QComboBox()
        self.combo_zona.addItem("Todas", None)
        layout.addWidget(self.combo_zona)
        self.combo_tipo = None
        if con_tipo:
            layout.addWidget(QLabel("Tipo"))
            self.combo_tipo = QComboBox()
            self.combo_tipo.addItem("Todos", None)
            for tipo in TIPOS_INCIDENCIA:
                self.combo_tipo.addItem(tipo, tipo)
            layout.addWidget(self.combo_tipo)
        self.chk_sin_atender = None
        if con_sin_atender:
            self.chk_sin_atender = QCheckBox("Solo sin atender")
            layout.addWidget(self.chk_sin_atender)
        layout.addWidget(QLabel("Últimos N min (0 = todo)"))
        self.spin_minutos = QSpinBox()
        self.spin_minutos.setRange(0, MINUTOS_MAXIMOS)
        layout.addWidget(self.spin_minutos)
        layout.addStretch()

        self.combo_zona.currentIndexChanged.connect(self._avisar)
        if self.combo_tipo is not None:
            self.combo_tipo.currentIndexChanged.connect(self._avisar)
        if self.chk_sin_atender is not None:
            self.chk_sin_atender.toggled.connect(self._avisar)
        self.spin_minutos.valueChanged.connect(self._avisar)

    def _avisar(self, *_):
        if not self._quieto:
            self.cambiado.emit()

    def set_zonas(self, nombres):
        actual = self.combo_zona.currentData()
        self._quieto = True
        try:
            self.combo_zona.clear()
            self.combo_zona.addItem("Todas", None)
            for nombre in nombres:
                self.combo_zona.addItem(nombre, nombre)
            indice = self.combo_zona.findData(actual) if actual else 0
            self.combo_zona.setCurrentIndex(max(indice, 0))
        finally:
            self._quieto = False

    def valores(self):
        valores = {"zona": self.combo_zona.currentData()}
        if self.combo_tipo is not None:
            valores["tipo"] = self.combo_tipo.currentData()
        if self.chk_sin_atender is not None:
            valores["solo_sin_atender"] = self.chk_sin_atender.isChecked()
        valores["minutos"] = self.spin_minutos.value() or None
        return valores

    def poner(self, zona=None, tipo=None, solo_sin_atender=False, minutos=None):
        self._quieto = True
        try:
            self.combo_zona.setCurrentIndex(max(self.combo_zona.findData(zona), 0) if zona else 0)
            if self.combo_tipo is not None:
                self.combo_tipo.setCurrentIndex(max(self.combo_tipo.findData(tipo), 0) if tipo else 0)
            if self.chk_sin_atender is not None:
                self.chk_sin_atender.setChecked(bool(solo_sin_atender))
            self.spin_minutos.setValue(int(minutos) if minutos else 0)
        finally:
            self._quieto = False
