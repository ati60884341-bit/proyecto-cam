import pytest

from app.services.asistente_reglas import interpretar_pregunta, sustituir_zona

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


def test_cambia_la_zona_de_la_pregunta_y_conserva_el_resto():
    r = sustituir_zona("que paso en el patio en la ultima hora", "Patio", "Ingreso", ZONAS)

    assert r == "que paso en el ingreso en la ultima hora"


def test_sin_zona_previa_agrega_en_el_nombre():
    r = sustituir_zona("que paso en la ultima hora", None, "Ingreso", ZONAS)

    assert r == "que paso en la ultima hora en el ingreso"


def test_si_la_zona_vieja_no_esta_en_el_texto_agrega_la_nueva_sin_signos_finales():
    assert sustituir_zona("cuantas incidencias hubo?", "Patio", "Pasillo", ZONAS) == \
        "cuantas incidencias hubo en el pasillo"


def test_detecta_la_zona_del_texto_aunque_el_contexto_no_la_sepa():
    assert sustituir_zona("que paso en el patio hoy", None, "Pasillo", ZONAS) == "que paso en el pasillo hoy"


def test_el_sinonimo_de_la_zona_tambien_se_sustituye():
    assert sustituir_zona("que paso en la entrada hoy", "Ingreso", "Patio", ZONAS) == "que paso en la patio hoy"


@pytest.mark.parametrize("original", ["que paso en el patio en la ultima hora", "cuantas incidencias hubo hoy"])
def test_la_consulta_reescrita_sigue_siendo_una_pregunta_que_el_asistente_entiende(original):
    nueva = sustituir_zona(original, "Patio" if "patio" in original else None, "Ingreso", ZONAS)

    herramienta, argumentos = interpretar_pregunta(nueva, ZONAS)
    assert argumentos["zona"] == "Ingreso"
