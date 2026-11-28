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
