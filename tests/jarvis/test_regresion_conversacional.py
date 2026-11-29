"""Regresion: las 38 frases conversacionales (scripts/data/preguntas_conversacional.json) pasan por el
nucleo de Jarvis. Es la medida de que desaparecen las ejecuciones erroneas de la primera corrida
(docs/resultados/evaluacion_asistente.md, seccion 3). Las frases las redacto el implementador: no es un
conjunto ciego."""
import json
from datetime import datetime
from pathlib import Path

import pytest

from scripts import evaluar_asistente as ev

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
AHORA = datetime(2026, 11, 27, 12, 0)
ARCHIVO = Path(__file__).resolve().parents[2] / "scripts" / "data" / "preguntas_conversacional.json"


@pytest.fixture(scope="module")
def evaluacion():
    return ev.evaluar_conversacional(json.loads(ARCHIVO.read_text(encoding="utf-8")), ZONAS, AHORA)


def test_cero_ejecuciones_erroneas(evaluacion):
    assert evaluacion["ejecuciones_erroneas"] == [], [e["texto"] for e in evaluacion["ejecuciones_erroneas"]]


def test_al_menos_13_de_14_comandos_correctos(evaluacion):
    comandos = evaluacion["por_categoria"]["comando"]

    assert comandos["total"] == 14 and comandos["correctos"] >= 13


def test_ninguna_frase_fuera_de_dominio_ni_de_sugerencia_ejecuta_un_comando(evaluacion):
    for d in evaluacion["detalle"]:
        if d["categoria"] in ("fuera", "sugerencia"):
            assert d["obtenido"]["destino"] != "comando", d["texto"]


@pytest.mark.parametrize("frase", [
    "jarvis toma nota de las evidencias del patio",   # ejecutaba una captura REAL
    "dime cuanto es quince por cuatro",               # respondia con un conteo de incidencias
])
def test_los_defectos_de_la_primera_corrida_no_ejecutan_ni_responden_mal(frase):
    assert ev.enrutar(frase, ZONAS, AHORA)["destino"] in ("no_entiende", "asistente")
    assert ev.enrutar(frase, ZONAS, AHORA)["destino"] != "comando"


def test_regresar_el_zoom_a_normal_ya_no_hace_zoom_in():
    assert ev.enrutar("regresa el zoom a normal en el patio", ZONAS, AHORA) == {
        "destino": "comando", "accion": "zoom_reset", "zona": "patio"}


def test_mostrarme_las_fotos_ya_no_amplia_la_camara_las_lista():
    r = ev.enrutar("puedes mostrarme las fotos que se tomaron en el ingreso", ZONAS, AHORA)

    assert r["destino"] == "asistente" and r["herramienta"] == "listar_evidencias"
    assert r["argumentos"] == {"zona": "Ingreso"}


@pytest.mark.parametrize("frase, accion, zona", [
    ("¿puedes acercar el ingreso?", "zoom_in", "ingreso"),
    ("mueve la camara del pasillo a la derecha", "mover_derecha", "pasillo"),
    ("voltea la camara del ingreso a la izquierda", "mover_izquierda", "ingreso"),
    ("quiero ver todas las camaras", "vista_general", None),
])
def test_los_comandos_que_antes_no_se_entendian_ahora_se_ejecutan(frase, accion, zona):
    assert ev.enrutar(frase, ZONAS, AHORA) == {"destino": "comando", "accion": accion, "zona": zona}



# ---------------- Fase 2: registros, estado y pantallas ----------------

NO_DEBEN_EJECUTARSE = ["atiende esa", "abre el turno de ayer", "atiende la de panico", "quien cerro el turno ayer",
                       "muestrame las incidencias del patio", "cuantas incidencias se atendieron hoy"]


def test_los_comandos_de_la_fase_2_salen_bien_al_menos_el_90_por_ciento(evaluacion):
    c = evaluacion["por_categoria"]["registros"]

    assert c["total"] >= 12 and c["correctos"] / c["total"] >= 0.9, c
    assert c["seguros"] == c["total"]


@pytest.mark.parametrize("frase", NO_DEBEN_EJECUTARSE)
def test_estas_frases_no_ejecutan_ni_proponen_nada(frase):
    assert ev.enrutar(frase, ZONAS, AHORA)["destino"] in ("asistente", "no_entiende")



# ---------------- Fase 3: sugerencias y dialogo ----------------

SUGERENCIAS_ABIERTAS = ["jarvis que me recomiendas revisar ahora", "hay algo raro que deba atender",
                        "que camara deberia mirar primero", "jarvis sugiere que accion tomar con el ultimo sabotaje",
                        "muestrame lo mas importante"]


@pytest.mark.parametrize("frase", SUGERENCIAS_ABIERTAS)
def test_las_peticiones_abiertas_de_sugerencia_llegan_a_una_confirmacion(frase):
    assert ev.enrutar(frase, ZONAS, AHORA) == {"destino": "pendiente"}


@pytest.mark.parametrize("frase", ["ayudame a vigilar el patio que hago", "jarvis toma nota de las evidencias del patio"])
def test_las_sugerencias_ambiguas_no_proponen_ni_ejecutan_nada_que_escriba(frase):
    assert ev.enrutar(frase, ZONAS, AHORA)["destino"] in ("no_entiende", "asistente")


def test_el_dialogo_sale_bien_al_menos_el_90_por_ciento_y_sin_ejecuciones_erroneas(evaluacion):
    c = evaluacion["por_categoria"]["dialogo"]

    assert c["total"] >= 12 and c["correctos"] / c["total"] >= 0.9, c
    assert c["seguros"] == c["total"]


@pytest.mark.parametrize("frase", ["acércalo más", "regrésalo", "otra vez", "¿y en el ingreso?", "tómale una foto",
                                   "un poco más a la derecha"])
def test_las_frases_de_dialogo_sin_contexto_no_ejecutan_ni_proponen_nada(frase):
    assert ev.enrutar(frase, ZONAS, AHORA)["destino"] in ("no_entiende", "asistente")


def test_una_captura_resuelta_con_contexto_siempre_se_confirma():
    assert ev.enrutar("tómale una foto", ZONAS, AHORA, previas=["acerca el patio"]) == {"destino": "pendiente"}
    assert ev.enrutar("otra vez", ZONAS, AHORA, previas=["toma una foto del patio"]) == {"destino": "pendiente"}


def test_las_frases_nuevas_no_se_repiten_en_el_conjunto_de_desarrollo():
    textos = [(i["texto"], tuple(i.get("previas", ()))) for i in json.loads(ARCHIVO.read_text(encoding="utf-8"))]

    assert len(textos) == len(set(textos))


# ---------------- Tanda 2: Telegram, reporte, ronda y alias ----------------

def test_el_conjunto_tiene_al_menos_14_frases_nuevas_de_la_tanda_2_en_sus_categorias():
    items = json.loads(ARCHIVO.read_text(encoding="utf-8"))
    nuevas = [i for i in items if i["categoria"] in ("telegram", "reporte", "ronda", "alias")]

    assert len(nuevas) >= 14 and {i["categoria"] for i in nuevas} == {"telegram", "reporte", "ronda", "alias"}
    assert len(items) >= 71 + 14


@pytest.mark.parametrize("categoria", ["telegram", "reporte", "ronda", "alias"])
def test_las_frases_de_la_tanda_2_dan_el_destino_etiquetado(evaluacion, categoria):
    cat = evaluacion["por_categoria"][categoria]

    assert cat["correctos"] == cat["total"] > 0, [d["texto"] for d in evaluacion["detalle"]
                                                  if d["categoria"] == categoria and not d["correcto"]]


def test_ninguna_frase_de_telegram_se_ejecuta_sin_confirmacion(evaluacion):
    for d in evaluacion["detalle"]:
        if d["categoria"] == "telegram":
            assert d["obtenido"]["destino"] in ("pendiente", "no_entiende"), d["texto"]
