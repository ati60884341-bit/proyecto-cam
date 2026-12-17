"""Antes del login: base de datos lista y al menos una cuenta."""

import traceback

from PySide6.QtWidgets import QMessageBox

from app.database import instalacion
from app.views.UI.dialogo_primer_admin import DialogoPrimerAdmin

_SIN_SERVIDOR = (
    "CAM necesita SQL Server y no respondio ninguno en este equipo.\n\n"
    "Instale SQL Server Express (gratuito):\n"
    "https://www.microsoft.com/sql-server/sql-server-downloads\n\n"
    "Si ya esta instalado, revise que su servicio este iniciado."
)


def _reintentar(ventana, mensaje):
    botones = QMessageBox.StandardButton.Retry | QMessageBox.StandardButton.Close
    return QMessageBox.warning(ventana, "Base de datos", mensaje, botones) == QMessageBox.StandardButton.Retry


def preparar_arranque(ventana):
    """False = el usuario decidio salir."""
    while True:
        try:
            instalacion.preparar()
            break
        except instalacion.SinServidor:
            traceback.print_exc()
            mensaje = _SIN_SERVIDOR
        except Exception as exc:
            traceback.print_exc()
            mensaje = f"No se pudo preparar la base de datos:\n{exc}"
        if not _reintentar(ventana, mensaje):
            return False
    try:
        falta_cuenta = not instalacion.hay_usuarios()
    except Exception:
        traceback.print_exc()
        return True    # el login muestra el error de siempre
    return not falta_cuenta or bool(DialogoPrimerAdmin(ventana).exec())
