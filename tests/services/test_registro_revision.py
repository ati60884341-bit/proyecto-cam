"""Radar, revision final: marca normalizada, recortes a lo que cabe en la BD y tope de canales."""
import pytest

from app.deteccion.modelos import Capacidades, Dispositivo
from app.deteccion.perfil_onvif import PerfilOnvif
from app.services import registro_camaras_service as reg


class ZonasFalsas:
    @staticmethod
    def obtener_o_crear(nombre, descripcion=None):
        return {"IdZona": 7, "Nombre": nombre}


class CamarasFalsas:
    def crear_detectada(self, *a, **k):
        return 42

    def actualizar_perfil(self, *a):
        pass


@pytest.fixture(autouse=True)
def modelos(monkeypatch):
    monkeypatch.setattr(reg, "zona_model", ZonasFalsas)
    monkeypatch.setattr(reg, "camara_model", CamarasFalsas())


def perfil(marca="Imou", canales=1):
    return PerfilOnvif(marca=marca, modelo="M", firmware="V1", capacidades=Capacidades(ptz=False, canales=canales),
                       url_rtsp="rtsp://a:b@10.0.0.5:554/x")


def dispositivo(marca):
    return Dispositivo(ip="192.168.1.30", marca=marca, categoria="camara", acceso="sin_credenciales")


def test_la_marca_del_perfil_se_normaliza_con_el_catalogo():
    assert reg.registrar(dispositivo("Desconocida"), "Patio", perfil=perfil("HIKVISION"))["Marca"] == "Hikvision"
    assert reg.registrar(dispositivo("Tapo"), "Patio", perfil=perfil("TP-Link"))["Marca"] == "Tapo"
    assert reg.registrar(dispositivo("Desconocida"), "Patio", perfil=perfil("Marca Rara SA"))["Marca"] == "Marca Rara SA"


def test_dar_credenciales_tambien_normaliza_la_marca():
    fila = {"IdCamara": 1, "Zona": "Patio", "Marca": "Desconocida", "Categoria": "camara", "Ip": "192.168.1.30"}

    assert reg.dar_credenciales(fila, perfil("HIKVISION"))["Marca"] == "Hikvision"


def test_la_marca_nunca_pasa_de_60_caracteres():
    assert len(reg.registrar(dispositivo("M" * 300), "Patio", perfil=perfil("Q" * 300))["Marca"]) <= 60
    assert len(reg.registrar(dispositivo("M" * 300), "Patio")["Marca"]) <= 60


def test_un_grabador_con_miles_de_canales_se_limita_a_64():
    assert len(reg.canales_de({"Ip": "192.168.1.40"}, perfil(canales=10000))) == 64
