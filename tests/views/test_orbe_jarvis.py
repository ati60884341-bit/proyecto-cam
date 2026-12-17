import pytest

from app.views.UI.orbe_jarvis import ESTADOS, OrbeJarvis, estado_orbe


def _avanzar(orbe, segundos=10, paso=0.05):
    for _ in range(int(segundos / paso)):
        orbe.avanzar(paso)


def _pintado(orbe):
    orbe.resize(160, 160)
    imagen = orbe.grab().toImage()
    fondo = imagen.pixelColor(2, 2).rgb()
    return sum(1 for x in range(0, 160, 2) for y in range(0, 160, 2) if imagen.pixelColor(x, y).rgb() != fondo)


# ---------------- que estado se muestra ----------------
def _est(**kw):
    base = dict(microfono_activo=False, grabando=False, reconociendo=False, escuchando=False, pensando=False,
                hablando=False)
    base.update(kw)
    return estado_orbe(**base)


def test_sin_microfono_ni_nada_en_marcha_el_orbe_esta_apagado():
    assert _est() == "apagado"


def test_con_el_microfono_activo_en_silencio_esta_en_reposo():
    assert _est(microfono_activo=True) == "reposo"


def test_escuchando_por_manos_libres_o_por_el_boton_apretado():
    assert _est(microfono_activo=True, escuchando=True) == "escuchando"
    assert _est(grabando=True) == "escuchando"


def test_pensando_mientras_se_reconoce_o_el_asistente_responde():
    assert _est(microfono_activo=True, reconociendo=True) == "pensando"
    assert _est(microfono_activo=True, pensando=True) == "pensando"


def test_hablando_gana_a_todo_lo_demas_incluso_sin_microfono():
    assert _est(hablando=True, pensando=True, escuchando=True) == "hablando"
    assert _est(hablando=True) == "hablando"


# ---------------- el widget ----------------
def test_nace_en_reposo_como_globo_sin_malla_ni_colapso():
    orbe = OrbeJarvis()

    assert orbe.estado == "reposo"
    assert (orbe.colapso, orbe.malla, orbe.chorro) == (0.0, 0.0, 0.0)


def test_un_estado_desconocido_se_rechaza():
    with pytest.raises(ValueError):
        OrbeJarvis().set_estado("dormido")


def test_escuchando_cubre_el_globo_con_la_malla():
    orbe = OrbeJarvis()
    orbe.set_estado("escuchando")

    _avanzar(orbe)

    assert orbe.malla > 0.95 and orbe.colapso < 0.05


def test_pensando_colapsa_el_globo_en_agujero_negro_sin_malla_ni_chorros():
    orbe = OrbeJarvis()
    orbe.set_estado("pensando")

    _avanzar(orbe)

    assert orbe.colapso > 0.95 and orbe.malla < 0.05 and orbe.chorro < 0.05


def test_hablando_mantiene_el_agujero_y_lanza_chorros():
    orbe = OrbeJarvis()
    orbe.set_estado("hablando")

    _avanzar(orbe)

    assert orbe.colapso > 0.95 and orbe.chorro > 0.95


def test_volver_a_reposo_reabre_el_agujero_en_globo():
    orbe = OrbeJarvis()
    orbe.set_estado("pensando")
    _avanzar(orbe)

    orbe.set_estado("reposo")
    _avanzar(orbe)

    assert orbe.colapso < 0.05 and orbe.chorro < 0.05


def test_la_transformacion_es_gradual_no_un_salto():
    orbe = OrbeJarvis()
    orbe.set_estado("pensando")

    orbe.avanzar(0.1)

    assert 0.0 < orbe.colapso < 0.5


def test_apagado_se_pone_gris_y_deja_de_necesitar_animacion():
    orbe = OrbeJarvis()
    orbe.set_estado("apagado")

    _avanzar(orbe, segundos=15)

    assert orbe.gris > 0.95
    assert orbe.necesita_animar() is False


def test_en_reposo_y_en_los_demas_estados_si_sigue_animando():
    orbe = OrbeJarvis()
    for estado in ESTADOS:
        if estado == "apagado":
            continue
        orbe.set_estado(estado)
        _avanzar(orbe, segundos=15)
        assert orbe.necesita_animar() is True, estado


def test_el_nivel_de_voz_se_acota_entre_0_y_1():
    orbe = OrbeJarvis()

    orbe.set_nivel(5)
    assert orbe.nivel == 1.0
    orbe.set_nivel(-2)
    assert orbe.nivel == 0.0


def test_el_temporizador_solo_corre_mientras_el_orbe_se_ve_y_hace_falta():
    orbe = OrbeJarvis()
    orbe.set_estado("escuchando")
    assert orbe.animando() is False        # oculto: no gasta CPU

    orbe.show()
    assert orbe.animando() is True and orbe.intervalo_ms() == 33

    orbe.set_estado("reposo")
    assert orbe.intervalo_ms() == 66       # en reposo va a la mitad de cuadros

    orbe.hide()
    assert orbe.animando() is False


@pytest.mark.parametrize("estado", ESTADOS)
def test_pinta_algo_en_cada_estado(estado):
    orbe = OrbeJarvis()
    orbe.set_estado(estado)
    _avanzar(orbe, segundos=8)

    assert _pintado(orbe) > 40


def test_el_volumen_real_manda_mientras_es_reciente_y_luego_vuelve_la_simulacion():
    orbe = OrbeJarvis()
    orbe.set_estado("hablando")
    orbe.set_nivel(0.0)                      # silencio real: la onda queda quieta
    _avanzar(orbe, 0.5)
    assert orbe._lev < 0.05

    _avanzar(orbe, 2.0)                      # nadie manda volumen: pasa a la simulacion (Jarvis habla sin nivel real)
    assert orbe._lev > 0.05
