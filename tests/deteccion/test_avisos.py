"""Radar Fase 2B: avisos de firmware. Son SUGERENCIAS con su fuente, nunca certezas; el catalogo incluido no trae ninguno."""
import copy

import pytest

from app.deteccion import avisos
from app.deteccion.catalogo import cargar_incluido, validar

FUENTE = "https://ejemplo.org/doc"
AVISO = {"marca": "Hikvision", "patron_modelo": "^DS-2CD", "firmware_hasta": "5.5.82", "id_publico": "CVE-2021-36260",
         "resumen": "Ejecucion remota de comandos.", "fuente_url": "https://nvd.nist.gov/vuln/detail/CVE-2021-36260"}


def catalogo(*lista):
    return validar({
        "version": 1, "generado": "2026-12-12", "avisos": list(lista), "oui": {},
        "marcas": {"Hikvision": {"puertos": [{"puerto": 8000, "fuente": FUENTE}]},
                   "Dahua": {"puertos": [{"puerto": 37777, "fuente": FUENTE}]}},
    })


@pytest.mark.parametrize("firmware,estado", [("5.5.82", "aviso"), ("5.4.0", "aviso"), ("5.5.83", "sin_avisos"),
                                              ("5.6.0", "sin_avisos")])
def test_firmware_igual_o_menor_avisa_y_mayor_no(firmware, estado):
    assert avisos.evaluar(catalogo(AVISO), "Hikvision", "DS-2CD2042", firmware)["estado"] == estado


@pytest.mark.parametrize("firmware,estado", [("V5.5.82 build 190121", "aviso"), ("V5.5.83 build 190121", "sin_avisos"),
                                              ("5.5", "aviso")])
def test_el_formato_raro_de_firmware_se_compara_por_prefijo(firmware, estado):
    assert avisos.evaluar(catalogo(AVISO), "Hikvision", "DS-2CD2042", firmware)["estado"] == estado


@pytest.mark.parametrize("firmware", ["", None, "N/A", "desconocido"])
def test_firmware_vacio_none_o_sin_digitos_es_no_evaluable(firmware):
    r = avisos.evaluar(catalogo(AVISO), "Hikvision", "DS-2CD2042", firmware)

    assert r["estado"] == "no_evaluable"
    assert "falta usuario y clave" in avisos.texto_para_tarjeta(r)


def test_modelo_none_es_no_evaluable_y_modelo_que_no_coincide_es_sin_avisos():
    assert avisos.evaluar(catalogo(AVISO), "Hikvision", None, "5.4.0")["estado"] == "no_evaluable"
    assert avisos.evaluar(catalogo(AVISO), "Hikvision", "DS-2DE7", "5.4.0")["estado"] == "sin_avisos"


def test_la_marca_no_distingue_mayusculas_y_otra_marca_no_avisa_ni_pide_evaluar():
    assert avisos.evaluar(catalogo(AVISO), "HIKVISION", "DS-2CD2042", "5.4.0")["estado"] == "aviso"
    otra = avisos.evaluar(catalogo(AVISO), "Dahua", "X", "")

    assert otra["estado"] == "sin_avisos" and avisos.texto_para_tarjeta(otra) == ""
    assert avisos.evaluar(catalogo(AVISO), None, "DS-2CD2042", "5.4.0")["estado"] == "sin_avisos"


def test_el_catalogo_incluido_no_trae_avisos_y_no_muestra_nada():
    r = avisos.evaluar(cargar_incluido(), "Hikvision", "DS-2CD2042", "")

    assert r["estado"] == "sin_avisos" and avisos.texto_para_tarjeta(r) == ""


def test_el_texto_de_la_tarjeta_trae_la_fuente_y_limpia_los_caracteres_de_control():
    sucio = dict(AVISO, resumen="Falla " + chr(27) + "[31m grave")
    r = avisos.evaluar(catalogo(sucio), "Hikvision", "DS-2CD2042", "5.4.0")

    texto = avisos.texto_para_tarjeta(r)

    assert "Posible vulnerabilidad conocida" in texto and "CVE-2021-36260" in texto and AVISO["fuente_url"] in texto
    assert chr(27) not in texto


def test_el_patron_de_modelo_no_distingue_mayusculas_como_las_reglas_de_huella():
    minusculas = dict(AVISO, patron_modelo="^ds-2cd")

    assert avisos.evaluar(catalogo(minusculas), "Hikvision", "DS-2CD2042", "5.4.0")["estado"] == "aviso"


def test_varios_avisos_se_separan_en_lineas():
    otro = dict(AVISO, id_publico="CVE-2099-0001")

    texto = avisos.texto_para_tarjeta(avisos.evaluar(catalogo(AVISO, otro), "Hikvision", "DS-2CD2042", "5.4.0"))

    assert texto.count("\n") == 1 and "CVE-2021-36260" in texto.split("\n")[0] and "CVE-2099-0001" in texto.split("\n")[1]


# ---------------- limites exclusivo («antes de X») e inferior («desde X») ----------------
def con_limites(**limites):
    """Un aviso de Hikvision sin firmware_hasta y con los limites dados."""
    a = {k: v for k, v in AVISO.items() if k != "firmware_hasta"}
    a.update(limites)
    return a


def estado(aviso, firmware, modelo="DS-2CD2042"):
    return avisos.evaluar(catalogo(aviso), "Hikvision", modelo, firmware)["estado"]


@pytest.mark.parametrize("firmware,esperado", [
    ("1.3.9", "aviso"), ("1.4.5", "aviso"), ("1.4.5 Build 260101 Rel.1n", "aviso"),
    ("1.4.6", "sin_avisos"),                                      # la version corregida NO se marca
    ("1.4.6 Build 260709 Rel.27675n", "sin_avisos"), ("1.5.0", "sin_avisos"),
])
def test_antes_de_es_estrictamente_menor_y_no_marca_la_version_corregida(firmware, esperado):
    assert estado(con_limites(firmware_antes_de="1.4.6"), firmware) == esperado


@pytest.mark.parametrize("firmware,esperado", [
    ("V5.1.9 build 130101", "sin_avisos"),                         # anterior al rango
    ("V5.2.0 build 140720", "sin_avisos"),                         # un build antes del inicio
    ("V5.2.0 build 140721", "aviso"), ("V5.3.0 build 150101", "aviso"), ("V5.4.0 build 160530", "aviso"),
    ("V5.4.0 build 160531", "sin_avisos"), ("V5.5.0 build 170101", "sin_avisos"),
])
def test_desde_y_hasta_marcan_solo_el_rango_cerrado(firmware, esperado):
    aviso = con_limites(firmware_desde="5.2.0 build 140721", firmware_hasta="5.4.0 build 160530")

    assert estado(aviso, firmware) == esperado


@pytest.mark.parametrize("firmware,esperado", [("1.1.9", "sin_avisos"), ("1.2.0", "aviso"), ("1.4.5", "aviso"),
                                               ("1.4.6", "sin_avisos")])
def test_desde_y_antes_de_se_combinan(firmware, esperado):
    assert estado(con_limites(firmware_desde="1.2.0", firmware_antes_de="1.4.6"), firmware) == esperado


@pytest.mark.parametrize("firmware", ["", None, "N/A"])
def test_con_los_limites_nuevos_sin_firmware_sigue_siendo_no_evaluable(firmware):
    assert estado(con_limites(firmware_antes_de="1.4.6"), firmware) == "no_evaluable"
    assert estado(con_limites(firmware_desde="1.2.0", firmware_hasta="1.4.6"), firmware) == "no_evaluable"


def test_el_limite_inferior_no_cambia_el_modelo_que_no_coincide():
    assert estado(con_limites(firmware_antes_de="1.4.6"), "1.4.0", modelo="DS-2DE7") == "sin_avisos"


def test_dos_avisos_iguales_por_series_que_se_solapan_salen_una_sola_vez_en_la_tarjeta():
    """Las series de un fabricante pueden solaparse (DS-2CD4x2xFWD y DS-2CD4xx5): el mismo aviso no debe repetirse."""
    a = con_limites(patron_modelo="^DS-2CD4", firmware_desde="5.2.0", firmware_hasta="5.4.0")
    b = con_limites(patron_modelo="^DS-2CD41", firmware_desde="5.2.0", firmware_hasta="5.4.0")

    texto = avisos.texto_para_tarjeta(avisos.evaluar(catalogo(a, b), "Hikvision", "DS-2CD4125FWD", "5.3.0"))

    assert len(texto.split("\n")) == 1 and "CVE-2021-36260" in texto
