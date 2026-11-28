"""Fase 3, Tarea 4: 'atiende esa incidencia' se resuelve con las incidencias que el contexto recuerda."""
import pytest

from app.jarvis.acciones import MENSAJE_NADA_QUE_ATENDER
from app.jarvis.nucleo import Entrada, Jarvis
from entorno_falso import EntornoFalso
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
SABOTAJE = {"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-28 11:20:00"}
FATIGA = {"IdIncidencia": 7, "Zona": "Ingreso", "Tipo": "Fatiga", "FechaHora": "2026-11-28 11:05:00"}
PANICO = {"IdIncidencia": 3, "Zona": "Pasillo", "Tipo": "Panico", "FechaHora": "2026-11-28 10:50:00"}
AMENAZA = {"IdIncidencia": 2, "Zona": "Ingreso", "Tipo": "Amenaza", "FechaHora": "2026-11-28 10:40:00"}
FATIGA_PASILLO = {"IdIncidencia": 5, "Zona": "Pasillo", "Tipo": "Fatiga", "FechaHora": "2026-11-28 10:30:00"}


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


def mostrar(jarvis, entorno, *filas, atendibles=None):
    """Lo que el usuario vio en pantalla (contexto) y lo que el entorno aun considera atendible."""
    jarvis.recordar_incidencias(list(filas))
    entorno.atendibles = list(filas if atendibles is None else atendibles)


# ---------------- una sola candidata ----------------

@pytest.mark.parametrize("frase", ["atiende esa", "marca esa como atendida", "atiende la incidencia",
                                   "atiende esa incidencia", "atiende esa de sabotaje"])
def test_con_una_candidata_se_propone_atender_esa_y_solo_esa(jarvis, entorno, frase):
    mostrar(jarvis, entorno, SABOTAJE)

    r = texto(jarvis, frase)

    assert r.tipo == "pendiente" and "Atender la incidencia 9: Sabotaje en Patio (2026-11-28 11:20)" in r.texto_pantalla
    assert entorno.llamadas == []
    assert texto(jarvis, "sí").tipo == "confirmada" and entorno.llamadas == [("atender", [9])]


def test_el_filtro_de_tipo_elige_entre_las_mostradas(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)

    r = texto(jarvis, "atiende esa de sabotaje")

    assert r.tipo == "pendiente" and "incidencia 9" in r.texto_pantalla and "Fatiga" not in r.texto_pantalla


def test_la_consulta_al_entorno_pide_solo_los_ids_del_contexto(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)

    texto(jarvis, "atiende esa de sabotaje")

    assert entorno.lecturas[0] == ("incidencias_atendibles", {"ids": [9]})


# ---------------- varias candidatas: pregunta ----------------

def test_con_varias_candidatas_pregunta_con_lista_numerada_y_no_propone(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)

    r = texto(jarvis, "atiende esa")

    assert r.tipo == "faltante"
    assert r.texto_pantalla == "¿Cuál? 1) Sabotaje en Patio a las 11:20; 2) Fatiga en Ingreso a las 11:05"
    assert jarvis.pendiente() is None and entorno.llamadas == []


def test_la_primera_por_voz_con_la_palabra_propone_solo_la_primera(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)
    texto(jarvis, "atiende esa")

    r = voz(jarvis, "jarvis la primera")

    assert r.tipo == "pendiente" and "incidencia 9" in r.texto_pantalla
    assert texto(jarvis, "sí").tipo == "confirmada" and entorno.llamadas == [("atender", [9])]


def test_la_primera_por_voz_sin_la_palabra_no_propone_nada_Review_Focus_2(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)
    texto(jarvis, "atiende esa")

    r = voz(jarvis, "la primera")

    assert r.tipo == "ignorado" and jarvis.pendiente() is None and entorno.llamadas == []


def test_por_texto_escrito_la_respuesta_no_exige_la_palabra(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)
    texto(jarvis, "atiende esa")

    r = texto(jarvis, "la segunda")

    assert r.tipo == "pendiente" and "incidencia 7" in r.texto_pantalla


@pytest.mark.parametrize("respuesta, id_", [("la del patio", 9), ("la de fatiga", 7), ("la ultima", 7), ("la 2", 7)])
def test_las_formas_de_elegir(jarvis, entorno, respuesta, id_):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)
    texto(jarvis, "atiende esa")

    r = texto(jarvis, respuesta)

    assert r.tipo == "pendiente" and f"incidencia {id_}" in r.texto_pantalla


def test_una_opcion_que_no_esta_en_la_lista_repite_la_pregunta(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)
    texto(jarvis, "atiende esa")

    r = texto(jarvis, "la 7")

    assert r.tipo == "faltante" and r.texto_pantalla.startswith("¿Cuál? 1)") and jarvis.pendiente() is None


def test_la_pregunta_vence_a_los_10_segundos(jarvis, entorno, reloj):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA)
    texto(jarvis, "atiende esa")
    reloj.avanzar(11)

    assert texto(jarvis, "la primera").tipo == "datos" and jarvis.pendiente() is None


def test_con_mas_de_5_candidatas_lista_5_y_avisa_cuantas_mas(jarvis, entorno):
    filas = [dict(SABOTAJE, IdIncidencia=100 + i) for i in range(7)]
    mostrar(jarvis, entorno, *filas)

    r = texto(jarvis, "atiende esa")

    assert r.texto_pantalla.endswith("5) Sabotaje en Patio a las 11:20 (y 2 más)")


# ---------------- Panico / Amenaza nunca (Review Focus 4) ----------------

def test_solo_un_panico_en_el_contexto_da_el_mismo_texto_exista_o_no(reloj):
    con = EntornoFalso()
    con_panico = Jarvis(con, lambda: ZONAS, ahora=reloj)
    mostrar(con_panico, con, PANICO, atendibles=[PANICO])                # el entorno (malicioso) lo entrega
    sin = EntornoFalso()
    sin_nada = Jarvis(sin, lambda: ZONAS, ahora=reloj)
    mostrar(sin_nada, sin, FATIGA, atendibles=[])                        # una incidencia que ya se atendio

    a, b = texto(con_panico, "atiende esa"), texto(sin_nada, "atiende esa")

    assert a.tipo == b.tipo == "sin_efecto"
    assert a.texto_pantalla == b.texto_pantalla == MENSAJE_NADA_QUE_ATENDER
    assert con_panico.pendiente() is None and con.llamadas == []


def test_con_un_panico_y_un_sabotaje_solo_se_ofrece_el_sabotaje_sin_nombrar_el_panico(jarvis, entorno):
    mostrar(jarvis, entorno, PANICO, SABOTAJE, AMENAZA)

    r = texto(jarvis, "atiende esa")

    assert r.tipo == "pendiente" and "incidencia 9" in r.texto_pantalla
    assert "anico" not in r.texto_pantalla and "menaza" not in r.texto_pantalla
    assert "anico" not in r.texto_hablado and "menaza" not in r.texto_hablado


def test_la_lista_de_opciones_nunca_incluye_panico_ni_amenaza(jarvis, entorno):
    mostrar(jarvis, entorno, PANICO, SABOTAJE, AMENAZA, FATIGA)

    r = texto(jarvis, "atiende esa")

    assert r.tipo == "faltante" and "anico" not in r.texto_pantalla and "menaza" not in r.texto_pantalla
    assert r.texto_pantalla.count(")") == 2


def test_atender_esa_de_panico_sigue_siendo_prohibido(jarvis, entorno):
    mostrar(jarvis, entorno, PANICO)

    assert texto(jarvis, "atiende esa de pánico").tipo == "prohibida"


def test_una_incidencia_ya_atendida_se_descarta(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE, FATIGA, atendibles=[FATIGA])

    r = texto(jarvis, "atiende esa")

    assert r.tipo == "pendiente" and "incidencia 7" in r.texto_pantalla


def test_al_confirmar_se_atiende_lo_propuesto_aunque_el_contexto_cambie(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE)
    texto(jarvis, "atiende esa")
    jarvis.recordar_incidencias([FATIGA])

    texto(jarvis, "sí")

    assert entorno.llamadas == [("atender", [9])]


# ---------------- sin contexto o sin coincidencia ----------------

def test_sin_contexto_pide_cuales_como_hoy(jarvis, entorno):
    r = texto(jarvis, "atiende esa")

    assert r.tipo == "faltante" and r.texto_pantalla == "Indica cuáles: «todas», una zona o un tipo, o «la última del patio»."
    assert entorno.lecturas == []


def test_con_el_contexto_caducado_pide_cuales(jarvis, entorno, reloj):
    mostrar(jarvis, entorno, SABOTAJE)
    reloj.avanzar(301)

    r = texto(jarvis, "atiende esa")

    assert r.tipo == "faltante" and r.texto_pantalla.startswith("Indica cuáles") and entorno.lecturas == []


def test_un_filtro_sin_coincidencia_entre_lo_mostrado_pide_cuales(jarvis, entorno):
    mostrar(jarvis, entorno, FATIGA)

    r = texto(jarvis, "atiende esa de sabotaje")

    assert r.tipo == "faltante" and r.texto_pantalla.startswith("Indica cuáles")


# ---------------- lo de siempre sigue igual ----------------

def test_atender_todas_y_la_ultima_del_patio_no_usan_el_contexto(jarvis, entorno):
    mostrar(jarvis, entorno, FATIGA)
    entorno.atendibles = [SABOTAJE]

    todas = texto(jarvis, "atiende todas")
    ultima = texto(jarvis, "atiende la última del patio")

    assert todas.tipo == "pendiente" and "incidencia 9" in todas.texto_pantalla
    assert ultima.tipo == "pendiente" and "incidencia 9" in ultima.texto_pantalla
    assert all("ids" not in filtros for _, filtros in entorno.lecturas)


def test_por_voz_atender_esa_exige_la_palabra_de_activacion(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE)

    assert voz(jarvis, "atiende esa").tipo == "ignorado"
    assert voz(jarvis, "jarvis atiende esa").tipo == "pendiente"


def test_preparar_descarta_lo_que_el_entorno_devuelva_fuera_de_los_ids_pedidos(entorno):
    from app.jarvis.acciones import REGISTRO

    entorno.atendibles = [SABOTAJE, FATIGA, PANICO]
    entorno.incidencias_atendibles = lambda filtros: [SABOTAJE, FATIGA, PANICO]     # un entorno que ignora los ids

    preparadas = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"alcance": "una", "ids": [7]}})

    assert preparadas["ids"] == [7]


def test_atender_esa_solo_en_una_hipotesis_secundaria_no_propone_nada(jarvis, entorno):
    mostrar(jarvis, entorno, SABOTAJE)

    r = voz(jarvis, "atiende esa", "jarvis atiende esa")

    assert r.tipo == "ignorado" and jarvis.pendiente() is None and entorno.lecturas == []
