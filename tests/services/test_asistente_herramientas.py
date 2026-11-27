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
        "limite": h.LIMITE_FILAS_HERRAMIENTA, "zona": "Patio",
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


@pytest.mark.parametrize("valor", ["una hora", -5, 0, True, 1.5])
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
    assert llamadas[2][1] == {"desde": AHORA - timedelta(minutes=30), "hasta": None}


def test_herramientas_solo_exponen_las_cinco_de_lectura():
    nombres = {t["function"]["name"] for t in h.HERRAMIENTAS}

    assert nombres == {
        "listar_incidencias", "listar_evidencias", "contar_incidencias_por_tipo",
        "contar_incidencias_por_zona", "listar_historial_turnos",
    }
    assert all(t["type"] == "function" for t in h.HERRAMIENTAS)


def test_filas_a_json_serializa_datetime():
    texto = h.filas_a_json([{"FechaHora": datetime(2026, 11, 27, 10, 30), "Zona": "Patio"}])

    assert json.loads(texto) == [{"FechaHora": "2026-11-27 10:30:00", "Zona": "Patio"}]


@pytest.mark.parametrize("texto", [
    "¿qué pasó en el patio?", "cuántas evidencias hay en el patio", "que paso en el patio",
    "hubo amenazas hoy", "dame el resumen", "muéstrame las fotos del ingreso", "dime las incidencias",
    "cuando fue el ultimo sabotaje?", "¿Cuántos sabotajes hubo?",
])
def test_es_pregunta_detecta_preguntas_y_pedidos_de_datos(texto):
    assert h.es_pregunta(texto)


@pytest.mark.parametrize("texto", [
    "capturar evidencia en patio", "patio ampliar", "haz zoom que se vea mejor",
    "vista general", "ingreso mover derecha", "estacionamiento acercar",
])
def test_es_pregunta_no_captura_comandos_imperativos(texto):
    assert not h.es_pregunta(texto)
