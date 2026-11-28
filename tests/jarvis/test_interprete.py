import pytest

from app.jarvis.interprete import Intencion, interpretar

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


def _t(texto):
    i = interpretar(texto, ZONAS)
    return (i.tipo, i.accion, i.zona, i.direccion, i.orden_explicita, i.faltantes)


@pytest.mark.parametrize("texto, esperado", [
    ("jarvis acerca la camara del patio", ("comando", "zoom_in", "Patio", None, False, ())),
    ("puedes alejar un poco el estacionamiento por favor", ("comando", "zoom_out", "Estacionamiento", None, False, ())),
    ("¿puedes acercar el ingreso?", ("comando", "zoom_in", "Ingreso", None, False, ())),
    ("mueve la camara del pasillo a la derecha", ("comando", "mover", "Pasillo", "derecha", False, ())),
    ("gira la camara del patio hacia arriba", ("comando", "mover", "Patio", "arriba", False, ())),
    ("voltea la camara del ingreso a la izquierda", ("comando", "mover", "Ingreso", "izquierda", False, ())),
    ("apunta la camara del estacionamiento hacia abajo", ("comando", "mover", "Estacionamiento", "abajo", False, ())),
    ("quiero ver todas las camaras", ("comando", "vista_general", None, None, False, ())),
    ("hola jarvis mostrar todo por favor", ("comando", "vista_general", None, None, False, ())),
    ("vista general", ("comando", "vista_general", None, None, False, ())),
    ("muestrame el patio en pantalla completa", ("comando", "ampliar", "Patio", None, False, ())),
    ("toma una foto del ingreso", ("comando", "capturar", "Ingreso", None, True, ())),
    ("jarvis saca una captura del estacionamiento", ("comando", "capturar", "Estacionamiento", None, True, ())),
    ("regresa el zoom a normal en el patio", ("comando", "zoom_reset", "Patio", None, False, ())),
    ("quita el zoom del ingreso", ("comando", "zoom_reset", "Ingreso", None, False, ())),
    ("quita el zoom de la camara del patio", ("comando", "zoom_reset", "Patio", None, False, ())),
    ("zoom normal en el patio", ("comando", "zoom_reset", "Patio", None, False, ())),
    ("jarvis haz zoom en el pasillo", ("comando", "zoom_in", "Pasillo", None, False, ())),
    ("acerca la camara de la entrada", ("comando", "zoom_in", "Ingreso", None, False, ())),  # sinonimo de zona
    ("capturar evidencia en patio", ("comando", "capturar", "Patio", None, True, ())),
])
def test_comandos(texto, esperado):
    assert _t(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("acercalo", ("comando", "zoom_in", None, None, False, ("zona",))),
    ("toma una foto", ("comando", "capturar", None, None, True, ("zona",))),
    # Review Focus 3: dos zonas en un comando que escribe: nunca adivinar
    ("toma una foto del patio y del ingreso", ("comando", "capturar", None, None, True, ("zona",))),
    ("mueve la camara del patio", ("comando", "mover", "Patio", None, False, ("direccion",))),
    ("mueve la camara a la derecha", ("comando", "mover", None, "derecha", False, ("zona",))),
])
def test_comandos_con_ranuras_faltantes(texto, esperado):
    assert _t(texto) == esperado


@pytest.mark.parametrize("texto", [
    # Review Focus 1: verbo de comando como cabeza pero objeto de DATOS (o un verbo que no es de captura)
    "puedes mostrarme las fotos que se tomaron en el ingreso", "muestrame las fotos del ingreso",
    "toma nota de las evidencias del patio", "toma nota de evidencias", "hay evidencias en el patio",
    "¿tomaron fotos en el patio hace 10 minutos?", "¿qué pasó en el patio?", "cuantas fotos hay del patio",
    "hola jarvis", "gracias", "dime que paso en las ultimas horas", "buenas me puedes decir si alguien activo el boton de panico hoy",
])
def test_lo_que_no_es_un_comando_va_a_datos(texto):
    assert interpretar(texto, ZONAS).tipo == "datos"


@pytest.mark.parametrize("texto", ["activa el modo panico", "elimina las evidencias", "quita la camara del patio"])
def test_prohibidas(texto):
    assert interpretar(texto, ZONAS).tipo == "prohibida"


def test_una_frase_vacia_va_a_datos():
    assert interpretar("", ZONAS) == Intencion("datos")


# ---- revision final ----

@pytest.mark.parametrize("texto", [
    "mueve la camara del patio a la derecha no a la izquierda",
    "mueve el patio a la derecha y luego a la izquierda",
    "mueve la camara del patio hacia abajo a la izquierda",
])
def test_dos_direcciones_distintas_son_ambiguas_no_gana_la_primera_de_la_lista(texto):
    """Antes ganaba la primera de la tupla (izquierda) aunque la frase empezara por 'derecha'."""
    assert _t(texto) == ("comando", "mover", "Patio", None, False, ("direccion",))


def test_la_misma_direccion_repetida_no_es_ambigua():
    assert _t("mueve la camara del patio a la derecha derecha") == ("comando", "mover", "Patio", "derecha", False, ())


@pytest.mark.parametrize("texto", [
    "toma las fotos del patio de ayer", "saca las fotos del patio", "saca la foto del patio de la carpeta",
    "captura la imagen de lo que paso ayer en el patio", "toma fotos del patio",
    "saca la foto guardada del patio", "toma las evidencias del ingreso",
])
def test_pedir_fotos_existentes_no_es_una_orden_de_capturar_va_a_datos(texto):
    """La captura es la unica accion que escribe: un objeto en plural, o una referencia al pasado o a lo ya
    guardado, es una consulta."""
    assert interpretar(texto, ZONAS).tipo == "datos"


@pytest.mark.parametrize("texto, zona", [
    ("toma una foto del patio", "Patio"), ("hazme una foto del patio", "Patio"), ("tomale una foto al patio", "Patio"),
    ("saca una captura del estacionamiento", "Estacionamiento"), ("toma la foto del ingreso", "Ingreso"),
    ("capturar evidencia en patio", "Patio"), ("saca otra foto del pasillo", "Pasillo"),
])
def test_las_ordenes_de_captura_en_singular_siguen_funcionando(texto, zona):
    i = interpretar(texto, ZONAS)

    assert (i.tipo, i.accion, i.zona, i.orden_explicita) == ("comando", "capturar", zona, True)


@pytest.mark.parametrize("texto, accion", [
    ("apaga la deteccion de amenazas", "amenaza_off"), ("desactiva las amenazas", "amenaza_off"),
    ("por favor apaga la deteccion de amenazas", "amenaza_off"),
    ("activa la deteccion de amenazas", "amenaza_on"), ("enciende las amenazas", "amenaza_on"),
    ("prende la deteccion de amenazas", "amenaza_on"),
])
def test_activar_y_apagar_la_deteccion_de_amenazas(texto, accion):
    assert _t(texto) == ("comando", accion, None, None, False, ())


@pytest.mark.parametrize("texto", [
    "¿se apagó la detección de amenazas?", "¿cuántas amenazas hubo hoy?", "apaga la deteccion", "apaga la luz",
    "las amenazas de hoy",
])
def test_lo_que_no_es_una_orden_de_amenazas_no_es_amenaza_on_ni_off(texto):
    assert _t(texto)[1] not in ("amenaza_on", "amenaza_off")


@pytest.mark.parametrize("texto", ["apaga el gesto", "desactiva la deteccion de gestos", "enciende el panico"])
def test_el_gesto_y_el_panico_siguen_prohibidos(texto):
    assert _t(texto)[0] == "prohibida"


# ---------------- Fase 2 ----------------

def test_interpretar_acepta_el_reloj_y_las_ranuras_extra_por_defecto_estan_vacias():
    from datetime import datetime

    i = interpretar("acerca el patio", ZONAS, ahora=datetime(2026, 11, 28, 12, 0))

    assert i.ranuras == {} and interpretar("acerca el patio", ZONAS).ranuras == {}


# ---------------- Fase 2: camaras, estado, fatiga y pantallas ----------------

from datetime import datetime as _dt

AHORA = _dt(2026, 11, 28, 12, 0)


def _r(texto):
    i = interpretar(texto, ZONAS, ahora=AHORA)
    return (i.tipo, i.accion, i.zona, i.faltantes, i.ranuras)


def _nav(pantalla, **filtros):
    return ("comando", "abrir_pantalla", None, (), {"pantalla": pantalla, "filtros": filtros})


@pytest.mark.parametrize("texto, esperado", [
    ("abre incidencias", _nav("incidencias")),
    ("ve a evidencias", _nav("evidencias")),
    ("abre la pantalla de reportes", _nav("reportes")),
    ("abre telegram", _nav("telegram")),
    ("abre camaras", _nav("camaras")),
    ("abre turnos", _nav("turnos")),
    ("abre las incidencias del patio sin atender", _nav("incidencias", zona="Patio", solo_sin_atender=True)),
    ("abre incidencias de sabotaje de la ultima hora", _nav("incidencias", tipo="Sabotaje", minutos=60)),
    ("abre evidencias del ingreso", _nav("evidencias", zona="Ingreso")),
    ("abre las incidencias pendientes de la puerta principal", _nav("incidencias", zona="Ingreso", solo_sin_atender=True)),
    ("muéstrame la última evidencia del patio", _nav("evidencias", zona="Patio", seleccionar="ultima")),
    ("muéstrame la última incidencia sin atender", _nav("incidencias", solo_sin_atender=True, seleccionar="ultima")),
    ("por favor abre las incidencias", _nav("incidencias")),
])
def test_abrir_pantallas_con_filtros(texto, esperado):
    assert _r(texto) == esperado


@pytest.mark.parametrize("texto", [
    "¿qué pasó con las cámaras?", "muéstrame las incidencias del patio", "muéstrame las fotos del ingreso",
    "abre incidencias de ayer", "abre las incidencias de la cocina", "abre incidencias y evidencias",
    "abre evidencias de sabotaje", "abre turnos del patio", "abre incidencias del patio y del ingreso",
    "ve a la cocina",
])
def test_lo_que_no_se_sabe_abrir_no_navega_va_a_datos(texto):
    assert _r(texto)[1] != "abrir_pantalla"


@pytest.mark.parametrize("texto, esperado", [
    ("reconecta la camara del patio", ("comando", "reconectar", "Patio", ())),
    ("reconecta la camara", ("comando", "reconectar", None, ("zona",))),
    ("reconecta el patio y el ingreso", ("comando", "reconectar", None, ("zona",))),
])
def test_reconectar(texto, esperado):
    assert _r(texto)[:4] == esperado


@pytest.mark.parametrize("texto", ["sigo atento", "estoy atento", "jarvis sigo atento", "Sigo aquí", "estoy atenta"])
def test_la_frase_de_fatiga(texto):
    assert _r(texto) == ("comando", "fatiga_ok", None, (), {})


@pytest.mark.parametrize("texto", ["no sigo atento", "sigo atento al patio", "atento", "sí", "estoy atento al ingreso"])
def test_otras_frases_no_son_la_confirmacion_de_fatiga(texto):
    assert _r(texto)[1] != "fatiga_ok"


@pytest.mark.parametrize("texto", ["¿qué cámaras están caídas?", "¿hay cámaras sin señal?", "cámaras desconectadas",
                                   "dime qué cámaras están sin conexión"])
def test_estado_de_camaras(texto):
    assert _r(texto)[:3] == ("comando", "estado_camaras", None)


@pytest.mark.parametrize("texto", ["¿cuánto llevo de turno?", "¿cuánto tiempo llevo de turno?",
                                   "hace cuánto abrí el turno"])
def test_estado_del_turno(texto):
    assert _r(texto)[:3] == ("comando", "estado_turno", None)


def test_las_preguntas_de_turnos_y_camaras_de_siempre_siguen_siendo_datos():
    for texto in ("¿cuántos turnos hay?", "¿quién cerró el turno ayer?", "¿qué pasó en las cámaras del patio?"):
        assert _r(texto)[1] not in ("estado_turno", "estado_camaras"), texto
