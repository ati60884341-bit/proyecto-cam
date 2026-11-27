"""Regresiones de la revision final independiente (Pilar 2, reglas + LLM).
Cada caso es una entrada concreta que el revisor ejecuto y que devolvia un
resultado enganoso: o se ignoraba parte de la pregunta en silencio, o se
respondia otra cosa. La politica ahora es: si no se sabe traducir, `None`."""
from datetime import datetime

import pytest

from app.services.asistente_reglas import interpretar_pregunta

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
AHORA = datetime(2026, 11, 27, 12, 0)


def _p(texto, zonas=ZONAS):
    return interpretar_pregunta(texto, zonas, AHORA)


# ---- C1: el tipo de incidencia se filtra ----

@pytest.mark.parametrize("texto, herramienta, args", [
    ("¿hubo pánico hoy?", "listar_incidencias", {"tipo": "Panico", "minutos_atras": 720}),
    ("¿hubo sabotajes en el patio en la última hora?", "listar_incidencias",
     {"zona": "Patio", "tipo": "Sabotaje", "minutos_atras": 60}),
    ("incidencias de tipo amenaza", "listar_incidencias", {"tipo": "Amenaza"}),
    ("¿hubo fatiga en el ingreso?", "listar_incidencias", {"zona": "Ingreso", "tipo": "Fatiga"}),
    ("¿cuántos sabotajes hubo en total?", "contar_incidencias_por_tipo", {"tipo": "Sabotaje"}),
    ("¿qué zona tuvo más sabotajes hace 30 minutos?", "contar_incidencias_por_zona",
     {"tipo": "Sabotaje", "minutos_atras": 30}),
    ("¿cuántas amenazas y pánicos hubo en el ingreso?", "contar_incidencias_por_tipo", {"zona": "Ingreso"}),
])
def test_el_tipo_de_incidencia_se_extrae_y_se_pasa_como_filtro(texto, herramienta, args):
    assert _p(texto) == (herramienta, args)


def test_dos_tipos_en_un_listado_no_se_adivinan():
    """Listar 'amenazas o pánicos' con un solo filtro responderia a medias."""
    assert _p("¿hubo amenazas o pánicos en el patio?") is None


# ---- I2: tiempo que se ignoraba en silencio ----

@pytest.mark.parametrize("texto", [
    "¿qué pasó esta tarde?", "incidencias de esta noche", "incidencias de la noche", "hace un rato",
    "incidencias hace poco", "¿qué pasó recién?", "incidencias de los últimos días",
    "¿qué pasó el lunes?", "incidencias del 25 de noviembre", "incidencias a las 3 pm",
    "incidencias a las 3 de la tarde", "incidencias entre las 10 y las 11", "incidencias desde las 8",
    "¿hubo incidencias antes de las 10?", "¿qué pasó hace 1 año?", "incidencias del año",
    "incidencias de los últimos 90 segundos", "incidencias de las últimas horas",
])
def test_tiempo_que_no_se_sabe_traducir_devuelve_None_en_vez_de_ignorarse(texto):
    assert _p(texto) is None


@pytest.mark.parametrize("texto, minutos", [
    ("incidencias en el último minuto", 1),
    ("incidencias hace 10 min", 10),
    ("incidencias hace 2 hrs", 120),
    ("incidencias hace 2 h", 120),
    ("incidencias de los últimos 10min", 10),
    ("incidencias hace quince minutos", 15),
    ("incidencias de las últimas veinticuatro horas", 1440),
    ("incidencias hace treinta minutos", 30),
    ("incidencias hace cuarenta y cinco minutos", 45),
    ("incidencias de las últimas 48 horas", 2880),
])
def test_abreviaturas_y_numeros_en_palabras_mayores_a_doce(texto, minutos):
    assert _p(texto)[1] == {"minutos_atras": minutos}


# ---- I3: tiempo traducido con un valor equivocado ----

@pytest.mark.parametrize("texto, minutos", [
    ("incidencias hace dos horas y media", 150),
    ("incidencias hace una hora y media", 90),
    ("incidencias hace 1 hora 30 minutos", 90),
    ("incidencias hace 1 hora y 30 minutos", 90),
    ("incidencias de los últimos 3 días", 4320),
])
def test_duraciones_compuestas_se_suman(texto, minutos):
    assert _p(texto)[1] == {"minutos_atras": minutos}


@pytest.mark.parametrize("texto", [
    "¿qué pasó en el patio hace más de una hora?", "incidencias de hace más de 2 horas",
    "incidencias hace menos de 2 horas", "incidencias de hace unos 20 minutos",
    "¿qué pasó hace 3 días?",
])
def test_cuantificadores_y_hace_N_dias_no_se_reinterpretan(texto):
    """'hace más de una hora' pide lo contrario de 'la última hora'; 'hace 3
    días' es un día concreto, no los últimos 3."""
    assert _p(texto) is None


# ---- I4: zona ----

@pytest.mark.parametrize("texto, zona", [
    ("¿qué pasó en los pasillos?", "Pasillo"),
    ("¿qué pasó en la entrada?", "Ingreso"),
    ("¿qué pasó en el parqueo?", "Estacionamiento"),
    ("¿qué pasó en la puerta principal?", "Ingreso"),
    ("¿qué pasó en los estacionamientos?", "Estacionamiento"),
])
def test_plurales_y_sinonimos_de_zona(texto, zona):
    assert _p(texto)[1] == {"zona": zona}


def test_sinonimo_de_una_zona_que_no_existe_en_la_bd_no_se_aplica():
    assert _p("¿qué pasó en la entrada?", zonas=["Patio"]) == ("listar_incidencias", {})


@pytest.mark.parametrize("texto", ["¿hubo algo en la zona norte?", "incidencias de la zona sur"])
def test_zona_nombrada_que_no_existe_devuelve_None(texto):
    assert _p(texto) is None


def test_la_palabra_zona_seguida_de_una_zona_conocida_sigue_funcionando():
    assert _p("¿qué pasó en la zona del patio?") == ("listar_incidencias", {"zona": "Patio"})


# ---- I5: falsos positivos de turno / donde ----

@pytest.mark.parametrize("texto", [
    "¿qué pasó en el turno de hoy?", "¿qué pasó durante mi guardia?", "¿qué pasó en el turno actual?",
    "dime el resumen del turno", "¿quién estuvo de guardia en el patio?",
])
def test_turno_mezclado_con_incidencias_o_con_zona_no_responde_con_el_historial(texto):
    assert _p(texto) is None


@pytest.mark.parametrize("texto, herramienta", [
    ("¿cuántos turnos hubo?", "listar_historial_turnos"),
    ("¿quién estuvo de turno?", "listar_historial_turnos"),
    ("¿dónde se registró la última alerta?", "listar_incidencias"),
    ("¿dónde hubo más alertas?", "contar_incidencias_por_zona"),
])
def test_turno_y_donde_siguen_funcionando_en_su_uso_legitimo(texto, herramienta):
    assert _p(texto)[0] == herramienta


# ---- I1/I6: contar evidencias por zona y dos intenciones ----

@pytest.mark.parametrize("texto", [
    "¿cuántas fotos hay por zona?", "¿qué zona tiene más fotos?", "¿cuántas evidencias hubo por zona?",
    "¿cuántos turnos hubo por zona?",
])
def test_evidencias_o_turnos_por_zona_no_existen_y_no_se_responden_con_otra_cosa(texto):
    assert _p(texto) is None


def test_dos_intenciones_en_una_pregunta_no_se_responden_a_medias():
    assert _p("¿cuántas incidencias y fotos hubo en el patio?") is None


def test_una_pregunta_de_evidencias_sola_sigue_funcionando():
    assert _p("¿qué fotos hay del patio?") == ("listar_evidencias", {"zona": "Patio"})


# ---- conteo solo con contexto del dominio (hallazgo de la evaluacion conversacional) ----

@pytest.mark.parametrize("texto", [
    "cuanto cuesta una camara nueva", "¿cuántos años tiene la empresa?", "cuanto falta para las seis",
    "cuantas personas caben en el edificio",
])
def test_una_pregunta_de_cantidad_sin_contexto_del_sistema_no_se_responde_con_un_conteo_de_incidencias(texto):
    """'cuanto es quince por cuatro' respondia con 'incidencias por tipo' porque la
    palabra 'cuanto' bastaba para elegir el conteo."""
    assert _p(texto) is None


@pytest.mark.parametrize("texto, herramienta", [
    ("¿cuántas hubo en el patio?", "contar_incidencias_por_tipo"),       # 'hubo' da el contexto
    ("cuantos sabotajes hay", "contar_incidencias_por_tipo"),
    ("cuantas alertas en el pasillo", "contar_incidencias_por_tipo"),
])
def test_los_conteos_con_contexto_del_sistema_siguen_funcionando(texto, herramienta):
    assert _p(texto)[0] == herramienta
