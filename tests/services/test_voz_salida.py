import threading
import time

import pytest

from app.services.voz_salida import GestorDeVoz


class Reloj:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class MotorFalso:
    """Registra lo que le piden; puede lanzar o bloquearse a pedido."""

    def __init__(self, gestor_ref=None, falla_en=None, bloquear=None):
        self.llamadas = []
        self.hablando_durante_say = []
        self._gestor_ref = gestor_ref
        self._falla_en = falla_en
        self._bloquear = bloquear
        self.empezo = threading.Event()

    def setProperty(self, nombre, valor):
        self.llamadas.append(("setProperty", nombre, valor))

    def say(self, texto):
        self.llamadas.append(("say", texto))
        if self._gestor_ref is not None:
            self.hablando_durante_say.append(self._gestor_ref().hablando)

    def runAndWait(self):
        self.llamadas.append(("runAndWait",))
        self.empezo.set()
        if self._falla_en == "runAndWait":
            raise RuntimeError("motor roto")
        if self._bloquear is not None:
            self._bloquear.wait(5)

    def stop(self):
        self.llamadas.append(("stop",))


@pytest.fixture
def reloj():
    return Reloj()


def _gestor(reloj, motor=None, **kw):
    """Gestor sin hilo: las pruebas procesan la cola a mano con _hablar_siguiente()."""
    motor = motor or MotorFalso()
    return GestorDeVoz(fabrica_motor=lambda: motor, reloj=reloj, iniciar_hilo=False, **kw), motor


def _dichas(motor):
    return [l[1] for l in motor.llamadas if l[0] == "say"]


def test_decir_y_procesar_manda_la_frase_al_motor_y_lo_detiene(reloj):
    gestor, motor = _gestor(reloj)

    gestor.decir("hola")
    assert gestor._hablar_siguiente() is True

    assert ("say", "hola") in motor.llamadas and ("runAndWait",) in motor.llamadas and motor.llamadas[-1] == ("stop",)


def test_una_cola_vacia_no_hace_nada(reloj):
    gestor, motor = _gestor(reloj)

    assert gestor._hablar_siguiente() is False and motor.llamadas == []


def test_las_frases_salen_en_orden_una_a_la_vez(reloj):
    gestor, motor = _gestor(reloj)
    for frase in ("uno", "dos", "tres"):
        gestor.decir(frase)

    while gestor._hablar_siguiente():
        pass

    assert _dichas(motor) == ["uno", "dos", "tres"]


@pytest.mark.parametrize("texto", ["", "   ", None])
def test_el_texto_vacio_se_ignora(reloj, texto):
    gestor, motor = _gestor(reloj)

    gestor.decir(texto)

    assert gestor._hablar_siguiente() is False


def test_silenciado_no_encola_y_silenciar_vacia_la_cola_pendiente(reloj):
    gestor, motor = _gestor(reloj)
    gestor.decir("pendiente")

    gestor.silenciar(True)
    gestor.decir("nueva")

    assert gestor.silenciado is True and gestor._hablar_siguiente() is False
    gestor.silenciar(False)
    gestor.decir("de nuevo")
    gestor._hablar_siguiente()
    assert _dichas(motor) == ["de nuevo"]


def test_la_cola_esta_acotada_y_descarta_la_mas_antigua(reloj):
    gestor, motor = _gestor(reloj)
    for i in range(1, 8):
        gestor.decir(f"frase {i}")

    while gestor._hablar_siguiente():
        pass

    assert _dichas(motor) == [f"frase {i}" for i in range(3, 8)]
    assert len(_dichas(motor)) == GestorDeVoz.MAXIMO_EN_COLA


def test_hablando_es_true_durante_la_frase_y_07_s_despues_Review_Focus_1(reloj):
    """El microfono capta la propia voz de Jarvis: hay que ignorarlo mientras habla y un poco despues."""
    gestor = None
    motor = MotorFalso(gestor_ref=lambda: gestor)
    gestor = GestorDeVoz(fabrica_motor=lambda: motor, reloj=reloj, iniciar_hilo=False)

    assert gestor.hablando is False
    gestor.decir("hola")
    gestor._hablar_siguiente()

    assert motor.hablando_durante_say == [True]
    assert gestor.hablando is True                 # recien termino: dentro de la cola de 0,7 s
    reloj.t += 0.69
    assert gestor.hablando is True
    reloj.t += 0.01
    assert gestor.hablando is False                # 0,7 s exactos despues


def test_un_motor_que_lanza_no_propaga_y_hablando_no_queda_pegado_Review_Focus_2(reloj):
    motor = MotorFalso(falla_en="runAndWait")
    gestor, _ = _gestor(reloj, motor)
    gestor.decir("uno")
    gestor.decir("dos")

    assert gestor._hablar_siguiente() is True      # no lanza
    reloj.t += 1.0
    assert gestor.hablando is False
    assert gestor._hablar_siguiente() is True      # la siguiente frase si se procesa
    assert _dichas(motor) == ["uno", "dos"]


def test_una_fabrica_de_motor_que_lanza_o_no_existe_falla_en_silencio(reloj):
    def fabrica():
        raise ImportError("sin pyttsx3")

    gestor = GestorDeVoz(fabrica_motor=fabrica, reloj=reloj, iniciar_hilo=False)
    gestor.decir("hola")

    assert gestor._hablar_siguiente() is True
    reloj.t += 1.0
    assert gestor.hablando is False


def test_un_texto_enorme_no_rompe_nada(reloj):
    gestor, motor = _gestor(reloj)
    gestor.decir("x" * 100_000)

    assert gestor._hablar_siguiente() is True
    assert len(_dichas(motor)[0]) == 100_000


# ---------------- con hilo real ----------------

def _esperar(condicion, segundos=3.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicion():
            return True
        time.sleep(0.01)
    return False


def test_el_hilo_consume_la_cola_en_orden():
    motor = MotorFalso()
    gestor = GestorDeVoz(fabrica_motor=lambda: motor)
    try:
        gestor.decir("uno")
        gestor.decir("dos")

        assert _esperar(lambda: _dichas(motor) == ["uno", "dos"])
    finally:
        gestor.detener()


def test_detener_con_una_frase_en_curso_no_se_cuelga_y_el_hilo_termina_Review_Focus_2():
    liberar = threading.Event()
    motor = MotorFalso(bloquear=liberar)
    gestor = GestorDeVoz(fabrica_motor=lambda: motor)
    gestor.decir("larga")
    assert motor.empezo.wait(3)                    # la frase esta en curso (bloqueada)

    inicio = time.monotonic()
    gestor.detener()
    assert time.monotonic() - inicio < 2.0         # no espera indefinidamente

    liberar.set()                                  # el motor termina su frase
    assert _esperar(lambda: not gestor._hilo.is_alive(), 3.0)


def test_detener_tambien_vacia_lo_pendiente():
    liberar = threading.Event()
    motor = MotorFalso(bloquear=liberar)
    gestor = GestorDeVoz(fabrica_motor=lambda: motor)
    gestor.decir("en curso")
    assert motor.empezo.wait(3)
    gestor.decir("pendiente")

    gestor.detener()
    liberar.set()
    time.sleep(0.2)

    assert _dichas(motor) == ["en curso"]


# ---------------- un motor que se CUELGA (no solo que lanza): hallazgo de la verificacion real ----------------
# En una maquina sin dispositivo de audio, runAndWait() de SAPI no vuelve nunca. Sin un limite, `hablando`
# quedaria en True para siempre (el microfono ignorado) y la cola detenida.

def test_un_motor_colgado_deja_de_contar_como_hablando_pasado_el_limite_de_la_frase(reloj):
    liberar = threading.Event()
    motor = MotorFalso(bloquear=liberar)
    gestor = GestorDeVoz(fabrica_motor=lambda: motor, reloj=reloj)
    try:
        gestor.decir("hola")
        assert motor.empezo.wait(3)
        assert gestor.hablando is True

        reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 1      # 'hola' no puede tardar mas que esto
        assert gestor.hablando is False                        # el microfono vuelve a escuchar
    finally:
        liberar.set()
        gestor.detener()


def test_tras_un_motor_colgado_la_siguiente_frase_se_dice_con_un_hilo_nuevo(reloj):
    liberar = threading.Event()
    colgado, sano = MotorFalso(bloquear=liberar), MotorFalso()
    motores = iter([colgado, sano])
    gestor = GestorDeVoz(fabrica_motor=lambda: next(motores), reloj=reloj)
    try:
        gestor.decir("primera")
        assert colgado.empezo.wait(3)

        reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 1
        gestor.decir("segunda")

        assert _esperar(lambda: _dichas(sano) == ["segunda"])
    finally:
        liberar.set()
        gestor.detener()


def test_el_hilo_viejo_que_vuelve_tarde_no_pisa_el_estado(reloj):
    liberar = threading.Event()
    colgado, sano = MotorFalso(bloquear=liberar), MotorFalso()
    motores = iter([colgado, sano])
    gestor = GestorDeVoz(fabrica_motor=lambda: next(motores), reloj=reloj)
    try:
        gestor.decir("primera")
        assert colgado.empezo.wait(3)
        reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 1
        gestor.decir("segunda")
        assert _esperar(lambda: _dichas(sano) == ["segunda"])
        reloj.t += 5                                        # ya paso la cola de 0,7 s de la segunda
        assert _esperar(lambda: gestor.hablando is False)

        liberar.set()                                       # el motor viejo por fin termina
        time.sleep(0.3)

        assert gestor.hablando is False                     # no vuelve a marcar nada
    finally:
        liberar.set()
        gestor.detener()


def test_el_limite_crece_con_el_largo_del_texto(reloj):
    liberar = threading.Event()
    motor = MotorFalso(bloquear=liberar)
    gestor = GestorDeVoz(fabrica_motor=lambda: motor, reloj=reloj)
    try:
        gestor.decir("x" * 400)                             # ~25 s de voz: no se da por colgado a los 11 s
        assert motor.empezo.wait(3)

        reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 1
        assert gestor.hablando is True
        reloj.t += 60
        assert gestor.hablando is False
    finally:
        liberar.set()
        gestor.detener()


# ---------------- revision final: la ventana de escucha (I1), el motor nuevo (I2) y el tope de hilos (I2) ----------------

def test_hablo_desde_detecta_voz_dentro_de_la_ventana_aunque_ya_no_hable(reloj):
    """listen() solo vuelve 0,8 s DESPUES del ultimo sonido: mirar `hablando` al volver no basta."""
    gestor, _ = _gestor(reloj)
    t0 = reloj.t
    reloj.t += 1
    gestor.decir("hola")
    gestor._hablar_siguiente()
    reloj.t += 5

    assert gestor.hablando is False
    assert gestor.hablo_desde(t0) is True
    assert gestor.hablo_desde(reloj.t) is False          # una ventana que empieza ahora no incluye esa frase


def test_hablo_desde_cuenta_la_cola_de_07_s_y_nunca_habla_es_false(reloj):
    gestor, _ = _gestor(reloj)
    assert gestor.hablo_desde(0.0) is False

    gestor.decir("hola")
    gestor._hablar_siguiente()                            # empieza y termina en t = 100

    assert gestor.hablo_desde(100.5) is True              # dentro de los 0,7 s posteriores
    assert gestor.hablo_desde(100.8) is False


def test_hablo_desde_es_true_mientras_habla(reloj):
    class MotorQueConsulta(MotorFalso):
        def say(self, texto):
            self.visto = (gestor.hablo_desde(reloj.t), gestor.hablo_desde(reloj.t - 3))

    motor = MotorQueConsulta()
    gestor = GestorDeVoz(fabrica_motor=lambda: motor, reloj=reloj, iniciar_hilo=False)
    gestor.decir("hola")

    gestor._hablar_siguiente()

    assert motor.visto == (True, True)


def test_hablo_desde_con_un_motor_colgado_cubre_el_limite_y_luego_deja_de(reloj):
    liberar = threading.Event()
    motor = MotorFalso(bloquear=liberar)
    gestor = GestorDeVoz(fabrica_motor=lambda: motor, reloj=reloj)
    try:
        gestor.decir("hola")
        assert motor.empezo.wait(3)
        reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 50

        assert gestor.hablando is False
        assert gestor.hablo_desde(100.0) is True            # la ventana incluye el tramo en que 'hablaba'
        assert gestor.hablo_desde(reloj.t) is False
    finally:
        liberar.set()
        gestor.detener()


def test_cada_frase_usa_un_motor_propio_no_el_cacheado_de_pyttsx3_Review_Focus_2(monkeypatch):
    """pyttsx3.init() devuelve SIEMPRE el mismo motor mientras alguien lo referencie: tras un cuelgue el hilo nuevo
    recibiria el motor colgado y fallaria en silencio para siempre."""
    pyttsx3 = pytest.importorskip("pyttsx3")
    from app import config
    from app.services import voz_salida
    monkeypatch.setattr(config, "VOZ_RUTA_MODELO", "")     # sin voz Piper: el motor es el de Windows

    a = voz_salida._motor_por_defecto()
    b = voz_salida._motor_por_defecto()

    assert a is not b
    assert isinstance(a, pyttsx3.engine.Engine)


def test_con_la_voz_piper_instalada_el_motor_es_piper_con_respaldo_de_windows(monkeypatch, tmp_path):
    from app import config
    from app.services import voz_piper, voz_salida
    modelo = tmp_path / "voz.onnx"
    modelo.write_bytes(b"x")
    (tmp_path / "voz.onnx.json").write_text("{}")
    monkeypatch.setattr(config, "VOZ_RUTA_MODELO", str(modelo))

    motor = voz_salida._motor_por_defecto()

    assert isinstance(motor, voz_piper.MotorConRespaldo)
    assert isinstance(motor._principal, voz_piper.MotorPiper)


def test_los_hilos_abandonados_estan_acotados(reloj):
    liberar = threading.Event()
    motores = [MotorFalso(bloquear=liberar) for _ in range(GestorDeVoz.MAXIMO_HILOS_ABANDONADOS + 6)]
    it = iter(motores)
    gestor = GestorDeVoz(fabrica_motor=lambda: next(it), reloj=reloj)
    tope = GestorDeVoz.MAXIMO_HILOS_ABANDONADOS
    try:
        for i in range(tope + 4):
            gestor.decir(f"frase {i}")
            esperados = min(i + 1, tope + 1)
            assert _esperar(lambda: sum(m.empezo.is_set() for m in motores) == esperados)
            reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 5

        assert gestor.hilos_abandonados == tope
        assert sum(m.empezo.is_set() for m in motores) == tope + 1       # no se siguen creando hilos
    finally:
        liberar.set()
        gestor.detener()


# ---------------- menores 1B: la cola no se pierde tras un cuelgue aunque no llegue otro decir() ----------------

def test_una_frase_en_cola_tras_un_motor_colgado_se_dice_cuando_alguien_pregunta_si_habla(reloj):
    liberar = threading.Event()
    colgado, sano = MotorFalso(bloquear=liberar), MotorFalso()
    motores = iter([colgado, sano])
    gestor = GestorDeVoz(fabrica_motor=lambda: next(motores), reloj=reloj)
    try:
        gestor.decir("primera")
        assert colgado.empezo.wait(3)
        gestor.decir("segunda")                       # llega con el motor aun dentro de su limite: queda en cola
        reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 5

        assert gestor.hablando is False or gestor.hablando is True      # el microfono la consulta: eso la reanima

        assert _esperar(lambda: _dichas(sano) == ["segunda"])
    finally:
        liberar.set()
        gestor.detener()


def test_sin_cola_consultar_hablando_no_abandona_ningun_hilo(reloj):
    liberar = threading.Event()
    motor = MotorFalso(bloquear=liberar)
    gestor = GestorDeVoz(fabrica_motor=lambda: motor, reloj=reloj)
    try:
        gestor.decir("sola")
        assert motor.empezo.wait(3)
        reloj.t += GestorDeVoz.LIMITE_BASE_FRASE_SEG + 5

        assert gestor.hablando is False
        assert gestor.hilos_abandonados == 0
    finally:
        liberar.set()
        gestor.detener()
