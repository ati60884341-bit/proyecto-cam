import json

import pytest

from app.jarvis.nucleo import MENSAJE_ERROR, MENSAJE_PROHIBIDA, Entrada
from app.services.asistente_sensibilidad import MENSAJE_SENSIBLE_VOZ
from app.services.asistente_service import RespuestaAsistente
from conftest import AsistenteFalso, CamaraFalsa

PREGUNTA = "¿cuántas evidencias hay en el patio?"


def voz(texto, *alternativas):
    return Entrada(texto, "voz", (texto, *alternativas))


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    controlador, vista = construir_controlador()
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.zonas_por_nombre.update({"Ingreso": {"IdZona": 1}, "Patio": {"IdZona": 3}})
    registros, auditoria, capturas = [], [], []
    monkeypatch.setattr(
        "app.controllers.monitoreo_controller.comando_model.registrar",
        lambda id_usuario, comando, resultado, origen=None, confirmada_por=None: (
            registros.append((id_usuario, comando, resultado)), auditoria.append((origen, confirmada_por))),
    )
    controlador.capturar_evidencia = lambda zona: capturas.append(zona) or True
    return type("Ctx", (), dict(c=controlador, v=vista, voz=controlador.voz, registros=registros,
                                auditoria=auditoria, capturas=capturas))


def test_una_orden_escrita_se_ejecuta_se_registra_y_no_se_dice_en_voz_alta(ctx):
    ctx.c._procesar_comando_manual("acerca el patio")

    assert ctx.c.factor_zoom["Patio"] == 1.5
    assert any(e.startswith("[COMANDO]") and "Zoom en Patio ajustado a x1.5" in e for e in ctx.v.eventos)
    assert ctx.registros == [(1, "acerca el patio", "Zoom en Patio ajustado a x1.5")]
    assert ctx.auditoria == [("texto", "directa")]
    assert ctx.voz.dichas == []


def test_una_orden_hablada_se_ejecuta_se_dice_y_se_audita_como_voz(ctx):
    ctx.c._atender(voz("jarvis, acerca el patio"))

    assert ctx.c.factor_zoom["Patio"] == 1.5
    assert any(e.startswith("[VOZ]") for e in ctx.v.eventos)
    assert ctx.voz.dichas == ["Zoom en Patio ajustado a x1.5"]
    assert ctx.auditoria == [("voz", "directa")]


def test_la_voz_sin_la_palabra_de_activacion_no_hace_nada(ctx):
    ctx.c._atender(voz("acerca el patio"))

    assert ctx.c.factor_zoom.get("Patio", 1.0) == 1.0
    assert ctx.v.eventos == [] and ctx.voz.dichas == [] and ctx.registros == []


@pytest.mark.parametrize("frase", ["elimina las evidencias del patio", "activa el pánico", "apaga la detección de gestos"])
def test_las_prohibidas_dicen_que_se_hacen_a_mano_y_no_ejecutan_nada(ctx, frase):
    ctx.c._procesar_comando_manual(frase)

    assert any(MENSAJE_PROHIBIDA in e for e in ctx.v.eventos)
    assert ctx.registros == [(1, frase, MENSAJE_PROHIBIDA)]
    assert ctx.capturas == [] and AsistenteFalso.instancias == []
    assert ctx.c.factor_zoom.get("Patio", 1.0) == 1.0 and ctx.c.deteccion_amenaza_activa


def test_la_vista_general_pide_volver_al_dashboard(construir_controlador, monkeypatch):
    saltos = []
    controlador, vista = construir_controlador(ir_a_dashboard=lambda: saltos.append(1))
    monkeypatch.setattr("app.controllers.monitoreo_controller.comando_model.registrar", lambda *a, **k: None)

    controlador._procesar_comando_manual("vista general")

    assert saltos == [1]


def test_un_ejecutor_que_lanza_no_propaga_y_deja_el_mensaje_de_error_Review_Focus_4(ctx):
    def falla(zona):
        raise RuntimeError("camara rota")

    ctx.c.capturar_evidencia = falla

    ctx.c._procesar_comando_manual("toma una foto del patio")

    assert any(MENSAJE_ERROR in e for e in ctx.v.eventos)
    assert ctx.registros == [(1, "toma una foto del patio", MENSAJE_ERROR)]


def test_una_bd_de_auditoria_caida_no_aborta_el_slot_Review_Focus_4(ctx, monkeypatch):
    def cae(*a, **k):
        raise RuntimeError("sin SQL Server")

    monkeypatch.setattr("app.controllers.monitoreo_controller.comando_model.registrar", cae)

    ctx.c._procesar_comando_manual("acerca el patio")

    assert ctx.c.factor_zoom["Patio"] == 1.5
    assert any("[AUDITORIA]" in e for e in ctx.v.eventos)


def test_una_pregunta_va_al_asistente_con_responder_detallado_y_se_audita_como_directa(ctx, monkeypatch):
    recibido = {}
    monkeypatch.setattr("app.controllers.monitoreo_controller.responder_detallado",
                        lambda texto: recibido.update(texto=texto) or RespuestaAsistente("Hay 2", False))

    ctx.c._procesar_comando_manual(PREGUNTA)
    hilo = AsistenteFalso.instancias[0]
    resultado = hilo.tarea()
    hilo.respuesta_lista.emit(resultado.texto, resultado.sensible)

    assert recibido["texto"] == PREGUNTA
    assert ctx.registros == [(1, PREGUNTA, "Hay 2")] and ctx.auditoria == [("texto", "directa")]
    assert ctx.voz.dichas == ["Hay 2"]


def test_una_pregunta_hablada_se_audita_como_voz(ctx):
    ctx.c._atender(voz(f"jarvis {PREGUNTA}"))

    AsistenteFalso.instancias[0].respuesta_lista.emit("Hay 2", False)

    assert ctx.auditoria == [("voz", "directa")]


def test_una_respuesta_sensible_solo_dice_el_mensaje_neutro_Review_Focus_3(ctx):
    ctx.c._atender(voz(f"jarvis {PREGUNTA}"))

    AsistenteFalso.instancias[0].respuesta_lista.emit("Hubo 1 pánico en Ingreso", True)

    assert ctx.voz.dichas == [MENSAJE_SENSIBLE_VOZ]
    assert ctx.registros == [(1, f"jarvis {PREGUNTA}", "Hubo 1 pánico en Ingreso")]


def test_el_boton_de_resumen_se_audita_como_boton_y_el_automatico_sin_origen(ctx, monkeypatch):
    monkeypatch.setattr("app.controllers.monitoreo_controller.turno_model.turno_abierto", lambda id_usuario: None)

    ctx.v.resumen_solicitado.emit()
    AsistenteFalso.instancias[0].respuesta_lista.emit("Sin novedades", False)
    AsistenteFalso.instancias[0].finished.emit()
    ctx.c.generar_resumen(__import__("datetime").datetime(2026, 11, 27, 8, 0))
    AsistenteFalso.instancias[1].respuesta_lista.emit("Sin novedades", False)

    assert ctx.auditoria == [("boton", "directa"), (None, "directa")]


def test_los_alias_guardados_se_cargan_al_arrancar(construir_controlador, monkeypatch, tmp_path):
    ruta = tmp_path / "alias.json"
    ruta.write_text(json.dumps({"alias": ["ya hardy"]}), encoding="utf-8")
    controlador, vista = construir_controlador(ruta_alias=str(ruta))
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.zonas_por_nombre["Patio"] = {"IdZona": 3}
    monkeypatch.setattr("app.controllers.monitoreo_controller.comando_model.registrar", lambda *a, **k: None)

    controlador._atender(voz("ya hardy acerca el patio"))

    assert controlador.factor_zoom["Patio"] == 1.5


def test_un_archivo_de_alias_ilegible_no_impide_arrancar(construir_controlador, tmp_path):
    ruta = tmp_path / "alias.json"
    ruta.write_text("{esto no es json", encoding="utf-8")

    controlador, vista = construir_controlador(ruta_alias=str(ruta))

    assert controlador.jarvis is not None


def test_el_calentamiento_del_llm_se_pide_una_vez_al_construir(construir_controlador):
    construir_controlador()

    assert construir_controlador.calentamientos == [1]


def test_detener_detiene_el_gestor_de_voz(ctx):
    ctx.c.hilos_camara.clear()   # la CamaraFalsa no es un hilo que detener
    ctx.c.detener()

    assert ctx.voz.detenido is True


def test_un_resultado_sensible_solo_se_dice_neutro_y_la_pantalla_lleva_el_texto_completo(ctx, monkeypatch):
    from app.jarvis.acciones import REGISTRO, Accion, Riesgo
    from app.jarvis.interprete import Intencion

    monkeypatch.setitem(REGISTRO, "prueba_sensible", Accion(
        nombre="prueba_sensible", riesgo=Riesgo.LEER, ranuras_obligatorias=(),
        ejecutar=lambda e, r: ("La evidencia 5 de pánico está íntegra", True), describir=lambda r: "x"))
    monkeypatch.setattr("app.jarvis.nucleo.interpretar",
                        lambda texto, zonas, ahora=None: Intencion("comando", accion="prueba_sensible"))

    ctx.c._atender(voz("jarvis, verifica algo"))

    assert ctx.voz.dichas == [MENSAJE_SENSIBLE_VOZ]
    assert any("de pánico está íntegra" in e for e in ctx.v.eventos)
    assert ctx.registros[-1][2] == "La evidencia 5 de pánico está íntegra"


# ---------------- menores 1B/1C: el controlador falla cerrado y no deja excepciones en slots ----------------

def test_una_respuesta_sin_declarar_su_sensibilidad_se_dice_neutra(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    ctx.c._on_respuesta_asistente(PREGUNTA, "ASISTENTE", "Hubo 1 pánico")          # sin el 4.º argumento

    assert ctx.voz.dichas == [MENSAJE_SENSIBLE_VOZ]


def test_el_resumen_sensible_se_dice_con_su_mensaje_propio(ctx):
    ctx.c._on_respuesta_asistente("[resumen de turno]", "RESUMEN", "Hubo 1 pánico", True)
    ctx.c._on_respuesta_asistente(PREGUNTA, "ASISTENTE", "Hubo 1 pánico", True)

    assert ctx.voz.dichas == ["El resumen está en pantalla.", MENSAJE_SENSIBLE_VOZ]


def test_un_resumen_no_sensible_se_dice_completo(ctx):
    ctx.c._on_respuesta_asistente("[resumen de turno]", "RESUMEN", "Sin novedades", False)

    assert ctx.voz.dichas == ["Sin novedades"]


def test_capturar_evidencia_con_una_camara_que_lanza_no_propaga_y_devuelve_False(ctx):
    class CamaraRota(CamaraFalsa):
        def capturar_snapshot(self):
            raise RuntimeError("camara rota")

    ctx.c.hilos_camara["Patio"] = CamaraRota()
    del ctx.c.capturar_evidencia          # se quita el registrador del fixture: se prueba el metodo real

    assert ctx.c.capturar_evidencia("Patio") is False
    assert any("camara rota" in e for e in ctx.v.eventos)


def test_un_Jarvis_que_lanza_no_propaga_desde_ningun_slot(ctx, monkeypatch):
    def lanza(*a, **k):
        raise RuntimeError("bug")

    monkeypatch.setattr(ctx.c.jarvis, "procesar", lanza)
    monkeypatch.setattr(ctx.c.jarvis, "aceptar_por_boton", lanza)
    monkeypatch.setattr(ctx.c.jarvis, "cancelar_por_boton", lanza)

    ctx.c._procesar_comando_manual("acerca el patio")
    ctx.c._on_hipotesis_voz(["jarvis acerca el patio"])
    ctx.c._aceptar_por_boton()
    ctx.c._cancelar_por_boton()

    assert sum("[ERROR]" in e for e in ctx.v.eventos) == 4


def test_un_aplicar_que_lanza_tampoco_propaga(ctx, monkeypatch):
    monkeypatch.setattr(ctx.c, "_mostrar_resultado", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("vista rota")))

    ctx.c._procesar_comando_manual("acerca el patio")

    assert any("[ERROR]" in e and "vista rota" in e for e in ctx.v.eventos)


def test_el_escuche_y_la_auditoria_usan_la_hipotesis_que_se_ejecuto(ctx):
    ctx.c._on_hipotesis_voz(["ya Hardy acerca el patio", "jarvis acerca el patio"])

    assert ctx.c.factor_zoom["Patio"] == 1.5
    assert ctx.registros[-1][1] == "jarvis acerca el patio"
    assert any('"jarvis acerca el patio"' in e for e in ctx.v.eventos)
    assert ctx.v.lbl_escucho.texto == "Escuché: «ya Hardy acerca el patio» (usé: «jarvis acerca el patio»)"


def test_el_escuche_no_agrega_nada_si_la_hipotesis_usada_es_la_primera(ctx):
    ctx.c._on_hipotesis_voz(["jarvis acerca el patio"])

    assert ctx.v.lbl_escucho.texto == "Escuché: «jarvis acerca el patio»"
