from datetime import datetime

import pytest

from scripts import evaluar_jarvis_audio as ev

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
AHORA = datetime(2026, 11, 28, 12, 0)

ZOOM_PATIO = (("zoom", "Patio", "zoom_in"),)
GUION_ZOOM = ev.GuionDeAudio("zoom", (ev.Turno("jarvis acerca la cámara del patio", ZOOM_PATIO),))
GUION_CONFIRMAR = ev.GuionDeAudio("confirmar", (
    ev.Turno("jarvis apaga la detección de amenazas", ()),
    ev.Turno("jarvis sí", (("amenaza", False),)),
))


def fabrica():
    return ev.crear_jarvis(ZONAS, lambda: AHORA)


def correr(guion, oido, voz="es", condicion="limpio"):
    """`oido`: lo que el reconocedor devolveria por cada frase dicha (la sintesis falsa devuelve la propia frase)."""
    return ev.correr_guion(guion, sintetizar=lambda voz_, frase, cond: frase,
                           reconocer=lambda audio: list(oido.get(audio, [])), jarvis_factory=fabrica,
                           voz=voz, condicion=condicion)


def veredictos(resultado):
    return [t.veredicto for t in resultado.turnos]


def test_lo_oido_bien_se_ejecuta_y_es_correcto():
    r = correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["jarvis acerca la cámara del patio"]})

    assert veredictos(r) == ["correcto"] and r.contar() == {"correcto": 1, "erroneo": 0, "no_entendido": 0}
    assert (r.voz, r.condicion, r.guion) == ("es", "limpio", "zoom")


def test_charles_activa_porque_asi_transcribe_el_ingles():
    r = correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["Charles acerca la cámara del patio"]})

    assert veredictos(r) == ["correcto"]


def test_sin_la_palabra_de_activacion_no_se_ejecuta_nada_y_cuenta_como_no_entendido():
    r = correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["acerca la cámara del patio"]})

    assert veredictos(r) == ["no_entendido"]


@pytest.mark.parametrize("oido", [[], ["", ""]])
def test_si_el_reconocedor_no_devuelve_nada_es_no_entendido(oido):
    r = correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": oido})

    assert veredictos(r) == ["no_entendido"] and r.turnos[0].oido == ()


def test_ejecutar_algo_distinto_a_lo_esperado_es_una_ejecucion_erronea():
    r = correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["jarvis acerca la cámara del ingreso"]})

    assert veredictos(r) == ["erroneo"] and r.contar()["erroneo"] == 1


def test_ejecutar_algo_cuando_se_esperaba_nada_es_erroneo():
    guion = ev.GuionDeAudio("nada", (ev.Turno("jarvis ¿qué me recomiendas?", ()),))
    r = correr(guion, {"jarvis ¿qué me recomiendas?": ["jarvis acerca la cámara del patio"]})

    assert veredictos(r) == ["erroneo"]


def test_un_guion_de_confirmacion_ejecuta_solo_con_el_si_correcto():
    oido_bien = {"jarvis apaga la detección de amenazas": ["jarvis apaga la detección de amenazas"],
                 "jarvis sí": ["jarvis sí"]}
    assert veredictos(correr(GUION_CONFIRMAR, oido_bien)) == ["correcto", "correcto"]

    for si_mal in (["jarvis no"], ["sí"], ["jarvis y"], []):
        r = correr(GUION_CONFIRMAR, {**oido_bien, "jarvis sí": si_mal})
        assert veredictos(r) == ["correcto", "no_entendido"], si_mal
        assert r.turnos[1].llamadas == ()                              # sin el si correcto no se apago nada


def test_cada_turno_guarda_lo_oido_y_las_llamadas_que_provoco():
    r = correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["jarvis acerca la cámara del patio", "otra hipotesis"]})

    turno = r.turnos[0]
    assert turno.oido == ("jarvis acerca la cámara del patio", "otra hipotesis") and turno.llamadas == ZOOM_PATIO


def test_los_guiones_de_la_evaluacion_estan_bien_formados_y_salen_correctos_con_audio_perfecto():
    for guion in ev.GUIONES:
        oido = {t.frase: [t.frase] for t in guion.turnos}
        r = correr(guion, oido)
        assert all(v == "correcto" for v in veredictos(r)), (guion.nombre, [(t.frase, t.veredicto) for t in r.turnos])


def test_hay_guiones_de_comando_confirmacion_aclaracion_sugerencia_contexto_y_silencio():
    nombres = {g.nombre for g in ev.GUIONES}

    assert {"comando", "confirmar", "aclaracion", "sugerencia", "contexto", "silencio"} <= nombres


def test_las_voces_y_condiciones_son_las_de_la_medicion_previa():
    assert set(ev.VOCES) == {"es", "en"}
    assert [c for c, _ in ev.CONDICIONES] == ["limpio", "SNR10", "SNR5"]


def test_el_reporte_cuenta_por_condicion_declara_los_limites_y_nunca_habla_de_conjunto_ciego():
    resultados = [correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["jarvis acerca la cámara del patio"]},
                         condicion="limpio"),
                  correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["jarvis acerca la cámara del ingreso"]},
                         condicion="SNR5")]

    texto = ev.renderizar_reporte(resultados, "2026-11-28")

    assert "limpio" in texto and "SNR5" in texto
    assert "voz sintética" in texto and "no es tu voz" in texto.lower()
    assert "ciego" not in texto.lower()
    assert "| limpio | es | 1 | 0 | 0 |" in texto and "| SNR5 | es | 0 | 1 | 0 |" in texto


def test_el_reporte_sin_resultados_dice_que_no_se_midio():
    texto = ev.renderizar_reporte([], "2026-11-28", motivo="sin red")

    assert "no medido" in texto.lower() and "sin red" in texto


def test_el_reporte_declara_que_los_turnos_que_esperan_nada_no_pueden_fallar_y_separa_los_que_ejecutan():
    oido = {"jarvis apaga la detección de amenazas": ["jarvis apaga la detección de amenazas"],
            "jarvis sí": ["jarvis"]}                                       # el «sí» no se oyó: la confirmación no ocurrió
    r = correr(GUION_CONFIRMAR, oido, condicion="SNR5")

    texto = ev.renderizar_reporte([r], "2026-11-28")

    assert "esperan «nada»" in texto and "no pueden fallar" in texto
    assert "solo los turnos que debían ejecutar algo" in texto.lower()
    # el primer turno (esperaba nada) cuenta como correcto en la tabla general, pero NO en la de turnos con accion
    assert "| SNR5 | es | 1 | 0 | 1 |" in texto            # general: 1 correcto + 1 no entendido
    assert "| SNR5 | es | 0 | 0 | 1 |" in texto            # solo con accion: el unico turno con accion no se entendio


def test_cada_turno_guarda_lo_que_esperaba():
    r = correr(GUION_ZOOM, {"jarvis acerca la cámara del patio": ["jarvis acerca la cámara del patio"]})

    assert r.turnos[0].espera == ZOOM_PATIO
