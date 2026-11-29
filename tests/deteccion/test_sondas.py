"""Radar, Tarea 4: ARP, barrido TCP y banners HTTP/RTSP. Ninguna sonda envia credenciales."""
import threading
import time

import pytest

from app.deteccion import sondas

ARP_EN = """
Interface: 192.168.1.20 --- 0x4
  Internet Address      Physical Address      Type
  192.168.1.1           a4-14-37-aa-bb-cc     dynamic
  192.168.1.10          3c-e3-6b-00-11-22     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
  239.255.255.250       01-00-5e-7f-ff-fa     static
  255.255.255.255       ff-ff-ff-ff-ff-ff     static
"""

ARP_ES = """
Interfaz: 10.0.0.5 --- 0x7
  Dirección de Internet          Dirección física      Tipo
  10.0.0.1              00-11-22-33-44-55     dinámico
  10.0.0.255            ff-ff-ff-ff-ff-ff     estático
"""


def test_arp_en_ingles_solo_trae_los_equipos_unicast_reales():
    assert sondas.parsear_arp(ARP_EN) == {"192.168.1.1": "A4:14:37:AA:BB:CC", "192.168.1.10": "3C:E3:6B:00:11:22"}


def test_arp_en_espanol():
    assert sondas.parsear_arp(ARP_ES) == {"10.0.0.1": "00:11:22:33:44:55"}


@pytest.mark.parametrize("texto", ["", None, "basura sin tabla", "No ARP Entries Found.", 5])
def test_arp_vacio_o_basura_da_diccionario_vacio(texto):
    assert sondas.parsear_arp(texto) == {}


def test_leer_tabla_arp_atrapa_cualquier_error():
    def falla(*a, **k):
        raise FileNotFoundError("arp")

    assert sondas.leer_tabla_arp(falla) == {}


def test_leer_tabla_arp_corre_arp_a_y_parsea_la_salida():
    llamadas = []

    class Resultado:
        stdout = ARP_EN

    def ejecutar(comando, **k):
        llamadas.append(comando)
        return Resultado()

    assert sondas.leer_tabla_arp(ejecutar) == {"192.168.1.1": "A4:14:37:AA:BB:CC", "192.168.1.10": "3C:E3:6B:00:11:22"}
    assert llamadas == [["arp", "-a"]]


# ---------------- barrido ----------------

def test_barrer_devuelve_solo_los_puertos_abiertos_ordenados():
    abiertos = {("192.168.1.10", 554), ("192.168.1.10", 80), ("192.168.1.11", 37777)}

    r = sondas.barrer_puertos(["192.168.1.10", "192.168.1.11", "192.168.1.12"], [554, 80, 37777],
                              conectar=lambda ip, p, t: (ip, p) in abiertos)

    assert r == {"192.168.1.10": [80, 554], "192.168.1.11": [37777]}


def test_barrer_nunca_supera_la_concurrencia_pedida():
    activos, maximo, candado = [0], [0], threading.Lock()

    def conectar(ip, puerto, timeout):
        with candado:
            activos[0] += 1
            maximo[0] = max(maximo[0], activos[0])
        time.sleep(0.005)
        with candado:
            activos[0] -= 1
        return False

    sondas.barrer_puertos([f"10.0.0.{i}" for i in range(1, 21)], [80, 554], conectar=conectar, concurrencia=4)

    assert 1 <= maximo[0] <= 4


def test_barrer_se_detiene_al_cancelar_y_devuelve_lo_hecho():
    llamadas, candado = [0], threading.Lock()

    def conectar(ip, puerto, timeout):
        with candado:
            llamadas[0] += 1
        time.sleep(0.002)
        return True

    r = sondas.barrer_puertos([f"10.0.0.{i}" for i in range(1, 101)], [80, 554], conectar=conectar, concurrencia=2,
                              cancelar=lambda: llamadas[0] >= 5)

    assert llamadas[0] < 60 and len(r) >= 1


def test_barrer_informa_el_progreso_hasta_el_total():
    avances = []

    sondas.barrer_puertos(["10.0.0.1", "10.0.0.2"], [80, 554, 8000], conectar=lambda *a: False,
                          progreso=lambda hechos, total: avances.append((hechos, total)))

    assert avances[-1] == (6, 6) and [a[0] for a in avances] == sorted(a[0] for a in avances)


def test_un_conectar_que_lanza_oserror_cuenta_el_puerto_como_cerrado():
    def falla(ip, puerto, timeout):
        raise OSError("reset")

    assert sondas.barrer_puertos(["10.0.0.1"], [80], conectar=falla) == {}


# ---------------- banners ----------------

class ConexionFalsa:
    def __init__(self, respuesta, trocear=4096):
        self.pendiente, self.enviado, self.cerrada, self.trocear = respuesta, b"", False, trocear

    def sendall(self, datos):
        self.enviado += datos

    def recv(self, n):
        trozo, self.pendiente = self.pendiente[:min(n, self.trocear)], self.pendiente[min(n, self.trocear):]
        return trozo

    def close(self):
        self.cerrada = True


def abrir_con(respuesta, **k):
    conexion = ConexionFalsa(respuesta, **k)
    return conexion, lambda ip, puerto, timeout, tls=False: conexion


def test_banner_http_lee_codigo_server_titulo_y_autenticacion():
    http = (b"HTTP/1.1 401 Unauthorized\r\nServer: Hikvision-Webs\r\nWWW-Authenticate: Digest realm=\"x\"\r\n\r\n"
            b"<html><title>Cam</title></html>")
    conexion, abrir = abrir_con(http)

    r = sondas.leer_banner_http("192.168.1.10", 80, abrir=abrir)

    assert r == {"codigo": 401, "server": "Hikvision-Webs", "titulo": "Cam", "www_authenticate": 'Digest realm="x"'}
    assert conexion.cerrada is True and conexion.enviado.startswith(b"GET / HTTP/1.")
    assert b"authorization" not in conexion.enviado.lower()


def test_banner_http_no_lee_mas_de_8_kib():
    enorme = b"HTTP/1.1 200 OK\r\nServer: X\r\n\r\n" + b"a" * 1_000_000
    conexion, abrir = abrir_con(enorme)

    sondas.leer_banner_http("192.168.1.10", 80, abrir=abrir)

    assert len(enorme) - len(conexion.pendiente) <= 8192 + 4096


def test_banner_http_limpia_titulo_y_server_hostiles():
    http = (b"HTTP/1.1 200 OK\r\nServer: " + b"S" * 5000 + b"\r\n\r\n<title>\x00\x1b[31m<b>hola</b>\r\n</title>")
    _, abrir = abrir_con(http)

    r = sondas.leer_banner_http("192.168.1.10", 80, abrir=abrir)

    assert len(r["server"]) == 100 and "\x00" not in r["titulo"] and "\x1b" not in r["titulo"] and "<b>hola</b>" in r["titulo"]


@pytest.mark.parametrize("respuesta", [b"", b"SSH-2.0-OpenSSH", b"basura", b"HTTP/1.1 abc\r\n\r\n"])
def test_banner_http_de_algo_que_no_es_http_es_none(respuesta):
    _, abrir = abrir_con(respuesta)

    assert sondas.leer_banner_http("192.168.1.10", 80, abrir=abrir) is None


def test_banner_http_con_error_de_conexion_es_none():
    def abrir(ip, puerto, timeout, tls=False):
        raise OSError("rechazada")

    assert sondas.leer_banner_http("192.168.1.10", 80, abrir=abrir) is None


def test_banner_http_usa_tls_solo_en_puertos_seguros():
    pedidos = []

    def abrir(ip, puerto, timeout, tls=False):
        pedidos.append((puerto, tls))
        return ConexionFalsa(b"HTTP/1.1 200 OK\r\n\r\n")

    sondas.leer_banner_http("10.0.0.1", 80, abrir=abrir)
    sondas.leer_banner_http("10.0.0.1", 443, abrir=abrir)
    sondas.leer_banner_http("10.0.0.1", 8443, abrir=abrir)

    assert pedidos == [(80, False), (443, True), (8443, True)]


def test_banner_rtsp_no_envia_credenciales_y_distingue_401_de_200():
    c401, abrir401 = abrir_con(b"RTSP/1.0 401 Unauthorized\r\nCSeq: 1\r\nServer: Dahua Rtsp Server\r\n\r\n")
    r401 = sondas.leer_banner_rtsp("192.168.1.10", 554, abrir=abrir401)
    c200, abrir200 = abrir_con(b"RTSP/1.0 200 OK\r\nCSeq: 1\r\nServer: X\r\n\r\n")
    r200 = sondas.leer_banner_rtsp("192.168.1.10", 554, abrir=abrir200)

    assert r401 == {"codigo": 401, "server": "Dahua Rtsp Server", "sin_clave": False}
    assert r200["codigo"] == 200 and r200["sin_clave"] is True
    for conexion in (c401, c200):
        assert conexion.enviado.startswith(b"DESCRIBE rtsp://192.168.1.10:554/ RTSP/1.0")
        assert b"authorization" not in conexion.enviado.lower() and conexion.cerrada


@pytest.mark.parametrize("respuesta", [b"", b"basura", b"HTTP/1.1 200 OK\r\n\r\n"])
def test_banner_rtsp_de_algo_que_no_es_rtsp_es_none(respuesta):
    _, abrir = abrir_con(respuesta)

    assert sondas.leer_banner_rtsp("192.168.1.10", 554, abrir=abrir) is None


def test_ninguna_sonda_tiene_parametros_de_credenciales():
    import inspect

    for funcion in (sondas.leer_banner_http, sondas.leer_banner_rtsp, sondas.barrer_puertos, sondas.leer_tabla_arp):
        assert not {"usuario", "clave", "password", "credenciales"} & set(inspect.signature(funcion).parameters)
