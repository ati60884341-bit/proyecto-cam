import pytest

from app.jarvis.nucleo import Entrada
from app.services.asistente_sensibilidad import MENSAJE_SENSIBLE_VOZ
from conftest import AsistenteFalso, AsistenteVozFalso, CamaraFalsa

APAGAR = "apaga la detección de amenazas"


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    controlador, vista = construir_controlador()
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.zonas_por_nombre.update({"Ingreso": {"IdZona": 1}, "Patio": {"IdZona": 3}})
    registros = []
    monkeypatch.setattr(
        "app.controllers.monitoreo_controller.comando_model.registrar",
        lambda id_usuario, comando, resultado, origen=None, confirmada_por=None: registros.append(
            (id_usuario, comando, resultado, origen, confirmada_por)),
    )
    vista.asistente_voz_alternado.emit(True, 2)
    return type("Ctx", (), dict(c=controlador, v=vista, voz=controlador.voz, hilo=AsistenteVozFalso.instancias[0],
                                registros=registros))


def test_activar_el_microfono_crea_el_hilo_con_el_gestor_de_voz_cableado_Review_Focus_3(ctx):
    assert ctx.hilo.device_index == 2 and ctx.hilo.corriendo
    assert ctx.hilo.esta_hablando() is False
    ctx.voz.hablando = True
    assert ctx.hilo.esta_hablando() is True            # el hilo consulta el estado EN VIVO del gestor
    assert ctx.hilo.hablo_desde == ctx.voz.hablo_desde
    assert "Conectando" in ctx.v.lbl_estado_voz.texto


def test_la_hipotesis_con_charles_ejecuta_y_muestra_lo_escuchado(ctx):
    """Pronunciado en ingles, 'jarvis' se transcribe 'Charles' (medido, 0/8 como 'jarvis')."""
    ctx.hilo.hipotesis_reconocidas.emit(["Charles acerca el patio"])

    assert ctx.c.factor_zoom["Patio"] == 1.5
    assert ctx.v.lbl_escucho.texto == "Escuché: «Charles acerca el patio»"
    assert ctx.voz.dichas == ["Zoom en Patio ajustado a x1.5"]
    assert ctx.registros[-1][3:] == ("voz", "directa")


def test_sin_la_palabra_no_se_ejecuta_pero_si_se_muestra_lo_escuchado(ctx):
    ctx.hilo.hipotesis_reconocidas.emit(["acerca el patio"])

    assert ctx.c.factor_zoom.get("Patio", 1.0) == 1.0
    assert ctx.v.lbl_escucho.texto == "Escuché: «acerca el patio»"
    assert ctx.voz.dichas == [] and ctx.registros == []


def test_jarvis_y_jarvis_si_confirma_por_la_via_completa_del_hilo(ctx):
    ctx.hilo.hipotesis_reconocidas.emit(["jarvis " + APAGAR])
    assert ctx.c.deteccion_amenaza_activa is True

    ctx.hilo.hipotesis_reconocidas.emit(["jarvis y", "jarvis sí"])

    assert ctx.c.deteccion_amenaza_activa is False
    assert ctx.registros[-1][3:] == ("voz", "voz")


def test_estados_del_micro_y_apagado(ctx):
    ctx.hilo.escuchando.emit(True)
    assert ctx.v.lbl_estado_voz.texto == "Asistente escuchando..."
    ctx.hilo.escuchando.emit(False)
    assert ctx.v.lbl_estado_voz.texto == "Asistente activo"
    ctx.hilo.no_entendido.emit()
    assert "no se entendio" in ctx.v.lbl_estado_voz.texto
    ctx.hilo.error_reconocimiento.emit("sin internet")
    assert ctx.v.lbl_estado_voz.texto == "Asistente: sin internet"

    ctx.v.asistente_voz_alternado.emit(False, None)

    assert ctx.hilo.detenido and ctx.c.hilo_voz is None
    assert ctx.v.lbl_estado_voz.texto == "Asistente apagado"


def test_activar_dos_veces_no_crea_un_segundo_hilo(ctx):
    ctx.v.asistente_voz_alternado.emit(True, 2)

    assert len(AsistenteVozFalso.instancias) == 1


def test_la_casilla_de_silencio_calla_la_voz_pero_no_la_pantalla(ctx):
    ctx.v.voz_silenciada.emit(True)
    assert ctx.voz.silenciado is True

    ctx.hilo.hipotesis_reconocidas.emit(["jarvis acerca el patio"])

    assert ctx.voz.dichas == []
    assert any("Zoom en Patio" in e for e in ctx.v.eventos)

    ctx.v.voz_silenciada.emit(False)
    assert ctx.voz.silenciado is False


def test_una_pregunta_sensible_por_voz_solo_dice_el_mensaje_neutro_Review_Focus_3(ctx):
    ctx.hilo.hipotesis_reconocidas.emit(["jarvis ¿hubo pánico hoy?"])

    AsistenteFalso.instancias[0].respuesta_lista.emit("Hubo 1 pánico en Ingreso", True)

    assert ctx.voz.dichas == [MENSAJE_SENSIBLE_VOZ]
    assert ctx.registros[-1][2] == "Hubo 1 pánico en Ingreso"


def test_detener_detiene_el_hilo_de_voz(ctx):
    ctx.c.hilos_camara.clear()

    ctx.c.detener()

    assert ctx.hilo.detenido is True


def test_si_se_descarta_el_audio_por_la_voz_propia_la_interfaz_lo_dice(ctx):
    ctx.hilo.descartado_por_voz_propia.emit()

    assert "descarté" in ctx.v.lbl_estado_voz.texto and "Jarvis estaba hablando" in ctx.v.lbl_estado_voz.texto


def test_tras_apagar_el_microfono_una_frase_en_vuelo_ya_no_se_ejecuta(ctx):
    ctx.v.asistente_voz_alternado.emit(False, None)

    ctx.hilo.hipotesis_reconocidas.emit(["jarvis acerca el patio"])

    assert ctx.c.factor_zoom.get("Patio", 1.0) == 1.0 and ctx.voz.dichas == []


def test_tras_detener_una_frase_en_vuelo_ya_no_se_ejecuta(ctx):
    class CamaraQueSeDetiene(CamaraFalsa):
        def detener(self):
            pass

        def wait(self, msecs=0):
            return True

    ctx.c.hilos_camara["Patio"] = CamaraQueSeDetiene()      # la camara SIGUE ahi: sin desconectar, el zoom se aplicaria
    ctx.c.detener()

    ctx.hilo.hipotesis_reconocidas.emit(["jarvis acerca el patio"])

    assert ctx.c.factor_zoom.get("Patio", 1.0) == 1.0 and ctx.registros == []
