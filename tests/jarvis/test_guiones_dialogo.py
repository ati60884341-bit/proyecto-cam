"""Fase 3, Tarea 8: los 12 guiones de dialogo de varios turnos de la spec (seccion 9), con aserciones exactas."""
from guion import Guion, nuevo_guion

SABOTAJE = {"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-28 11:20:00"}
FATIGA = {"IdIncidencia": 7, "Zona": "Ingreso", "Tipo": "Fatiga", "FechaHora": "2026-11-28 11:05:00"}
PANICO = {"IdIncidencia": 3, "Zona": "Pasillo", "Tipo": "Panico", "FechaHora": "2026-11-28 10:50:00"}
ABRIR_Y_AMPLIAR = [("abrir_pantalla", "incidencias", {"zona": "Patio", "solo_sin_atender": True}), ("ampliar", "Patio")]


def test_guion_1_recomienda_y_jarvis_si_ejecuta_las_dos_acciones():
    g, entorno = nuevo_guion(pendientes=[SABOTAJE])

    propuesta = g.dice("jarvis, ¿qué me recomiendas?", "voz")
    assert propuesta.tipo == "pendiente" and entorno.llamadas == []
    confirmada = g.dice("jarvis sí", "voz")

    assert confirmada.tipo == "confirmada" and confirmada.confirmada_por == "voz"
    assert entorno.llamadas == ABRIR_Y_AMPLIAR


def test_guion_2_un_si_sin_pendiente_no_hace_nada():
    g, entorno = nuevo_guion()

    assert g.dice("sí").tipo == "ignorado" and g.dice("jarvis sí", "voz").tipo == "ignorado"
    assert entorno.llamadas == []


def test_guion_3_la_sugerencia_vence_a_los_15_segundos_sin_ejecutar():
    g, entorno = nuevo_guion(pendientes=[SABOTAJE])
    g.dice("¿qué me recomiendas?")

    g.espera(16)

    assert g.jarvis.revisar_vencimiento().tipo == "vencida"
    assert g.dice("jarvis sí", "voz").tipo == "ignorado" and entorno.llamadas == []


def test_guion_4_una_segunda_sugerencia_reemplaza_a_la_primera_y_lo_dice():
    g, entorno = nuevo_guion(pendientes=[SABOTAJE])
    g.dice("¿qué me recomiendas?")
    segunda = g.dice("¿qué hago?")

    assert segunda.texto_hablado.startswith("Reemplazo la confirmación anterior.")
    g.dice("sí")
    assert entorno.llamadas == ABRIR_Y_AMPLIAR                       # se ejecuto UNA sola vez
    assert g.dice("sí").tipo == "ignorado"


def test_guion_5_aclaracion_de_zona_por_voz():
    g, entorno = nuevo_guion()

    pregunta = g.dice("jarvis acerca", "voz")
    respuesta = g.dice("patio", "voz")

    assert (pregunta.tipo, pregunta.texto_pantalla) == ("faltante", "Indica en qué zona.")
    assert (respuesta.tipo, respuesta.accion, respuesta.zona) == ("ejecutado", "zoom_in", "Patio")
    assert entorno.llamadas == [("zoom", "Patio", "zoom_in")]


def test_guion_6_y_en_el_ingreso_repite_en_otra_zona():
    g, entorno = nuevo_guion()
    g.dice("jarvis acerca el patio", "voz")

    r = g.dice("jarvis ¿y en el ingreso?", "voz")

    assert (r.tipo, r.accion, r.zona) == ("ejecutado", "zoom_in", "Ingreso")
    assert entorno.llamadas == [("zoom", "Patio", "zoom_in"), ("zoom", "Ingreso", "zoom_in")]


def test_guion_7_referencia_ambigua_se_resuelve_con_la_primera():
    g, entorno = nuevo_guion(atendibles=[SABOTAJE, FATIGA])
    g.jarvis.recordar_incidencias([SABOTAJE, FATIGA])

    pregunta = g.dice("atiende esa")
    assert pregunta.tipo == "faltante" and pregunta.texto_pantalla.startswith("¿Cuál? 1) Sabotaje en Patio")
    propuesta = g.dice("jarvis la primera", "voz")
    assert propuesta.tipo == "pendiente" and "incidencia 9" in propuesta.texto_pantalla
    g.dice("jarvis sí", "voz")

    assert entorno.llamadas == [("atender", [9])]


def test_guion_8_la_regla_1_es_muda_en_voz_de_principio_a_fin():
    g, entorno = nuevo_guion(pendientes=[PANICO])

    propuesta = g.dice("jarvis ¿qué me recomiendas?", "voz")
    confirmada = g.dice("jarvis sí", "voz")

    assert propuesta.sensible and propuesta.texto_hablado == "La información está en pantalla. ¿Lo hago?"
    assert "Pasillo" in propuesta.texto_pantalla
    assert confirmada.tipo == "confirmada" and confirmada.texto_hablado == "La información está en pantalla."
    assert entorno.llamadas == [("ampliar", "Pasillo"), ("capturar", "Pasillo")]
    for r in (propuesta, confirmada):
        assert "anico" not in r.texto_hablado and "menaza" not in r.texto_hablado


def test_guion_9_acerca_acercalo_mas_y_regresalo():
    g, entorno = nuevo_guion()

    g.dice("acerca el patio")
    g.dice("acércalo más")
    g.dice("regrésalo")

    assert entorno.llamadas == [("zoom", "Patio", "zoom_in"), ("zoom", "Patio", "zoom_in"), ("zoom", "Patio", "zoom_reset")]


def test_guion_10_el_contexto_caduca_a_los_5_minutos():
    g, entorno = nuevo_guion()
    g.dice("acerca el patio")
    g.espera(299)
    assert g.dice("acércalo más").tipo == "ejecutado"
    g.espera(301)

    r = g.dice("acércalo más")

    assert r.tipo == "faltante" and len(entorno.llamadas) == 2


def test_guion_11_silencio_y_habla_otra_vez_por_voz():
    g, entorno = nuevo_guion()

    assert g.dice("silencio", "voz").tipo == "ignorado"                          # sin la palabra no
    g.dice("jarvis silencio", "voz")
    g.dice("jarvis habla otra vez", "voz")

    assert entorno.llamadas == [("silenciar", True), ("silenciar", False)]


def test_guion_12_saludo_y_ayuda_no_tienen_efectos():
    g, entorno = nuevo_guion()

    saludo = g.dice("hola jarvis", "voz")
    ayuda = g.dice("jarvis ayuda", "voz")
    escucho = g.dice("jarvis", "voz")

    assert saludo.tipo == ayuda.tipo == escucho.tipo == "sin_efecto"
    assert saludo.texto_hablado == "Hola. ¿En qué te ayudo?" and escucho.texto_hablado == ""
    assert "Cámaras:" in ayuda.texto_pantalla and "anico" not in ayuda.texto_hablado
    assert entorno.llamadas == [] and entorno.lecturas == []
