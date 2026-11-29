"""Fase 3: integracion con la ventana REAL. 'atiende esa' usa lo que la pantalla Incidencias acaba de mostrar y el
silencio mueve la casilla de la vista real."""
from test_app_cableado_fase2 import _bitacora, _escribir, app  # noqa: F401  (el fixture `app` es el de la Fase 2)


def test_atender_esa_tras_abrir_incidencias_pregunta_cual_sin_nombrar_el_panico_y_atiende_solo_la_elegida(app):
    _escribir(app, "abre las incidencias del patio sin atender")        # la pantalla muestra 3 (una es de Panico)

    _escribir(app, "atiende esa")

    texto = _bitacora(app)
    assert "¿Cuál? 1) Sabotaje en Patio a las 10:02; 2) Sabotaje en Patio a las 10:01" in texto
    assert app.estado["atendidas"] == []

    _escribir(app, "la primera")

    assert app.w.tarjeta_confirmacion.isHidden() is False
    assert "incidencia 2" in app.w.tarjeta_confirmacion.lbl_texto.text()

    _escribir(app, "sí")

    assert app.estado["atendidas"] == [2]


def test_atender_esa_con_solo_un_panico_en_pantalla_dice_que_no_hay_nada_atendible(app):
    _escribir(app, "abre las incidencias de pánico")
    app.estado["listados"].clear()

    _escribir(app, "atiende esa")

    assert "No hay incidencias sin atender que pueda atender por voz" in _bitacora(app)
    assert app.estado["atendidas"] == []


def test_el_silencio_por_texto_marca_la_casilla_de_la_vista_real_sin_rebotar(app):
    _escribir(app, "silencio")

    assert app.w.dashboard_view.chk_silencio.isChecked() is True and app.c.voz.silenciado is True

    _escribir(app, "habla otra vez")

    assert app.w.dashboard_view.chk_silencio.isChecked() is False and app.c.voz.silenciado is False


def test_la_casilla_real_sigue_silenciando(app):
    app.w.dashboard_view.chk_silencio.setChecked(True)

    assert app.c.voz.silenciado is True
