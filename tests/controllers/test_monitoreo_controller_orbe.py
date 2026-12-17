import pytest

from conftest import AsistenteVozFalso


@pytest.fixture
def ctx(construir_controlador):
    controlador, vista = construir_controlador()
    return type("Ctx", (), dict(c=controlador, v=vista, voz=controlador.voz))


def _activar_microfono(ctx):
    ctx.v.asistente_voz_alternado.emit(True, None)
    return AsistenteVozFalso.instancias[-1]


def test_sin_microfono_el_orbe_esta_apagado(ctx):
    ctx.c._actualizar_orbe()

    assert ctx.v.estado_jarvis == "apagado"


def test_con_el_microfono_activo_pasa_a_reposo(ctx):
    _activar_microfono(ctx)

    ctx.c._actualizar_orbe()

    assert ctx.v.estado_jarvis == "reposo"


def test_escuchando_con_manos_libres_y_de_vuelta_a_reposo(ctx):
    hilo = _activar_microfono(ctx)

    hilo.escuchando.emit(True)
    ctx.c._actualizar_orbe()
    assert ctx.v.estado_jarvis == "escuchando"

    hilo.escuchando.emit(False)
    ctx.c._actualizar_orbe()
    assert ctx.v.estado_jarvis == "reposo"


def test_pensando_mientras_el_asistente_responde(ctx):
    _activar_microfono(ctx)
    ctx.c.hilo_asistente = object()

    ctx.c._actualizar_orbe()

    assert ctx.v.estado_jarvis == "pensando"


def test_hablando_mientras_jarvis_dice_la_respuesta(ctx):
    _activar_microfono(ctx)
    ctx.voz.hablando = True

    ctx.c._actualizar_orbe()

    assert ctx.v.estado_jarvis == "hablando"


def test_apagar_el_microfono_en_plena_escucha_lo_deja_apagado(ctx):
    hilo = _activar_microfono(ctx)
    hilo.escuchando.emit(True)

    ctx.v.asistente_voz_alternado.emit(False, None)
    ctx.c._actualizar_orbe()

    assert ctx.v.estado_jarvis == "apagado"


def test_la_vista_solo_recibe_el_estado_cuando_cambia(ctx):
    ctx.c._actualizar_orbe()
    ctx.c._actualizar_orbe()

    assert ctx.v.estados_jarvis == ["apagado"]


def test_el_volumen_del_microfono_llega_al_orbe(ctx):
    hilo = _activar_microfono(ctx)

    hilo.nivel.emit(0.4)

    assert ctx.v.nivel_jarvis == pytest.approx(0.4)
