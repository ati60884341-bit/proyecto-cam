"""«camara 3 acerca»: el numero del circulo de cada recuadro (main) se entiende como la zona de esa camara (Jarvis)."""
import pytest

from conftest import CamaraFalsa


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    controlador, vista = construir_controlador()
    vista.camaras_para_voz = lambda: [(1, "Patio"), (2, "Ingreso Principal")]
    for nombre in ("Patio", "Ingreso Principal"):
        controlador.hilos_camara[nombre] = CamaraFalsa()
        controlador.zonas_por_nombre[nombre] = {"IdZona": 1, "Nombre": nombre}
    monkeypatch.setattr("app.controllers.monitoreo_controller.comando_model.registrar", lambda *a, **k: None)
    return type("Ctx", (), dict(c=controlador, v=vista))


def test_camara_y_numero_acerca_esa_camara(ctx):
    ctx.c._procesar_comando_manual("acerca la camara 1")

    assert ctx.c.factor_zoom["Patio"] == 1.5


def test_canal_y_numero_tambien_vale_y_se_ignora_la_mayuscula(ctx):
    ctx.c._procesar_comando_manual("Camara 2 acerca")

    assert ctx.c.factor_zoom["Ingreso Principal"] == 1.5 and "Patio" not in ctx.c.factor_zoom


def test_una_camara_que_no_existe_no_se_adivina(ctx):
    ctx.c._procesar_comando_manual("acerca la camara 9")

    assert ctx.c.factor_zoom == {}


def test_por_el_nombre_sigue_valiendo(ctx):
    ctx.c._procesar_comando_manual("acerca el patio")

    assert ctx.c.factor_zoom["Patio"] == 1.5


def test_lo_dicho_con_el_boton_apretado_tambien_resuelve_el_numero_sin_decir_jarvis(ctx):
    ctx.c._on_texto_voz("camara 1 acerca")

    assert ctx.c.factor_zoom["Patio"] == 1.5


def test_la_voz_manos_libres_resuelve_el_numero_si_se_dijo_jarvis(ctx):
    ctx.c._on_hipotesis_voz(["jarvis acerca la camara 2"])

    assert ctx.c.factor_zoom["Ingreso Principal"] == 1.5


def test_el_formato_del_manual_anterior_con_la_camara_primero_llega_a_los_presets(ctx):
    ctx.c._procesar_comando_manual("camara 1 preset 2 guardar")

    assert any("preset" in e.lower() for e in ctx.v.eventos) and not any("en qué zona" in e for e in ctx.v.eventos)
