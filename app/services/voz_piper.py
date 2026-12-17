"""Voz Piper sin espeak-ng: nuestros fonemas (`fonemas_es`) -> ids de la voz -> onnxruntime (MIT) -> audio.

`MotorPiper` imita la parte de pyttsx3 que usa `GestorDeVoz` (setProperty / say / runAndWait / stop), asi el gestor
no cambia: solo se le entrega otro motor. El audio se reproduce con sounddevice."""
import json
import os
import re

import numpy as np

from app.services.fonemas_es import a_fonemas

_CACHE = {}
_FRASES = re.compile(r"[^.!?;]+[.!?;]*")


def ids_de_fonemas(fonemas, mapa):
    """Como Piper: inicio, cada fonema seguido de un relleno, final. Un simbolo que la voz no conoce se omite."""
    ids = list(mapa["^"])
    for f in fonemas:
        if f in mapa:
            ids += mapa[f] + mapa["_"]
    return ids + mapa["$"]


def _cargar(ruta_onnx):
    """Sesion de onnxruntime y configuracion de la voz, una sola vez por modelo."""
    if ruta_onnx not in _CACHE:
        import onnxruntime as ort
        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = 2          # la voz no debe quitarle CPU al video de las camaras
        sesion = ort.InferenceSession(ruta_onnx, opciones, providers=["CPUExecutionProvider"])
        with open(ruta_onnx + ".json", encoding="utf-8") as f:
            _CACHE[ruta_onnx] = (sesion, json.load(f))
    return _CACHE[ruta_onnx]


def _sintetizar_frase(sesion, config, frase, variante, velocidad):
    fonemas = a_fonemas(frase, variante)
    if not fonemas:
        return np.zeros(0, dtype=np.int16)
    ids = np.array([ids_de_fonemas(fonemas, config["phoneme_id_map"])], dtype=np.int64)
    ajustes = config["inference"]
    escalas = np.array([ajustes["noise_scale"], ajustes["length_scale"] / velocidad, ajustes["noise_w"]],
                       dtype=np.float32)
    audio = sesion.run(None, {"input": ids, "input_lengths": np.array([ids.shape[1]], dtype=np.int64),
                              "scales": escalas})[0].squeeze()
    return (audio * (32767 / max(0.01, float(np.abs(audio).max())))).astype(np.int16)


def sintetizar(ruta_onnx, texto, variante="mx", velocidad=1.0):
    """Devuelve (audio int16, frecuencia). Frase a frase: asi no se alarga el modelo con textos largos."""
    sesion, config = _cargar(ruta_onnx)
    trozos = [_sintetizar_frase(sesion, config, f, variante, velocidad) for f in _FRASES.findall(texto)]
    trozos = [t for t in trozos if len(t)]
    audio = np.concatenate(trozos) if trozos else np.zeros(0, dtype=np.int16)
    return audio, config["audio"]["sample_rate"]


def _reproducir(audio, tasa):
    import sounddevice as sd
    sd.play(audio, tasa)
    sd.wait()


class MotorPiper:
    def __init__(self, ruta_onnx, variante="mx", velocidad=1.0, reproducir=None):
        self._ruta = ruta_onnx
        self._variante = variante
        self._velocidad = velocidad
        self._reproducir = reproducir or _reproducir
        self._texto = ""

    def setProperty(self, nombre, valor):
        pass                                        # el ritmo lo fija `velocidad`, no el `rate` de SAPI

    def say(self, texto):
        self._texto = texto

    def runAndWait(self):
        audio, tasa = sintetizar(self._ruta, self._texto, self._variante, self._velocidad)
        if len(audio):
            self._reproducir(audio, tasa)

    def stop(self):
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass


class MotorConRespaldo:
    """Habla con `principal`; si falla (modelo danado, sin audio), repite la frase con el motor de respaldo."""

    def __init__(self, principal, fabrica_respaldo):
        self._principal = principal
        self._fabrica_respaldo = fabrica_respaldo
        self._texto = ""

    def setProperty(self, nombre, valor):
        self._principal.setProperty(nombre, valor)

    def say(self, texto):
        self._texto = texto
        self._principal.say(texto)

    def runAndWait(self):
        try:
            self._principal.runAndWait()
        except Exception:
            respaldo = self._fabrica_respaldo()
            respaldo.say(self._texto)
            respaldo.runAndWait()

    def stop(self):
        self._principal.stop()


def hay_voz(ruta_onnx):
    return bool(ruta_onnx) and os.path.exists(ruta_onnx) and os.path.exists(ruta_onnx + ".json")
