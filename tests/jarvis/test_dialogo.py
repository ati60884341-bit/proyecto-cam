import pytest

from app.jarvis import dialogo
from app.jarvis.contexto import Contexto
from app.jarvis.interprete import Intencion
from app.jarvis.normalizador import normalizar
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def ctx(reloj):
    return Contexto(ahora=reloj)


def con_accion(ctx, accion, zona="Patio", direccion=None, orden_explicita=False):
    ctx.recordar_zona(zona)
    ctx.recordar_accion(Intencion("comando", accion=accion, zona=zona, direccion=direccion,
                                  orden_explicita=orden_explicita))
    return ctx


def resolver(frase, ctx):
    norma = normalizar(frase)
    return dialogo.resolver(norma, norma.split(), ZONAS, ctx)


def firma(i):
    return (i.tipo, i.accion, i.zona, i.direccion, i.inferida)


# ---------------- "mas" y "un poco mas" ----------------

@pytest.mark.parametrize("frase", ["más", "un poco más", "otro poco más"])
@pytest.mark.parametrize("accion", ["zoom_in", "zoom_out"])
def test_mas_tras_un_zoom_repite_el_mismo_zoom_en_la_misma_zona(ctx, frase, accion):
    con_accion(ctx, accion)

    assert firma(resolver(frase, ctx)) == ("comando", accion, "Patio", None, True)


@pytest.mark.parametrize("accion", ["capturar", "ampliar", "abrir_pantalla", "zoom_reset", "mover"])
def test_mas_tras_otra_cosa_no_se_entiende(ctx, accion):
    con_accion(ctx, accion, direccion="derecha" if accion == "mover" else None)

    assert resolver("un poco más", ctx) is None


# ---------------- "mas a la derecha" ----------------

@pytest.mark.parametrize("frase, direccion", [
    ("un poco más a la derecha", "derecha"), ("más a la izquierda", "izquierda"), ("más arriba", "arriba"),
    ("un poco más hacia abajo", "abajo"),
])
def test_mas_hacia_un_lado_tras_mover_mueve_en_esa_direccion(ctx, frase, direccion):
    con_accion(ctx, "mover", direccion="izquierda")

    assert firma(resolver(frase, ctx)) == ("comando", "mover", "Patio", direccion, True)


def test_mas_hacia_un_lado_sin_haber_movido_no_se_entiende(ctx):
    con_accion(ctx, "zoom_in")

    assert resolver("un poco más a la derecha", ctx) is None


# ---------------- "regresalo" (D2) ----------------

@pytest.mark.parametrize("frase", ["regrésalo", "devuélvelo", "déjalo como estaba"])
@pytest.mark.parametrize("accion", ["zoom_in", "zoom_out"])
def test_regresalo_tras_un_zoom_es_zoom_normal(ctx, frase, accion):
    con_accion(ctx, accion)

    assert firma(resolver(frase, ctx)) == ("comando", "zoom_reset", "Patio", None, True)


@pytest.mark.parametrize("direccion, opuesta", [("izquierda", "derecha"), ("derecha", "izquierda"),
                                                 ("arriba", "abajo"), ("abajo", "arriba")])
def test_regresalo_tras_mover_va_en_la_direccion_opuesta(ctx, direccion, opuesta):
    con_accion(ctx, "mover", direccion=direccion)

    assert firma(resolver("regrésalo", ctx)) == ("comando", "mover", "Patio", opuesta, True)


@pytest.mark.parametrize("accion", ["abrir_pantalla", "capturar", "ampliar", "reconectar", "zoom_reset"])
def test_regresalo_tras_otra_cosa_pregunta_que_deshacer_y_nunca_acciona(ctx, accion):
    con_accion(ctx, accion)

    r = resolver("regrésalo", ctx)

    assert r.tipo == "comando" and r.faltantes == ("deshacer",)


# ---------------- "otra vez" ----------------

@pytest.mark.parametrize("frase", ["otra vez", "de nuevo", "repite", "repítelo", "otra"])
def test_otra_vez_repite_la_accion_guardada_como_inferida(ctx, frase):
    con_accion(ctx, "capturar", orden_explicita=True)

    r = resolver(frase, ctx)

    assert (r.accion, r.zona, r.orden_explicita, r.inferida) == ("capturar", "Patio", True, True)


# ---------------- elipsis: "y en el ingreso" ----------------

@pytest.mark.parametrize("frase", ["¿y en el ingreso?", "y el ingreso", "y en el ingreso"])
def test_la_elipsis_cambia_la_zona_de_la_ultima_accion_de_camara(ctx, frase):
    con_accion(ctx, "zoom_in")

    assert firma(resolver(frase, ctx)) == ("comando", "zoom_in", "Ingreso", None, True)


def test_la_elipsis_sobre_una_captura_queda_inferida_para_que_pida_confirmacion(ctx):
    con_accion(ctx, "capturar", orden_explicita=True)

    r = resolver("¿y en el ingreso?", ctx)

    assert (r.accion, r.zona, r.inferida) == ("capturar", "Ingreso", True)


def test_la_elipsis_sobre_una_pantalla_no_se_entiende(ctx):
    con_accion(ctx, "abrir_pantalla", zona=None)

    assert resolver("y en el ingreso", ctx) is None


def test_la_elipsis_sobre_una_consulta_reescribe_la_consulta_con_la_zona_nueva(ctx):
    ctx.recordar_consulta("¿Qué pasó en el patio en la última hora?", "Patio")

    r = resolver("¿y en el ingreso?", ctx)

    assert r.tipo == "datos" and r.ranuras["consulta"] == "que paso en el ingreso en la ultima hora"


def test_manda_lo_mas_reciente_si_hubo_una_accion_y_luego_una_consulta(ctx):
    con_accion(ctx, "zoom_in")
    ctx.recordar_consulta("que paso en el patio hoy", "Patio")

    assert resolver("y el ingreso", ctx).tipo == "datos"


def test_manda_lo_mas_reciente_si_hubo_una_consulta_y_luego_una_accion(ctx):
    ctx.recordar_consulta("que paso en el patio hoy", "Patio")
    con_accion(ctx, "zoom_in")

    assert resolver("y el ingreso", ctx).accion == "zoom_in"


@pytest.mark.parametrize("frase", ["y el patio y el ingreso", "y la cocina", "y ayer", "y", "y que mas"])
def test_la_elipsis_que_no_es_de_una_sola_zona_conocida_no_se_entiende(ctx, frase):
    con_accion(ctx, "zoom_in")

    assert resolver(frase, ctx) is None


# ---------------- sin contexto o caducado ----------------

FRASES = ["más", "un poco más", "un poco más a la derecha", "regrésalo", "devuélvelo", "déjalo como estaba",
          "otra vez", "de nuevo", "repite", "otra", "¿y en el ingreso?", "y el patio"]


@pytest.mark.parametrize("frase", FRASES)
def test_sin_contexto_nada_se_resuelve(ctx, frase):
    assert resolver(frase, ctx) is None


@pytest.mark.parametrize("frase", FRASES)
def test_con_el_contexto_caducado_nada_se_resuelve(ctx, reloj, frase):
    con_accion(ctx, "mover", direccion="derecha")
    ctx.recordar_consulta("que paso en el patio", "Patio")
    reloj.avanzar(301)

    assert resolver(frase, ctx) is None


@pytest.mark.parametrize("frase", ["acerca el patio", "toma una foto", "hola", "que paso hoy", "", "atiende esa"])
def test_las_frases_normales_no_las_toca_el_resolver(ctx, frase):
    con_accion(ctx, "zoom_in")

    assert resolver(frase, ctx) is None


# ---------------- completar_zona ----------------

def test_completar_zona_rellena_la_zona_del_contexto_y_marca_inferida(ctx):
    ctx.recordar_zona("Patio")
    faltante = Intencion("comando", accion="zoom_in", faltantes=("zona",))

    r = dialogo.completar_zona(faltante, ctx)

    assert (r.zona, r.inferida, r.faltantes, r.accion) == ("Patio", True, (), "zoom_in")


def test_completar_zona_en_una_captura_conserva_la_orden_explicita_pero_queda_inferida(ctx):
    ctx.recordar_zona("Patio")
    faltante = Intencion("comando", accion="capturar", orden_explicita=True, faltantes=("zona",))

    r = dialogo.completar_zona(faltante, ctx)

    assert (r.zona, r.inferida, r.orden_explicita) == ("Patio", True, True)


def test_completar_zona_en_un_mover_sin_direccion_sigue_faltando_la_direccion(ctx):
    ctx.recordar_zona("Patio")
    faltante = Intencion("comando", accion="mover", faltantes=("zona", "direccion"))

    assert dialogo.completar_zona(faltante, ctx) is faltante


@pytest.mark.parametrize("intencion", [
    Intencion("comando", accion="zoom_in", zona="Ingreso"),                       # ya dijo la zona
    Intencion("comando", accion="amenaza_off"),                                    # no pide zona
    Intencion("comando", accion="atender_incidencias", faltantes=("referencia",)),
    Intencion("comando", accion="verificar_evidencia", faltantes=("numero",)),
    Intencion("datos"),
])
def test_completar_zona_no_toca_lo_que_no_le_falta_la_zona(ctx, intencion):
    ctx.recordar_zona("Patio")

    assert dialogo.completar_zona(intencion, ctx) is intencion


def test_completar_zona_sin_contexto_o_caducado_deja_la_intencion_igual(ctx, reloj):
    faltante = Intencion("comando", accion="zoom_in", faltantes=("zona",))
    assert dialogo.completar_zona(faltante, ctx) is faltante

    ctx.recordar_zona("Patio")
    reloj.avanzar(301)
    assert dialogo.completar_zona(faltante, ctx) is faltante
