"""Guardarrail de la narracion: el LLM de 1.5B omite filas, atribuye mal y
escribe basura; el codigo comprueba lo comprobable y, si falla, responde con
una plantilla determinista. Lo que NO comprueba (una cifra real atribuida a
lo que no corresponde) se declara en el reporte, no se promete aqui."""
from datetime import datetime

import pytest

from app.services import asistente_verificacion as v
from scripts.evaluar_asistente import casos_narracion


def _t(h, m):
    return datetime(2026, 11, 27, h, m)


def inc(tipo, zona, h=11, m=20):
    return {"IdIncidencia": 1, "Zona": zona, "Tipo": tipo, "Descripcion": "x", "FechaHora": _t(h, m)}


FUENTE = "Pregunta: p\nEncontré 3 registros.\nDatos: 27/11 11:20 27/11 11:40 27/11 11:50"
TRES = [inc("Amenaza", "Patio", 11, 50), inc("Fatiga", "Patio", 11, 40), inc("Sabotaje", "Patio", 11, 20)]


# ---------------- cifras ----------------

def test_numeros_inventados_compara_por_token():
    fuente = "Encontré 3 registros. Datos: 27/11 11:20"

    assert v.numeros_inventados("Hubo 3 a las 11:20.", fuente) == []
    assert v.numeros_inventados("Hubo 11 y 27.", fuente) == ["11", "27"]
    assert v.numeros_inventados("A las 11:21.", fuente) == ["11:21"]


# ---------------- validar ----------------

def test_una_respuesta_que_cubre_los_hechos_clave_y_no_inventa_cifras_es_valida():
    respuesta = "Hubo una amenaza, fatiga y un sabotaje, todos en el patio."

    assert v.problemas(respuesta, TRES, "listar_incidencias", FUENTE) == []


def test_omitir_un_hecho_clave_es_un_problema():
    problemas = v.problemas("Hubo una amenaza en el patio y fatiga.", TRES, "listar_incidencias", FUENTE)

    assert any("sabotaje" in p.lower() for p in problemas)


def test_una_cifra_que_no_esta_en_los_datos_es_un_problema():
    problemas = v.problemas("Hubo 9 incidencias: amenaza, fatiga y sabotaje en el patio.",
                            TRES, "listar_incidencias", FUENTE)

    assert any("9" in p for p in problemas)


def test_tildes_y_mayusculas_no_importan_al_buscar_hechos():
    fila = [inc("Panico", "Ingreso")]

    assert v.problemas("Un PÁNICO en el INGRESO.", fila, "listar_incidencias", "Encontré 1 registro. 27/11 11:20") == []


def test_solo_se_exigen_los_hechos_de_las_primeras_filas_pero_se_exige_el_total_si_hay_mas():
    filas = [inc("Sabotaje", "Patio", 11, 59 - i) for i in range(8)]
    fuente = "Encontré 8 registros. Se muestran los 10 más recientes."

    sin_total = v.problemas("Hubo sabotajes en el patio.", filas, "listar_incidencias", fuente)
    con_total = v.problemas("Hubo 8 sabotajes en el patio.", filas, "listar_incidencias", fuente)

    assert any("8" in p for p in sin_total)
    assert con_total == []


def test_el_total_se_acepta_escrito_con_letras():
    filas = [inc("Sabotaje", "Patio", 11, 59 - i) for i in range(5)]
    fuente = "Encontré 5 registros."

    assert v.problemas("Hubo cinco sabotajes en el patio.", filas, "listar_incidencias", fuente) == []


def test_si_las_primeras_filas_cubren_todo_no_se_exige_el_total():
    assert v.problemas("Amenaza, fatiga y sabotaje en el patio.", TRES, "listar_incidencias", FUENTE) == []


def test_los_conteos_exigen_cada_categoria_y_cada_total():
    filas = [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 2}]
    fuente = 'Conteo por categoría: 2 categorías.\nDatos: [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 2}]'

    assert v.problemas("4 sabotajes y 2 panicos.", filas, "contar_incidencias_por_tipo", fuente) == []
    omite_total = v.problemas("Hubo sabotajes y panicos.", filas, "contar_incidencias_por_tipo", fuente)
    assert any("4" in p for p in omite_total) and any("2" in p for p in omite_total)
    omite_tipo = v.problemas("4 de sabotaje y 2 en total.", filas, "contar_incidencias_por_tipo", fuente)
    assert any("panico" in p.lower() for p in omite_tipo)


def test_historial_exige_las_duraciones():
    filas = [{"Usuario": "Operador Dos", "DuracionMinutos": 455, "FechaCierre": _t(10, 30)},
             {"Usuario": "Operador Uno", "DuracionMinutos": 480, "FechaCierre": _t(8, 0)}]
    fuente = "Encontré 2 registros. Datos: 455 480 27/11 10:30 27/11 08:00"

    assert v.problemas("Duraron 455 y 480 minutos.", filas, "listar_historial_turnos", fuente) == []
    assert any("480" in p for p in v.problemas("Duraron 455 minutos.", filas, "listar_historial_turnos", fuente))


def test_una_letra_suelta_delata_texto_corrupto():
    """Medido: el 1.5B escribio 'Los ultimos turnos d duraron 455 minutos'. Tenia
    las cifras correctas y habria pasado el verificador."""
    filas = [{"Usuario": "Operador Dos", "DuracionMinutos": 455, "FechaCierre": _t(10, 30)}]
    fuente = "Encontré 1 registro. Datos: 455 27/11 10:30"

    problemas = v.problemas("Los últimos turnos d duraron 455 minutos.", filas, "listar_historial_turnos", fuente)

    assert any("letra suelta" in p and "'d'" in p for p in problemas)


@pytest.mark.parametrize("texto", [
    "Duraron 455 minutos y 480 min.", "Hubo un sabotaje y una amenaza.", "Pasó a las 11:20 en el Patio.",
    "Hubo 2 h de retraso.", "Fueron 4 sabotajes o 2 panicos.",
])
def test_palabras_validas_de_una_letra_y_unidades_no_se_marcan_como_basura(texto):
    filas = [{"Usuario": "u", "DuracionMinutos": 455, "FechaCierre": _t(10, 30)}]
    razones = v.problemas(texto, filas, "listar_historial_turnos", "455 480 4 2 11:20 27/11 10:30")

    assert not any("letra suelta" in r for r in razones)


def test_respuesta_vacia_es_un_problema():
    assert v.problemas("   ", TRES, "listar_incidencias", FUENTE)


# ---------------- plantillas ----------------

def test_plantilla_de_incidencias_lista_las_primeras_filas_y_el_total():
    filas = [inc("Sabotaje", "Patio", 11, 59 - i) for i in range(8)]

    texto = v.plantilla("listar_incidencias", filas)

    assert texto.startswith("Hay 8 incidencias.")
    assert texto.count("Sabotaje en Patio") == v.LIMITE_HECHOS
    assert "27/11 11:59" in texto


def test_plantilla_en_el_tope_de_lectura_dice_al_menos():
    filas = [inc("Sabotaje", "Patio") for _ in range(20)]

    assert v.plantilla("listar_incidencias", filas).startswith("Hay al menos 20 incidencias.")


def test_plantilla_de_una_incidencia_va_en_singular():
    assert v.plantilla("listar_incidencias", [inc("Panico", "Ingreso")]).startswith("Hay 1 incidencia")


def test_plantillas_de_conteo_listan_cada_categoria_con_su_total():
    assert v.plantilla("contar_incidencias_por_tipo", [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 2}]) \
        == "Incidencias por tipo: Sabotaje 4, Panico 2."
    assert v.plantilla("contar_incidencias_por_zona", [{"Zona": "Patio", "Total": 5}]) == "Incidencias por zona: Patio 5."


def test_plantilla_de_turnos_incluye_usuario_duracion_y_cierre():
    filas = [{"Usuario": "Operador Dos", "DuracionMinutos": 455, "FechaCierre": _t(10, 30)}]

    assert v.plantilla("listar_historial_turnos", filas) == "Turnos cerrados (1): Operador Dos, 455 min, cierre 27/11 10:30."


def test_plantilla_del_resumen_de_turno_suma_el_total():
    texto = v.plantilla("resumen_turno", [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 2}])

    assert texto == "Resumen del turno: 6 incidencias. Sabotaje 4, Panico 2."


@pytest.mark.parametrize("caso", casos_narracion(), ids=lambda c: c["pregunta"])
def test_la_plantilla_siempre_pasa_su_propio_verificador_y_contiene_los_hechos_clave(caso):
    """Si la plantilla no pasara el verificador, el respaldo no seria confiable."""
    from app.services.asistente_service import mensajes_de_narracion

    fuente = mensajes_de_narracion(caso["pregunta"], caso["filas"], caso["herramienta"])[1]["content"]
    texto = v.plantilla(caso["herramienta"], caso["filas"])

    assert v.problemas(texto, caso["filas"], caso["herramienta"], fuente) == []
    plano = v.plano(texto)
    assert all(v.plano(h) in plano for h in caso["debe_mencionar"])


# ---------------- revision enfocada del guardarrail ----------------

UNA = [inc("Sabotaje", "Patio")]
FUENTE_UNA = "1 [27/11 11:20]"


@pytest.mark.parametrize("texto", [
    "No hubo ningún sabotaje en el Patio.",
    "Hubo un sabotaje en el Ingreso, no en el Patio.",
    "Nunca hubo un sabotaje en el Patio.",
    "Un sabotaje en el Patio, sin novedades.",
])
def test_una_negacion_o_contradiccion_se_rechaza_aunque_nombre_los_hechos_clave(texto):
    """El verificador buscaba subcadenas: 'No hubo ningun sabotaje en el Patio'
    pasaba porque contiene 'sabotaje' y 'patio'. Siempre hay al menos una fila."""
    razones = v.problemas(texto, UNA, "listar_incidencias", FUENTE_UNA)

    assert any("negaci" in r for r in razones)


@pytest.mark.parametrize("texto", [
    "Hubo un sabotaje en el Patio, ya fue atendido y resuelto.",
    "Hubo un sabotaje leve en el Patio.",
    "Hubo un sabotaje sin importancia en el Patio.",
    "Fue una falsa alarma: sabotaje en el Patio.",
    "Un sabotaje menor en el Patio.",
])
def test_afirmaciones_sobre_estado_o_gravedad_que_el_verificador_no_puede_comprobar_se_rechazan(texto):
    razones = v.problemas(texto, UNA, "listar_incidencias", FUENTE_UNA)

    assert any("no verificable" in r for r in razones)


@pytest.mark.parametrize("texto", [
    "<b>Hubo un sabotaje en el Patio</b>", "Hubo un sabotaje en el Patio <font size=7>ya</font>",
    "Hubo un sabotaje en el Patio, mas en https://ejemplo.com", "Sabotaje en el Patio www.ejemplo.com",
])
def test_marcado_y_enlaces_se_rechazan(texto):
    """El registro de eventos interpreta HTML y el TTS interpreta etiquetas."""
    razones = v.problemas(texto, UNA, "listar_incidencias", FUENTE_UNA)

    assert any("marcado" in r for r in razones)


def test_una_respuesta_demasiado_larga_se_rechaza():
    texto = "Hubo un sabotaje en el Patio. " * 20

    razones = v.problemas(texto, UNA, "listar_incidencias", FUENTE_UNA)

    assert len(texto) > v.LONGITUD_MAXIMA_RESPUESTA
    assert any("demasiado larga" in r for r in razones)


def test_una_respuesta_correcta_y_corta_sigue_pasando():
    assert v.problemas("Hubo un sabotaje en el Patio.", UNA, "listar_incidencias", FUENTE_UNA) == []
