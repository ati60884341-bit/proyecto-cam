import pytest

from app.models import evidencia_model


@pytest.fixture
def consultas(monkeypatch):
    llamadas = []
    monkeypatch.setattr(evidencia_model, "query", lambda sql, params=(): llamadas.append((sql, params)) or [])
    monkeypatch.setattr(evidencia_model, "query_one",
                        lambda sql, params=(): llamadas.append((sql, params)) or {"IdEvidencia": 5})
    return llamadas


def test_obtener_devuelve_la_fila(consultas):
    fila = evidencia_model.obtener(5)

    sql, params = consultas[0]
    assert fila == {"IdEvidencia": 5} and params == (5,)
    assert "e.IdEvidencia = ?" in sql and "e.RutaArchivo" in sql and "e.HashSHA256" in sql


def test_obtener_de_una_evidencia_inexistente_es_none(monkeypatch):
    monkeypatch.setattr(evidencia_model, "query_one", lambda sql, params=(): None)

    assert evidencia_model.obtener(99) is None


def test_listar_filtra_por_tipo_de_archivo_sin_cambiar_lo_existente(consultas):
    evidencia_model.listar(zona="Patio", tipo_archivo="Foto")
    evidencia_model.listar()

    assert "e.TipoArchivo = ?" in consultas[0][0] and consultas[0][1] == (200, "Patio", "Foto")
    assert "TipoArchivo = ?" not in consultas[1][0] and consultas[1][1] == (200,)


def test_listar_y_obtener_traen_el_tipo_de_la_incidencia_ligada(consultas):
    evidencia_model.listar()
    evidencia_model.obtener(5)

    for sql, _ in consultas:
        assert "i.Tipo AS TipoIncidencia" in sql
        assert "LEFT JOIN cam.Incidencias i ON i.IdIncidencia = e.IdIncidencia" in sql
