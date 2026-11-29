"""Mide como transcribe el reconocedor REAL de la app (Google, es-PE) frases con "jarvis".
Audio SINTETICO con las voces de Windows (System.Speech, ver scripts/audio_sintetico.py): "jarvis" leido en
espanol (Helena) o pronunciado en ingles (Zira) + resto de la frase en espanol (Helena); limpio y con ruido
blanco a SNR 10 y 5 dB. Limite: no es tu voz ni tu microfono; el audio sintetico es mas limpio y regular que una
voz real. Para medir lo que Jarvis EJECUTA de extremo a extremo: scripts/evaluar_jarvis_audio.py."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import speech_recognition as sr  # noqa: E402

from scripts import audio_sintetico as audio  # noqa: E402

HELENA, ZIRA = audio.HELENA, audio.ZIRA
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


def construir(carpeta, prefijo, nombre_voz, nombre_txt, resto, ruta):
    partes = []
    for voz, texto in ((HELENA, prefijo), (nombre_voz, nombre_txt), (HELENA, resto)):
        if not texto:
            continue
        p = os.path.join(carpeta, f"p{len(os.listdir(carpeta))}.wav")
        audio.sintetizar(voz, texto, p)
        partes.append(audio.leer(p))
    tasa = partes[0][0].framerate
    silencio = audio.np.zeros(int(tasa * 0.15), dtype=audio.np.int16)
    muestras = audio.np.concatenate([audio.np.concatenate([audio.remuestrear(d, pr.framerate, tasa), silencio])
                                     for pr, d in partes])
    audio.escribir(ruta, muestras, tasa)


def con_ruido_a_archivo(ruta, destino, snr_db):
    params, senal = audio.leer(ruta)
    audio.escribir(destino, audio.mezclar_ruido(senal, snr_db, semilla=1), params.framerate)


def reconocer(ruta):
    r = sr.Recognizer()
    with sr.AudioFile(ruta) as fuente:
        grabacion = r.record(fuente)
    try:
        res = r.recognize_google(grabacion, language="es-PE", show_all=True)
    except sr.UnknownValueError:
        return []
    except Exception as exc:
        return [f"ERROR {type(exc).__name__}: {exc}"]
    return [a.get("transcript", "") for a in (res or {}).get("alternative", [])] if res else []


def main():
    carpeta = tempfile.mkdtemp(prefix="stt_")
    resumen = {}
    for etiqueta_nombre, (voz_nombre, txt_nombre) in NOMBRES.items():
        print(f"\n=== 'jarvis' pronunciado: {etiqueta_nombre} ===", flush=True)
        for i, (prefijo, resto, clave) in enumerate(FRASES):
            base = os.path.join(carpeta, f"f{i}_{etiqueta_nombre[:2]}.wav")
            construir(carpeta, prefijo, voz_nombre, txt_nombre, resto, base)
            for cond, snr in (("limpio", None), ("SNR10", 10), ("SNR5", 5)):
                ruta = base if snr is None else base.replace(".wav", f"_{cond}.wav")
                if snr:
                    con_ruido_a_archivo(base, ruta, snr)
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


if __name__ == "__main__":
    main()
