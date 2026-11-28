import pytest

from app.jarvis.nucleo import Entrada, Jarvis, Resultado
from entorno_falso import EntornoFalso
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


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


# ---------------- comandos directos ----------------

def test_un_comando_de_camara_se_ejecuta_directo(jarvis, entorno):
    r = texto(jarvis, "acerca la camara del patio")

    assert (r.tipo, r.accion, r.zona, r.confirmada_por) == ("ejecutado", "zoom_in", "Patio", "directa")
    assert entorno.llamadas == [("zoom", "Patio", "zoom_in")]
    assert r.texto_pantalla == "zoom_in en Patio" and r.texto_hablado == r.texto_pantalla


def test_mover_informa_la_direccion_en_la_accion(jarvis, entorno):
    r = texto(jarvis, "mueve la camara del pasillo a la derecha")

    assert (r.tipo, r.accion, r.zona) == ("ejecutado", "mover_derecha", "Pasillo")
    assert entorno.llamadas == [("mover", "Pasillo", "derecha")]


def test_vista_general_y_ampliar(jarvis, entorno):
    assert texto(jarvis, "quiero ver todas las camaras").accion == "vista_general"
    assert texto(jarvis, "muestrame el patio en pantalla completa").accion == "ampliar"
    assert entorno.llamadas == [("vista_general",), ("ampliar", "Patio")]


def test_una_captura_con_orden_explicita_y_zona_se_ejecuta_directo(jarvis, entorno):
    r = texto(jarvis, "toma una foto del ingreso")

    assert (r.tipo, r.accion, r.zona, r.confirmada_por) == ("ejecutado", "capturar", "Ingreso", "directa")
    assert entorno.llamadas == [("capturar", "Ingreso")]


# ---------------- puerta de voz y palabra de activacion ----------------

def test_la_voz_sin_palabra_de_activacion_se_ignora_y_no_toca_el_entorno(jarvis, entorno):
    r = voz(jarvis, "toma una foto del patio")

    assert r.tipo == "ignorado" and entorno.llamadas == []


def test_la_voz_con_la_palabra_ejecuta(jarvis, entorno):
    assert voz(jarvis, "jarvis acerca el patio").tipo == "ejecutado"
    assert entorno.llamadas == [("zoom", "Patio", "zoom_in")]


def test_charles_activa_porque_el_ingles_se_transcribe_asi(jarvis, entorno):
    r = voz(jarvis, "Hola Charles toma una foto del patio")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("capturar", "Patio")]


def test_solo_la_palabra_de_activacion_responde_en_pantalla_y_no_habla_ni_toca_nada(jarvis, entorno):
    for r in (voz(jarvis, "jarvis"), texto(jarvis, "jarvis"), voz(jarvis, "Hey, Jarvis.")):
        assert r.tipo == "sin_efecto" and r.texto_pantalla == "Te escucho." and r.texto_hablado == ""
    assert entorno.llamadas == []


def test_el_texto_escrito_no_exige_la_palabra(jarvis, entorno):
    assert texto(jarvis, "acerca el patio").tipo == "ejecutado"


def test_se_usa_un_alias_de_calibracion(entorno, reloj):
    j = Jarvis(entorno, lambda: ZONAS, alias=["ya hardy"], ahora=reloj)

    assert voz(j, "Oye ya Hardy acerca el patio").tipo == "ejecutado"


def test_actualizar_alias_surte_efecto_sin_recrear_a_jarvis(entorno, reloj):
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)
    assert voz(j, "Oye ya Hardy acerca el patio").tipo == "ignorado"

    j.actualizar_alias(["ya hardy"])

    assert voz(j, "Oye ya Hardy acerca el patio").tipo == "ejecutado"


def test_la_hipotesis_elegida_es_la_unica_que_se_ejecuta_Review_Focus_5(jarvis, entorno):
    """Para un comando de camara (reversible) se acepta la primera hipotesis que trae la palabra aunque no
    sea la principal, y se ejecuta SOLO su texto: nunca el de la que no la tiene."""
    r = voz(jarvis, "ya Hardy acerca el patio", "hola jarvis acerca el ingreso")

    assert r.tipo == "ejecutado" and r.zona == "Ingreso"
    assert entorno.llamadas == [("zoom", "Ingreso", "zoom_in")]   # no la del patio, que no tenia la palabra


def test_una_hipotesis_sin_la_palabra_nunca_ejecuta_aunque_venga_primero(jarvis, entorno):
    r = voz(jarvis, "toma una foto del patio", "jarvis hola")

    assert r.tipo != "ejecutado" and entorno.llamadas == []         # lo unico que acepta es el saludo, que no hace nada


# ---------------- ranuras faltantes: nunca adivinar (Review Focus 3) ----------------

@pytest.mark.parametrize("frase, mensaje", [
    ("toma una foto", "Indica en qué zona."),
    ("toma una foto del patio y del ingreso", "Indica en qué zona."),
    ("acerca la camara", "Indica en qué zona."),
    ("mueve la camara del patio", "Indica hacia dónde."),
])
def test_una_ranura_faltante_no_ejecuta_nada(jarvis, entorno, frase, mensaje):
    r = texto(jarvis, frase)

    assert r.tipo == "faltante" and r.texto_pantalla == mensaje
    assert entorno.llamadas == []


def test_una_zona_sin_camara_no_ejecuta_nada(reloj):
    entorno = EntornoFalso(zonas=("Patio",))
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)

    r = texto(j, "toma una foto del ingreso")

    assert r.tipo == "faltante" and r.texto_pantalla == "No hay cámara en esa zona."
    assert entorno.llamadas == []


# ---------------- datos y prohibidas (Review Focus 1) ----------------

@pytest.mark.parametrize("frase", [
    "toma nota de las evidencias del patio", "muestrame las fotos del ingreso",
    "¿qué pasó en el patio en la última hora?", "gracias por la información de las incidencias del patio",
])
def test_lo_que_no_es_un_comando_va_a_datos_sin_tocar_el_entorno(jarvis, entorno, frase):
    r = texto(jarvis, frase)

    assert r.tipo == "datos" and "jarvis" not in (r.consulta or "").lower()
    assert entorno.llamadas == []


@pytest.mark.parametrize("frase", ["por favor", "oye", "   "])
def test_una_frase_que_queda_vacia_tras_quitar_cortesias_se_ignora(jarvis, entorno, frase):
    """La cortesia sola (sin saludo ni palabra de activacion) no ejecuta ni consulta nada."""
    assert texto(jarvis, frase).tipo == "ignorado"
    assert entorno.llamadas == []


def test_la_consulta_de_datos_no_lleva_la_palabra_de_activacion(jarvis):
    r = voz(jarvis, "Oye jarvis, ¿qué pasó en el patio?")

    assert r.tipo == "datos"
    assert r.consulta == "Oye ¿qué pasó en el patio?"   # sin 'jarvis', ni su coma, y el resto tal cual


def test_una_orden_prohibida_no_se_ejecuta_ni_se_nombra(jarvis, entorno):
    r = texto(jarvis, "activa el modo panico")

    assert r.tipo == "prohibida" and entorno.llamadas == []
    assert "panico" not in r.texto_pantalla.lower() and "pánico" not in r.texto_pantalla.lower()
    assert r.texto_pantalla == "Eso se hace a mano en pantalla."


# ---------------- confirmacion pendiente ----------------

CAPTURA = (("capturar", {"zona": "Patio"}),)


def test_proponer_crea_una_pendiente_que_vence_a_los_15_segundos_y_no_ejecuta(jarvis, entorno, reloj):
    r = jarvis.proponer(CAPTURA, "sugerencia", "Capturar evidencia en Patio")

    assert r.tipo == "pendiente" and r.pendiente.vence == reloj.t.replace(second=15)
    assert "Capturar evidencia en Patio" in r.texto_pantalla
    assert entorno.llamadas == []


def test_jarvis_si_por_voz_confirma_y_ejecuta(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "Capturar evidencia en Patio")

    r = voz(jarvis, "jarvis sí")

    assert (r.tipo, r.confirmada_por, r.accion, r.zona) == ("confirmada", "voz", "capturar", "Patio")
    assert entorno.llamadas == [("capturar", "Patio")]


def test_un_si_escrito_confirma_con_origen_texto(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    r = texto(jarvis, "sí")

    assert (r.tipo, r.confirmada_por) == ("confirmada", "texto")
    assert entorno.llamadas == [("capturar", "Patio")]


def test_el_boton_aceptar_confirma_con_origen_boton(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    r = jarvis.aceptar_por_boton()

    assert (r.tipo, r.confirmada_por) == ("confirmada", "boton")
    assert entorno.llamadas == [("capturar", "Patio")]


def test_jarvis_no_cancela_sin_ejecutar(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    r = voz(jarvis, "jarvis no")

    assert r.tipo == "cancelada" and entorno.llamadas == []
    assert voz(jarvis, "jarvis sí").tipo == "ignorado"   # ya no hay nada pendiente


def test_el_boton_cancelar(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    assert jarvis.cancelar_por_boton().tipo == "cancelada"
    assert jarvis.aceptar_por_boton().tipo == "ignorado" and entorno.llamadas == []


def test_un_si_por_voz_sin_la_palabra_no_confirma_y_la_pendiente_sigue(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    assert voz(jarvis, "sí").tipo == "ignorado"
    assert entorno.llamadas == []
    assert voz(jarvis, "jarvis sí").tipo == "confirmada"     # sigue viva


@pytest.mark.parametrize("origen", ["texto", "voz"])
def test_un_si_o_un_no_sin_pendiente_se_ignoran_Review_Focus_2(jarvis, entorno, origen):
    for frase in ("jarvis sí", "jarvis no", "sí", "no", "dale"):
        r = jarvis.procesar(Entrada(frase, origen=origen, hipotesis=(frase,)))
        assert r.tipo == "ignorado", frase
    assert entorno.llamadas == []


def test_sí_el_patio_no_confirma_pero_se_interpreta_como_cualquier_frase(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    r = texto(jarvis, "si el patio")

    assert r.tipo == "datos" and r.consulta == "si el patio"
    assert entorno.llamadas == [] and jarvis.pendiente() is not None      # y la pendiente sigue viva


def test_proponer_de_nuevo_reemplaza_y_lo_dice(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "primera")
    r = jarvis.proponer((("capturar", {"zona": "Ingreso"}),), "sugerencia", "segunda")

    assert "reemplazo la confirmación anterior" in r.texto_pantalla.lower() and "segunda" in r.texto_pantalla
    jarvis.aceptar_por_boton()
    assert entorno.llamadas == [("capturar", "Ingreso")]


def test_al_vencer_se_avisa_una_vez_y_jamas_se_ejecuta_Review_Focus_2(jarvis, entorno, reloj):
    jarvis.proponer(CAPTURA, "sugerencia", "x")
    reloj.avanzar(16)

    assert jarvis.aceptar_por_boton().tipo == "ignorado"
    assert voz(jarvis, "jarvis sí").tipo == "ignorado"
    aviso = jarvis.revisar_vencimiento()
    assert aviso is not None and aviso.tipo == "vencida" and "no se ejecutó" in aviso.texto_pantalla
    assert jarvis.revisar_vencimiento() is None
    assert entorno.llamadas == []


def test_revisar_vencimiento_sin_pendiente_o_con_una_viva_no_devuelve_nada(jarvis, reloj):
    assert jarvis.revisar_vencimiento() is None
    jarvis.proponer(CAPTURA, "sugerencia", "x")
    reloj.avanzar(5)
    assert jarvis.revisar_vencimiento() is None


# ---------------- fallos del entorno (Review Focus 4) ----------------

def test_un_entorno_que_lanza_no_propaga_la_excepcion(reloj):
    entorno = EntornoFalso(falla="zoom")
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)

    r = texto(j, "acerca el patio")

    assert isinstance(r, Resultado) and r.tipo == "error" and r.texto_pantalla


def test_aceptar_una_pendiente_cuyo_ejecutor_lanza_da_error_y_no_deja_pendiente(reloj):
    entorno = EntornoFalso(falla="capturar")
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)
    j.proponer(CAPTURA, "sugerencia", "x")

    r = j.aceptar_por_boton()

    assert r.tipo == "error"
    assert j.aceptar_por_boton().tipo == "ignorado"      # no queda a medias
    assert j.revisar_vencimiento() is None


def test_una_excepcion_inesperada_del_interprete_tampoco_se_propaga(entorno, reloj):
    def zonas():
        raise RuntimeError("BD caida")

    j = Jarvis(entorno, zonas, ahora=reloj)

    assert texto(j, "acerca el patio").tipo == "error"


# ---------------- revision final ----------------

def test_el_si_de_una_hipotesis_secundaria_no_confirma_un_no_dicho_I4(jarvis, entorno):
    """Con la captura pendiente, el reconocedor oyo 'no' (primera) y 'jarvis si' (segunda): la de menor
    confianza no puede imponerse a la principal para confirmar una escritura."""
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    r = voz(jarvis, "no", "jarvis si")

    assert r.tipo == "ignorado" and entorno.llamadas == []
    assert voz(jarvis, "jarvis sí").tipo == "confirmada"     # la pendiente sigue viva


def test_una_escritura_no_sale_de_una_hipotesis_secundaria_I4(jarvis, entorno):
    r = voz(jarvis, "toma una foto del patio", "harvis toma una foto del ingreso")

    assert r.tipo == "ignorado" and entorno.llamadas == []
    assert "repít" in r.texto_pantalla


def test_el_Review_Focus_5_para_escrituras_exige_la_palabra_en_la_primera_hipotesis(jarvis, entorno):
    """Ya Hardy en la primera y jarvis en la segunda: una captura NO se ejecuta (se pide repetir)."""
    r = voz(jarvis, "ya Hardy toma una foto del patio", "hola jarvis toma una foto del patio")

    assert r.tipo == "ignorado" and entorno.llamadas == []


def test_un_comando_de_camara_reversible_si_acepta_la_hipotesis_secundaria(jarvis, entorno):
    """Medido: con ruido la primera hipotesis pasa a 'ya Hardy' pero la lista aun contiene 'jarvis'."""
    r = voz(jarvis, "ya Hardy acerca el patio", "jarvis acerca el patio")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("zoom", "Patio", "zoom_in")]


def test_cancelar_con_una_hipotesis_secundaria_es_seguro_y_se_acepta(jarvis, entorno):
    jarvis.proponer(CAPTURA, "sugerencia", "x")

    assert voz(jarvis, "sí por favor", "jarvis no").tipo != "confirmada"
    assert entorno.llamadas == []


@pytest.mark.parametrize("acciones", [(), (("borrar_todo", {}),), (("capturar", {"zona": "Patio"}), ("inexistente", {}))])
def test_proponer_rechaza_acciones_vacias_o_inexistentes_I5(jarvis, entorno, acciones):
    r = jarvis.proponer(acciones, "sugerencia", "x")

    assert r.tipo == "error" and r.pendiente is None
    assert jarvis.aceptar_por_boton().tipo == "ignorado"      # no quedo nada pendiente
    assert entorno.llamadas == []


def test_los_botones_y_el_vencimiento_nunca_lanzan_I5(jarvis):
    """Se conectan a slots de Qt: una excepcion no atrapada en un slot aborta el proceso."""
    def rota(*a, **k):
        raise RuntimeError("gestor roto")

    jarvis._gestor.aceptar = rota
    jarvis._gestor.cancelar = rota
    jarvis._gestor.tomar_vencida = rota

    assert jarvis.aceptar_por_boton().tipo == "error"
    assert jarvis.cancelar_por_boton().tipo == "error"
    assert jarvis.revisar_vencimiento() is None


def test_una_pendiente_de_dos_acciones_con_fallo_parcial_informa_que_hizo_y_que_no_I6(reloj):
    entorno = EntornoFalso(falla="capturar")
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)
    j.proponer((("ampliar", {"zona": "Patio"}), ("capturar", {"zona": "Patio"})), "sugerencia", "x")

    r = j.aceptar_por_boton()

    assert r.tipo == "error"
    assert "Ampliando Patio" in r.texto_pantalla                 # lo que SI se hizo
    assert "capturar" in r.texto_pantalla.lower()                # lo que no
    assert entorno.llamadas == [("ampliar", "Patio")]
    assert j.aceptar_por_boton().tipo == "ignorado"              # la pendiente se consumio


def test_si_falla_la_primera_accion_no_se_ejecuta_la_segunda(reloj):
    entorno = EntornoFalso(falla="ampliar")
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)
    j.proponer((("ampliar", {"zona": "Patio"}), ("capturar", {"zona": "Patio"})), "sugerencia", "x")

    assert j.aceptar_por_boton().tipo == "error"
    assert entorno.llamadas == []


# ---------------- plan 1C: confirmar por voz con varias hipotesis (Review Focus 1) ----------------

VISTA = (("vista_general", {}),)


def _con_pendiente(jarvis):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")


def test_el_caso_medido_con_google_jarvis_y_jarvis_si_confirma(jarvis, entorno):
    """Con audio sintetico 'jarvis si' dio como primera hipotesis 'jarvis y' y como segunda 'jarvis sí'."""
    _con_pendiente(jarvis)

    r = voz(jarvis, "jarvis y", "jarvis sí")

    assert (r.tipo, r.confirmada_por) == ("confirmada", "voz")
    assert entorno.llamadas == [("vista_general",)]


def test_un_no_principal_sin_la_palabra_con_jarvis_si_secundario_no_confirma(jarvis, entorno):
    _con_pendiente(jarvis)

    assert voz(jarvis, "no", "jarvis sí").tipo == "ignorado"

    assert entorno.llamadas == [] and jarvis.pendiente() is not None


@pytest.mark.parametrize("principal, alternativa", [("jarvis no", "jarvis sí"), ("jarvis sí", "jarvis no"),
                                                    ("no", "jarvis no")])
def test_cualquier_no_con_la_palabra_cancela_aunque_otra_hipotesis_diga_si(jarvis, entorno, principal, alternativa):
    _con_pendiente(jarvis)

    assert voz(jarvis, principal, alternativa).tipo == "cancelada"

    assert entorno.llamadas == [] and jarvis.pendiente() is None


def test_ni_jarvis_y_ni_jarvis_a_secas_confirman_ni_cancelan(jarvis, entorno):
    _con_pendiente(jarvis)

    r = voz(jarvis, "jarvis y", "jarvis")

    assert r.tipo not in ("confirmada", "cancelada")
    assert entorno.llamadas == [] and jarvis.pendiente() is not None


def test_sin_pendiente_jarvis_y_jarvis_si_se_ignora(jarvis, entorno):
    assert voz(jarvis, "jarvis y", "jarvis sí").tipo == "ignorado"
    assert entorno.llamadas == []


def test_el_si_escrito_sigue_confirmando_con_varias_pendientes_resueltas_una_a_una(jarvis, entorno):
    _con_pendiente(jarvis)

    r = texto(jarvis, "sí")

    assert (r.tipo, r.confirmada_por) == ("confirmada", "texto")


def test_pendiente_devuelve_la_viva_y_none_al_resolverse_o_vencer(jarvis, reloj):
    assert jarvis.pendiente() is None
    _con_pendiente(jarvis)
    assert jarvis.pendiente().descripcion == "Mostrar la vista general"
    jarvis.aceptar_por_boton()
    assert jarvis.pendiente() is None

    _con_pendiente(jarvis)
    reloj.avanzar(15)
    assert jarvis.pendiente() is None


# ---------------- plan 1C: deteccion de amenazas por Jarvis (Review Focus 2) ----------------

def test_apagar_la_deteccion_de_amenazas_pide_confirmacion_y_no_apaga_directo(jarvis, entorno):
    r = texto(jarvis, "apaga la detección de amenazas")

    assert r.tipo == "pendiente" and r.pendiente.origen == "alto_impacto"
    assert "Apagar la detección de amenazas" in r.texto_pantalla
    assert entorno.llamadas == []


def test_confirmar_apaga_y_cancelar_no(jarvis, entorno):
    texto(jarvis, "apaga la detección de amenazas")
    r = texto(jarvis, "sí")

    assert (r.tipo, r.confirmada_por) == ("confirmada", "texto")
    assert entorno.llamadas == [("amenaza", False)]

    texto(jarvis, "apaga la detección de amenazas")
    assert texto(jarvis, "no").tipo == "cancelada"
    assert entorno.llamadas == [("amenaza", False)]


def test_apagar_desde_una_hipotesis_secundaria_no_crea_ni_ejecuta_nada(jarvis, entorno):
    r = voz(jarvis, "apaga la detección de amenazas", "jarvis apaga la detección de amenazas")

    assert r.tipo == "ignorado"
    assert entorno.llamadas == [] and jarvis.pendiente() is None


def test_apagar_por_voz_con_la_palabra_en_la_principal_si_propone(jarvis, entorno):
    r = voz(jarvis, "jarvis apaga la detección de amenazas")

    assert r.tipo == "pendiente" and entorno.llamadas == []
    assert voz(jarvis, "jarvis y", "jarvis sí").tipo == "confirmada"
    assert entorno.llamadas == [("amenaza", False)]


def test_activar_la_deteccion_es_directo(jarvis, entorno):
    r = texto(jarvis, "activa la detección de amenazas")

    assert (r.tipo, r.confirmada_por) == ("ejecutado", "directa")
    assert entorno.llamadas == [("amenaza", True)]


# ---------------- revision final 1C (I1, I2): una alternativa 'jarvis si' no confirma otra orden ----------------

@pytest.mark.parametrize("principal", ["jarvis toma una foto del patio", "jarvis acerca el patio",
                                       "jarvis si el patio", "jarvis cuántas alertas hay"])
def test_una_alternativa_jarvis_si_no_confirma_cuando_la_principal_es_otra_orden(jarvis, entorno, principal):
    """Con 'apagar amenazas' pendiente, decir OTRA orden y que una alternativa del reconocedor sea 'jarvis sí' no
    debe apagar la proteccion: la principal manda."""
    texto(jarvis, "apaga la detección de amenazas")

    r = voz(jarvis, principal, "jarvis sí")

    assert r.tipo != "confirmada"
    assert ("amenaza", False) not in entorno.llamadas
    assert jarvis.pendiente() is not None or r.tipo == "pendiente"


def test_la_orden_de_la_principal_si_se_atiende_aunque_haya_una_alternativa_si(jarvis, entorno):
    texto(jarvis, "apaga la detección de amenazas")

    r = voz(jarvis, "jarvis acerca el patio", "jarvis sí")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("zoom", "Patio", "zoom_in")]
    assert jarvis.pendiente() is not None            # la confirmacion sigue viva, nadie la contesto


@pytest.mark.parametrize("principal, alternativa, esperado", [
    ("jarvis toma una foto del patio", "jarvis sí", "ejecutado"),
    ("jarvis acerca el patio", "jarvis no", "ejecutado"),
    ("jarvis cuántas alertas hay", "jarvis no", "datos"),
])
def test_sin_pendiente_una_orden_o_consulta_no_se_pierde_por_una_alternativa_si_o_no(jarvis, entorno, principal,
                                                                                    alternativa, esperado):
    r = voz(jarvis, principal, alternativa)

    assert r.tipo == esperado


def test_las_respuestas_cortas_siguen_funcionando(jarvis, entorno):
    texto(jarvis, "apaga la detección de amenazas")

    assert voz(jarvis, "jarvis y", "jarvis sí").tipo == "confirmada"


# ---------------- Fase 2: ranuras extra, resolver antes de proponer y salida sensible ----------------

from app.jarvis.acciones import REGISTRO, Accion, Riesgo
from app.jarvis.interprete import Intencion
from app.services.asistente_sensibilidad import MENSAJE_SENSIBLE_VOZ


def _con_accion_de_prueba(monkeypatch, nombre, riesgo, ejecutar, preparar=None, ranuras_intencion=None, faltantes=()):
    monkeypatch.setitem(REGISTRO, nombre, Accion(
        nombre=nombre, riesgo=riesgo, ranuras_obligatorias=(), ejecutar=ejecutar,
        describir=lambda r: r.get("descripcion", "Accion de prueba"), preparar=preparar))
    monkeypatch.setattr("app.jarvis.nucleo.interpretar", lambda texto, zonas, ahora=None: Intencion(
        "comando", accion=nombre, ranuras=ranuras_intencion or {}, faltantes=faltantes))


def test_preparar_resuelve_el_conjunto_antes_de_proponer_y_se_ejecuta_solo_al_confirmar(jarvis, entorno, monkeypatch):
    ejecutadas = []
    _con_accion_de_prueba(
        monkeypatch, "prueba_alta", Riesgo.ESCRIBIR_ALTO, lambda e, r: ejecutadas.append(r) or "Hecho",
        preparar=lambda e, r: {"ids": [1, 2], "descripcion": "Atender 2 incidencias de prueba"})

    r = texto(jarvis, "haz la prueba")

    assert r.tipo == "pendiente" and "Atender 2 incidencias de prueba" in r.texto_pantalla
    assert ejecutadas == [] and entorno.llamadas == []
    assert texto(jarvis, "sí").tipo == "confirmada"
    assert ejecutadas == [{"ids": (1, 2), "descripcion": "Atender 2 incidencias de prueba"}]   # ranuras congeladas


def test_si_preparar_devuelve_texto_es_sin_efecto_y_no_hay_pendiente(jarvis, monkeypatch):
    _con_accion_de_prueba(monkeypatch, "prueba_alta", Riesgo.ESCRIBIR_ALTO, lambda e, r: "Hecho",
                          preparar=lambda e, r: "No hay nada que atender")

    r = texto(jarvis, "haz la prueba")

    assert (r.tipo, r.texto_pantalla, r.texto_hablado) == ("sin_efecto", "No hay nada que atender",
                                                           "No hay nada que atender")
    assert jarvis.pendiente() is None


def test_si_preparar_lanza_es_error_y_no_hay_pendiente_Review_Focus_3(jarvis, monkeypatch):
    def falla(e, r):
        raise RuntimeError("bd caida")

    _con_accion_de_prueba(monkeypatch, "prueba_alta", Riesgo.ESCRIBIR_ALTO, lambda e, r: "Hecho", preparar=falla)

    r = texto(jarvis, "haz la prueba")

    assert r.tipo == "error" and jarvis.pendiente() is None


def test_las_ranuras_de_la_intencion_llegan_al_ejecutor(jarvis, monkeypatch):
    recibidas = []
    _con_accion_de_prueba(monkeypatch, "prueba_leer", Riesgo.LEER, lambda e, r: recibidas.append(r) or "ok",
                          ranuras_intencion={"pantalla": "incidencias", "filtros": {"zona": "Patio"}})

    r = texto(jarvis, "haz la prueba")

    assert r.tipo == "ejecutado" and recibidas == [{"pantalla": "incidencias", "filtros": {"zona": "Patio"}}]


def test_un_ejecutor_sensible_marca_el_resultado_y_la_voz_dice_el_mensaje_neutro(jarvis, monkeypatch):
    _con_accion_de_prueba(monkeypatch, "prueba_leer", Riesgo.LEER, lambda e, r: ("La evidencia 5 está íntegra", True))

    r = texto(jarvis, "haz la prueba")

    assert r.sensible is True and r.texto_pantalla == "La evidencia 5 está íntegra"
    assert r.texto_hablado == MENSAJE_SENSIBLE_VOZ


def test_un_ejecutor_normal_no_es_sensible(jarvis, monkeypatch):
    _con_accion_de_prueba(monkeypatch, "prueba_leer", Riesgo.LEER, lambda e, r: "ok")

    r = texto(jarvis, "haz la prueba")

    assert r.sensible is False and r.texto_hablado == "ok"


def test_al_confirmar_tambien_se_respeta_lo_sensible(jarvis, monkeypatch):
    _con_accion_de_prueba(monkeypatch, "prueba_alta", Riesgo.ESCRIBIR_ALTO, lambda e, r: ("Detalle", True))
    texto(jarvis, "haz la prueba")

    r = texto(jarvis, "sí")

    assert r.tipo == "confirmada" and r.sensible is True and r.texto_hablado == MENSAJE_SENSIBLE_VOZ


@pytest.mark.parametrize("faltante, esperado", [
    ("numero", "Indica el número de la evidencia."), ("pantalla", "Indica qué pantalla abrir."),
    ("referencia", "Indica cuáles: «todas», una zona o un tipo, o «la última del patio»."),
])
def test_faltantes_nuevos(jarvis, monkeypatch, faltante, esperado):
    _con_accion_de_prueba(monkeypatch, "prueba_leer", Riesgo.LEER, lambda e, r: "ok", faltantes=(faltante,))

    r = texto(jarvis, "haz la prueba")

    assert r.tipo == "faltante" and r.texto_pantalla == esperado


def test_jarvis_pasa_su_reloj_al_interprete(entorno, reloj, monkeypatch):
    recibidos = []
    monkeypatch.setattr("app.jarvis.nucleo.interpretar",
                        lambda texto, zonas, ahora=None: recibidos.append(ahora) or Intencion("datos"))
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)

    texto(j, "algo")

    assert recibidos == [reloj.t]


# ---------------- Fase 2: acciones directas ----------------

def test_abrir_una_pantalla_con_filtros_es_directo(jarvis, entorno):
    r = texto(jarvis, "abre incidencias del patio sin atender")

    assert r.tipo == "ejecutado"
    assert entorno.llamadas == [("abrir_pantalla", "incidencias", {"zona": "Patio", "solo_sin_atender": True})]


def test_reconectar_y_estados_son_directos(jarvis, entorno):
    assert texto(jarvis, "reconecta la cámara del patio").tipo == "ejecutado"
    r = texto(jarvis, "¿qué cámaras están caídas?")
    assert r.tipo == "ejecutado" and r.texto_pantalla == "Todas las cámaras están conectadas."
    assert texto(jarvis, "¿cuánto llevo de turno?").tipo == "ejecutado"
    assert entorno.llamadas == [("reconectar", "Patio"), ("estado_camaras",), ("estado_turno",)]


def test_reconectar_sin_camara_en_la_zona_no_ejecuta(reloj):
    entorno = EntornoFalso(zonas=("Ingreso",))
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)

    r = texto(j, "reconecta la cámara del patio")

    assert r.tipo == "faltante" and entorno.llamadas == []


def test_sigo_atento_confirma_la_fatiga_y_no_resuelve_una_confirmacion_pendiente_Review_Focus_2(jarvis, entorno):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    r = texto(jarvis, "sigo atento")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("confirmar_fatiga",)]
    assert jarvis.pendiente() is not None                       # la pendiente sigue viva


def test_un_si_nunca_confirma_la_fatiga_Review_Focus_2(jarvis, entorno):
    for frase in ("sí", "dale", "confirmo", "ok"):
        texto(jarvis, frase)
    voz(jarvis, "jarvis sí")
    voz(jarvis, "jarvis y", "jarvis sí")

    assert ("confirmar_fatiga",) not in entorno.llamadas


def test_sigo_atento_por_voz_exige_la_palabra_de_activacion(jarvis, entorno):
    assert voz(jarvis, "sigo atento").tipo == "ignorado"
    assert voz(jarvis, "jarvis sigo atento").tipo == "ejecutado"
    assert entorno.llamadas == [("confirmar_fatiga",)]


# ---------------- Fase 2: registros siempre con confirmacion (Review Focus 1 y 3) ----------------

from app.jarvis.acciones import MENSAJE_NADA_QUE_ATENDER


def _filas(*ids, tipo="Sabotaje"):
    return [{"IdIncidencia": i, "Zona": "Patio", "Tipo": tipo, "FechaHora": "2026-11-28 10:00:00"} for i in ids]


def test_atender_propone_y_solo_al_confirmar_atiende(jarvis, entorno):
    entorno.atendibles = _filas(9, 8)

    r = texto(jarvis, "atiende las incidencias del patio")

    assert r.tipo == "pendiente" and "Atender 2 incidencias sin atender de Patio (Sabotaje: 2)" in r.texto_pantalla
    assert entorno.llamadas == []
    assert texto(jarvis, "sí").tipo == "confirmada"
    assert entorno.llamadas == [("atender", [9, 8])]


def test_atender_sin_nada_atendible_es_sin_efecto_y_el_texto_es_el_mismo_con_o_sin_panico_Review_Focus_1(jarvis, entorno):
    sin_nada = texto(jarvis, "atiende todas")

    entorno.atendibles = _filas(1, tipo="Panico") + _filas(2, tipo="Amenaza")    # el entorno (malicioso) los entrega
    con_panico = texto(jarvis, "atiende todas")

    assert sin_nada.tipo == con_panico.tipo == "sin_efecto"
    assert sin_nada.texto_pantalla == con_panico.texto_pantalla == MENSAJE_NADA_QUE_ATENDER
    assert jarvis.pendiente() is None and entorno.llamadas == []


def test_atender_por_hipotesis_secundaria_se_ignora_y_la_principal_si_propone(jarvis, entorno):
    entorno.atendibles = _filas(9)

    assert voz(jarvis, "atiende todas", "jarvis atiende todas").tipo == "ignorado"
    assert jarvis.pendiente() is None
    assert voz(jarvis, "jarvis atiende todas").tipo == "pendiente"
    assert entorno.llamadas == []


def test_un_si_alternativo_no_confirma_otra_orden_de_atender(jarvis, entorno):
    entorno.atendibles = _filas(9)
    voz(jarvis, "jarvis atiende todas")

    r = voz(jarvis, "jarvis abre incidencias", "jarvis sí")

    assert r.tipo == "ejecutado" and ("atender", [9]) not in entorno.llamadas


@pytest.mark.parametrize("frase, llamada", [("abre el turno", ("abrir_turno",)), ("cierra el turno", ("cerrar_turno",))])
def test_abrir_y_cerrar_turno_siempre_piden_confirmacion(jarvis, entorno, frase, llamada):
    entorno.hay_turno = frase.startswith("cierra")        # abrir exige que no haya turno; cerrar, que lo haya
    r = texto(jarvis, frase)

    assert r.tipo == "pendiente" and entorno.llamadas == []
    assert voz(jarvis, "jarvis y", "jarvis sí").tipo == "confirmada"
    assert entorno.llamadas == [llamada]


def test_turno_por_hipotesis_secundaria_no_propone_nada(jarvis, entorno):
    assert voz(jarvis, "cierra el turno", "jarvis cierra el turno").tipo == "ignorado"
    assert jarvis.pendiente() is None and entorno.llamadas == []


def test_verificar_una_evidencia_es_directo_y_respeta_lo_sensible(jarvis, entorno):
    entorno.respuesta_verificar = ("La evidencia 5 está íntegra", True)

    r = texto(jarvis, "verifica la evidencia 5")

    assert r.tipo == "ejecutado" and r.sensible is True and entorno.llamadas == [("verificar_evidencia", 5)]
    assert r.texto_hablado == "La información está en pantalla."


@pytest.mark.parametrize("frase", ["atiende la de pánico", "atiende todas las amenazas", "cierra la amenaza"])
def test_atender_panico_o_amenaza_se_rechaza_sin_tocar_el_entorno(jarvis, entorno, frase):
    entorno.atendibles = _filas(1, tipo="Panico")

    r = texto(jarvis, frase)

    assert r.tipo == "prohibida" and entorno.llamadas == [] and jarvis.pendiente() is None


def test_una_orden_corta_de_una_palabra_tampoco_se_confirma_con_una_alternativa_si(jarvis, entorno):
    """'acercar' (una palabra) es una orden: con una alternativa 'jarvis si' no debe confirmar la pendiente."""
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    r = voz(jarvis, "jarvis acércalo", "jarvis sí")

    assert r.tipo != "confirmada" and jarvis.pendiente() is not None


# ---------------- revision final Fase 2 ----------------

def test_abrir_el_turno_con_uno_abierto_es_sin_efecto_sin_tarjeta_ni_auditoria(jarvis, entorno):
    entorno.hay_turno = True

    r = texto(jarvis, "abre el turno")

    assert (r.tipo, r.texto_pantalla) == ("sin_efecto", "Ya hay un turno abierto.")
    assert jarvis.pendiente() is None and entorno.llamadas == []


def test_cerrar_el_turno_sin_turno_es_sin_efecto(jarvis, entorno):
    entorno.hay_turno = False

    r = texto(jarvis, "cierra el turno")

    assert (r.tipo, r.texto_pantalla) == ("sin_efecto", "No hay un turno abierto.") and jarvis.pendiente() is None


def test_un_no_con_otras_palabras_cancela_aunque_la_principal_no_sea_corta(jarvis, entorno):
    """'jarvis no gracias' / 'no, dejalo' cancelan: cancelar es el lado seguro y no debe exigir una sola palabra."""
    entorno.atendibles = _filas(9)
    voz(jarvis, "jarvis atiende todas")

    r = voz(jarvis, "jarvis no gracias", "jarvis no")

    assert r.tipo == "cancelada" and jarvis.pendiente() is None


def test_una_orden_con_una_alternativa_no_no_cancela_la_pendiente(jarvis, entorno):
    entorno.atendibles = _filas(9)
    voz(jarvis, "jarvis atiende todas")

    r = voz(jarvis, "jarvis acerca el patio", "jarvis no")

    assert r.tipo == "ejecutado" and jarvis.pendiente() is not None


def test_atender_con_un_numero_suelto_pide_aclarar_en_vez_de_descartarlo(jarvis, entorno):
    entorno.atendibles = _filas(9)

    r = texto(jarvis, "atiende la incidencia 12 del patio")

    assert r.tipo == "faltante" and jarvis.pendiente() is None


# ---------------- menores 1A/1C: preguntas, repeticiones, ordenes dobles, pendiente inmutable ----------------

@pytest.mark.parametrize("frase", ["¿sí?", "dale ¿sí?"])
def test_una_pregunta_nunca_confirma(jarvis, entorno, frase):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    r = texto(jarvis, frase)

    assert r.tipo == "ignorado" and jarvis.pendiente() is not None and entorno.llamadas == []


def test_una_pregunta_hablada_tampoco_confirma(jarvis, entorno):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    assert voz(jarvis, "jarvis ¿sí?").tipo != "confirmada" and entorno.llamadas == []


def test_no_no_no_cancela(jarvis, entorno):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    assert voz(jarvis, "jarvis no no no").tipo == "cancelada" and jarvis.pendiente() is None


@pytest.mark.parametrize("frase", [
    "apaga la detección de amenazas y toma una foto del patio", "toma una foto del patio y apaga la detección de amenazas",
    "aleja el patio y acerca el ingreso", "cierra el turno y abre incidencias", "atiende todas luego cierra el turno",
])
def test_dos_ordenes_en_una_frase_no_ejecutan_ninguna(jarvis, entorno, frase):
    entorno.atendibles = _filas(9)

    r = texto(jarvis, frase)

    assert r.tipo == "faltante" and r.texto_pantalla == "Dime una orden a la vez."
    assert entorno.llamadas == [] and jarvis.pendiente() is None


@pytest.mark.parametrize("frase", ["acerca el patio y el ingreso", "mueve la cámara del patio a la derecha y arriba",
                                   "abre incidencias del patio y del ingreso"])
def test_un_y_dentro_de_una_sola_orden_no_se_confunde_con_dos(jarvis, frase):
    assert texto(jarvis, frase).texto_pantalla != "Dime una orden a la vez."


def test_el_ranuras_de_una_pendiente_no_cambia_si_se_muta_el_original(jarvis, entorno):
    ranuras = {"zona": "Patio"}
    jarvis.proponer((("capturar", ranuras),), "sugerencia", "Capturar evidencia en Patio")

    ranuras["zona"] = "Ingreso"
    texto(jarvis, "sí")

    assert entorno.llamadas == [("capturar", "Patio")]


def test_la_pendiente_expuesta_no_se_puede_mutar(jarvis):
    r = jarvis.proponer((("capturar", {"zona": "Patio"}),), "sugerencia", "x")

    with pytest.raises(TypeError):
        r.pendiente.acciones[0][1]["zona"] = "Ingreso"


def test_si_la_accion_desaparece_del_registro_antes_de_aceptar_es_error_y_no_se_ejecuta(jarvis, entorno, monkeypatch):
    jarvis.proponer(CAPTURA, "sugerencia", "x")
    monkeypatch.delitem(REGISTRO, "capturar")

    r = texto(jarvis, "sí")

    assert r.tipo == "error" and entorno.llamadas == []


def test_el_texto_usado_es_la_hipotesis_elegida_y_no_la_primera(jarvis):
    r = voz(jarvis, "ya Hardy acerca el patio", "jarvis acerca el patio")

    assert r.texto == "jarvis acerca el patio"
    assert texto(jarvis, "acerca el patio").texto == "acerca el patio"


def test_el_texto_usado_de_una_confirmacion_por_alternativa_es_la_hipotesis_que_decidio(jarvis):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    assert voz(jarvis, "jarvis y", "jarvis sí").texto == "jarvis sí"


def test_la_voz_de_una_propuesta_no_dice_la_frase_de_confirmacion_pero_la_pantalla_si(jarvis):
    r = jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    assert "jarvis, sí" in r.texto_pantalla and "botón" in r.texto_pantalla
    assert r.texto_hablado == "Mostrar la vista general. ¿Lo hago?"
    assert "jarvis" not in r.texto_hablado.lower()
    reemplazo = jarvis.proponer(VISTA, "alto_impacto", "Otra")
    assert reemplazo.texto_hablado.startswith("Reemplazo la confirmación anterior.")
    assert "jarvis" not in reemplazo.texto_hablado.lower()


# ---------------- revision final del barrido ----------------

def test_una_pregunta_con_no_si_cancela_porque_cancelar_es_el_lado_seguro(jarvis, entorno):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    assert texto(jarvis, "¿no?").tipo == "cancelada" and jarvis.pendiente() is None


@pytest.mark.parametrize("frase, tipo", [
    ("jarvis jarvis sí hazlo", "confirmada"), ("jarvis jarvis sí por favor", "confirmada"),
    ("jarvis jarvis no no", "cancelada"), ("jarvis jarvis cancela por favor", "cancelada"),
])
def test_repetir_la_palabra_de_activacion_no_rompe_confirmar_ni_cancelar(jarvis, entorno, frase, tipo):
    jarvis.proponer(VISTA, "alto_impacto", "Mostrar la vista general")

    assert voz(jarvis, frase).tipo == tipo


@pytest.mark.parametrize("frase", ["acerca jarvis el patio", "dile a jarvis que cierre el turno",
                                   "toma una foto jarvis del patio"])
def test_la_palabra_en_una_posicion_que_no_activa_no_ejecuta_pero_avisa_en_pantalla(jarvis, entorno, frase):
    r = voz(jarvis, frase)

    assert r.tipo == "ignorado" and "al principio o al final" in r.texto_pantalla
    assert r.texto_hablado == "" and entorno.llamadas == []


def test_sin_la_palabra_en_absoluto_no_hay_aviso(jarvis):
    r = voz(jarvis, "acerca el patio")

    assert r.tipo == "ignorado" and r.texto_pantalla == ""


@pytest.mark.parametrize("frase", [
    "mueve la cámara del patio a la derecha y acércala", "toma una foto del patio y amplíala",
    "acerca la cámara del patio y luego aléjala", "toma una foto del patio, apaga la detección de amenazas",
    "toma una foto del patio e inmediatamente apaga la detección de amenazas",
    "toma una foto del patio pero antes apaga la detección de amenazas",
])
def test_dos_ordenes_tambien_se_detectan_con_una_palabra_o_sin_conector_de_la_lista(jarvis, entorno, frase):
    r = texto(jarvis, frase)

    assert r.texto_pantalla == "Dime una orden a la vez." and entorno.llamadas == []


@pytest.mark.parametrize("frase", [
    "cuántas incidencias hubo en el patio y muéstrame las del ingreso", "explica cómo acercar la cámara y tomar una foto",
    "muéstrame las incidencias de sabotaje y fatiga", "abre incidencias del patio y evidencias del ingreso",
    "mueve la cámara del patio a la derecha y un poco hacia arriba",
])
def test_una_pregunta_o_una_orden_con_y_dentro_no_se_toma_por_dos_ordenes(jarvis, frase):
    assert texto(jarvis, frase).texto_pantalla != "Dime una orden a la vez."


def test_si_una_accion_de_una_pendiente_de_dos_desaparece_no_se_ejecuta_ninguna(jarvis, entorno, monkeypatch):
    jarvis.proponer((("capturar", {"zona": "Patio"}), ("vista_general", {})), "sugerencia", "dos acciones")
    monkeypatch.delitem(REGISTRO, "vista_general")

    r = texto(jarvis, "sí")

    assert r.tipo == "error" and entorno.llamadas == []          # ni siquiera la primera


# ---------------- Fase 3, Tarea 1: contexto de dialogo ----------------

def test_tras_una_accion_directa_el_contexto_recuerda_la_zona_y_la_accion(jarvis):
    texto(jarvis, "acerca el patio")

    assert jarvis.contexto.zona == "Patio" and jarvis.contexto.accion.accion == "zoom_in"
    assert jarvis.contexto.accion.zona == "Patio"


def test_tras_una_consulta_de_datos_el_contexto_guarda_el_texto_y_la_zona(jarvis):
    texto(jarvis, "que paso en el patio en la ultima hora")

    assert jarvis.contexto.consulta == "que paso en el patio en la ultima hora"
    assert jarvis.contexto.consulta_zona == "Patio"


def test_una_consulta_sin_zona_guarda_el_texto_sin_zona(jarvis):
    texto(jarvis, "cuantas incidencias hubo hoy")

    assert jarvis.contexto.consulta == "cuantas incidencias hubo hoy" and jarvis.contexto.consulta_zona is None


def test_lo_que_no_se_ejecuto_no_entra_al_contexto(jarvis, entorno):
    texto(jarvis, "elimina las evidencias")                       # prohibida
    texto(jarvis, "acerca la camara de la cocina")                # zona que no existe: no hay camara ni zona
    texto(jarvis, "acerca")                                       # faltante

    assert jarvis.contexto.zona is None and jarvis.contexto.accion is None and entorno.llamadas == []


def test_una_zona_sin_camara_no_entra_al_contexto(reloj):
    j = Jarvis(EntornoFalso(zonas=("Ingreso",)), lambda: ZONAS, ahora=reloj)

    assert texto(j, "acerca el patio").tipo == "faltante"
    assert j.contexto.zona is None


def test_el_contexto_se_olvida_a_los_6_minutos(jarvis, reloj):
    texto(jarvis, "acerca el patio")
    reloj.avanzar(360)

    assert jarvis.contexto.zona is None and jarvis.contexto.accion is None


def test_recordar_incidencias_alimenta_el_contexto(jarvis):
    jarvis.recordar_incidencias([{"IdIncidencia": 4, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "x"}])

    assert [f["IdIncidencia"] for f in jarvis.contexto.incidencias] == [4]


def test_una_propuesta_que_no_se_confirma_no_entra_al_contexto(jarvis):
    texto(jarvis, "apaga la deteccion de amenazas")               # queda pendiente: todavia no se hizo

    assert jarvis.contexto.accion is None


# ---------------- Fase 3, Tarea 2: pronombres, repeticiones y elipsis ----------------

def test_acercalo_mas_acerca_la_zona_del_contexto(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    r = texto(jarvis, "acércalo más")

    assert (r.tipo, r.accion, r.zona) == ("ejecutado", "zoom_in", "Patio")
    assert entorno.llamadas == [("zoom", "Patio", "zoom_in")] * 2


def test_acercalo_mas_sin_contexto_pregunta_la_zona(jarvis, entorno):
    r = texto(jarvis, "acércalo más")

    assert r.tipo == "faltante" and entorno.llamadas == []


def test_acercalo_mas_con_el_contexto_caducado_pregunta_la_zona(jarvis, entorno, reloj):
    texto(jarvis, "acerca el patio")
    reloj.avanzar(301)

    assert texto(jarvis, "acércalo más").tipo == "faltante" and len(entorno.llamadas) == 1


def test_mas_a_la_derecha_tras_mover_mueve_otra_vez(jarvis, entorno):
    texto(jarvis, "mueve la camara del pasillo a la izquierda")
    r = texto(jarvis, "un poco más a la derecha")

    assert (r.tipo, r.accion, r.zona) == ("ejecutado", "mover_derecha", "Pasillo")
    assert entorno.llamadas[-1] == ("mover", "Pasillo", "derecha")


def test_regresalo_tras_un_zoom_restablece_el_zoom(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    r = texto(jarvis, "regrésalo")

    assert (r.tipo, r.accion) == ("ejecutado", "zoom_reset") and entorno.llamadas[-1] == ("zoom", "Patio", "zoom_reset")


def test_regresalo_tras_abrir_una_pantalla_pregunta_que_deshacer_y_no_acciona(jarvis, entorno):
    texto(jarvis, "abre incidencias")
    antes = list(entorno.llamadas)
    r = texto(jarvis, "regrésalo")

    assert r.tipo == "faltante" and "deshacer" in r.texto_pantalla and entorno.llamadas == antes


def test_y_en_el_ingreso_repite_la_accion_en_otra_zona(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    r = texto(jarvis, "¿y en el ingreso?")

    assert (r.tipo, r.accion, r.zona) == ("ejecutado", "zoom_in", "Ingreso")


def test_y_en_el_ingreso_tras_una_consulta_reescribe_la_consulta(jarvis, entorno):
    texto(jarvis, "que paso en el patio en la ultima hora")
    r = texto(jarvis, "¿y en el ingreso?")

    assert r.tipo == "datos" and r.consulta == "que paso en el ingreso en la ultima hora"
    assert jarvis.contexto.consulta_zona == "Ingreso"                  # la nueva consulta es la que se recuerda


def test_una_foto_con_la_zona_del_contexto_no_se_ejecuta_directo_pide_confirmacion_Review_Focus_1(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    for frase in ("tómale una foto", "toma una foto"):
        r = texto(jarvis, frase)

        assert r.tipo == "pendiente" and "Patio" in r.texto_pantalla, frase
    assert [l for l in entorno.llamadas if l[0] == "capturar"] == []


def test_la_elipsis_sobre_una_captura_tambien_pide_confirmacion_Review_Focus_1(jarvis, entorno):
    texto(jarvis, "toma una foto del patio")                                  # orden explicita con zona: directa
    r = texto(jarvis, "¿y en el ingreso?")

    assert r.tipo == "pendiente" and "Ingreso" in r.texto_pantalla
    assert entorno.llamadas == [("capturar", "Patio")]


def test_otra_vez_tras_una_captura_pide_confirmacion_y_confirmada_la_ejecuta(jarvis, entorno):
    texto(jarvis, "toma una foto del patio")
    r = texto(jarvis, "otra vez")

    assert r.tipo == "pendiente" and entorno.llamadas == [("capturar", "Patio")]
    assert texto(jarvis, "sí").tipo == "confirmada" and entorno.llamadas[-1] == ("capturar", "Patio")


def test_otra_vez_tras_apagar_las_amenazas_confirmado_vuelve_a_pedir_confirmacion(jarvis, entorno):
    texto(jarvis, "apaga la deteccion de amenazas")
    assert texto(jarvis, "sí").tipo == "confirmada"
    r = texto(jarvis, "otra vez")

    assert r.tipo == "pendiente" and entorno.llamadas == [("amenaza", False)]


def test_otra_vez_tras_un_zoom_lo_repite(jarvis, entorno):
    texto(jarvis, "aleja el pasillo")
    r = texto(jarvis, "de nuevo")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("zoom", "Pasillo", "zoom_out")] * 2


def test_una_orden_prohibida_no_entra_al_contexto_ni_se_repite(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    assert texto(jarvis, "elimina las evidencias").tipo == "prohibida"

    assert texto(jarvis, "otra vez").tipo == "ejecutado" and entorno.llamadas == [("zoom", "Patio", "zoom_in")] * 2


def test_con_dos_zonas_en_la_frase_no_se_adivina_con_el_contexto(jarvis, entorno):
    texto(jarvis, "acerca el pasillo")
    r = texto(jarvis, "acerca el patio y el ingreso")

    assert r.tipo == "faltante" and entorno.llamadas == [("zoom", "Pasillo", "zoom_in")]


def test_mueve_a_la_derecha_sin_zona_usa_la_del_contexto(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    r = texto(jarvis, "mueve la camara a la derecha")

    assert (r.tipo, r.zona) == ("ejecutado", "Patio") and entorno.llamadas[-1] == ("mover", "Patio", "derecha")


def test_la_voz_sin_la_palabra_no_usa_el_contexto(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    r = voz(jarvis, "acércalo más")

    assert r.tipo == "ignorado" and len(entorno.llamadas) == 1


def test_la_voz_con_la_palabra_si_usa_el_contexto(jarvis, entorno):
    texto(jarvis, "acerca el patio")
    r = voz(jarvis, "jarvis acércalo más")

    assert r.tipo == "ejecutado" and entorno.llamadas[-1] == ("zoom", "Patio", "zoom_in")


def test_si_la_zona_del_contexto_ya_no_tiene_camara_no_se_ejecuta(reloj):
    entorno = EntornoFalso()
    j = Jarvis(entorno, lambda: ZONAS, ahora=reloj)
    texto(j, "acerca el patio")
    entorno.zonas = ["Ingreso"]

    r = texto(j, "acércalo más")

    assert r.tipo == "faltante" and len(entorno.llamadas) == 1


# ---------------- Fase 3, Tarea 3: aclaraciones ----------------

def test_aclarar_la_zona_de_una_camara_por_voz_no_exige_la_palabra(jarvis, entorno):
    assert voz(jarvis, "jarvis acerca").tipo == "faltante"
    r = voz(jarvis, "patio")

    assert (r.tipo, r.accion, r.zona) == ("ejecutado", "zoom_in", "Patio")
    assert entorno.llamadas == [("zoom", "Patio", "zoom_in")]


def test_aclarar_la_zona_de_una_captura_por_voz_sin_la_palabra_no_ejecuta_nada_Review_Focus_2(jarvis, entorno):
    assert voz(jarvis, "jarvis toma una foto").tipo == "faltante"
    r = voz(jarvis, "patio")

    assert r.tipo == "ignorado" and entorno.llamadas == []


def test_aclarar_una_captura_con_la_palabra_la_deja_pendiente_de_confirmacion(jarvis, entorno):
    assert voz(jarvis, "jarvis toma una foto").tipo == "faltante"
    r = voz(jarvis, "jarvis patio")

    assert r.tipo == "pendiente" and "Patio" in r.texto_pantalla and entorno.llamadas == []
    assert texto(jarvis, "sí").tipo == "confirmada" and entorno.llamadas == [("capturar", "Patio")]


def test_aclarar_una_captura_con_la_palabra_solo_en_una_hipotesis_secundaria_no_ejecuta(jarvis, entorno):
    texto(jarvis, "toma una foto")
    r = voz(jarvis, "patio", "jarvis patio")

    assert r.tipo == "ignorado" and entorno.llamadas == [] and jarvis.pendiente() is None


def test_aclarar_por_texto_escrito_no_exige_la_palabra(jarvis, entorno):
    texto(jarvis, "acerca")
    r = texto(jarvis, "el patio")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("zoom", "Patio", "zoom_in")]


def test_aclarar_una_captura_por_texto_tambien_pide_confirmacion(jarvis, entorno):
    texto(jarvis, "toma una foto")
    r = texto(jarvis, "patio")

    assert r.tipo == "pendiente" and entorno.llamadas == []


def test_aclarar_la_direccion(jarvis, entorno):
    assert texto(jarvis, "mueve la camara del patio").texto_pantalla == "Indica hacia dónde."
    r = voz(jarvis, "a la derecha")

    assert (r.tipo, r.accion, r.zona) == ("ejecutado", "mover_derecha", "Patio")
    assert entorno.llamadas == [("mover", "Patio", "derecha")]


def test_aclarar_la_zona_y_luego_la_direccion(jarvis, entorno):
    assert texto(jarvis, "mueve la camara").texto_pantalla == "Indica en qué zona."
    assert texto(jarvis, "pasillo").texto_pantalla == "Indica hacia dónde."
    r = texto(jarvis, "arriba")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("mover", "Pasillo", "arriba")]


def test_aclarar_el_numero_de_una_evidencia_por_voz_sin_la_palabra(jarvis, entorno):
    assert voz(jarvis, "jarvis verifica la evidencia").tipo == "faltante"
    r = voz(jarvis, "5")

    assert r.tipo == "ejecutado" and entorno.llamadas == [("verificar_evidencia", 5)]


def test_la_aclaracion_vence_a_los_10_segundos_y_la_respuesta_tardia_no_ejecuta(jarvis, entorno, reloj):
    texto(jarvis, "acerca")
    reloj.avanzar(11)

    assert texto(jarvis, "patio").tipo == "datos" and voz(jarvis, "patio").tipo == "ignorado"
    assert entorno.llamadas == []


def test_una_respuesta_a_los_9_segundos_todavia_vale(jarvis, entorno, reloj):
    texto(jarvis, "acerca")
    reloj.avanzar(9)

    assert texto(jarvis, "patio").tipo == "ejecutado"


def test_una_orden_completa_nueva_cancela_la_aclaracion(jarvis, entorno):
    texto(jarvis, "acerca")
    assert texto(jarvis, "vista general").tipo == "ejecutado"

    assert texto(jarvis, "patio").tipo == "datos" and entorno.llamadas == [("vista_general",)]


def test_una_pregunta_de_datos_larga_cancela_la_aclaracion_y_sigue_su_camino(jarvis, entorno):
    texto(jarvis, "acerca")
    r = texto(jarvis, "cuantas incidencias hubo hoy en el patio")

    assert r.tipo == "datos" and texto(jarvis, "patio").tipo == "datos" and entorno.llamadas == []


def test_si_y_no_no_cuentan_como_respuesta_y_siguen_resolviendo_la_confirmacion(jarvis, entorno):
    texto(jarvis, "apaga la deteccion de amenazas")                 # pendiente
    texto(jarvis, "acerca")                                          # aclaracion abierta
    r = texto(jarvis, "sí")

    assert r.tipo == "confirmada" and entorno.llamadas == [("amenaza", False)]


def test_un_si_sin_pendiente_no_completa_una_aclaracion(jarvis, entorno):
    texto(jarvis, "acerca")

    assert texto(jarvis, "sí").tipo == "ignorado" and entorno.llamadas == []


def test_un_no_cierra_la_aclaracion(jarvis, entorno):
    texto(jarvis, "acerca")
    assert texto(jarvis, "no").tipo == "cancelada"

    assert texto(jarvis, "patio").tipo == "datos" and entorno.llamadas == []


def test_una_respuesta_que_no_se_entiende_repite_la_pregunta_una_vez_y_a_la_segunda_cancela(jarvis, entorno):
    texto(jarvis, "acerca")
    primera = texto(jarvis, "cocina")
    segunda = texto(jarvis, "cocina")

    assert primera.tipo == "faltante" and primera.texto_pantalla == "Indica en qué zona."
    assert segunda.tipo == "ignorado" and "cancel" in segunda.texto_pantalla.lower()
    assert texto(jarvis, "patio").tipo == "datos" and entorno.llamadas == []


def test_una_respuesta_ambigua_con_dos_zonas_se_repregunta(jarvis, entorno):
    texto(jarvis, "acerca")

    r = texto(jarvis, "el patio y el ingreso")

    assert r.tipo == "faltante" and entorno.llamadas == []
    assert texto(jarvis, "patio").tipo == "ejecutado"


def test_una_hipotesis_ajena_por_voz_sin_la_palabra_no_gasta_el_reintento(jarvis, entorno):
    voz(jarvis, "jarvis acerca")
    assert voz(jarvis, "que calor hace hoy").tipo == "ignorado"          # charla ajena: ni responde ni repregunta

    assert voz(jarvis, "patio").tipo == "ejecutado"


def test_la_aclaracion_se_completa_con_una_hipotesis_secundaria_si_la_accion_es_de_camara(jarvis, entorno):
    voz(jarvis, "jarvis acerca")

    assert voz(jarvis, "patios", "patio").tipo == "ejecutado" and entorno.llamadas == [("zoom", "Patio", "zoom_in")]


def test_una_zona_sin_camara_no_se_ejecuta_al_aclarar(reloj):
    j = Jarvis(EntornoFalso(zonas=("Ingreso",)), lambda: ZONAS, ahora=reloj)
    texto(j, "acerca")

    assert texto(j, "patio").tipo == "faltante"


def test_al_aclarar_la_zona_se_recuerda_en_el_contexto(jarvis, entorno):
    texto(jarvis, "acerca")
    texto(jarvis, "patio")

    assert jarvis.contexto.zona == "Patio" and jarvis.contexto.accion.accion == "zoom_in"


# ---------------- Fase 3, Tarea 5: ayuda, saludos, silencio ----------------

from app.jarvis.acciones import MENSAJE_AYUDA


@pytest.mark.parametrize("frase", ["silencio", "cállate", "silénciate", "no hables", "solo en pantalla"])
def test_silencio_por_texto_calla_la_voz(jarvis, entorno, frase):
    r = texto(jarvis, frase)

    assert (r.tipo, r.accion) == ("ejecutado", "silencio_on") and entorno.llamadas == [("silenciar", True)]


@pytest.mark.parametrize("frase", ["habla otra vez", "puedes hablar", "activa la voz", "ya puedes hablar"])
def test_habla_otra_vez_reactiva_la_voz(jarvis, entorno, frase):
    r = texto(jarvis, frase)

    assert (r.tipo, r.accion) == ("ejecutado", "silencio_off") and entorno.llamadas == [("silenciar", False)]


@pytest.mark.parametrize("frase", ["silencio", "habla otra vez", "cállate", "ayuda", "hola", "gracias"])
def test_por_voz_sin_la_palabra_nada_de_esto_se_ejecuta_Review_Focus_5(jarvis, entorno, frase):
    r = voz(jarvis, frase)

    assert r.tipo == "ignorado" and entorno.llamadas == []


def test_por_voz_con_la_palabra_el_silencio_si_vale(jarvis, entorno):
    assert voz(jarvis, "jarvis silencio").accion == "silencio_on"
    assert voz(jarvis, "jarvis, habla otra vez").accion == "silencio_off"
    assert entorno.llamadas == [("silenciar", True), ("silenciar", False)]


def test_silencio_no_resuelve_una_confirmacion_pendiente_ni_la_toca_Review_Focus_5(jarvis, entorno):
    texto(jarvis, "apaga la deteccion de amenazas")

    texto(jarvis, "silencio")

    assert jarvis.pendiente() is not None and entorno.llamadas == [("silenciar", True)]
    assert texto(jarvis, "sí").tipo == "confirmada"


def test_silencio_no_borra_el_contexto(jarvis):
    texto(jarvis, "acerca el patio")
    texto(jarvis, "silencio")

    assert jarvis.contexto.zona == "Patio"


@pytest.mark.parametrize("frase", ["ayuda", "¿qué puedes hacer?", "¿qué sabes hacer?", "¿cómo te uso?"])
def test_ayuda_responde_con_las_capacidades_sin_ejecutar_ni_auditar(jarvis, entorno, frase):
    r = texto(jarvis, frase)

    assert r.tipo == "sin_efecto" and r.accion == "ayuda" and r.texto_pantalla == MENSAJE_AYUDA
    assert entorno.llamadas == [] and entorno.lecturas == []


def test_la_ayuda_hablada_no_nombra_panico_ni_amenazas_y_es_mas_corta_que_la_de_pantalla(jarvis):
    r = texto(jarvis, "ayuda")
    hablado = r.texto_hablado.lower()

    assert "panico" not in hablado and "pánico" not in hablado and "amenaza" not in hablado
    assert 0 < len(r.texto_hablado) < len(r.texto_pantalla) and "pantalla" in hablado
    assert "pánico" not in r.texto_pantalla.lower()


@pytest.mark.parametrize("frase, respuesta", [
    ("hola", "Hola. ¿En qué te ayudo?"), ("buenos días", "Hola. ¿En qué te ayudo?"),
    ("buenas tardes", "Hola. ¿En qué te ayudo?"), ("buenas noches", "Hola. ¿En qué te ayudo?"),
    ("hola, ¿qué tal?", "Hola. ¿En qué te ayudo?"), ("gracias", "De nada."), ("muchas gracias", "De nada."),
    ("adiós", "Hasta luego."), ("chao", "Hasta luego."), ("hasta luego", "Hasta luego."),
])
def test_saludos_cortesias_y_despedidas(jarvis, entorno, frase, respuesta):
    r = texto(jarvis, frase)

    assert (r.tipo, r.accion, r.texto_pantalla, r.texto_hablado) == ("sin_efecto", "saludo", respuesta, respuesta)
    assert entorno.llamadas == []


def test_hola_jarvis_por_voz_saluda_y_sin_la_palabra_no(jarvis, entorno):
    assert voz(jarvis, "hola jarvis").texto_pantalla == "Hola. ¿En qué te ayudo?"
    assert voz(jarvis, "Jarvis, gracias").texto_pantalla == "De nada."
    assert voz(jarvis, "hola").tipo == "ignorado"


def test_un_hola_con_pregunta_no_confirma_ni_cancela_una_pendiente(jarvis, entorno):
    texto(jarvis, "apaga la deteccion de amenazas")

    r = texto(jarvis, "¿hola?")

    assert r.tipo == "sin_efecto" and jarvis.pendiente() is not None and entorno.llamadas == []


def test_ayuda_y_saludo_no_tocan_la_pendiente(jarvis, entorno):
    texto(jarvis, "apaga la deteccion de amenazas")
    texto(jarvis, "ayuda")
    texto(jarvis, "gracias")

    assert jarvis.pendiente() is not None and entorno.llamadas == []


def test_una_accion_no_auditable_nunca_produce_ejecutado(jarvis, entorno):
    from app.jarvis.acciones import REGISTRO

    for nombre in ("ayuda", "saludo"):
        assert REGISTRO[nombre].auditable is False
    for nombre in ("silencio_on", "silencio_off", "zoom_in", "capturar"):
        assert REGISTRO[nombre].auditable is True
    assert texto(jarvis, "hola").tipo != "ejecutado" and texto(jarvis, "ayuda").tipo != "ejecutado"
