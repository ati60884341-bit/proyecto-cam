"""Fase 3, Tarea 7: el controlador alimenta el contexto de Jarvis, sincroniza el silencio y pide la frase de la sugerencia."""
from datetime import datetime

import pytest

from app.jarvis.nucleo import Entrada
from app.services.asistente_service import RespuestaAsistente
from conftest import AsistenteFalso, CamaraFalsa, DialogoFalsoBase, NavegadorFalso, RelojFalso, TurnosFalso

SABOTAJE = {"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-27 11:20:00"}
FATIGA = {"IdIncidencia": 7, "Zona": "Ingreso", "Tipo": "Fatiga", "FechaHora": "2026-11-27 11:05:00"}
PANICO = {"IdIncidencia": 3, "Zona": "Pasillo", "Tipo": "Panico", "FechaHora": "2026-11-27 10:50:00"}


class DialogoFalso(DialogoFalsoBase):
    def __init__(self, zona, padre=None):
        self.zona = zona

    def show(self):
        pass

    def raise_(self):
        pass

    def close(self):
        pass

    def isVisible(self):
        return True


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    reloj, navegador, turnos = RelojFalso(), NavegadorFalso(), TurnosFalso()
    monkeypatch.setattr("app.controllers.monitoreo_controller.ZonaAmpliadaDialog", DialogoFalso)
    controlador, vista = construir_controlador(ahora=reloj, navegador=navegador, turnos=turnos)
    controlador.hilos_camara.update({"Patio": CamaraFalsa(), "Ingreso": CamaraFalsa(), "Pasillo": CamaraFalsa()})
    controlador.zonas_por_nombre.update({"Ingreso": {"IdZona": 1}, "Patio": {"IdZona": 3}, "Pasillo": {"IdZona": 4}})
    pendientes = []                                         # lo que devuelve incidencia_model.listar
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: list(pendientes))
    monkeypatch.setattr("app.controllers.monitoreo_controller.comando_model.registrar", lambda *a, **k: None)
    redactadas = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.redactar_sugerencia",
                        lambda s, cliente=None: redactadas.append(s) or "Conviene revisar el patio.")
    return type("Ctx", (), dict(c=controlador, v=vista, reloj=reloj, nav=navegador, pendientes=pendientes,
                                redactadas=redactadas))


def texto(ctx, frase):
    ctx.c._procesar_comando_manual(frase)


def voz(ctx, frase):
    return ctx.c._atender(Entrada(frase, "voz", (frase,)))


def responder(hilo, texto_respuesta="listo", sensible=False, resultado="sin"):
    """Termina a mano un hilo del asistente falso (la tarea real no corre en las pruebas)."""
    if resultado != "sin":
        hilo.resultado = resultado
    hilo.respuesta_lista.emit(texto_respuesta, sensible)
    hilo.corriendo = False
    hilo.finished.emit()


# ---------------- el contexto se alimenta con lo que se mostro ----------------

def test_tras_una_respuesta_con_incidencias_atender_esa_propone_la_incidencia(ctx):
    texto(ctx, "¿qué pasó en el patio en la última hora?")
    responder(AsistenteFalso.instancias[0], "Hay un sabotaje en Patio",
              resultado=RespuestaAsistente("Hay un sabotaje en Patio", False, "listar_incidencias",
                                           {"zona": "Patio"}, [SABOTAJE]))
    ctx.pendientes.append(SABOTAJE)

    texto(ctx, "atiende esa")

    assert ctx.c.tarjeta.visible and "incidencia 9" in ctx.c.tarjeta.descripcion


def test_una_respuesta_que_no_es_un_listado_no_alimenta_el_contexto(ctx):
    texto(ctx, "¿cuántas incidencias hubo por tipo?")
    responder(AsistenteFalso.instancias[0], "Sabotaje 1",
              resultado=RespuestaAsistente("Sabotaje 1", False, "contar_incidencias_por_tipo", {}, [{"Tipo": "Sabotaje", "Total": 1}]))

    assert ctx.c.jarvis.contexto.incidencias == ()


def test_un_asistente_sin_resultado_no_rompe_nada(ctx):
    texto(ctx, "¿qué pasó en el patio?")
    hilo = AsistenteFalso.instancias[0]
    assert not hasattr(hilo, "resultado")

    responder(hilo, "no hay datos")

    assert ctx.c.jarvis.contexto.incidencias == () and any("no hay datos" in e for e in ctx.v.eventos)


def test_un_resultado_con_filas_invalidas_no_rompe_el_slot(ctx):
    texto(ctx, "¿qué pasó en el patio?")

    responder(AsistenteFalso.instancias[0], "x", resultado=RespuestaAsistente("x", False, "listar_incidencias", {}, [None, 5]))

    assert ctx.c.jarvis.contexto.incidencias == ()


def test_abrir_incidencias_por_voz_deja_las_filas_en_el_contexto_y_atender_esa_pregunta_con_lista(ctx):
    ctx.nav.filas = [SABOTAJE, FATIGA]
    ctx.pendientes.extend([SABOTAJE, FATIGA])

    voz(ctx, "jarvis abre incidencias")
    voz(ctx, "jarvis atiende esa")

    assert [f["IdIncidencia"] for f in ctx.c.jarvis.contexto.incidencias] == [9, 7]
    assert any("¿Cuál? 1) Sabotaje en Patio a las 11:20; 2) Fatiga en Ingreso a las 11:05" in e for e in ctx.v.eventos)
    assert ctx.c.tarjeta.visible is False


def test_abrir_evidencias_no_toca_el_contexto_de_incidencias(ctx):
    ctx.nav.filas = [SABOTAJE]

    texto(ctx, "abre evidencias")

    assert ctx.c.jarvis.contexto.incidencias == ()


# ---------------- silencio ----------------

def test_silencio_por_voz_calla_la_voz_y_marca_la_casilla_y_habla_otra_vez_lo_revierte(ctx):
    voz(ctx, "jarvis silencio")

    assert ctx.c.voz.silenciado is True and ctx.v.silencio_marcado == [True]
    assert ctx.c.voz.dichas == []                                          # ni siquiera dice que se silencio
    assert any("Voz silenciada; sigo respondiendo en pantalla." in e for e in ctx.v.eventos)

    voz(ctx, "jarvis habla otra vez")

    assert ctx.c.voz.silenciado is False and ctx.v.silencio_marcado == [True, False]
    assert ctx.c.voz.dichas == ["Voz activada."]


def test_silencio_sin_la_palabra_por_voz_no_hace_nada(ctx):
    voz(ctx, "silencio")

    assert ctx.c.voz.silenciado is False and ctx.v.silencio_marcado == []


def test_silencio_por_texto_funciona_sin_la_palabra(ctx):
    texto(ctx, "silencio")

    assert ctx.c.voz.silenciado is True and ctx.v.silencio_marcado == [True]


def test_la_casilla_de_la_vista_sigue_silenciando_la_voz(ctx):
    ctx.v.voz_silenciada.emit(True)

    assert ctx.c.voz.silenciado is True


def test_establecer_silencio_nunca_propaga(ctx):
    ctx.v.set_silencio = lambda s: (_ for _ in ()).throw(RuntimeError("vista cerrada"))

    ctx.c.establecer_silencio(True)

    assert ctx.c.voz.silenciado is True


# ---------------- ayuda y saludo ----------------

def test_la_ayuda_por_voz_dice_el_resumen_y_la_pantalla_el_detalle(ctx):
    voz(ctx, "jarvis ayuda")

    assert len(ctx.c.voz.dichas) == 1 and "El detalle está en pantalla" in ctx.c.voz.dichas[0]
    assert any("Cámaras:" in e for e in ctx.v.eventos)


def test_la_palabra_sola_responde_en_pantalla_y_no_habla(ctx):
    voz(ctx, "jarvis")

    assert ctx.c.voz.dichas == [] and any("Te escucho." in e for e in ctx.v.eventos)


# ---------------- sugerencias ----------------

def test_una_sugerencia_sensible_no_lanza_el_hilo_del_llm_y_la_voz_calla_Review_Focus_3(ctx):
    ctx.pendientes.append(PANICO)

    voz(ctx, "jarvis ¿qué me recomiendas?")

    assert ctx.c.tarjeta.descripcion == "Ampliar Pasillo y capturar evidencia"
    assert ctx.c.voz.dichas == ["La información está en pantalla. ¿Lo hago?"]
    assert AsistenteFalso.instancias == [] and ctx.redactadas == []


def test_una_sugerencia_no_sensible_pide_la_frase_en_un_hilo_aparte_y_solo_va_a_la_bitacora(ctx):
    ctx.pendientes.append(SABOTAJE)

    texto(ctx, "¿qué me recomiendas?")

    assert len(AsistenteFalso.instancias) == 1
    hilo = AsistenteFalso.instancias[0]
    descripcion = ctx.c.tarjeta.descripcion
    tarea = hilo.tarea()
    assert ctx.redactadas[0].regla == 2 and tarea.texto == "Conviene revisar el patio." and tarea.sensible is False

    hilo.respuesta_lista.emit("Conviene revisar el patio.", False)

    assert any(e == "[SUGERENCIA] Conviene revisar el patio." for e in ctx.v.eventos)
    assert ctx.c.tarjeta.descripcion == descripcion == "Mostrar las incidencias sin atender de Patio y ampliar Patio"
    assert all("Conviene" not in d for d in ctx.c.voz.dichas)


def test_si_la_pendiente_venció_al_llegar_la_frase_no_se_escribe(ctx):
    ctx.pendientes.append(SABOTAJE)
    texto(ctx, "¿qué me recomiendas?")
    ctx.reloj.avanzar(20)

    AsistenteFalso.instancias[0].respuesta_lista.emit("Conviene revisar el patio.", False)

    assert not any("[SUGERENCIA]" in e for e in ctx.v.eventos)


def test_si_la_pendiente_ya_se_resolvio_al_llegar_la_frase_no_se_escribe(ctx):
    ctx.pendientes.append(SABOTAJE)
    texto(ctx, "¿qué me recomiendas?")
    texto(ctx, "sí")

    AsistenteFalso.instancias[0].respuesta_lista.emit("Conviene revisar el patio.", False)

    assert not any("[SUGERENCIA]" in e for e in ctx.v.eventos)


def test_si_la_pendiente_fue_reemplazada_la_frase_vieja_no_se_escribe(ctx):
    ctx.pendientes.append(SABOTAJE)
    texto(ctx, "¿qué me recomiendas?")
    texto(ctx, "acerca el patio")
    texto(ctx, "apaga la deteccion de amenazas")                  # otra pendiente distinta

    AsistenteFalso.instancias[0].respuesta_lista.emit("Conviene revisar el patio.", False)

    assert not any("[SUGERENCIA]" in e for e in ctx.v.eventos)


def test_una_frase_vacia_no_se_escribe(ctx):
    ctx.pendientes.append(SABOTAJE)
    texto(ctx, "¿qué me recomiendas?")

    AsistenteFalso.instancias[0].respuesta_lista.emit("", False)

    assert not any("[SUGERENCIA]" in e for e in ctx.v.eventos)


def test_con_el_asistente_ocupado_no_se_lanza_el_hilo_de_la_sugerencia(ctx):
    ctx.pendientes.append(SABOTAJE)
    texto(ctx, "¿qué pasó en el patio?")                           # el asistente de datos esta ocupado
    assert len(AsistenteFalso.instancias) == 1

    texto(ctx, "¿qué me recomiendas?")

    assert len(AsistenteFalso.instancias) == 1 and ctx.c.tarjeta.visible


def test_las_sugerencias_de_las_reglas_3_y_4_tambien_piden_su_frase_solo_si_no_es_sensible(ctx):
    texto(ctx, "¿hay algo pendiente?")                              # regla 4: sin pendientes

    assert ctx.c.tarjeta.descripcion == "No hay pendientes; mostrar la vista general"
    assert len(AsistenteFalso.instancias) == 1                       # el controlador la pide; el servicio decide si hay frase


def test_detener_corta_el_hilo_de_la_sugerencia(ctx):
    ctx.pendientes.append(SABOTAJE)
    texto(ctx, "¿qué me recomiendas?")
    hilo = AsistenteFalso.instancias[0]
    hilo.corriendo = True
    ctx.c.hilos_camara.clear()          # las camaras falsas no se detienen

    ctx.c.detener()

    assert hilo.terminado is True and ctx.c.hilo_sugerencia is None


def test_la_sugerencia_confirmada_por_boton_ejecuta_las_dos_acciones(ctx):
    ctx.pendientes.append(SABOTAJE)
    texto(ctx, "¿qué me recomiendas?")

    ctx.c.tarjeta.aceptada.emit()

    assert ctx.nav.abiertas == [("incidencias", {"zona": "Patio", "solo_sin_atender": True})]
    assert "Patio" in ctx.c.dialogos_ampliados and ctx.c.jarvis.contexto.zona == "Patio"
