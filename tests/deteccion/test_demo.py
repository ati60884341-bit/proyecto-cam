"""Radar, modo demostracion: equipos de prueba de varias marcas (camaras, NVR y DVR) para ver el radar SIN equipos reales.
Todo es simulado: no toca la red ni la base de datos."""
import pytest

from app.deteccion import demo
from app.deteccion.catalogo import cargar_incluido
from app.deteccion.perfil_onvif import ErrorAutenticacion, ErrorSinOnvif
from app.deteccion.red import RangoNoPermitido

CAT = cargar_incluido()
RANGO = "192.168.1.0/24"


def equipos(**k):
    return demo.escanear_demo(RANGO, CAT, pausa=0, **k)


def test_hay_camaras_nvr_y_dvr_de_al_menos_8_marcas_y_las_categorias_del_radar():
    lista = equipos()

    assert {d.categoria for d in lista} >= {"fija", "ptz", "camara", "nvr", "dvr", "desconocida"}
    assert len({d.marca for d in lista} - {"Desconocida"}) >= 8
    assert len(lista) >= 12


def test_todos_los_equipos_caen_dentro_del_rango_con_ip_unica_y_marcados_como_demo():
    lista = equipos()
    ips = [d.ip for d in lista]

    assert len(set(ips)) == len(ips) and all(ip.startswith("192.168.1.") for ip in ips)
    assert all("demostración" in " ".join(d.motivos.values()).lower() for d in lista)


def test_el_rango_se_adapta_a_otra_red():
    lista = demo.escanear_demo("10.4.7.0/24", CAT, pausa=0)

    assert all(d.ip.startswith("10.4.7.") for d in lista)


@pytest.mark.parametrize("rango", ["8.8.8.0/24", "192.168.0.0/16", "abc"])
def test_un_rango_no_permitido_se_rechaza_igual_que_en_el_escaneo_real(rango):
    with pytest.raises(RangoNoPermitido):
        demo.escanear_demo(rango, CAT, pausa=0)


def test_un_rango_pequeno_solo_trae_los_equipos_que_caben():
    lista = demo.escanear_demo("192.168.1.0/28", CAT, pausa=0)

    assert 0 < len(lista) < len(equipos())


def test_el_progreso_termina_en_total_total_y_cancelar_devuelve_lo_hecho():
    avances = []
    equipos(progreso=lambda h, t: avances.append((h, t)))
    parcial = demo.escanear_demo(RANGO, CAT, pausa=0, cancelar=lambda: True)

    assert avances[-1][0] == avances[-1][1] and len(parcial) < len(equipos())


def por_categoria(categoria):
    return next(d for d in equipos() if d.categoria == categoria)


def test_las_credenciales_de_demostracion_devuelven_el_perfil_del_equipo():
    nvr = por_categoria("nvr")

    perfil = demo.perfilar_demo(nvr.ip, 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO)

    assert perfil.capacidades.canales == 16 and perfil.modelo and perfil.url_rtsp.startswith("rtsp://admin:")
    ptz = demo.perfilar_demo(por_categoria("ptz").ip, 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO)
    assert ptz.capacidades.ptz is True
    fija = demo.perfilar_demo(por_categoria("fija").ip, 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO)
    assert fija.capacidades.ptz is False and fija.capacidades.canales == 1


def test_el_dvr_tiene_8_canales_analogicos():
    assert demo.perfilar_demo(por_categoria("dvr").ip, 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO).capacidades.canales == 8


def test_una_clave_equivocada_se_rechaza_sin_decir_la_correcta():
    with pytest.raises(ErrorAutenticacion) as e:
        demo.perfilar_demo(por_categoria("ptz").ip, 80, "admin", "otra")

    assert demo.CLAVE_DEMO not in str(e.value) and "otra" not in str(e.value)


def test_una_ip_que_no_es_de_la_demostracion_no_responde_onvif():
    with pytest.raises(ErrorSinOnvif):
        demo.perfilar_demo("192.168.1.250", 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO)


def test_la_url_del_canal_de_los_grabadores_se_puede_deducir():
    from app.deteccion.perfil_onvif import url_de_canal

    for categoria in ("nvr", "dvr"):
        perfil = demo.perfilar_demo(por_categoria(categoria).ip, 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO)
        assert url_de_canal(perfil.url_rtsp, 3) not in (None, perfil.url_rtsp)


def test_registrar_en_demostracion_no_usa_la_base_de_datos(monkeypatch):
    from app.services import registro_camaras_service as reg

    def explota(*a, **k):
        raise AssertionError("la demostracion no debe tocar la BD")

    monkeypatch.setattr(reg.camara_model, "crear_detectada", explota)
    monkeypatch.setattr(reg.zona_model, "obtener_o_crear", explota)
    d = por_categoria("ptz")

    sin = demo.registrar_demo(d, "Patio")
    perfil = demo.perfilar_demo(d.ip, 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO)
    con = demo.dar_credenciales_demo(sin, perfil)

    assert sin["Acceso"] == "sin_credenciales" and sin["UrlConexion"] is None and sin["Zona"] == "Patio"
    assert con["Acceso"] == "completo" and con["Categoria"] == "ptz" and con["UrlConexion"] == perfil.url_rtsp
    assert demo.registrar_demo(d, "Patio")["IdCamara"] != sin["IdCamara"]


def test_registrar_un_canal_en_demostracion_guarda_su_equipo_padre():
    fila = demo.registrar_demo(por_categoria("nvr"), "Patio", id_equipo_padre=7, canal=3)

    assert fila["IdEquipoPadre"] == 7 and fila["Canal"] == 3
