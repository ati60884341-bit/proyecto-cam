"""El adaptador une el motor de deteccion por capas con las tarjetas del radar animado."""
from app.deteccion import demo
from app.deteccion.adaptador import (ACCESOS, MARCAS_DE_LA_APP, TIPOS, es_grabador, info_desde_dispositivo,
                                     info_desde_perfil, marca_para_la_app)


def dispositivo(**k):
    base = {"ip": "192.168.1.10", "mac": "0C:75:D2:00:00:01", "marca": "Hikvision", "modelo": None, "categoria": "camara",
            "confianza": "alta", "fuentes": ["oui", "puertos"], "acceso": "sin_credenciales",
            "motivos": {"modelo": "pide usuario y clave"}, "puertos": [80, 554], "canales": 0,
            "xaddr": "http://192.168.1.10:8080/onvif/device_service"}
    base.update(k)
    return base


def test_la_ficha_trae_lo_que_muestra_la_tarjeta_y_lo_que_llevan_los_botones():
    info = info_desde_dispositivo(dispositivo())

    assert info["ip"] == "192.168.1.10" and info["marca"] == "Hikvision" and info["marca_app"] == "Hikvision"
    assert info["modelo"] == "Desconocido" and info["puerto_onvif"] == 8080
    assert info["categoria"] == "camara" and info["acceso"] == "sin_credenciales"
    assert info["tipo_estimado"] == TIPOS["camara"] and info["motivos"] == {"modelo": "pide usuario y clave"}
    assert info["canales_detectados"] == 1 and not es_grabador(info)


def test_un_nvr_o_un_dvr_es_grabador_aunque_aun_no_se_sepan_sus_canales():
    for categoria in ("nvr", "dvr"):
        info = info_desde_dispositivo(dispositivo(categoria=categoria, canales=0))
        assert es_grabador(info) and info["canales_detectados"] >= 2


def test_una_marca_fuera_de_la_lista_de_la_app_entra_como_generico():
    assert marca_para_la_app("Marca Rara") == "Generico" and marca_para_la_app("Desconocida") == "Generico"
    assert all(marca_para_la_app(m) == m for m in MARCAS_DE_LA_APP)


def test_el_texto_hostil_de_la_red_se_limpia_antes_de_llegar_a_la_ficha():
    info = info_desde_dispositivo(dispositivo(marca="Hik\x00vision", motivos={"x": "<b>hola\x01</b>"}))

    assert "\x00" not in info["marca"] and "\x01" not in info["motivos"]["x"]


def test_sin_xaddr_no_hay_puerto_onvif():
    assert info_desde_dispositivo(dispositivo(xaddr=None))["puerto_onvif"] is None


def test_dar_credenciales_completa_marca_modelo_tipo_y_si_gira():
    equipos = {d.categoria: d for d in demo.escanear_demo("192.168.1.0/24", None, pausa=0)}
    base = info_desde_dispositivo(equipos["ptz"].a_dict())

    info = info_desde_perfil(base, demo.perfilar_demo(base["ip"], 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO))

    assert info["acceso"] == "completo" and info["categoria"] == "ptz" and info["tiene_ptz"] is True
    assert info["modelo"] != "Desconocido" and info["motivos"] == {} and ACCESOS["completo"]


def test_dar_credenciales_a_un_nvr_trae_sus_canales():
    equipos = {d.categoria: d for d in demo.escanear_demo("192.168.1.0/24", None, pausa=0)}
    base = info_desde_dispositivo(equipos["nvr"].a_dict())

    info = info_desde_perfil(base, demo.perfilar_demo(base["ip"], 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO))

    assert info["categoria"] == "nvr" and info["canales_detectados"] == 16 and es_grabador(info)


def test_la_ficha_nunca_lleva_la_clave():
    equipos = {d.categoria: d for d in demo.escanear_demo("192.168.1.0/24", None, pausa=0)}
    base = info_desde_dispositivo(equipos["fija"].a_dict())
    info = info_desde_perfil(base, demo.perfilar_demo(base["ip"], 80, demo.USUARIO_DEMO, demo.CLAVE_DEMO))

    assert demo.CLAVE_DEMO not in repr(info)
