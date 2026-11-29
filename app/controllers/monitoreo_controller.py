import math
import os
import time
from datetime import datetime, timedelta

from PyQt6.QtCore import QTimer, QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

from app.config import EVIDENCIAS_DIR, VENCIMIENTO_RECUADRO_SEG, RESUMEN_HORAS_SIN_TURNO, RUTA_CONFIG_JARVIS
from app.models import zona_model, incidencia_model, evidencia_model, fatiga_model, comando_model, turno_model
from app.services.camera_service import CamaraThread
from app.services.hash_service import firmar_archivo
from app.services.fatiga_service import AuditorFatiga
from app.services.voice_service import AsistenteVozThread, registrar_zona
from app.services.voz_salida import GestorDeVoz
from app.services.panic_service import DetectorPanicoThread
from app.services.amenaza_service import DetectorAmenazaThread
from app.services.asistente_service import (
    AsistenteThread, RespuestaAsistente, redactar_sugerencia, responder_detallado, generar_resumen_turno_detallado,
    iniciar_calentamiento,
)
from app.services.asistente_sensibilidad import MENSAJE_RESUMEN_SENSIBLE_VOZ, MENSAJE_SENSIBLE_VOZ
from app.services.ptz_service import MovimientoPTZThread
from app.services import telegram_service
from app.views.UI.zona_ampliada_dialog import ZonaAmpliadaDialog
from app.controllers.entorno_monitoreo import EntornoMonitoreo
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
    resultado = pyqtSignal(bool, str)


class _PuenteReporte(QObject):
    """El reporte se arma en un hilo Python aparte; esta senal devuelve el resultado al hilo de la UI (bitacora)."""
    resultado = pyqtSignal(str)


class MonitoreoController:
    def __init__(self, dashboard_view, usuario, camaras, obtener_turno_actual, *, gestor_voz=None, tarjeta=None,
                 ahora=datetime.now, ir_a_dashboard=None, ruta_alias=RUTA_CONFIG_JARVIS, navegador=None,
                 turnos=None):
        self.view = dashboard_view
        self.usuario = usuario
        self.obtener_turno_actual = obtener_turno_actual

        self.zonas_por_nombre = {z["Nombre"]: z for z in zona_model.listar()}
        self.camaras_por_zona = {c["Zona"]: c for c in camaras}
        self.hilos_camara = {}
        self._ultimas_detecciones = {}
        self._conexiones_amenaza = {}
        self.dialogos_ampliados = {}
        self.factor_zoom = {}
        self.hilo_ptz = None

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
        self.estado_por_zona = {}            # 'conectada' | 'sin_senal' | 'sabotaje', segun lo ultimo que informo cada camara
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

        self.view.capturar_evidencia.connect(self.capturar_evidencia)
        self.view.ampliar_zona.connect(self._ampliar_a_pedido)
        self.view.reconectar_zona.connect(self.reconectar_camara)
        self.view.comando_manual_enviado.connect(self._procesar_comando_manual)
        self.view.asistente_voz_alternado.connect(self._alternar_voz)
        self.view.deteccion_gesto_alternada.connect(self._alternar_deteccion_gesto)
        self.view.panico_manual.connect(self.activar_panico)
        self.view.fatiga_confirmada.connect(self._confirmar_fatiga)
        self.view.deteccion_amenaza_alternada.connect(self._alternar_deteccion_amenaza)
        self.view.resumen_solicitado.connect(self._on_resumen_solicitado)

        self.hilo_voz = None
        self.hilo_asistente = None
        self.hilo_sugerencia = None          # la frase del LLM para una sugerencia (solo bitacora; no bloquea al asistente)
        self.detector_panico = None
        self.detector_amenaza = None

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
            self._programar_arranque_nativo(lambda c=camara: self._iniciar_hilo_camara(c))
        # deteccion de amenazas: a diferencia del gesto de panico, arranca sola
        # por defecto (es proteccion central, no un gesto secundario); la
        # casilla "Desactivar deteccion de amenazas" es la valvula de escape
        # si en un equipo sin GPU genera lag perceptible
        self._arranque_amenaza_pendiente = True   # la deteccion ya esta 'activa' aunque el hilo arranque despues
        self._programar_arranque_nativo(self._iniciar_detector_amenaza, paso_seg=self.PASO_ARRANQUE_AMENAZA_SEG)

        self.fatiga = AuditorFatiga()
        self.fatiga.pedir_confirmacion.connect(self._pedir_confirmacion_fatiga)
        self.fatiga.fatiga_detectada.connect(self._fatiga_detectada)
        self.fatiga.confirmado.connect(self._fatiga_confirmada_ok)
        self.fatiga.iniciar()

        iniciar_calentamiento()   # el LLM carga en segundo plano: la primera pregunta no paga el arranque en frio

    # margenes entre arranques de hilos nativos (ver _programar_arranque_nativo):
    # se eligieron observando cuanto tarda cada uno en terminar de verdad, no
    # solo en "empezar" - un margen mas corto dejaba crashes intermitentes
    CALIBRACION_SEGUNDOS = 60
    PASO_ARRANQUE_SEG = 0.8
    PASO_ARRANQUE_PANICO_SEG = 2.5
    PASO_ARRANQUE_AMENAZA_SEG = 2.5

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
            if self.detector_panico is not None:
                return  # ya esta activa (o activandose)
            self.view.lbl_estado_gesto.setText("Deteccion de gesto: activando...")
            self._programar_arranque_nativo(self._iniciar_detector_panico, paso_seg=self.PASO_ARRANQUE_PANICO_SEG)
        else:
            if self.detector_panico is None:
                return
            if "Ingreso" in self.hilos_camara:
                try:
                    self.hilos_camara["Ingreso"].frame_listo.disconnect(self.detector_panico.alimentar_frame)
                except TypeError:
                    pass
            self.detector_panico.detener()
            self.detector_panico.finished.connect(self.detector_panico.deleteLater)
            self.detector_panico = None
            self.view.lbl_estado_gesto.setText("Deteccion de gesto: desactivada")

    def _iniciar_detector_panico(self):
        self.detector_panico = DetectorPanicoThread()
        self.detector_panico.gesto_detectado.connect(self.activar_panico)
        self.detector_panico.no_disponible.connect(
            lambda msg: self.view.lbl_estado_gesto.setText(f"Deteccion de gesto: {msg}")
        )
        self.detector_panico.started.connect(
            lambda: self.view.lbl_estado_gesto.setText("Deteccion de gesto: activa en camara de Ingreso")
        )
        self.detector_panico.progreso.connect(self._actualizar_progreso_gesto)
        if "Ingreso" in self.hilos_camara:
            self.hilos_camara["Ingreso"].frame_listo.connect(self.detector_panico.alimentar_frame)
        self.detector_panico.start()

    def _conectar_camara_al_detector(self, zona, hilo):
        """frame_listo es pyqtSignal(object): emite solo el frame.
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

    # ---------------- alta de camaras (cualquier marca) ----------------
    def _iniciar_hilo_camara(self, camara):
        zona = camara["Zona"]
        self.factor_zoom.setdefault(zona, 1.0)

        # si ya habia un hilo corriendo para esta zona (ej. dos camaras
        # registradas en la misma zona), se detiene antes de arrancar el
        # nuevo: evita dos hilos nativos (FFmpeg) compitiendo por el mismo
        # recuadro, lo que en la practica resulto inestable
        hilo_anterior = self.hilos_camara.get(zona)
        if hilo_anterior:
            hilo_anterior.detener()
            hilo_anterior.wait(1500)

        hilo = CamaraThread(
            camara["IdCamara"], zona, camara["Nombre"],
            camara["TipoConexion"], camara["UrlConexion"],
        )
        hilo.frame_listo.connect(lambda frame, z=zona: self._on_frame(z, frame))
        hilo.estado_cambiado.connect(lambda estado, z=zona: self._on_estado(z, estado))
        hilo.sabotaje_detectado.connect(self._on_sabotaje)
        self.hilos_camara[zona] = hilo
        hilo.start()
        if zona == "Ingreso" and getattr(self, "detector_panico", None):
            hilo.frame_listo.connect(self.detector_panico.alimentar_frame)
        if getattr(self, "detector_amenaza", None):
            self._conectar_camara_al_detector(zona, hilo)
        return hilo

    def agregar_camara(self, camara):
        """Agrega (o reemplaza) la camara de una zona en caliente, sin
        reiniciar la app. Cualquier marca: RTSP sirve para IP de cualquier
        fabricante, USB para webcams locales."""
        zona = camara["Zona"]

        self.camaras_por_zona[zona] = camara
        if zona not in self.zonas_por_nombre:
            zona_info = zona_model.obtener_por_nombre(zona)
            if zona_info:
                self.zonas_por_nombre[zona] = zona_info

        self.view.agregar_zona_frame(camara)
        self._programar_arranque_nativo(lambda c=camara: self._iniciar_hilo_camara(c))
        registrar_zona(zona)
        self.view.registrar_evento(
            f"[CAMARA] Nueva camara en {zona}: {camara['Nombre']} ({camara['Marca']}, {camara['TipoConexion']})."
        )

    def quitar_camara(self, zona):
        """Detiene y retira la camara de una zona (no se puede capturar,
        ampliar, hacer zoom ni mover mientras no se agregue otra)."""
        hilo = self.hilos_camara.pop(zona, None)
        if hilo:
            hilo.detener()
            hilo.wait(1500)
        self.camaras_por_zona.pop(zona, None)
        self.view.marcar_zona_removida(zona)
        self.view.registrar_evento(f"[CAMARA] Camara de {zona} quitada por el administrador.")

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
        self.estado_por_zona[zona] = estado
        zf = self.view.zona_widget(zona)
        if zf:
            zf.actualizar_estado(estado)
        if estado == "sabotaje":
            self.view.registrar_evento(f"[ALERTA] Posible sabotaje detectado en {zona}.")

    # ---------------- sabotaje automatico ----------------
    def _on_sabotaje(self, zona, ruta_video, ruta_foto):
        zona_info = self.zonas_por_nombre.get(zona)
        camara_info = self.camaras_por_zona.get(zona)
        if not zona_info:
            return

        id_incidencia = incidencia_model.crear(
            zona_info["IdZona"], "Sabotaje",
            "Camara tapada/movida - deteccion automatica (buffer de 8s exportado)",
            id_camara=camara_info["IdCamara"] if camara_info else None,
            id_turno=self.obtener_turno_actual(),
            severidad="Alta",
        )

        hash_foto = None
        for ruta, tipo in [(ruta_foto, "Foto"), (ruta_video, "Video")]:
            if os.path.exists(ruta):
                hash_archivo = firmar_archivo(ruta)
                if tipo == "Foto":
                    hash_foto = hash_archivo
                evidencia_model.crear(
                    zona_info["IdZona"], ruta, tipo, hash_archivo,
                    id_usuario=self.usuario["IdUsuario"], id_incidencia=id_incidencia,
                )

        self.view.registrar_evento(
            f"[EVIDENCIA] Sabotaje en {zona}: foto y video (8s previos) firmados con SHA-256 y guardados."
        )
        QApplication.beep()

        if os.path.exists(ruta_foto) and hash_foto:
            telegram_service.enviar_foto_async(
                ruta_foto,
                f"🚨 SABOTAJE detectado en {zona}\nSHA-256: {hash_foto}",
                al_terminar=self._puente_telegram.resultado.emit,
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
        zona_info = self.zonas_por_nombre.get(zona)
        if not hilo or not zona_info:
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
            zona_info["IdZona"], ruta, "Foto", hash_archivo, id_usuario=self.usuario["IdUsuario"],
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
        dialogo = self.dialogos_ampliados.get(zona)
        if dialogo is None:
            dialogo = ZonaAmpliadaDialog(zona, self.view)
            self.dialogos_ampliados[zona] = dialogo
        dialogo.show()
        dialogo.raise_()

    # ---------------- comandos (voz / manual): todo pasa por Jarvis ----------------
    _AUDITADOS = ("ejecutado", "confirmada", "cancelada", "vencida", "prohibida", "error")

    def _procesar_comando_manual(self, texto):
        self._atender(Entrada(texto, "texto"))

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
            self.hilo_voz.no_entendido.connect(self._on_no_entendido)
            self.hilo_voz.descartado_por_voz_propia.connect(
                lambda: self.view.lbl_estado_voz.setText(
                    "Asistente activo (descarté el audio: Jarvis estaba hablando; repite la orden)"))
            self.hilo_voz.start()
        else:
            self._cancelar_calibracion("micrófono apagado")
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
        resultado = self._atender(Entrada(hipotesis[0], "voz", tuple(hipotesis)))
        if resultado is not None and resultado.texto and resultado.texto != hipotesis[0]:
            # Jarvis uso otra hipotesis (la primera que traia la palabra de activacion): se dice cual
            self.view.lbl_escucho.setText(f"Escuché: «{hipotesis[0]}» (usé: «{resultado.texto}»)")

    def _mover_camara(self, zona, direccion):
        camara = self.camaras_por_zona.get(zona)
        if not camara:
            return "Indique una zona valida para mover la camara"
        if camara["TipoConexion"] != "RTSP":
            return f"La camara de {zona} no soporta movimiento PTZ (es USB)"

        hilo = MovimientoPTZThread(camara["UrlConexion"], camara["Marca"], direccion)
        hilo.resultado.connect(lambda ok, mensaje, z=zona: self._on_resultado_ptz(ok, mensaje, z))
        hilo.finished.connect(hilo.deleteLater)
        self.hilo_ptz = hilo  # evita que se recolecte mientras corre
        hilo.start()
        return f"Moviendo camara de {zona} hacia {direccion}..."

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
        zona_info = self.zonas_por_nombre.get("Ingreso")
        if not zona_info:
            return
        id_incidencia = incidencia_model.crear(
            zona_info["IdZona"], "Panico",
            "Modo panico silencioso activado (gesto de manos arriba o boton manual)",
            id_turno=self.obtener_turno_actual(),
            severidad="Critica",
        )

        hilo = self.hilos_camara.get("Ingreso")
        if hilo:
            frame = hilo.capturar_snapshot()
            if frame is not None:
                marca_tiempo = time.strftime("%Y%m%d_%H%M%S")
                ruta = os.path.join(EVIDENCIAS_DIR, f"panico_{marca_tiempo}.jpg")
                cv2.imwrite(ruta, frame)
                hash_archivo = firmar_archivo(ruta)
                evidencia_model.crear(
                    zona_info["IdZona"], ruta, "Foto", hash_archivo,
                    id_usuario=self.usuario["IdUsuario"], id_incidencia=id_incidencia,
                )
                # la alerta a Telegram es precisamente el "aviso externo silencioso"
                # de la propuesta: no suena nada en el local, pero llega al celular
                telegram_service.enviar_foto_async(
                    ruta,
                    f"🆘 MODO PANICO SILENCIOSO activado en Ingreso\nSHA-256: {hash_archivo}",
                    al_terminar=self._puente_telegram.resultado.emit,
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
        zona_info = self.zonas_por_nombre.get("Ingreso")
        if zona_info:
            incidencia_model.crear(
                zona_info["IdZona"], "Fatiga", "Vigilante no confirmo atencion a tiempo",
                id_turno=self.obtener_turno_actual(), severidad="Alta",
            )
        self.view.registrar_evento("[FATIGA] El vigilante no confirmo a tiempo. Incidencia registrada.")

    # ---------------- apagado ----------------
    def detener(self):
        self._cortar_asistente()
        self._arranque_amenaza_pendiente = False     # un arranque diferido no debe correr despues de cerrar la sesion
        self._desconectar_hilo_voz()
        self._timer_confirmacion.stop()
        self._ronda = None
        self._timer_ronda.stop()
        self._sesion_calibracion = None
        self._timer_calibracion.stop()
        self.voz.detener()
        # se pide el paro de todos los hilos primero (en paralelo) y luego
        # se espera cada uno: mucho mas rapido que detener+esperar de a uno
        for hilo in self.hilos_camara.values():
            hilo.detener()
        if self.hilo_voz:
            self.hilo_voz.detener()
        if self.detector_panico:
            self.detector_panico.detener()
        if self.detector_amenaza:
            self.detector_amenaza.detener()
        self.fatiga.detener()

        for hilo in self.hilos_camara.values():
            hilo.wait(1500)
        if self.hilo_voz:
            self.hilo_voz.wait(1500)
        if self.detector_panico:
            self.detector_panico.wait(1500)
        if self.detector_amenaza:
            self.detector_amenaza.wait(1500)
