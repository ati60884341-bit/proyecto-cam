import pytest

from app.models import zona_alias_model

# el conftest sustituye `listar` en cada test (para que ninguno toque la BD): aqui se prueba la funcion REAL
LISTAR_REAL = zona_alias_model.listar


@pytest.fixture
def llamadas(monkeypatch):
    registro = []
    monkeypatch.setattr(zona_alias_model, "query",
                        lambda sql, params=(): registro.append(("query", sql, params)) or [{"IdAlias": 1}])
    monkeypatch.setattr(zona_alias_model, "execute",
                        lambda sql, params=(), return_id=False: registro.append(("execute", sql, params, return_id)) or 7)
    return registro


def test_listar_trae_el_alias_con_el_nombre_de_su_zona(llamadas):
    filas = LISTAR_REAL()

    _, sql, params = llamadas[0]
    assert filas == [{"IdAlias": 1}] and params == ()
    assert "cam.ZonaAlias" in sql and "cam.Zonas" in sql and "Alias" in sql and "AS Zona" in sql


def test_agregar_inserta_y_devuelve_el_id(llamadas):
    nuevo = zona_alias_model.agregar(2, "deposito")

    _, sql, params, return_id = llamadas[0]
    assert nuevo == 7 and params == (2, "deposito") and return_id is True
    assert "INSERT INTO cam.ZonaAlias" in sql and "OUTPUT INSERTED.IdAlias" in sql


def test_quitar_borra_por_id(llamadas):
    zona_alias_model.quitar(5)

    _, sql, params, _ = llamadas[0]
    assert params == (5,) and "DELETE FROM cam.ZonaAlias" in sql and "IdAlias = ?" in sql
