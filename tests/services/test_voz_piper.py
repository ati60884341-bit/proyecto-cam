"""Motor de voz Piper propio: fonemas -> ids -> onnxruntime -> audio. Sin red y sin modelo real (sesion falsa)."""
import numpy as np

from app.services import voz_piper

MAPA = {"^": [1], "$": [2], "_": [0], " ": [3], "a": [14], "b": [15], "ˈ": [120]}
CONFIG = {"audio": {"sample_rate": 22050}, "phoneme_id_map": MAPA, "inference": {"noise_scale": 0.5, "length_scale": 1.0,
                                                                       "noise_w": 0.3}}


class SesionFalsa:
    def __init__(self):
        self.llamadas = []

    def run(self, _salidas, entradas):
        self.llamadas.append(entradas)
        return [np.full((1, 1, 1, 100), 0.25, dtype=np.float32)]


def _con_modelo_falso(monkeypatch):
    sesion = SesionFalsa()
    monkeypatch.setattr(voz_piper, "_cargar", lambda ruta: (sesion, CONFIG))
    return sesion


def test_ids_de_fonemas_pone_inicio_final_y_relleno_entre_fonemas():
    assert voz_piper.ids_de_fonemas("ab", MAPA) == [1, 14, 0, 15, 0, 2]


def test_ids_de_fonemas_ignora_simbolos_que_la_voz_no_conoce():
    assert voz_piper.ids_de_fonemas("a@b", MAPA) == [1, 14, 0, 15, 0, 2]


def test_sintetizar_le_pasa_al_modelo_los_ids_y_las_escalas_de_la_voz(monkeypatch):
    sesion = _con_modelo_falso(monkeypatch)
    audio, tasa = voz_piper.sintetizar("ruta.onnx", "aba", variante="mx")
    entradas = sesion.llamadas[0]
    assert entradas["input"].dtype == np.int64 and entradas["input"].shape[0] == 1
    assert list(entradas["input_lengths"]) == [entradas["input"].shape[1]]
    assert list(entradas["scales"]) == [np.float32(0.5), np.float32(1.0), np.float32(0.3)]
    assert tasa == 22050 and audio.dtype == np.int16
    assert int(np.abs(audio).max()) == 32767          # normalizado al maximo, como hace Piper


def test_una_velocidad_mayor_acorta_la_frase(monkeypatch):
    sesion = _con_modelo_falso(monkeypatch)
    voz_piper.sintetizar("ruta.onnx", "aba", velocidad=1.25)
    assert abs(sesion.llamadas[0]["scales"][1] - 0.8) < 1e-6


def test_texto_sin_nada_que_decir_no_llama_al_modelo(monkeypatch):
    sesion = _con_modelo_falso(monkeypatch)
    audio, _ = voz_piper.sintetizar("ruta.onnx", "   ")
    assert len(audio) == 0 and sesion.llamadas == []


def test_el_motor_tiene_la_interfaz_de_pyttsx3_que_usa_el_gestor_de_voz(monkeypatch):
    _con_modelo_falso(monkeypatch)
    sonado = []
    motor = voz_piper.MotorPiper("ruta.onnx", reproducir=lambda audio, tasa: sonado.append((len(audio), tasa)))
    motor.setProperty("rate", 175)           # el gestor lo manda; Piper lo ignora
    motor.say("aba")
    assert sonado == []                       # say() solo encola, como pyttsx3
    motor.runAndWait()
    assert len(sonado) == 1 and sonado[0][1] == 22050
    motor.stop()


class _Motor:
    def __init__(self, falla=False):
        self.falla, self.dicho, self.hablo = falla, None, False

    def setProperty(self, *_):
        pass

    def say(self, texto):
        self.dicho = texto

    def runAndWait(self):
        if self.falla:
            raise RuntimeError("sin audio")
        self.hablo = True

    def stop(self):
        pass


def test_si_piper_falla_habla_el_respaldo_con_la_misma_frase():
    respaldo = _Motor()
    motor = voz_piper.MotorConRespaldo(_Motor(falla=True), lambda: respaldo)
    motor.say("buenas noches")
    motor.runAndWait()
    assert respaldo.dicho == "buenas noches" and respaldo.hablo


def test_si_piper_funciona_no_se_crea_el_respaldo():
    def no_debe_crearse():
        raise AssertionError("respaldo creado sin necesidad")
    motor = voz_piper.MotorConRespaldo(_Motor(), no_debe_crearse)
    motor.say("hola")
    motor.runAndWait()
