import os
import queue
import time

from PyQt6.QtCore import QThread, pyqtSignal

from app.config import (
    RUTA_MODELO_AMENAZAS, UMBRAL_CONFIANZA_AMENAZA, COOLDOWN_AMENAZA_SEG,
    CLASES_AMENAZA, HILOS_TORCH_AMENAZA,
)

DISPONIBLE = True
try:
    from ultralytics import YOLO
except Exception:
    # no solo ImportError: en Windows, importar torch puede fallar con
    # OSError (falta el runtime de Visual C++, DLL rota, etc.)
    DISPONIBLE = False

FALLOS_SEGUIDOS_PARA_DESACTIVAR = 5


def _filtrar_amenazas(detecciones):
    """Se queda solo con las clases que de verdad cuentan como amenaza
    (ver CLASES_AMENAZA): el dataset trae clases auxiliares como 'person'
    que no deberian disparar una incidencia critica por si solas."""
    return [d for d in detecciones if d["clase"] in CLASES_AMENAZA]


class DetectorAmenazaThread(QThread):
    """Detector de amenazas (armas) por modelo entrenado (QThread aparte, no
    bloquea la UI). Una sola instancia atiende las 4 zonas: cada CamaraThread
    alimenta sus frames via alimentar_frame(zona, frame). Cooldown propio por
    zona para no inundar incidencias/evidencia/Telegram mientras el arma
    sigue en cuadro."""

    amenaza_detectada = pyqtSignal(str, list)       # zona, detecciones (gated por cooldown)
    detecciones_actualizadas = pyqtSignal(str, list)  # zona, detecciones (cada inferencia, para el recuadro en vivo)
    no_disponible = pyqtSignal(str)

    def __init__(self, parent=None, cargador_modelo=None):
        super().__init__(parent)
        self._activo = True
        self._cola = queue.Queue(maxsize=4)
        self._ultimo_disparo = {}
        self._cargador_modelo = cargador_modelo

    def detener(self):
        self._activo = False

    def alimentar_frame(self, zona, frame):
        """Llamado (desde cualquier hilo) con el ultimo frame de cualquier camara."""
        if self._cola.full():
            try:
                self._cola.get_nowait()
            except queue.Empty:
                pass
        try:
            self._cola.put_nowait((zona, frame))
        except queue.Full:
            pass

    def _en_cooldown(self, zona):
        return (time.time() - self._ultimo_disparo.get(zona, 0.0)) < COOLDOWN_AMENAZA_SEG

    def _marcar_disparo(self, zona):
        self._ultimo_disparo[zona] = time.time()

    def _inferir(self, modelo, frame):
        resultado = modelo(frame, conf=UMBRAL_CONFIANZA_AMENAZA, verbose=False)[0]
        return [
            {
                "clase": modelo.names[int(caja.cls)],
                "confianza": float(caja.conf),
                "caja": tuple(int(v) for v in caja.xyxy[0]),
            }
            for caja in resultado.boxes
        ]

    def run(self):
        if not DISPONIBLE:
            self.no_disponible.emit("ultralytics no esta instalado: deteccion de amenazas desactivada.")
            return
        if not os.path.exists(RUTA_MODELO_AMENAZAS):
            self.no_disponible.emit(f"modelo no encontrado en {RUTA_MODELO_AMENAZAS}: deteccion de amenazas desactivada.")
            return

        try:
            import torch
            torch.set_num_threads(HILOS_TORCH_AMENAZA)
        except Exception:
            pass  # no es critico: si falla, sigue con la config por defecto

        try:
            modelo = (self._cargador_modelo or YOLO)(RUTA_MODELO_AMENAZAS)
        except Exception as exc:
            self.no_disponible.emit(f"No se pudo cargar el modelo de amenazas: {exc}")
            return

        fallos_seguidos = 0
        while self._activo:
            try:
                zona, frame = self._cola.get(timeout=0.5)
            except queue.Empty:
                continue

            try:
                detecciones = _filtrar_amenazas(self._inferir(modelo, frame))
            except Exception:
                fallos_seguidos += 1
                if fallos_seguidos >= FALLOS_SEGUIDOS_PARA_DESACTIVAR:
                    self.no_disponible.emit(
                        f"{FALLOS_SEGUIDOS_PARA_DESACTIVAR} fallos de inferencia seguidos: deteccion de amenazas desactivada."
                    )
                    return
                continue
            fallos_seguidos = 0

            self.detecciones_actualizadas.emit(zona, detecciones)

            if detecciones and not self._en_cooldown(zona):
                self._marcar_disparo(zona)
                self.amenaza_detectada.emit(zona, detecciones)
