import pytest

from app.jarvis.contexto import Contexto
from app.jarvis.interprete import Intencion
from reloj_falso import Reloj


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def ctx(reloj):
    return Contexto(ahora=reloj)


FILAS = [{"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-27 11:20:00", "Extra": "x"},
         {"IdIncidencia": 7, "Zona": "Ingreso", "Tipo": "Fatiga", "FechaHora": "2026-11-27 11:05:00"}]


def test_sin_nada_recordado_todo_esta_vacio(ctx):
    assert ctx.zona is None and ctx.accion is None and ctx.incidencias == ()
    assert ctx.consulta is None and ctx.consulta_zona is None


def test_recuerda_la_zona_la_accion_las_incidencias_y_la_consulta(ctx):
    intencion = Intencion("comando", accion="zoom_in", zona="Patio")
    ctx.recordar_zona("Patio")
    ctx.recordar_accion(intencion)
    ctx.recordar_incidencias(FILAS)
    ctx.recordar_consulta("que paso en el patio", "Patio")

    assert ctx.zona == "Patio" and ctx.accion is intencion
    assert [f["IdIncidencia"] for f in ctx.incidencias] == [9, 7]
    assert ctx.consulta == "que paso en el patio" and ctx.consulta_zona == "Patio"


def test_las_incidencias_solo_guardan_los_campos_que_se_usan(ctx):
    ctx.recordar_incidencias(FILAS)

    assert set(ctx.incidencias[0]) == {"IdIncidencia", "Zona", "Tipo", "FechaHora"}


def test_vigencia_de_300_segundos(ctx, reloj):
    ctx.recordar_zona("Patio")
    ctx.recordar_incidencias(FILAS)

    reloj.avanzar(299)
    assert ctx.zona == "Patio" and len(ctx.incidencias) == 2
    reloj.avanzar(2)                                                    # 301 s desde el ultimo recordar
    assert ctx.zona is None and ctx.incidencias == () and ctx.accion is None and ctx.consulta is None


def test_cada_recordar_renueva_la_vigencia_de_todo(ctx, reloj):
    ctx.recordar_zona("Patio")
    reloj.avanzar(200)
    ctx.recordar_consulta("cuantas incidencias hubo", None)
    reloj.avanzar(200)                                                   # 400 s desde la zona, 200 desde la consulta

    assert ctx.zona == "Patio" and ctx.consulta == "cuantas incidencias hubo"


def test_lo_caducado_no_reaparece_al_recordar_otra_cosa(ctx, reloj):
    ctx.recordar_zona("Patio")
    reloj.avanzar(400)
    ctx.recordar_consulta("hola", None)

    assert ctx.zona is None and ctx.consulta == "hola"


def test_recordar_incidencias_copia_y_deja_inmutable(ctx):
    filas = [dict(FILAS[0])]
    ctx.recordar_incidencias(filas)
    filas[0]["Tipo"] = "Panico"
    filas.append({"IdIncidencia": 1})

    assert len(ctx.incidencias) == 1 and ctx.incidencias[0]["Tipo"] == "Sabotaje"
    with pytest.raises(TypeError):
        ctx.incidencias[0]["Tipo"] = "otra"


def test_recordar_incidencias_ignora_filas_sin_id_y_acepta_vacio(ctx):
    ctx.recordar_incidencias([{"Zona": "Patio"}, {"IdIncidencia": "x"}, {"IdIncidencia": 3, "Tipo": "Fatiga"}])
    assert [f["IdIncidencia"] for f in ctx.incidencias] == [3]
    ctx.recordar_incidencias([])
    assert ctx.incidencias == ()


def test_limpiar_olvida_todo(ctx):
    ctx.recordar_zona("Patio")
    ctx.recordar_incidencias(FILAS)
    ctx.limpiar()

    assert ctx.zona is None and ctx.incidencias == () and ctx.accion is None


def test_ultimo_dice_si_lo_mas_reciente_fue_una_accion_o_una_consulta(ctx, reloj):
    assert ctx.ultimo is None
    ctx.recordar_accion(Intencion("comando", accion="zoom_in", zona="Patio"))
    assert ctx.ultimo == "accion"
    ctx.recordar_consulta("que paso hoy", None)
    assert ctx.ultimo == "consulta"
    ctx.recordar_accion(Intencion("comando", accion="zoom_in", zona="Patio"))
    assert ctx.ultimo == "accion"
    reloj.avanzar(301)
    assert ctx.ultimo is None
