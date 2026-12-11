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
