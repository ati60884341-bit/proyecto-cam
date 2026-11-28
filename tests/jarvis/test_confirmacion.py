from datetime import datetime, timedelta

import pytest

from app.jarvis.confirmacion import GestorDeConfirmacion, Pendiente

INICIO = datetime(2026, 11, 27, 12, 0, 0)
ACCIONES = (("capturar", {"zona": "Patio"}),)


class Reloj:
    def __init__(self):
        self.t = INICIO

    def __call__(self):
        return self.t

    def avanzar(self, segundos):
        self.t += timedelta(seconds=segundos)


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def gestor(reloj):
    return GestorDeConfirmacion(reloj)


def test_proponer_fija_el_vencimiento_a_15_segundos(gestor):
    pendiente = gestor.proponer(ACCIONES, "sugerencia", "Capturar evidencia en Patio")

    assert isinstance(pendiente, Pendiente)
    assert pendiente.creada == INICIO and pendiente.vence == INICIO + timedelta(seconds=15)
    assert pendiente.acciones == ACCIONES and pendiente.origen == "sugerencia"
    assert pendiente.descripcion == "Capturar evidencia en Patio"


def test_la_pendiente_vive_hasta_los_15_segundos(gestor, reloj):
    gestor.proponer(ACCIONES, "sugerencia", "x")

    reloj.avanzar(14)
    assert gestor.pendiente() is not None
    reloj.avanzar(1)  # 15 s exactos
    assert gestor.pendiente() is None


def test_nunca_se_ejecuta_al_vencer(gestor, reloj):
    """Review Focus 2: un 'si' tarde no confirma una accion que el usuario ya no tenia delante."""
    gestor.proponer(ACCIONES, "alto_impacto", "x")
    reloj.avanzar(16)

    assert gestor.aceptar() is None
    assert gestor.respuesta("si") is None


def test_la_vencida_se_entrega_una_sola_vez(gestor, reloj):
    original = gestor.proponer(ACCIONES, "sugerencia", "x")
    reloj.avanzar(20)

    assert gestor.tomar_vencida() == original
    assert gestor.tomar_vencida() is None


def test_una_pendiente_viva_no_es_vencida(gestor, reloj):
    gestor.proponer(ACCIONES, "sugerencia", "x")
    reloj.avanzar(5)

    assert gestor.tomar_vencida() is None
    assert gestor.pendiente() is not None


def test_proponer_otra_reemplaza_a_la_anterior_y_la_deja_en_reemplazada(gestor):
    primera = gestor.proponer(ACCIONES, "sugerencia", "primera")
    segunda = gestor.proponer((("capturar", {"zona": "Ingreso"}),), "sugerencia", "segunda")

    assert gestor.pendiente() == segunda
    assert gestor.reemplazada == primera


@pytest.mark.parametrize("texto", ["si", "dale", "confirmo", "hazlo", "ejecutalo", "ejecuta", "adelante", "acepto",
                                   "si por favor"])
def test_respuesta_aceptar(gestor, texto):
    gestor.proponer(ACCIONES, "sugerencia", "x")

    assert gestor.respuesta(texto) == "aceptar"


@pytest.mark.parametrize("texto", ["no", "cancelar", "olvidalo", "no por favor"])
def test_respuesta_cancelar(gestor, texto):
    gestor.proponer(ACCIONES, "sugerencia", "x")

    assert gestor.respuesta(texto) == "cancelar"


@pytest.mark.parametrize("texto", ["si el patio", "no se", "si no", "", "acerca el patio", "dale si quieres"])
def test_una_frase_que_no_es_solo_si_o_no_no_confirma_ni_cancela(gestor, texto):
    gestor.proponer(ACCIONES, "sugerencia", "x")

    assert gestor.respuesta(texto) is None


@pytest.mark.parametrize("texto", ["si", "no", "dale", "cancelar"])
def test_sin_pendiente_un_si_o_no_no_significa_nada(gestor, texto):
    assert gestor.respuesta(texto) is None


def test_aceptar_y_cancelar_devuelven_la_pendiente_y_la_limpian(gestor):
    pendiente = gestor.proponer(ACCIONES, "sugerencia", "x")
    assert gestor.aceptar() == pendiente
    assert gestor.pendiente() is None and gestor.aceptar() is None

    gestor.proponer(ACCIONES, "sugerencia", "y")
    assert gestor.cancelar() is not None
    assert gestor.pendiente() is None and gestor.cancelar() is None


# ---- clasificar_respuesta: es un si/no aunque no haya nada pendiente (lo usa el nucleo para ignorarlo) ----

@pytest.mark.parametrize("texto, esperado", [
    ("si", "aceptar"), ("dale", "aceptar"), ("si por favor", "aceptar"), ("no", "cancelar"), ("cancelar", "cancelar"),
    ("si el patio", None), ("no se", None), ("", None), ("acerca el patio", None),
])
def test_clasificar_respuesta_no_depende_de_que_haya_una_pendiente(texto, esperado):
    from app.jarvis.confirmacion import clasificar_respuesta

    assert clasificar_respuesta(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("no no no", "cancelar"), ("si si si", "aceptar"), ("no no", "cancelar"), ("dale dale dale", "aceptar"),
    ("no no no no", None), ("no no si", None), ("si no si", None), ("si si si si", None),
])
def test_repetir_la_misma_respuesta_hasta_tres_veces_cuenta(texto, esperado):
    from app.jarvis.confirmacion import clasificar_respuesta

    assert clasificar_respuesta(texto) == esperado
