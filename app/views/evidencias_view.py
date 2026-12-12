from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QPushButton, QLabel,
    QHeaderView,
)

from app.views.UI.filtros_pantalla import FiltrosPantalla

COLUMNAS = ["ID", "Zona", "Tipo", "Archivo", "Firma SHA-256", "Fecha", "Usuario"]


class EvidenciasView(QWidget):
    refrescar_solicitado = Signal()
    filtros_cambiados = Signal()   # solo por cambios del usuario
    ver_solicitado = Signal(int)
    eliminar_solicitado = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        encabezado = QHBoxLayout()
        encabezado.addWidget(QLabel("Evidencias capturadas (firmadas con SHA-256, cadena de custodia legal)"))
        btn_refrescar = QPushButton("Actualizar")
        btn_refrescar.clicked.connect(self.refrescar_solicitado.emit)
        encabezado.addWidget(btn_refrescar)
        layout.addLayout(encabezado)

        self._filtros = FiltrosPantalla()
        self.combo_zona = self._filtros.combo_zona
        self.spin_minutos = self._filtros.spin_minutos
        self._filtros.cambiado.connect(self.filtros_cambiados.emit)
        layout.addWidget(self._filtros)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tabla)

        fila_botones = QHBoxLayout()
        self.btn_ver = QPushButton("Ver imagen")
        # metodos, no lambdas que capturen `self`: crean un ciclo y la vista se destruye tras la QApplication (Qt aborta al azar)
        self.btn_ver.clicked.connect(self._emitir_ver)
        fila_botones.addWidget(self.btn_ver)
        self.btn_eliminar = QPushButton("Eliminar (solo Administrador)")
        self.btn_eliminar.clicked.connect(self._emitir_eliminar)
        fila_botones.addWidget(self.btn_eliminar)
        layout.addLayout(fila_botones)


    def set_zonas(self, nombres):
        self._filtros.set_zonas(nombres)

    def filtros(self):
        return self._filtros.valores()

    def set_filtros(self, **filtros):
        self._filtros.poner(**filtros)

    def seleccionar_fila_por_id(self, identificador):
        for fila in range(self.tabla.rowCount()):
            if int(self.tabla.item(fila, 0).text()) == int(identificador):
                self.tabla.setCurrentCell(fila, 0)
                self.tabla.selectRow(fila)
                return True
        return False

    def seleccionar_primera_fila(self):
        if self.tabla.rowCount() == 0:
            return False
        self.tabla.setCurrentCell(0, 0)
        self.tabla.selectRow(0)
        return True

    def cargar(self, evidencias):
        self.tabla.setRowCount(0)
        for fila, ev in enumerate(evidencias):
            self.tabla.insertRow(fila)
            valores = [
                ev["IdEvidencia"], ev["Zona"], ev["TipoArchivo"], ev["RutaArchivo"],
                ev["HashSHA256"], str(ev["FechaCaptura"])[:19], ev["Usuario"] or "",
            ]
            for columna, valor in enumerate(valores):
                self.tabla.setItem(fila, columna, QTableWidgetItem(str(valor)))

    def _emitir_ver(self):
        self._emitir(self.ver_solicitado)

    def _emitir_eliminar(self):
        self._emitir(self.eliminar_solicitado)

    def _emitir(self, senal):
        fila = self.tabla.currentRow()
        if fila < 0:
            return
        id_evidencia = int(self.tabla.item(fila, 0).text())
        senal.emit(id_evidencia)

    def permitir_eliminar(self, permitido):
        self.btn_eliminar.setVisible(permitido)
