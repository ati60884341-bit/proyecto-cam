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
