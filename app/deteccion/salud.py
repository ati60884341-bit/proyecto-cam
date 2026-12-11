"""Cuidado de la instalacion (Fase 2A del radar): volver a encontrar una camara que cambio de IP y vigilar su hora.

Logica pura, sin Qt: la red y los relojes se inyectan para probar sin paquetes reales."""
import re
import time
from typing import Optional

from app.deteccion.escaneo import PUERTOS_BASE, RedReal
from app.deteccion.red import hosts_del_rango

INTERVALO_BUSQUEDA_IP_SEG = 60


def _mac_plana(mac) -> str:
    return re.sub(r"[^0-9A-Fa-f]", "", str(mac or "")).upper()


class LimiteBusqueda:
    """Una busqueda por intervalo y por clave (la camara): el estado `sin_senal` se repite en cada reintento."""

    def __init__(self, intervalo: float = INTERVALO_BUSQUEDA_IP_SEG, reloj=time.monotonic):
        self._intervalo, self._reloj, self._ultima = intervalo, reloj, {}

    def permitir(self, clave) -> bool:
        ahora = self._reloj()
        anterior = self._ultima.get(clave)
        if anterior is not None and ahora - anterior < self._intervalo:
            return False
        self._ultima[clave] = ahora
        return True


def buscar_ip_por_mac(mac: str, rango: str, red=None, cancelar=lambda: False) -> Optional[str]:
    """La IP actual de la camara con esa MAC en `rango` (solo redes privadas), o None. Barre los puertos de video para
    que la tabla ARP del equipo conozca a los hosts y la lee. Lanza RangoNoPermitido antes de tocar la red."""
    hosts = hosts_del_rango(rango)
    red = red or RedReal()
    red.barrer(hosts, list(PUERTOS_BASE), cancelar, lambda *_: None)
    buscada = _mac_plana(mac)
    return next((ip for ip, m in red.tabla_arp().items() if _mac_plana(m) == buscada), None)
