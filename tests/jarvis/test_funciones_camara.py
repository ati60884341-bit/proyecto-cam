"""Presets y funciones propias de la camara (nube Imou) entendidas como a una persona, con su nivel de riesgo."""
import pytest

from app.jarvis import funciones_camara as fc
from app.jarvis.nucleo import Entrada, Jarvis
from entorno_falso import EntornoFalso
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


@pytest.fixture
def entorno():
    return EntornoFalso()


@pytest.fixture
def jarvis(entorno):
    return Jarvis(entorno, lambda: ZONAS, ahora=Reloj())


def texto(j, frase):
    return j.procesar(Entrada(frase, origen="texto"))


@pytest.mark.parametrize("frase, esperado", [
    ("camara 1 preset 3 guardar", ("preset_guardar", 3)),
    ("guarda el preset 2 del patio", ("preset_guardar", 2)),
    ("ve al preset uno en el patio", ("preset_ir", 1)),
    ("patio inicio guardar", ("preset_guardar", fc.PRESET_INICIO)),
    ("vuelve al inicio del patio", ("preset_ir", fc.PRESET_INICIO)),
    ("enciende la sirena del patio", ("sirena_on", None)),
    ("apaga la sirena del patio", ("sirena_off", None)),
    ("para la sirena", ("sirena_off", None)),
    ("enciende la luz del patio", ("luz_on", None)),
    ("apaga la luz del patio", ("luz_off", None)),
    ("activa la privacidad en el patio", ("privacidad_on", None)),
    ("quita la privacidad del patio", ("privacidad_off", None)),
    ("sigue a la persona en el patio", ("seguir_on", None)),
    ("deja de seguir en el patio", ("seguir_off", None)),
    ("patrulla el patio", ("ronda_on", None)),
    ("deja de patrullar el patio", ("ronda_off", None)),
    ("centra la camara del patio", ("centrar", None)),
    ("pon la vision nocturna a color en el patio", ("vision_color", None)),
    ("activa la vision infrarroja del patio", ("vision_ir", None)),
    ("apaga la vision nocturna del patio", ("vision_off", None)),
    ("activa el contraluz del patio", ("wdr_on", None)),
    ("quita el contraluz del patio", ("wdr_off", None)),
    ("voltea la imagen del patio", ("voltear_on", None)),
    ("marca a las personas en el patio", ("marcar_on", None)),
    ("apaga el microfono de la camara del patio", ("mic_off", None)),
    ("apaga la luz indicadora del patio", ("indicador_off", None)),
])
def test_el_reconocedor_entiende_cada_funcion(frase, esperado):
    from app.jarvis.normalizador import normalizar

    assert fc.interpretar(normalizar(frase)) == esperado


def test_una_frase_cualquiera_no_es_una_funcion():
    assert fc.interpretar("cuantas incidencias hubo en el patio") == (None, None)


def test_solo_las_ordenes_con_verbo_se_toman_por_funcion():
    assert fc.es_orden(["apaga", "la", "luz"]) and not fc.es_orden(["la", "luz", "esta", "encendida"])


# ---------------- por Jarvis ----------------
def test_ir_a_una_posicion_guardada_se_hace_al_momento(jarvis, entorno):
    r = texto(jarvis, "ve al preset 2 del patio")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("preset", "Patio", 2, "ir")]


def test_guardar_una_posicion_con_orden_explicita_se_hace_directo(jarvis, entorno):
    r = texto(jarvis, "guarda el preset 3 del patio")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("preset", "Patio", 3, "guardar")]


@pytest.mark.parametrize("frase, funcion", [
    ("apaga la luz del patio", "luz_off"), ("enciende la luz del patio", "luz_on"),
    ("sigue a la persona en el patio", "seguir_on"), ("centra la camara del patio", "centrar"),
    ("pon la vision a color en el patio", "vision_color"), ("apaga la sirena del patio", "sirena_off"),
    ("quita la privacidad del patio", "privacidad_off"),
])
def test_las_funciones_comunes_se_ejecutan_al_momento(jarvis, entorno, frase, funcion):
    r = texto(jarvis, frase)

    assert r.tipo == "ejecutado" and entorno.llamadas == [("funcion_camara", "Patio", funcion)]


@pytest.mark.parametrize("frase, funcion", [("enciende la sirena del patio", "sirena_on"),
                                            ("activa la privacidad en el patio", "privacidad_on")])
def test_la_sirena_y_la_privacidad_piden_confirmacion_y_no_hacen_nada_antes(jarvis, entorno, frase, funcion):
    r = texto(jarvis, frase)

    assert r.tipo == "pendiente" and entorno.llamadas == []
    r2 = texto(jarvis, "si")
    assert r2.tipo == "confirmada" and entorno.llamadas == [("funcion_camara", "Patio", funcion)]


def test_sin_camara_pregunta_en_cual(jarvis, entorno):
    r = texto(jarvis, "apaga la luz de la camara")

    assert r.tipo == "faltante" and "zona" in r.texto_pantalla.lower() and entorno.llamadas == []


def test_una_pregunta_de_datos_no_se_toma_por_funcion(jarvis, entorno):
    r = texto(jarvis, "cuantas veces sono la sirena en el patio ayer")

    assert r.tipo == "datos" and entorno.llamadas == []


def test_dos_camaras_en_la_misma_orden_no_se_adivinan(jarvis, entorno):
    r = texto(jarvis, "apaga la luz del patio y del ingreso")

    assert entorno.llamadas == []


def test_la_ronda_a_secas_sigue_siendo_la_vuelta_por_las_zonas(jarvis, entorno):
    r = texto(jarvis, "inicia la ronda")

    assert entorno.llamadas[0][0] == "iniciar_ronda"


def test_la_voz_sin_la_palabra_de_activacion_no_ejecuta_nada(jarvis, entorno):
    r = jarvis.procesar(Entrada("apaga la luz del patio", "voz", ("apaga la luz del patio",)))

    assert r.tipo == "ignorado" and entorno.llamadas == []
