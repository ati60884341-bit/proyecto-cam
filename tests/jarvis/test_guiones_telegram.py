"""Tanda 2, Tarea 3: Telegram por voz (prueba y ultima evidencia). Es una accion EXTERNO: SIEMPRE confirmacion, nunca
directa, y muda en la voz si la evidencia es de Panico o Amenaza."""
from guion import nuevo_guion

PRUEBA = "jarvis manda una prueba a telegram"
EVIDENCIA = "jarvis manda la última evidencia del patio al celular"
NO_CONFIGURADO = "Telegram no está configurado; se configura a mano en la pestaña Telegram."


def test_a_la_prueba_solo_deja_una_pendiente_y_envia_al_confirmar():
    g, entorno = nuevo_guion()

    propuesta = g.dice(PRUEBA, "voz")
    assert propuesta.tipo == "pendiente" and entorno.llamadas == []          # nada sale antes del «sí»
    confirmada = g.dice("jarvis sí", "voz")

    assert confirmada.tipo == "confirmada" and confirmada.confirmada_por == "voz"
    assert entorno.llamadas == [("enviar_prueba_telegram",)]


def test_a_un_si_sin_jarvis_por_voz_no_envia_y_la_pendiente_sigue_viva():
    g, entorno = nuevo_guion()
    g.dice(PRUEBA, "voz")

    assert g.dice("sí", "voz").tipo == "ignorado"

    assert entorno.llamadas == [] and g.jarvis.pendiente() is not None
    assert g.dice("jarvis sí", "voz").tipo == "confirmada"


def test_a_sin_jarvis_por_voz_ni_se_propone():
    g, entorno = nuevo_guion()

    assert g.dice("manda una prueba a telegram", "voz").tipo == "ignorado"

    assert g.jarvis.pendiente() is None and entorno.llamadas == []


def test_b_sin_telegram_configurado_no_hay_pendiente_y_se_dice_donde_configurarlo():
    g, entorno = nuevo_guion(telegram_ok=False)

    r = g.dice(PRUEBA, "voz")

    assert (r.tipo, r.texto_pantalla, r.texto_hablado) == ("sin_efecto", NO_CONFIGURADO, NO_CONFIGURADO)
    assert g.jarvis.pendiente() is None
    assert g.dice("jarvis sí", "voz").tipo == "ignorado" and entorno.llamadas == []


def test_c_la_ultima_evidencia_de_una_zona_se_propone_con_su_numero_y_se_envia_al_confirmar():
    g, entorno = nuevo_guion()

    propuesta = g.dice(EVIDENCIA, "voz")

    assert propuesta.tipo == "pendiente" and "evidencia 12" in propuesta.texto_pantalla
    assert "Patio" in propuesta.texto_pantalla and entorno.llamadas == []
    assert ("evidencia_para_telegram", "Patio", None) in entorno.lecturas
    confirmada = g.dice("jarvis sí", "voz")

    assert confirmada.tipo == "confirmada" and entorno.llamadas == [("enviar_evidencia_telegram", 12)]


def test_c_por_numero_pide_esa_evidencia():
    g, entorno = nuevo_guion()

    g.dice("jarvis manda la evidencia 5 al celular", "voz")

    assert ("evidencia_para_telegram", None, 5) in entorno.lecturas


def test_d_una_evidencia_alterada_o_ausente_no_crea_pendiente_y_dice_por_que():
    g, entorno = nuevo_guion(evidencia_telegram="La evidencia 12 fue alterada; no se envía.")

    r = g.dice(EVIDENCIA, "voz")

    assert (r.tipo, r.texto_pantalla) == ("sin_efecto", "La evidencia 12 fue alterada; no se envía.")
    assert g.jarvis.pendiente() is None
    assert g.dice("jarvis sí", "voz").tipo == "ignorado" and entorno.llamadas == []


def test_e_una_evidencia_de_panico_es_muda_en_voz_de_principio_a_fin():
    sensible = {"id": 12, "zona": "Pasillo", "tipo": "Panico", "fecha": "2026-11-28 10:50", "sensible": True}
    g, entorno = nuevo_guion(evidencia_telegram=sensible)

    propuesta = g.dice("jarvis manda la última evidencia del pasillo al celular", "voz")
    confirmada = g.dice("jarvis sí", "voz")

    assert propuesta.sensible and propuesta.texto_hablado == "La información está en pantalla. ¿Lo hago?"
    assert "Pasillo" in propuesta.texto_pantalla
    assert confirmada.sensible and confirmada.texto_hablado == "La información está en pantalla."
    assert entorno.llamadas == [("enviar_evidencia_telegram", 12)]
    for r in (propuesta, confirmada):
        assert "anico" not in r.texto_hablado and "menaza" not in r.texto_hablado


def test_f_sin_decir_cual_se_pregunta_y_la_respuesta_exige_jarvis_por_voz():
    g, entorno = nuevo_guion()

    pregunta = g.dice("jarvis manda la evidencia al celular", "voz")
    assert (pregunta.tipo, pregunta.texto_pantalla) == ("faltante", "Indica el número de la evidencia.")

    assert g.dice("5", "voz").tipo == "ignorado"                       # un tercero que diga «5» no manda nada
    assert g.jarvis.pendiente() is None and entorno.llamadas == []
    propuesta = g.dice("jarvis 5", "voz")

    assert propuesta.tipo == "pendiente" and ("evidencia_para_telegram", None, 5) in entorno.lecturas


def test_f_por_texto_la_respuesta_no_necesita_jarvis_pero_igual_confirma():
    g, entorno = nuevo_guion()
    g.dice("manda la evidencia al celular")

    assert g.dice("5").tipo == "pendiente" and entorno.llamadas == []


def test_g_una_hipotesis_secundaria_no_propone():
    g, entorno = nuevo_guion()

    r = g.dice("manda una prueba a telegram", "voz", PRUEBA)

    assert r.tipo == "ignorado" and g.jarvis.pendiente() is None and entorno.llamadas == []


def test_h_otra_vez_y_repite_no_repiten_un_envio_a_telegram():
    g, entorno = nuevo_guion()
    g.dice(PRUEBA, "voz")
    g.dice("jarvis sí", "voz")

    for frase in ("otra vez", "repite", "de nuevo"):
        assert g.dice(frase).tipo in ("datos", "faltante")

    assert entorno.llamadas == [("enviar_prueba_telegram",)] and g.jarvis.pendiente() is None


def test_i_un_fallo_del_entorno_al_enviar_se_informa_sin_excepcion():
    g, entorno = nuevo_guion(falla="enviar_prueba_telegram")
    g.dice(PRUEBA, "voz")

    r = g.dice("jarvis sí", "voz")

    assert r.tipo == "error" and r.texto_hablado == "No pude ejecutar eso."


def test_dos_zonas_en_la_misma_orden_no_adivinan_cual_evidencia():
    g, entorno = nuevo_guion()

    r = g.dice("manda la última evidencia del patio y del ingreso al celular")

    assert r.tipo == "faltante" and g.jarvis.pendiente() is None and entorno.llamadas == []


def test_configurar_telegram_sigue_prohibido_y_no_toca_nada():
    g, entorno = nuevo_guion()

    assert g.dice("jarvis configura telegram", "voz").tipo == "prohibida"
    assert g.dice("jarvis cambia el token de telegram", "voz").tipo == "prohibida"

    assert entorno.llamadas == [] and entorno.lecturas == [] and g.jarvis.pendiente() is None


def test_otra_vez_y_la_elipsis_tras_un_envio_no_repiten_la_accion_anterior():
    g, entorno = nuevo_guion()
    g.dice("jarvis acerca el patio", "voz")
    g.dice(PRUEBA, "voz")
    g.dice("jarvis sí", "voz")

    for frase in ("jarvis otra vez", "jarvis ¿y en el ingreso?"):
        assert g.dice(frase, "voz").tipo in ("datos", "faltante")

    assert entorno.llamadas == [("zoom", "Patio", "zoom_in"), ("enviar_prueba_telegram",)]
