"""Controlador del radar de camaras: el escaneo corre en un QThread (uno solo a la vez, cancelable) y el registro y las
credenciales pasan por aqui. SOLO el Administrador escanea, registra y da credenciales. La clave del usuario no se guarda en
ningun atributo del controlador ni se muestra en ningun mensaje."""
import traceback
from typing import Optional
from urllib.parse import urlparse

from PyQt6.QtCore import QThread, pyqtSignal

from app.deteccion import demo, escaneo, perfil_onvif
from app.deteccion.catalogo import cargar_incluido
from app.deteccion.modelos import Capacidades, Dispositivo
from app.deteccion.perfil_onvif import ErrorAutenticacion, ErrorPerfil, ErrorSinOnvif, PerfilOnvif
from app.deteccion.red import RangoNoPermitido, hosts_del_rango, rango_local
from app.models import zona_model
from app.services import registro_camaras_service as registro

RANGO_DE_EJEMPLO = "192.168.1.0/24"
MENSAJE_SOLO_ADMIN = "Solo un administrador puede escanear y registrar cámaras."


class HiloEscaneo(QThread):
    dispositivo = pyqtSignal(dict)
    progreso = pyqtSignal(int, int)
    terminado = pyqtSignal(int)
    fallo = pyqtSignal(str)

    def __init__(self, rango, catalogo, escanear, parent=None):
        super().__init__(parent)
        self.rango, self.catalogo, self._escanear = rango, catalogo, escanear
        self.cancelado = False

    def cancelar(self):
        self.cancelado = True

    def run(self):
        try:
            resultado = self._escanear(self.rango, self.catalogo, progreso=lambda h, t: self.progreso.emit(h, t),
                                       cancelar=lambda: self.cancelado)
            for d in resultado:
                self.dispositivo.emit(d.a_dict())
            self.terminado.emit(len(resultado))
        except RangoNoPermitido as error:
            self.fallo.emit(str(error))
        except Exception as error:
            traceback.print_exc()
            self.fallo.emit(f"El escaneo falló ({type(error).__name__}).")      # nunca el texto del error: podria traer datos


class HiloPerfil(QThread):
    """Lee el perfil ONVIF fuera del hilo de la interfaz (un equipo que no contesta no debe congelar la app). La clave solo
    vive en este objeto mientras corre."""

    listo = pyqtSignal(object)
    fallo = pyqtSignal(str, str)                       # (tipo, mensaje): auth | sin_onvif | perfil | otro

    def __init__(self, perfilar, ip, puerto, usuario, clave, parent=None):
        super().__init__(parent)
        self._perfilar, self._ip, self._puerto, self._usuario, self._clave = perfilar, ip, puerto, usuario, clave

    def run(self):
        try:
            perfil = self._perfilar(self._ip, self._puerto, self._usuario, self._clave)
        except ErrorAutenticacion:
            self.fallo.emit("auth", "")
        except ErrorSinOnvif:
            self.fallo.emit("sin_onvif", "")
        except ErrorPerfil as error:
            self.fallo.emit("perfil", str(error))
        except Exception as error:
            traceback.print_exc()
            self.fallo.emit("otro", type(error).__name__)
        else:
            self.listo.emit(perfil)
        finally:
            self._clave = ""                           # ya no hace falta


ESPERA_AL_CERRAR_MS = 20000      # peor caso de un escaneo (WS-Discovery + banners) y de un perfil: hilos sin colgar


class RadarController:
    def __init__(self, view, usuario, escanear=escaneo.escanear, perfilar=perfil_onvif.perfilar,
                 registrar=registro.registrar, dar_credenciales=registro.dar_credenciales,
                 canales_de=registro.canales_de, on_camara_agregada=lambda camara: None, on_aviso=lambda texto: None,
                 al_cambiar=lambda: None, catalogo=None, zonas=None):
        self.view, self.usuario = view, usuario
        self._escanear, self._perfilar, self._registrar = escanear, perfilar, registrar
        self._dar_credenciales, self._canales_de = dar_credenciales, canales_de
        self._on_camara_agregada, self._on_aviso, self._al_cambiar = on_camara_agregada, on_aviso, al_cambiar
        self._zonas = zonas or (lambda: [z["Nombre"] for z in zona_model.listar()])
        self.catalogo = catalogo
        self._reales = (escanear, perfilar, registrar, dar_credenciales)
        self._demo = False
        self._hilo: Optional[HiloEscaneo] = None
        self._hilo_perfil: Optional[HiloPerfil] = None
        self._ip_perfil: Optional[str] = None
        self._dispositivos: dict = {}      # ip -> dict del dispositivo escaneado
        self._registradas: dict = {}       # ip -> fila de camara
        self._perfiles: dict = {}          # ip -> PerfilOnvif (la URL lleva la clave: es la unica copia, nunca se muestra)
        self._canales: dict = {}           # (ip, n) -> Dispositivo de un canal

        if self.catalogo is None:
            try:
                self.catalogo = cargar_incluido()
            except Exception:
                traceback.print_exc()
        self.view.permitir_escanear(self._es_admin())
        self.view.set_rango(rango_local() or RANGO_DE_EJEMPLO)
        try:
            self.view.set_zonas(self._zonas())
        except Exception:
            traceback.print_exc()
        c = self.catalogo
        self.view.set_catalogo(f"Catálogo v{c.version} del {c.generado} · actualización: Fase 2" if c
                               else "Sin catálogo de huellas")
        self.view.escanear_solicitado.connect(self._on_escanear)
        self.view.cancelar_solicitado.connect(self._on_cancelar)
        self.view.registrar_solicitado.connect(self._on_registrar)
        self.view.credenciales_solicitadas.connect(self._on_credenciales)
        self.view.demo_alternado.connect(self._on_demo)

    # ---------------- estado ----------------
    def _es_admin(self) -> bool:
        return self.usuario.get("Rol") == "Administrador"

    @property
    def escaneando(self) -> bool:
        return self._hilo is not None and self._hilo.isRunning()

    def _denegar(self):
        self.view.set_estado(MENSAJE_SOLO_ADMIN)

    # ---------------- modo demostracion ----------------
    def _on_demo(self, activo):
        """Equipos de prueba simulados: ni red, ni base de datos, ni video. Apagarlo vuelve al escaner real."""
        if not self._es_admin():
            self.view.set_demo(self._demo)
            self._denegar()
            return
        if self.escaneando or (self._hilo_perfil is not None and self._hilo_perfil.isRunning()):
            self.view.set_demo(self._demo)
            self.view.set_estado("Espera a que termine el escaneo o la lectura en curso.")
            return
        self._demo = bool(activo)
        if self._demo:
            self._escanear, self._perfilar, self._registrar, self._dar_credenciales = (
                demo.escanear_demo, demo.perfilar_demo, demo.registrar_demo, demo.dar_credenciales_demo)
        else:
            self._escanear, self._perfilar, self._registrar, self._dar_credenciales = self._reales
        self.view.limpiar()
        self._dispositivos.clear(), self._registradas.clear(), self._perfiles.clear(), self._canales.clear()
        self.view.set_estado(
            f"Modo demostración: equipos simulados; no se guarda nada ni se toca la red. Para dar credenciales usa "
            f"usuario {demo.USUARIO_DEMO} y clave {demo.CLAVE_DEMO}." if self._demo else "Modo real.")

    def _agregar_camara(self, camara):
        if not self._demo:                       # en la demostracion no hay video que arrancar
            self._on_camara_agregada(camara)

    def _notificar_cambio(self):
        if not self._demo:
            self._al_cambiar()

    def _avisar(self, texto):
        self._on_aviso(f"[DEMOSTRACIÓN] {texto} (simulado: no se guardó nada)" if self._demo else texto)

    # ---------------- escaneo ----------------
    def _on_escanear(self, rango):
        if not self._es_admin():
            self._denegar()
            return
        if self.escaneando or self.catalogo is None:
            return
        try:
            hosts_del_rango(rango)                        # se valida ANTES de iniciar el hilo
        except RangoNoPermitido as error:
            self.view.set_estado(str(error))
            return
        self.view.limpiar()
        self._dispositivos.clear()                    # lo ya registrado se recuerda: volver a escanear no lo duplica
        self.view.set_escaneando(True)
        self.view.set_estado(f"Escaneando {rango}…")
        hilo = HiloEscaneo(rango, self.catalogo, self._escanear)
        hilo.dispositivo.connect(self._on_dispositivo)
        hilo.progreso.connect(self._on_progreso)
        hilo.terminado.connect(self._on_terminado)
        hilo.fallo.connect(self._on_fallo)
        self._hilo = hilo
        hilo.start()

    def _on_dispositivo(self, d):
        self._dispositivos[d["ip"]] = d
        self.view.mostrar_dispositivo(d)

    def _on_progreso(self, hechos, total):
        if self.escaneando:
            self.view.set_estado(f"Escaneando… {hechos}/{total}")

    def _on_terminado(self, n):
        self.view.set_escaneando(False)
        if self._hilo is not None and self._hilo.cancelado:
            self.view.set_estado("Escaneo cancelado.")
        else:
            self.view.set_estado(f"Escaneo terminado: {n} equipo{'s' if n != 1 else ''}"
                                 + (" (demostración)." if self._demo else "."))

    def _on_fallo(self, mensaje):
        self.view.set_escaneando(False)
        self.view.set_estado(mensaje)

    def _on_cancelar(self):
        if self.escaneando:
            self._hilo.cancelar()
            self.view.set_estado("Cancelando…")

    def detener(self):
        """Cancela un escaneo en curso y espera al hilo (al cerrar el radar o la sesion no queda ningun hilo vivo)."""
        if self._hilo is not None:
            self._hilo.cancelar()
            self._hilo.wait(ESPERA_AL_CERRAR_MS)
        if self._hilo_perfil is not None:
            self._hilo_perfil.wait(ESPERA_AL_CERRAR_MS)

    # ---------------- registro ----------------
    @staticmethod
    def _descripcion(marca, modelo, ip):
        return " ".join(p for p in ((marca if marca != "Desconocida" else ""), modelo or "") if p) or ip

    def _on_registrar(self, datos):
        if not self._es_admin():
            self._denegar()
            return
        ip, zona = datos.get("ip"), datos.get("zona")
        if datos.get("canal") is not None:
            self._registrar_canal(ip, zona, int(datos["canal"]))
            return
        d = self._dispositivos.get(ip)
        if d is None or not zona:
            return
        if ip in self._registradas:
            self.view.set_estado("Ese equipo ya está registrado.")
            return
        try:
            fila = self._registrar(Dispositivo(**d), zona)
        except Exception as error:
            traceback.print_exc()
            if "invalid column" in str(error).lower():
                self.view.set_estado("Falta ejecutar db/08_camaras_perfil.sql en la base de datos para registrar cámaras.")
            else:
                self.view.set_estado(f"No se pudo registrar la cámara ({type(error).__name__}).")
            return
        self._registradas[ip] = fila
        self._avisar(f"Cámara {self._descripcion(d['marca'], d['modelo'], ip)} detectada y registrada en {zona}. "
                       "Para ver su video y usar sus comandos, ingresa su usuario y clave en Cámaras > Radar.")
        self._notificar_cambio()

    def _registrar_canal(self, ip, zona, n):
        perfil, equipo, canal = self._perfiles.get(ip), self._registradas.get(ip), self._canales.get((ip, n))
        if perfil is None or equipo is None or canal is None or not zona:
            return
        url = perfil_onvif.url_de_canal(perfil.url_rtsp, n)
        try:
            if url:
                sintetico = PerfilOnvif(marca=perfil.marca, modelo=perfil.modelo, firmware=perfil.firmware,
                                        capacidades=Capacidades(canales=1, firmware=perfil.firmware), url_rtsp=url)
                fila = self._registrar(canal, zona, perfil=sintetico, id_equipo_padre=equipo["IdCamara"], canal=n)
                self._agregar_camara(fila)
            else:
                self._registrar(canal, zona, id_equipo_padre=equipo["IdCamara"], canal=n)
                self._avisar(f"Registré el canal {n} de {perfil.modelo} en {zona}, pero no pude deducir su URL de video; "
                               "se completa a mano en Cámaras.")
        except Exception as error:
            traceback.print_exc()
            self.view.set_estado(f"No se pudo registrar el canal ({type(error).__name__}).")
            return
        self._notificar_cambio()

    # ---------------- credenciales ----------------
    def _puerto_onvif(self, d) -> int:
        puerto = urlparse(d.get("xaddr") or "").port
        if puerto:
            return puerto
        config = self.catalogo.config_de(d.get("marca")) if self.catalogo else None
        return config["puerto_onvif"] if config else 80

    def _on_credenciales(self, datos):
        if not self._es_admin():
            self._denegar()
            return
        ip = datos.get("ip")
        fila, d = self._registradas.get(ip), self._dispositivos.get(ip)
        if fila is None or d is None:
            self.view.set_estado("Registra primero la cámara en una zona y luego dale su usuario y clave.")
            return
        if self._hilo_perfil is not None and self._hilo_perfil.isRunning():
            self.view.set_estado("Ya hay una lectura de perfil en curso.")
            return
        self.view.set_estado("Leyendo el perfil de la cámara…")
        self._ip_perfil = ip
        hilo = HiloPerfil(self._perfilar, ip, self._puerto_onvif(d), datos["usuario"], datos["clave"])
        hilo.listo.connect(self._on_perfil_listo)
        hilo.fallo.connect(self._on_perfil_fallo)
        self._hilo_perfil = hilo
        hilo.start()

    def _on_perfil_fallo(self, tipo, mensaje):
        if tipo == "auth":
            self.view.set_estado("Usuario o clave incorrectos.")
        elif tipo == "sin_onvif":
            self.view.set_estado("El equipo no responde ONVIF en ese puerto (¿ONVIF apagado?).")
        elif tipo == "perfil":
            self.view.set_estado(mensaje)
        else:
            self.view.set_estado(f"No se pudo leer el perfil ({mensaje}).")

    def _on_perfil_listo(self, perfil):
        ip = self._ip_perfil
        fila, d = self._registradas.get(ip), self._dispositivos.get(ip)
        if fila is None or d is None:
            return
        try:
            nueva = self._dar_credenciales(fila, perfil)
        except Exception as error:
            traceback.print_exc()
            self.view.set_estado(f"No se pudo guardar el perfil ({type(error).__name__}).")
            return
        self._registradas[ip], self._perfiles[ip] = nueva, perfil
        self._agregar_camara(nueva)
        self._notificar_cambio()
        actualizado = {**d, "modelo": nueva.get("Modelo") or d.get("modelo"), "categoria": nueva.get("Categoria") or d["categoria"],
                       "acceso": "completo", "confianza": "alta", "motivos": {}}
        self._dispositivos[ip] = actualizado
        self.view.mostrar_dispositivo(actualizado)
        for canal in self._canales_de(nueva, perfil):
            n = int(canal.motivos["canal"].split()[1])
            self._canales[(ip, n)] = canal
            self.view.mostrar_dispositivo(canal.a_dict())
        self.view.set_estado(f"Credenciales correctas: {self._descripcion(nueva.get('Marca'), nueva.get('Modelo'), ip)} lista.")
