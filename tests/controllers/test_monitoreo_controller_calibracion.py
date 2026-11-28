import json

import pytest

from conftest import AsistenteVozFalso, CamaraFalsa

MEDIDO = [["ya Hardy", "jarvis"], ["Ya hardy", "Harvey"], ["jarvis"], ["ya  hardy!"], ["hola"]]


def _armar(construir_controlador, monkeypatch, **extra):
    controlador, vista = construir_controlador(**extra)
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.zonas_por_nombre.update({"Ingreso": {"IdZona": 1}, "Patio": {"IdZona": 3}})
    registros = []
    monkeypatch.setattr(
        "app.controllers.monitoreo_controller.comando_model.registrar",
        lambda id_usuario, comando, resultado, origen=None, confirmada_por=None: registros.append(
            (comando, resultado)),
    )
    return controlador, vista, registros


@pytest.fixture
def ctx(construir_controlador, monkeypatch, tmp_path):
    ruta = tmp_path / "alias.json"
    controlador, vista, registros = _armar(construir_controlador, monkeypatch, ruta_alias=str(ruta))
    vista.asistente_voz_alternado.emit(True, None)
    return type("Ctx", (), dict(c=controlador, v=vista, ruta=ruta, registros=registros,
                                hilo=AsistenteVozFalso.instancias[0]))


def _decir_jarvis(ctx, intentos):
    for hipotesis in intentos:
        ctx.hilo.hipotesis_reconocidas.emit(list(hipotesis))


def _alias_guardados(ruta):
    return json.loads(ruta.read_text(encoding="utf-8"))["alias"]


def test_sin_microfono_no_arranca_y_avisa(construir_controlador, monkeypatch, tmp_path):
    controlador, vista, _ = _armar(construir_controlador, monkeypatch, ruta_alias=str(tmp_path / "a.json"))

    vista.calibracion_solicitada.emit()

    assert controlador._sesion_calibracion is None
    assert "Activa primero el micrófono" in vista.lbl_calibracion.texto
    assert any("[CALIBRACION]" in e for e in vista.eventos)


def test_calibrar_guarda_el_alias_y_desde_entonces_ejecuta_con_el_alias(ctx):
    ctx.hilo.hipotesis_reconocidas.emit(["ya hardy acerca el patio"])
    assert ctx.c.factor_zoom.get("Patio", 1.0) == 1.0                     # antes de calibrar no es la palabra

    ctx.v.calibracion_solicitada.emit()
    assert ctx.c._sesion_calibracion is not None and "5" in ctx.v.lbl_calibracion.texto
    _decir_jarvis(ctx, MEDIDO)

    assert _alias_guardados(ctx.ruta) == ["ya hardy"]
    assert ctx.c._sesion_calibracion is None and ctx.c._timer_calibracion.isActive() is False
    assert "ya hardy" in ctx.v.lbl_calibracion.texto

    ctx.hilo.hipotesis_reconocidas.emit(["ya hardy acerca el patio"])
    assert ctx.c.factor_zoom["Patio"] == 1.5


def test_un_no_entendido_cuenta_como_intento_vacio(ctx):
    ctx.v.calibracion_solicitada.emit()
    _decir_jarvis(ctx, MEDIDO[:4])

    ctx.hilo.no_entendido.emit()

    assert ctx.c._sesion_calibracion is None
    assert _alias_guardados(ctx.ruta) == ["ya hardy"]


def test_durante_la_calibracion_ninguna_frase_se_ejecuta_Review_Focus_5(ctx):
    ctx.v.calibracion_solicitada.emit()

    _decir_jarvis(ctx, [["jarvis acerca el patio"], ["jarvis, elimina las evidencias"], ["jarvis acerca el patio"]])

    assert ctx.c.factor_zoom.get("Patio", 1.0) == 1.0
    assert ctx.registros == [] and ctx.c.jarvis.pendiente() is None
    assert ctx.c._sesion_calibracion is not None


def test_una_segunda_pulsacion_cancela_sin_escribir(ctx):
    ctx.v.calibracion_solicitada.emit()
    _decir_jarvis(ctx, MEDIDO[:2])

    ctx.v.calibracion_solicitada.emit()

    assert ctx.c._sesion_calibracion is None and ctx.c._timer_calibracion.isActive() is False
    assert not ctx.ruta.exists() and "cancelada" in ctx.v.lbl_calibracion.texto.lower()


def test_el_vencimiento_de_60_s_cancela_y_deja_intacto_el_archivo_previo(ctx):
    ctx.ruta.write_text(json.dumps({"alias": ["viejo alias"]}), encoding="utf-8")
    ctx.v.calibracion_solicitada.emit()
    assert ctx.c._timer_calibracion.isActive()

    ctx.c._timer_calibracion.timeout.emit()

    assert ctx.c._sesion_calibracion is None
    assert _alias_guardados(ctx.ruta) == ["viejo alias"]


def test_sin_alias_nuevos_se_conserva_el_archivo_anterior(ctx):
    ctx.ruta.write_text(json.dumps({"alias": ["viejo alias"]}), encoding="utf-8")
    ctx.v.calibracion_solicitada.emit()

    _decir_jarvis(ctx, [["jarvis"]] * 5)

    assert _alias_guardados(ctx.ruta) == ["viejo alias"]
    assert "No hacen falta" in ctx.v.lbl_calibracion.texto


def test_un_archivo_no_escribible_avisa_sin_excepcion_y_no_cambia_los_alias_vivos_Review_Focus_5(
        construir_controlador, monkeypatch, tmp_path):
    ruta = tmp_path / "no_existe" / "alias.json"
    controlador, vista, _ = _armar(construir_controlador, monkeypatch, ruta_alias=str(ruta))
    vista.asistente_voz_alternado.emit(True, None)
    hilo = AsistenteVozFalso.instancias[0]
    vista.calibracion_solicitada.emit()

    for hipotesis in MEDIDO:
        hilo.hipotesis_reconocidas.emit(list(hipotesis))

    assert "No pude guardar la calibración" in vista.lbl_calibracion.texto
    assert controlador._sesion_calibracion is None
    hilo.hipotesis_reconocidas.emit(["ya hardy acerca el patio"])
    assert controlador.factor_zoom.get("Patio", 1.0) == 1.0


def test_apagar_el_microfono_cancela_la_calibracion(ctx):
    ctx.v.calibracion_solicitada.emit()

    ctx.v.asistente_voz_alternado.emit(False, None)

    assert ctx.c._sesion_calibracion is None and ctx.c._timer_calibracion.isActive() is False


def test_detener_durante_la_calibracion_limpia_todo(ctx):
    ctx.c.hilos_camara.clear()
    ctx.v.calibracion_solicitada.emit()

    ctx.c.detener()

    assert ctx.c._sesion_calibracion is None and ctx.c._timer_calibracion.isActive() is False
