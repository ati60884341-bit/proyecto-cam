import json
import traceback

from PySide6.QtWidgets import QMessageBox

from app.models import camara_model, zona_alias_model, zona_model
from app.services import alias_zona_service, registro_camaras_service
from app.services.camera_service import PruebaConexionThread, DeteccionCamarasUSBThread


class CamaraController:
    """Alta/baja de camaras de cualquier marca (adaptador universal RTSP/USB),
    segun el pilar 2 de la propuesta del proyecto."""

    def __init__(self, view, usuario, on_camara_agregada, on_camara_quitada, programar_arranque_nativo=None, camaras_iniciales=None):
        self.view = view
        self.usuario = usuario
        self.on_camara_agregada = on_camara_agregada
        self.on_camara_quitada = on_camara_quitada
        # misma cola de arranque nativo que usa MonitoreoController: sin
        # esto, probar una conexion o detectar camaras USB desde esta
        # pestana podria abrir FFmpeg/OpenCV al mismo tiempo que una camara
        # del Centro de Monitoreo esta (re)conectando, lo que en la
        # practica resulto inestable (ver monitoreo_controller.py)
        self._programar_arranque_nativo = programar_arranque_nativo or (lambda funcion, **kwargs: funcion())
        self._camaras = []
        self._hilo_prueba = None
        self._hilo_deteccion_usb = None

        self.view.agregar_solicitado.connect(self.agregar)
        self.view.quitar_solicitado.connect(self.quitar)
        self.view.refrescar_solicitado.connect(self.cargar)
        self.view.probar_solicitado.connect(self.probar_conexion)
        self.view.detectar_usb_solicitado.connect(self.detectar_camaras_usb)
        self.view.agregar_alias_solicitado.connect(self.agregar_alias)
        self.view.quitar_alias_solicitado.connect(self.quitar_alias)
        self.view.permitir_quitar(usuario["Rol"] == "Administrador")
        self.view.permitir_alias(usuario["Rol"] == "Administrador")
        if camaras_iniciales is None:
            self.cargar()
        else:
            # ya la trajo AppController al construir la ventana: evitar una
            # segunda consulta identica a la base justo al iniciar sesion
            self._camaras = camaras_iniciales
            self.view.cargar(self._camaras)
            self._cargar_zonas_y_alias()

    def cargar(self):
        self._camaras = camara_model.listar()
        self.view.cargar(self._camaras)
        self._cargar_zonas_y_alias()

    def _cargar_zonas_y_alias(self):
        self.view.set_zonas_disponibles([z["Nombre"] for z in zona_model.listar()])
        self._cargar_alias()

    def _cargar_alias(self):
        try:
            filas = zona_alias_model.listar()
        except Exception:
            filas = []      # BD sin el script 16: la pantalla de camaras funciona igual, sin alias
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
        # el nombre identifica a la camara en el Centro de Monitoreo y por voz
        if any(c["Nombre"].lower() == datos["nombre"].lower() for c in camara_model.listar()):
            QMessageBox.warning(self.view, "Nombre repetido", f"Ya hay una camara llamada \"{datos['nombre']}\". Use otro nombre.")
            return
        try:
            # cada camara suelta es su propio lugar (zona) para incidencias/evidencias
            zona = zona_model.obtener_o_crear(datos["nombre"])
            id_camara = camara_model.crear(
                zona["IdZona"], datos["nombre"], datos["marca"], datos["tipo_conexion"], datos["url"],
                tiene_ptz=datos.get("tiene_ptz", False),
            )
        except Exception as exc:
            traceback.print_exc()
            QMessageBox.warning(self.view, "No se pudo agregar la camara", str(exc))
            return
        camara_completa = {
            "IdCamara": id_camara, "IdZona": zona["IdZona"], "Zona": zona["Nombre"],
            "Nombre": datos["nombre"], "Clave": datos["nombre"], "Marca": datos["marca"],
            "TipoConexion": datos["tipo_conexion"], "UrlConexion": datos["url"], "Estado": "Activa",
            "TienePTZ": datos.get("tiene_ptz", False),
        }
        camara_completa.update(self._guardar_ficha_radar(id_camara, datos.get("perfil")))
        self.view.limpiar_formulario()
        self.cargar()
        # la confirmacion se ve en la bitacora del Centro de Monitoreo (sin
        # dialogo modal, para no interrumpir el flujo de la demo)
        self.on_camara_agregada(camara_completa)

    @staticmethod
    def _guardar_ficha_radar(id_camara, ficha):
        """Lo que el radar descubrio (modelo, tipo, si gira, canales) se guarda con la camara para que Jarvis se adapte a ella.
        Devuelve las columnas que la camara nueva debe llevar al Centro de Monitoreo ({} si no hay ficha o la BD no tiene el
        script 17). Una ficha sin credenciales no inventa capacidades."""
        if not ficha:
            return {}
        capacidades = None
        if ficha.get("acceso") == "completo":
            capacidades = {"ptz": bool(ficha.get("tiene_ptz")), "ptz_zoom": bool(ficha.get("tiene_ptz")),
                           "canales": int(ficha.get("canales_detectados") or 1), "firmware": ficha.get("firmware") or None,
                           "hora_camara_utc": None, "perfiles": []}
        modelo = None if ficha.get("modelo") in (None, "", "Desconocido") else ficha["modelo"]
        columnas = {"Ip": ficha.get("ip"), "Mac": ficha.get("mac"), "Modelo": modelo, "Firmware": ficha.get("firmware") or None,
                    "Categoria": ficha.get("categoria"), "Acceso": ficha.get("acceso"),
                    "Capacidades": json.dumps(capacidades) if capacidades else None}
        try:
            guardada = camara_model.guardar_ficha_radar(
                id_camara, columnas["Ip"], columnas["Mac"], columnas["Modelo"], columnas["Firmware"],
                columnas["Categoria"], columnas["Acceso"], columnas["Capacidades"])
        except Exception:
            traceback.print_exc()
            return {}
        return columnas if guardada else {}

    def probar_conexion(self, datos):
        """Prueba la camara/canal del DVR antes de agregarla de verdad, para
        poder corregir IP/usuario/clave/canal en el sitio sin ensuciar la
        lista de camaras con intentos fallidos."""
        self.view.set_probando(True)
        self._programar_arranque_nativo(lambda: self._iniciar_prueba_conexion(datos))

    def _iniciar_prueba_conexion(self, datos):
        self._hilo_prueba = PruebaConexionThread(datos["tipo_conexion"], datos["url"])
        self._hilo_prueba.resultado.connect(self._mostrar_resultado_prueba)
        self._hilo_prueba.start()

    def _mostrar_resultado_prueba(self, ok, mensaje):
        self.view.set_probando(False)
        if ok:
            QMessageBox.information(self.view, "Prueba de conexion", mensaje)
        else:
            QMessageBox.warning(self.view, "Prueba de conexion", mensaje)

    def detectar_camaras_usb(self):
        """Prueba los indices 0..4 de camara USB/integrada: el que ocupa la
        webcam depende de cada laptop, asi que en vez de que el instalador
        adivine, se listan las que de verdad respondieron con imagen."""
        self.view.set_detectando_usb(True)
        self._programar_arranque_nativo(self._iniciar_deteccion_usb)

    def _iniciar_deteccion_usb(self):
        self._hilo_deteccion_usb = DeteccionCamarasUSBThread()
        self._hilo_deteccion_usb.resultado.connect(self._mostrar_camaras_usb)
        self._hilo_deteccion_usb.start()

    def _mostrar_camaras_usb(self, encontradas):
        self.view.set_detectando_usb(False)
        self.view.mostrar_camaras_usb_detectadas(encontradas)

    def quitar(self, id_camara):
        if self.usuario["Rol"] != "Administrador":
            QMessageBox.warning(self.view, "Permiso denegado", "Solo un administrador puede quitar camaras.")
            return
        camara = next((c for c in self._camaras if c["IdCamara"] == id_camara), None)
        if not camara:
            return
        confirmacion = QMessageBox.question(
            self.view, "Confirmar", f"¿Quitar la camara \"{camara['Nombre']}\"?"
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
            self.on_camara_quitada(id_camara)      # una detectada sin credenciales nunca tuvo video que parar
