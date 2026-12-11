"""Cuidado de la instalacion (Fase 2A del radar): volver a encontrar una camara que cambio de IP y vigilar su hora.

Logica pura, sin Qt: la red y los relojes se inyectan para probar sin paquetes reales."""
import re
import socket
import time
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

from app.deteccion import perfil_onvif
from app.deteccion.escaneo import PUERTOS_BASE, RedReal
from app.deteccion.red import hosts_del_rango

INTERVALO_BUSQUEDA_IP_SEG = 60
UMBRAL_HORA_SEG = 5.0
SERVIDOR_NTP = "pool.ntp.org"
_NTP_1900_A_1970 = 2_208_988_800


class ErrorHora(Exception):
    """No se pudo leer o corregir la hora de la camara (el mensaje nunca lleva la clave)."""


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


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


def consultar_sntp(servidor: str = SERVIDOR_NTP, timeout: float = 2.0, fabrica_socket=socket.socket) -> Optional[datetime]:
    """Hora UTC (sin tzinfo) de un servidor NTP por SNTP, o None ante cualquier fallo. Solo envia el paquete estandar."""
    conexion = None
    try:
        conexion = fabrica_socket(socket.AF_INET, socket.SOCK_DGRAM)
        conexion.settimeout(timeout)
        conexion.sendto(bytes([0x1B]) + bytes(47), (servidor, 123))
        datos, _ = conexion.recvfrom(512)
        if len(datos) < 48:
            return None
        segundos = int.from_bytes(datos[40:44], "big")
        return datetime(1970, 1, 1) + timedelta(seconds=segundos - _NTP_1900_A_1970)
    except Exception:
        return None
    finally:
        if conexion is not None:
            conexion.close()


def hora_de_referencia(sntp=consultar_sntp, reloj=_ahora_utc):
    """(hora_utc, fuente, reloj_equipo_desviado): internet si SNTP responde; si no, el reloj del equipo (tercer valor None)."""
    internet = sntp()
    if internet is None:
        return reloj(), "equipo", None
    return internet, "internet", abs((reloj() - internet).total_seconds()) > UMBRAL_HORA_SEG


def _estado_hora(hora_camara, referencia, fuente, equipo_desviado) -> dict:
    diferencia = (hora_camara - referencia).total_seconds()
    return {"hora_camara_utc": hora_camara.isoformat(), "referencia_utc": referencia.isoformat(), "fuente": fuente,
            "diferencia_seg": diferencia, "desviada": abs(diferencia) > UMBRAL_HORA_SEG,
            "reloj_equipo_desviado": equipo_desviado}


def _con_cliente(ip, puerto, usuario, clave, cliente_fabrica, accion):
    try:
        return accion((cliente_fabrica or perfil_onvif.ClienteOnvifReal)(ip, puerto, usuario, clave))
    except Exception as error:
        raise ErrorHora(perfil_onvif._sin_clave(str(error), clave)) from None


def revisar_hora_camara(ip, puerto, usuario, clave, cliente_fabrica=None, sntp=consultar_sntp, reloj=_ahora_utc) -> dict:
    """Compara la hora de la camara (ONVIF) con la referencia. Nunca modifica nada."""
    referencia, fuente, equipo_desviado = hora_de_referencia(sntp, reloj)
    hora = _con_cliente(ip, puerto, usuario, clave, cliente_fabrica, lambda c: c.fecha_hora())
    return _estado_hora(hora, referencia, fuente, equipo_desviado)


def corregir_hora_camara(ip, puerto, usuario, clave, cliente_fabrica=None, sntp=consultar_sntp, reloj=_ahora_utc) -> dict:
    """Fija la hora de la camara con la de internet. Sin internet no hay referencia verificada: no toca la camara."""
    referencia, fuente, equipo_desviado = hora_de_referencia(sntp, reloj)
    if fuente != "internet":
        raise ErrorHora("Sin internet no hay una hora de referencia verificada: corrija la hora de la camara a mano.")
    _con_cliente(ip, puerto, usuario, clave, cliente_fabrica, lambda c: c.fijar_hora(referencia))
    return _estado_hora(referencia, referencia, fuente, equipo_desviado)


def url_con_nueva_ip(url: str, ip: str) -> str:
    """La misma URL de la camara apuntando a `ip`: conserva usuario, clave, puerto y ruta (a diferencia de
    `perfil_onvif._con_host`, que descarta las credenciales a proposito)."""
    partes = urlparse(url)
    usuario = partes.netloc.rpartition("@")[0]
    netloc = (usuario + "@" if usuario else "") + ip + (f":{partes.port}" if partes.port else "")
    return partes._replace(netloc=netloc).geturl()
