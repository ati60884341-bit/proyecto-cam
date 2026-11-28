import pytest

from app.models import incidencia_model

SQL_BASE = ("SELECT TOP (?) i.IdIncidencia, z.Nombre AS Zona, i.Tipo, i.Severidad, i.Descripcion, "
            "i.FechaHora, i.Atendida "
            "FROM cam.Incidencias i JOIN cam.Zonas z ON z.IdZona = i.IdZona")


@pytest.fixture
def consultas(monkeypatch):
    llamadas = []

    def falso(sql, params=()):
        llamadas.append((sql, params))
        return [{"id": 3}, {"id": 5}]

    monkeypatch.setattr(incidencia_model, "query", falso)
    return llamadas


def test_listar_sin_los_argumentos_nuevos_es_identico_al_de_siempre(consultas):
    incidencia_model.listar()
    incidencia_model.listar(zona="Patio", tipo="Sabotaje")

    assert consultas[0] == (SQL_BASE + " ORDER BY i.FechaHora DESC", (200,))
    assert consultas[1] == (SQL_BASE + " WHERE z.Nombre = ? AND i.Tipo = ? ORDER BY i.FechaHora DESC",
                            (200, "Patio", "Sabotaje"))


def test_listar_solo_sin_atender(consultas):
    incidencia_model.listar(atendida=False)

    assert "i.Atendida = 0" in consultas[0][0] and consultas[0][1] == (200,)


def test_listar_puede_excluir_tipos(consultas):
    incidencia_model.listar(zona="Patio", excluir_tipos=("Panico", "Amenaza"))

    sql, params = consultas[0]
    assert "i.Tipo NOT IN (?, ?)" in sql
    assert params == (200, "Patio", "Panico", "Amenaza")


def test_atender_varias_actualiza_solo_las_pendientes_y_nunca_panico_ni_amenaza(consultas):
    ids = incidencia_model.atender_varias([3, 5])

    sql, params = consultas[0]
    assert ids == [3, 5]
    assert "IdIncidencia IN (?, ?)" in sql and "Atendida = 0" in sql and "Tipo NOT IN (?, ?)" in sql
    assert params == (3, 5, "Panico", "Amenaza")


def test_atender_varias_sin_ids_no_toca_la_bd(consultas):
    assert incidencia_model.atender_varias([]) == []
    assert consultas == []


def test_atender_varias_rechaza_mas_de_50(consultas):
    with pytest.raises(ValueError):
        incidencia_model.atender_varias(list(range(51)))
    assert consultas == []


def test_excluir_tipos_solo_puede_agregar_nunca_quitar_los_basicos(consultas):
    incidencia_model.atender_varias([1], excluir_tipos=())
    incidencia_model.atender_varias([1], excluir_tipos=("Fatiga",))

    assert consultas[0][1] == (1, "Panico", "Amenaza")
    assert consultas[1][1] == (1, "Panico", "Amenaza", "Fatiga")
