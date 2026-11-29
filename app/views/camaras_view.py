from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QLabel, QLineEdit,
    QComboBox, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
)

from app.deteccion.perfil_onvif import enmascarar_url

MARCAS = ["Hikvision", "Dahua", "Tapo", "Imou", "EZVIZ", "Reolink", "Uniview", "Axis", "Hanwha", "Amcrest", "WebcamUSB",
          "Generico"]
COLUMNAS = ["ID", "Zona", "Nombre", "Marca", "Modelo", "Tipo", "Conexion", "URL / Indice", "Acceso", "Estado"]
COLUMNAS_ALIAS = ["ID", "Zona", "Alias"]


class CamarasView(QWidget):
    """Alta de camaras (adaptador universal multimarca): cualquier camara IP
    de cualquier marca entra por RTSP; las webcams locales, por USB."""

    agregar_solicitado = pyqtSignal(dict)
    quitar_solicitado = pyqtSignal(int)
    refrescar_solicitado = pyqtSignal()
    agregar_alias_solicitado = pyqtSignal(dict)    # {"zona", "alias"}
    quitar_alias_solicitado = pyqtSignal(int)      # IdAlias
    radar_solicitado = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._permitido_quitar = False
        self._permitido_alias = False
        layout = QVBoxLayout(self)

        grupo = QGroupBox("Agregar camara (cualquier marca)")
        formulario = QFormLayout(grupo)

        self.campo_zona = QComboBox()
        self.campo_zona.setEditable(True)
        self.campo_zona.setPlaceholderText("Ingreso / Patio / ... o una zona nueva")
        formulario.addRow("Zona:", self.campo_zona)

        self.campo_nombre = QLineEdit()
        self.campo_nombre.setPlaceholderText("Ej: Cam-Deposito-01")
        formulario.addRow("Nombre:", self.campo_nombre)

        self.campo_marca = QComboBox()
        self.campo_marca.setEditable(True)               # cualquier marca (la BD ya no la limita tras el script 08)
        self.campo_marca.addItems(MARCAS)
        formulario.addRow("Marca:", self.campo_marca)

        self.campo_tipo = QComboBox()
        self.campo_tipo.addItems(["RTSP", "USB"])
        self.campo_tipo.currentTextChanged.connect(self._actualizar_placeholder_url)
        formulario.addRow("Conexion:", self.campo_tipo)

        self.campo_url = QLineEdit()
        formulario.addRow("URL RTSP / indice USB:", self.campo_url)
        self._actualizar_placeholder_url("RTSP")

        self.btn_agregar = QPushButton("Agregar camara")
        self.btn_agregar.clicked.connect(self._emitir_agregar)
        formulario.addRow(self.btn_agregar)

        layout.addWidget(grupo)

        encabezado = QHBoxLayout()
        encabezado.addWidget(QLabel("Camaras registradas"))
        encabezado.addStretch()

        # el boton va en esta fila (y no debajo de la tabla) para que
        # siempre se vea, sin importar el alto de la ventana: la tabla usa
        # el resto del espacio y puede dejar muy poco lugar mas abajo
        self.btn_quitar = QPushButton("Quitar camara seleccionada")
        self.btn_quitar.setStyleSheet(
            "QPushButton { background:#7a1f1f; color:white; } QPushButton:disabled { background:#3a3a3a; color:#888; }"
        )
        self.btn_quitar.setEnabled(False)
        self.btn_quitar.clicked.connect(self._emitir_quitar)
        encabezado.addWidget(self.btn_quitar)

        self.btn_radar = QPushButton("Buscar cámaras (Radar)")
        self.btn_radar.clicked.connect(self.radar_solicitado.emit)
        encabezado.addWidget(self.btn_radar)

        btn_refrescar = QPushButton("Actualizar")
        btn_refrescar.clicked.connect(self.refrescar_solicitado.emit)
        encabezado.addWidget(btn_refrescar)
        layout.addLayout(encabezado)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.itemSelectionChanged.connect(self._actualizar_boton_quitar)
        layout.addWidget(self.tabla)
        layout.addWidget(self._crear_grupo_alias())

    def _crear_grupo_alias(self):
        """Otros nombres para cada zona ("deposito" para el Patio): Jarvis los entiende ademas de los de fabrica. Solo
        el Administrador los crea o quita (cambian como se interpreta una orden hablada)."""
        grupo = QGroupBox("Alias de zona (como la llamas por voz)")
        layout = QVBoxLayout(grupo)

        self.edicion_alias = QWidget()
        fila = QHBoxLayout(self.edicion_alias)
        fila.setContentsMargins(0, 0, 0, 0)
        self.combo_alias_zona = QComboBox()
        self.campo_alias = QLineEdit()
        self.campo_alias.setPlaceholderText("Ej: deposito (3 a 40 letras, sin numeros)")
        self.campo_alias.returnPressed.connect(self._emitir_agregar_alias)
        self.btn_agregar_alias = QPushButton("Agregar alias")
        self.btn_agregar_alias.clicked.connect(self._emitir_agregar_alias)
        self.btn_quitar_alias = QPushButton("Quitar alias seleccionado")
        self.btn_quitar_alias.setEnabled(False)
        self.btn_quitar_alias.clicked.connect(self._emitir_quitar_alias)
        fila.addWidget(QLabel("Zona:"))
        fila.addWidget(self.combo_alias_zona)
        fila.addWidget(self.campo_alias, 1)
        fila.addWidget(self.btn_agregar_alias)
        fila.addWidget(self.btn_quitar_alias)
        layout.addWidget(self.edicion_alias)

        self.tabla_alias = QTableWidget(0, len(COLUMNAS_ALIAS))
        self.tabla_alias.setHorizontalHeaderLabels(COLUMNAS_ALIAS)
        self.tabla_alias.setColumnHidden(0, True)
        self.tabla_alias.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabla_alias.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla_alias.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_alias.setMaximumHeight(130)
        self.tabla_alias.itemSelectionChanged.connect(self._actualizar_boton_quitar_alias)
        layout.addWidget(self.tabla_alias)
        return grupo

    def _emitir_agregar_alias(self):
        alias = self.campo_alias.text().strip()
        if not alias:
            QMessageBox.warning(self, "Falta el alias", "Escriba el alias que quiere darle a la zona.")
            return
        self.agregar_alias_solicitado.emit({"zona": self.combo_alias_zona.currentText(), "alias": alias})

    def _emitir_quitar_alias(self):
        filas = self.tabla_alias.selectionModel().selectedRows()
        if filas and self._permitido_alias:
            self.quitar_alias_solicitado.emit(int(self.tabla_alias.item(filas[0].row(), 0).text()))

    def _actualizar_boton_quitar_alias(self):
        self.btn_quitar_alias.setEnabled(self._permitido_alias and self.tabla_alias.selectionModel().hasSelection())

    def permitir_radar(self, permitido):
        self.btn_radar.setVisible(permitido)

    def permitir_alias(self, permitido):
        """Solo el Administrador ve el formulario; los demas ven la lista (de solo lectura)."""
        self._permitido_alias = permitido
        self.edicion_alias.setVisible(permitido)
        self._actualizar_boton_quitar_alias()

    def cargar_alias(self, filas):
        self.tabla_alias.setRowCount(0)
        for fila, a in enumerate(filas):
            self.tabla_alias.insertRow(fila)
            for columna, valor in enumerate((a["IdAlias"], a["Zona"], a["Alias"])):
                self.tabla_alias.setItem(fila, columna, QTableWidgetItem(str(valor)))

    def limpiar_alias(self):
        self.campo_alias.clear()

    def _actualizar_placeholder_url(self, tipo):
        if tipo == "USB":
            self.campo_url.setPlaceholderText("0  (indice de la webcam, normalmente 0)")
        else:
            self.campo_url.setPlaceholderText("rtsp://usuario:clave@192.168.1.50:554/stream1")

    def _emitir_agregar(self):
        zona = self.campo_zona.currentText().strip()
        nombre = self.campo_nombre.text().strip()
        url = self.campo_url.text().strip()
        if not zona or not nombre or not url:
            QMessageBox.warning(self, "Faltan datos", "Complete zona, nombre y URL/indice de la camara.")
            return
        self.agregar_solicitado.emit({
            "zona": zona,
            "nombre": nombre,
            "marca": self.campo_marca.currentText(),
            "tipo_conexion": self.campo_tipo.currentText(),
            "url": url,
        })
        self.campo_nombre.clear()
        self.campo_url.clear()

    def _emitir_quitar(self):
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            QMessageBox.information(self, "Quitar camara", "Seleccione una camara de la tabla primero.")
            return
        id_camara = int(self.tabla.item(filas[0].row(), 0).text())
        self.quitar_solicitado.emit(id_camara)

    def _actualizar_boton_quitar(self):
        # currentRow() no se resetea al deseleccionar (son conceptos
        # distintos en Qt): hay que usar hasSelection() para saber de
        # verdad si hay una fila elegida
        self.btn_quitar.setEnabled(self._permitido_quitar and self.tabla.selectionModel().hasSelection())

    def permitir_quitar(self, permitido):
        self._permitido_quitar = permitido
        self.btn_quitar.setVisible(permitido)
        self._actualizar_boton_quitar()

    def set_zonas_disponibles(self, zonas):
        actual = self.campo_zona.currentText()
        self.campo_zona.clear()
        self.campo_zona.addItems(zonas)
        if actual:
            self.campo_zona.setCurrentText(actual)
        actual_alias = self.combo_alias_zona.currentText()
        self.combo_alias_zona.clear()
        self.combo_alias_zona.addItems(zonas)
        if actual_alias:
            self.combo_alias_zona.setCurrentText(actual_alias)

    def cargar(self, camaras):
        self.tabla.setRowCount(0)
        for fila, c in enumerate(camaras):
            self.tabla.insertRow(fila)
            valores = [
                c["IdCamara"], c["Zona"], c["Nombre"], c["Marca"], c.get("Modelo"), c.get("Categoria"),
                c["TipoConexion"], enmascarar_url(c["UrlConexion"]), c.get("Acceso"), c["Estado"],
            ]
            for columna, valor in enumerate(valores):
                self.tabla.setItem(fila, columna, QTableWidgetItem("" if valor is None else str(valor)))
