"""Radar, Tarea 11: la evaluacion sobre dispositivos simulados (honesta: simulacion, no equipos reales) y la documentacion."""
import json
import os
from pathlib import Path

import pytest

from app.deteccion.catalogo import cargar_incluido, validar
from scripts import evaluar_deteccion as ev

RAIZ = Path(__file__).resolve().parents[2]
ITEMS = json.loads((RAIZ / "scripts" / "data" / "dispositivos_simulados.json").read_text(encoding="utf-8"))
F = "https://ejemplo.org/doc"
CAT = validar({"version": 1, "generado": "2026-11-29", "avisos": [], "oui": {"A41437": "Hikvision"},
               "marcas": {"Hikvision": {"alias": ["hikvision"], "puertos": [{"puerto": 8000, "fuente": F}]},
                          "Dahua": {"alias": ["dahua"], "puertos": []}}})


# ---------------- el conjunto ----------------

def test_el_conjunto_tiene_al_menos_30_dispositivos_8_marcas_y_los_tres_escenarios():
    marcas = {i["esperado"]["marca"] for i in ITEMS} - {"Desconocida"}

    assert len(ITEMS) >= 30 and len(marcas) >= 8
    assert {i["escenario"] for i in ITEMS} == set(ev.ESCENARIOS)


def test_cubre_las_categorias_de_equipos():
    assert {i["esperado"]["categoria"] for i in ITEMS} >= {"fija", "ptz", "nvr", "dvr", "desconocida"}


def test_cada_item_cita_su_fuente_https_o_se_declara_sintetico():
    for i in ITEMS:
        assert i["fuente"] == "sintetico" or i["fuente"].startswith("https://"), i["id"]
        assert i["id"] and set(i["esperado"]) == {"marca", "modelo", "categoria"} and "ip" in i["crudo"]
    assert len({i["id"] for i in ITEMS}) == len(ITEMS)


def test_hay_casos_adversarios_y_estan_marcados():
    assert sum(1 for i in ITEMS if i.get("adversarial")) >= 4


# ---------------- evaluar ----------------

def test_evaluar_cuenta_correctos_por_confirmar_y_erroneos():
    items = [
        {"id": "a", "escenario": "sin_clave", "crudo": {"ip": "192.168.1.5", "mac": "A4:14:37:00:00:01"},
         "esperado": {"marca": "Hikvision", "modelo": "X1", "categoria": "fija"}},
        {"id": "b", "escenario": "sin_clave", "crudo": {"ip": "192.168.1.6", "mac": "A4:14:37:00:00:02",
                                                          "rtsp": {"codigo": 401, "server": "Dahua Rtsp Server"}},
         "esperado": {"marca": "Desconocida", "modelo": None, "categoria": "desconocida"}},
        {"id": "c", "escenario": "con_clave", "crudo": {"ip": "192.168.1.7", "mac": "A4:14:37:00:00:03"},
         "esperado": {"marca": "Dahua", "modelo": None, "categoria": "desconocida"}},
    ]

    r = ev.evaluar(items, CAT)

    marca = r["por_campo"]["marca"]
    assert marca["sin_clave"] == {"total": 2, "correctos": 2, "por_confirmar": 0, "erroneos": 0}
    assert marca["con_clave"] == {"total": 1, "correctos": 0, "por_confirmar": 0, "erroneos": 1}
    assert r["por_campo"]["modelo"]["sin_clave"]["por_confirmar"] == 1       # 'a': esperado X1, no lo sabe
    assert [e["id"] for e in r["errores"] if e["campo"] == "marca"] == ["c"] and r["total"] == 3


@pytest.mark.parametrize("campo, esperado, obtenido, resultado", [
    ("marca", "Hikvision", "Hikvision", "correcto"), ("marca", "Hikvision", "Desconocida", "por_confirmar"),
    ("marca", "Hikvision", "Dahua", "erroneo"), ("marca", "Desconocida", "Desconocida", "correcto"),
    ("marca", "Desconocida", "Dahua", "erroneo"),
    ("modelo", "DS-2CD", "ds-2cd", "correcto"), ("modelo", "DS-2CD", None, "por_confirmar"),
    ("modelo", "DS-2CD", "DS-7", "erroneo"), ("modelo", None, None, "correcto"), ("modelo", None, "algo", "erroneo"),
    ("categoria", "ptz", "ptz", "correcto"), ("categoria", "ptz", "camara", "por_confirmar"),
    ("categoria", "ptz", "desconocida", "por_confirmar"), ("categoria", "dvr", "nvr", "erroneo"),
    ("categoria", "fija", "ptz", "erroneo"),
])
def test_clasificar(campo, esperado, obtenido, resultado):
    assert ev.clasificar(campo, esperado, obtenido) == resultado


# ---------------- sobre el catalogo incluido ----------------

@pytest.fixture(scope="module")
def evaluacion():
    return ev.evaluar(ITEMS, cargar_incluido())


def test_ninguna_marca_erronea_en_todo_el_conjunto(evaluacion):
    assert [e for e in evaluacion["errores"] if e["campo"] == "marca"] == []


def test_ningun_caso_adversario_nombra_una_marca_equivocada(evaluacion):
    adversarios = {i["id"] for i in ITEMS if i.get("adversarial")}

    assert not [e for e in evaluacion["errores"] if e["id"] in adversarios]


def test_el_unico_error_conocido_es_el_dvr_que_se_ve_como_nvr(evaluacion):
    assert [(e["id"], e["campo"]) for e in evaluacion["errores"]] == [
        ("dvr_8_canales_se_ve_como_nvr_sin_regla_de_modelo", "categoria")]


def test_con_credenciales_marca_y_modelo_salen_exactos(evaluacion):
    assert evaluacion["por_campo"]["marca"]["con_clave"]["correctos"] == evaluacion["por_campo"]["marca"]["con_clave"]["total"]
    assert evaluacion["por_campo"]["modelo"]["con_clave"]["correctos"] == evaluacion["por_campo"]["modelo"]["con_clave"]["total"]


def test_el_reporte_declara_que_es_simulacion_y_trae_las_tablas(evaluacion):
    texto = ev.reporte(evaluacion, cargar_incluido(), ITEMS)

    assert "simulación escrita por el implementador" in texto and "no está medida" in texto
    for campo in ("Marca", "Modelo", "Categoria"):
        assert f"## {campo}" in texto
    assert "| sin_clave |" in texto and "| onvif_apagado |" in texto and "PESOS" in texto and "UMBRAL" in texto


def test_el_reporte_generado_esta_en_docs():
    ruta = RAIZ / "docs" / "resultados" / "evaluacion_deteccion.md"

    assert ruta.exists() and "simulación escrita por el implementador" in ruta.read_text(encoding="utf-8")


# ---------------- documentacion ----------------

def _seccion_5d():
    texto = (RAIZ / "README.md").read_text(encoding="utf-8")
    seccion = texto[texto.index("## 5d. Radar de cámaras"):]
    return seccion[:seccion.index("\n## 6.")]


def test_el_readme_describe_el_radar_sus_limites_y_enlaza_la_guia():
    seccion = _seccion_5d()

    for punto in ("Buscar cámaras (Radar)", "17_camaras_perfil.sql", "no está medida", "prueba_manual_deteccion.md",
                  "analógicas", "ONVIF apagado", "Administrador", "a mano", "evaluacion_deteccion.md"):
        assert punto in seccion, punto


def test_la_guia_de_prueba_manual_cubre_lo_que_no_se_pudo_probar():
    guia = (RAIZ / "docs" / "resultados" / "prueba_manual_deteccion.md").read_text(encoding="utf-8")

    for paso in ("17_camaras_perfil.sql", "Tapo", "Imou", "Hikvision", "DVR", "NVR", "ONVIF apagado", "jarvis, busca cámaras",
                 "clave no aparece", "Cancelar", "cierra el diálogo"):
        assert paso in guia, paso
