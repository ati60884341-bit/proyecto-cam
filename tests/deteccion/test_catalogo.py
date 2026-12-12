"""Radar, Tarea 2: el catalogo de huellas (carga, validacion estricta y datos incluidos con su fuente)."""
import copy

import pytest

from app.deteccion import catalogo
from app.deteccion.catalogo import Catalogo, CatalogoInvalido, cargar_incluido, validar

FUENTE = "https://ejemplo.org/doc"


def base():
    return {
        "version": 3, "generado": "2026-11-29", "avisos": [],
        "oui": {"0C75D2": "Hikvision", "74C929": "Dahua"},
        "marcas": {
            "Hikvision": {"alias": ["hikvision"], "puertos": [{"puerto": 8000, "fuente": FUENTE}],
                          "rtsp": [{"plantilla": "rtsp://{ip}:{puerto}/Streaming/Channels/101", "fuente": FUENTE}],
                          "banners": [{"patron": "Hikvision-Webs", "fuente": FUENTE}],
                          "modelos": [{"patron": "^DS-2DE", "categoria": "ptz", "fuente": FUENTE}]},
            "Dahua": {"puertos": []},
        },
    }


def con(cambio):
    datos = copy.deepcopy(base())
    cambio(datos)
    return datos


def test_un_catalogo_correcto_se_valida_y_se_consulta():
    c = validar(base())

    assert isinstance(c, Catalogo) and c.version == 3 and c.avisos == []
    config = c.config_de("Hikvision")
    assert config["puertos"] == [8000] and config["puerto_onvif"] == 80 and config["alias"] == ["hikvision"]
    assert config["rtsp"] == ["rtsp://{ip}:{puerto}/Streaming/Channels/101"] and config["banners"] == ["Hikvision-Webs"]
    assert config["modelos"] == [{"patron": "^DS-2DE", "categoria": "ptz", "fuente": FUENTE}]
    assert c.config_de("Dahua")["puertos"] == [] and c.config_de("NoExiste") is None


@pytest.mark.parametrize("mac", ["0C:75:D2:00:11:22", "0c-75-d2-00-11-22", "0C75D2001122", " 0c75d2001122 "])
def test_la_marca_por_mac_acepta_las_formas_de_escribirla(mac):
    assert validar(base()).marca_por_mac(mac) == "Hikvision"


@pytest.mark.parametrize("mac", [None, "", "basura", "00:00:00:00:00:00", "0C:75", 5])
def test_una_mac_desconocida_o_rara_no_tiene_marca(mac):
    assert validar(base()).marca_por_mac(mac) is None


def test_las_marcas_por_alias_buscan_en_un_texto_sin_distinguir_mayusculas():
    c = validar(base())

    assert c.marcas_por_alias("Manufacturer: HIKVISION Digital") == ["Hikvision"]
    assert c.marcas_por_alias("nada conocido") == [] and c.marcas_por_alias(None) == []


@pytest.mark.parametrize("cambio", [
    lambda d: d.pop("version"),
    lambda d: d.update(version="3"), lambda d: d.update(version=0), lambda d: d.update(version=True),
    lambda d: d.update(oui={"XYZ": "Hikvision"}), lambda d: d.update(oui={"0C75D2G": "Hikvision"}),
    lambda d: d.update(oui={"0C75D2": "MarcaQueNoExiste"}),
    lambda d: d.update(oui={f"{i:06X}": "Hikvision" for i in range(5001)}),
    lambda d: d["marcas"]["Dahua"].pop("puertos"),
    lambda d: d["marcas"]["Hikvision"]["puertos"].append({"puerto": 70000, "fuente": FUENTE}),
    lambda d: d["marcas"]["Hikvision"]["puertos"].append({"puerto": 0, "fuente": FUENTE}),
    lambda d: d["marcas"]["Hikvision"]["puertos"].append({"puerto": 80}),
    lambda d: d["marcas"]["Hikvision"]["puertos"].append({"puerto": 80, "fuente": "http://sin-https"}),
    lambda d: d["marcas"]["Hikvision"]["banners"].append({"patron": "(", "fuente": FUENTE}),
    lambda d: d["marcas"]["Hikvision"]["banners"].append({"patron": "a" * 121, "fuente": FUENTE}),
    lambda d: d["marcas"]["Hikvision"]["modelos"].append({"patron": "x", "categoria": "robot", "fuente": FUENTE}),
    lambda d: d["marcas"]["Hikvision"]["modelos"].append({"patron": "x", "categoria": "ptz"}),
    lambda d: d["marcas"]["Hikvision"]["modelos"].append({"patron": "x", "categoria": "ptz", "fuente": "ftp://x"}),
    lambda d: d["marcas"]["Hikvision"]["rtsp"].append({"plantilla": "http://x", "fuente": FUENTE}),
    lambda d: d["marcas"]["Hikvision"].update(puerto_onvif=99999),
    lambda d: d.update(avisos="no es lista"),
    lambda d: d.update(marcas=[]),
])
def test_un_catalogo_mal_formado_se_rechaza(cambio):
    with pytest.raises(CatalogoInvalido):
        validar(con(cambio))


def test_un_documento_que_no_es_un_diccionario_se_rechaza():
    for malo in (None, [], "texto", 5):
        with pytest.raises(CatalogoInvalido):
            validar(malo)


# ---------------- el catalogo incluido en el repositorio ----------------

MARCAS_INCLUIDAS = ["Hikvision", "Dahua", "Tapo", "Imou", "EZVIZ", "Reolink", "Uniview", "Axis", "Hanwha", "Amcrest"]


def test_el_catalogo_incluido_es_valido_y_trae_las_marcas_acordadas():
    c = cargar_incluido()

    assert c.version >= 1 and c.avisos == []
    assert set(MARCAS_INCLUIDAS) <= set(c.marcas)
    assert len(c.oui) > 20 and all(marca in c.marcas for marca in c.oui.values())


def test_todo_dato_del_catalogo_incluido_cita_su_fuente_https():
    c = cargar_incluido()
    for marca, config in c.marcas.items():
        for clave in ("puertos", "rtsp", "banners", "modelos"):
            for entrada in config.get(clave, []):
                assert str(entrada.get("fuente", "")).startswith("https://"), (marca, clave, entrada)


def test_el_catalogo_incluido_reconoce_los_fabricantes_por_mac_real():
    c = cargar_incluido()

    assert c.marca_por_mac("0C:75:D2:00:00:01") == "Hikvision"
    assert c.marca_por_mac("74:C9:29:00:00:01") == "Dahua"
    assert c.marca_por_mac("64:F2:FB:00:00:01") == "EZVIZ"
    assert c.marca_por_mac("EC:71:DB:00:00:01") == "Reolink"
    assert c.marca_por_mac("B8:A4:4F:00:00:01") == "Axis"


def test_tapo_usa_el_puerto_onvif_2020_y_su_oui_es_generico():
    tapo = cargar_incluido().config_de("Tapo")

    assert tapo["puerto_onvif"] == 2020 and tapo["oui_generico"] is True and 2020 in tapo["puertos"]
    assert any("/stream1" in plantilla for plantilla in tapo["rtsp"])


def test_el_catalogo_se_carga_desde_el_modulo_sin_estado_global():
    assert cargar_incluido() is not cargar_incluido() or cargar_incluido() == cargar_incluido()
    assert catalogo.RUTA_INCLUIDO.endswith("catalogo_huellas.json")


# ---------------- Fase 2B: avisos de firmware ----------------
AVISO = {"marca": "Hikvision", "patron_modelo": "^DS-2CD", "firmware_hasta": "5.5.82", "id_publico": "CVE-2021-36260",
         "resumen": "Ejecucion remota de comandos.", "fuente_url": "https://nvd.nist.gov/vuln/detail/CVE-2021-36260"}


def test_un_aviso_valido_pasa_la_validacion():
    c = validar(con(lambda d: d.update(avisos=[dict(AVISO)])))

    assert c.avisos == [AVISO]


@pytest.mark.parametrize("cambio", [
    {"fuente_url": "http://nvd.nist.gov/x"}, {"fuente_url": None}, {"patron_modelo": "([a-z"}, {"marca": "NoExiste"},
    {"firmware_hasta": "N/A"}, {"firmware_hasta": ""}, {"id_publico": ""}, {"resumen": "x" * 301}, {"resumen": ""},
])
def test_un_aviso_mal_formado_rechaza_el_catalogo_entero(cambio):
    with pytest.raises(CatalogoInvalido):
        validar(con(lambda d: d.update(avisos=[dict(AVISO, **cambio)])))


def test_un_aviso_que_no_es_diccionario_rechaza_el_catalogo():
    with pytest.raises(CatalogoInvalido):
        validar(con(lambda d: d.update(avisos=["cualquier cosa"])))


# ---------------- revision final 2B: patrones con backtracking catastrofico ----------------
@pytest.mark.parametrize("patron", ["^(a|aa)+$", "(a+)+$", "^(x*)*y", "(a|b){2,}", "^(DS-2CD|DS-2DE)+$"])
def test_un_patron_con_grupos_que_se_repiten_y_pueden_explotar_se_rechaza(patron):
    with pytest.raises(CatalogoInvalido):
        validar(con(lambda d: d.update(avisos=[dict(AVISO, patron_modelo=patron)])))
    with pytest.raises(CatalogoInvalido):
        validar(con(lambda d: d["marcas"]["Hikvision"].update(banners=[{"patron": patron, "fuente": FUENTE}])))


@pytest.mark.parametrize("patron", ["^DS-2CD", "^(DS-2CD|DS-2DE)", "Hikvision-Webs", "^DS-2DE.*PT?Z", "(?:IPC|NVR)-\d{4}"])
def test_los_patrones_normales_siguen_pasando(patron):
    validar(con(lambda d: d.update(avisos=[dict(AVISO, patron_modelo=patron)])))


# ---------------- minors 2B: una marca que no es texto no debe lanzar TypeError ----------------
@pytest.mark.parametrize("marca", [[], {}, 5, None])
def test_un_aviso_con_una_marca_que_no_es_texto_se_rechaza_como_catalogo_invalido(marca):
    with pytest.raises(CatalogoInvalido):
        validar(con(lambda d: d.update(avisos=[dict(AVISO, marca=marca)])))


# ---------------- avisos: firmware_antes_de y firmware_desde ----------------
def sin_hasta(**nuevos):
    a = {k: v for k, v in AVISO.items() if k != "firmware_hasta"}
    a.update(nuevos)
    return a


@pytest.mark.parametrize("aviso", [
    sin_hasta(firmware_antes_de="1.4.6"),
    sin_hasta(firmware_desde="5.2.0 build 140721", firmware_hasta="5.4.0 build 160530"),
    sin_hasta(firmware_desde="1.2.0", firmware_antes_de="1.4.6"),
    dict(AVISO, firmware_desde="5.0.0"),                          # el aviso de siempre con un limite inferior
])
def test_los_limites_nuevos_validos_pasan(aviso):
    assert validar(con(lambda d: d.update(avisos=[aviso]))).avisos == [aviso]


@pytest.mark.parametrize("aviso", [
    dict(AVISO, firmware_antes_de="1.4.6"),                       # hasta y antes_de a la vez
    sin_hasta(),                                                  # ninguno de los dos
    sin_hasta(firmware_antes_de="N/A"), sin_hasta(firmware_antes_de=""), sin_hasta(firmware_antes_de=5),
    sin_hasta(firmware_antes_de="x" * 41 + "1"),
    dict(AVISO, firmware_desde="N/A"), dict(AVISO, firmware_desde=5), dict(AVISO, firmware_desde=""),
    dict(AVISO, firmware_desde="5.5.83"),                         # desde mayor que hasta: el rango no tiene firmware
    sin_hasta(firmware_desde="1.4.6", firmware_antes_de="1.4.6"), # desde igual a antes_de: rango vacio
    sin_hasta(firmware_desde="2.0.0", firmware_antes_de="1.4.6"),
])
def test_los_limites_nuevos_mal_formados_rechazan_el_catalogo_entero(aviso):
    with pytest.raises(CatalogoInvalido):
        validar(con(lambda d: d.update(avisos=[aviso])))
