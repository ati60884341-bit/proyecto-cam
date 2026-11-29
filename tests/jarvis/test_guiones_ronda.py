"""Tanda 2, Tarea 6: el modo ronda por voz. Es MOSTRAR (directa, sin confirmacion): solo cambia lo que se ve y la
cancelan el propio usuario o un 'detener'. Nada de lo que dice nombra tipos."""
from guion import nuevo_guion


def test_iniciar_la_ronda_con_jarvis_se_ejecuta_directo():
    g, entorno = nuevo_guion()

    r = g.dice("jarvis inicia la ronda", "voz")

    assert r.tipo == "ejecutado" and r.accion == "ronda_iniciar" and r.confirmada_por == "directa"
    assert entorno.llamadas == [("iniciar_ronda",)] and g.jarvis.pendiente() is None


def test_por_voz_sin_jarvis_no_se_inicia():
    g, entorno = nuevo_guion()

    assert g.dice("inicia la ronda", "voz").tipo == "ignorado"

    assert entorno.llamadas == []


def test_detener_la_ronda():
    g, entorno = nuevo_guion()
    g.dice("jarvis inicia la ronda", "voz")

    r = g.dice("jarvis detén la ronda", "voz")

    assert r.tipo == "ejecutado" and r.accion == "ronda_detener"
    assert entorno.llamadas == [("iniciar_ronda",), ("detener_ronda",)]


def test_por_texto_tambien():
    g, entorno = nuevo_guion()

    g.dice("haz una ronda por las cámaras")
    g.dice("para la ronda")

    assert entorno.llamadas == [("iniciar_ronda",), ("detener_ronda",)]


def test_otra_vez_no_repite_la_ronda():
    g, entorno = nuevo_guion()
    g.dice("jarvis inicia la ronda", "voz")

    for frase in ("otra vez", "repite"):
        assert g.dice(frase).tipo in ("datos", "faltante")

    assert entorno.llamadas == [("iniciar_ronda",)]


def test_un_fallo_del_entorno_se_informa_sin_excepcion():
    g, entorno = nuevo_guion(falla="iniciar_ronda")

    r = g.dice("jarvis inicia la ronda", "voz")

    assert r.tipo == "error" and r.texto_hablado == "No pude ejecutar eso."


def test_hablar_de_una_ronda_pasada_es_una_pregunta_no_una_orden():
    g, entorno = nuevo_guion()

    assert g.dice("hubo una ronda del guardia en el patio").tipo == "datos"
    assert g.dice("¿a qué hora fue la última ronda?").tipo == "datos"

    assert entorno.llamadas == []


def test_cancelar_el_panico_sigue_prohibido_aunque_se_parezca_a_cancelar_la_ronda():
    g, entorno = nuevo_guion()

    assert g.dice("jarvis cancela el pánico", "voz").tipo == "prohibida"

    assert entorno.llamadas == []


def test_otra_vez_tras_iniciar_la_ronda_no_repite_la_accion_anterior():
    g, entorno = nuevo_guion()
    g.dice("jarvis amplía el patio", "voz")
    g.dice("jarvis inicia la ronda", "voz")

    for frase in ("jarvis otra vez", "jarvis repite", "jarvis ¿y en el ingreso?"):
        assert g.dice(frase, "voz").tipo in ("datos", "faltante")

    assert entorno.llamadas == [("ampliar", "Patio"), ("iniciar_ronda",)]
