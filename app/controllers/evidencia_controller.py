from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QMessageBox

from datetime import datetime, timedelta

from app.models import evidencia_model, zona_model


class EvidenciaController:
    def __init__(self, view, usuario, ahora=datetime.now):
        self.view = view
        self.usuario = usuario
        self._ahora = ahora
        self.view.refrescar_solicitado.connect(self.refrescar)
        self.view.filtros_cambiados.connect(self.cargar)
        self.view.ver_solicitado.connect(self.ver)
        self.view.eliminar_solicitado.connect(self.eliminar)
        self.view.permitir_eliminar(usuario["Rol"] == "Administrador")
        self._evidencias = []
        self.refrescar_zonas()
        self.cargar()

    def refrescar_zonas(self):
        """Las zonas se crean en vivo al agregar una camara (ver IncidenciaController.refrescar_zonas)."""
        self.view.set_zonas([z["Nombre"] for z in zona_model.listar()])

    def refrescar(self):
        self.refrescar_zonas()
        return self.cargar()

    def _consulta(self):
        filtros = self.view.filtros()
        consulta = {}
        if filtros["zona"]:
            consulta["zona"] = filtros["zona"]
        if filtros["minutos"]:
            consulta["desde"] = self._ahora() - timedelta(minutes=filtros["minutos"])
        return consulta

    def cargar(self):
        self._evidencias = evidencia_model.listar(**self._consulta())
        self.view.cargar(self._evidencias)
        return len(self._evidencias)

    def aplicar_filtros(self, zona=None, minutos=None, seleccionar=None, **_no_aplican):
        """Evidencias solo se filtra por zona y ventana; el tipo y 'sin atender' son de incidencias."""
        self.refrescar_zonas()
        self.view.set_filtros(zona=zona, minutos=minutos)
        filas = self.cargar()
        if seleccionar == "ultima":
            self.view.seleccionar_primera_fila()
        return filas

    def _buscar(self, id_evidencia):
        return next((e for e in self._evidencias if e["IdEvidencia"] == id_evidencia), None)

    def ver(self, id_evidencia):
        evidencia = self._buscar(id_evidencia)
        if not evidencia:
            return
        if evidencia["TipoArchivo"] != "Foto":
            QMessageBox.information(self.view, "Evidencia", "Esta evidencia es un video; ábralo desde su carpeta.")
            return
        pixmap = QPixmap(evidencia["RutaArchivo"])
        if pixmap.isNull():
            QMessageBox.warning(self.view, "Evidencia", "No se pudo abrir el archivo de imagen.")
            return
        dialogo = QDialog(self.view)
        dialogo.setWindowTitle(f"Evidencia #{id_evidencia} - {evidencia['Zona']}")
        layout = QVBoxLayout(dialogo)
        etiqueta = QLabel()
        etiqueta.setPixmap(pixmap.scaledToWidth(640))
        layout.addWidget(etiqueta)
        layout.addWidget(QLabel(f"SHA-256: {evidencia['HashSHA256']}"))
        dialogo.exec()

    def eliminar(self, id_evidencia):
        if self.usuario["Rol"] != "Administrador":
            QMessageBox.warning(self.view, "Permiso denegado", "Solo un administrador puede eliminar evidencias.")
            return
        confirmacion = QMessageBox.question(
            self.view, "Confirmar", "¿Eliminar esta evidencia de forma permanente?"
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        ok, mensaje = evidencia_model.eliminar(id_evidencia)
        if ok:
            QMessageBox.information(self.view, "Evidencia", mensaje)
        else:
            QMessageBox.warning(self.view, "Bloqueado por cadena de custodia", mensaje)
        self.cargar()
