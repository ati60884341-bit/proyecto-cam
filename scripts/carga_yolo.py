"""Reproduce la carga del detector de amenazas de la app, para medir otras cosas (p. ej. la
latencia del LLM) mientras corre: el MISMO modelo, torch con HILOS_TORCH_AMENAZA hilos y una
inferencia continua (el detector real siempre tiene un frame esperando porque lo alimentan 4
camaras), mas 4 hilos que simulan la captura y el procesado de frames (cv2). Imprime
inferencias/s cada 5 s. Camaras SIMULADAS: la app real suma ademas la UI de Qt y el decodificado
RTSP real, asi que la carga real es mayor que esta.

Uso: python scripts/carga_yolo.py   (Ctrl+C para detener)"""
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.config import HILOS_TORCH_AMENAZA, RUTA_MODELO_AMENAZAS, UMBRAL_CONFIANZA_AMENAZA  # noqa: E402

import torch  # noqa: E402
from ultralytics import YOLO  # noqa: E402


def main():
    torch.set_num_threads(HILOS_TORCH_AMENAZA)
    modelo = YOLO(RUTA_MODELO_AMENAZAS)
    rng = np.random.default_rng(0)
    frame = rng.integers(0, 255, (480, 640, 3), dtype=np.uint8)
    modelo(frame, conf=UMBRAL_CONFIANZA_AMENAZA, verbose=False)  # calentamiento
    parar = threading.Event()

    def camara_simulada():
        """~15 fps de redimensionar/convertir un frame, como un CamaraThread."""
        img = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
        while not parar.is_set():
            cv2.cvtColor(cv2.resize(img, (640, 480)), cv2.COLOR_BGR2RGB)
            time.sleep(1 / 15)

    for _ in range(4):
        threading.Thread(target=camara_simulada, daemon=True).start()

    print("LISTO", flush=True)
    n, t0 = 0, time.time()
    while True:
        modelo(frame, conf=UMBRAL_CONFIANZA_AMENAZA, verbose=False)
        n += 1
        if time.time() - t0 >= 5:
            print(f"inferencias/s: {n / (time.time() - t0):.1f}", flush=True)
            n, t0 = 0, time.time()


if __name__ == "__main__":
    main()
