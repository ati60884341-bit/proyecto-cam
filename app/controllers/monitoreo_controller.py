import json
import math
import os
import re
import threading
import time
import warnings
from urllib.parse import urlparse
from datetime import datetime, timedelta

from PySide6.QtCore import QTimer, QThread, QObject, QSettings, Signal
from PySide6.QtWidgets import QApplication

from app.config import EVIDENCIAS_DIR, VENCIMIENTO_RECUADRO_SEG, RESUMEN_HORAS_SIN_TURNO, RUTA_CONFIG_JARVIS
from app.models import (
    camara_model, zona_model, incidencia_model, evidencia_model, fatiga_model, comando_model, turno_model, dispositivo_dvr_model,
)
from app.services.camera_service import CamaraThread, SEGUNDOS_FOTO_ANTES
from app.services.salud_service import BusquedaIpThread
from app.deteccion.red import rango_local
from app.deteccion.salud import LimiteBusqueda, url_con_nueva_ip
from app.services.grabador_info import IdentificarGrabadoresThread
from app.services.hash_service import firmar_archivo
from app.services.fatiga_service import AuditorFatiga
from app.jarvis.acciones import es_prohibida
from app.jarvis.normalizador import normalizar
from app.services.voice_service import AsistenteVozThread, GrabacionVozThread, buscar_camara
from app.services.voz_salida import GestorDeVoz
from app.services.panic_service import DetectorPanicoThread
from app.services.amenaza_service import DetectorAmenazaThread
from app.services.asistente_service import (
    AsistenteThread, RespuestaAsistente, redactar_sugerencia, responder_detallado, generar_resumen_turno_detallado,
    iniciar_calentamiento,
)
from app.services.asistente_sensibilidad import MENSAJE_RESUMEN_SENSIBLE_VOZ, MENSAJE_SENSIBLE_VOZ
from app.services.ptz_service import MovimientoPTZThread, PresetPTZThread, _datos_conexion
from app.services import telegram_service, alertas_service, alarma_service, imou_cloud
from app.services.linea_virtual import DetectorLinea
from app.services.ia_personas import AnalizadorIA, calcular_homografia, dibujar as dibujar_personas
from app.services import avistamientos
from app.views.UI.orbe_jarvis import estado_orbe
from app.views.UI.zona_ampliada_dialog import ZonaAmpliadaDialog
from app.controllers.entorno_monitoreo import EntornoMonitoreo
from app.jarvis.activacion import quitar_palabra
from app.jarvis.calibracion import SesionDeCalibracion, cargar_alias, guardar_alias
from app.jarvis.nucleo import Entrada, Jarvis
from app.jarvis.ronda import SEGUNDOS_POR_RONDA, Ronda

import cv2


def _dibujar_detecciones(frame, detecciones):
    for deteccion in detecciones:
        x1, y1, x2, y2 = deteccion["caja"]
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
        etiqueta = f"{deteccion['clase']} {deteccion['confianza']:.0%}"
        cv2.putText(frame, etiqueta, (x1, max(0, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
    return frame


# lo UNICO sensible que la voz puede decir ademas del mensaje neutro: la pregunta de una sugerencia de la regla 1
_PREGUNTAS_SENSIBLES_HABLADAS = frozenset({
    f"{MENSAJE_SENSIBLE_VOZ} ¿Lo hago?", f"Reemplazo la confirmación anterior. {MENSAJE_SENSIBLE_VOZ} ¿Lo hago?"})


class _PuenteTelegram(QObject):
    """telegram_service envia desde un hilo Python comun (no QThread); una
    senal Qt es la forma segura de volver al hilo de la UI para actualizar
    la bitacora sin tocar widgets desde otro hilo."""
    resultado = Signal(bool, str)


class _ConsultaDispositivosThread(QThread):
    """Trae los datos de cada DVR/NVR desde la base en un hilo aparte: antes
    se consultaba en el hilo de la UI al abrir sesion (un viaje a la base
    por cada grabador), lo que trababa la ventana un instante justo al
    entrar. Solo lee - la consulta de red a cada equipo sigue siendo
    responsabilidad de IdentificarGrabadoresThread."""
    listos = Signal(list)

    def __init__(self, ids, parent=None):
        super().__init__(parent)
        self._ids = ids

    def run(self):
        self.listos.emit(dispositivo_dvr_model.obtener_varios(self._ids))


class _GuardarEvidenciaSabotajeThread(QThread):
    """El INSERT de la incidencia, el hash SHA-256 de foto+video y los
    INSERT de evidencia corrian en el slot de la senal sabotaje_detectado,
    es decir en el hilo de la UI: mientras duraban, las demas camaras se
    quedaban sin pintar su siguiente cuadro. Esto hace ese trabajo aca y
    devuelve lo que la UI necesita (mensaje de registro, foto+hash para la
    alerta al celular) por senal."""
    listo = Signal(str, str, object, bool)  # zona, mensaje_evento, (ruta_foto, hash_foto) o None, es_simulacro

    def __init__(self, zona, camara_info, ruta_video, ruta_foto, id_usuario, id_turno,
                 tipo="Sabotaje", severidad="Alta", parent=None):
        super().__init__(parent)
        self._zona = zona
        self._camara_info = camara_info
        self._ruta_video = ruta_video
        self._ruta_foto = ruta_foto
        self._id_usuario = id_usuario
        self._id_turno = id_turno
        self._tipo = tipo
        self._severidad = severidad

    def run(self):
        camara_info = self._camara_info
        id_incidencia = incidencia_model.crear(
            camara_info["IdZona"], self._tipo,
            "Camara tapada/movida - deteccion automatica (buffer de 8s exportado)",
            id_camara=camara_info["IdCamara"], id_turno=self._id_turno, severidad=self._severidad,
        )
        hash_foto = None
        for ruta, tipo in [(self._ruta_foto, "Foto"), (self._ruta_video, "Video")]:
            if os.path.exists(ruta):
                hash_archivo = firmar_archivo(ruta)
                if tipo == "Foto":
                    hash_foto = hash_archivo
                evidencia_model.crear(
                    camara_info["IdZona"], ruta, tipo, hash_archivo,
                    id_usuario=self._id_usuario, id_incidencia=id_incidencia,
                )
        es_simulacro = self._tipo == "Simulacro"
        if es_simulacro:
            mensaje = (
                f"[SIMULACRO] Simulacro en {self._zona}: foto y video (8s previos) firmados con SHA-256 y guardados."
            )
        else:
            mensaje = (
                f"[EVIDENCIA] Sabotaje en {self._zona}: foto y video (8s previos) firmados con SHA-256 y guardados."
            )
        datos_alerta = (self._ruta_foto, hash_foto) if (os.path.exists(self._ruta_foto) and hash_foto) else None
        self.listo.emit(self._zona, mensaje, datos_alerta, es_simulacro)


class _PuenteAlertas(QObject):
    """alertas_service envia desde un hilo Python comun (no QThread); una
    senal Qt es la forma segura de volver al hilo de la UI para actualizar
    la bitacora sin tocar widgets desde otro hilo."""
    resultado = Signal(bool, str)


class _PuenteSimulacro(QObject):
    """El simulacro llega desde el telefono por la API (hilo de uvicorn, no
    el de la UI); la alarma toca un QTimer, un QSoundEffect y botones, asi
    que se salta al hilo de la UI con una senal (en el mismo hilo sigue
    siendo una llamada directa)."""
    disparado = Signal()


class _PuenteReporte(QObject):
    """El reporte se arma en un hilo Python aparte; esta senal devuelve el resultado al hilo de la UI (bitacora)."""
    resultado = Signal(str)


class MonitoreoController:
    def __init__(self, dashboard_view, usuario, camaras, obtener_turno_actual, *, gestor_voz=None, tarjeta=None,
                 ahora=datetime.now, ir_a_dashboard=None, ruta_alias=RUTA_CONFIG_JARVIS, navegador=None,
                 turnos=None):
        self.view = dashboard_view
        self.usuario = usuario
        self.obtener_turno_actual = obtener_turno_actual

        # un recuadro/hilo por CAMARA, con su "Clave" (su nombre) como llave;
        # los nombres heredados "zona"/"por_zona" de aqui abajo se refieren a esa clave
        self.camaras_por_zona = {c["Clave"]: c for c in camaras}
        # lo que Jarvis y las consultas de datos entienden por "zona": las de la base (Ingreso, Patio...) y ademas cada camara,
        # que es su propio lugar y se llama como ella. {nombre: {"IdZona", "Nombre"}}
        self.zonas_por_nombre = {z["Nombre"]: z for z in zona_model.listar()}
        self.zonas_por_nombre.update({k: {"IdZona": c["IdZona"], "Nombre": k} for k, c in self.camaras_por_zona.items()})
        self.hilos_camara = {}
        self._ultimas_detecciones = {}
        self._conexiones_amenaza = {}
        self.dialogos_ampliados = {}
        self._estados = {}  # clave -> ultimo estado (para el resumen de Inicio)
        self.factor_zoom = {}
        # quienes quieren saber cuanto movimiento ve cada camara (ej. el Mapa
        # del lugar): funciones (clave, nivel 0..1), ~2 veces por segundo
        self.oyentes_movimiento = []
        # idem con lo que ve la IA de personas: funciones (clave, [personas])
        self.oyentes_personas = []
        # lista, no una sola variable: si se mueven dos camaras (zonas
        # distintas) casi al mismo tiempo, una sola variable pierde la
        # referencia a la primera mientras todavia esta corriendo (riesgo
        # de que Python la recolecte a mitad de la llamada ONVIF)
        self._hilos_ptz_activos = []

        # Jarvis: TODA frase (escrita o hablada) pasa por Jarvis.procesar; el entorno traduce sus acciones a este
        # controlador (hereda sus reglas) y la voz de salida es un gestor con cola
        self.voz = gestor_voz if gestor_voz is not None else GestorDeVoz()
        self.tarjeta = tarjeta
        self.view.voz_silenciada.connect(self.voz.silenciar)
        self._sesion_calibracion = None      # SesionDeCalibracion mientras se calibra la palabra de activacion
        self._timer_calibracion = QTimer()   # una calibracion sin terminar se cancela sola a los 60 s
        self._timer_calibracion.setSingleShot(True)
        self._timer_calibracion.setInterval(self.CALIBRACION_SEGUNDOS * 1000)
        self._timer_calibracion.timeout.connect(lambda: self._cancelar_calibracion('se acabó el tiempo'))
        self.view.calibracion_solicitada.connect(self._calibrar)
        self._ruta_alias = ruta_alias
        self._ahora = ahora
        self._origen_pendiente = None        # canal por el que se propuso la confirmacion viva
        self._descripcion_en_tarjeta = None
        self._timer_confirmacion = QTimer()  # cuenta regresiva y vencimiento de la tarjeta
        self._timer_confirmacion.setInterval(500)
        self._timer_confirmacion.timeout.connect(self._tick_confirmacion)
        self._ronda = None                   # la Ronda viva (una vuelta por las zonas), o None
        self._timer_ronda = QTimer()         # cada tick pasa a la siguiente zona; se detiene al terminar o cancelar
        self._timer_ronda.timeout.connect(self._tick_ronda)
        if tarjeta is not None:
            tarjeta.aceptada.connect(self._aceptar_por_boton)
            tarjeta.cancelada.connect(self._cancelar_por_boton)
        self._limite_ip = LimiteBusqueda()      # una busqueda de IP por minuto por camara
        self._hilo_ip = None
        self._busqueda_id = None                # IdCamara de la camara por la que se busca la IP nueva
        self.estado_por_zona = self._estados   # 'conectada' | 'sin_senal' | 'sabotaje', segun lo ultimo que informo cada camara
        self.entorno = EntornoMonitoreo(self, ir_a_dashboard or (lambda: None), navegador=navegador, turnos=turnos,
                                        ahora=ahora)
        self.jarvis = Jarvis(self.entorno, lambda: list(self.zonas_por_nombre), alias=cargar_alias(ruta_alias),
                             ahora=ahora)

        self._puente_reporte = _PuenteReporte()
        self._puente_reporte.resultado.connect(lambda msg: self.view.registrar_evento(f"[REPORTE] {msg}"))
        self._puente_telegram = _PuenteTelegram()
        self._puente_telegram.resultado.connect(
            lambda ok, msg: self.view.registrar_evento(f"[TELEGRAM] {msg}")
        )
        self._puente_alertas = _PuenteAlertas()
        self._puente_alertas.resultado.connect(
            lambda ok, msg: self.view.registrar_evento(f"[ALERTA AL CELULAR] {msg}")
        )
        self._puente_simulacro = _PuenteSimulacro()
        self._puente_simulacro.disparado.connect(self._activar_alarma)

        self.view.capturar_evidencia.connect(self.capturar_evidencia)
        self.view.ampliar_zona.connect(self._ampliar_a_pedido)
        self.view.reconectar_zona.connect(self.reconectar_camara)
        self.view.comando_manual_enviado.connect(self._procesar_comando_manual)
        self.view.hablar_presionado.connect(self._empezar_a_hablar)
        self.view.hablar_soltado.connect(self._terminar_de_hablar)
        self.view.deteccion_gesto_alternada.connect(self._alternar_deteccion_gesto)
        self.view.panico_manual.connect(self.activar_panico)
        self.view.fatiga_confirmada.connect(self._confirmar_fatiga)
        self.view.deteccion_amenaza_alternada.connect(self._alternar_deteccion_amenaza)
        self.view.resumen_solicitado.connect(self._on_resumen_solicitado)

        self.view.asistente_voz_alternado.connect(self._alternar_voz)
        self.view.alarma_silenciada.connect(lambda: self._silenciar_alarma("silenciada por el vigilante"))
        self.view.ocultar_zona.connect(self.ocultar_camara)
        self.view.mostrar_zona.connect(self.mostrar_camara)

        # camaras suspendidas ("Ocultar"): no se conectan ni se ven. Se guarda
        # por IdCamara en la configuracion de ESTA PC (QSettings), no en la
        # base: cada puesto de monitoreo decide que quiere ver sin cambiarle
        # nada a los demas, y no hace falta tocar el esquema de la BD
        self._ajustes = QSettings("ProyectoCAM", "CentroMonitoreo")
        self._ids_ocultos = self._leer_ids_ocultos()
        self._zonas_ocultas = {c["Clave"] for c in camaras if c["IdCamara"] in self._ids_ocultos}
        for zona in self._zonas_ocultas:
            self.view.set_zona_oculta(zona, True)

        # sirena de camara tapada: suena mientras haya alguna zona en
        # sabotaje; se apaga sola al destaparlas, con el boton, o al llegar
        # al tiempo maximo (para no sonar toda la noche si nadie esta)
        self._zonas_en_sabotaje = set()
        self._alarma_sonando = False
        alarma_service.preparar()
        self._timer_alarma = QTimer()
        self._timer_alarma.setSingleShot(True)
        self._timer_alarma.timeout.connect(lambda: self._silenciar_alarma("paso el tiempo maximo de 60 s"))

        self.hilo_grabacion = None          # boton de "mantener para hablar" (graba mientras esta apretado)
        self._hilos_voz_terminando = []
        self.hilo_voz = None                 # escucha continua con la palabra "jarvis" (manos libres)
        self.hilo_asistente = None
        # orbe de Jarvis: el estado se deduce de lo que ya existe (microfono, asistente, voz de salida) y se consulta
        # varias veces por segundo, asi no hay que avisarle desde cada rincon
        self._escuchando_hilo = False
        self._reconociendo = False
        self._estado_orbe = None
        self._timer_orbe = QTimer()
        self._timer_orbe.setInterval(120)
        self._timer_orbe.timeout.connect(self._actualizar_orbe)
        self._timer_orbe.start()
        self.hilo_sugerencia = None          # la frase del LLM para una sugerencia (solo bitacora; no bloquea al asistente)
        self.detector_panico = None
        self.detector_amenaza = None
        self._gesto_activando = False

        # cola de arranque: iniciar dos o mas hilos que cargan librerias
        # nativas pesadas (FFmpeg de cada camara) al mismo tiempo resulto
        # inestable (crash) - tanto al iniciar sesion como al agregar una
        # camara nueva mientras otra recien estaba arrancando. Por eso TODO
        # arranque nativo (el inicial y cualquiera agregado despues en
        # caliente) pasa por _programar_arranque_nativo, que los serializa.
        # El detector de gestos (mediapipe/TensorFlow Lite, el mas pesado de
        # todos) ya NO arranca solo: queda apagado hasta que el usuario
        # active la casilla "Activar deteccion de gesto", asi nunca compite
        # con el arranque de las camaras ni gasta CPU/RAM de mas por defecto.
        self._proximo_arranque_disponible = 0.0
        for camara in camaras:
            if camara["Clave"] in self._zonas_ocultas:
                continue  # suspendida: ni se conecta (no ocupa conexion del DVR ni CPU)
            self._programar_arranque_nativo(lambda c=camara: self._iniciar_hilo_camara(c))
        # deteccion de amenazas: a diferencia del gesto de panico, arranca sola
        # por defecto (es proteccion central, no un gesto secundario); la
        # casilla "Desactivar deteccion de amenazas" es la valvula de escape
        # si en un equipo sin GPU genera lag perceptible
        self._arranque_amenaza_pendiente = True   # la deteccion ya esta 'activa' aunque el hilo arranque despues
        self._programar_arranque_nativo(self._iniciar_detector_amenaza, paso_seg=self.PASO_ARRANQUE_AMENAZA_SEG)
        self._identificar_grabadores()

        self.fatiga = AuditorFatiga()
        self.fatiga.pedir_confirmacion.connect(self._pedir_confirmacion_fatiga)
        self.fatiga.fatiga_detectada.connect(self._fatiga_detectada)
        self.fatiga.confirmado.connect(self._fatiga_confirmada_ok)
        self.fatiga.iniciar()

        iniciar_calentamiento()   # el LLM carga en segundo plano: la primera pregunta no paga el arranque en frio

        self._actualizar_manual_ptz()

    def _actualizar_manual_ptz(self):
        """El manual de comandos (boton "Ver manual de comandos") solo debe
        ofrecer mover/presets en las zonas que de verdad tienen una camara
        con motor PTZ marcado ahora mismo - se recalcula cada vez que una
        camara se agrega o se quita."""
        zonas_con_ptz = sorted(z for z, c in self.camaras_por_zona.items() if self._tiene_ptz(c))
        self.view.actualizar_disponibilidad_ptz(zonas_con_ptz)

    # margenes entre arranques de hilos nativos (ver _programar_arranque_nativo):
    # se eligieron observando cuanto tarda cada uno en terminar de verdad, no
    # solo en "empezar" - un margen mas corto dejaba crashes intermitentes
    CALIBRACION_SEGUNDOS = 60
    PASO_ARRANQUE_SEG = 0.8
    PASO_ARRANQUE_PANICO_SEG = 2.5
    PASO_ARRANQUE_AMENAZA_SEG = 2.5

    def encolar_arranque_nativo(self, funcion, paso_seg=None):
        """Punto de entrada publico para OTROS controladores (ej.
        CamaraController, al probar una conexion o detectar camaras USB
        desde la pestana "Camaras"): usan la misma cola de abajo para que
        esos intentos nunca abran FFmpeg/OpenCV al mismo tiempo que una
        camara del Centro de Monitoreo esta arrancando o reconectando."""
        self._programar_arranque_nativo(funcion, paso_seg=paso_seg)

    def _programar_arranque_nativo(self, funcion, paso_seg=None):
        """Serializa el arranque de hilos que inicializan librerias nativas
        pesadas (FFmpeg por camara, mediapipe): nunca se inician dos a la
        vez, sin importar si es el arranque inicial o una camara agregada
        en caliente poco despues de otra."""
        paso_seg = self.PASO_ARRANQUE_SEG if paso_seg is None else paso_seg
        ahora = time.time()
        espera = max(0.0, self._proximo_arranque_disponible - ahora)
        self._proximo_arranque_disponible = ahora + espera + paso_seg
        QTimer.singleShot(int(espera * 1000), funcion)

    def _alternar_deteccion_gesto(self, activar):
        if activar:
            if self.detector_panico is not None or self._gesto_activando:
                return  # ya esta activa, o ya se programo su arranque
            # el arranque real queda programado con un retraso (paso_seg),
            # asi que self.detector_panico sigue en None hasta que de verdad
            # arranca: esta bandera es la que de verdad marca "ya pedido",
            # para no programar dos arranques si se alterna rapido el
            # checkbox (eso terminaba creando dos detectores de mediapipe a
            # la vez sobre la misma camara, uno de ellos huerfano)
            self._gesto_activando = True
            self.view.lbl_estado_gesto.setText("Deteccion de gesto: activando...")
            self._programar_arranque_nativo(self._iniciar_detector_panico, paso_seg=self.PASO_ARRANQUE_PANICO_SEG)
        else:
            self._gesto_activando = False  # cancela el arranque si aun no se habia disparado
            if self.detector_panico is None:
                return
            hilo_webcam = self.hilos_camara.get(self._clave_panico())
            if hilo_webcam:
                try:
                    hilo_webcam.frame_listo.disconnect(self.detector_panico.alimentar_frame)
                except TypeError:
                    pass
            self.detector_panico.detener()
            self.detector_panico.finished.connect(self.detector_panico.deleteLater)
            self.detector_panico = None
            self.view.lbl_estado_gesto.setText("Deteccion de gesto: desactivada")

    def _iniciar_detector_panico(self):
        if not self._gesto_activando:
            return  # el usuario lo desactivo antes de que le tocara arrancar
        self._gesto_activando = False
        self.detector_panico = DetectorPanicoThread()
        self.detector_panico.gesto_detectado.connect(self.activar_panico)
        self.detector_panico.no_disponible.connect(
            lambda msg: self.view.lbl_estado_gesto.setText(f"Deteccion de gesto: {msg}")
        )
        self.detector_panico.started.connect(
            lambda: self.view.lbl_estado_gesto.setText("Deteccion de gesto: activa en la webcam")
        )
        self.detector_panico.progreso.connect(self._actualizar_progreso_gesto)
        hilo_webcam = self.hilos_camara.get(self._clave_panico())
        if hilo_webcam:
            hilo_webcam.frame_listo.connect(self.detector_panico.alimentar_frame)
        self.detector_panico.start()

    def _conectar_camara_al_detector(self, zona, hilo):
        """frame_listo es Signal(object): emite solo el frame.
        alimentar_frame(zona, frame) necesita los dos, asi que la conexion
        tiene que pasar por un lambda que capture la zona -- conectarlos
        directo (sin el lambda) deja pasar un TypeError en cada frame."""
        conexion = hilo.frame_listo.connect(
            lambda frame, z=zona: self.detector_amenaza.alimentar_frame(z, frame)
        )
        self._conexiones_amenaza[hilo] = conexion

    def _desconectar_camaras_del_detector(self):
        for hilo, conexion in self._conexiones_amenaza.items():
            try:
                hilo.frame_listo.disconnect(conexion)
            except TypeError:
                pass
        self._conexiones_amenaza.clear()

    def _iniciar_detector_amenaza(self):
        if not self._arranque_amenaza_pendiente:
            return                         # se pidio apagarla antes de que el arranque diferido corriera
        self._arranque_amenaza_pendiente = False
        self.detector_amenaza = DetectorAmenazaThread()
        self.detector_amenaza.amenaza_detectada.connect(self._on_amenaza_detectada)
        self.detector_amenaza.detecciones_actualizadas.connect(self._on_detecciones_actualizadas)
        self.detector_amenaza.no_disponible.connect(self._on_amenaza_no_disponible)
        self.detector_amenaza.started.connect(
            lambda: self.view.lbl_estado_amenaza.setText("Deteccion de amenazas: activa")
        )
        for zona, hilo in self.hilos_camara.items():
            self._conectar_camara_al_detector(zona, hilo)
        self.detector_amenaza.start()

    def _on_amenaza_no_disponible(self, mensaje):
        self.view.registrar_evento(f"[AMENAZA] {mensaje}")
        self.view.lbl_estado_amenaza.setText(f"Deteccion de amenazas: {mensaje}")
        # sin esto, cada frame de cada camara seguia llamando al detector ya en None
        self._desconectar_camaras_del_detector()
        self.detector_amenaza = None

    @property
    def deteccion_amenaza_activa(self):
        return self.detector_amenaza is not None or self._arranque_amenaza_pendiente

    def establecer_deteccion_amenaza(self, activar):
        """Activa o apaga la deteccion y deja la casilla de la vista en el mismo estado (la usa Jarvis)."""
        self._alternar_deteccion_amenaza(activar)
        self.view.set_deteccion_amenaza(activar)

    def _alternar_deteccion_amenaza(self, activar):
        if activar:
            if self.detector_amenaza is not None or self._arranque_amenaza_pendiente:
                return  # ya esta activa (o activandose)
            self._arranque_amenaza_pendiente = True
            self._iniciar_detector_amenaza()
        else:
            if self._arranque_amenaza_pendiente:
                self._arranque_amenaza_pendiente = False        # el arranque diferido ya no arranca nada
                self.view.lbl_estado_amenaza.setText("Deteccion de amenazas: desactivada")
                return
            if self.detector_amenaza is None:
                return
            self._desconectar_camaras_del_detector()
            self.detector_amenaza.detener()
            self.detector_amenaza.finished.connect(self.detector_amenaza.deleteLater)
            self.detector_amenaza = None
            self.view.lbl_estado_amenaza.setText("Deteccion de amenazas: desactivada")

    def resumen_camaras(self):
        """(en linea, total) de las camaras no ocultas."""
        visibles = [k for k in self.camaras_por_zona if k not in self._zonas_ocultas]
        en_linea = sum(1 for k in visibles if self._estados.get(k) in ("conectada", "reconectando"))
        return en_linea, len(visibles)

    def estado_camaras(self):
        """Estado en vivo de cada camara no oculta - lo unico que sabe esto
        es esta instancia (no esta en la base): lo usa la API para la app
        de Android, igual que el resumen de Inicio."""
        return [
            {
                "zona": zona,
                "nombre": camara["Nombre"],
                "en_linea": self._estados.get(zona) in ("conectada", "reconectando"),
                "en_sabotaje": zona in self._zonas_en_sabotaje,
            }
            for zona, camara in self.camaras_por_zona.items()
            if zona not in self._zonas_ocultas
        ]

    def _clave_panico(self):
        """El gesto de panico se mira en la webcam de la PC (la que tiene
        delante el vigilante): la primera camara USB registrada."""
        return next((k for k, c in self.camaras_por_zona.items() if c["TipoConexion"] == "USB"), None)

    def _camara_panico(self):
        """Camara a la que se asignan las incidencias de panico/fatiga: la
        webcam, o cualquiera si no hay webcam."""
        return self.camaras_por_zona.get(self._clave_panico()) or next(iter(self.camaras_por_zona.values()), None)

    # ---------------- alta de camaras (cualquier marca) ----------------
    def _iniciar_hilo_camara(self, camara):
        zona = camara["Clave"]
        # el arranque se programa con retraso (cola nativa): para cuando le
        # toca, la camara pudo haberse ocultado, quitado o reemplazado
        actual = self.camaras_por_zona.get(zona)
        if zona in self._zonas_ocultas or not actual or actual["IdCamara"] != camara["IdCamara"]:
            return None
        hilo_anterior = self.hilos_camara.get(zona)
        if hilo_anterior and hilo_anterior.id_camara == camara["IdCamara"] and hilo_anterior.isRunning():
            return hilo_anterior  # ya esta corriendo (ej. Mostrar pulsado dos veces)
        self.factor_zoom.setdefault(zona, 1.0)

        # si ya habia un hilo corriendo para esta zona (ej. dos camaras
        # registradas en la misma zona), se detiene antes de arrancar el
        # nuevo: evita dos hilos nativos (FFmpeg) compitiendo por el mismo
        # recuadro, lo que en la practica resulto inestable
        if hilo_anterior:
            self._retirar_hilo(hilo_anterior)

        hilo = CamaraThread(
            camara["IdCamara"], zona, camara["Nombre"],
            camara["TipoConexion"], camara["UrlConexion"],
        )
        hilo.frame_listo.connect(lambda frame, z=zona: self._on_frame(z, frame))
        hilo.estado_cambiado.connect(lambda estado, z=zona: self._on_estado(z, estado))
        hilo.sabotaje_detectado.connect(self._on_sabotaje)
        hilo.sin_vision.connect(lambda ciega, z=zona: self._on_sin_vision(z, ciega))
        hilo.cruce_linea.connect(lambda s, e, sa, z=zona: self._on_cruce_linea(z, s, e, sa))
        hilo.movimiento.connect(lambda nivel, z=zona: self._on_movimiento(z, nivel))
        hilo.personas_detectadas.connect(lambda personas, z=zona: self._on_personas(z, personas))
        linea = self._leer_linea(camara["IdCamara"])
        if linea:
            hilo.detector_linea = DetectorLinea(*linea)
        if self._ajustes.value(f"ia/{camara['IdCamara']}", "") == "1":
            self._encender_ia(hilo, camara["IdCamara"])
        self.hilos_camara[zona] = hilo
        hilo.start()
        if zona == self._clave_panico() and getattr(self, "detector_panico", None):
            hilo.frame_listo.connect(self.detector_panico.alimentar_frame)
        if getattr(self, "detector_amenaza", None):
            self._conectar_camara_al_detector(zona, hilo)
        return hilo

    def _retirar_hilo(self, hilo):
        """Detiene un hilo de camara sin destruirlo mientras sigue corriendo:
        puede estar hasta ~4s dentro de una apertura RTSP (timeout real), y
        soltar la ultima referencia a un QThread vivo cierra la app de golpe.
        Se guarda en _hilos_retirados hasta que termine solo."""
        hilo.detener()
        try:
            hilo.frame_listo.disconnect()
            hilo.estado_cambiado.disconnect()
            hilo.sabotaje_detectado.disconnect()
            hilo.sin_vision.disconnect()
            hilo.cruce_linea.disconnect()
            hilo.movimiento.disconnect()
            hilo.personas_detectadas.disconnect()
        except TypeError:
            pass
        if hilo.wait(1500):
            return
        retirados = self.__dict__.setdefault("_hilos_retirados", [])
        retirados.append(hilo)
        hilo.finished.connect(lambda h=hilo: h in retirados and retirados.remove(h))

    def agregar_camara(self, camara):
        """Agrega una camara en caliente (su propio recuadro, al lado de las
        demas de su grupo), sin reiniciar la app. Cualquier marca: RTSP sirve
        para IP de cualquier fabricante, USB para webcams locales."""
        camara.setdefault("Clave", camara["Nombre"])
        zona = camara["Clave"]

        self.camaras_por_zona[zona] = camara
        self.zonas_por_nombre[zona] = {"IdZona": camara["IdZona"], "Nombre": zona}
        # una camara recien agregada siempre se muestra
        self._zonas_ocultas.discard(zona)
        if camara["IdCamara"] in self._ids_ocultos:
            self._ids_ocultos.discard(camara["IdCamara"])
            self._guardar_ids_ocultos()

        self.view.agregar_zona_frame(camara)
        self._programar_arranque_nativo(lambda c=camara: self._iniciar_hilo_camara(c))
        self._actualizar_manual_ptz()
        self.view.registrar_evento(
            f"[CAMARA] Nueva camara: {camara['Nombre']} ({camara['Marca']}, {camara['TipoConexion']})."
        )
        if camara.get("IdDispositivo"):
            self._identificar_grabadores([camara["IdDispositivo"]])

    def quitar_camara(self, id_camara):
        """Detiene la camara y borra su recuadro por completo del Centro de
        Monitoreo (ni el recuadro, ni la vista ampliada si estaba abierta)."""
        zona = next((k for k, c in self.camaras_por_zona.items() if c["IdCamara"] == id_camara), None)
        if zona is None:
            return
        if zona == self._clave_panico() and self.view.chk_gesto.isChecked():
            # era la webcam del panico silencioso: apagar la deteccion de
            # gesto en vez de dejarla "activa" para siempre sin camara que
            # mirar (el checkbox se desincronizaria del estado real)
            self.view.chk_gesto.setChecked(False)
        hilo = self.hilos_camara.pop(zona, None)
        if hilo:
            self._retirar_hilo(hilo)
        camara = self.camaras_por_zona.pop(zona, None)
        self.zonas_por_nombre.pop(zona, None)
        self.factor_zoom.pop(zona, None)
        self._zonas_ocultas.discard(zona)
        if camara and camara["IdCamara"] in self._ids_ocultos:
            self._ids_ocultos.discard(camara["IdCamara"])
            self._guardar_ids_ocultos()
        self._quitar_de_alarma(zona)

        dialogo = self.dialogos_ampliados.pop(zona, None)
        if dialogo:
            dialogo.close()
            dialogo.deleteLater()

        self.view.quitar_zona_frame(zona)
        self._actualizar_manual_ptz()
        self.view.registrar_evento(f"[CAMARA] Camara {zona} quitada por el administrador.")

    # ---------------- ocultar / mostrar (suspender) camaras ----------------
    def _leer_ids_ocultos(self):
        valor = self._ajustes.value("camaras_ocultas", [])
        if isinstance(valor, str):  # QSettings devuelve str si la lista tenia un solo elemento
            valor = [valor]
        ids = set()
        for v in valor or []:
            try:
                ids.add(int(v))
            except (TypeError, ValueError):
                pass
        return ids

    def _guardar_ids_ocultos(self):
        self._ajustes.setValue("camaras_ocultas", [str(i) for i in sorted(self._ids_ocultos)])

    def ocultar_camara(self, zona):
        """Suspende la camara: corta su conexion (libera el canal del
        DVR/NVR y la CPU de decodificar) y la saca de la grilla. Si estaba en
        alarma por sabotaje, esa zona deja de contar para la sirena."""
        camara = self.camaras_por_zona.get(zona)
        if not camara or zona in self._zonas_ocultas:
            return
        self._zonas_ocultas.add(zona)
        self._ids_ocultos.add(camara["IdCamara"])
        self._guardar_ids_ocultos()

        hilo = self.hilos_camara.pop(zona, None)
        if hilo:
            self._retirar_hilo(hilo)
        dialogo = self.dialogos_ampliados.get(zona)
        if dialogo:
            dialogo.close()
        self._quitar_de_alarma(zona)
        self.view.set_zona_oculta(zona, True)
        self.view.registrar_evento(
            f"[CAMARA] {zona} oculta: suspendida (no se ve ni detecta sabotaje). "
            "Para verla de nuevo use el boton \"Ocultas\" de su grupo."
        )

    def mostrar_camara(self, zona):
        camara = self.camaras_por_zona.get(zona)
        if not camara or zona not in self._zonas_ocultas:
            return
        self._zonas_ocultas.discard(zona)
        self._ids_ocultos.discard(camara["IdCamara"])
        self._guardar_ids_ocultos()
        self.view.set_zona_oculta(zona, False)
        self._programar_arranque_nativo(lambda c=camara: self._iniciar_hilo_camara(c))
        self.view.registrar_evento(f"[CAMARA] {zona} visible de nuevo, reconectando...")

    def _quitar_de_alarma(self, zona):
        if zona in self._zonas_en_sabotaje:
            self._zonas_en_sabotaje.discard(zona)
            if not self._zonas_en_sabotaje:
                self._silenciar_alarma(f"{zona} ya no esta en monitoreo")
            elif self._alarma_sonando:
                self.view.set_alarma_sonando(True, sorted(self._zonas_en_sabotaje))

    # ---------------- titulo DVR / NVR de cada grupo ----------------
    def _identificar_grabadores(self, ids=None):
        """Pregunta en segundo plano a cada grabador su modelo, para titular
        su grupo como DVR o NVR (ej. 'NVR "angel" — Dahua · DHI-NVR1108HS').
        Si no responde, el grupo queda como 'Grabador'."""
        ids = set(ids) if ids else {c["IdDispositivo"] for c in self.camaras_por_zona.values() if c.get("IdDispositivo")}
        if not ids:
            return
        hilos = self.__dict__.setdefault("_hilos_identificacion", [])
        consulta = _ConsultaDispositivosThread(ids)
        consulta.listos.connect(self._iniciar_identificacion_grabadores)
        consulta.finished.connect(lambda h=consulta: h in hilos and hilos.remove(h))
        hilos.append(consulta)
        consulta.start()

    def _iniciar_identificacion_grabadores(self, dispositivos):
        if not dispositivos:
            return
        hilos = self.__dict__.setdefault("_hilos_identificacion", [])
        hilo = IdentificarGrabadoresThread(dispositivos)
        hilo.identificado.connect(self._grabador_identificado)
        hilo.finished.connect(lambda h=hilo: h in hilos and hilos.remove(h))
        hilos.append(hilo)
        hilo.start()

    def _grabador_identificado(self, id_dispositivo, tipo, modelo):
        camara = next((c for c in self.camaras_por_zona.values() if c.get("IdDispositivo") == id_dispositivo), None)
        if camara:
            self.view.actualizar_titulo_grabador(
                id_dispositivo, self.view.titulo_grabador(camara, tipo, modelo or None)
            )

    def reconectar_camara(self, zona):
        """Fuerza una reconexion manual (resincroniza el video de inmediato)."""
        hilo = self.hilos_camara.get(zona)
        if not hilo:
            self.view.registrar_evento(f"No hay camara activa en {zona} para reconectar.")
            return False
        hilo.forzar_reconexion()
        self.view.registrar_evento(f"[CAMARA] Reconexion solicitada para {zona}.")
        return True

    # ---------------- camara: frame, zoom y estado ----------------
    def _aplicar_zoom(self, frame, factor):
        if factor <= 1.0:
            return frame
        alto, ancho = frame.shape[:2]
        nuevo_ancho = max(1, int(ancho / factor))
        nuevo_alto = max(1, int(alto / factor))
        x0 = (ancho - nuevo_ancho) // 2
        y0 = (alto - nuevo_alto) // 2
        recorte = frame[y0:y0 + nuevo_alto, x0:x0 + nuevo_ancho]
        return cv2.resize(recorte, (ancho, alto), interpolation=cv2.INTER_LINEAR)

    def _on_frame(self, zona, frame):
        try:
            deteccion_cacheada = self._ultimas_detecciones.get(zona)
            if deteccion_cacheada and (time.time() - deteccion_cacheada[0]) < VENCIMIENTO_RECUADRO_SEG:
                # .copy(): este frame es el mismo objeto que CamaraThread emite
                # tambien hacia _actualizar_sabotaje y hacia la cola del
                # detector de amenazas; dibujar encima sin copiar lo alteraria
                # para esos otros consumidores
                frame = _dibujar_detecciones(frame.copy(), deteccion_cacheada[1])
            factor = self.factor_zoom.get(zona, 1.0)
            if factor > 1.0:
                frame = self._aplicar_zoom(frame, factor)
            zf = self.view.zona_widget(zona)
            if zf:
                zf.mostrar_frame(frame)
            dialogo = self.dialogos_ampliados.get(zona)
            if dialogo and dialogo.isVisible():
                dialogo.mostrar_frame(frame)
        finally:
            # pide el siguiente frame recien ahora (ver CamaraThread.confirmar_entrega)
            hilo = self.hilos_camara.get(zona)
            if hilo:
                hilo.confirmar_entrega()

    def _actualizar_progreso_gesto(self, detectando, segundos):
        if detectando and segundos > 0.2:
            self.view.lbl_estado_gesto.setText(
                f"Deteccion de gesto: ¡mano detectada! sosteniendo {segundos:.1f}s / 3.0s"
            )
        elif detectando:
            self.view.lbl_estado_gesto.setText("Deteccion de gesto: mano detectada...")
        else:
            self.view.lbl_estado_gesto.setText("Deteccion de gesto: activa (sin manos arriba)")

    def _on_estado(self, zona, estado):
        if zona in self._zonas_ocultas:
            return  # aviso rezagado de un hilo ya suspendido
        self._estados[zona] = estado
        if estado == "sin_senal":
            self._buscar_nueva_ip(zona)
        zf = self.view.zona_widget(zona)
        if zf:
            zf.actualizar_estado(estado)
        if estado == "sabotaje":
            self.view.registrar_evento(f"[ALERTA] Posible sabotaje detectado en {zona}.")
            self._zonas_en_sabotaje.add(zona)
            self._activar_alarma()
        elif zona in self._zonas_en_sabotaje:
            # se destapo (o perdio senal/reconecta): esa zona ya no cuenta
            self._zonas_en_sabotaje.discard(zona)
            if not self._zonas_en_sabotaje:
                self._silenciar_alarma(motivo="la camara volvio a verse normal")
            elif self._alarma_sonando:
                self.view.set_alarma_sonando(True, sorted(self._zonas_en_sabotaje))

    def _on_sin_vision(self, zona, ciega):
        """Imagen casi negra por mucho tiempo (oscuridad o camara tapada): solo se avisa en pantalla y en la bitacora.
        Sin sirena ni incidencia: desde afuera no se puede saber si es sabotaje."""
        if zona in self._zonas_ocultas:
            return
        zf = self.view.zona_widget(zona)
        if ciega:
            self.view.registrar_evento(
                f"[CAMARA] {zona} no ve nada: la imagen lleva mas de 30 s casi negra (oscuridad o camara tapada)."
            )
        else:
            self.view.registrar_evento(f"[CAMARA] {zona} vuelve a ver.")
        if zf:
            zf.mostrar_aviso("AVISO: no ve nada (oscuridad o tapada)" if ciega else None)

    # ---------------- cambio de IP de una camara ----------------
    def _buscar_nueva_ip(self, zona):
        """Una camara con MAC conocida que cae a sin_senal puede haber cambiado de IP: se la busca por MAC en la red
        local. Una a la vez y una por minuto por camara (sin_senal se repite en cada reintento)."""
        camara = self.camaras_por_zona.get(zona)
        if not camara or camara.get("TipoConexion") == "USB" or not camara.get("Mac"):
            return
        if self._hilo_ip is not None and self._hilo_ip.isRunning():
            return
        rango = rango_local()
        if not rango or not self._limite_ip.permitir(zona):
            return
        self._busqueda_id = camara["IdCamara"]
        self._hilo_ip = BusquedaIpThread(zona, camara["Mac"], rango, ip_actual=urlparse(camara["UrlConexion"]).hostname)
        self._hilo_ip.encontrada.connect(self._al_encontrar_ip)
        self._hilo_ip.start()

    def _al_encontrar_ip(self, zona, ip):
        camara = self.camaras_por_zona.get(zona)
        if not camara or camara["IdCamara"] != self._busqueda_id:
            return                          # la camara de la zona se edito o reemplazo mientras se buscaba
        anterior = urlparse(camara["UrlConexion"]).hostname
        if ip == anterior:
            return                          # solo estaba caida: la IP es la misma
        rechazadas = self.__dict__.setdefault("_ips_rechazadas", set())
        if (zona, ip) in rechazadas:
            return                          # ya dijo que no: la busqueda se repite cada minuto y no se le vuelve a preguntar
        if not self.view.confirmar_cambio_ip(zona, anterior, ip):
            rechazadas.add((zona, ip))
            return
        nueva_url = url_con_nueva_ip(camara["UrlConexion"], ip)
        camara_model.actualizar_ip(camara["IdCamara"], ip, nueva_url)
        camara["UrlConexion"], camara["Ip"] = nueva_url, ip
        hilo = self.hilos_camara.pop(zona, None)
        if hilo is not None:
            self._retirar_hilo(hilo)
        self._programar_arranque_nativo(lambda c=camara: self._iniciar_hilo_camara(c))      # igual que las demas altas: de a una
        self.view.registrar_evento(f"[CAMARA] {zona} cambió de IP: {anterior} → {ip}")

    def _cortar_busqueda_ip(self):
        hilo, self._hilo_ip = self._hilo_ip, None
        if hilo is not None:
            try:
                hilo.encontrada.disconnect()
            except (TypeError, RuntimeError):
                pass
            hilo.cancelar()
            if not hilo.wait(3000):                     # sigue en `arp -a`: no se suelta un QThread vivo (cerraria la app)
                retirados = self.__dict__.setdefault("_hilos_retirados", [])
                retirados.append(hilo)
                hilo.finished.connect(lambda h=hilo: h in retirados and retirados.remove(h))

    # ---------------- sirena de camara tapada ----------------
    DURACION_MAXIMA_ALARMA_MS = 60_000

    def _activar_alarma(self):
        if not self._alarma_sonando:
            if not alarma_service.iniciar_sirena():
                QApplication.beep()
            self._alarma_sonando = True
        self._timer_alarma.start(self.DURACION_MAXIMA_ALARMA_MS)
        self.view.set_alarma_sonando(True, sorted(self._zonas_en_sabotaje))

    def _silenciar_alarma(self, motivo):
        if not self._alarma_sonando:
            return
        alarma_service.detener_sirena()
        self._alarma_sonando = False
        self._timer_alarma.stop()
        self.view.set_alarma_sonando(False)
        self.view.registrar_evento(f"[ALARMA] Sirena apagada ({motivo}).")

    # ---------------- sabotaje automatico ----------------
    def _on_sabotaje(self, zona, ruta_video, ruta_foto, es_simulacro=False):
        camara_info = self.camaras_por_zona.get(zona)
        if not camara_info:
            return
        # el hash SHA-256 y los INSERT a la base van en un hilo aparte: hacerlo
        # aca mismo (hilo de la UI) trababa el video de TODAS las camaras
        # mientras duraba (ver _GuardarEvidenciaSabotajeThread)
        hilos = self.__dict__.setdefault("_hilos_evidencia", [])
        hilo = _GuardarEvidenciaSabotajeThread(
            zona, camara_info, ruta_video, ruta_foto,
            self.usuario["IdUsuario"], self.obtener_turno_actual(),
            tipo="Simulacro" if es_simulacro else "Sabotaje",
            severidad="Normal" if es_simulacro else "Alta",
        )
        hilo.listo.connect(self._evidencia_sabotaje_lista)
        hilo.finished.connect(lambda h=hilo: h in hilos and hilos.remove(h))
        hilos.append(hilo)
        hilo.start()
        # (el sonido ya lo da la sirena, que arranca en _on_estado apenas se
        # detecta, sin esperar a que se exporte la evidencia)

    def disparar_simulacro(self, zona):
        """Dispara un simulacro de sabotaje en una zona ya conectada (para la
        demo): reutiliza el mismo pipeline de evidencia que el sabotaje real,
        marcado como Tipo="Simulacro"/Severidad="Normal". Deliberadamente NO
        agrega la zona a self._zonas_en_sabotaje: ese set solo se limpia
        cuando la camara "se destapa" de verdad, y una zona simulada nunca
        pasa por ese camino - el costo aceptado es que el resumen de la
        alarma no lista esta zona por nombre."""
        hilo = self.hilos_camara.get(zona)
        if hilo is None:
            return False
        self._puente_simulacro.disparado.emit()
        hilo.disparar_simulacro()
        return True

    def _evidencia_sabotaje_lista(self, zona, mensaje, datos_alerta, es_simulacro=False):
        self.view.registrar_evento(mensaje)
        if datos_alerta is None:
            return
        ruta_foto, hash_foto = datos_alerta
        encabezado = (
            "🧪 SIMULACRO (no es un sabotaje real)\n" if es_simulacro
            else "🚨 ALERTA: camara tapada o movida\n"
        )
        alertas_service.enviar_alerta_async(
            ruta_foto,
            f"{encabezado}"
            f"Camara: {zona}\n"
            f"Hora: {time.strftime('%d/%m/%Y %H:%M:%S')}\n"
            f"Foto: {SEGUNDOS_FOTO_ANTES} segundos antes del sabotaje\n"
            f"Firma SHA-256: {hash_foto}",
            al_terminar=self._puente_alertas.resultado.emit,
        )

    # ---------------- amenaza detectada por el modelo de visión ----------------
    def _on_detecciones_actualizadas(self, zona, detecciones):
        """Actualiza el recuadro en vivo en CADA inferencia, no solo cuando
        se dispara una incidencia (el cooldown no debe afectar al recuadro,
        solo a la incidencia/evidencia/Telegram)."""
        if detecciones:
            self._ultimas_detecciones[zona] = (time.time(), detecciones)
        else:
            self._ultimas_detecciones.pop(zona, None)

    def _on_amenaza_detectada(self, zona, detecciones):
        zona_info = self.zonas_por_nombre.get(zona)
        camara_info = self.camaras_por_zona.get(zona)
        if not zona_info:
            return

        descripcion = ", ".join(sorted({d["clase"] for d in detecciones}))
        hilo = self.hilos_camara.get(zona)
        ruta_foto, ruta_video = hilo.exportar_evidencia(f"amenaza_{zona}") if hilo else (None, None)

        id_incidencia = incidencia_model.crear(
            zona_info["IdZona"], "Amenaza", f"Amenaza detectada por el modelo: {descripcion}",
            id_camara=camara_info["IdCamara"] if camara_info else None,
            id_turno=self.obtener_turno_actual(),
            severidad="Critica",
        )

        hash_foto = None
        for ruta, tipo in [(ruta_foto, "Foto"), (ruta_video, "Video")]:
            if ruta and os.path.exists(ruta):
                hash_archivo = firmar_archivo(ruta)
                if tipo == "Foto":
                    hash_foto = hash_archivo
                evidencia_model.crear(
                    zona_info["IdZona"], ruta, tipo, hash_archivo,
                    id_usuario=self.usuario["IdUsuario"], id_incidencia=id_incidencia,
                )

        self.view.registrar_evento(f"[ALERTA] Amenaza detectada en {zona}: {descripcion}.")
        QApplication.beep()

        if ruta_foto and os.path.exists(ruta_foto) and hash_foto:
            telegram_service.enviar_foto_async(
                ruta_foto,
                f"🔫 AMENAZA detectada en {zona}: {descripcion}\nSHA-256: {hash_foto}",
                al_terminar=self._puente_telegram.resultado.emit,
            )

    # ---------------- captura manual de evidencia ----------------
    def capturar_evidencia(self, zona):
        """True si guardo la foto; False si no hay camara, zona o imagen (Jarvis lo necesita para informar).
        Tambien es el slot del boton: nunca deja salir una excepcion."""
        try:
            return self._capturar_evidencia(zona)
        except Exception as exc:
            self.view.registrar_evento(f"[EVIDENCIA] No se pudo capturar en {zona}: {exc}")
            return False

    def _capturar_evidencia(self, zona):
        hilo = self.hilos_camara.get(zona)
        camara = self.zonas_por_nombre.get(zona) or self.camaras_por_zona.get(zona)       # ambos traen el IdZona
        if not hilo or not camara:
            return False
        frame = hilo.capturar_snapshot()
        if frame is None:
            self.view.registrar_evento(f"No hay imagen disponible en {zona} para capturar evidencia.")
            return False

        marca_tiempo = time.strftime("%Y%m%d_%H%M%S")
        ruta = os.path.join(EVIDENCIAS_DIR, f"manual_{zona}_{marca_tiempo}.jpg".replace(" ", "_"))
        cv2.imwrite(ruta, frame)
        hash_archivo = firmar_archivo(ruta)
        evidencia_model.crear(
            camara["IdZona"], ruta, "Foto", hash_archivo, id_usuario=self.usuario["IdUsuario"],
        )
        self.view.registrar_evento(f"[EVIDENCIA] Captura manual en {zona} firmada SHA-256: {hash_archivo[:16]}...")
        return True

    # ---------------- ampliar zona ----------------
    def cerrar_ventanas_ampliadas(self):
        for dialogo in self.dialogos_ampliados.values():
            dialogo.close()

    # ---------------- ronda: una vuelta por las zonas con camara ----------------
    @property
    def ronda_activa(self):
        return self._ronda is not None

    def _ampliar_a_pedido(self, zona):
        """El boton Ampliar del dashboard: lo que el usuario pide manda sobre la ronda, igual que por voz."""
        self.detener_ronda()
        self.ampliar_zona(zona)

    def iniciar_ronda(self, zonas, segundos=SEGUNDOS_POR_RONDA):
        """Amplia la primera zona al instante y pasa a la siguiente cada `segundos`. False si ya hay una ronda, si no hay
        zonas o si ninguna tiene camara (nunca deja un temporizador vivo sin ronda)."""
        zonas = [z for z in zonas if z in self.hilos_camara]       # solo las que tienen camara AHORA
        if self._ronda is not None or not zonas:
            return False
        self._ronda = Ronda(zonas, segundos)
        self._timer_ronda.setInterval(int(segundos * 1000))
        self.view.registrar_evento(f"[RONDA] Iniciada: {', '.join(zonas)} ({segundos} s por zona).")
        self._tick_ronda()
        if self._ronda is None:
            return False
        self._timer_ronda.start()
        return True

    def _tick_ronda(self):
        ronda = self._ronda
        if ronda is None:
            self._timer_ronda.stop()
            return
        self.cerrar_ventanas_ampliadas()
        zona = ronda.siguiente()
        while zona is not None and zona not in self.hilos_camara:    # una camara que se quito a mitad de ronda se salta
            zona = ronda.siguiente()
        if zona is None:
            self._ronda = None
            self._timer_ronda.stop()
            self.view.registrar_evento("[RONDA] terminada")
            return
        self.ampliar_zona(zona)

    def detener_ronda(self):
        """True si habia una ronda (la para y cierra las ventanas que abrio)."""
        if self._ronda is None:
            return False
        self._ronda = None
        self._timer_ronda.stop()
        self.cerrar_ventanas_ampliadas()
        self.view.registrar_evento("[RONDA] Detenida.")
        return True

    def ampliar_zona(self, zona):
        if zona in self._zonas_ocultas:
            self.view.registrar_evento(f"{zona} esta oculta: muestrela primero desde \"Ocultas\" de su grupo.")
            return
        dialogo = self.dialogos_ampliados.get(zona)
        if dialogo is None:
            dialogo = ZonaAmpliadaDialog(zona, self.view)
            dialogo.linea_definida.connect(lambda p1, p2, z=zona: self._poner_linea(z, p1, p2))
            dialogo.linea_quitada.connect(lambda z=zona: self._poner_linea(z, None, None))
            dialogo.ia_alternada.connect(lambda activa, z=zona: self._alternar_ia(z, activa))
            dialogo.zona_agregada.connect(lambda nombre, pts, z=zona: self._agregar_zona(z, nombre, pts))
            dialogo.zonas_borradas.connect(lambda z=zona: self._guardar_zonas(z, []))
            dialogo.calibracion_definida.connect(lambda cam, plano, z=zona: self._guardar_calibracion(z, cam, plano))
            self.dialogos_ampliados[zona] = dialogo
        camara = self.camaras_por_zona.get(zona)
        dialogo.set_tiene_linea(bool(camara and camara.get("IdCamara") is not None and self._leer_linea(camara["IdCamara"])))
        dialogo.ruta_plano = self._ajustes.value("mapa/plano", "") or ""
        self._refrescar_dialogo_ia(zona)
        dialogo.show()
        dialogo.raise_()

    # ---------------- comandos (voz / manual): todo pasa por Jarvis ----------------
    _AUDITADOS = ("ejecutado", "confirmada", "cancelada", "vencida", "prohibida", "error")

    _CAMARA_POR_NUMERO = re.compile(r"(?i)\b(?:c[aá]mara|canal)\s+(?:n[uú]mero\s+|nro\.?\s+)?(\d{1,3})\b")

    def _nombrar_camara_por_numero(self, texto):
        """«camara 3 acerca» -> «Patio acerca»: el numero es el del circulo de cada recuadro y el nombre de la camara es su zona
        para Jarvis. Si no hay tal numero la frase queda como estaba."""
        coincidencia = self._CAMARA_POR_NUMERO.search(texto)
        if not coincidencia:
            return texto
        if es_prohibida(normalizar(texto)):
            return texto             # "elimina la camara 1" se queda como se dijo: Jarvis la rechaza y la audita como prohibida
        try:
            nombre = buscar_camara(texto, self.view.camaras_para_voz())
        except Exception:
            return texto
        if not nombre or nombre.lower() in texto.lower():
            return texto
        antes = texto[:coincidencia.start()]
        if quitar_palabra(antes, cargar_alias(self._ruta_alias)).strip(" ,;:") == "":
            # «camara 3 acerca» o «jarvis camara 3 acerca» (la camara primero, como en el manual anterior): la orden
            # manda y la camara va al final; la palabra de activacion, si la hay, se queda delante
            return antes + self._orden_con_camara_primero(texto[coincidencia.end():].strip(), nombre)
        return texto[:coincidencia.start()] + nombre + texto[coincidencia.end():]

    @staticmethod
    def _orden_con_camara_primero(resto, nombre):
        """Las frases cortas del manual anterior ("camara 3 foto", "camara 3 ronda") como Jarvis las entiende."""
        palabras = normalizar(resto).split()
        if palabras and palabras[0] in ("foto", "captura", "evidencia"):
            return f"toma una foto de {nombre}"
        if palabras[:2] in (["parar", "ronda"], ["para", "ronda"], ["detener", "ronda"]):
            return f"deja de patrullar {nombre}"
        if palabras == ["ronda"]:
            return f"patrulla {nombre}"
        return f"{resto} {nombre}".strip()

    def _procesar_comando_manual(self, texto):
        self._atender(Entrada(self._nombrar_camara_por_numero(texto), "texto"))

    def _atender(self, entrada, origen=None):
        """Procesa y aplica una entrada. Nunca propaga (se llama desde slots de Qt) y devuelve el Resultado."""
        resultado = None
        try:
            resultado = self.jarvis.procesar(entrada)
            self._aplicar(entrada, resultado, origen or entrada.origen)
        except Exception as exc:
            self.view.registrar_evento(f"[ERROR] {exc}")
        return resultado

    def _aplicar_de_un_boton(self, texto, obtener_resultado):
        try:
            self._aplicar(Entrada(texto, "texto"), obtener_resultado(), "boton")
        except Exception as exc:
            self.view.registrar_evento(f"[ERROR] {exc}")

    def _aplicar(self, entrada, resultado, origen):
        if resultado.tipo != "vencida":
            # lo que ya vencio se avisa PRIMERO y con SU origen: si no, el aviso viejo sonaria despues de la propuesta
            # nueva (parecen la misma) y le borraria el origen a la nueva
            self._reportar_vencimiento()
        self._mostrar_resultado(entrada, resultado, origen)
        if resultado.tipo == "pendiente":
            self._origen_pendiente = origen
        self._sincronizar_tarjeta()
        if resultado.tipo == "pendiente" and resultado.pendiente is not None and not resultado.sensible \
                and resultado.pendiente.origen == "sugerencia":
            self._pedir_frase_de_sugerencia(resultado.pendiente)

    def _mostrar_resultado(self, entrada, resultado, origen):
        """Pantalla, voz y auditoria de un Resultado de Jarvis (las ordenes escritas no se dicen en voz alta)."""
        if resultado.tipo == "datos":
            self._iniciar_asistente(lambda: responder_detallado(resultado.consulta), entrada.texto, "ASISTENTE", origen)
            return
        texto = resultado.texto_pantalla
        if resultado.tipo == "ignorado" and not texto:
            return
        etiqueta = {"voz": "VOZ", "boton": "BOTON"}.get(origen, "COMANDO")
        dicho = resultado.texto or entrada.texto          # lo que Jarvis realmente uso (puede ser otra hipotesis)
        self.view.registrar_evento(f'[{etiqueta}] "{dicho}" -> {texto}')
        if origen == "voz" and resultado.texto_hablado:
            # lo sensible se ve completo en pantalla pero la voz solo dice el mensaje neutro (segunda defensa: el
            # nucleo ya lo deja asi en texto_hablado)
            hablado = resultado.texto_hablado
            if resultado.sensible and hablado not in _PREGUNTAS_SENSIBLES_HABLADAS:
                hablado = MENSAJE_SENSIBLE_VOZ
            self._decir(hablado)
        if resultado.tipo in self._AUDITADOS:
            self._auditar(dicho, texto, origen, resultado.confirmada_por)

    def _auditar(self, comando, resultado, origen, confirmada_por):
        """ComandosVoz: Comando y Resultado son NVARCHAR(200). Una BD caida no debe abortar el slot de Qt."""
        try:
            comando_model.registrar(
                self.usuario["IdUsuario"], comando[:200], resultado[:200],
                origen=origen if origen in ("voz", "texto", "boton") else None, confirmada_por=confirmada_por)
        except Exception as exc:
            self.view.registrar_evento(f"[AUDITORIA] no se pudo registrar: {exc}")

    # ---------------- confirmacion pendiente: tarjeta, cuenta regresiva y botones ----------------
    def _aceptar_por_boton(self):
        self._aplicar_de_un_boton("[botón] Aceptar", lambda: self.jarvis.aceptar_por_boton())

    def _cancelar_por_boton(self):
        self._aplicar_de_un_boton("[botón] Cancelar", lambda: self.jarvis.cancelar_por_boton())

    def _tick_confirmacion(self):
        self._sincronizar_tarjeta()

    def _reportar_vencimiento(self):
        """Una confirmacion vencida se avisa UNA vez (pantalla, y voz si se propuso hablando) y no se ejecuta."""
        try:
            resultado = self.jarvis.revisar_vencimiento()
            if resultado is not None:
                origen, self._origen_pendiente = self._origen_pendiente or "texto", None
                self._aplicar(Entrada("[confirmación]", "texto"), resultado, origen)
        except Exception as exc:
            self.view.registrar_evento(f"[CONFIRMACION] error al revisar el vencimiento: {exc}")

    def _sincronizar_tarjeta(self):
        """Deja la tarjeta y el temporizador como la pendiente de Jarvis: mostrada con los segundos que quedan, o
        oculta. Nunca propaga: se llama desde un temporizador y desde slots de Qt."""
        try:
            self._reportar_vencimiento()
            pendiente = self.jarvis.pendiente()
            if pendiente is None:
                if self.tarjeta is not None:
                    self.tarjeta.ocultar()
                self._descripcion_en_tarjeta = None
                self._timer_confirmacion.stop()
                return
            restante = max(0, math.ceil((pendiente.vence - self._ahora()).total_seconds()))
            if self.tarjeta is not None:
                if self._descripcion_en_tarjeta != pendiente.descripcion:
                    self.tarjeta.mostrar(pendiente.descripcion, restante)
                    self._descripcion_en_tarjeta = pendiente.descripcion
                else:
                    self.tarjeta.actualizar_segundos(restante)
            if not self._timer_confirmacion.isActive():
                self._timer_confirmacion.start()
        except Exception as exc:
            self.view.registrar_evento(f"[CONFIRMACION] error al actualizar la tarjeta: {exc}")

    # ---------------- asistente conversacional ----------------
    def _iniciar_asistente(self, tarea, comando, etiqueta, origen=None):
        if self.hilo_asistente is not None:
            self.view.registrar_evento("[ASISTENTE] Asistente ocupado, espera la respuesta anterior.")
            return
        hilo = AsistenteThread(tarea)
        hilo.respuesta_lista.connect(
            lambda respuesta, sensible, h=hilo: self._on_respuesta_asistente(
                comando, etiqueta, respuesta, sensible, origen, getattr(h, "resultado", None)))
        hilo.no_disponible.connect(lambda mensaje: self._on_asistente_no_disponible(comando, mensaje, origen))
        hilo.finished.connect(lambda h=hilo: self._asistente_terminado(h))
        self.hilo_asistente = hilo
        hilo.start()

    def _asistente_terminado(self, hilo):
        if self.hilo_asistente is hilo:
            self.hilo_asistente = None
        hilo.deleteLater()

    def _on_respuesta_asistente(self, comando, etiqueta, respuesta, sensible=True, origen=None, detalle=None):
        # lo que se listo en pantalla es de lo que se habla despues ('atiende esa'); un detalle ausente no rompe nada
        if detalle is not None and getattr(detalle, "herramienta", None) == "listar_incidencias":
            self.jarvis.recordar_incidencias(getattr(detalle, "filas", ()))
        # ComandosVoz.Resultado es NVARCHAR(200): _auditar lo trunca solo al guardar
        self._auditar(comando, respuesta, origen, "directa")
        self.view.registrar_evento(f"[{etiqueta}] \"{comando}\" -> {respuesta}")
        # lo sensible (panico, amenazas) se ve completo en pantalla pero no se dice en voz alta
        if sensible:
            self._decir(MENSAJE_RESUMEN_SENSIBLE_VOZ if etiqueta == "RESUMEN" else MENSAJE_SENSIBLE_VOZ)
        else:
            self._decir(respuesta)

    def _on_asistente_no_disponible(self, comando, mensaje, origen=None):
        self._auditar(comando, mensaje, origen, None)
        self.view.registrar_evento(f"[ASISTENTE] {mensaje}")

    def _decir(self, texto):
        self.voz.decir(texto)

    def establecer_silencio(self, silenciado):
        """'silencio' / 'habla otra vez' por voz o texto: calla (o devuelve) la voz y deja la casilla igual. Nunca propaga."""
        silenciado = bool(silenciado)
        self.voz.silenciar(silenciado)
        try:
            self.view.set_silencio(silenciado)
        except Exception as exc:
            self.view.registrar_evento(f"[ERROR] no se pudo marcar la casilla de silencio: {exc}")

    # ---------------- frase del LLM para una sugerencia (D4) ----------------
    def _pedir_frase_de_sugerencia(self, pendiente):
        """Asincrona y SOLO bitacora: nunca cambia la tarjeta (lo que se confirma es lo que describe el codigo), no se
        dice en voz y no corre si el asistente esta ocupado. Si Ollama no responde, no pasa nada."""
        try:
            sugerencia = self.jarvis.sugerencia_de(pendiente)
            if sugerencia is None or sugerencia.sensible or self.hilo_asistente is not None \
                    or self.hilo_sugerencia is not None:
                return
            hilo = AsistenteThread(lambda: RespuestaAsistente(redactar_sugerencia(sugerencia) or "", False))
            hilo.respuesta_lista.connect(lambda texto, sensible, p=pendiente: self._on_frase_de_sugerencia(p, texto))
            hilo.finished.connect(lambda h=hilo: self._sugerencia_terminada(h))
            self.hilo_sugerencia = hilo
            hilo.start()
        except Exception as exc:
            self.view.registrar_evento(f"[SUGERENCIA] no se pudo pedir la frase: {exc}")

    def _on_frase_de_sugerencia(self, pendiente, texto):
        if not (texto or "").strip() or self.jarvis.pendiente() is not pendiente:
            return                                   # vacia, vencida, resuelta o reemplazada: ya no aplica
        self.view.registrar_evento(f"[SUGERENCIA] {texto.strip()}")

    def _sugerencia_terminada(self, hilo):
        if self.hilo_sugerencia is hilo:
            self.hilo_sugerencia = None
        hilo.deleteLater()

    def _cortar_asistente(self):
        """Un QThread vivo al cerrar la app aborta el proceso; y una respuesta
        tardia no debe escribir en una vista ya cerrada."""
        hilos = [h for h in (self.hilo_asistente, self.hilo_sugerencia) if h is not None]
        self.hilo_asistente = self.hilo_sugerencia = None
        for hilo in hilos:
            for senal in (hilo.respuesta_lista, hilo.no_disponible):
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", RuntimeWarning)   # PySide avisa ademas de lanzar
                        senal.disconnect()
                except TypeError:                # una senal sin conexiones (el hilo de la sugerencia no usa no_disponible)
                    pass
            if not hilo.wait(1500):
                hilo.terminate()
                hilo.wait(1000)

    def _on_resumen_solicitado(self):
        abierto = turno_model.turno_abierto(self.usuario["IdUsuario"])
        desde = abierto["FechaInicio"] if abierto else datetime.now() - timedelta(hours=RESUMEN_HORAS_SIN_TURNO)
        self.generar_resumen(desde, origen="boton")

    def generar_resumen(self, desde, hasta=None, origen=None):
        self._iniciar_asistente(
            lambda: generar_resumen_turno_detallado(desde, hasta), "[resumen de turno]", "RESUMEN", origen)

    def _actualizar_orbe(self):
        estado = estado_orbe(
            microfono_activo=self.hilo_voz is not None, grabando=self.hilo_grabacion is not None,
            reconociendo=self._reconociendo, escuchando=self._escuchando_hilo,
            pensando=self.hilo_asistente is not None, hablando=bool(self.voz.hablando))
        if estado != self._estado_orbe:
            self._estado_orbe = estado
            self.view.set_estado_jarvis(estado)

    def _alternar_voz(self, activar, indice_microfono=None):
        if activar:
            if self.hilo_voz and self.hilo_voz.isRunning():
                return
            # abrir el microfono puede tardar varios segundos en algunos
            # equipos (negociacion del driver de audio) - sin este aviso
            # inmediato, la casilla se ve "pegada" mientras tanto
            self.view.lbl_estado_voz.setText("Conectando microfono (puede tardar hasta 15-20s)...")
            # el hilo ignora el microfono mientras Jarvis habla (y 0,7 s despues) y toda grabacion que se solape con
            # su voz: asi no se oye a si mismo
            self.hilo_voz = AsistenteVozThread(
                device_index=indice_microfono, esta_hablando=lambda: self.voz.hablando, hablo_desde=self.voz.hablo_desde)
            self.hilo_voz.hipotesis_reconocidas.connect(self._on_hipotesis_voz)
            self.hilo_voz.error_reconocimiento.connect(
                lambda msg: self.view.lbl_estado_voz.setText(f"Asistente: {msg}")
            )
            self.hilo_voz.escuchando.connect(
                lambda s: self.view.lbl_estado_voz.setText("Asistente escuchando..." if s else "Asistente activo")
            )
            self.hilo_voz.escuchando.connect(lambda s: setattr(self, "_escuchando_hilo", bool(s)))
            self.hilo_voz.nivel.connect(self.view.set_nivel_jarvis)
            self.hilo_voz.no_entendido.connect(self._on_no_entendido)
            self.hilo_voz.descartado_por_voz_propia.connect(
                lambda: self.view.lbl_estado_voz.setText(
                    "Asistente activo (descarté el audio: Jarvis estaba hablando; repite la orden)"))
            self.hilo_voz.start()
        else:
            self._cancelar_calibracion("micrófono apagado")
            self._escuchando_hilo = False
            self._desconectar_hilo_voz()
            if self.hilo_voz:
                # no se bloquea la UI esperando: puede tardar unos segundos en
                # terminar el listen() en curso; se limpia sola al finalizar
                self.hilo_voz.detener()
                self.hilo_voz.finished.connect(self.hilo_voz.deleteLater)
                self.hilo_voz = None
            self.view.lbl_estado_voz.setText("Asistente apagado")

    def _desconectar_hilo_voz(self):
        """Una frase que el hilo termine de transcribir DESPUES de apagar el microfono (o cerrar la sesion) no debe
        ejecutarse ni escribir en una vista que ya no escucha."""
        hilo = self.hilo_voz
        if hilo is None:
            return
        for senal in (hilo.hipotesis_reconocidas, hilo.error_reconocimiento, hilo.escuchando, hilo.no_entendido,
                      hilo.descartado_por_voz_propia):
            try:
                senal.disconnect()
            except TypeError:
                pass

    def _on_no_entendido(self):
        self.view.lbl_estado_voz.setText("Asistente activo (no se entendio el ultimo audio)")
        if self._sesion_calibracion is not None:
            self._alimentar_calibracion([])                  # un intento que el reconocedor no entendio

    # ---------------- calibracion de la palabra de activacion ----------------
    def _aviso_calibracion(self, texto):
        self.view.lbl_calibracion.setText(texto)
        self.view.registrar_evento(f"[CALIBRACION] {texto}")

    def _calibrar(self):
        """Un boton: arranca la calibracion (5 intentos) o, si ya hay una en curso, la cancela."""
        if self._sesion_calibracion is not None:
            self._cancelar_calibracion("cancelada por ti")
            return
        if self.hilo_voz is None or not self.hilo_voz.isRunning():
            self._aviso_calibracion("Activa primero el micrófono para calibrar.")
            return
        self._sesion_calibracion = SesionDeCalibracion()
        self._timer_calibracion.start()
        self._progreso_calibracion()

    def _progreso_calibracion(self):
        quedan = self._sesion_calibracion.restantes
        self.view.lbl_calibracion.setText(
            f"Di «jarvis» una vez por intento (quedan {quedan}). Pulsa de nuevo el botón para cancelar.")

    def _alimentar_calibracion(self, hipotesis):
        if self._sesion_calibracion.agregar(hipotesis):
            self._terminar_calibracion()
        else:
            self._progreso_calibracion()

    def _terminar_calibracion(self):
        resultado = self._sesion_calibracion.resultado()
        self._sesion_calibracion = None
        self._timer_calibracion.stop()
        mensaje = resultado.resumen()
        if resultado.alias:
            try:
                guardar_alias(resultado.alias, self._ruta_alias)
                self.jarvis.actualizar_alias(cargar_alias(self._ruta_alias))
            except OSError as exc:
                mensaje = f"No pude guardar la calibración: {exc}"
        self._aviso_calibracion(mensaje)

    def _cancelar_calibracion(self, motivo):
        if self._sesion_calibracion is None:
            return
        self._sesion_calibracion = None
        self._timer_calibracion.stop()
        self._aviso_calibracion(f"Calibración cancelada ({motivo}); no se cambió nada.")

    def _on_hipotesis_voz(self, hipotesis):
        self.view.lbl_escucho.setText(f"Escuché: «{hipotesis[0]}»")
        if self._sesion_calibracion is not None:
            self._alimentar_calibracion(list(hipotesis))     # calibrando: ninguna frase se ejecuta
            return
        hipotesis = [self._nombrar_camara_por_numero(h) for h in hipotesis]
        resultado = self._atender(Entrada(hipotesis[0], "voz", tuple(hipotesis)))
        if resultado is not None and resultado.texto and resultado.texto != hipotesis[0]:
            # Jarvis uso otra hipotesis (la primera que traia la palabra de activacion): se dice cual
            self.view.lbl_escucho.setText(f"Escuché: «{hipotesis[0]}» (usé: «{resultado.texto}»)")

    # ---------------- IA de personas (ropa, zonas, plano) ----------------
    # todo por camara en ESTA PC (QSettings): ia/<id> = "1", zonas_ia/<id> y
    # calibracion/<id> en JSON. Los avistamientos van a evidencias/avistamientos
    SEG_ENTRE_AVISTAMIENTOS = 4.0

    def _leer_json(self, clave, defecto):
        try:
            return json.loads(self._ajustes.value(clave, "") or "null") or defecto
        except ValueError:
            return defecto

    def _encender_ia(self, hilo, id_camara):
        try:
            analizador = AnalizadorIA(al_resultado=hilo.personas_detectadas.emit)
        except Exception as e:   # sin modelo / OpenCV sin DNN: la camara sigue normal
            self.view.registrar_evento(f"[IA] No se pudo iniciar la IA de personas: {e}")
            return False
        analizador.zonas = [(n, [tuple(p) for p in pts]) for n, pts in self._leer_json(f"zonas_ia/{id_camara}", [])]
        calib = self._leer_json(f"calibracion/{id_camara}", None)
        if calib:
            analizador.homografia = calcular_homografia(calib["camara"], calib["plano"])
        hilo.ia = analizador
        return True

    def _alternar_ia(self, zona, activa):
        camara = self.camaras_por_zona.get(zona)
        hilo = self.hilos_camara.get(zona)
        if not camara:
            return
        self._ajustes.setValue(f"ia/{camara['IdCamara']}", "1" if activa else "0")
        if hilo and activa and hilo.ia is None:
            if self._encender_ia(hilo, camara["IdCamara"]):
                self.view.registrar_evento(f"[IA] Deteccion de personas activa en {camara['Nombre']}.")
        elif hilo and not activa and hilo.ia is not None:
            ia, hilo.ia = hilo.ia, None
            ia.detener()
            self.view.registrar_evento(f"[IA] Deteccion de personas apagada en {camara['Nombre']}.")
        self._refrescar_dialogo_ia(zona)

    def _agregar_zona(self, zona, nombre, puntos):
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return
        zonas = self._leer_json(f"zonas_ia/{camara['IdCamara']}", [])
        zonas = [z for z in zonas if z[0].lower() != nombre.lower()] + [[nombre, [list(p) for p in puntos]]]
        self._guardar_zonas(zona, zonas)

    def _guardar_zonas(self, zona, zonas):
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return
        self._ajustes.setValue(f"zonas_ia/{camara['IdCamara']}", json.dumps(zonas))
        hilo = self.hilos_camara.get(zona)
        if hilo and hilo.ia:
            hilo.ia.zonas = [(n, [tuple(p) for p in pts]) for n, pts in zonas]
        self.view.registrar_evento(f"[IA] {camara['Nombre']}: {len(zonas)} zona(s) con nombre.")
        self._refrescar_dialogo_ia(zona)

    def _guardar_calibracion(self, zona, puntos_camara, puntos_plano):
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return
        self._ajustes.setValue(f"calibracion/{camara['IdCamara']}",
                               json.dumps({"camara": puntos_camara, "plano": puntos_plano}))
        hilo = self.hilos_camara.get(zona)
        if hilo and hilo.ia:
            hilo.ia.homografia = calcular_homografia(puntos_camara, puntos_plano)
        self.view.registrar_evento(f"[IA] {camara['Nombre']} calibrada con el plano del lugar.")
        self._refrescar_dialogo_ia(zona)

    def _refrescar_dialogo_ia(self, zona):
        dialogo = self.dialogos_ampliados.get(zona)
        camara = self.camaras_por_zona.get(zona)
        if not dialogo or not camara or camara.get("IdCamara") is None:
            return
        id_cam = camara["IdCamara"]
        dialogo.set_estado_ia(
            self._ajustes.value(f"ia/{id_cam}", "") == "1",
            len(self._leer_json(f"zonas_ia/{id_cam}", [])),
            bool(self._leer_json(f"calibracion/{id_cam}", None)),
        )

    def _on_personas(self, zona, personas):
        if zona in self._zonas_ocultas:
            return
        for oyente in self.oyentes_personas:
            oyente(zona, personas)
        if not personas:
            return
        ahora = time.time()
        ultimos = self.__dict__.setdefault("_ultimo_avistamiento", {})
        if ahora - ultimos.get(zona, 0.0) < self.SEG_ENTRE_AVISTAMIENTOS:
            return   # la misma gente cuadro a cuadro: un registro cada tantos segundos
        ultimos[zona] = ahora
        nombre = self.camaras_por_zona.get(zona, {}).get("Nombre", zona)
        # escribir JPGs al disco fuera del hilo de la UI
        threading.Thread(target=avistamientos.registrar, args=(nombre, personas, ahora), daemon=True).start()
        self._alerta_silenciosa_personas(zona, nombre, personas, ahora)

    SEG_ENTRE_ALERTAS_IA = 60.0

    def _alerta_silenciosa_personas(self, zona, nombre, personas, ahora):
        """Persona detectada: queda en la bitacora y como evidencia en la BD, y
        llega al celular sin sonar (sin sirena ni voz). Una por minuto por camara."""
        ultimas = self.__dict__.setdefault("_ultima_alerta_ia", {})
        if ahora - ultimas.get(zona, 0.0) < self.SEG_ENTRE_ALERTAS_IA:
            return
        hilo = self.hilos_camara.get(zona)
        camara = self.camaras_por_zona.get(zona)
        frame = hilo.capturar_snapshot() if hilo else None
        if frame is None or not camara:
            return
        ultimas[zona] = ahora
        cantidad = len(personas)
        self.view.registrar_evento(
            f"[IA] {cantidad} persona(s) detectada(s) en {nombre} - alerta silenciosa enviada."
        )
        zonas_ia = hilo.ia.zonas if hilo.ia else None
        id_usuario = self.usuario["IdUsuario"]

        def tarea():
            marca = time.strftime("%Y%m%d_%H%M%S", time.localtime(ahora))
            ruta = os.path.join(EVIDENCIAS_DIR, f"ia_personas_{nombre}_{marca}.jpg".replace(" ", "_"))
            cv2.imwrite(ruta, dibujar_personas(frame, personas, zonas_ia))
            hash_foto = firmar_archivo(ruta)
            try:
                evidencia_model.crear(camara["IdZona"], ruta, "Foto", hash_foto, id_usuario=id_usuario)
            except Exception as e:
                self._puente_alertas.resultado.emit(False, f"No se guardo la evidencia de IA en la BD: {e}")
            ok, msg = alertas_service.enviar_alerta(
                ruta,
                f"👤 Persona detectada (IA)\n"
                f"Camara: {nombre}\n"
                f"Personas: {cantidad}\n"
                f"Hora: {time.strftime('%d/%m/%Y %H:%M:%S', time.localtime(ahora))}\n"
                f"Firma SHA-256: {hash_foto}",
                silenciosa=True,
            )
            self._puente_alertas.resultado.emit(ok, msg)

        threading.Thread(target=tarea, daemon=True).start()

    # ---------------- linea virtual (contador de cruces) ----------------
    PAUSA_AVISO_VOZ_SEG = 4.0
    _voz_ocupada = threading.Lock()

    def _leer_linea(self, id_camara):
        """(p1, p2) en 0..1 guardada en ESTA PC (QSettings, como las ocultas), o None."""
        valor = self._ajustes.value(f"linea_virtual/{id_camara}", "")
        try:
            x1, y1, x2, y2 = (float(v) for v in str(valor).split(","))
            return (x1, y1), (x2, y2)
        except ValueError:
            return None

    def _poner_linea(self, zona, p1, p2):
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return
        clave = f"linea_virtual/{camara['IdCamara']}"
        hilo = self.hilos_camara.get(zona)
        if p1 is None:
            self._ajustes.remove(clave)
            if hilo:
                hilo.detector_linea = None
            self.view.registrar_evento(f"[LINEA] Linea virtual quitada en {zona}.")
        else:
            self._ajustes.setValue(clave, f"{p1[0]:.4f},{p1[1]:.4f},{p2[0]:.4f},{p2[1]:.4f}")
            if hilo:
                hilo.detector_linea = DetectorLinea(p1, p2)
            self.view.registrar_evento(
                f"[LINEA] Linea virtual activa en {zona}: se cuentan las personas que la cruzan."
            )
        dialogo = self.dialogos_ampliados.get(zona)
        if dialogo:
            dialogo.set_tiene_linea(p1 is not None)

    def _on_movimiento(self, zona, nivel):
        if zona in self._zonas_ocultas:
            return
        for oyente in self.oyentes_movimiento:
            oyente(zona, nivel)

    def _on_cruce_linea(self, zona, sentido, entradas, salidas):
        if zona in self._zonas_ocultas:
            return
        camara = self.camaras_por_zona.get(zona, {})
        nombre = camara.get("Nombre", zona)
        verbo = "entrando" if sentido > 0 else "saliendo"
        self.view.registrar_evento(
            f"[LINEA] Persona {verbo} en {nombre} (entran {entradas} / salen {salidas})."
        )
        zf = self.view.zona_widget(zona)
        if zf:
            zf.estado_label.setText(f"Linea virtual: entran {entradas} | salen {salidas}")
        ahora = time.time()
        if ahora - getattr(self, "_ultimo_aviso_voz", 0.0) < self.PAUSA_AVISO_VOZ_SEG:
            return  # varias personas seguidas: un aviso cada tantos segundos, no uno encima de otro
        self._ultimo_aviso_voz = ahora

        def avisar():
            # pyttsx3 no tolera dos voces a la vez: si ya esta hablando, se salta
            if self._voz_ocupada.acquire(blocking=False):
                try:
                    self._decir(f"Atencion. Persona {verbo} en {nombre}.")        # la misma voz (cola) que Jarvis
                finally:
                    self._voz_ocupada.release()

        threading.Thread(target=avisar, daemon=True).start()

    # ---------------- voz: mantener apretado para hablar ----------------
    def _empezar_a_hablar(self):
        if self.hilo_grabacion:
            return
        hilo = GrabacionVozThread(device_index=self.view.microfono_seleccionado())
        hilo.texto_reconocido.connect(self._on_texto_voz)
        hilo.texto_parcial.connect(lambda t: self.view.lbl_voz_parcial.setText(f"Detectando: \"{t}\""))
        hilo.error_reconocimiento.connect(self.view.lbl_estado_voz.setText)
        hilo.nivel.connect(self.view.set_nivel_jarvis)
        self.view.lbl_voz_parcial.setText("")
        # se guarda hasta que termine (reconocer tarda ~1 s tras soltar):
        # soltar la ultima referencia a un QThread vivo cierra la app
        self._hilos_voz_terminando.append(hilo)
        hilo.finished.connect(lambda h=hilo: self._hilos_voz_terminando.remove(h))
        hilo.finished.connect(lambda: setattr(self, "_reconociendo", False))
        hilo.finished.connect(hilo.deleteLater)
        self.hilo_grabacion = hilo
        hilo.start()
        self.view.lbl_estado_voz.setText("Escuchando... suelte al terminar")

    def _terminar_de_hablar(self):
        hilo, self.hilo_grabacion = self.hilo_grabacion, None
        if not hilo:
            return
        hilo.soltar()
        if hilo.isRunning():
            self._reconociendo = True
            self.view.lbl_estado_voz.setText("Reconociendo...")

    def _on_texto_voz(self, texto):
        """Lo dicho con el boton apretado: apretarlo ya es la intencion, asi que NO hace falta la palabra «jarvis»
        (el nucleo lo trata como una orden escrita) pero se contesta y se audita como voz."""
        self._reconociendo = False
        self.view.lbl_escucho.setText(f"Escuché: «{texto}»")
        self.view.lbl_voz_parcial.setText("")
        self.view.lbl_estado_voz.setText("Mantenga apretado para hablar")
        self._atender(Entrada(self._nombrar_camara_por_numero(texto), "texto"), origen="voz")

    def _ejecutar_comando(self, accion, zona, numero_preset=None):
        zona_nombre = zona if zona in self.camaras_por_zona else None
        if accion == "ampliar" and zona_nombre in self.hilos_camara:
            self.ampliar_zona(zona_nombre)
            return f"Ampliando {zona_nombre}"
        if accion == "capturar":
            if zona_nombre in self.hilos_camara:
                self.capturar_evidencia(zona_nombre)
                return f"Evidencia capturada en {zona_nombre}"
            return "Indique la camara, por ejemplo: camara 1 capturar"
        if accion in ("zoom_in", "zoom_out", "zoom_reset"):
            if zona_nombre not in self.hilos_camara:
                return "Indique la camara, por ejemplo: camara 1 zoom"
            return self._ajustar_zoom(zona_nombre, accion)
        if accion.startswith("mover_"):
            direccion = accion.split("_", 1)[1]
            return self._mover_camara(zona_nombre, direccion)
        if accion in imou_cloud.ACCIONES:
            return self._accion_nube_imou(zona_nombre, accion)
        if accion in ("preset_guardar", "preset_ir"):
            if numero_preset is None:
                return "Indique el numero de preset (ej. \"patio preset 1\")"
            return self._usar_preset_camara(zona_nombre, numero_preset, accion.split("_", 1)[1])
        if accion == "vista_general":
            return "Mostrando vista general de las camaras"
        if accion == "ampliar":
            return "Indique la camara, por ejemplo: camara 1 ampliar"
        return "Comando no reconocido"

    @staticmethod
    def _tiene_ptz(camara):
        """True si gira, False si se sabe que no, None si no se sabe (entonces se intenta como siempre).

        Gira si se declaro con motor al agregarla (TienePTZ) o si lo dicen sus capacidades leidas con credenciales o su
        categoria de domo PTZ. No gira si esas capacidades dicen que no, si es fija / canal de DVR, o si al agregarla se
        declaro sin motor (TienePTZ = 0) y nada mas dice lo contrario."""
        from app.services import registro_camaras_service
        if camara.get("TienePTZ"):
            return True
        capacidades = registro_camaras_service.capacidades_de(camara)
        if capacidades is not None:
            return bool(capacidades.ptz)
        categoria = camara.get("Categoria")
        if categoria == "ptz":
            return True
        if categoria in ("fija", "canal_dvr") or "TienePTZ" in camara:
            return False
        return None

    def _mover_camara(self, zona, direccion):
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return "Indique una zona valida para mover la camara"
        if camara["TipoConexion"] != "RTSP":
            return f"La camara de {zona} no soporta movimiento PTZ (es USB)"
        if self._tiene_ptz(camara) is False:
            # capacidad declarada POR CAMARA al agregarla (pestana Camaras o
            # NVR/DVR), no asumida por marca: evita intentar ONVIF (y
            # esperar su timeout) en una camara que de entrada no tiene
            # motor, y da un mensaje claro en vez de un error tecnico
            return f"La camara de {zona} no tiene motor PTZ (no se marco al agregarla)"

        hilo = MovimientoPTZThread(camara["UrlConexion"], camara["Marca"], direccion)
        hilo.resultado.connect(lambda ok, mensaje, z=zona: self._on_resultado_ptz(ok, mensaje, z))
        hilo.finished.connect(lambda h=hilo: self._hilos_ptz_activos.remove(h))
        hilo.finished.connect(hilo.deleteLater)
        self._hilos_ptz_activos.append(hilo)  # evita que se recolecte mientras corre
        hilo.start()
        return f"Moviendo camara de {zona} hacia {direccion}..."

    def _usar_preset_camara(self, zona, numero_preset, accion_preset):
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return "Indique una zona valida para usar un preset PTZ"
        if camara["TipoConexion"] != "RTSP":
            return f"La camara de {zona} no soporta presets PTZ (es USB)"
        if self._tiene_ptz(camara) is False:
            return f"La camara de {zona} no tiene motor PTZ (no se marco al agregarla)"

        hilo = PresetPTZThread(camara["UrlConexion"], camara["Marca"], numero_preset, accion_preset)
        hilo.resultado.connect(lambda ok, mensaje, z=zona: self._on_resultado_ptz(ok, mensaje, z))
        hilo.finished.connect(lambda h=hilo: self._hilos_ptz_activos.remove(h))
        hilo.finished.connect(hilo.deleteLater)
        self._hilos_ptz_activos.append(hilo)  # evita que se recolecte mientras corre
        hilo.start()
        verbo = "Guardando posicion como" if accion_preset == "guardar" else "Yendo al"
        return f"{verbo} preset {numero_preset} en {zona}..."

    def _accion_nube_imou(self, zona, accion):
        """Sirena / luz / privacidad / seguimiento: solo por la nube Imou
        (la camara no los expone por ONVIF local, ver imou_cloud.py)."""
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return "Indique la camara, por ejemplo: imou sirena"
        if camara["TipoConexion"] != "RTSP" or camara["Marca"] not in ("Dahua", "Imou"):
            return f"La camara de {zona} no es Imou/Dahua: esa funcion no esta disponible"
        if not imou_cloud.configurada():
            return "Falta configurar la nube Imou (CAM_IMOU_APP_ID y CAM_IMOU_APP_SECRET)"

        host, puerto, usuario, clave = _datos_conexion(camara["UrlConexion"], camara["Marca"])
        hilo = imou_cloud.ImouCloudThread(accion, host, puerto, usuario, clave)
        hilo.resultado.connect(lambda ok, mensaje: self.view.registrar_evento(f"{'[IMOU]' if ok else '[IMOU-ERROR]'} {mensaje}"))
        hilo.finished.connect(lambda h=hilo: self._hilos_ptz_activos.remove(h))
        hilo.finished.connect(hilo.deleteLater)
        self._hilos_ptz_activos.append(hilo)  # evita que se recolecte mientras corre
        hilo.start()
        return f"{imou_cloud.DESCRIPCION[accion]} en {zona} (enviando a la nube Imou)..."

    def _on_resultado_ptz(self, ok, mensaje, zona):
        self.view.registrar_evento(f"{'[PTZ]' if ok else '[PTZ-ERROR]'} {mensaje}")
        if ok:
            # tras un movimiento el video suele verse mas distorsionado hasta
            # el proximo fotograma clave: se pide resincronizar de una vez
            hilo_camara = self.hilos_camara.get(zona)
            if hilo_camara:
                hilo_camara.forzar_reconexion()

    def _ajustar_zoom(self, zona, accion):
        actual = self.factor_zoom.get(zona, 1.0)
        if accion == "zoom_in":
            nuevo = min(3.0, actual + 0.5)
        elif accion == "zoom_out":
            nuevo = max(1.0, actual - 0.5)
        else:
            nuevo = 1.0
        self.factor_zoom[zona] = nuevo
        return f"Zoom en {zona} ajustado a x{nuevo:.1f}"

    # ---------------- panico silencioso ----------------
    def activar_panico(self):
        camara = self._camara_panico()
        if not camara:
            return
        id_incidencia = incidencia_model.crear(
            camara["IdZona"], "Panico",
            "Modo panico silencioso activado (gesto de manos arriba o boton manual)",
            id_turno=self.obtener_turno_actual(),
            severidad="Critica",
        )

        hilo = self.hilos_camara.get(camara["Clave"])
        if hilo:
            frame = hilo.capturar_snapshot()
            if frame is not None:
                marca_tiempo = time.strftime("%Y%m%d_%H%M%S")
                ruta = os.path.join(EVIDENCIAS_DIR, f"panico_{marca_tiempo}.jpg")
                cv2.imwrite(ruta, frame)
                hash_archivo = firmar_archivo(ruta)
                evidencia_model.crear(
                    camara["IdZona"], ruta, "Foto", hash_archivo,
                    id_usuario=self.usuario["IdUsuario"], id_incidencia=id_incidencia,
                )
                # la alerta al celular es precisamente el "aviso externo silencioso"
                # de la propuesta: no suena nada en el local, pero llega al celular
                alertas_service.enviar_alerta_async(
                    ruta,
                    f"🆘 MODO PANICO SILENCIOSO\nCamara: {camara['Nombre']}\n"
                    f"Hora: {time.strftime('%d/%m/%Y %H:%M:%S')}\nFirma SHA-256: {hash_archivo}",
                    al_terminar=self._puente_alertas.resultado.emit,
                )

        # sin alarma sonora: es un modo silencioso para no poner en riesgo al trabajador
        self.view.registrar_evento(
            "[PANICO SILENCIOSO] Alerta critica registrada. Evidencias protegidas: "
            "el borrado queda bloqueado por cadena de custodia."
        )

    # ---------------- fatiga (dead man's switch) ----------------
    def _pedir_confirmacion_fatiga(self):
        self.view.lbl_fatiga.setText("Confirme que sigue atento (tiene tiempo limitado)...")
        self.view.btn_confirmar.setEnabled(True)
        self.view.set_boton_confirmar_urgente(True)

    def _confirmar_fatiga(self):
        self.fatiga.confirmar()

    def _fatiga_confirmada_ok(self):
        self.view.lbl_fatiga.setText("Confirmado. Sin solicitudes pendientes.")
        self.view.btn_confirmar.setEnabled(False)
        self.view.set_boton_confirmar_urgente(False)
        fatiga_model.registrar(self.usuario["IdUsuario"], True, self.obtener_turno_actual())

    def _fatiga_detectada(self):
        self.view.lbl_fatiga.setText("FALTA DETECTADA: no se confirmo atencion a tiempo.")
        self.view.btn_confirmar.setEnabled(False)
        self.view.set_boton_confirmar_urgente(False)
        QApplication.beep()
        fatiga_model.registrar(self.usuario["IdUsuario"], False, self.obtener_turno_actual())
        camara = self._camara_panico()
        if camara:
            incidencia_model.crear(
                camara["IdZona"], "Fatiga", "Vigilante no confirmo atencion a tiempo",
                id_turno=self.obtener_turno_actual(), severidad="Alta",
            )
        self.view.registrar_evento("[FATIGA] El vigilante no confirmo a tiempo. Incidencia registrada.")

    # ---------------- apagado ----------------
    def detener(self):
        self._cortar_asistente()
        self._cortar_busqueda_ip()
        self._arranque_amenaza_pendiente = False     # un arranque diferido no debe correr despues de cerrar la sesion
        self._desconectar_hilo_voz()
        self._timer_confirmacion.stop()
        self._ronda = None
        self._timer_ronda.stop()
        self._sesion_calibracion = None
        self._timer_calibracion.stop()
        self._timer_orbe.stop()
        self.voz.detener()
        # se pide el paro de todos los hilos primero (en paralelo) y luego
        # se espera cada uno: mucho mas rapido que detener+esperar de a uno
        alarma_service.detener_sirena()
        for hilo in self.hilos_camara.values():
            hilo.detener()
        for hilo in self._hilos_voz_terminando:
            try:
                hilo.texto_reconocido.disconnect()        # lo que se reconozca tras cerrar sesion no se ejecuta
            except (TypeError, RuntimeError):
                pass
            hilo.soltar()
        if self.hilo_voz:
            self.hilo_voz.detener()
        if self.detector_panico:
            self.detector_panico.detener()
        if self.detector_amenaza:
            self.detector_amenaza.detener()
        self.fatiga.detener()

        # una camara puede estar dentro de una apertura RTSP (hasta ~4s con
        # timeout real): se espera hasta un limite total para cerrar limpio
        # en vez de destruir un QThread vivo (eso cierra la app con error)
        limite = time.time() + 6.0
        hilos = list(self.hilos_camara.values()) + list(self.__dict__.get("_hilos_retirados", []))
        for hilo in hilos:
            hilo.detener()
            hilo.wait(max(100, int((limite - time.time()) * 1000)))
        for hilo in list(self._hilos_voz_terminando):
            hilo.wait(1500)
        for hilo in list(self._hilos_ptz_activos):          # PTZ e Imou en vuelo: no se destruye un QThread vivo
            hilo.wait(3000)
        if self.detector_panico:
            self.detector_panico.wait(1500)
        if self.detector_amenaza:
            self.detector_amenaza.wait(1500)
