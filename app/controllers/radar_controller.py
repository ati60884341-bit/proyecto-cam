from app.deteccion import demo
from app.services.radar_service import RadarEscaneoThread, ReintentoCredencialesThread

MENSAJE_SOLO_ADMIN = "Solo un administrador puede escanear la red con el radar."
ESPERA_AL_CERRAR_MS = 20000      # peor caso de un escaneo (WS-Discovery + banners) o de leer un perfil: nunca hilos colgados


class RadarController:
    """Pestana "Radar de camaras": busca equipos en la red con el motor de deteccion por capas (WS-Discovery, MAC, puertos,
    banners y catalogo de huellas: marca, modelo y tipo, o el motivo de lo que no se pudo saber) y, con un clic, lleva el
    hallazgo elegido a la pestana "Camaras" o "NVR / DVR" ya precargado.

    SOLO el Administrador escanea. "Modo demostracion": equipos de prueba simulados (sin red ni base de datos).

    No pasa por la cola de arranque nativo (_programar_arranque_nativo) de MonitoreoController: a diferencia de
    FFmpeg/mediapipe, ONVIF/zeep son solo llamadas de red (no cargan ninguna libreria nativa pesada), igual que
    MovimientoPTZThread/PresetPTZThread en ptz_service.py, que tampoco pasan por esa cola."""

    def __init__(self, view, camaras_view, dvr_view, mostrar_seccion, usuario=None, on_aviso=lambda texto: None,
                 escanear=None, perfilar=None):
        self.view = view
        self.camaras_view = camaras_view
        self.dvr_view = dvr_view
        self.mostrar_seccion = mostrar_seccion
        self.usuario = usuario
        self._on_aviso = on_aviso
        self._escanear_real, self._perfilar_real = escanear, perfilar
        self._escanear, self._perfilar = escanear, perfilar       # None = el motor de verdad
        self._demo = False
        self._hilo = None
        self._hilo_reintento = None
        self._infos = {}                                           # ip -> ficha mostrada en su tarjeta

        self.view.escanear_solicitado.connect(self.escanear)
        self.view.reintentar_solicitado.connect(self.reintentar)
        self.view.usar_en_camaras_solicitado.connect(self.usar_en_camaras)
        self.view.usar_en_dvr_solicitado.connect(self.usar_en_dvr)
        self.view.demo_alternado.connect(self._on_demo)
        self.view.permitir_escanear(self._es_admin())

    # ---------------- permisos ----------------
    def _es_admin(self):
        return self.usuario is None or self.usuario.get("Rol") == "Administrador"

    def _denegar(self):
        self.view.actualizar_progreso(MENSAJE_SOLO_ADMIN)

    @property
    def escaneando(self):
        return self._hilo is not None and self._hilo.isRunning()

    @property
    def modo_demo(self):
        return self._demo

    # ---------------- modo demostracion ----------------
    def _on_demo(self, activo):
        """Equipos de prueba simulados: ni red, ni base de datos. Apagarlo vuelve al escaner real."""
        if not self._es_admin():
            self.view.set_demo(self._demo)
            self._denegar()
            return
        if self.escaneando or (self._hilo_reintento is not None and self._hilo_reintento.isRunning()):
            self.view.set_demo(self._demo)
            self.view.actualizar_progreso("Espera a que termine el escaneo o la lectura en curso.")
            return
        self._demo = bool(activo)
        if self._demo:
            self._escanear, self._perfilar = demo.escanear_demo, demo.perfilar_demo
        else:
            self._escanear, self._perfilar = self._escanear_real, self._perfilar_real
        self.view.limpiar()
        self._infos.clear()
        self.view.actualizar_progreso(
            f"Modo demostración: equipos simulados, no se toca la red ni se guarda nada. Para darles credenciales usa "
            f"usuario {demo.USUARIO_DEMO} y clave {demo.CLAVE_DEMO}." if self._demo else "Modo real. Pulse \"Buscar camaras\".")

    # ---------------- escaneo ----------------
    def escanear(self, datos):
        if not self._es_admin():
            self._denegar()
            return
        if self.escaneando:
            return
        self._infos.clear()
        self.view.set_escaneando(True)
        self._hilo = RadarEscaneoThread(
            escaneo_completo=datos["escaneo_completo"], usuario=datos["usuario"], clave=datos["clave"],
            escanear=self._escanear, perfilar=self._perfilar,
        )
        self._hilo.progreso.connect(self.view.actualizar_progreso)
        self._hilo.dispositivo_encontrado.connect(self._al_encontrar)
        self._hilo.terminado.connect(self._al_terminar)
        self._hilo.start()

    def _al_encontrar(self, info):
        self._infos[info["ip"]] = info
        self.view.agregar_dispositivo(info)

    def _al_terminar(self, total):
        self.view.set_escaneando(False)

    # ---------------- credenciales de un equipo ----------------
    def reintentar(self, datos):
        if not self._es_admin():
            self._denegar()
            return
        if self._hilo_reintento is not None and self._hilo_reintento.isRunning():
            return
        self.view.actualizar_progreso(f"Leyendo {datos['ip']} con el usuario y la clave indicados...")
        self._hilo_reintento = ReintentoCredencialesThread(
            datos["ip"], usuario=datos["usuario"], clave=datos["clave"], info_base=self._infos.get(datos["ip"]),
            perfilar=self._perfilar,
        )
        self._hilo_reintento.resultado.connect(self._al_reintentar)
        self._hilo_reintento.fallo.connect(lambda mensaje, ip=datos["ip"]: self.view.actualizar_progreso(f"{ip}: {mensaje}"))
        self._hilo_reintento.start()

    def _al_reintentar(self, info):
        self._infos[info["ip"]] = info
        self.view.agregar_dispositivo(info)
        self.view.actualizar_progreso(f"{info['ip']}: {info['marca']} {info['modelo']}".strip())
        if self._demo:
            self._on_aviso(f"[DEMOSTRACIÓN] {info['ip']} leído con las credenciales de la demostración (simulado).")

    # ---------------- llevar el hallazgo a las pestanas de alta ----------------
    def usar_en_camaras(self, info):
        self.camaras_view.prellenar_desde_radar(info)
        self.mostrar_seccion("camaras")

    def usar_en_dvr(self, info):
        self.dvr_view.prellenar_desde_radar(info)
        self.mostrar_seccion("dvr")

    # ---------------- cierre ----------------
    def detener(self):
        """Al cerrar la sesion: cancela un escaneo en curso y espera a los hilos (nunca deja un QThread vivo)."""
        if self._hilo is not None and self._hilo.isRunning():
            self._hilo.cancelar()
            self._hilo.wait(ESPERA_AL_CERRAR_MS)
        if self._hilo_reintento is not None and self._hilo_reintento.isRunning():
            self._hilo_reintento.wait(ESPERA_AL_CERRAR_MS)
