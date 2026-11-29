from datetime import datetime

import pytest

from app.models import evidencia_model, incidencia_model, turno_model

DESDE = datetime(2026, 11, 27, 10, 0)
HASTA = datetime(2026, 11, 27, 11, 0)


@pytest.fixture
def capturar(monkeypatch):
    llamadas = []

    def _instalar(modulo):
        monkeypatch.setattr(modulo, "query", lambda sql, params=(): llamadas.append((sql, params)) or [])
        return llamadas

    return _instalar


def test_incidencia_listar_sin_filtros_mantiene_parametros_y_no_agrega_where(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.listar()

    sql, params = llamadas[0]
    assert params == (200,)
    assert "WHERE" not in sql


def test_incidencia_listar_con_zona_y_rango(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.listar(limite=50, zona="Patio", desde=DESDE, hasta=HASTA)

    sql, params = llamadas[0]
    assert "z.Nombre = ?" in sql
    assert "i.FechaHora >= ?" in sql
    assert "i.FechaHora <= ?" in sql
    assert params == (50, "Patio", DESDE, HASTA)


def test_evidencia_listar_filtra_por_FechaCaptura(capturar):
    llamadas = capturar(evidencia_model)

    evidencia_model.listar(zona="Ingreso", desde=DESDE)

    sql, params = llamadas[0]
    assert "z.Nombre = ?" in sql
    assert "e.FechaCaptura >= ?" in sql
    assert params == (200, "Ingreso", DESDE)


def test_evidencia_listar_sin_filtros_no_agrega_where(capturar):
    llamadas = capturar(evidencia_model)

    evidencia_model.listar()

    sql, params = llamadas[0]
    assert params == (200,)
    assert "WHERE" not in sql


def test_conteo_por_tipo_filtra_zona_y_desde(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.conteo_por_tipo(zona="Patio", desde=DESDE)

    sql, params = llamadas[0]
    assert "z.Nombre = ?" in sql
    assert "i.FechaHora >= ?" in sql
    assert params == ("Patio", DESDE, "Simulacro")


def test_conteo_por_tipo_sin_filtros_no_agrega_where(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.conteo_por_tipo()

    sql, params = llamadas[0]
    assert params == ("Simulacro",)
    assert "NOT IN" in sql                 # los simulacros de la app movil nunca cuentan


def test_conteo_por_zona_filtra_desde(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.conteo_por_zona(desde=DESDE)

    sql, params = llamadas[0]
    assert "i.FechaHora >= ?" in sql
    assert params == (DESDE, "Simulacro")


def test_listar_historial_filtra_FechaCierre(capturar):
    llamadas = capturar(turno_model)

    turno_model.listar_historial(desde=DESDE, hasta=HASTA)

    sql, params = llamadas[0]
    assert "h.FechaCierre >= ?" in sql
    assert "h.FechaCierre <= ?" in sql
    assert params == (DESDE, HASTA)


def test_listar_historial_sin_filtros_no_agrega_where(capturar):
    llamadas = capturar(turno_model)

    turno_model.listar_historial()

    sql, params = llamadas[0]
    assert params == ()
    assert "WHERE" not in sql


# ---- filtro por tipo (revision final: "¿hubo panico hoy?" ignoraba el tipo) ----

def test_incidencia_listar_con_tipo_filtra_en_sql_y_no_solo_en_el_narrador(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.listar(zona="Patio", tipo="Panico", desde=DESDE)

    sql, params = llamadas[0]
    assert "i.Tipo = ?" in sql
    assert params == (200, "Patio", "Panico", DESDE)


def test_incidencia_listar_sin_tipo_no_filtra_por_tipo(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.listar(zona="Patio")

    assert "i.Tipo = ?" not in llamadas[0][0]


def test_conteo_por_tipo_acepta_tipo(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.conteo_por_tipo(zona="Patio", tipo="Sabotaje", hasta=HASTA)

    sql, params = llamadas[0]
    assert "i.Tipo = ?" in sql and "GROUP BY i.Tipo" in sql
    assert params == ("Patio", "Sabotaje", HASTA, "Simulacro")


def test_conteo_por_zona_acepta_tipo(capturar):
    llamadas = capturar(incidencia_model)

    incidencia_model.conteo_por_zona(desde=DESDE, tipo="Amenaza")

    sql, params = llamadas[0]
    assert "i.Tipo = ?" in sql
    assert params == ("Amenaza", DESDE, "Simulacro")
