"""Guardas de red del radar: SOLO redes privadas y como maximo una /22. Se validan ANTES de abrir un solo socket."""
import ipaddress
import socket
from typing import Optional

_PRIVADAS = (ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("172.16.0.0/12"),
             ipaddress.ip_network("192.168.0.0/16"))
PREFIJO_MINIMO = 22          # 1022 hosts como maximo


class RangoNoPermitido(ValueError):
    """El rango pedido no es una red privada permitida (o no es un rango)."""


def es_privada(ip) -> bool:
    """True solo para una IPv4 unicast de las redes privadas (no loopback, link-local, multicast ni 0.0.0.0)."""
    try:
        direccion = ipaddress.ip_address(str(ip).strip())
    except ValueError:
        return False
    if direccion.version != 4 or direccion.is_loopback or direccion.is_link_local or direccion.is_multicast \
            or direccion.is_unspecified:
        return False
    return any(direccion in red for red in _PRIVADAS)


def hosts_del_rango(texto, prefijo_minimo: int = PREFIJO_MINIMO) -> list:
    """Los hosts de un rango ('192.168.1.0/24') o de una IP suelta. Lanza RangoNoPermitido si no es privado, si es mas
    grande que /prefijo_minimo o si no se entiende (nunca adivina)."""
    if not isinstance(texto, str) or not texto.strip():
        raise RangoNoPermitido("Escribe un rango, por ejemplo 192.168.1.0/24.")
    try:
        red = ipaddress.ip_network(texto.strip(), strict=False)
    except ValueError:
        raise RangoNoPermitido("El rango no se entiende. Usa el formato 192.168.1.0/24.") from None
    if red.version != 4 or not es_privada(red.network_address) or not any(red.subnet_of(p) for p in _PRIVADAS):
        raise RangoNoPermitido("Solo se escanean redes privadas (10.x, 172.16-31.x, 192.168.x).")
    if red.prefixlen < prefijo_minimo:
        raise RangoNoPermitido(f"El rango es demasiado grande: usa /{prefijo_minimo} o mas pequeno.")
    return [str(h) for h in red.hosts()] if red.prefixlen < 32 else [str(red.network_address)]


def ip_local(abrir_socket=socket.socket) -> Optional[str]:
    """La IP de este equipo en la red. Un `connect` UDP elige la interfaz sin enviar ningun paquete."""
    try:
        with abrir_socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return None


def rango_local(ip: Optional[str] = None) -> Optional[str]:
    """La /24 de la IP local (o de `ip`); None si no hay red o no es privada."""
    ip = ip or ip_local()
    if not ip or not es_privada(ip):
        return None
    return str(ipaddress.ip_network(f"{ip}/24", strict=False))
