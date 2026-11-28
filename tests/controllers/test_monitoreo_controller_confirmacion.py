import pytest

from app.jarvis.nucleo import Entrada
from conftest import RelojFalso

APAGAR = "apaga la detección de amenazas"
DESCRIPCION = "Apagar la detección de amenazas"
APAGADA = "Detección de amenazas apagada"


def voz(texto, *alternativas):
    return Entrada(texto, "voz", (texto, *alternativas))


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    reloj = RelojFalso()
    controlador, vista = construir_controlador(ahora=reloj)
    registros, auditoria = [], []
    monkeypatch.setattr(
        "app.controllers.monitoreo_controller.comando_model.registrar",
        lambda id_usuario, comando, resultado, origen=None, confirmada_por=None: (
            registros.append((id_usuario, comando, resultado)), auditoria.append((origen, confirmada_por))),
    )
    return type("Ctx", (), dict(c=controlador, v=vista, reloj=reloj, tarjeta=controlador.tarjeta,
                                voz=controlador.voz, registros=registros, auditoria=auditoria))


def test_apagar_pide_confirmacion_muestra_la_tarjeta_y_no_apaga_todavia(ctx):
    ctx.c._procesar_comando_manual(APAGAR)

    assert ctx.tarjeta.visible and ctx.tarjeta.descripcion == DESCRIPCION and ctx.tarjeta.segundos == 15
    assert ctx.c.deteccion_amenaza_activa is True
    assert ctx.registros == []
    assert any("¿Lo hago?" in e for e in ctx.v.eventos)


def test_un_si_escrito_confirma_apaga_y_oculta_la_tarjeta(ctx):
    ctx.c._procesar_comando_manual(APAGAR)

    ctx.c._procesar_comando_manual("sí")

    assert ctx.c.deteccion_amenaza_activa is False
    assert ctx.tarjeta.visible is False
    assert ctx.registros == [(1, "sí", APAGADA)] and ctx.auditoria == [("texto", "texto")]


def test_el_boton_aceptar_apaga_y_se_audita_como_boton(ctx):
    ctx.c._procesar_comando_manual(APAGAR)

    ctx.tarjeta.aceptada.emit()

    assert ctx.c.deteccion_amenaza_activa is False and ctx.tarjeta.visible is False
    assert ctx.auditoria == [("boton", "boton")]


def test_el_boton_cancelar_no_apaga_y_queda_auditado(ctx):
    ctx.c._procesar_comando_manual(APAGAR)

    ctx.tarjeta.cancelada.emit()

    assert ctx.c.deteccion_amenaza_activa is True and ctx.tarjeta.visible is False
    assert ctx.auditoria == [("boton", None)] and "Cancelado" in ctx.registros[0][2]


def test_los_botones_sin_pendiente_no_hacen_nada(ctx):
    ctx.tarjeta.aceptada.emit()
    ctx.tarjeta.cancelada.emit()

    assert ctx.registros == [] and ctx.c.deteccion_amenaza_activa is True


def test_la_cuenta_regresiva_baja_y_al_vencer_no_se_ejecuta_Review_Focus_1(ctx):
    ctx.c._procesar_comando_manual(APAGAR)

    ctx.reloj.avanzar(5)
    ctx.c._tick_confirmacion()
    assert ctx.tarjeta.segundos == 10 and ctx.tarjeta.visible

    ctx.reloj.avanzar(10)
    ctx.c._tick_confirmacion()
    assert ctx.tarjeta.visible is False
    assert ctx.c.deteccion_amenaza_activa is True
    assert any("venció" in e for e in ctx.v.eventos)
    assert ctx.auditoria == [("texto", None)]

    ctx.c._procesar_comando_manual("sí")           # un si tardio no significa nada
    assert ctx.c.deteccion_amenaza_activa is True and len(ctx.registros) == 1


def test_un_si_justo_despues_de_vencer_no_pierde_el_aviso_de_vencimiento(ctx):
    ctx.c._procesar_comando_manual(APAGAR)
    ctx.reloj.avanzar(16)

    ctx.c._procesar_comando_manual("sí")           # llega antes del siguiente tick

    assert ctx.c.deteccion_amenaza_activa is True
    assert any("venció" in e for e in ctx.v.eventos)


def test_la_propuesta_por_voz_se_dice_y_su_vencimiento_tambien(ctx):
    ctx.c._atender(voz("jarvis, " + APAGAR))
    assert "¿Lo hago?" in ctx.voz.dichas[-1]

    ctx.reloj.avanzar(15)
    ctx.c._tick_confirmacion()

    assert "venció" in ctx.voz.dichas[-1]
    assert ctx.auditoria == [("voz", None)]


def test_el_caso_medido_jarvis_y_jarvis_si_confirma_por_voz_Review_Focus_1(ctx):
    ctx.c._atender(voz("jarvis, " + APAGAR))

    ctx.c._atender(voz("jarvis y", "jarvis sí"))

    assert ctx.c.deteccion_amenaza_activa is False and ctx.tarjeta.visible is False
    assert ctx.auditoria == [("voz", "voz")]


def test_un_no_ajeno_con_jarvis_si_secundario_no_confirma(ctx):
    ctx.c._atender(voz("jarvis, " + APAGAR))

    ctx.c._atender(voz("no", "jarvis sí"))

    assert ctx.c.deteccion_amenaza_activa is True and ctx.tarjeta.visible is True


def test_jarvis_no_cancela_aunque_otra_hipotesis_diga_si(ctx):
    ctx.c._atender(voz("jarvis, " + APAGAR))

    ctx.c._atender(voz("jarvis no", "jarvis sí"))

    assert ctx.c.deteccion_amenaza_activa is True and ctx.tarjeta.visible is False


def test_apagar_con_la_palabra_solo_en_una_hipotesis_secundaria_no_propone_nada_Review_Focus_2(ctx):
    ctx.c._atender(voz(APAGAR, "jarvis " + APAGAR))

    assert ctx.tarjeta.visible is False and ctx.c.deteccion_amenaza_activa is True
    assert ctx.c.jarvis.pendiente() is None


def test_activar_la_deteccion_es_directo_sin_tarjeta(ctx):
    ctx.c.establecer_deteccion_amenaza(False)

    ctx.c._procesar_comando_manual("activa la detección de amenazas")

    assert ctx.c.deteccion_amenaza_activa is True and ctx.tarjeta.visible is False


def test_una_segunda_propuesta_reemplaza_a_la_primera_y_lo_dice(ctx):
    ctx.c._atender(voz("jarvis, " + APAGAR))
    ctx.c._atender(voz("jarvis, " + APAGAR))

    assert "Reemplazo la confirmación anterior" in ctx.voz.dichas[-1]
    assert ctx.tarjeta.visible and ctx.tarjeta.segundos == 15


def test_un_fallo_al_revisar_el_vencimiento_no_propaga_Review_Focus_4(ctx, monkeypatch):
    def falla():
        raise RuntimeError("bug")

    monkeypatch.setattr(ctx.c.jarvis, "revisar_vencimiento", falla)
    ctx.c._procesar_comando_manual(APAGAR)

    ctx.c._tick_confirmacion()

    assert any("[CONFIRMACION]" in e for e in ctx.v.eventos)


def test_detener_para_el_temporizador_de_la_confirmacion(ctx):
    ctx.c._procesar_comando_manual(APAGAR)
    assert ctx.c._timer_confirmacion.isActive()

    ctx.c.detener()

    assert ctx.c._timer_confirmacion.isActive() is False


def test_sin_tarjeta_la_confirmacion_funciona_igual(construir_controlador, monkeypatch):
    controlador, vista = construir_controlador(tarjeta=None, ahora=RelojFalso())
    monkeypatch.setattr("app.controllers.monitoreo_controller.comando_model.registrar", lambda *a, **k: None)

    controlador._procesar_comando_manual(APAGAR)
    controlador._procesar_comando_manual("sí")

    assert controlador.deteccion_amenaza_activa is False
    assert controlador._timer_confirmacion.isActive() is False



def test_el_vencimiento_viejo_se_avisa_antes_y_no_pisa_el_origen_de_la_propuesta_nueva(ctx):
    """Una pendiente vencida que aun no se reporto + una propuesta nueva por voz: el aviso viejo va ANTES de la
    propuesta nueva y la nueva conserva su origen (voz) para decirse y auditarse al vencer."""
    ctx.c._atender(voz("jarvis, " + APAGAR))
    ctx.reloj.avanzar(15.5)                      # venció, pero el temporizador aun no lo reporto

    ctx.c._atender(voz("jarvis, " + APAGAR))

    assert "venció" in ctx.voz.dichas[-2] and "¿Lo hago?" in ctx.voz.dichas[-1]
    assert ctx.tarjeta.visible

    ctx.reloj.avanzar(15.5)
    ctx.c._tick_confirmacion()

    assert "venció" in ctx.voz.dichas[-1]        # la nueva tambien se dice: su origen era voz
    assert ctx.auditoria == [("voz", None), ("voz", None)]
