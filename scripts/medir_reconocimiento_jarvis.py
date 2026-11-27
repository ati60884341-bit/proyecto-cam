"""Mide como transcribe el reconocedor REAL de la app (Google, es-PE) frases con "jarvis".
Audio SINTETICO con las voces de Windows (System.Speech): "jarvis" leido en espanol (Helena)
o pronunciado en ingles (Zira) + resto de la frase en espanol (Helena); limpio y con ruido
blanco a SNR 10 y 5 dB. Limite: no es tu voz ni tu microfono; el audio sintetico es mas
limpio y regular que una voz real."""
import os
import subprocess
import tempfile
import wave

import numpy as np
import speech_recognition as sr

CARPETA = tempfile.mkdtemp(prefix="stt_")
PS1 = os.path.join(CARPETA, "tts.ps1")
open(PS1, "w", encoding="utf-8").write("""param($Voz, $Texto, $Ruta)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice($Voz)
$s.SetOutputToWaveFile($Ruta)
$s.Speak($Texto)
$s.Dispose()
""")
HELENA, ZIRA = "Microsoft Helena Desktop", "Microsoft Zira Desktop"
VARIANTES = ("jarvis", "yarvis", "harvis", "jarbis", "yarbis", "jarvi", "charvis", "garvis", "yarvi", "jarvi's",
             "járvis", "yárvis", "hárvis", "jarves", "yarves", "jarbi", "jarvin", "jarvis,")
# (prefijo, resto, palabra_clave_del_resto)
FRASES = [
    ("", "", None),
    ("hola", "acerca la cámara del patio", "acerca"),
    ("", "toma una foto del ingreso", "foto"),
    ("", "sí", "si"),
    ("", "cancela", "cancel"),
    ("", "qué me recomiendas", "recomiend"),
    ("", "sigo atento", "atento"),
    ("oye", "marca esa incidencia como atendida", "atendid"),
]
NOMBRES = {"es(Helena)": (HELENA, "jarvis"), "en(Zira)": (ZIRA, "Jarvis")}


def sintetizar(voz, texto, ruta):
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PS1,
                    "-Voz", voz, "-Texto", texto, "-Ruta", ruta], check=True, timeout=60, capture_output=True)


def leer(ruta):
    with wave.open(ruta, "rb") as w:
        return w.getparams(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def remuestrear(x, de, a):
    if de == a:
        return x
    n = int(len(x) * a / de)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x.astype(np.float64)).astype(np.int16)


def escribir(ruta, datos, tasa):
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tasa)
        w.writeframes(datos.astype(np.int16).tobytes())


def construir(prefijo, nombre_voz, nombre_txt, resto, ruta):
    partes = []
    for voz, texto in ((HELENA, prefijo), (nombre_voz, nombre_txt), (HELENA, resto)):
        if not texto:
            continue
        p = os.path.join(CARPETA, f"p{len(os.listdir(CARPETA))}.wav")
        sintetizar(voz, texto, p)
        partes.append(leer(p))
    tasa = partes[0][0].framerate
    silencio = np.zeros(int(tasa * 0.15), dtype=np.int16)
    audio = np.concatenate([np.concatenate([remuestrear(d, pr.framerate, tasa), silencio]) for pr, d in partes])
    escribir(ruta, audio, tasa)


def con_ruido(ruta, destino, snr_db):
    params, senal = leer(ruta)
    s = senal.astype(np.float64)
    ruido = np.random.default_rng(1).normal(0, np.sqrt(np.mean(s ** 2)) / (10 ** (snr_db / 20)), s.shape)
    escribir(destino, np.clip(s + ruido, -32768, 32767), params.framerate)


def reconocer(ruta):
    r = sr.Recognizer()
    with sr.AudioFile(ruta) as fuente:
        audio = r.record(fuente)
    try:
        res = r.recognize_google(audio, language="es-PE", show_all=True)
    except sr.UnknownValueError:
        return []
    except Exception as exc:
        return [f"ERROR {type(exc).__name__}: {exc}"]
    return [a.get("transcript", "") for a in (res or {}).get("alternative", [])] if res else []


resumen = {}
for etiqueta_nombre, (voz_nombre, txt_nombre) in NOMBRES.items():
    print(f"\n=== 'jarvis' pronunciado: {etiqueta_nombre} ===", flush=True)
    for i, (prefijo, resto, clave) in enumerate(FRASES):
        base = os.path.join(CARPETA, f"f{i}_{etiqueta_nombre[:2]}.wav")
        construir(prefijo, voz_nombre, txt_nombre, resto, base)
        for cond, snr in (("limpio", None), ("SNR10", 10), ("SNR5", 5)):
            ruta = base if snr is None else base.replace(".wav", f"_{cond}.wav")
            if snr:
                con_ruido(base, ruta, snr)
            alt = reconocer(ruta)
            junto = " ".join(alt).lower()
            nombre_ok = any(v in junto for v in VARIANTES)
            resto_ok = True if not clave else (clave in junto.replace("á", "a").replace("í", "i").replace("é", "e"))
            k = (etiqueta_nombre, cond)
            r = resumen.setdefault(k, [0, 0, 0])
            r[0] += nombre_ok
            r[1] += resto_ok
            r[2] += 1
            dicho = f"{prefijo} jarvis {resto}".strip()
            print(f"{cond:6s} nombre={'OK' if nombre_ok else 'XX'} resto={'OK' if resto_ok else 'XX'} "
                  f"dije={dicho!r:50s} oyo={(alt[0] if alt else '(nada)')!r}", flush=True)
print("\nResumen (transcripcion con alguna variante de 'jarvis' / con el resto de la frase):")
for (nom, cond), (a, b, n) in resumen.items():
    print(f"  {nom:11s} {cond:7s} nombre {a}/{n}   resto {b}/{n}")
