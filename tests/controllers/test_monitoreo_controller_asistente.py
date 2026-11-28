from datetime import datetime, timedelta

import pytest

from app.services.asistente_service import RespuestaAsistente
from app.services.asistente_sensibilidad import MENSAJE_SENSIBLE_VOZ
from app.jarvis.nucleo import Entrada
from conftest import AsistenteFalso, CamaraFalsa

PREGUNTA = "¿cuántas evidencias hay en el patio?"


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    """Controlador con camara real-falsa en Patio (para que, si una pregunta
    cayera en el regex de comandos, capturar_evidencia SI se ejecutaria) y
    los efectos secundarios reemplazados por registradores."""
    controlador, vista = construir_controlador()
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.zonas_por_nombre.update({"Ingreso": {"IdZona": 1}, "Patio": {"IdZona": 3}})   # lo que da la BD
    registros, hablado, capturas = [], [], []
    monkeypatch.setattr(
        "app.controllers.monitoreo_controller.comando_model.registrar",
        lambda id_usuario, comando, resultado, origen=None, confirmada_por=None: registros.append(
            (id_usuario, comando, resultado)),
    )
    controlador._decir = hablado.append
    controlador.capturar_evidencia = lambda zona: capturas.append(zona) or True
    return type("Ctx", (), dict(c=controlador, v=vista, registros=registros, hablado=hablado, capturas=capturas))


def test_pregunta_por_texto_va_al_asistente_y_no_al_regex(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    assert len(AsistenteFalso.instancias) == 1
    assert ctx.capturas == []
    assert ctx.registros == []


def test_pregunta_por_voz_con_accion_capturar_no_captura(ctx):
    ctx.c._atender(Entrada(f"jarvis {PREGUNTA}", "voz", (f"jarvis {PREGUNTA}",)))

    assert len(AsistenteFalso.instancias) == 1
    assert ctx.capturas == []


def test_comando_imperativo_sigue_por_el_camino_de_siempre(ctx):
    ctx.c._procesar_comando_manual("capturar evidencia en patio")

    assert AsistenteFalso.instancias == []
    assert ctx.capturas == ["Patio"]
    assert len(ctx.registros) == 1


def test_comando_desconocido_no_pregunta_va_al_asistente(ctx):
    ctx.c._procesar_comando_manual("blablabla")

    assert len(AsistenteFalso.instancias) == 1
    assert ctx.registros == []


def test_respuesta_se_registra_se_muestra_y_se_habla(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    AsistenteFalso.instancias[0].respuesta_lista.emit("Hubo 1 sabotaje", False)

    assert ctx.registros == [(1, PREGUNTA, "Hubo 1 sabotaje")]
    assert any("[ASISTENTE]" in e and "Hubo 1 sabotaje" in e for e in ctx.v.eventos)
    assert ctx.hablado == ["Hubo 1 sabotaje"]


def test_respuesta_larga_se_trunca_a_200_al_registrar_pero_se_habla_completa(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    AsistenteFalso.instancias[0].respuesta_lista.emit("x" * 300, False)

    assert len(ctx.registros[0][2]) == 200
    assert ctx.hablado == ["x" * 300]


def test_no_disponible_registra_aviso_y_no_rompe_otros_comandos(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    AsistenteFalso.instancias[0].no_disponible.emit("Asistente no disponible: sin Ollama")
    ctx.c._procesar_comando_manual("vista general")

    assert any("Asistente no disponible: sin Ollama" in e for e in ctx.v.eventos)
    assert ctx.registros[0] == (1, PREGUNTA, "Asistente no disponible: sin Ollama")
    assert ctx.registros[1][1:] == ("vista general", "Mostrando la vista general")


def test_segunda_pregunta_con_asistente_ocupado_avisa_y_no_inicia_otro_hilo(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    ctx.c._procesar_comando_manual("¿qué pasó en el ingreso?")

    assert len(AsistenteFalso.instancias) == 1
    assert any("ocupado" in e.lower() for e in ctx.v.eventos)


def test_asistente_vuelve_a_estar_libre_al_terminar_el_hilo(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)
    AsistenteFalso.instancias[0].finished.emit()

    ctx.c._procesar_comando_manual("¿qué pasó en el ingreso?")

    assert len(AsistenteFalso.instancias) == 2


def test_boton_resumen_usa_inicio_del_turno_abierto(ctx, monkeypatch):
    inicio = datetime(2026, 11, 27, 8, 0)
    monkeypatch.setattr("app.controllers.monitoreo_controller.turno_model.turno_abierto",
                        lambda id_usuario: {"IdTurno": 5, "FechaInicio": inicio})
    llamado = {}
    monkeypatch.setattr("app.controllers.monitoreo_controller.generar_resumen_turno_detallado",
                        lambda desde, hasta: llamado.update(desde=desde, hasta=hasta) or RespuestaAsistente("resumen", False))

    ctx.v.resumen_solicitado.emit()
    resultado = AsistenteFalso.instancias[0].tarea()

    assert resultado == RespuestaAsistente("resumen", False)
    assert llamado["desde"] == inicio


def test_boton_resumen_sin_turno_usa_ultimas_8_horas(ctx, monkeypatch):
    monkeypatch.setattr("app.controllers.monitoreo_controller.turno_model.turno_abierto", lambda id_usuario: None)
    llamado = {}
    monkeypatch.setattr("app.controllers.monitoreo_controller.generar_resumen_turno_detallado",
                        lambda desde, hasta: llamado.update(desde=desde) or RespuestaAsistente("resumen", False))

    antes = datetime.now()
    ctx.v.resumen_solicitado.emit()
    AsistenteFalso.instancias[0].tarea()
    despues = datetime.now()

    assert antes - timedelta(hours=8) <= llamado["desde"] <= despues - timedelta(hours=8)


def test_resumen_se_registra_con_etiqueta_propia(ctx, monkeypatch):
    monkeypatch.setattr("app.controllers.monitoreo_controller.turno_model.turno_abierto", lambda id_usuario: None)

    ctx.v.resumen_solicitado.emit()
    AsistenteFalso.instancias[0].respuesta_lista.emit("En tu turno hubo 1 sabotaje", False)

    assert ctx.registros == [(1, "[resumen de turno]", "En tu turno hubo 1 sabotaje")]
    assert any("[RESUMEN]" in e for e in ctx.v.eventos)


@pytest.mark.parametrize("texto", ["hay evidencias en el patio", "quiero ver las evidencias del patio", "evidencias de hoy en el patio"])
def test_accion_capturar_sin_verbo_de_captura_va_al_asistente(ctx, texto):
    """Regresion de la revision final (I1): 'capturar' es la unica accion que
    escribe, asi que sin una orden explicita de capturar no se ejecuta."""
    ctx.c._procesar_comando_manual(texto)

    assert len(AsistenteFalso.instancias) == 1
    assert ctx.capturas == []


def test_orden_explicita_de_tomar_foto_sigue_capturando(ctx):
    ctx.c._procesar_comando_manual("toma una foto del patio")

    assert AsistenteFalso.instancias == []
    assert ctx.capturas == ["Patio"]


def test_pregunta_larga_se_trunca_a_200_al_registrar_el_comando(ctx):
    """Regresion de la revision final: ComandosVoz.Comando es NVARCHAR(200);
    un INSERT que falla dentro de un slot aborta el proceso."""
    pregunta = "¿" + "a" * 299
    ctx.c._procesar_comando_manual(pregunta)

    AsistenteFalso.instancias[0].respuesta_lista.emit("ok", False)

    assert len(ctx.registros[0][1]) == 200
    assert ctx.hablado == ["ok"]


def test_detener_corta_el_asistente_en_curso_y_descarta_su_respuesta(ctx):
    """Regresion de la revision final (I2): un QThread vivo al cerrar la app
    aborta el proceso, y una respuesta tardia no debe tocar una vista cerrada."""
    ctx.c.hilos_camara.clear()
    ctx.c._procesar_comando_manual(PREGUNTA)
    hilo = AsistenteFalso.instancias[0]

    ctx.c.detener()
    hilo.respuesta_lista.emit("tarde", False)

    assert hilo.terminado
    assert ctx.registros == [] and ctx.hablado == []


# ---------------- la bandera de sensibilidad (Review Focus 5) ----------------

def test_una_respuesta_sensible_se_muestra_y_registra_completa_pero_se_dice_el_mensaje_neutro(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    AsistenteFalso.instancias[0].respuesta_lista.emit("Hubo 2 pánicos: uno en el patio", True)

    assert ctx.hablado == [MENSAJE_SENSIBLE_VOZ] == ["La información está en pantalla."]
    assert ctx.registros == [(1, PREGUNTA, "Hubo 2 pánicos: uno en el patio")]
    assert any("[ASISTENTE]" in e and "Hubo 2 pánicos: uno en el patio" in e for e in ctx.v.eventos)


def test_una_respuesta_no_sensible_se_dice_tal_cual(ctx):
    ctx.c._procesar_comando_manual(PREGUNTA)

    AsistenteFalso.instancias[0].respuesta_lista.emit("Hubo 1 sabotaje", False)

    assert ctx.hablado == ["Hubo 1 sabotaje"]


def test_una_pregunta_usa_responder_detallado(ctx, monkeypatch):
    llamado = {}
    monkeypatch.setattr("app.controllers.monitoreo_controller.responder_detallado",
                        lambda texto: llamado.update(texto=texto) or RespuestaAsistente("r", True))

    ctx.c._procesar_comando_manual(PREGUNTA)
    resultado = AsistenteFalso.instancias[0].tarea()

    assert llamado["texto"] == PREGUNTA
    assert resultado == RespuestaAsistente("r", True)


def test_el_resumen_automatico_tambien_puede_salir_sensible(ctx, monkeypatch):
    monkeypatch.setattr("app.controllers.monitoreo_controller.turno_model.turno_abierto", lambda id_usuario: None)
    monkeypatch.setattr("app.controllers.monitoreo_controller.generar_resumen_turno_detallado",
                        lambda desde, hasta: RespuestaAsistente("En tu turno hubo 1 pánico", True))

    ctx.v.resumen_solicitado.emit()
    hilo = AsistenteFalso.instancias[0]
    r = hilo.tarea()
    hilo.respuesta_lista.emit(r.texto, r.sensible)

    assert ctx.hablado == ["El resumen está en pantalla."]      # spec 6.2(b): mensaje propio del resumen de cierre
    assert ctx.registros == [(1, "[resumen de turno]", "En tu turno hubo 1 pánico")]
