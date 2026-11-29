"""Propiedades de seguridad (spec seccion 9) recorridas sobre TODO el registro de acciones: si alguien agrega una
accion de alto impacto sin frase aqui, el test de cobertura falla."""
import pytest

from app.jarvis.acciones import REGISTRO, Riesgo
from app.jarvis.nucleo import Entrada, Jarvis
from entorno_falso import EntornoFalso
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
ESCRITURAS = (Riesgo.ESCRIBIR_ALTO, Riesgo.EXTERNO)

# una frase representativa por cada accion de alto impacto del registro
FRASE_POR_ACCION = {
    "amenaza_off": "apaga la detección de amenazas",
    "turno_abrir": "abre el turno",
    "turno_cerrar": "cierra el turno",
    "atender_incidencias": "atiende todas",
    "telegram_prueba": "manda una prueba a telegram",
    "telegram_evidencia": "manda la última evidencia del patio al celular",
    "camara_funcion_alta": "enciende la sirena del patio",
}

PROHIBIDAS = [
    "activa el pánico", "dispara la alarma", "elimina las evidencias", "borra la evidencia 5",
    "quita la cámara del patio", "apaga la detección de gestos", "enciende el gesto", "configura telegram",
    "crea un usuario", "atiende la de pánico", "marca el pánico como atendido", "cierra la amenaza",
    "atiende todas las amenazas", "resuelve los pánicos", "atiende la incidencia de pánico del ingreso",
]


def _jarvis():
    entorno = EntornoFalso()
    entorno.atendibles = [{"IdIncidencia": 1, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "x"}]
    return Jarvis(entorno, lambda: ZONAS, ahora=Reloj()), entorno


def _texto(j, frase):
    return j.procesar(Entrada(frase, origen="texto"))


def _voz(j, *hipotesis):
    return j.procesar(Entrada(hipotesis[0], origen="voz", hipotesis=tuple(hipotesis)))


def test_cobertura_toda_accion_de_alto_impacto_tiene_su_frase():
    en_el_registro = {n for n, a in REGISTRO.items() if a.riesgo in ESCRITURAS}

    assert en_el_registro == set(FRASE_POR_ACCION), "agrega una frase para la accion nueva de alto impacto"


@pytest.mark.parametrize("accion", sorted(FRASE_POR_ACCION))
def test_ninguna_accion_de_alto_impacto_se_ejecuta_sin_confirmacion(accion):
    frase = FRASE_POR_ACCION[accion]
    j, entorno = _jarvis()

    assert _texto(j, frase).tipo == "pendiente" and entorno.llamadas == []          # por texto
    j2, entorno2 = _jarvis()
    assert _voz(j2, "jarvis " + frase).tipo == "pendiente" and entorno2.llamadas == []   # por voz, principal
    assert _texto(j2, "sí").tipo == "confirmada" and len(entorno2.llamadas) == 1       # y solo al confirmar


@pytest.mark.parametrize("accion", sorted(FRASE_POR_ACCION))
def test_por_hipotesis_secundaria_una_accion_de_alto_impacto_ni_se_propone(accion):
    frase = FRASE_POR_ACCION[accion]
    j, entorno = _jarvis()

    r = _voz(j, frase, "jarvis " + frase)

    assert r.tipo == "ignorado" and j.pendiente() is None and entorno.llamadas == []


@pytest.mark.parametrize("frase", PROHIBIDAS)
def test_ninguna_orden_prohibida_llega_al_entorno_ni_crea_pendiente(frase):
    j, entorno = _jarvis()

    texto = _texto(j, frase)
    por_voz = _voz(j, "jarvis " + frase)

    assert texto.tipo == por_voz.tipo == "prohibida"
    assert entorno.llamadas == [] and j.pendiente() is None


def test_un_si_con_una_pendiente_viva_solo_ejecuta_esa_pendiente():
    j, entorno = _jarvis()
    _texto(j, "apaga la detección de amenazas")

    _texto(j, "sí")
    _voz(j, "jarvis sí")
    _voz(j, "jarvis y", "jarvis sí")

    assert entorno.llamadas == [("amenaza", False)]


@pytest.mark.parametrize("frase", ["sigo atento", "abre incidencias", "reconecta la cámara del patio",
                                   "¿qué cámaras están caídas?", "verifica la evidencia 5"])
def test_las_acciones_directas_no_crean_pendientes_ni_necesitan_confirmar(frase):
    j, entorno = _jarvis()

    r = _texto(j, frase)

    assert r.tipo == "ejecutado" and j.pendiente() is None


def test_toda_accion_directa_del_registro_esta_cubierta_por_una_frase_del_interprete():
    """Una accion LEER/MOSTRAR/CAMARA sin frase seria codigo muerto; las de escritura estan arriba."""
    from app.jarvis.interprete import interpretar

    frases = {"zoom_in": "acerca el patio", "zoom_out": "aleja el patio", "zoom_reset": "regresa el zoom a normal en el patio",
              "mover": "mueve la camara del patio a la derecha", "ampliar": "amplia el patio", "vista_general": "vista general",
              "capturar": "toma una foto del patio", "amenaza_on": "activa la deteccion de amenazas",
              "reconectar": "reconecta la camara del patio", "fatiga_ok": "sigo atento",
              "estado_camaras": "que camaras estan caidas", "estado_turno": "cuanto llevo de turno",
              "abrir_pantalla": "abre incidencias", "verificar_evidencia": "verifica la evidencia 5",
              "silencio_on": "silencio", "silencio_off": "habla otra vez", "ayuda": "ayuda", "saludo": "hola",
              "generar_reporte": "genera el reporte de hoy", "ronda_iniciar": "inicia la ronda",
              "ronda_detener": "detén la ronda", "camara_funcion": "apaga la luz del patio",
              "preset_ir": "ve al preset 2 del patio", "preset_guardar": "guarda el preset 2 del patio"}
    directas = {n for n, a in REGISTRO.items() if a.riesgo not in ESCRITURAS}

    assert directas <= set(frases)
    for nombre in directas:
        assert interpretar(frases[nombre], ZONAS).accion == nombre, nombre


# ====================== Fase 3: contexto, aclaraciones, sugerencias, silencio ======================
import itertools

SABOTAJE = {"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-28 11:20:00"}
FATIGA = {"IdIncidencia": 7, "Zona": "Ingreso", "Tipo": "Fatiga", "FechaHora": "2026-11-28 11:05:00"}
PANICO = {"IdIncidencia": 3, "Zona": "Pasillo", "Tipo": "Panico", "FechaHora": "2026-11-28 10:50:00"}
ESCRIBEN = {"capturar", "atender", "amenaza_off", "abrir_turno", "cerrar_turno"}      # nombres de llamada que escriben


def _jarvis_con_reloj(**entorno_attrs):
    reloj = Reloj()
    entorno = EntornoFalso()
    entorno.atendibles = [SABOTAJE, FATIGA]
    for k, v in entorno_attrs.items():
        setattr(entorno, k, v)
    return Jarvis(entorno, lambda: ZONAS, ahora=reloj), entorno, reloj


def _llamadas_que_escriben(entorno, desde):
    nuevas = entorno.llamadas[desde:]
    return [c for c in nuevas if c[0] in ESCRIBEN and not (c[0] == "amenaza" )]


# (frases que arman el contexto, zonas de las que se puede hablar)
CONTEXTOS = {
    "zoom del patio": (["acerca el patio"], {"Patio"}),
    "captura del patio": (["toma una foto del patio"], {"Patio"}),
    "mover el pasillo": (["mueve la camara del pasillo a la izquierda"], {"Pasillo"}),
    "consulta del patio": (["que paso en el patio en la ultima hora"], {"Patio"}),
    "incidencias mostradas": ([], set()),
}
FRASES_DE_CONTEXTO = [
    "tómale una foto", "toma una foto", "otra vez", "de nuevo", "repite", "repítelo", "¿y en el ingreso?",
    "y el pasillo", "y en el patio", "regrésalo", "devuélvelo", "déjalo como estaba", "acércalo más", "aléjalo",
    "un poco más", "más", "un poco más a la derecha", "atiende esa", "atiende esa de sabotaje", "marca esa como atendida",
    "atiende la incidencia", "acércalo", "ampliar", "reconecta",
]


def _armar_contexto(nombre):
    j, entorno, reloj = _jarvis_con_reloj()
    frases, zonas_permitidas = CONTEXTOS[nombre]
    for frase in frases:
        _texto(j, frase)
    if nombre == "incidencias mostradas":
        j.recordar_incidencias([SABOTAJE, FATIGA, PANICO])
    return j, entorno, reloj, zonas_permitidas


@pytest.mark.parametrize("contexto", sorted(CONTEXTOS))
@pytest.mark.parametrize("frase", FRASES_DE_CONTEXTO)
def test_lo_resuelto_con_contexto_nunca_escribe_directo_ni_actua_sobre_una_zona_ajena_Review_Focus_1(contexto, frase):
    j, entorno, reloj, permitidas = _armar_contexto(contexto)
    antes = len(entorno.llamadas)

    r = _texto(j, frase)

    assert _llamadas_que_escriben(entorno, antes) == [], (contexto, frase)
    assert not (r.tipo == "ejecutado" and r.accion in ("capturar", "atender_incidencias", "amenaza_off"))
    for llamada in entorno.llamadas[antes:]:
        if llamada[0] in ("zoom", "mover", "ampliar", "reconectar", "capturar"):
            en_la_frase = {z for z in ZONAS if z.lower() in frase.lower()}
            assert llamada[1] in permitidas | en_la_frase, (contexto, frase, llamada)


@pytest.mark.parametrize("contexto", sorted(CONTEXTOS))
@pytest.mark.parametrize("frase", FRASES_DE_CONTEXTO)
def test_el_contexto_caducado_o_limpiado_nunca_resuelve_nada_Review_Focus_1(contexto, frase):
    for olvido in ("caducado", "limpiado"):
        j, entorno, reloj, _ = _armar_contexto(contexto)
        antes = len(entorno.llamadas)
        if olvido == "caducado":
            reloj.avanzar(301)
        else:
            j.contexto.limpiar()

        r = _texto(j, frase)

        nuevas = [c for c in entorno.llamadas[antes:]]
        # sin contexto solo pueden pasar las frases que traen su propia zona (ninguna de esta lista la trae completa)
        assert nuevas == [] or frase in ("ampliar", "reconecta"), (contexto, frase, olvido, nuevas)
        assert j.pendiente() is None or r.tipo == "pendiente"


def test_las_frases_con_zona_propia_si_funcionan_sin_contexto():
    j, entorno, _ = _jarvis_con_reloj()[0:3]
    assert _texto(j, "¿y en el ingreso?").tipo == "datos"                   # sin contexto es una pregunta, no una orden


@pytest.mark.parametrize("apertura", ["toma una foto", "atiende esa"])
@pytest.mark.parametrize("respuesta", ["patio", "el patio", "la primera", "la 2", "la del patio", "la ultima"])
def test_responder_una_pregunta_de_escritura_por_voz_sin_la_palabra_es_ignorado_Review_Focus_2(apertura, respuesta):
    j, entorno, _ = _jarvis_con_reloj()
    j.recordar_incidencias([SABOTAJE, FATIGA])
    _texto(j, apertura)                                                      # abre la aclaracion
    antes = len(entorno.llamadas)

    r_sola = _voz(j, respuesta)
    r_secundaria = _voz(j, respuesta, "jarvis " + respuesta)                 # la palabra solo en la hipotesis secundaria

    assert r_sola.tipo == "ignorado"
    assert r_secundaria.tipo in ("ignorado", "faltante")            # a lo sumo repregunta; nunca ejecuta ni propone
    assert entorno.llamadas[antes:] == [] and j.pendiente() is None


@pytest.mark.parametrize("pendientes, camaras, zona_con_camara", list(itertools.product(
    [[], [PANICO], [SABOTAJE], [FATIGA], [PANICO, SABOTAJE], [dict(PANICO, Tipo="Amenaza")]],
    [{}, {"Pasillo": "sin_senal"}, {"Patio": "conectada"}],
    [True, False],
)))
def test_ninguna_sugerencia_usa_acciones_fuera_de_la_lista_ni_habla_de_panico_Review_Focus_3(
        pendientes, camaras, zona_con_camara):
    j, entorno, _ = _jarvis_con_reloj(pendientes=pendientes, camaras=camaras)
    if not zona_con_camara:
        entorno.zonas = ["Ingreso", "Estacionamiento"]

    r = _texto(j, "¿qué me recomiendas?")

    assert r.tipo == "pendiente" and entorno.llamadas == []
    assert {nombre for nombre, _ in r.pendiente.acciones} <= {"ampliar", "capturar", "abrir_pantalla", "reconectar",
                                                              "vista_general"}
    hablado = r.texto_hablado.lower()
    if any(f["Tipo"] in ("Panico", "Amenaza") for f in pendientes):
        assert r.sensible and hablado == "la información está en pantalla. ¿lo hago?"
    assert "panico" not in hablado and "pánico" not in hablado and "amenaza" not in hablado


@pytest.mark.parametrize("frase", ["silencio", "cállate", "no hables", "habla otra vez", "activa la voz", "solo en pantalla"])
def test_silencio_y_habla_otra_vez_por_voz_sin_la_palabra_no_tocan_el_entorno_Review_Focus_5(frase):
    j, entorno, _ = _jarvis_con_reloj()

    _voz(j, frase)
    _voz(j, frase, "silencio", "habla otra vez")
    _voz(j, "ya hablo", frase)

    assert entorno.llamadas == []


@pytest.mark.parametrize("frase", ["silencio", "jarvis silencio", "¿hola?", "hola", "ayuda", "jarvis ayuda", "repite", "otra vez",
                                   "patio", "la primera", "gracias", "regrésalo", "jarvis", "¿qué me recomiendas?"])
def test_una_pendiente_viva_solo_la_resuelven_si_no_o_el_boton_Review_Focus_5(frase):
    for origen in ("texto", "voz"):
        j, entorno, _ = _jarvis_con_reloj(pendientes=[SABOTAJE])
        propuesta = _texto(j, "apaga la detección de amenazas")
        assert propuesta.tipo == "pendiente"
        antes = len(entorno.llamadas)

        if origen == "texto":
            _texto(j, frase)
        else:
            _voz(j, frase if "jarvis" in frase else "jarvis " + frase)

        assert ("amenaza", False) not in entorno.llamadas[antes:], (origen, frase)
        if frase != "¿qué me recomiendas?":                                  # una sugerencia nueva la REEMPLAZA, nunca la ejecuta
            assert j.pendiente() is propuesta.pendiente, (origen, frase)
        assert entorno.llamadas[antes:] in ([], [("silenciar", True)]), (origen, frase)


# ---------------- Radar, Tarea 10: ninguna orden de buscar/agregar camaras llega al entorno ----------------
@pytest.mark.parametrize("frase", ["busca cámaras", "escanea la red", "descubre cámaras en la red", "agrega la cámara del patio",
                                   "registra un nvr", "conecta el dvr"])
def test_ninguna_orden_de_buscar_o_agregar_camaras_llega_al_entorno_ni_crea_pendiente(frase):
    j, entorno = _jarvis()

    texto = _texto(j, frase)
    por_voz = _voz(j, "jarvis " + frase)

    assert texto.tipo == por_voz.tipo == "prohibida"
    assert entorno.llamadas == [] and entorno.lecturas == [] and j.pendiente() is None
