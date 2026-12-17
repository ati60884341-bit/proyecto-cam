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


@pytest.mark.parametrize("frase", ["elimina la camara 1", "quita la camara 1", "borra la camara 2", "da de baja la camara 1"])
def test_lo_prohibido_sigue_prohibido_aunque_se_diga_con_el_numero(ctx, frase):
    ctx.c._procesar_comando_manual(frase)

    assert any("a mano" in e.lower() for e in ctx.v.eventos), ctx.v.eventos
    assert ctx.c.factor_zoom == {}


def test_camara_numero_foto_captura_como_en_el_manual_anterior(ctx):
    capturas = []
    ctx.c.capturar_evidencia = lambda zona: capturas.append(zona) or True

    ctx.c._procesar_comando_manual("camara 1 foto")

    assert capturas == ["Patio"]


def test_camara_numero_ronda_y_parar_ronda_son_la_patrulla_de_esa_camara(ctx, monkeypatch):
    llamadas = []
    monkeypatch.setattr(type(ctx.c.entorno), "funcion_camara", lambda self, zona, funcion: llamadas.append((zona, funcion)) or "ok")

    ctx.c._procesar_comando_manual("camara 2 ronda")
    ctx.c._procesar_comando_manual("camara 2 parar ronda")

    assert llamadas == [("Ingreso Principal", "ronda_on"), ("Ingreso Principal", "ronda_off")]


def test_las_funciones_de_imou_aceptan_una_camara_guardada_como_imou(ctx, monkeypatch):
    monkeypatch.setattr("app.controllers.monitoreo_controller.imou_cloud.configurada", lambda: False)
    ctx.c.camaras_por_zona["Patio"] = {"IdCamara": 1, "IdZona": 1, "Nombre": "Patio", "Clave": "Patio", "Marca": "Imou",
                                       "TipoConexion": "RTSP", "UrlConexion": "rtsp://admin:x@192.168.1.5:554/"}

    resultado = ctx.c._accion_nube_imou("Patio", "luz_on")

    assert "no es Imou" not in resultado and "Falta configurar la nube Imou" in resultado


def test_el_manual_no_interpreta_como_html_el_nombre_de_una_camara():
    from app.views.dashboard_view import html_manual_comandos

    html = html_manual_comandos([(1, "<b>Hola</b><img src=x onerror=1>")], [])

    assert "<b>Hola</b>" not in html and "&lt;b&gt;Hola&lt;/b&gt;" in html


@pytest.mark.parametrize("frase", ["jarvis camara 1 acerca", "Jarvis, cámara 1 acerca"])
def test_con_la_palabra_jarvis_delante_la_camara_primero_tambien_funciona(ctx, frase):
    """Bug real: «jarvis camara 1 ampliar» daba «jarvis Patio ampliar» (zona antes del verbo) y Jarvis contestaba
    «No entendí la pregunta»: la palabra de activacion impedia detectar el formato de «camara 1 acerca»."""
    ctx.c._on_hipotesis_voz([frase])

    assert ctx.c.factor_zoom["Patio"] == 1.5


def test_con_jarvis_delante_el_formato_del_manual_anterior_sigue_valiendo(ctx):
    ctx.c._on_hipotesis_voz(["jarvis camara 2 acerca"])

    assert ctx.c.factor_zoom["Ingreso Principal"] == 1.5 and "Patio" not in ctx.c.factor_zoom
