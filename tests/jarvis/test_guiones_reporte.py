"""Tanda 2, Tarea 5: el reporte de incidencias por voz. Escribe un archivo NUEVO (ESCRIBIR_BAJO): con una orden
explicita se ejecuta directo; nunca por hipotesis secundaria; la voz dice el archivo y jamas tipos ni conteos."""
from guion import nuevo_guion

PROHIBIDAS_EN_VOZ = ("sabotaje", "panico", "pánico", "amenaza", "fatiga")


def test_una_orden_explicita_con_jarvis_se_ejecuta_directo():
    g, entorno = nuevo_guion()

    r = g.dice("jarvis genera el reporte de hoy", "voz")

    assert r.tipo == "ejecutado" and r.accion == "generar_reporte" and r.confirmada_por == "directa"
    assert entorno.llamadas == [("generar_reporte", None)]
    assert "reporte_20261128_120000.pdf" in r.texto_hablado
    assert not any(p in r.texto_hablado.lower() for p in PROHIBIDAS_EN_VOZ) and r.sensible is False


def test_la_ventana_de_la_orden_llega_al_entorno():
    g, entorno = nuevo_guion()

    g.dice("jarvis crea un reporte de la última hora", "voz")
    g.dice("jarvis prepara el reporte de las últimas 3 horas", "voz")

    assert entorno.llamadas == [("generar_reporte", 60), ("generar_reporte", 180)]


def test_por_texto_tambien_se_ejecuta_directo_sin_pendiente():
    g, entorno = nuevo_guion()

    assert g.dice("genera un reporte").tipo == "ejecutado"

    assert entorno.llamadas == [("generar_reporte", None)] and g.jarvis.pendiente() is None


def test_por_voz_sin_jarvis_no_se_ejecuta():
    g, entorno = nuevo_guion()

    assert g.dice("genera el reporte de hoy", "voz").tipo == "ignorado"

    assert entorno.llamadas == []


def test_por_hipotesis_secundaria_no_se_ejecuta():
    g, entorno = nuevo_guion()

    r = g.dice("genera el reporte de hoy", "voz", "jarvis genera el reporte de hoy")

    assert r.tipo == "ignorado" and entorno.llamadas == []


def test_un_fallo_del_entorno_se_informa_sin_excepcion():
    g, entorno = nuevo_guion(falla="generar_reporte")

    r = g.dice("jarvis, genera un reporte", "voz")

    assert r.tipo == "error" and r.texto_hablado == "No pude ejecutar eso."


def test_ayer_y_personal_no_se_entienden_y_no_generan_nada():
    g, entorno = nuevo_guion()

    assert g.dice("jarvis genera el reporte de ayer", "voz").tipo == "datos"
    assert g.dice("jarvis genera el reporte de personal de hoy", "voz").tipo == "datos"

    assert entorno.llamadas == []


def test_otra_vez_no_repite_el_reporte():
    g, entorno = nuevo_guion()
    g.dice("jarvis genera el reporte de hoy", "voz")

    for frase in ("otra vez", "repite"):
        assert g.dice(frase).tipo in ("datos", "faltante")

    assert entorno.llamadas == [("generar_reporte", None)]


def test_dos_ordenes_en_una_no_se_ejecutan():
    g, entorno = nuevo_guion()

    r = g.dice("genera el reporte de hoy y toma una foto del patio")

    assert r.tipo == "faltante" and entorno.llamadas == []


def test_otra_vez_tras_el_reporte_no_repite_la_accion_anterior():
    g, entorno = nuevo_guion()
    g.dice("jarvis acerca el patio", "voz")
    g.dice("jarvis genera el reporte de hoy", "voz")

    assert g.dice("jarvis otra vez", "voz").tipo in ("datos", "faltante")

    assert entorno.llamadas == [("zoom", "Patio", "zoom_in"), ("generar_reporte", None)]
