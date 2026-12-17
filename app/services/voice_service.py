import re
import threading
import time
import unicodedata

from PySide6.QtCore import QThread, Signal

NUMEROS = {
    "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
    "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
    "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
}
# palabras que aparecen en muchos nombres de camara y no sirven para distinguir una
PALABRAS_COMUNES = {"cam", "camara", "canal", "dvr", "nvr", "prueba", "simulacion", "zona", "de", "la", "el", "del"}


def nivel_de_audio(datos):
    """Volumen 0..1 de un trozo de audio PCM de 16 bits: rms con raiz para que una voz normal ya se note."""
    if len(datos) < 2:
        return 0.0
    import numpy as np
    muestras = np.frombuffer(datos[:len(datos) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(muestras * muestras)))
    return min(1.0, (rms / 0.1) ** 0.5)


class _FlujoConNivel:
    """Envuelve el flujo del microfono: cada lectura avisa su volumen y devuelve los mismos datos."""

    def __init__(self, flujo, al_leer):
        self._flujo = flujo
        self._al_leer = al_leer

    def read(self, *args, **kwargs):
        datos = self._flujo.read(*args, **kwargs)
        self._al_leer(nivel_de_audio(datos))
        return datos

    def __getattr__(self, nombre):
        return getattr(self._flujo, nombre)


def normalizar(texto):
    """minusculas y sin tildes: el reconocimiento de voz no siempre acierta
    los acentos (y los nombres que el instalador escribe pueden tenerlos)."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.lower().strip()


def _plano(texto):
    """'DVR-Patio-Canal3' y lo dicho "dvr patio canal tres" quedan igual:
    ' dvr patio canal 3 ' (con espacios en los bordes para buscar palabras)."""
    t = normalizar(texto)
    t = re.sub(r"([a-z])(\d)", r"\1 \2", t)
    t = re.sub(r"(\d)([a-z])", r"\1 \2", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    palabras = [str(NUMEROS.get(p, p)) for p in t.split()]
    return f" {' '.join(palabras)} "


def buscar_camara(texto, camaras):
    """camaras: lista de (numero, nombre) tal como se ven en el Centro de
    Monitoreo. Devuelve el nombre de la camara nombrada en `texto`, o None.

    1) "camara 3" -> la que muestra el numero 3 (lo mas facil de decir).
    2) si no, gana la camara con mas palabras propias de su nombre dichas
       ("ingreso zoom" -> "Cam-Ingreso-01"); "canal N" descarta las de otro
       canal. Si dos empatan, no se adivina: None."""
    dicho = _plano(texto)
    numero = re.search(r" camara (?:numero |nro )?(\d+) ", dicho)
    if numero:
        n = int(numero.group(1))
        return next((nombre for num, nombre in camaras if num == n), None)

    canal = re.search(r" canal (\d+) ", dicho)
    puntajes = []
    for _, nombre in camaras:
        plano = _plano(nombre)
        canal_propio = re.search(r" canal (\d+) ", plano)
        if canal and canal_propio and canal_propio.group(1) != canal.group(1):
            continue
        propias = {p for p in plano.split() if p not in PALABRAS_COMUNES and not p.isdigit() and len(p) >= 3}
        puntaje = sum(1 for p in propias if f" {p} " in dicho)
        if canal and canal_propio:
            puntaje += 2
        if puntaje:
            puntajes.append((puntaje, nombre))
    if not puntajes:
        return None
    puntajes.sort(reverse=True)
    if len(puntajes) > 1 and puntajes[0][0] == puntajes[1][0]:
        return None
    return puntajes[0][1]


PRESET_INICIO = 8

DIRECCIONES_PTZ = {
    "izquierda": "izquierda", "a la izquierda": "izquierda",
    "derecha": "derecha", "a la derecha": "derecha",
    "arriba": "arriba", "hacia arriba": "arriba",
    "abajo": "abajo", "hacia abajo": "abajo",
}


def interpretar_comando(texto, camaras=()):
    """Interpreta un comando en texto libre y devuelve
    (accion, camara, texto_original, numero_preset); camaras como en buscar_camara().
    accion es uno de: 'ampliar', 'capturar', 'zoom_in', 'zoom_out', 'zoom_reset',
    'mover_izquierda'/'mover_derecha'/'mover_arriba'/'mover_abajo' (PTZ real),
    'preset_guardar'/'preset_ir' (posiciones PTZ guardadas, con numero_preset),
    'vista_general', 'desconocido'. numero_preset es None salvo en los
    comandos de preset."""
    texto_normalizado = _plano(texto).strip()

    zona_encontrada = buscar_camara(texto, camaras)

    if "vista general" in texto_normalizado or "mostrar todo" in texto_normalizado:
        return "vista_general", None, texto, None

    preset = re.search(r"preset\s*(\d+)", texto_normalizado)
    if preset:
        numero_preset = int(preset.group(1))
        if re.search(r"guarda|grabar|memoriza|fija", texto_normalizado):
            return "preset_guardar", zona_encontrada, texto, numero_preset
        return "preset_ir", zona_encontrada, texto, numero_preset

    # funciones de la nube Imou (ver imou_cloud.py) y volver al centro: van
    # antes del zoom porque "autozoom" contiene "zoom"
    t = f" {texto_normalizado} "
    apagar = re.search(r"apaga|quita|desactiva|para |parar|deten|sin |normal", t)
    if re.search(r"vision|nocturn", t):
        if re.search(r"color", t):
            return "vision_color", zona_encontrada, texto, None
        if re.search(r"infrarroj| ir |blanco y negro", t):
            return "vision_ir", zona_encontrada, texto, None
        return ("vision_off" if apagar else "vision_auto"), zona_encontrada, texto, None
    if re.search(r"contraluz|wdr|rango dinamico", t):
        return ("wdr_off" if apagar else "wdr_on"), zona_encontrada, texto, None
    if re.search(r"luz indicadora|indicador|led", t):
        return ("indicador_off" if apagar else "indicador_on"), zona_encontrada, texto, None
    if re.search(r"microfono|audio", t):
        return ("mic_off" if apagar else "mic_on"), zona_encontrada, texto, None
    if re.search(r"(voltea|invierte|gira)r? (la )?imagen|imagen (volteada|invertida)", t):
        return ("voltear_off" if apagar else "voltear_on"), zona_encontrada, texto, None
    if re.search(r"marca|recuadro", t) and re.search(r"persona|movimiento|recuadro", t):
        return ("marcar_off" if apagar else "marcar_on"), zona_encontrada, texto, None
    if re.search(r"ronda|patrulla|vigila sola", t):
        return ("ronda_off" if apagar else "ronda_on"), zona_encontrada, texto, None
    if re.search(r" (centrar|centra|centro|calibra|calibrar) ", t):
        return "centrar", zona_encontrada, texto, None
    if " sirena " in t:
        return ("sirena_off" if re.search(r"apaga|para|deten|silencia|quita|calla", t) else "sirena_on"), zona_encontrada, texto, None
    if re.search(r" (luz|foco|linterna) ", t):
        return ("luz_off" if re.search(r"apaga|quita", t) else "luz_on"), zona_encontrada, texto, None
    if re.search(r"privacidad|tapar lente|cerrar camara", t):
        return ("privacidad_off" if re.search(r"quita|desactiva|sin privacidad|apaga", t) else "privacidad_on"), zona_encontrada, texto, None
    if re.search(r"segui|rastrea|auto ?zoom", t):
        return ("seguir_off" if re.search(r"deja|para|deten|no segui|quita|desactiva|apaga", t) else "seguir_on"), zona_encontrada, texto, None
    if re.search(r" (inicio|posicion inicial) ", t):
        # la Cruiser no tiene "home" ONVIF ni AbsoluteMove: "inicio" es el
        # preset 8 (el ultimo de los 8 que guarda), que el usuario fija una vez
        if re.search(r"guarda|grabar|memoriza|fija", t):
            return "preset_guardar", zona_encontrada, texto, PRESET_INICIO
        return "preset_ir", zona_encontrada, texto, PRESET_INICIO

    if re.search(r"mover|gira|girar|voltear|rota|rotar|apunta|apuntar", texto_normalizado):
        direccion = next((d for clave, d in DIRECCIONES_PTZ.items() if clave in texto_normalizado), None)
        if direccion:
            return f"mover_{direccion}", zona_encontrada, texto, None

    if re.search(r"zoom normal|quitar zoom|restablecer zoom|zoom original|sin zoom", texto_normalizado):
        return "zoom_reset", zona_encontrada, texto, None

    if re.search(r"alejar|aleja|zoom out|reducir zoom|alejate", texto_normalizado):
        return "zoom_out", zona_encontrada, texto, None

    if re.search(r"acercar|acerca|zoom in|amplificar|haz zoom|hacer zoom|\bzoom\b", texto_normalizado):
        return "zoom_in", zona_encontrada, texto, None

    if re.search(r"ampliar|pantalla completa|mostrar", texto_normalizado) and zona_encontrada:
        return "ampliar", zona_encontrada, texto, None

    if re.search(r"captur|evidencia|foto", texto_normalizado):
        return "capturar", zona_encontrada, texto, None

    return "desconocido", zona_encontrada, texto, None


def listar_microfonos():
    """Lista (indice, nombre) de los microfonos reales que Windows tiene
    detectados, para elegir el real en vez del "predeterminado" (que puede
    seguir apuntando a un Bluetooth ya desconectado).

    sr.Microphone.list_microphone_names() (lo que se usaba antes) devuelve
    TODOS los dispositivos de audio que ve PyAudio, mezclando entradas y
    salidas y repitiendo cada uno una vez por cada API de sonido vieja de
    Windows (MME, DirectSound, WASAPI, WDM-KS) - en una PC normal eso son
    30-40 "microfonos" en el desplegable, inentendible para alguien que
    solo quiere elegir el suyo. Aqui se usa PyAudio directo, filtrando a
    WASAPI (la API moderna: nombres completos, sin duplicar entre APIs) y
    solo dispositivos de ENTRADA de verdad."""
    try:
        import pyaudio
    except ImportError:
        return []
    try:
        audio = pyaudio.PyAudio()
    except Exception:
        return []
    try:
        indice_api = None
        for h in range(audio.get_host_api_count()):
            info_api = audio.get_host_api_info_by_index(h)
            if "WASAPI" in info_api["name"]:
                indice_api = info_api["index"]
                break
        if indice_api is None:
            indice_api = audio.get_default_host_api_info()["index"]

        dispositivos = []
        for i in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(i)
            if info.get("hostApi") != indice_api:
                continue
            if info.get("maxInputChannels", 0) <= 0:
                continue
            nombre = info["name"].strip()
            if "sound mapper" in nombre.lower():
                continue  # eso ya es la opcion "Microfono por defecto de Windows"
            dispositivos.append((i, nombre))
        return dispositivos
    except Exception:
        return []
    finally:
        audio.terminate()


class GrabacionVozThread(QThread):
    """"Mantener para hablar": graba TODO mientras el boton esta apretado y
    recien al soltarlo lo manda a reconocer. Antes se escuchaba con
    listen(), que corta la frase en la primera pausa: "ingreso ... zoom"
    llegaba como solo "ingreso"."""

    texto_reconocido = Signal(str)
    texto_parcial = Signal(str)       # lo entendido hasta ahora, mientras se habla
    error_reconocimiento = Signal(str)
    nivel = Signal(float)             # volumen del microfono (0..1), para el orbe

    COLA_SEG = 0.3        # se sigue grabando un poco tras soltar: la ultima palabra no se corta
    MINIMO_SEG = 0.4
    CADA_PARCIAL_SEG = 1.0

    def __init__(self, device_index=None, parent=None):
        super().__init__(parent)
        self.device_index = device_index
        self._grabando = True
        self._parcial_ocupado = False

    def soltar(self):
        self._grabando = False

    def _reconocer_parcial(self, sr, datos, frecuencia, ancho):
        """En un hilo aparte (no frena la grabacion): manda lo grabado hasta
        ahora y muestra lo que se va entendiendo."""
        try:
            texto = sr.Recognizer().recognize_google(sr.AudioData(datos, frecuencia, ancho), language="es-PE")
            if self._grabando:
                self.texto_parcial.emit(texto)
        except Exception:
            pass  # todavia no se entiende nada: se reintenta en el proximo turno
        finally:
            self._parcial_ocupado = False

    def run(self):
        try:
            import speech_recognition as sr
        except ImportError:
            self.error_reconocimiento.emit("Falta el modulo SpeechRecognition.")
            return
        try:
            with sr.Microphone(device_index=self.device_index) as fuente:
                trozos = []
                ultimo_parcial = time.time()
                while self._grabando:
                    trozos.append(fuente.stream.read(fuente.CHUNK))
                    self.nivel.emit(nivel_de_audio(trozos[-1]))
                    if not self._parcial_ocupado and time.time() - ultimo_parcial >= self.CADA_PARCIAL_SEG:
                        ultimo_parcial = time.time()
                        self._parcial_ocupado = True
                        threading.Thread(
                            target=self._reconocer_parcial,
                            args=(sr, b"".join(trozos), fuente.SAMPLE_RATE, fuente.SAMPLE_WIDTH),
                            daemon=True,
                        ).start()
                for _ in range(int(self.COLA_SEG * fuente.SAMPLE_RATE / fuente.CHUNK)):
                    trozos.append(fuente.stream.read(fuente.CHUNK))
                frecuencia, ancho = fuente.SAMPLE_RATE, fuente.SAMPLE_WIDTH
        except Exception as exc:
            self.error_reconocimiento.emit(f"No se pudo usar el microfono: {exc}")
            return

        datos = b"".join(trozos)
        if len(datos) < self.MINIMO_SEG * frecuencia * ancho:
            self.error_reconocimiento.emit("Muy corto: mantenga apretado mientras habla.")
            return
        try:
            texto = sr.Recognizer().recognize_google(sr.AudioData(datos, frecuencia, ancho), language="es-PE")
        except sr.UnknownValueError:
            self.error_reconocimiento.emit("No se entendio. Hable mas cerca del microfono.")
            return
        except Exception as exc:
            self.error_reconocimiento.emit(f"Sin servicio de reconocimiento (¿internet?): {exc}")
            return
        self.texto_reconocido.emit(texto)


# ---- Jarvis: escucha continua con palabra de activacion (rama master) ----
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

    hipotesis_reconocidas = Signal(object)         # lista de str: todas las hipotesis del reconocedor, en orden
    error_reconocimiento = Signal(str)
    escuchando = Signal(bool)
    no_entendido = Signal()
    descartado_por_voz_propia = Signal()   # el audio se tiro porque Jarvis estaba hablando
    nivel = Signal(float)                  # volumen del microfono (0..1) mientras escucha, para el orbe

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
            self.descartado_por_voz_propia.emit()
            return
        hipotesis = transcribir(reconocedor, audio, self.IDIOMA_RECONOCIMIENTO)
        if self._jarvis_hablo(desde):
            self.descartado_por_voz_propia.emit()       # sin esto una orden legitima se perdia sin aviso
            return
        if not hipotesis:
            self.no_entendido.emit()
            return
        self.hipotesis_reconocidas.emit(hipotesis)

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
                    fuente.stream = _FlujoConNivel(fuente.stream, self.nivel.emit)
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
