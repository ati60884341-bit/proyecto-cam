from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QFrame, QLabel, QMenu, QToolButton, QWidget

from app.views.UI.iconos import icono, pixmap_icono

_TURQUESA = "#36d6c9"
_COLORES_ESTADO = {"ok": "#36d6a0", "parcial": "#f0c060", "sin_senal": "#e0605a"}

_ESTILO = f"""
QFrame#barraSuperior {{ background: #0b1622; border-bottom: 1px solid rgba(54, 214, 201, 50); }}
QLabel#barraTitulo {{ color: #ffffff; font-size: 16px; font-weight: 700; }}
QLabel#barraSubtitulo {{ color: #8fa3ad; font-size: 11px; }}
QFrame#barraChip {{ background: rgba(20, 36, 50, 220); border: 1px solid rgba(54, 214, 201, 56); border-radius: 15px; }}
QFrame#barraChip QLabel {{ color: #cfe3ea; font-size: 12px; background: transparent; border: none; }}
QToolButton#chipUsuario {{
    background: rgba(20, 36, 50, 220); border: 1px solid rgba(54, 214, 201, 56); border-radius: 17px;
    color: #ffffff; font-size: 12px; padding: 3px 12px 3px 4px;
}}
QToolButton#chipUsuario:hover {{ border-color: {_TURQUESA}; }}
QToolButton#chipUsuario::menu-indicator {{ image: none; }}
"""


def texto_turno(inicio, ahora):
    """'Turno 02:14' (horas:minutos desde que se abrio); None si no hay turno abierto."""
    if inicio is None:
        return None
    minutos = max(0, int((ahora - inicio).total_seconds() // 60))
    return f"Turno {minutos // 60:02d}:{minutos % 60:02d}"


def _chip(icono_nombre, texto):
    chip = QFrame()
    chip.setObjectName("barraChip")
    fila = QHBoxLayout(chip)
    fila.setContentsMargins(10, 4, 12, 4)
    fila.setSpacing(6)
    if icono_nombre:
        glifo = QLabel()
        glifo.setPixmap(pixmap_icono(icono_nombre, _TURQUESA, 16))
        fila.addWidget(glifo)
    etiqueta = QLabel(texto)
    fila.addWidget(etiqueta)
    return chip, etiqueta


class BarraSuperior(QFrame):
    """Barra de arriba, visible en todas las pantallas: marca, estado de las camaras, turno en curso y la cuenta
    (con 'Cerrar sesion' en su menu)."""

    def __init__(self, usuario, parent=None):
        super().__init__(parent)
        self.setObjectName("barraSuperior")
        self.setStyleSheet(_ESTILO)
        self.setFixedHeight(46)
        fila = QHBoxLayout(self)
        fila.setContentsMargins(14, 0, 14, 0)
        fila.setSpacing(10)

        titulo = QLabel("CAM")
        titulo.setObjectName("barraTitulo")
        subtitulo = QLabel("Centro de monitoreo inteligente")
        subtitulo.setObjectName("barraSubtitulo")
        fila.addWidget(titulo)
        fila.addWidget(subtitulo)
        fila.addStretch()

        self.chip_camaras, self.lbl_camaras = _chip(None, "Sin cámaras")
        self.punto_estado = QLabel()
        self.punto_estado.setFixedSize(8, 8)
        self.chip_camaras.layout().insertWidget(0, self.punto_estado)
        self.estado_camaras = None
        self.set_camaras(0, 0)
        fila.addWidget(self.chip_camaras, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.chip_turno, self.lbl_turno = _chip("turnos", "")
        self.chip_turno.hide()
        fila.addWidget(self.chip_turno, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.chip_usuario = QToolButton()
        self.chip_usuario.setObjectName("chipUsuario")
        self.chip_usuario.setIcon(icono("usuario", color=_TURQUESA, tamano=26))
        self.chip_usuario.setIconSize(QSize(26, 26))
        self.chip_usuario.setText(f"{usuario['NombreCompleto']} · {usuario['Rol']}")
        self.chip_usuario.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.chip_usuario.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.chip_usuario)
        self.accion_salir = QAction(icono("salir", color="#e0605a", tamano=18), "Cerrar sesión", menu)
        menu.addAction(self.accion_salir)
        self.chip_usuario.setMenu(menu)
        fila.addWidget(self.chip_usuario, alignment=Qt.AlignmentFlag.AlignVCenter)

    def set_camaras(self, en_linea, total):
        if total == 0:
            texto, estado = "Sin cámaras", "sin_senal"
        else:
            texto = f"{en_linea} de {total} en línea"
            estado = "ok" if en_linea == total else ("sin_senal" if en_linea == 0 else "parcial")
        self.estado_camaras = estado
        self.lbl_camaras.setText(texto)
        self.punto_estado.setStyleSheet(f"background: {_COLORES_ESTADO[estado]}; border-radius: 4px;")

    def set_turno(self, texto):
        if texto is None:
            self.chip_turno.hide()
            return
        self.lbl_turno.setText(texto)
        self.chip_turno.show()
