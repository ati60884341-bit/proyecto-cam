"""Hilos del cuidado local de la instalacion (Fase 2A del radar): buscar la nueva IP de una camara."""
from PySide6.QtCore import QThread, Signal

from app.deteccion import salud


class BusquedaIpThread(QThread):
    """Busca por MAC la IP actual de una camara que dejo de responder. Solo redes privadas; cancelable."""

    encontrada = Signal(str, str)           # (zona, ip nueva)

    def __init__(self, zona, mac, rango, buscar=None, parent=None):
        super().__init__(parent)
        self.zona, self.mac, self.rango = zona, mac, rango
        self._buscar = buscar
        self._cancelado = False

    def cancelar(self):
        self._cancelado = True

    def run(self):
        buscar = self._buscar or salud.buscar_ip_por_mac
        try:
            ip = buscar(self.mac, self.rango, cancelar=lambda: self._cancelado)
        except Exception:
            return                          # sin red o rango no permitido: no hay nada que reconectar
        if ip:
            self.encontrada.emit(self.zona, ip)
