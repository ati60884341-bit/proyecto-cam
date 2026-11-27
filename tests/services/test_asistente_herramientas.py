import json
from datetime import datetime, timedelta

import pytest

from app.services import asistente_herramientas as h

AHORA = datetime(2026, 11, 27, 12, 0)


@pytest.fixture
def modelos(monkeypatch):
    """Reemplaza los modelos por registradores: nada toca la BD."""
    llamadas = []

    def _falso(nombre, filas=()):
        def _f(**kwargs):
            llamadas.append((nombre, kwargs))
            return list(filas)
        return _f

    def _instalar(filas=()):
        monkeypatch.setattr(h.incidencia_model, "listar", _falso("incidencias", filas))
        monkeypatch.setattr(h.evidencia_model, "listar", _falso("evidencias", filas))
        monkeypatch.setattr(h.incidencia_model, "conteo_por_tipo", _falso("conteo_tipo", filas))
        monkeypatch.setattr(h.incidencia_model, "conteo_por_zona", _falso("conteo_zona", filas))
        monkeypatch.setattr(h.turno_model, "listar_historial", _falso("historial", filas))
        return llamadas

    return _instalar


def test_ejecutar_listar_incidencias_traduce_minutos_atras_a_desde(modelos):
    llamadas = modelos()

    h.ejecutar_herramienta("listar_incidencias", {"zona": "Patio", "minutos_atras": 60}, AHORA)

    assert llamadas == [("incidencias", {
        "limite": h.LIMITE_FILAS_HERRAMIENTA, "zona": "Patio", "tipo": None,
        "desde": AHORA - timedelta(minutes=60), "hasta": None,
    })]


def test_ejecutar_trunca_filas_a_LIMITE_FILAS_HERRAMIENTA(modelos):
    modelos(filas=[{"n": i} for i in range(30)])

    filas = h.ejecutar_herramienta("listar_incidencias", {}, AHORA)

    assert len(filas) == h.LIMITE_FILAS_HERRAMIENTA


@pytest.mark.parametrize("nombre", ["atender", "eliminar", "cerrar", "crear", "os.system", ""])
def test_nombre_fuera_de_la_lista_blanca_lanza_ValueError(nombre, modelos):
    modelos()

    with pytest.raises(ValueError):
        h.ejecutar_herramienta(nombre, {}, AHORA)


@pytest.mark.parametrize("valor", ["una hora", -5, True, 1.5, ["60"]])
def test_minutos_atras_no_entero_positivo_lanza_ValueError(valor, modelos):
    modelos()

    with pytest.raises(ValueError):
        h.ejecutar_herramienta("listar_incidencias", {"minutos_atras": valor}, AHORA)


def test_argumentos_desconocidos_se_ignoran(modelos):
    llamadas = modelos()

    h.ejecutar_herramienta("listar_incidencias", {"zona": "Patio", "sql": "DROP TABLE x"}, AHORA)

    assert "sql" not in llamadas[0][1]


def test_cada_herramienta_llama_al_modelo_de_lectura_correcto(modelos):
    llamadas = modelos()

    h.ejecutar_herramienta("listar_evidencias", {"zona": "Ingreso"}, AHORA)
    h.ejecutar_herramienta("contar_incidencias_por_tipo", {"zona": "Patio", "minutos_atras": 30}, AHORA)
    h.ejecutar_herramienta("contar_incidencias_por_zona", {"minutos_atras": 30}, AHORA)
    h.ejecutar_herramienta("listar_historial_turnos", {"minutos_atras": 600}, AHORA)

    assert [nombre for nombre, _ in llamadas] == ["evidencias", "conteo_tipo", "conteo_zona", "historial"]
    assert llamadas[2][1] == {"tipo": None, "desde": AHORA - timedelta(minutes=30), "hasta": None}


def test_la_lista_blanca_son_solo_las_cinco_herramientas_de_lectura():
    assert h.NOMBRES_HERRAMIENTAS == {
        "listar_incidencias", "listar_evidencias", "contar_incidencias_por_tipo",
        "contar_incidencias_por_zona", "listar_historial_turnos",
    }


def test_cada_nombre_de_la_lista_blanca_se_ejecuta_y_ninguno_mas(modelos):
    modelos()

    for nombre in h.NOMBRES_HERRAMIENTAS:
        h.ejecutar_herramienta(nombre, {}, AHORA)  # no lanza
    with pytest.raises(ValueError):
        h.ejecutar_herramienta("atender", {}, AHORA)


def test_filas_a_json_serializa_datetime():
    texto = h.filas_a_json([{"FechaHora": datetime(2026, 11, 27, 10, 30), "Zona": "Patio"}])

    assert json.loads(texto) == [{"FechaHora": "2026-11-27 10:30:00", "Zona": "Patio"}]


@pytest.mark.parametrize("texto", [
    "¿qué pasó en el patio?", "cuántas evidencias hay en el patio", "que paso en el patio",
    "hubo amenazas hoy", "dame el resumen", "muéstrame las fotos del ingreso", "dime las incidencias",
    "cuando fue el ultimo sabotaje?", "¿Cuántos sabotajes hubo?",
    # regresion de la revision final (I1): sin tildes y con rodeos
    "muestrame las fotos del ingreso", "me puedes decir cuantas evidencias hay en el patio",
    "y cuantas fotos se tomaron en el patio", "muestra las evidencias del patio",
    "listar evidencias del patio", "donde hubo sabotajes", "cual fue la ultima incidencia",
])
def test_es_pregunta_detecta_preguntas_y_pedidos_de_datos(texto):
    assert h.es_pregunta(texto)


@pytest.mark.parametrize("texto", [
    "capturar evidencia en patio", "patio ampliar", "haz zoom que se vea mejor",
    "vista general", "ingreso mover derecha", "estacionamiento acercar",
])
def test_es_pregunta_no_captura_comandos_imperativos(texto):
    assert not h.es_pregunta(texto)


def test_argumentos_en_blanco_del_modelo_se_tratan_como_ausentes(modelos):
    """Regresion de la revision final (I3): un modelo chico suele mandar
    {"zona": "", "minutos_atras": 0, "limite": 0} para "sin filtro"."""
    llamadas = modelos()

    h.ejecutar_herramienta("listar_incidencias", {"zona": "", "minutos_atras": 0, "limite": 0}, AHORA)

    assert llamadas == [("incidencias", {
        "limite": h.LIMITE_FILAS_HERRAMIENTA, "zona": None, "tipo": None, "desde": None, "hasta": None})]


def test_minutos_atras_como_texto_numerico_se_acepta(modelos):
    llamadas = modelos()

    h.ejecutar_herramienta("listar_incidencias", {"minutos_atras": "60"}, AHORA)

    assert llamadas[0][1]["desde"] == AHORA - timedelta(minutes=60)


@pytest.mark.parametrize("zona", [["Patio"], 5])
def test_zona_que_no_es_texto_lanza_ValueError(zona, modelos):
    modelos()

    with pytest.raises(ValueError):
        h.ejecutar_herramienta("listar_incidencias", {"zona": zona}, AHORA)


@pytest.mark.parametrize("texto", ["capturar evidencia en patio", "toma una foto del patio", "saca foto del ingreso"])
def test_tiene_verbo_de_captura_reconoce_ordenes_de_capturar(texto):
    assert h.tiene_verbo_de_captura(texto)


@pytest.mark.parametrize("texto", ["hay evidencias en el patio", "quiero ver las evidencias del patio", "evidencias de hoy"])
def test_tiene_verbo_de_captura_no_confunde_consultas(texto):
    assert not h.tiene_verbo_de_captura(texto)


@pytest.mark.parametrize("herramienta, indice, esperado", [
    ("listar_incidencias", 0, "Panico"),
    ("contar_incidencias_por_tipo", 2, "Panico"),
    ("contar_incidencias_por_zona", 3, "Panico"),
])
def test_tipo_se_pasa_a_las_herramientas_de_incidencias(modelos, herramienta, indice, esperado):
    llamadas = modelos()

    h.ejecutar_herramienta(herramienta, {"tipo": "panico"}, AHORA)  # sin tilde ni mayuscula: se normaliza

    assert llamadas[0][1]["tipo"] == esperado


def test_tipo_desconocido_lanza_ValueError(modelos):
    modelos()

    with pytest.raises(ValueError):
        h.ejecutar_herramienta("listar_incidencias", {"tipo": "x'; DROP TABLE cam.Incidencias;--"}, AHORA)


def test_los_tipos_validos_son_los_del_check_de_la_bd():
    assert h.TIPOS_INCIDENCIA == {"Sabotaje", "Panico", "Fatiga", "Manual", "ComandoVoz", "Amenaza"}


def test_evidencias_e_historial_ignoran_tipo(modelos):
    llamadas = modelos()

    h.ejecutar_herramienta("listar_evidencias", {"tipo": "Panico"}, AHORA)

    assert "tipo" not in llamadas[0][1]


# ---- decision de enrutamiento (extraida del controlador para poder evaluarla) ----

@pytest.mark.parametrize("texto, accion, va_al_asistente", [
    ("¿cuántas evidencias hay en el patio?", "capturar", True),   # pregunta: nunca dispara captura
    ("capturar evidencia en patio", "capturar", False),           # orden explicita de captura
    ("hay evidencias en el patio", "capturar", True),             # 'capturar' sin verbo de captura: consulta
    ("blablabla", "desconocido", True),                           # ningun comando la reconoce
    ("patio acercar", "zoom_in", False),                          # comando imperativo
    ("vista general", "vista_general", False),
])
def test_debe_derivarse_al_asistente(texto, accion, va_al_asistente):
    assert h.debe_derivarse_al_asistente(texto, accion) is va_al_asistente


# ---- captura solo con orden explicita (hallazgo de la evaluacion conversacional) ----

@pytest.mark.parametrize("texto", [
    "toma evidencia del ingreso", "tomar una captura del pasillo", "saca una imagen del patio",
    "captura la imagen del patio", "saca una fotografia del estacionamiento", "toma la foto del ingreso",
])
def test_orden_explicita_de_captura_incluye_el_objeto_pegado_al_verbo(texto):
    assert h.tiene_verbo_de_captura(texto)


@pytest.mark.parametrize("texto", [
    "toma nota de las evidencias del patio", "saca conclusiones de las evidencias del ingreso",
    "toma en cuenta las fotos del pasillo", "oye toma las medidas y revisa la evidencia",
])
def test_un_verbo_de_captura_lejos_del_objeto_no_es_una_orden_de_capturar(texto):
    """Medido: 'toma nota de las evidencias del patio' ejecuto una captura real
    (archivo y fila en la BD): la unica accion que escribe no puede salir de una
    frase ambigua."""
    assert not h.tiene_verbo_de_captura(texto)


def test_una_frase_ambigua_con_evidencias_va_al_asistente_y_no_captura():
    assert h.debe_derivarse_al_asistente("jarvis toma nota de las evidencias del patio", "capturar")
