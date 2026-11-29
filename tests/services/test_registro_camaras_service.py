"""Radar, Tarea 8: registrar camaras detectadas (con o sin credenciales) y averiguar sus canales/capacidades."""
import json
from datetime import datetime

import pytest

from app.deteccion.modelos import Capacidades, Dispositivo
from app.deteccion.perfil_onvif import PerfilOnvif
from app.services import registro_camaras_service as reg

CLAVE = "ZZ-CLAVE-ZZ"


class ZonasFalsas:
    creadas = []

    @staticmethod
    def obtener_o_crear(nombre, descripcion=None):
        ZonasFalsas.creadas.append(nombre)
        return {"IdZona": 7, "Nombre": nombre}


class CamarasFalsas:
    def __init__(self):
        self.creadas, self.actualizadas = [], []

    def crear_detectada(self, *args, **kwargs):
        self.creadas.append((args, kwargs))
        return 42

    def actualizar_perfil(self, *args):
        self.actualizadas.append(args)


@pytest.fixture
def modelos(monkeypatch):
    ZonasFalsas.creadas = []
    camaras = CamarasFalsas()
    monkeypatch.setattr(reg, "zona_model", ZonasFalsas)
    monkeypatch.setattr(reg, "camara_model", camaras)
    return camaras


def perfil(ptz=True, canales=1, marca="Imou", modelo="IPC-K22"):
    caps = Capacidades(ptz=ptz, ptz_zoom=ptz, canales=canales, firmware="V1", hora_camara_utc=datetime(2026, 11, 29),
                       perfiles=[{"nombre": "main", "ancho": 1920, "alto": 1080}])
    return PerfilOnvif(marca=marca, modelo=modelo, firmware="V1", capacidades=caps,
                       url_rtsp=f"rtsp://admin:{CLAVE}@192.168.1.30:554/cam/realmonitor?channel=1&subtype=0")


def dispositivo(**k):
    base = dict(ip="192.168.1.30", mac="AA:BB:CC:00:11:22", marca="Imou", modelo=None, categoria="camara",
                acceso="sin_credenciales")
    base.update(k)
    return Dispositivo(**base)


def test_registrar_sin_credenciales_deja_la_camara_sin_url_y_con_acceso_pendiente(modelos):
    fila = reg.registrar(dispositivo(), "Patio")

    assert ZonasFalsas.creadas == ["Patio"]
    assert (fila["IdCamara"], fila["Zona"], fila["Marca"], fila["Acceso"]) == (42, "Patio", "Imou", "sin_credenciales")
    assert fila["UrlConexion"] is None and fila["Capacidades"] is None and fila["Categoria"] == "camara"
    assert fila["TipoConexion"] == "RTSP" and fila["Estado"] == "Activa" and fila["Ip"] == "192.168.1.30"
    args, _ = modelos.creadas[0]
    assert args[0] == 7 and args[2] == "Imou"


def test_registrar_con_perfil_guarda_url_capacidades_y_categoria(modelos):
    fila = reg.registrar(dispositivo(), "Patio", perfil=perfil(ptz=True))

    assert fila["Acceso"] == "completo" and fila["Categoria"] == "ptz" and fila["Modelo"] == "IPC-K22"
    assert fila["UrlConexion"].startswith("rtsp://admin:") and json.loads(fila["Capacidades"])["ptz"] is True
    assert fila["Firmware"] == "V1"


def test_una_camara_con_perfil_sin_ptz_es_fija_y_un_grabador_es_nvr(modelos):
    assert reg.registrar(dispositivo(), "Patio", perfil=perfil(ptz=False))["Categoria"] == "fija"
    assert reg.registrar(dispositivo(categoria="nvr"), "Patio", perfil=perfil(ptz=False, canales=8))["Categoria"] == "nvr"


def test_una_marca_nueva_no_incluida_en_la_lista_vieja_se_registra(modelos):
    assert reg.registrar(dispositivo(marca="Imou"), "Patio")["Marca"] == "Imou"
    assert reg.registrar(dispositivo(marca="Desconocida"), "Patio")["Marca"] == "Desconocida"


def test_la_marca_del_perfil_manda_sobre_una_desconocida(modelos):
    assert reg.registrar(dispositivo(marca="Desconocida"), "Patio", perfil=perfil(marca="EZVIZ"))["Marca"] == "EZVIZ"


def test_el_nombre_por_defecto_incluye_marca_y_modelo_y_se_puede_dar(modelos):
    assert reg.registrar(dispositivo(), "Patio", perfil=perfil())["Nombre"] == "Imou IPC-K22"
    assert reg.registrar(dispositivo(), "Patio", nombre="Cam del fondo")["Nombre"] == "Cam del fondo"
    assert len(reg.registrar(dispositivo(marca="M" * 300), "Patio")["Nombre"]) <= 100


def test_dar_credenciales_actualiza_la_fila_y_devuelve_la_camara_completa(modelos):
    existente = {"IdCamara": 42, "IdZona": 7, "Zona": "Patio", "Nombre": "Imou", "Marca": "Imou", "TipoConexion": "RTSP",
                 "UrlConexion": None, "Estado": "Activa", "Acceso": "sin_credenciales", "Categoria": "camara"}

    fila = reg.dar_credenciales(existente, perfil(ptz=False))

    assert fila["Acceso"] == "completo" and fila["Categoria"] == "fija" and fila["Zona"] == "Patio"
    assert fila["UrlConexion"].startswith("rtsp://admin:") and existente["Acceso"] == "sin_credenciales"
    args = modelos.actualizadas[0]
    assert args[0] == 42 and args[1] == fila["UrlConexion"] and args[6] == "completo"


def test_la_clave_solo_vive_en_la_url_de_la_fila(modelos):
    fila = reg.registrar(dispositivo(), "Patio", perfil=perfil())

    sin_url = {k: v for k, v in fila.items() if k != "UrlConexion"}
    assert CLAVE not in json.dumps(sin_url, default=str) and CLAVE in fila["UrlConexion"]


def test_requiere_video_es_falso_solo_para_las_sin_credenciales():
    assert reg.requiere_video({"Acceso": "sin_credenciales"}) is False
    assert reg.requiere_video({"Acceso": "completo"}) is True
    assert reg.requiere_video({"IdCamara": 1}) is True                      # fila anterior al script 08
    assert reg.requiere_video({"Acceso": None}) is True


def test_canales_de_un_grabador_da_un_dispositivo_por_canal(modelos):
    equipo = {"Ip": "192.168.1.40", "Modelo": "DS-7216", "Marca": "Hikvision"}

    canales = reg.canales_de(equipo, perfil(canales=8, marca="Hikvision", modelo="DS-7216"))

    assert [c.motivos["canal"] for c in canales][:2] == ["canal 1 de DS-7216", "canal 2 de DS-7216"]
    assert len(canales) == 8 and all(c.categoria == "canal_dvr" and c.ip == "192.168.1.40" for c in canales)
    assert [c.canales for c in canales] == [1] * 8


def test_un_equipo_de_un_solo_canal_no_genera_canales(modelos):
    assert reg.canales_de({"Ip": "192.168.1.40"}, perfil(canales=1)) == []


def test_registrar_un_canal_guarda_el_equipo_padre_y_el_numero(modelos):
    canal = reg.canales_de({"Ip": "192.168.1.40", "Modelo": "DS-7216"}, perfil(canales=4))[2]

    fila = reg.registrar(canal, "Estacionamiento", id_equipo_padre=9, canal=3)

    _, kwargs = modelos.creadas[0]
    assert kwargs["id_equipo_padre"] == 9 and kwargs["canal"] == 3 and fila["IdEquipoPadre"] == 9 and fila["Canal"] == 3


def test_capacidades_de_lee_json_dict_y_tolera_lo_roto():
    caps = Capacidades(ptz=True)

    assert reg.capacidades_de({"Capacidades": json.dumps(caps.a_dict())}).ptz is True
    assert reg.capacidades_de({"Capacidades": caps.a_dict()}).ptz is True
    for malo in (None, "", "{roto", "[]", 5, {"x": 1}):
        resultado = reg.capacidades_de({"Capacidades": malo})
        assert resultado is None or resultado.ptz is False
    assert reg.capacidades_de({}) is None
