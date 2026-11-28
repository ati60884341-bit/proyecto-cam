import pytest

from app.jarvis.activacion import VARIANTES_BASE, contiene_palabra, elegir_hipotesis, quitar_palabra


def test_las_variantes_base_incluyen_charles_porque_el_ingles_se_transcribe_asi():
    """Medido (docs/resultados/medicion_voz_y_latencia.md): 'Jarvis' pronunciado en ingles
    se transcribe siempre 'Charles' (0/8 sin esta variante)."""
    assert {"jarvis", "yarvis", "harvis", "jarbis", "yarbis", "charles"} <= VARIANTES_BASE


@pytest.mark.parametrize("texto", [
    "Hola Charles acerca la cámara del patio", "Jarvis, toma una foto", "chárles", "JARVIS", "oye yarvis sí",
    "Hola jarvis acerca la cámara del patio",
])
def test_contiene_la_palabra_con_transcripciones_medidas(texto):
    assert contiene_palabra(texto)


@pytest.mark.parametrize("texto", ["jarvisimo", "marvis", "carlos", "acerca la camara del patio", "", "ya Hardy"])
def test_no_hay_falsos_positivos_por_subcadena(texto):
    assert not contiene_palabra(texto)


def test_un_alias_de_calibracion_de_varias_palabras_se_acepta_por_secuencia():
    texto = "Oye ya Hardy marca esa incidencia como atendida"

    assert not contiene_palabra(texto)
    assert contiene_palabra(texto, alias=["ya hardy"])
    assert not contiene_palabra("ya se que hardy no esta", alias=["ya hardy"])  # no consecutivas


def test_elegir_hipotesis_devuelve_la_primera_que_contiene_la_palabra():
    hipotesis = ["ya Hardy toma una foto del patio", "jarvis toma una foto del patio"]

    assert elegir_hipotesis(hipotesis) == "jarvis toma una foto del patio"


def test_elegir_hipotesis_sin_ninguna_con_la_palabra_es_None():
    assert elegir_hipotesis(["toma una foto del patio"]) is None
    assert elegir_hipotesis([]) is None


def test_nunca_se_elige_una_hipotesis_sin_la_palabra_aunque_venga_primero():
    """Review Focus 5: la que no tiene la palabra de activacion no puede ejecutar nada."""
    assert elegir_hipotesis(["toma una foto del patio", "jarvis hola"]) == "jarvis hola"


def test_elegir_hipotesis_usa_el_alias():
    assert elegir_hipotesis(["Oye ya Hardy cancela"], alias=["ya hardy"]) == "Oye ya Hardy cancela"


@pytest.mark.parametrize("texto, esperado", [
    ("Hola Jarvis, acerca el patio", "Hola acerca el patio"),
    ("jarvis toma una foto del ingreso", "toma una foto del ingreso"),
    ("acerca el patio jarvis", "acerca el patio"),
    ("Hola Charles toma una foto", "Hola toma una foto"),
    ("acerca el patio", "acerca el patio"),
    ("jarvis", ""),
])
def test_quitar_palabra(texto, esperado):
    assert quitar_palabra(texto) == esperado


def test_quitar_palabra_tambien_quita_un_alias():
    assert quitar_palabra("Oye ya Hardy marca eso", alias=["ya hardy"]) == "Oye marca eso"


# ---------------- menores 1A: la palabra de activacion en una posicion razonable ----------------

@pytest.mark.parametrize("texto", [
    "dile a jarvis que sí", "el nombre jarvis es bonito", "pregúntale a charles qué hora es",
    "mi amigo jarvis acerca el patio de noche",
])
def test_nombrar_a_jarvis_en_medio_de_una_frase_no_lo_activa(texto):
    assert not contiene_palabra(texto)
    assert quitar_palabra(texto) == texto


@pytest.mark.parametrize("texto", [
    "quiero que jarvis acerque el patio", "acerca el patio jarvis", "acerca el patio jarvis por favor",
    "Oye, buenos días jarvis acerca el patio", "puedes jarvis acercar el patio", "Hola Charles acerca el patio",
    "acerca el patio, Jarvis.",
])
def test_la_palabra_al_principio_tras_un_saludo_o_al_final_si_activa(texto):
    assert contiene_palabra(texto)


def test_el_alias_de_calibracion_sigue_la_misma_regla_de_posicion():
    assert contiene_palabra("Oye ya Hardy acerca el patio", alias=["ya hardy"])
    assert not contiene_palabra("dile a ya hardy que sí", alias=["ya hardy"])
