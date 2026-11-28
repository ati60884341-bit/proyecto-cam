import pytest

from app.services.asistente_sensibilidad import MENSAJE_SENSIBLE_VOZ, es_sensible


def test_el_mensaje_neutro_de_voz_no_nombra_el_tipo():
    assert MENSAJE_SENSIBLE_VOZ == "La información está en pantalla."


@pytest.mark.parametrize("filas, esperado", [
    ([{"Tipo": "Panico"}], True),
    ([{"Tipo": "Sabotaje"}, {"Tipo": "Amenaza"}], True),
    ([{"Tipo": "amenaza"}], True),                       # sin distinguir mayusculas
    ([{"Tipo": "Sabotaje"}, {"Tipo": "Fatiga"}], False),
    ([{"Zona": "Patio"}], False),                        # fila sin la clave Tipo
    ([], False),
])
def test_listar_incidencias(filas, esperado):
    assert es_sensible("listar_incidencias", filas) is esperado


@pytest.mark.parametrize("ruta, esperado", [
    ("C:/evidencias/amenaza_Patio_20261127_101500.jpg", True),
    ("C:/evidencias/panico_20261127_101500.jpg", True),
    ("C:\\evidencias\\panico_20261127_101500.jpg", True),   # separador de Windows
    ("C:/evidencias/sabotaje_Patio_20261127.jpg", False),
    ("C:/evidencias/patio_1.jpg", False),
    ("C:/panico_carpeta/patio_1.jpg", False),               # solo cuenta el NOMBRE del archivo
])
def test_listar_evidencias_por_nombre_de_archivo(ruta, esperado):
    assert es_sensible("listar_evidencias", [{"RutaArchivo": ruta}]) is esperado


def test_listar_evidencias_tolera_filas_sin_ruta():
    assert es_sensible("listar_evidencias", [{"Zona": "Patio"}, {"RutaArchivo": None}]) is False


@pytest.mark.parametrize("herramienta", ["contar_incidencias_por_tipo", "resumen_turno"])
def test_conteo_por_tipo_es_sensible_si_panico_o_amenaza_tienen_total(herramienta):
    assert es_sensible(herramienta, [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 1}]) is True
    assert es_sensible(herramienta, [{"Tipo": "Panico", "Total": 0}]) is False
    assert es_sensible(herramienta, [{"Tipo": "Sabotaje", "Total": 9}]) is False
    assert es_sensible(herramienta, [{"Tipo": "Amenaza"}]) is False   # sin total no hay nada que ocultar


def test_conteo_por_zona_no_nombra_tipos_y_no_es_sensible():
    """Review Focus: aunque entre las incidencias haya un panico, 'Patio 5' no lo dice."""
    assert es_sensible("contar_incidencias_por_zona", [{"Zona": "Patio", "Total": 50}]) is False


def test_el_historial_de_turnos_no_es_sensible():
    assert es_sensible("listar_historial_turnos", [{"Usuario": "u", "DuracionMinutos": 480}]) is False


def test_una_herramienta_desconocida_no_es_sensible():
    assert es_sensible("otra", [{"Tipo": "Panico"}]) is False


# ---- revision final (C1, I1): la sensibilidad tambien depende de lo que se PREGUNTA ----

@pytest.mark.parametrize("herramienta", ["contar_incidencias_por_zona", "contar_incidencias_por_tipo", "listar_incidencias"])
@pytest.mark.parametrize("tipo", ["Panico", "Amenaza", "panico"])
def test_una_consulta_filtrada_por_panico_o_amenaza_es_sensible_aunque_las_filas_no_nombren_el_tipo(herramienta, tipo):
    """'cuantos panicos hubo por zona' devolvia [{'Zona':'Ingreso','Total':2}] y salia como NO sensible,
    pero la respuesta nombra el tipo y la voz la leeria."""
    assert es_sensible(herramienta, [{"Zona": "Ingreso", "Total": 2}], {"tipo": tipo}) is True


def test_una_consulta_de_panico_es_sensible_aunque_no_haya_filas_para_que_no_haya_canal_lateral():
    """Si 'sin registros' se hablara y 'hay registros' no, quien escucha sabria si hubo un panico."""
    assert es_sensible("listar_incidencias", [], {"tipo": "Panico"}) is True


@pytest.mark.parametrize("argumentos", [{"tipo": "Sabotaje"}, {"zona": "Patio"}, {}, None])
def test_una_consulta_de_otro_tipo_sin_filas_sensibles_no_lo_es(argumentos):
    assert es_sensible("listar_incidencias", [], argumentos) is False
    assert es_sensible("contar_incidencias_por_zona", [{"Zona": "Patio", "Total": 3}], argumentos) is False


def test_el_tipo_de_la_consulta_no_afecta_a_evidencias_ni_turnos():
    assert es_sensible("listar_historial_turnos", [{"Usuario": "u"}], {"tipo": "Panico"}) is False
