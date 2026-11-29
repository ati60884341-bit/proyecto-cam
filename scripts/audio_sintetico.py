"""Audio SINTETICO para medir el reconocimiento de voz: sintetiza con las voces de Windows (System.Speech) a un
archivo WAV, lee y escribe WAV, remuestrea y mezcla ruido blanco a un SNR pedido.

Limite (se declara en todo reporte que lo use): no es la voz ni el microfono del usuario; el audio sintetico es mas
limpio y regular que una voz real. Solo `sintetizar` necesita Windows; el resto es puro (numpy y wave)."""
import os
import subprocess
import tempfile
import wave

import numpy as np

HELENA = "Microsoft Helena Desktop"
ZIRA = "Microsoft Zira Desktop"
_PS1 = None


def _script_de_sintesis():
    """El .ps1 que lee un texto con una voz y lo guarda en un WAV (se crea una vez por proceso)."""
    global _PS1
    if _PS1 is None or not os.path.exists(_PS1):
        carpeta = tempfile.mkdtemp(prefix="stt_ps_")
        _PS1 = os.path.join(carpeta, "tts.ps1")
        with open(_PS1, "w", encoding="utf-8") as f:
            f.write("param($Voz, $Texto, $Ruta)\n"
                    "Add-Type -AssemblyName System.Speech\n"
                    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
                    "$s.SelectVoice($Voz)\n"
                    "$s.SetOutputToWaveFile($Ruta)\n"
                    "$s.Speak($Texto)\n"
                    "$s.Dispose()\n")
    return _PS1


def sintetizar(voz, texto, ruta):
    """Escribe en `ruta` (WAV) el `texto` dicho con la `voz` de Windows. Solo Windows; lanza si la voz no existe."""
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", _script_de_sintesis(),
                    "-Voz", voz, "-Texto", texto, "-Ruta", ruta], check=True, timeout=60, capture_output=True)


def leer(ruta):
    """(parametros, muestras int16) de un WAV mono de 16 bits."""
    with wave.open(ruta, "rb") as w:
        return w.getparams(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def escribir(ruta, datos, tasa):
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tasa)
        w.writeframes(np.asarray(datos).astype(np.int16).tobytes())


def remuestrear(x, de, a):
    """Interpolacion lineal de `de` Hz a `a` Hz (suficiente para unir voces de distinta tasa)."""
    if de == a:
        return x
    n = int(len(x) * a / de)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x.astype(np.float64)).astype(np.int16)


def mezclar_ruido(senal, snr_db, semilla):
    """`senal` + ruido blanco gaussiano con la potencia justa para el SNR pedido (en dB). Pura y determinista: la misma
    `semilla` da el mismo ruido, y el ruido se escala para que el SNR real sea el pedido (no uno aproximado)."""
    s = np.asarray(senal, dtype=np.float64)
    ruido = np.random.default_rng(semilla).normal(0.0, 1.0, s.shape)
    potencia_senal = float(np.mean(s ** 2))
    potencia_ruido = float(np.mean(ruido ** 2))
    if potencia_senal == 0.0 or potencia_ruido == 0.0:
        return s.astype(np.int16)
    ruido *= np.sqrt(potencia_senal / (10 ** (snr_db / 10)) / potencia_ruido)
    return np.clip(np.rint(s + ruido), -32768, 32767).astype(np.int16)
