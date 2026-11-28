import re
import time

from PyQt6.QtCore import QThread, pyqtSignal

ZONAS_VALIDAS = ["ingreso", "patio", "estacionamiento", "pasillo"]


def registrar_zona(nombre):
    """Permite que comandos de voz reconozcan zonas agregadas en caliente
    (al dar de alta una camara nueva de cualquier marca)."""
    clave = nombre.lower().strip()
    if clave and clave not in ZONAS_VALIDAS:
        ZONAS_VALIDAS.append(clave)


DIRECCIONES_PTZ = {
    "izquierda": "izquierda", "a la izquierda": "izquierda",
    "derecha": "derecha", "a la derecha": "derecha",
    "arriba": "arriba", "hacia arriba": "arriba",
    "abajo": "abajo", "hacia abajo": "abajo",
}


def interpretar_comando(texto):
    """Interpreta un comando en texto libre y devuelve (accion, zona, texto_original).
    accion es uno de: 'ampliar', 'capturar', 'zoom_in', 'zoom_out', 'zoom_reset',
    'mover_izquierda'/'mover_derecha'/'mover_arriba'/'mover_abajo' (PTZ real,
    ej. Tapo C510W), 'vista_general', 'desconocido'."""
    texto_normalizado = texto.lower().strip()

    zona_encontrada = next((z for z in ZONAS_VALIDAS if z in texto_normalizado), None)

    if "vista general" in texto_normalizado or "mostrar todo" in texto_normalizado:
        return "vista_general", None, texto

    if re.search(r"mover|gira|girar|voltear|rota|rotar|apunta|apuntar", texto_normalizado):
        direccion = next((d for clave, d in DIRECCIONES_PTZ.items() if clave in texto_normalizado), None)
        if direccion:
            return f"mover_{direccion}", zona_encontrada, texto

    if re.search(r"zoom normal|quitar zoom|restablecer zoom|zoom original|sin zoom", texto_normalizado):
        return "zoom_reset", zona_encontrada, texto

    if re.search(r"alejar|aleja|zoom out|reducir zoom|alejate", texto_normalizado):
        return "zoom_out", zona_encontrada, texto

    if re.search(r"acercar|acerca|zoom in|amplificar|haz zoom|hacer zoom|\bzoom\b", texto_normalizado):
        return "zoom_in", zona_encontrada, texto

    if re.search(r"ampliar|pantalla completa|mostrar", texto_normalizado) and zona_encontrada:
        return "ampliar", zona_encontrada, texto

    if re.search(r"captur|evidencia|foto", texto_normalizado):
        return "capturar", zona_encontrada, texto

    return "desconocido", zona_encontrada, texto


def transcribir(reconocedor, audio, idioma):
    """Todas las hipotesis del reconocedor, en orden y sin duplicados ni vacias. Medido: con ruido la primera
    pasa a 'ya Hardy' pero la lista aun contiene 'jarvis'; mirar solo la primera perderia esos casos.
    Un audio ininteligible da []; los errores reales (sin internet...) se propagan."""
    import speech_recognition as sr

    try:
        resultado = reconocedor.recognize_google(audio, language=idioma, show_all=True)
    except sr.UnknownValueError:
        return []
    if not isinstance(resultado, dict):
        return []
    vistas, hipotesis = set(), []
    for alternativa in resultado.get("alternative", []):
        texto = (alternativa.get("transcript") or "").strip()
        if texto and texto.lower() not in vistas:
            vistas.add(texto.lower())
            hipotesis.append(texto)
    return hipotesis


class AsistenteVozThread(QThread):
    """Escucha el microfono en un hilo aparte para no congelar la UI (QThread)."""

    comando_reconocido = pyqtSignal(str, object, str)  # accion, zona, texto_original (camino anterior, hasta el plan 1C)
    hipotesis_reconocidas = pyqtSignal(object)         # lista de str: todas las hipotesis del reconocedor, en orden
    error_reconocimiento = pyqtSignal(str)
    escuchando = pyqtSignal(bool)
    no_entendido = pyqtSignal()

    IDIOMA_RECONOCIMIENTO = "es-PE"  # espanol latino: mejor precision que es-ES segun el acento

    def __init__(self, device_index=None, esta_hablando=None, hablo_desde=None, parent=None):
        super().__init__(parent)
        self._activo = True
        self.device_index = device_index
        # callable sin argumentos (la propiedad `hablando` del GestorDeVoz): mientras es True no se escucha
        self._esta_hablando = esta_hablando or (lambda: False)
        # callable(t0) -> bool (GestorDeVoz.hablo_desde): Jarvis hablo en algun momento desde t0 (reloj monotonico)
        self._hablo_desde = hablo_desde or (lambda t0: False)

    def detener(self):
        self._activo = False

    def _jarvis_hablo(self, desde):
        if self._esta_hablando():
            return True
        return desde is not None and self._hablo_desde(desde)

    def _atender(self, audio, reconocedor, desde=None):
        """Transcribe un audio y emite el resultado; lo descarta si Jarvis hablo mientras se grababa (`desde` = hora
        monotonica en que empezo a escuchar) o mientras se transcribe: eso seria su propia voz, no una orden.
        listen() vuelve 0,8 s despues del ultimo sonido, asi que mirar solo si habla AHORA no alcanza."""
        if self._jarvis_hablo(desde):
            return
        hipotesis = transcribir(reconocedor, audio, self.IDIOMA_RECONOCIMIENTO)
        if self._jarvis_hablo(desde):
            return
        if not hipotesis:
            self.no_entendido.emit()
            return
        self.hipotesis_reconocidas.emit(hipotesis)
        accion, zona, _ = interpretar_comando(hipotesis[0])
        self.comando_reconocido.emit(accion, zona, hipotesis[0])

    def run(self):
        try:
            import speech_recognition as sr
        except ImportError:
            self.error_reconocimiento.emit("El modulo SpeechRecognition no esta instalado.")
            return

        reconocedor = sr.Recognizer()
        # mas tolerante a pausas cortas dentro de una frase y mejor relacion
        # señal/ruido en ambientes con gente hablando alrededor (ej. la feria)
        reconocedor.pause_threshold = 0.8
        reconocedor.dynamic_energy_threshold = True
        try:
            microfono = sr.Microphone(device_index=self.device_index)
        except Exception as exc:
            self.error_reconocimiento.emit(f"No se encontro microfono disponible: {exc}")
            return

        try:
            with microfono as fuente:
                reconocedor.adjust_for_ambient_noise(fuente, duration=1.5)
        except Exception as exc:
            self.error_reconocimiento.emit(f"No se pudo calibrar el microfono: {exc}")
            return

        while self._activo:
            try:
                if self._esta_hablando():
                    self.msleep(200)   # no se escucha mientras Jarvis habla: captaria su propia voz
                    continue
                self.escuchando.emit(True)
                desde = time.monotonic()
                with microfono as fuente:
                    audio = reconocedor.listen(fuente, timeout=5, phrase_time_limit=6)
                self.escuchando.emit(False)

                self._atender(audio, reconocedor, desde)
            except sr.WaitTimeoutError:
                continue
            except sr.UnknownValueError:
                self.no_entendido.emit()
                continue
            except Exception as exc:
                self.escuchando.emit(False)
                self.error_reconocimiento.emit(str(exc))
                self.msleep(1500)


def hablar(texto):
    """Sintesis de voz (TTS) de respuesta. Falla en silencio si no hay motor disponible."""
    try:
        import pyttsx3

        motor = pyttsx3.init()
        motor.setProperty("rate", 175)
        motor.say(texto)
        motor.runAndWait()
        motor.stop()
    except Exception:
        pass
