"""Gestor de voz de salida de Jarvis (spec 5.5).

Reemplaza a `voice_service.hablar()`, que creaba un motor por frase en hilos sueltos y no sabia cuando
estaba hablando. Aqui: UNA frase a la vez (cola acotada), un estado `hablando` que sigue en True 0,7 s
despues de terminar (para que el microfono no capte la propia voz de Jarvis) y un modo silencio.
Una falla del motor de voz es silenciosa: nunca mata al hilo ni deja `hablando` pegado en True.

Ademas hay un LIMITE por frase (perro guardian): en una maquina sin dispositivo de audio `runAndWait()` de
SAPI no vuelve nunca (verificado), y sin limite el microfono quedaria ignorado para siempre y la cola
detenida. Pasado el limite la frase deja de contar como 'hablando', y la siguiente la dice un hilo nuevo; el
viejo, si algun dia vuelve, no pisa el estado (generacion)."""
import collections
import threading
import time


def _motor_windows():
    """Un motor NUEVO por frase. `pyttsx3.init()` devolveria siempre el mismo objeto mientras alguien lo
    referencie (un hilo colgado lo hace), y el hilo que releva a uno colgado recibiria ese motor y fallaria en
    silencio para siempre (verificado)."""
    import pyttsx3  # perezoso: sin la libreria el gestor simplemente calla
    from pyttsx3.engine import Engine

    return Engine(None, False)


def _motor_por_defecto():
    """Voz Piper (mayordomo) si el modelo esta instalado, con la voz de Windows de respaldo; si no, solo Windows."""
    from app import config
    from app.services import voz_piper

    if voz_piper.hay_voz(config.VOZ_RUTA_MODELO):
        piper = voz_piper.MotorPiper(config.VOZ_RUTA_MODELO, config.VOZ_VARIANTE, config.VOZ_VELOCIDAD)
        return voz_piper.MotorConRespaldo(piper, _motor_windows)
    return _motor_windows()


class GestorDeVoz:
    COLA_TRAS_VOZ_SEG = 0.7
    MAXIMO_EN_COLA = 5
    LIMITE_BASE_FRASE_SEG = 10.0     # una frase no puede tardar mas que esto + SEGUNDOS_POR_CARACTER * largo
    SEGUNDOS_POR_CARACTER = 0.1
    MAXIMO_HILOS_ABANDONADOS = 3     # con un audio que se cuelga siempre, no se acumulan hilos y objetos COM sin fin

    def __init__(self, fabrica_motor=None, reloj=time.monotonic, iniciar_hilo=True):
        self._fabrica = fabrica_motor or _motor_por_defecto
        self._reloj = reloj
        self._cola = collections.deque()
        self._cv = threading.Condition()
        self._silenciado = False
        self._hablando_ahora = False
        self._inicio = 0.0        # hora en que empezo la frase en curso
        self._limite = 0.0        # cuanto puede durar la frase en curso
        self._fin = None          # hora en que termino la ultima frase
        self._detenido = False
        self._generacion = 0      # sube cada vez que se abandona un hilo colgado (= hilos abandonados)
        self._hilo = None
        if iniciar_hilo:
            self._lanzar_hilo()

    # ---------------- API ----------------
    def decir(self, texto):
        if texto is None or not str(texto).strip():
            return
        with self._cv:
            if self._silenciado or self._detenido:
                return
            if len(self._cola) >= self.MAXIMO_EN_COLA:
                self._cola.popleft()      # la mas antigua: mejor hablar lo reciente que acumular
            self._cola.append(str(texto))
            self._reanimar_si_esta_colgado()
            self._cv.notify_all()

    def silenciar(self, silenciado):
        with self._cv:
            self._silenciado = bool(silenciado)
            if self._silenciado:
                self._cola.clear()

    @property
    def silenciado(self):
        return self._silenciado

    @property
    def hablando(self):
        """True mientras habla (hasta su limite) y COLA_TRAS_VOZ_SEG despues."""
        with self._cv:
            if self._cola:
                # el microfono pregunta esto a cada rato: si hay frases en cola y el motor se colgo, se relevan aqui
                # (sin esto, lo encolado no se diria hasta que llegara otro decir())
                self._reanimar_si_esta_colgado()
            if self._hablando_ahora:
                return (self._reloj() - self._inicio) < self._limite
            return self._fin is not None and (self._reloj() - self._fin) < self.COLA_TRAS_VOZ_SEG

    @property
    def hilos_abandonados(self):
        return self._generacion

    def hablo_desde(self, t0):
        """True si Jarvis hablo (o estaba por dejar de contar como hablando: COLA_TRAS_VOZ_SEG) en algun momento de
        [t0, ahora]. `hablando` solo mira el instante: un microfono que empezo a escuchar antes y cuya grabacion
        termina 0,8 s despues del ultimo sonido ya no lo ve, y la propia voz de Jarvis pasaria como orden."""
        with self._cv:
            if self._hablando_ahora:
                return self._inicio + self._limite >= t0
            return self._fin is not None and self._fin + self.COLA_TRAS_VOZ_SEG >= t0

    def detener(self):
        with self._cv:
            self._detenido = True
            self._cola.clear()
            self._cv.notify_all()
        hilo = self._hilo
        if hilo is not None and hilo is not threading.current_thread():
            hilo.join(1.5)   # una frase en curso no se puede interrumpir: no se espera indefinidamente

    # ---------------- interno ----------------
    def _lanzar_hilo(self):
        self._hilo = threading.Thread(target=self._bucle, args=(self._generacion,), name="GestorDeVoz", daemon=True)
        self._hilo.start()

    def _reanimar_si_esta_colgado(self):
        """Debe llamarse con el cerrojo tomado. Solo actua con hilo propio (no en las pruebas sincronas)."""
        if self._hilo is None or not self._hablando_ahora:
            return
        if (self._reloj() - self._inicio) < self._limite:
            return
        if self._generacion >= self.MAXIMO_HILOS_ABANDONADOS:
            return                       # el audio esta roto: no se acumulan mas hilos colgados
        self._generacion += 1            # el hilo viejo queda abandonado: ya no toca el estado
        self._hablando_ahora = False
        self._fin = self._reloj()
        self._lanzar_hilo()

    def _bucle(self, generacion):
        while True:
            with self._cv:
                while not self._cola and not self._detenido and generacion == self._generacion:
                    self._cv.wait()
                if self._detenido or generacion != self._generacion:
                    return
            self._hablar_siguiente(generacion)

    def _hablar_siguiente(self, generacion=None):
        """Procesa un elemento de la cola; devuelve False si no habia ninguno."""
        with self._cv:
            generacion = self._generacion if generacion is None else generacion
            if generacion != self._generacion or not self._cola:
                return False
            texto = self._cola.popleft()
            self._hablando_ahora = True
            self._inicio = self._reloj()
            self._limite = self.LIMITE_BASE_FRASE_SEG + self.SEGUNDOS_POR_CARACTER * len(texto)
        try:
            motor = self._fabrica()       # SAPI exige crear el motor en el hilo que habla
            motor.setProperty("rate", 175)
            motor.say(texto)
            motor.runAndWait()
            motor.stop()
        except Exception:
            pass                           # igual que hablar(): falla en silencio
        finally:
            with self._cv:
                if generacion == self._generacion:   # un hilo abandonado no pisa el estado del nuevo
                    self._hablando_ahora = False
                    self._fin = self._reloj()
        return True
