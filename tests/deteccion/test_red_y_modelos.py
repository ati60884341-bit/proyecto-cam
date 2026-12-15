"""Radar, Tarea 1: modelos de datos y guardas de red (solo redes privadas, nunca una publica)."""
import json

import pytest

from app.deteccion import red
from app.deteccion.modelos import ACCESOS, CATEGORIAS, Capacidades, Dispositivo, limpiar_texto


@pytest.mark.parametrize("ip", ["192.168.1.5", "10.0.0.1", "172.16.5.1", "172.31.255.255"])
def test_las_ip_privadas_se_aceptan(ip):
    assert red.es_privada(ip) is True


@pytest.mark.parametrize("ip", ["8.8.8.8", "172.32.0.1", "127.0.0.1", "169.254.1.1", "0.0.0.0", "224.0.0.1",
                                "no-ip", "", None, "192.168.1", "300.1.1.1"])
def test_lo_que_no_es_una_ip_privada_unicast_se_rechaza(ip):
    assert red.es_privada(ip) is False


def test_un_rango_24_da_254_hosts():
    hosts = red.hosts_del_rango("192.168.1.0/24")

    assert len(hosts) == 254 and hosts[0] == "192.168.1.1" and hosts[-1] == "192.168.1.254"


def test_los_bits_de_host_se_ignoran_y_un_22_da_1022():
    assert red.hosts_del_rango("192.168.1.5/24") == red.hosts_del_rango("192.168.1.0/24")
    assert len(red.hosts_del_rango("10.0.0.0/22")) == 1022


def test_una_ip_suelta_es_un_solo_host():
    assert red.hosts_del_rango("192.168.1.7") == ["192.168.1.7"]


@pytest.mark.parametrize("texto", ["10.0.0.0/21", "192.168.0.0/16", "8.8.8.0/24", "127.0.0.0/24", "0.0.0.0/0", "abc", "",
                                   "192.168.1.0/24, 8.8.8.8", "8.8.8.8", "192.168.1.0/33", "169.254.0.0/24", None])
def test_un_rango_no_permitido_se_rechaza_antes_de_tocar_la_red(texto):
    with pytest.raises(red.RangoNoPermitido):
        red.hosts_del_rango(texto)


def test_rango_local_es_la_24_de_la_ip_y_nunca_de_una_ip_publica():
    assert red.rango_local("192.168.1.20") == "192.168.1.0/24"
    assert red.rango_local("10.4.7.9") == "10.4.7.0/24"
    assert red.rango_local("8.8.8.8") is None
    assert red.rango_local("nada") is None


class _SocketFalso:
    def __init__(self, nombre=("192.168.1.20", 5), falla=False):
        self.nombre, self.falla, self.enviados, self.cerrado = nombre, falla, [], False

    def connect(self, destino):
        if self.falla:
            raise OSError("sin red")

    def getsockname(self):
        return self.nombre

    def send(self, datos):
        self.enviados.append(datos)

    def sendto(self, datos, destino):
        self.enviados.append(datos)

    def close(self):
        self.cerrado = True

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_ip_local_lee_el_nombre_del_socket_sin_enviar_nada():
    socket_falso = _SocketFalso()

    assert red.ip_local(lambda *a, **k: socket_falso) == "192.168.1.20"
    assert socket_falso.enviados == [] and socket_falso.cerrado is True


def test_ip_local_sin_red_es_none():
    assert red.ip_local(lambda *a, **k: _SocketFalso(falla=True)) is None


def test_rango_local_usa_la_ip_local_cuando_no_se_da_una(monkeypatch):
    monkeypatch.setattr(red, "ip_local", lambda *a, **k: "192.168.7.33")

    assert red.rango_local() == "192.168.7.0/24"


def test_limpiar_texto_quita_control_recorta_y_deja_el_html_literal():
    sucio = "a\x00b\x1b[31m<b>x</b>" + "z" * 200

    limpio = limpiar_texto(sucio)

    assert "\x00" not in limpio and "\x1b" not in limpio and len(limpio) == 100 and "<b>x</b>" in limpio
    assert limpiar_texto(None) == "" and limpiar_texto("  hola\n") == "hola" and limpiar_texto("abcdef", 3) == "abc"


def test_las_categorias_y_accesos_del_diseno():
    assert CATEGORIAS == ("fija", "ptz", "camara", "nvr", "dvr", "canal_dvr", "desconocida")
    assert ACCESOS == ("completo", "sin_credenciales", "sin_onvif")


def test_un_dispositivo_por_defecto_es_desconocido_y_serializable_sin_secretos():
    d = Dispositivo(ip="192.168.1.10", mac="A4:14:37:00:11:22", marca="Hikvision", modelo="DS-2CD", categoria="fija",
                    puertos=[80, 554], motivos={"modelo": "pide usuario y clave"})

    como_texto = json.dumps(d.a_dict())

    assert Dispositivo(ip="10.0.0.1").marca == "Desconocida" and Dispositivo(ip="10.0.0.1").categoria == "desconocida"
    assert not {"clave", "password", "usuario", "credenciales"} & set(d.a_dict())     # el modelo no guarda secretos
    assert json.loads(como_texto)["motivos"] == {"modelo": "pide usuario y clave"}
    assert d.a_dict()["ip"] == "192.168.1.10" and d.a_dict()["puertos"] == [80, 554]


def test_capacidades_ida_y_vuelta_por_json():
    c = Capacidades(ptz=True, ptz_zoom=False, canales=1, firmware="V5.7", perfiles=[{"nombre": "main"}])

    copia = Capacidades.desde_dict(json.loads(json.dumps(c.a_dict())))

    assert copia == c
    assert Capacidades.desde_dict({}).ptz is False and Capacidades.desde_dict(None) is None


def test_el_nombre_del_equipo_no_repite_la_marca():
    from app.deteccion.modelos import nombre_equipo

    assert nombre_equipo("Tapo", "Tapo C510W") == "Tapo C510W"
    assert nombre_equipo("TP-Link", "Tapo C510W") == "TP-Link Tapo C510W"
    assert nombre_equipo("Tapo", "tapo C510W") == "tapo C510W"
    assert nombre_equipo("Axis", "M3045-V") == "Axis M3045-V"
    assert nombre_equipo("Tapo", "Tapo") == "Tapo"
    assert nombre_equipo("Tapo", None) == "Tapo"
    assert nombre_equipo("Imou", "ImouRanger") == "Imou ImouRanger"
