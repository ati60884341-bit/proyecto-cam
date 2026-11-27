import json
from datetime import datetime
from pathlib import Path

import pytest

from app.services.asistente_reglas import interpretar_pregunta

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
AHORA = datetime(2026, 11, 27, 12, 0)
DESARROLLO = Path(__file__).resolve().parents[2] / "scripts" / "data" / "preguntas_asistente.json"


def _p(texto, zonas=ZONAS, ahora=AHORA):
    return interpretar_pregunta(texto, zonas, ahora)


def test_regresion_sobre_el_dataset_de_desarrollo():
    """Las reglas se escribieron mirando estas 44 preguntas: deben acertarlas
    todas. La cifra honesta de la tesis sale del conjunto de prueba aparte."""
    for item in json.loads(DESARROLLO.read_text(encoding="utf-8")):
        esperado = (item["herramienta"], item["argumentos"])
        assert _p(item["pregunta"]) == esperado, item["pregunta"]


@pytest.mark.parametrize("texto, minutos", [
    ("¿qué pasó en la última hora?", 60),
    ("incidencias de la ultima media hora", 30),
    ("incidencias hace media hora", 30),
    ("incidencias hace una hora", 60),
    ("incidencias hace 2 horas", 120),
    ("incidencias de los últimos 45 minutos", 45),
    ("incidencias de las últimas dos horas", 120),
    ("incidencias de las últimas doce horas", 720),
    ("incidencias del último día", 1440),
    ("incidencias de las últimas 24 horas", 1440),
    ("incidencias de los últimos 90 minutos", 90),
])
def test_expresiones_de_tiempo_se_traducen_a_minutos_atras(texto, minutos):
    assert _p(texto)[1] == {"minutos_atras": minutos}


def test_hoy_es_desde_la_medianoche():
    assert _p("¿hubo incidencias hoy?")[1] == {"minutos_atras": 720}  # 12:00 -> 720 min


def test_hoy_justo_despues_de_medianoche_nunca_da_cero():
    assert _p("¿hubo incidencias hoy?", ahora=datetime(2026, 11, 27, 0, 0))[1] == {"minutos_atras": 1}


def test_cifra_explicita_gana_sobre_hoy():
    assert _p("zona más problemática hoy en las últimas 24 horas")[1] == {"minutos_atras": 1440}


@pytest.mark.parametrize("texto", [
    "¿qué pasó ayer en el patio?", "incidencias de esta semana", "¿qué pasó anoche?",
    "incidencias del mes pasado", "incidencias de la última semana",
])
def test_tiempo_no_soportado_no_se_ignora_en_silencio(texto):
    """'ayer' ignorado devolveria TODO el historial como si fuera ayer."""
    assert _p(texto) is None


@pytest.mark.parametrize("texto", ["incidencias hace 0 minutos", "incidencias de los últimos 99999999 minutos"])
def test_ventana_cero_o_absurda_no_se_interpreta(texto):
    assert _p(texto) is None


@pytest.mark.parametrize("texto, zona", [
    ("incidencias en el PATIO", "Patio"),
    ("incidencias del estacionamiento", "Estacionamiento"),
    ("incidencias en el ingreso", "Ingreso"),
])
def test_zona_se_reconoce_sin_importar_mayusculas_ni_tildes(texto, zona):
    assert _p(texto)[1] == {"zona": zona}


def test_zona_con_tilde_en_el_nombre_de_la_bd():
    assert _p("incidencias en el pasillo", zonas=["Pasillo Central"]) == ("listar_incidencias", {})
    assert _p("incidencias en el pasillo central", zonas=["Pasillo Central"])[1] == {"zona": "Pasillo Central"}
    assert _p("incidencias en la bodega", zonas=["Bodega Níquel"]) == ("listar_incidencias", {})
    assert _p("incidencias en bodega niquel", zonas=["Bodega Níquel"])[1] == {"zona": "Bodega Níquel"}


def test_dos_zonas_en_la_misma_pregunta_no_se_adivinan():
    """Las herramientas aceptan una sola zona: elegir una respondería a medias."""
    assert _p("¿qué pasó en el patio y en el ingreso?") is None


def test_sin_lista_de_zonas_no_hay_filtro_de_zona():
    assert _p("incidencias en el patio", zonas=[]) == ("listar_incidencias", {})


@pytest.mark.parametrize("texto, herramienta", [
    ("¿cuántas fotos hay del ingreso?", "listar_evidencias"),          # evidencias gana a "cuántas"
    ("¿quién estuvo de turno en el patio?", "listar_historial_turnos"),  # turno gana a todo
    ("¿cuántas evidencias hubo por zona?", "listar_evidencias"),
    ("¿cuántos sabotajes hubo en total?", "contar_incidencias_por_tipo"),
    ("total de pánicos en la última hora", "contar_incidencias_por_tipo"),
    ("dame el conteo de sabotajes del ingreso", "contar_incidencias_por_tipo"),
    ("¿en qué zona hubo más incidencias?", "contar_incidencias_por_zona"),
    ("¿dónde hubo más alertas?", "contar_incidencias_por_zona"),
    ("incidencias por zona", "contar_incidencias_por_zona"),
    ("cuéntame qué pasó en el ingreso", "listar_incidencias"),          # "cuéntame" no es "cuenta"
    ("¿qué eventos hubo en total en los últimos 10 minutos?", "listar_incidencias"),
    ("¿alguna novedad?", "listar_incidencias"),
    ("¿se guardó algún video?", "listar_evidencias"),
])
def test_prioridad_entre_herramientas(texto, herramienta):
    assert _p(texto)[0] == herramienta


def test_herramientas_sin_zona_no_reciben_zona():
    """listar_historial_turnos y contar_incidencias_por_zona no filtran por
    zona: pasarla seria una promesa falsa."""
    assert _p("¿quién estuvo de turno en el patio?") == ("listar_historial_turnos", {})


@pytest.mark.parametrize("texto", [
    "¿cuál es la capital de Francia?", "cuéntame un chiste", "¿qué hora es?",
    "¿cómo está el clima hoy?", "", "   ", "hola",
])
def test_fuera_de_dominio_devuelve_None(texto):
    assert _p(texto) is None


def test_argumentos_solo_incluyen_lo_que_se_pidio():
    assert _p("dame las últimas incidencias") == ("listar_incidencias", {})


def test_toda_herramienta_que_elige_el_clasificador_esta_en_la_lista_blanca_de_lectura():
    from app.services.asistente_herramientas import NOMBRES_HERRAMIENTAS

    for archivo in ("preguntas_asistente.json", "preguntas_asistente_prueba.json"):
        for item in json.loads((DESARROLLO.parent / archivo).read_text(encoding="utf-8")):
            eleccion = _p(item["pregunta"])
            assert eleccion is None or eleccion[0] in NOMBRES_HERRAMIENTAS, item["pregunta"]
