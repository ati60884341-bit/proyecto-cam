import os
import queue
import time

from PyQt6.QtCore import QThread, pyqtSignal

from app.config import RUTA_MODELO_AMENAZAS, UMBRAL_CONFIANZA_AMENAZA, COOLDOWN_AMENAZA_SEG

DISPONIBLE = True
try:
    from ultralytics import YOLO
except ImportError:
    DISPONIBLE = False


class DetectorAmenazaThread(QThread):
    """Detector de amenazas (armas) por modelo entrenado (QThread aparte, no
    bloquea la UI). Una sola instancia atiende las 4 zonas: cada CamaraThread
    alimenta sus frames via alimentar_frame(zona, frame). Cooldown propio por
    zona para no inundar incidencias/evidencia/Telegram mientras el arma
    sigue en cuadro."""

    amenaza_detectada = pyqtSignal(str, list)  # zona, detecciones
    no_disponible = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._activo = True
        self._cola = queue.Queue(maxsize=4)
        self._ultimo_disparo = {}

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

    def run(self):
        if not DISPONIBLE:
            self.no_disponible.emit("ultralytics no esta instalado: deteccion de amenazas desactivada.")
            return
        if not os.path.exists(RUTA_MODELO_AMENAZAS):
            self.no_disponible.emit(f"modelo no encontrado en {RUTA_MODELO_AMENAZAS}: deteccion de amenazas desactivada.")
            return

        try:
            modelo = YOLO(RUTA_MODELO_AMENAZAS)
        except Exception as exc:
            self.no_disponible.emit(f"No se pudo cargar el modelo de amenazas: {exc}")
            return

        while self._activo:
            try:
                zona, frame = self._cola.get(timeout=0.5)
            except queue.Empty:
                continue

            resultado = modelo(frame, conf=UMBRAL_CONFIANZA_AMENAZA, verbose=False)[0]
            detecciones = [
                {
                    "clase": modelo.names[int(caja.cls)],
                    "confianza": float(caja.conf),
                    "caja": tuple(int(v) for v in caja.xyxy[0]),
                }
                for caja in resultado.boxes
            ]

            if detecciones and not self._en_cooldown(zona):
                self._marcar_disparo(zona)
                self.amenaza_detectada.emit(zona, detecciones)
