"""Radar Fase 2A: cuidado local (cambio de IP, hora de la camara). Red y relojes simulados: ni un paquete real."""
import pytest

from app.deteccion import salud
from app.deteccion.red import RangoNoPermitido


class RedFalsa:
    def __init__(self, arp=None):
        self.arp, self.llamadas, self.cancelar_recibido = arp or {}, [], None

    def barrer(self, hosts, puertos, cancelar, progreso):
        self.llamadas.append("barrer")
        self.cancelar_recibido = cancelar
        return {}

    def tabla_arp(self):
        self.llamadas.append("tabla_arp")
        return dict(self.arp)


def test_busca_la_mac_aunque_venga_en_otro_formato():
    red = RedFalsa({"192.168.1.50": "AA:BB:CC:DD:EE:01"})

    assert salud.buscar_ip_por_mac("aa-bb-cc-dd-ee-01", "192.168.1.0/24", red=red) == "192.168.1.50"


def test_barre_antes_de_leer_arp():
    red = RedFalsa()

    salud.buscar_ip_por_mac("AA:BB:CC:DD:EE:01", "192.168.1.0/24", red=red)

    assert red.llamadas == ["barrer", "tabla_arp"]


def test_devuelve_none_si_la_mac_no_aparece():
    red = RedFalsa({"192.168.1.50": "AA:BB:CC:DD:EE:99"})

    assert salud.buscar_ip_por_mac("AA:BB:CC:DD:EE:01", "192.168.1.0/24", red=red) is None


def test_un_rango_publico_falla_sin_tocar_la_red():
    red = RedFalsa()

    with pytest.raises(RangoNoPermitido):
        salud.buscar_ip_por_mac("AA:BB:CC:DD:EE:01", "8.8.8.0/24", red=red)

    assert red.llamadas == []


def test_cancelar_se_pasa_al_barrido():
    red, cancelar = RedFalsa(), lambda: True

    salud.buscar_ip_por_mac("AA:BB:CC:DD:EE:01", "192.168.1.0/24", red=red, cancelar=cancelar)

    assert red.cancelar_recibido is cancelar


def test_limite_una_busqueda_por_minuto_por_camara():
    ahora = [100.0]
    limite = salud.LimiteBusqueda(reloj=lambda: ahora[0])

    assert limite.permitir("a") is True
    assert limite.permitir("a") is False
    assert limite.permitir("b") is True
    ahora[0] += salud.INTERVALO_BUSQUEDA_IP_SEG
    assert limite.permitir("a") is True


# ---------------- hora de la camara ----------------
import socket
import struct
from datetime import datetime, timedelta

from app.deteccion import perfil_onvif

T0 = datetime(2026, 12, 11, 12, 0, 0)


class SocketFalso:
    def __init__(self, respuesta=None, error=None):
        self.respuesta, self.error, self.enviado = respuesta, error, None

    def settimeout(self, _):
        pass

    def sendto(self, datos, direccion):
        self.enviado = (datos, direccion)

    def recvfrom(self, _):
        if self.error:
            raise self.error
        return self.respuesta, ("1.2.3.4", 123)

    def close(self):
        pass


class ClienteFalso:
    def __init__(self, hora=T0, error=None):
        self.hora, self.error, self.fijada = hora, error, None

    def fecha_hora(self):
        if self.error:
            raise self.error
        return self.hora

    def fijar_hora(self, utc):
        if self.error:
            raise self.error
        self.fijada = utc


def revisar(camara_mas, sntp_dt=T0, reloj_dt=T0, cliente=None):
    cliente = cliente or ClienteFalso(T0 + timedelta(seconds=camara_mas))
    return salud.revisar_hora_camara("10.0.0.5", 80, "admin", "s3creta", cliente_fabrica=lambda *a: cliente,
                                     sntp=lambda: sntp_dt, reloj=lambda: reloj_dt)


def paquete_sntp(segundos, cabecera=0x24, estrato=2):
    """Respuesta SNTP valida: LI 0, version 4, modo 4 (servidor), estrato 2 y el segundo de transmision en los bytes 40-43."""
    return bytes([cabecera, estrato]) + bytes(38) + struct.pack(">II", segundos, 0)


def test_sntp_decodifica_el_segundo_de_transmision():
    conexion = SocketFalso(respuesta=paquete_sntp(3_900_000_000))

    hora = salud.consultar_sntp(fabrica_socket=lambda *a: conexion)

    assert hora == datetime(1970, 1, 1) + timedelta(seconds=3_900_000_000 - 2_208_988_800)
    assert conexion.enviado[0] == b"\x1b" + 47 * b"\0" and conexion.enviado[1][1] == 123


@pytest.mark.parametrize("conexion", [SocketFalso(respuesta=b"corto" * 2), SocketFalso(error=socket.timeout()),
                                      SocketFalso(error=OSError("sin red"))])
def test_sntp_con_basura_corta_o_timeout_devuelve_none(conexion):
    assert salud.consultar_sntp(fabrica_socket=lambda *a: conexion) is None


def test_sin_internet_la_referencia_es_el_reloj_del_equipo():
    assert salud.hora_de_referencia(sntp=lambda: None, reloj=lambda: T0) == (T0, "equipo", None)


@pytest.mark.parametrize("desfase,esperado", [(30, True), (2, False)])
def test_con_internet_avisa_si_el_reloj_del_equipo_esta_desviado(desfase, esperado):
    referencia = salud.hora_de_referencia(sntp=lambda: T0, reloj=lambda: T0 + timedelta(seconds=desfase))

    assert referencia == (T0, "internet", esperado)


@pytest.mark.parametrize("dif,desviada", [(4, False), (6, True), (-6, True)])
def test_revisar_hora_marca_desviada_solo_sobre_el_umbral(dif, desviada):
    r = revisar(dif)

    assert r["diferencia_seg"] == float(dif) and r["desviada"] is desviada and r["fuente"] == "internet"


def test_corregir_fija_la_hora_de_internet():
    cliente = ClienteFalso(T0 + timedelta(seconds=40))

    r = salud.corregir_hora_camara("10.0.0.5", 80, "admin", "s3creta", cliente_fabrica=lambda *a: cliente,
                                   sntp=lambda: T0, reloj=lambda: T0)

    assert cliente.fijada == T0 and r["desviada"] is False and r["diferencia_seg"] == 0.0


def test_corregir_sin_internet_no_toca_la_camara():
    cliente = ClienteFalso()

    with pytest.raises(salud.ErrorHora):
        salud.corregir_hora_camara("10.0.0.5", 80, "admin", "s3creta", cliente_fabrica=lambda *a: cliente,
                                   sntp=lambda: None, reloj=lambda: T0)

    assert cliente.fijada is None


@pytest.mark.parametrize("funcion", ["revisar_hora_camara", "corregir_hora_camara"])
def test_errores_de_onvif_no_filtran_la_clave(funcion):
    cliente = ClienteFalso(error=perfil_onvif.ErrorAutenticacion("clave s3creta incorrecta"))

    with pytest.raises(salud.ErrorHora) as error:
        getattr(salud, funcion)("10.0.0.5", 80, "admin", "s3creta", cliente_fabrica=lambda *a: cliente,
                                sntp=lambda: T0, reloj=lambda: T0)

    assert "s3creta" not in str(error.value)


# ---------------- reescribir el host de la URL de la camara ----------------
@pytest.mark.parametrize("url,esperada", [
    ("rtsp://admin:s3creta@192.168.1.10:554/stream", "rtsp://admin:s3creta@192.168.1.77:554/stream"),
    ("rtsp://192.168.1.10/stream?canal=1", "rtsp://192.168.1.77/stream?canal=1"),
])
def test_url_con_nueva_ip_conserva_usuario_clave_puerto_y_ruta(url, esperada):
    assert salud.url_con_nueva_ip(url, "192.168.1.77") == esperada


# ---------------- revision independiente: SNTP basura, referencia vieja, cliente ----------------
@pytest.mark.parametrize("paquete", [
    bytes(48),                                    # todo en cero: 1900
    bytes([0xFF]) * 48,                           # todo en uno: 2036 y modo/estrato invalidos
    paquete_sntp(3_900_000_000, estrato=0),       # estrato 0: Kiss-o'-Death (el servidor pide que no se le consulte)
    paquete_sntp(3_900_000_000, cabecera=0x23),   # modo 3 (cliente), no 4 (servidor)
    paquete_sntp(3_900_000_000, cabecera=0xE4),   # LI 3: el servidor no esta sincronizado
    paquete_sntp(0),                              # transmit en cero
    paquete_sntp(4_290_000_000),                  # fecha fuera de rango (ano 2036)
])
def test_sntp_con_una_respuesta_invalida_devuelve_none(paquete):
    assert salud.consultar_sntp(fabrica_socket=lambda *a: SocketFalso(respuesta=paquete)) is None


def test_la_referencia_avanza_con_el_tiempo_que_tarda_la_camara_en_responder():
    mono = [0.0]

    class ClienteLento(ClienteFalso):
        def fecha_hora(self):
            mono[0] += 8                          # conectar y leer tardo 8 s; la camara esta en hora
            return T0 + timedelta(seconds=8)

    r = salud.revisar_hora_camara("10.0.0.5", 80, "admin", "x", cliente_fabrica=lambda *a: ClienteLento(),
                                  sntp=lambda: T0, reloj=lambda: T0, monotonico=lambda: mono[0])

    assert r["diferencia_seg"] == 0.0 and r["desviada"] is False


def test_corregir_fija_la_hora_de_internet_ya_avanzada_por_lo_que_tardo_en_conectar():
    mono, cliente = [0.0], ClienteFalso()

    def fabrica(*a):
        mono[0] += 8                              # construir el cliente autentica y tarda 8 s
        return cliente

    salud.corregir_hora_camara("10.0.0.5", 80, "admin", "x", cliente_fabrica=fabrica, sntp=lambda: T0,
                               reloj=lambda: T0, monotonico=lambda: mono[0])

    assert cliente.fijada == T0 + timedelta(seconds=8)


def test_sin_fabrica_el_cliente_de_hora_pide_ajustar_la_hora_de_la_camara(monkeypatch):
    creados = []

    class Registro(ClienteFalso):
        def __init__(self, *a, **k):
            super().__init__()
            creados.append(k)

    monkeypatch.setattr(salud.perfil_onvif, "ClienteOnvifReal", Registro)

    salud.revisar_hora_camara("10.0.0.5", 80, "admin", "x", sntp=lambda: T0, reloj=lambda: T0)

    assert creados == [{"ajustar_hora": True}]


# ---------------- minors 2A ----------------
MAC_A = "AA:BB:CC:DD:EE:01"


def test_con_la_misma_mac_en_dos_ips_prefiere_la_distinta_de_la_actual():
    arp = {"192.168.1.10": MAC_A, "192.168.1.50": MAC_A}          # la entrada vieja y la nueva

    assert salud.buscar_ip_por_mac(MAC_A, "192.168.1.0/24", red=RedFalsa(arp), ip_actual="192.168.1.10") == "192.168.1.50"
    assert salud.buscar_ip_por_mac(MAC_A, "192.168.1.0/24", red=RedFalsa(arp)) == "192.168.1.10"


def test_si_la_unica_coincidencia_es_la_ip_actual_la_devuelve():
    red = RedFalsa({"192.168.1.10": MAC_A})

    assert salud.buscar_ip_por_mac(MAC_A, "192.168.1.0/24", red=red, ip_actual="192.168.1.10") == "192.168.1.10"


@pytest.mark.parametrize("funcion", ["revisar_hora_camara", "corregir_hora_camara"])
def test_la_hora_no_se_toca_fuera_de_la_red_privada_ni_se_envia_la_clave(funcion):
    def no_debe_llamarse(*a):
        raise AssertionError("no debia conectar ni consultar nada")

    with pytest.raises(salud.ErrorHora):
        getattr(salud, funcion)("8.8.8.8", 80, "admin", "s3creta", cliente_fabrica=no_debe_llamarse, sntp=no_debe_llamarse)
