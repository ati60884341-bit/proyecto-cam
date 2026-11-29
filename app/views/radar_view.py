"""Radar de camaras (vista): barrido animado, tabla de equipos con su icono, registro en una zona y credenciales.

Todo texto que viene de la red se muestra como TEXTO PLANO (nunca HTML). La vista no escanea: emite senales y el controlador
hace el trabajo."""
import math
import re
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QConicalGradient, QPainter, QPen
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from app.views.UI.iconos_camara import icono

COLUMNAS = ["", "IP", "Marca", "Modelo", "Tipo", "Acceso", "Confianza", "Motivo"]
TIPOS = {"fija": "Cámara fija", "ptz": "Cámara PTZ", "camara": "Cámara (tipo por confirmar)", "nvr": "NVR", "dvr": "DVR",
         "canal_dvr": "Canal de DVR/NVR", "desconocida": "Desconocido"}
ACCESOS = {"completo": "Acceso completo", "sin_credenciales": "Pide usuario y clave", "sin_onvif": "ONVIF no disponible"}
COLORES = {"fija": "#3a7bd5", "ptz": "#d58a3a", "camara": "#4aa3a3", "nvr": "#2f9e6b", "dvr": "#9b59b6",
           "canal_dvr": "#d5a33a", "desconocida": "#8a93a3"}
_CANAL = re.compile(r"canal (\d+)")


def _canal_de(d: dict) -> Optional[int]:
    coincidencia = _CANAL.search(str((d.get("motivos") or {}).get("canal", "")))
    return int(coincidencia.group(1)) if coincidencia else None


def _clave(d: dict) -> str:
    canal = _canal_de(d)
    return f"{d.get('ip')}#{canal}" if canal is not None else str(d.get("ip"))


class RadarWidget(QWidget):
    """El barrido: circulos concentricos, un sector que gira mientras se escanea y un punto de color por equipo."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self._angulo = 0.0
        self._equipos: dict = {}                       # clave -> (angulo, radio, categoria)
        self._temporizador = QTimer(self)
        self._temporizador.setInterval(40)
        self._temporizador.timeout.connect(self._avanzar)

    @property
    def activo(self) -> bool:
        return self._temporizador.isActive()

    @property
    def cantidad_de_equipos(self) -> int:
        return len(self._equipos)

    def iniciar(self):
        self._temporizador.start()

    def detener(self):
        self._temporizador.stop()
        self.update()

    def limpiar(self):
        self._equipos.clear()
        self.update()

    def agregar(self, clave: str, ip: str, categoria: str):
        """Coloca el equipo en un punto fijo (el mismo siempre para la misma IP)."""
        semilla = sum(ord(c) * (i + 1) for i, c in enumerate(clave))
        self._equipos[clave] = ((semilla * 47) % 360, 0.35 + (semilla % 55) / 100.0, categoria)
        self.update()

    def _avanzar(self):
        self._angulo = (self._angulo + 6.0) % 360.0
        self.update()

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lado = min(self.width(), self.height()) - 16
        centro = QPointF(self.width() / 2, self.height() / 2)
        radio = lado / 2
        p.fillRect(self.rect(), QColor("#10151c"))
        p.setPen(QPen(QColor("#2a4a3a"), 1))
        for fraccion in (0.25, 0.5, 0.75, 1.0):
            p.drawEllipse(centro, radio * fraccion, radio * fraccion)
        p.drawLine(QPointF(centro.x() - radio, centro.y()), QPointF(centro.x() + radio, centro.y()))
        p.drawLine(QPointF(centro.x(), centro.y() - radio), QPointF(centro.x(), centro.y() + radio))
        if self.activo:
            gradiente = QConicalGradient(centro, -self._angulo)
            gradiente.setColorAt(0.0, QColor(60, 220, 120, 140))
            gradiente.setColorAt(0.12, QColor(60, 220, 120, 0))
            p.setBrush(QBrush(gradiente))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(centro, radio, radio)
        for angulo, fraccion, categoria in self._equipos.values():
            x = centro.x() + math.cos(math.radians(angulo)) * radio * fraccion
            y = centro.y() + math.sin(math.radians(angulo)) * radio * fraccion
            p.setBrush(QBrush(QColor(COLORES.get(categoria, COLORES["desconocida"]))))
            p.setPen(QPen(QColor("#e8eef7"), 1))
            p.drawEllipse(QRectF(x - 6, y - 6, 12, 12))
        p.end()


class RadarView(QWidget):
    escanear_solicitado = pyqtSignal(str)            # rango
    cancelar_solicitado = pyqtSignal()
    registrar_solicitado = pyqtSignal(dict)          # {"ip", "zona"[, "canal"]}
    credenciales_solicitadas = pyqtSignal(dict)      # {"ip", "usuario", "clave"}
    demo_alternado = pyqtSignal(bool)                # modo demostracion (equipos de prueba)

    def __init__(self, parent=None):
        super().__init__(parent)
        raiz = QVBoxLayout(self)

        self.panel_escaneo = QWidget()
        fila = QHBoxLayout(self.panel_escaneo)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(QLabel("Red a escanear:"))
        self.campo_rango = QLineEdit()
        self.campo_rango.setPlaceholderText("192.168.1.0/24")
        self.btn_escanear = QPushButton("Escanear")
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setEnabled(False)
        self.btn_escanear.clicked.connect(self._emitir_escanear)
        self.campo_rango.returnPressed.connect(self._emitir_escanear)
        self.btn_cancelar.clicked.connect(self.cancelar_solicitado.emit)
        self.chk_demo = QCheckBox("Modo demostración (equipos de prueba)")
        self.chk_demo.toggled.connect(self.demo_alternado.emit)
        for w in (self.campo_rango, self.btn_escanear, self.btn_cancelar, self.chk_demo):
            fila.addWidget(w)
        raiz.addWidget(self.panel_escaneo)

        centro = QHBoxLayout()
        self.radar = RadarWidget()
        centro.addWidget(self.radar)
        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.setIconSize(QSize(28, 28))
        self.tabla.verticalHeader().setDefaultSectionSize(34)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        centro.addWidget(self.tabla, 1)
        raiz.addLayout(centro, 1)

        self.panel_registro = QGroupBox("Registrar el equipo seleccionado")
        f2 = QHBoxLayout(self.panel_registro)
        self.combo_zona = QComboBox()
        self.combo_zona.setEditable(True)
        self.btn_registrar = QPushButton("Registrar en esa zona")
        self.btn_registrar.clicked.connect(self._emitir_registrar)
        f2.addWidget(QLabel("Zona:"))
        f2.addWidget(self.combo_zona, 1)
        f2.addWidget(self.btn_registrar)
        raiz.addWidget(self.panel_registro)

        self.panel_credenciales = QGroupBox("Dar usuario y clave de la cámara (para su video y sus comandos)")
        f3 = QHBoxLayout(self.panel_credenciales)
        self.campo_usuario = QLineEdit()
        self.campo_usuario.setPlaceholderText("Usuario")
        self.campo_clave = QLineEdit()
        self.campo_clave.setPlaceholderText("Clave")
        self.campo_clave.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_credenciales = QPushButton("Dar credenciales")
        self.btn_credenciales.clicked.connect(self._emitir_credenciales)
        for w in (self.campo_usuario, self.campo_clave, self.btn_credenciales):
            f3.addWidget(w)
        raiz.addWidget(self.panel_credenciales)

        barra = QHBoxLayout()
        self.lbl_estado = QLabel("")
        self.lbl_catalogo = QLabel("")
        for etiqueta in (self.lbl_estado, self.lbl_catalogo):
            etiqueta.setTextFormat(Qt.TextFormat.PlainText)          # texto de la red: nunca HTML
        barra.addWidget(self.lbl_estado, 1)
        barra.addWidget(self.lbl_catalogo)
        raiz.addLayout(barra)

        self._filas: dict = {}                                       # clave -> fila

    # ---------------- lo que el controlador ordena ----------------
    def set_rango(self, texto):
        self.campo_rango.setText(texto or "")

    def set_zonas(self, zonas):
        actual = self.combo_zona.currentText()
        self.combo_zona.clear()
        self.combo_zona.addItems(list(zonas))
        self.combo_zona.setCurrentText(actual)

    def set_demo(self, activo: bool):
        """Marca o desmarca la casilla sin emitir la senal (el controlador la revierte si no se puede)."""
        self.chk_demo.blockSignals(True)
        self.chk_demo.setChecked(activo)
        self.chk_demo.blockSignals(False)

    def set_estado(self, texto):
        self.lbl_estado.setText(texto or "")

    def set_catalogo(self, texto):
        self.lbl_catalogo.setText(texto or "")

    def set_escaneando(self, escaneando: bool):
        self.btn_escanear.setEnabled(not escaneando)
        self.btn_cancelar.setEnabled(escaneando)
        if escaneando:
            self.radar.iniciar()
        else:
            self.radar.detener()

    def limpiar(self):
        self.tabla.setRowCount(0)
        self._filas.clear()
        self.radar.limpiar()

    def permitir_escanear(self, permitido: bool):
        for panel in (self.panel_escaneo, self.panel_registro, self.panel_credenciales):
            panel.setVisible(permitido)

    def mostrar_dispositivo(self, d: dict):
        clave = _clave(d)
        fila = self._filas.get(clave)
        if fila is None:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            self._filas[clave] = fila
        categoria = d.get("categoria") or "desconocida"
        celdas = ["", d.get("ip"), d.get("marca"), d.get("modelo") or "—", TIPOS.get(categoria, TIPOS["desconocida"]),
                  ACCESOS.get(d.get("acceso"), "—"), d.get("confianza"), "; ".join(str(v) for v in (d.get("motivos") or {}).values())]
        for columna, valor in enumerate(celdas):
            item = QTableWidgetItem("" if valor is None else str(valor))
            if columna == 0:
                item.setIcon(icono(categoria))
            if columna == 1:
                item.setData(Qt.ItemDataRole.UserRole, dict(d))
            self.tabla.setItem(fila, columna, item)
        self.radar.agregar(clave, str(d.get("ip")), categoria)

    # ---------------- lo que el usuario pide ----------------
    def _seleccionado(self) -> Optional[dict]:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        item = self.tabla.item(filas[0].row(), 1)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _emitir_escanear(self):
        rango = self.campo_rango.text().strip()
        if rango:
            self.escanear_solicitado.emit(rango)

    def _emitir_registrar(self):
        d, zona = self._seleccionado(), self.combo_zona.currentText().strip()
        if d is None or not zona:
            return
        datos = {"ip": d["ip"], "zona": zona}
        if _canal_de(d) is not None:
            datos["canal"] = _canal_de(d)
        self.registrar_solicitado.emit(datos)

    def _emitir_credenciales(self):
        d, usuario, clave = self._seleccionado(), self.campo_usuario.text().strip(), self.campo_clave.text()
        if d is None or not usuario or not clave:
            return
        self.credenciales_solicitadas.emit({"ip": d["ip"], "usuario": usuario, "clave": clave})
        self.campo_clave.clear()                                     # la clave no se queda en pantalla

    def hideEvent(self, evento):
        self.radar.detener()
        super().hideEvent(evento)


class RadarDialog(QDialog):
    """La ventana del radar. `cerrado` avisa al controlador para cancelar un escaneo en curso."""

    cerrado = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Radar de cámaras")
        self.resize(1000, 640)
        self.vista = RadarView(self)
        capa = QVBoxLayout(self)
        capa.addWidget(self.vista)
        self._avisado = False

    def _avisar(self):
        if not self._avisado:
            self._avisado = True
            self.cerrado.emit()

    def done(self, resultado):
        self._avisar()
        super().done(resultado)

    def closeEvent(self, evento):
        self._avisar()
        super().closeEvent(evento)
