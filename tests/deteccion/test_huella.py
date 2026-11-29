"""Radar, Tarea 5: la huella por capas. Usa un catalogo de prueba construido aqui (no el incluido): las reglas se prueban,
no los datos reales."""
import pytest

from app.deteccion import huella
from app.deteccion.catalogo import validar

F = "https://ejemplo.org/doc"


def catalogo():
    return validar({
        "version": 1, "generado": "2026-11-29", "avisos": [],
        "oui": {"A41437": "Hikvision", "3CE36B": "Dahua", "34F716": "Tapo"},
        "marcas": {
            "Hikvision": {"alias": ["hikvision"], "puertos": [{"puerto": 8000, "fuente": F}, {"puerto": 80, "fuente": F}],
                          "rtsp": [{"plantilla": "rtsp://{ip}:{puerto}/Streaming/channels/101", "fuente": F}],
                          "banners": [{"patron": "Hikvision-Webs|DNVRS-Webs", "fuente": F}],
                          "modelos": [{"patron": "^DS-2DE", "categoria": "ptz", "fuente": F},
                                      {"patron": "^DS-2CD", "categoria": "fija", "fuente": F},
                                      {"patron": "^DS-7", "categoria": "dvr", "fuente": F}]},
            "Dahua": {"alias": ["dahua"], "puertos": [{"puerto": 37777, "fuente": F}],
                      "banners": [{"patron": "Dahua Rtsp Server|DH", "fuente": F}],
                      "modelos": [{"patron": "^SD", "categoria": "ptz", "fuente": F}]},
            "Tapo": {"alias": ["tapo", "tp-link"], "oui_generico": True, "fabricante_oui": "TP-Link", "puerto_onvif": 2020,
                     "puertos": [{"puerto": 2020, "fuente": F}], "rtsp": [{"plantilla": "rtsp://{ip}:{puerto}/stream1", "fuente": F}]},
        },
    })


CAT = catalogo()


def ident(**crudo):
    crudo.setdefault("ip", "192.168.1.10")
    return huella.identificar(crudo, CAT)


def test_solo_la_mac_dice_la_marca_con_confianza_media_y_explica_por_que_falta_el_modelo():
    d = ident(mac="A4:14:37:00:11:22")

    assert (d.marca, d.confianza, d.modelo) == ("Hikvision", "media", None)
    assert "usuario y clave" in d.motivos["modelo"] and d.fuentes == ["oui"]


def test_scopes_con_nombre_y_hardware_dan_marca_modelo_y_categoria_ptz_con_confianza_alta():
    d = ident(mac="A4:14:37:00:11:22", scopes=["onvif://www.onvif.org/name/HIKVISION",
                                              "onvif://www.onvif.org/hardware/DS-2DE4425IW-DE"],
              tipos=["NetworkVideoTransmitter"], xaddr="http://192.168.1.10/onvif/device_service")

    assert (d.marca, d.modelo, d.categoria, d.confianza) == ("Hikvision", "DS-2DE4425IW-DE", "ptz", "alta")
    assert d.acceso == "sin_credenciales" and set(d.fuentes) >= {"oui", "scopes"}


def test_puerto_37777_mas_banner_dahua_sin_mac_es_dahua():
    d = ident(puertos=[80, 554, 37777], rtsp={"codigo": 401, "server": "Dahua Rtsp Server", "sin_clave": False})

    assert d.marca == "Dahua" and "puertos" in d.fuentes


def test_los_puertos_genericos_no_identifican_una_marca():
    assert ident(puertos=[80, 554, 443, 8080]).marca == "Desconocida"


def test_pistas_contradictorias_no_eligen_una_marca_al_azar():
    d = ident(mac="A4:14:37:00:11:22", rtsp={"codigo": 401, "server": "Dahua Rtsp Server", "sin_clave": False})

    assert d.marca == "Desconocida" and "contradictorias" in d.motivos["marca"]


def test_una_mac_generica_de_tp_link_sola_no_basta_para_decir_tapo():
    d = ident(mac="34:F7:16:00:11:22")

    assert d.marca == "Desconocida" and "TP-Link" in d.motivos["marca"]


def test_la_mac_de_tp_link_mas_el_puerto_onvif_de_tapo_si_es_tapo():
    assert ident(mac="34:F7:16:00:11:22", puertos=[554, 2020]).marca == "Tapo"


def test_el_texto_onvif_del_fabricante_identifica_y_da_el_modelo_y_el_acceso_completo():
    d = ident(onvif_info={"Manufacturer": "Hikvision", "Model": "DS-2CD2043G0-I", "FirmwareVersion": "V5.5"},
              xaddr="http://192.168.1.10/onvif/device_service")

    assert (d.marca, d.modelo, d.categoria, d.acceso) == ("Hikvision", "DS-2CD2043G0-I", "fija", "completo")


def test_tipo_grabador_de_onvif_es_nvr_y_la_regla_de_modelo_gana_para_decir_dvr():
    nvr = ident(tipos=["NetworkVideoRecorder"], mac="A4:14:37:00:11:22")
    dvr = ident(tipos=["NetworkVideoRecorder"], mac="A4:14:37:00:11:22",
                scopes=["onvif://www.onvif.org/hardware/DS-7216HGHI-K1"])

    assert nvr.categoria == "nvr" and dvr.categoria == "dvr"


def test_varios_canales_sin_otra_pista_es_un_grabador():
    assert ident(mac="A4:14:37:00:11:22", canales=8).categoria == "nvr"


def test_una_camara_onvif_sin_regla_de_modelo_es_camara_por_confirmar():
    d = ident(mac="A4:14:37:00:11:22", tipos=["NetworkVideoTransmitter"], xaddr="http://192.168.1.10/onvif/device_service")

    assert d.categoria == "camara" and "fija o PTZ" in d.motivos["categoria"]


def test_el_acceso_segun_lo_que_respondio_onvif():
    assert ident(mac="A4:14:37:00:11:22").acceso == "sin_onvif"
    assert ident(mac="A4:14:37:00:11:22", xaddr="http://192.168.1.10/x").acceso == "sin_credenciales"
    assert ident(mac="A4:14:37:00:11:22", onvif_auth=True).acceso == "sin_credenciales"
    assert ident(onvif_info={"Manufacturer": "Hikvision", "Model": "DS-2CD"}).acceso == "completo"


def test_sin_ninguna_pista_es_desconocida_y_lo_dice():
    d = ident()

    assert (d.marca, d.categoria, d.confianza) == ("Desconocida", "desconocida", "baja")
    assert d.motivos["marca"] == "no responde a ninguna prueba" and d.fuentes == []


def test_la_url_rtsp_sugerida_sale_de_la_plantilla_de_la_marca():
    assert ident(mac="A4:14:37:00:11:22", ip="192.168.1.77").url_rtsp_sugerida == \
        "rtsp://192.168.1.77:554/Streaming/channels/101"
    assert ident().url_rtsp_sugerida is None


def test_las_entradas_hostiles_se_recortan_y_no_rompen():
    d = ident(mac="a4-14-37-00-11-22", puertos=[554, 554, "80", None, 99999, -1],
              scopes=[None, 5, "onvif://www.onvif.org/hardware/<b>x</b>" + "M" * 5000 + "\x00"],
              http={"codigo": 200, "server": "S" * 10000, "titulo": "\x1b[31m<script>", "www_authenticate": ""},
              onvif_info={"Manufacturer": None, "Model": "<b>x</b>" + "Z" * 5000 + "\x00"})

    assert d.mac == "A4:14:37:00:11:22" and d.puertos == [80, 554]
    assert len(d.modelo) == 100 and "\x00" not in d.modelo and d.modelo.startswith("<b>x</b>")
    assert d.marca == "Hikvision"


def test_una_mac_invalida_se_descarta():
    assert ident(mac="no-es-mac").mac is None


def test_la_misma_entrada_da_siempre_el_mismo_resultado():
    crudo = {"ip": "192.168.1.10", "mac": "A4:14:37:00:11:22", "puertos": [554, 8000],
             "scopes": ["onvif://www.onvif.org/hardware/DS-2DE4425IW-DE"]}

    assert huella.identificar(dict(crudo), CAT) == huella.identificar(dict(crudo), CAT)


def test_la_huella_no_conoce_credenciales_ni_onvif():
    import inspect

    fuente = inspect.getsource(huella)
    assert "import onvif" not in fuente and "from onvif" not in fuente
    assert not {"usuario", "clave", "password"} & set(inspect.signature(huella.identificar).parameters)


def test_los_pesos_y_umbrales_estan_documentados_como_constantes():
    assert set(huella.PESOS) >= {"oui", "scopes", "banner", "puerto", "onvif_info", "modelo_regla"}
    assert 0 < huella.DIFERENCIA_MINIMA < huella.UMBRAL
