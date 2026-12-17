from datetime import datetime

from PySide6.QtCore import QThread, QTimer, Signal

from app.models import incidencia_model


def _ultimos_eventos():
    return incidencia_model.listar(limite=6, excluir_tipos=("Simulacro",))


class _ConsultaEventosThread(QThread):
    """La consulta viaja a la base: en un hilo aparte para no trabar el video (igual que el conteo de Inicio)."""
    listo = Signal(object)

    def __init__(self, listar):
        super().__init__()
        self._listar = listar

    def run(self):
        try:
            self.listo.emit(self._listar())
        except Exception:
            pass  # sin base la tira queda como estaba


class EventosController:
    """Mantiene al dia la tira de eventos recientes del Centro de monitoreo mientras se ve."""

    def __init__(self, view, listar=_ultimos_eventos):
        self.view = view
        self._listar = listar
        self._hilo = None
        self._timer = QTimer()
        self._timer.timeout.connect(self.actualizar)
        self._timer.start(10000)
        QTimer.singleShot(1500, self.actualizar)

    def actualizar(self):
        if not self.view.isVisible() or self._hilo is not None:
            return
        hilo = _ConsultaEventosThread(self._listar)
        hilo.listo.connect(self._eventos_listos)
        hilo.finished.connect(self._liberar_hilo)
        self._hilo = hilo
        hilo.start()

    def _liberar_hilo(self):
        self._hilo = None

    def _eventos_listos(self, eventos):
        self.view.set_eventos(eventos, datetime.now())

    def detener(self):
        self._timer.stop()
        if self._hilo is not None:
            try:
                self._hilo.listo.disconnect(self._eventos_listos)
            except (TypeError, RuntimeError):
                pass
