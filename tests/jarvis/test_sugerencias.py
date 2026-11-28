"""Fase 3, Tarea 6: reglas de sugerencia (spec 5.6), puras, y la intencion 'sugerir' en el nucleo."""
import itertools

import pytest

from app.jarvis.acciones import REGISTRO, Riesgo, es_prohibida
from app.jarvis.interprete import interpretar
from app.jarvis.nucleo import Entrada, Jarvis
from app.jarvis.normalizador import normalizar
from app.jarvis.sugerencias import Sugerencia, sugerir
from entorno_falso import EntornoFalso
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


def fila(id_, tipo, zona, hora="11:00"):
    return {"IdIncidencia": id_, "Tipo": tipo, "Zona": zona, "FechaHora": f"2026-11-28 {hora}:00"}


# ---------------- reglas ----------------

def test_regla_1_panico_amplia_y_captura_y_es_sensible():
    s = sugerir([fila(1, "Sabotaje", "Patio", "11:20"), fila(2, "Panico", "Pasillo", "11:00")],
                {"Ingreso": "sin_senal"}, ZONAS)

    assert isinstance(s, Sugerencia) and s.regla == 1 and s.sensible is True
    assert s.acciones == (("ampliar", {"zona": "Pasillo"}), ("capturar", {"zona": "Pasillo"}))
    assert s.descripcion == "Ampliar Pasillo y capturar evidencia"


@pytest.mark.parametrize("tipo", ["Amenaza", "amenaza", "Pánico", "PANICO"])
def test_regla_1_tambien_con_amenaza_y_con_otra_grafia(tipo):
    s = sugerir([fila(1, tipo, "Ingreso")], {}, ZONAS)

    assert s.regla == 1 and s.sensible and s.acciones[0] == ("ampliar", {"zona": "Ingreso"})


def test_regla_1_usa_la_zona_de_la_incidencia_mas_reciente_de_ese_tipo():
    s = sugerir([fila(1, "Panico", "Ingreso", "10:00"), fila(2, "Amenaza", "Patio", "11:30"),
                 fila(3, "Panico", "Pasillo", "11:10")], {}, ZONAS)

    assert s.acciones[0] == ("ampliar", {"zona": "Patio"})


def test_regla_1_con_una_zona_sin_camara_solo_abre_las_incidencias_de_esa_zona():
    s = sugerir([fila(1, "Panico", "Bodega")], {}, ZONAS)

    assert s.regla == 1 and s.sensible
    assert s.acciones == (("abrir_pantalla", {"pantalla": "incidencias",
                                              "filtros": {"zona": "Bodega", "solo_sin_atender": True}}),)
    assert s.descripcion == "Mostrar las incidencias sin atender de Bodega"


def test_regla_2_sabotaje_muestra_las_incidencias_de_la_zona_y_la_amplia():
    s = sugerir([fila(1, "Fatiga", "Ingreso", "11:30"), fila(2, "Sabotaje", "Patio", "11:20")], {"Pasillo": "sin_senal"}, ZONAS)

    assert s.regla == 2 and s.sensible is False
    assert s.acciones == (("abrir_pantalla", {"pantalla": "incidencias",
                                              "filtros": {"zona": "Patio", "solo_sin_atender": True}}),
                          ("ampliar", {"zona": "Patio"}))
    assert s.descripcion == "Mostrar las incidencias sin atender de Patio y ampliar Patio"


def test_regla_2_con_una_zona_sin_camara_solo_abre_la_pantalla():
    s = sugerir([fila(2, "Sabotaje", "Bodega")], {}, ZONAS)

    assert s.regla == 2 and [a[0] for a in s.acciones] == ["abrir_pantalla"]
    assert s.descripcion == "Mostrar las incidencias sin atender de Bodega"


def test_regla_3_camara_caida_reconecta_esa_zona():
    s = sugerir([], {"Ingreso": "conectada", "Pasillo": "sin_senal", "Patio": "sabotaje"}, ZONAS)

    assert s.regla == 3 and s.sensible is False
    assert s.acciones == (("reconectar", {"zona": "Pasillo"}),)
    assert s.descripcion == "Reconectar la cámara de Pasillo"


def test_regla_3_con_varias_caidas_ofrece_la_primera_por_orden_alfabetico_y_ignora_zonas_sin_camara():
    s = sugerir([], {"Pasillo": "sin_senal", "Ingreso": "sin_senal", "Bodega": "sin_senal"}, ZONAS)

    assert s.acciones == (("reconectar", {"zona": "Ingreso"}),)
    assert sugerir([], {"Bodega": "sin_senal"}, ZONAS).regla == 4


def test_regla_4_sin_pendientes_ofrece_la_vista_general():
    s = sugerir([], {"Ingreso": "conectada"}, ZONAS)

    assert s.regla == 4 and s.sensible is False and s.acciones == (("vista_general", {}),)
    assert s.descripcion == "No hay pendientes; mostrar la vista general"


def test_regla_4_con_solo_incidencias_menores_no_dice_que_no_hay_pendientes():
    s = sugerir([fila(1, "Fatiga", "Ingreso")], {}, ZONAS)

    assert s.regla == 4 and s.descripcion == "No hay urgencias; mostrar la vista general"


def test_prioridad_1_sobre_2_sobre_3_sobre_4():
    todo = [fila(1, "Panico", "Ingreso"), fila(2, "Sabotaje", "Patio")]
    assert sugerir(todo, {"Pasillo": "sin_senal"}, ZONAS).regla == 1
    assert sugerir(todo[1:], {"Pasillo": "sin_senal"}, ZONAS).regla == 2
    assert sugerir([], {"Pasillo": "sin_senal"}, ZONAS).regla == 3
    assert sugerir([], {}, ZONAS).regla == 4


def test_los_hechos_para_la_frase_del_llm_dicen_la_regla_y_la_zona():
    s = sugerir([fila(2, "Sabotaje", "Patio")], {}, ZONAS)

    assert s.hechos["regla"] == 2 and s.hechos["zona"] == "Patio"


# ---------------- propiedades de seguridad (Review Focus 3) ----------------

TIPOS = [None, "Panico", "Amenaza", "Sabotaje", "Fatiga"]
ESTADOS = [None, "conectada", "sin_senal", "sabotaje"]


@pytest.mark.parametrize("tipo, estado", list(itertools.product(TIPOS, ESTADOS)))
def test_ninguna_sugerencia_trae_una_accion_prohibida_ni_de_alto_impacto(tipo, estado):
    pendientes = [fila(1, tipo, "Patio")] if tipo else []
    s = sugerir(pendientes, {"Pasillo": estado} if estado else {}, ZONAS)

    for nombre, ranuras in s.acciones:
        assert nombre in REGISTRO and nombre in {"ampliar", "capturar", "abrir_pantalla", "reconectar", "vista_general"}
        assert REGISTRO[nombre].riesgo in (Riesgo.CAMARA, Riesgo.MOSTRAR, Riesgo.ESCRIBIR_BAJO)
        assert not es_prohibida(normalizar(REGISTRO[nombre].describir(ranuras)))
    assert 1 <= len(s.acciones) <= 2


@pytest.mark.parametrize("tipo, estado", list(itertools.product(TIPOS, ESTADOS)))
def test_solo_la_regla_1_es_sensible_y_las_demas_no_nombran_panico_ni_amenaza(tipo, estado):
    pendientes = [fila(1, tipo, "Patio")] if tipo else []
    s = sugerir(pendientes, {"Pasillo": estado} if estado else {}, ZONAS)

    assert s.sensible == (s.regla == 1)
    if s.regla != 1:
        texto = s.descripcion.lower()
        assert "panico" not in texto and "pánico" not in texto and "amenaza" not in texto


# ---------------- el interprete ----------------

@pytest.mark.parametrize("frase", [
    "¿qué me recomiendas?", "¿qué me recomiendas revisar ahora?", "jarvis que me recomiendas revisar ahora",
    "¿hay algo pendiente?", "¿hay algo raro que deba atender?", "hay algo raro que deba atender", "¿qué reviso?",
    "¿qué hago?", "¿qué debería mirar primero?", "que camara deberia mirar primero", "muéstrame lo más importante",
    "sugiere qué hacer", "jarvis sugiere que accion tomar con el ultimo sabotaje", "¿qué me sugieres?",
])
def test_las_peticiones_abiertas_son_sugerir(frase):
    i = interpretar(frase, ZONAS)

    assert (i.tipo, i.accion) == ("comando", "sugerir")


@pytest.mark.parametrize("frase", [
    "toma nota de las evidencias del patio", "ayúdame a vigilar el patio", "ayúdame a vigilar el patio que hago",
    "¿qué hago con la evidencia 5?", "¿hay incidencias pendientes en el patio?", "¿qué reviso del patio?",
    "recomiéndame una película", "¿qué pasó en el patio?", "muéstrame las incidencias",
])
def test_las_frases_parecidas_no_son_sugerir(frase):
    assert interpretar(frase, ZONAS).accion != "sugerir"


# ---------------- el nucleo ----------------

@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def entorno():
    return EntornoFalso()


@pytest.fixture
def jarvis(entorno, reloj):
    return Jarvis(entorno, lambda: ZONAS, ahora=reloj)


def texto(j, frase):
    return j.procesar(Entrada(frase, origen="texto"))


def voz(j, frase, *alternativas):
    return j.procesar(Entrada(frase, origen="voz", hipotesis=(frase, *alternativas)))


def test_una_sugerencia_es_una_pendiente_con_origen_sugerencia_y_no_ejecuta_nada(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio", "11:20")]

    r = texto(jarvis, "¿qué me recomiendas?")

    assert r.tipo == "pendiente" and r.pendiente.origen == "sugerencia" and r.sensible is False
    assert r.pendiente.descripcion == "Mostrar las incidencias sin atender de Patio y ampliar Patio"
    assert r.texto_hablado == "Mostrar las incidencias sin atender de Patio y ampliar Patio. ¿Lo hago?"
    assert "jarvis, sí" not in r.texto_hablado and "jarvis, sí" in r.texto_pantalla
    assert entorno.llamadas == []


def test_confirmar_ejecuta_las_dos_acciones_en_orden(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    texto(jarvis, "¿qué me recomiendas?")

    r = texto(jarvis, "sí")

    assert r.tipo == "confirmada"
    assert entorno.llamadas == [("abrir_pantalla", "incidencias", {"zona": "Patio", "solo_sin_atender": True}),
                                ("ampliar", "Patio")]


def test_un_fallo_en_la_segunda_accion_informa_lo_hecho_y_lo_que_no(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    entorno.falla = "ampliar"
    texto(jarvis, "¿qué me recomiendas?")

    r = texto(jarvis, "sí")

    assert r.tipo == "error" and "Abriendo incidencias" in r.texto_pantalla and "No pude completar: Ampliar Patio." in r.texto_pantalla
    assert entorno.llamadas == [("abrir_pantalla", "incidencias", {"zona": "Patio", "solo_sin_atender": True})]


def test_la_regla_1_es_muda_en_voz_y_sensible_Review_Focus_3(jarvis, entorno):
    entorno.pendientes = [fila(2, "Panico", "Pasillo")]

    r = texto(jarvis, "¿qué me recomiendas?")

    assert r.tipo == "pendiente" and r.sensible is True
    assert r.texto_hablado == "La información está en pantalla. ¿Lo hago?"
    assert "Pasillo" in r.texto_pantalla and "Pasillo" not in r.texto_hablado
    assert "anico" not in r.texto_hablado and "menaza" not in r.texto_hablado


def test_confirmar_la_regla_1_tampoco_habla_el_resultado(jarvis, entorno):
    entorno.pendientes = [fila(2, "Amenaza", "Ingreso")]
    texto(jarvis, "¿qué me recomiendas?")

    r = texto(jarvis, "sí")

    assert r.tipo == "confirmada" and r.sensible is True and r.texto_hablado == "La información está en pantalla."
    assert entorno.llamadas == [("ampliar", "Ingreso"), ("capturar", "Ingreso")]
    assert "Ingreso" in r.texto_pantalla


def test_la_regla_1_por_voz_exige_la_palabra_de_activacion(jarvis, entorno):
    entorno.pendientes = [fila(2, "Panico", "Pasillo")]

    assert voz(jarvis, "¿qué me recomiendas?").tipo == "ignorado" and entorno.lecturas == []
    assert voz(jarvis, "jarvis, ¿qué me recomiendas?").tipo == "pendiente"


def test_la_regla_3_y_la_4_no_nombran_panico_ni_amenaza(jarvis, entorno):
    entorno.camaras = {"Pasillo": "sin_senal"}
    caida = texto(jarvis, "¿qué hago?")
    entorno.camaras = {}
    nada = texto(jarvis, "¿hay algo pendiente?")

    assert caida.pendiente.descripcion == "Reconectar la cámara de Pasillo"
    assert nada.pendiente.descripcion == "No hay pendientes; mostrar la vista general"
    for r in (caida, nada):
        assert "anico" not in r.texto_pantalla + r.texto_hablado and "menaza" not in r.texto_pantalla + r.texto_hablado


def test_sin_peticion_no_hay_sugerencia_ni_se_lee_el_entorno(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    for frase in ("acerca el patio", "¿qué pasó en el patio?", "hola", "ayuda", "vista general"):
        texto(jarvis, frase)

    assert ("incidencias_pendientes",) not in entorno.lecturas and jarvis.pendiente() is None


def test_si_el_entorno_lanza_al_leer_no_queda_nada_pendiente(jarvis, entorno, monkeypatch):
    def falla():
        raise RuntimeError("sin base de datos")

    monkeypatch.setattr(entorno, "incidencias_pendientes", falla)

    r = texto(jarvis, "¿qué me recomiendas?")

    assert r.tipo == "error" and jarvis.pendiente() is None


def test_una_segunda_sugerencia_reemplaza_a_la_primera_y_lo_dice(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    primera = texto(jarvis, "¿qué me recomiendas?")
    segunda = texto(jarvis, "¿qué hago?")

    assert segunda.texto_hablado.startswith("Reemplazo la confirmación anterior.")
    assert jarvis.pendiente() is segunda.pendiente and primera.pendiente is not segunda.pendiente


def test_la_sugerencia_vence_a_los_15_segundos_sin_ejecutar(jarvis, entorno, reloj):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    texto(jarvis, "¿qué me recomiendas?")
    reloj.avanzar(16)

    assert jarvis.revisar_vencimiento().tipo == "vencida" and entorno.llamadas == []
    assert texto(jarvis, "sí").tipo == "ignorado"


def test_confirmada_la_sugerencia_el_contexto_recuerda_la_zona(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    texto(jarvis, "¿qué me recomiendas?")
    texto(jarvis, "sí")

    assert jarvis.contexto.zona == "Patio"


# ---------------- revision final de la Fase 3 ----------------

def test_el_fallo_parcial_de_una_sugerencia_sensible_tampoco_dice_nada_en_voz(jarvis, entorno):
    entorno.pendientes = [fila(2, "Panico", "Pasillo")]
    entorno.falla = "capturar"
    texto(jarvis, "¿qué me recomiendas?")

    r = texto(jarvis, "sí")

    assert r.tipo == "error" and r.sensible is True and r.texto_hablado == "La información está en pantalla."
    assert "Pasillo" in r.texto_pantalla and "No pude completar: Capturar evidencia en Pasillo." in r.texto_pantalla
    assert "Ampliando Pasillo. No pude" in r.texto_pantalla                       # con su punto, sin el nombre interno


def test_el_fallo_parcial_de_una_sugerencia_normal_usa_la_descripcion_y_no_el_nombre_interno(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    entorno.falla = "ampliar"
    texto(jarvis, "¿qué me recomiendas?")

    r = texto(jarvis, "sí")

    assert r.sensible is False and r.texto_pantalla.endswith("No pude completar: Ampliar Patio.")
    assert r.texto_hablado == r.texto_pantalla


def test_una_sugerencia_pedida_solo_en_una_hipotesis_secundaria_no_propone_ni_lee(jarvis, entorno):
    entorno.pendientes = [fila(2, "Panico", "Pasillo")]

    r = voz(jarvis, "que me recomiendas", "jarvis que me recomiendas")

    assert r.tipo == "ignorado" and jarvis.pendiente() is None and entorno.lecturas == []


def test_una_sugerencia_por_hipotesis_secundaria_no_reemplaza_la_confirmacion_viva(jarvis, entorno):
    entorno.pendientes = [fila(2, "Sabotaje", "Patio")]
    viva = texto(jarvis, "apaga la deteccion de amenazas").pendiente

    voz(jarvis, "que me recomiendas", "jarvis que me recomiendas")

    assert jarvis.pendiente() is viva
