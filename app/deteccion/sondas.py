"""Sondas de red del radar: tabla ARP, barrido de puertos TCP y banners HTTP/RTSP.

Ninguna sonda envia credenciales: solo pide lo que cualquier equipo responde sin autenticacion. Todo lo recibido es
hostil: se lee un maximo de bytes y los textos se recortan y limpian."""
import re
import socket
import ssl
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from app.deteccion.modelos import limpiar_texto

MAXIMO_LECTURA = 8192
PUERTOS_TLS = (443, 8443)

_FILA_ARP = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})")
_ESTADO = re.compile(r"^(?:HTTP|RTSP)/\d(?:\.\d)?\s+(\d{3})\b")
_TITULO = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def parsear_arp(texto) -> dict:
    """{ip: MAC} de la salida de `arp -a` (ingles o espanol); solo equipos unicast reales."""
    if not isinstance(texto, str):
        return {}
    resultado = {}
    for ip, mac in _FILA_ARP.findall(texto):
        mac = mac.replace("-", ":").upper()
        primer_octeto = int(ip.split(".")[0])
        if primer_octeto >= 224 or mac == "FF:FF:FF:FF:FF:FF" or mac == "00:00:00:00:00:00" \
                or mac.startswith("01:00:5E"):
            continue
        resultado[ip] = mac
    return resultado


def leer_tabla_arp(ejecutar=subprocess.run) -> dict:
    try:
        r = ejecutar(["arp", "-a"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        return parsear_arp(r.stdout)
    except Exception:
        return {}


def _conectar_tcp(ip: str, puerto: int, timeout: float) -> bool:
    try:
        with socket.create_connection((ip, puerto), timeout=timeout):
            return True
    except OSError:
        return False


def barrer_puertos(hosts, puertos, conectar=None, concurrencia: int = 64, timeout: float = 0.4,
                   cancelar=lambda: False, progreso=None) -> dict:
    """{ip: [puertos abiertos ordenados]} solo de los hosts con algun puerto abierto. `cancelar()` detiene el barrido (se
    devuelve lo ya hecho); `progreso(hechos, total)` se llama a medida que terminan las pruebas."""
    conectar = conectar or _conectar_tcp

    def probar(ip, puerto):
        if cancelar():
            return ip, puerto, False
        try:
            return ip, puerto, bool(conectar(ip, puerto, timeout))
        except Exception:
            return ip, puerto, False

    pruebas = [(ip, p) for ip in hosts for p in puertos]
    abiertos, hechos = {}, 0
    with ThreadPoolExecutor(max_workers=max(1, concurrencia)) as pool:
        futuros = [pool.submit(probar, ip, p) for ip, p in pruebas]
        for futuro in as_completed(futuros):
            ip, puerto, abierto = futuro.result()
            hechos += 1
            if abierto:
                abiertos.setdefault(ip, []).append(puerto)
            if progreso:
                progreso(hechos, len(pruebas))
    return {ip: sorted(p) for ip, p in abiertos.items()}


class _Conexion:
    def __init__(self, sock):
        self._sock = sock

    def sendall(self, datos):
        self._sock.sendall(datos)

    def recv(self, n):
        return self._sock.recv(n)

    def close(self):
        self._sock.close()


def _abrir(ip: str, puerto: int, timeout: float, tls: bool = False):
    sock = socket.create_connection((ip, puerto), timeout=timeout)
    if tls:
        contexto = ssl.create_default_context()
        contexto.check_hostname = False
        contexto.verify_mode = ssl.CERT_NONE         # los equipos de video traen certificados propios
        sock = contexto.wrap_socket(sock, server_hostname=ip)
    sock.settimeout(timeout)
    return _Conexion(sock)


def _intercambiar(ip, puerto, solicitud: bytes, abrir, timeout, tls=False) -> Optional[str]:
    """Envia la solicitud y lee a lo sumo MAXIMO_LECTURA bytes; None si no hay conexion."""
    conexion = None
    try:
        conexion = abrir(ip, puerto, timeout, tls=tls)
        conexion.sendall(solicitud)
        recibido = b""
        while len(recibido) < MAXIMO_LECTURA:
            trozo = conexion.recv(4096)
            if not trozo:
                break
            recibido += trozo
        return recibido[:MAXIMO_LECTURA].decode("utf-8", errors="replace")
    except (OSError, ssl.SSLError):
        return None
    finally:
        if conexion is not None:
            try:
                conexion.close()
            except OSError:
                pass


def _cabeceras(texto: str) -> dict:
    cabeceras = {}
    for linea in texto.split("\r\n\r\n", 1)[0].split("\r\n")[1:]:
        nombre, separador, valor = linea.partition(":")
        if separador:
            cabeceras.setdefault(nombre.strip().lower(), valor.strip())
    return cabeceras


def leer_banner_http(ip: str, puerto: int, abrir=None, timeout: float = 2.0) -> Optional[dict]:
    """{"codigo","server","titulo","www_authenticate"} de un GET / sin credenciales, o None si no es HTTP."""
    solicitud = f"GET / HTTP/1.0\r\nHost: {ip}\r\nUser-Agent: CAM-Radar\r\nConnection: close\r\n\r\n".encode()
    texto = _intercambiar(ip, puerto, solicitud, abrir or _abrir, timeout, tls=puerto in PUERTOS_TLS)
    if not texto:
        return None
    estado = _ESTADO.match(texto)
    if not estado or not texto.startswith("HTTP/"):
        return None
    cabeceras = _cabeceras(texto)
    titulo = _TITULO.search(texto)
    return {"codigo": int(estado.group(1)), "server": limpiar_texto(cabeceras.get("server")),
            "titulo": limpiar_texto(titulo.group(1)) if titulo else "",
            "www_authenticate": limpiar_texto(cabeceras.get("www-authenticate"))}


def leer_banner_rtsp(ip: str, puerto: int, abrir=None, timeout: float = 2.0) -> Optional[dict]:
    """{"codigo","server","sin_clave"} de un DESCRIBE sin credenciales. `sin_clave` = el equipo entrego video sin pedir
    clave (un hallazgo de seguridad)."""
    solicitud = (f"DESCRIBE rtsp://{ip}:{puerto}/ RTSP/1.0\r\nCSeq: 1\r\nAccept: application/sdp\r\n"
                 "User-Agent: CAM-Radar\r\n\r\n").encode()
    texto = _intercambiar(ip, puerto, solicitud, abrir or _abrir, timeout)
    if not texto or not texto.startswith("RTSP/"):
        return None
    estado = _ESTADO.match(texto)
    if not estado:
        return None
    codigo = int(estado.group(1))
    return {"codigo": codigo, "server": limpiar_texto(_cabeceras(texto).get("server")), "sin_clave": codigo == 200}
