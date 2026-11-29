import traceback

from PyQt6.QtWidgets import QMessageBox

from app.controllers.radar_controller import RadarController
from app.models import camara_model, zona_alias_model, zona_model
from app.services import alias_zona_service, registro_camaras_service
from app.views.radar_view import RadarDialog


class CamaraController:
    """Alta/baja de camaras de cualquier marca (adaptador universal RTSP/USB),
    segun el pilar 2 de la propuesta del proyecto."""

    def __init__(self, view, usuario, on_camara_agregada, on_camara_quitada, on_aviso=lambda texto: None):
        self.view = view
        self.usuario = usuario
        self.on_camara_agregada = on_camara_agregada
        self.on_camara_quitada = on_camara_quitada
        self.on_aviso = on_aviso
        self._radar = None                      # (dialogo, controlador) mientras el radar esta abierto
        self._camaras = []

        self.view.agregar_solicitado.connect(self.agregar)
        self.view.quitar_solicitado.connect(self.quitar)
        self.view.refrescar_solicitado.connect(self.cargar)
        self.view.agregar_alias_solicitado.connect(self.agregar_alias)
        self.view.quitar_alias_solicitado.connect(self.quitar_alias)
        self.view.radar_solicitado.connect(self.abrir_radar)
        self.view.permitir_quitar(usuario["Rol"] == "Administrador")
        self.view.permitir_alias(usuario["Rol"] == "Administrador")
        self.view.permitir_radar(usuario["Rol"] == "Administrador")
        self.cargar()

    def cargar(self):
        self.view.set_zonas_disponibles([z["Nombre"] for z in zona_model.listar()])
        self._camaras = camara_model.listar()
        self.view.cargar(self._camaras)
        self._cargar_alias()

    def _cargar_alias(self):
        try:
            filas = zona_alias_model.listar()
        except Exception:
            filas = []      # BD sin el script 07: la pantalla de camaras funciona igual, sin alias
        self.view.cargar_alias(filas)

    def agregar_alias(self, datos):
        if self.usuario["Rol"] != "Administrador":
            QMessageBox.warning(self.view, "Permiso denegado", "Solo un administrador puede crear alias de zona.")
            return
        ok, mensaje = alias_zona_service.agregar(datos["zona"], datos["alias"])
        if not ok:
            QMessageBox.warning(self.view, "Alias no válido", mensaje)
            return
        self.view.limpiar_alias()
        self._cargar_alias()

    def quitar_alias(self, id_alias):
        if self.usuario["Rol"] != "Administrador":
            QMessageBox.warning(self.view, "Permiso denegado", "Solo un administrador puede quitar alias de zona.")
            return
        try:
            alias_zona_service.quitar(id_alias)
        except Exception as exc:
            traceback.print_exc()
            QMessageBox.warning(self.view, "No se pudo quitar el alias", str(exc))
            return
        self._cargar_alias()

    def agregar(self, datos):
        try:
            zona = zona_model.obtener_o_crear(datos["zona"])
            id_camara = camara_model.crear(
                zona["IdZona"], datos["nombre"], datos["marca"], datos["tipo_conexion"], datos["url"],
            )
        except Exception as exc:
            traceback.print_exc()
            QMessageBox.warning(self.view, "No se pudo agregar la camara", str(exc))
            return
        camara_completa = {
            "IdCamara": id_camara, "IdZona": zona["IdZona"], "Zona": zona["Nombre"],
            "Nombre": datos["nombre"], "Marca": datos["marca"],
            "TipoConexion": datos["tipo_conexion"], "UrlConexion": datos["url"], "Estado": "Activa",
        }
        self.cargar()
        # la confirmacion se ve en la bitacora del Centro de Monitoreo (sin
        # dialogo modal, para no interrumpir el flujo de la demo)
        self.on_camara_agregada(camara_completa)

    def quitar(self, id_camara):
        if self.usuario["Rol"] != "Administrador":
            QMessageBox.warning(self.view, "Permiso denegado", "Solo un administrador puede quitar camaras.")
            return
        camara = next((c for c in self._camaras if c["IdCamara"] == id_camara), None)
        if not camara:
            return
        confirmacion = QMessageBox.question(
            self.view, "Confirmar", f"¿Quitar la camara \"{camara['Nombre']}\" de la zona \"{camara['Zona']}\"?"
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        try:
            camara_model.actualizar_estado(id_camara, "Inactiva")
        except Exception as exc:
            traceback.print_exc()
            QMessageBox.warning(self.view, "No se pudo quitar la camara", str(exc))
            return
        self.cargar()
        if registro_camaras_service.requiere_video(camara):
            self.on_camara_quitada(camara["Zona"])      # una detectada sin credenciales nunca tuvo hilo: no se para la de la zona

    # ---------------- radar de camaras (solo Administrador) ----------------
    def abrir_radar(self):
        if self.usuario["Rol"] != "Administrador":
            QMessageBox.warning(self.view, "Permiso denegado", "Solo un administrador puede buscar cámaras con el radar.")
            return
        if self._radar is not None:
            return                                  # ya esta abierto: no se crea otro
        dialogo = RadarDialog(self.view)
        controlador = RadarController(dialogo.vista, self.usuario, on_camara_agregada=self.on_camara_agregada,
                                      on_aviso=self.on_aviso, al_cambiar=self.cargar)
        dialogo.cerrado.connect(lambda: self._radar_cerrado(controlador))
        self._radar = (dialogo, controlador)
        dialogo.show()

    def _radar_cerrado(self, controlador):
        controlador.detener()                       # cancela un escaneo en curso y espera al hilo
        self._radar = None

    def cerrar_radar(self):
        """Al cerrar la sesion: el radar no deja hilos vivos."""
        if self._radar is not None:
            self._radar[0].close()
