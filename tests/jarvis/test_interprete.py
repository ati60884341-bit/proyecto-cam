import pytest

from app.jarvis.interprete import Intencion, interpretar

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


def _t(texto):
    i = interpretar(texto, ZONAS)
    return (i.tipo, i.accion, i.zona, i.direccion, i.orden_explicita, i.faltantes)


@pytest.mark.parametrize("texto, esperado", [
    ("jarvis acerca la camara del patio", ("comando", "zoom_in", "Patio", None, False, ())),
    ("puedes alejar un poco el estacionamiento por favor", ("comando", "zoom_out", "Estacionamiento", None, False, ())),
    ("¿puedes acercar el ingreso?", ("comando", "zoom_in", "Ingreso", None, False, ())),
    ("mueve la camara del pasillo a la derecha", ("comando", "mover", "Pasillo", "derecha", False, ())),
    ("gira la camara del patio hacia arriba", ("comando", "mover", "Patio", "arriba", False, ())),
    ("voltea la camara del ingreso a la izquierda", ("comando", "mover", "Ingreso", "izquierda", False, ())),
    ("apunta la camara del estacionamiento hacia abajo", ("comando", "mover", "Estacionamiento", "abajo", False, ())),
    ("quiero ver todas las camaras", ("comando", "vista_general", None, None, False, ())),
    ("hola jarvis mostrar todo por favor", ("comando", "vista_general", None, None, False, ())),
    ("vista general", ("comando", "vista_general", None, None, False, ())),
    ("muestrame el patio en pantalla completa", ("comando", "ampliar", "Patio", None, False, ())),
    ("toma una foto del ingreso", ("comando", "capturar", "Ingreso", None, True, ())),
    ("jarvis saca una captura del estacionamiento", ("comando", "capturar", "Estacionamiento", None, True, ())),
    ("regresa el zoom a normal en el patio", ("comando", "zoom_reset", "Patio", None, False, ())),
    ("quita el zoom del ingreso", ("comando", "zoom_reset", "Ingreso", None, False, ())),
    ("quita el zoom de la camara del patio", ("comando", "zoom_reset", "Patio", None, False, ())),
    ("zoom normal en el patio", ("comando", "zoom_reset", "Patio", None, False, ())),
    ("jarvis haz zoom en el pasillo", ("comando", "zoom_in", "Pasillo", None, False, ())),
    ("acerca la camara de la entrada", ("comando", "zoom_in", "Ingreso", None, False, ())),  # sinonimo de zona
    ("capturar evidencia en patio", ("comando", "capturar", "Patio", None, True, ())),
])
def test_comandos(texto, esperado):
    assert _t(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("acercalo", ("comando", "zoom_in", None, None, False, ("zona",))),
    ("toma una foto", ("comando", "capturar", None, None, True, ("zona",))),
    # Review Focus 3: dos zonas en un comando que escribe: nunca adivinar
    ("toma una foto del patio y del ingreso", ("comando", "capturar", None, None, True, ("zona",))),
    ("mueve la camara del patio", ("comando", "mover", "Patio", None, False, ("direccion",))),
    ("mueve la camara a la derecha", ("comando", "mover", None, "derecha", False, ("zona",))),
])
def test_comandos_con_ranuras_faltantes(texto, esperado):
    assert _t(texto) == esperado


@pytest.mark.parametrize("texto", [
    # Review Focus 1: verbo de comando como cabeza pero objeto de DATOS (o un verbo que no es de captura)
    "puedes mostrarme las fotos que se tomaron en el ingreso", "muestrame las fotos del ingreso",
    "toma nota de las evidencias del patio", "toma nota de evidencias", "hay evidencias en el patio",
    "¿tomaron fotos en el patio hace 10 minutos?", "¿qué pasó en el patio?", "cuantas fotos hay del patio",
    "dime que paso en las ultimas horas", "buenas me puedes decir si alguien activo el boton de panico hoy",
])
def test_lo_que_no_es_un_comando_va_a_datos(texto):
    assert interpretar(texto, ZONAS).tipo == "datos"


@pytest.mark.parametrize("texto", ["activa el modo panico", "elimina las evidencias", "quita la camara del patio"])
def test_prohibidas(texto):
    assert interpretar(texto, ZONAS).tipo == "prohibida"


def test_una_frase_vacia_va_a_datos():
    assert interpretar("", ZONAS) == Intencion("datos")


# ---- revision final ----

@pytest.mark.parametrize("texto", [
    "mueve la camara del patio a la derecha no a la izquierda",
    "mueve el patio a la derecha y luego a la izquierda",
    "mueve la camara del patio hacia abajo a la izquierda",
])
def test_dos_direcciones_distintas_son_ambiguas_no_gana_la_primera_de_la_lista(texto):
    """Antes ganaba la primera de la tupla (izquierda) aunque la frase empezara por 'derecha'."""
    assert _t(texto) == ("comando", "mover", "Patio", None, False, ("direccion",))


def test_la_misma_direccion_repetida_no_es_ambigua():
    assert _t("mueve la camara del patio a la derecha derecha") == ("comando", "mover", "Patio", "derecha", False, ())


@pytest.mark.parametrize("texto", [
    "toma las fotos del patio de ayer", "saca las fotos del patio", "saca la foto del patio de la carpeta",
    "captura la imagen de lo que paso ayer en el patio", "toma fotos del patio",
    "saca la foto guardada del patio", "toma las evidencias del ingreso",
])
def test_pedir_fotos_existentes_no_es_una_orden_de_capturar_va_a_datos(texto):
    """La captura es la unica accion que escribe: un objeto en plural, o una referencia al pasado o a lo ya
    guardado, es una consulta."""
    assert interpretar(texto, ZONAS).tipo == "datos"


@pytest.mark.parametrize("texto, zona", [
    ("toma una foto del patio", "Patio"), ("hazme una foto del patio", "Patio"), ("tomale una foto al patio", "Patio"),
    ("saca una captura del estacionamiento", "Estacionamiento"), ("toma la foto del ingreso", "Ingreso"),
    ("capturar evidencia en patio", "Patio"), ("saca otra foto del pasillo", "Pasillo"),
])
def test_las_ordenes_de_captura_en_singular_siguen_funcionando(texto, zona):
    i = interpretar(texto, ZONAS)

    assert (i.tipo, i.accion, i.zona, i.orden_explicita) == ("comando", "capturar", zona, True)


@pytest.mark.parametrize("texto, accion", [
    ("apaga la deteccion de amenazas", "amenaza_off"), ("desactiva las amenazas", "amenaza_off"),
    ("por favor apaga la deteccion de amenazas", "amenaza_off"),
    ("activa la deteccion de amenazas", "amenaza_on"), ("enciende las amenazas", "amenaza_on"),
    ("prende la deteccion de amenazas", "amenaza_on"),
])
def test_activar_y_apagar_la_deteccion_de_amenazas(texto, accion):
    assert _t(texto) == ("comando", accion, None, None, False, ())


@pytest.mark.parametrize("texto", [
    "¿se apagó la detección de amenazas?", "¿cuántas amenazas hubo hoy?", "apaga la deteccion", "apaga la luz",
    "las amenazas de hoy",
])
def test_lo_que_no_es_una_orden_de_amenazas_no_es_amenaza_on_ni_off(texto):
    assert _t(texto)[1] not in ("amenaza_on", "amenaza_off")


@pytest.mark.parametrize("texto", ["apaga el gesto", "desactiva la deteccion de gestos", "enciende el panico"])
def test_el_gesto_y_el_panico_siguen_prohibidos(texto):
    assert _t(texto)[0] == "prohibida"


# ---------------- Fase 2 ----------------

def test_interpretar_acepta_el_reloj_y_las_ranuras_extra_por_defecto_estan_vacias():
    from datetime import datetime

    i = interpretar("acerca el patio", ZONAS, ahora=datetime(2026, 11, 28, 12, 0))

    assert i.ranuras == {} and interpretar("acerca el patio", ZONAS).ranuras == {}


# ---------------- Fase 2: camaras, estado, fatiga y pantallas ----------------

from datetime import datetime as _dt

AHORA = _dt(2026, 11, 28, 12, 0)


def _r(texto):
    i = interpretar(texto, ZONAS, ahora=AHORA)
    return (i.tipo, i.accion, i.zona, i.faltantes, i.ranuras)


def _nav(pantalla, **filtros):
    return ("comando", "abrir_pantalla", None, (), {"pantalla": pantalla, "filtros": filtros})


@pytest.mark.parametrize("texto, esperado", [
    ("abre incidencias", _nav("incidencias")),
    ("ve a evidencias", _nav("evidencias")),
    ("abre la pantalla de reportes", _nav("reportes")),
    ("abre telegram", _nav("telegram")),
    ("abre camaras", _nav("camaras")),
    ("abre turnos", _nav("turnos")),
    ("abre las incidencias del patio sin atender", _nav("incidencias", zona="Patio", solo_sin_atender=True)),
    ("abre incidencias de sabotaje de la ultima hora", _nav("incidencias", tipo="Sabotaje", minutos=60)),
    ("abre evidencias del ingreso", _nav("evidencias", zona="Ingreso")),
    ("abre las incidencias pendientes de la puerta principal", _nav("incidencias", zona="Ingreso", solo_sin_atender=True)),
    ("muéstrame la última evidencia del patio", _nav("evidencias", zona="Patio", seleccionar="ultima")),
    ("muéstrame la última incidencia sin atender", _nav("incidencias", solo_sin_atender=True, seleccionar="ultima")),
    ("por favor abre las incidencias", _nav("incidencias")),
])
def test_abrir_pantallas_con_filtros(texto, esperado):
    assert _r(texto) == esperado


@pytest.mark.parametrize("texto", [
    "¿qué pasó con las cámaras?", "muéstrame las incidencias del patio", "muéstrame las fotos del ingreso",
    "abre incidencias de ayer", "abre las incidencias de la cocina", "abre incidencias y evidencias",
    "abre evidencias de sabotaje", "abre turnos del patio", "abre incidencias del patio y del ingreso",
    "ve a la cocina",
])
def test_lo_que_no_se_sabe_abrir_no_navega_va_a_datos(texto):
    assert _r(texto)[1] != "abrir_pantalla"


@pytest.mark.parametrize("texto, esperado", [
    ("reconecta la camara del patio", ("comando", "reconectar", "Patio", ())),
    ("reconecta la camara", ("comando", "reconectar", None, ("zona",))),
    ("reconecta el patio y el ingreso", ("comando", "reconectar", None, ("zona",))),
])
def test_reconectar(texto, esperado):
    assert _r(texto)[:4] == esperado


@pytest.mark.parametrize("texto", ["sigo atento", "estoy atento", "jarvis sigo atento", "Sigo aquí", "estoy atenta"])
def test_la_frase_de_fatiga(texto):
    assert _r(texto) == ("comando", "fatiga_ok", None, (), {})


@pytest.mark.parametrize("texto", ["no sigo atento", "sigo atento al patio", "atento", "sí", "estoy atento al ingreso"])
def test_otras_frases_no_son_la_confirmacion_de_fatiga(texto):
    assert _r(texto)[1] != "fatiga_ok"


@pytest.mark.parametrize("texto", ["¿qué cámaras están caídas?", "¿hay cámaras sin señal?", "cámaras desconectadas",
                                   "dime qué cámaras están sin conexión"])
def test_estado_de_camaras(texto):
    assert _r(texto)[:3] == ("comando", "estado_camaras", None)


@pytest.mark.parametrize("texto", ["¿cuánto llevo de turno?", "¿cuánto tiempo llevo de turno?",
                                   "hace cuánto abrí el turno"])
def test_estado_del_turno(texto):
    assert _r(texto)[:3] == ("comando", "estado_turno", None)


def test_las_preguntas_de_turnos_y_camaras_de_siempre_siguen_siendo_datos():
    for texto in ("¿cuántos turnos hay?", "¿quién cerró el turno ayer?", "¿qué pasó en las cámaras del patio?"):
        assert _r(texto)[1] not in ("estado_turno", "estado_camaras"), texto


# ---------------- Fase 2: turnos, verificar evidencia y atender ----------------

def _atender(**filtros):
    return ("comando", "atender_incidencias", None, (), {"filtros": filtros})


@pytest.mark.parametrize("texto, accion", [
    ("abre el turno", "turno_abrir"), ("inicia mi turno", "turno_abrir"), ("por favor abre mi turno", "turno_abrir"),
    ("cierra el turno", "turno_cerrar"), ("termina mi turno", "turno_cerrar"),
])
def test_abrir_y_cerrar_turno(texto, accion):
    assert _r(texto) == ("comando", accion, None, (), {})


@pytest.mark.parametrize("texto", ["abre el turno de ayer", "¿cuántos turnos hay?", "¿quién cerró el turno ayer?",
                                   "cierra el turno del patio", "abre la pantalla de turnos"])
def test_lo_que_no_es_abrir_o_cerrar_mi_turno_no_lo_es(texto):
    assert _r(texto)[1] not in ("turno_abrir", "turno_cerrar")


@pytest.mark.parametrize("texto, numero", [
    ("¿la evidencia 5 fue alterada?", 5), ("verifica la evidencia 5", 5), ("¿está íntegra la evidencia 12?", 12),
    ("comprueba la evidencia número 7", 7),
])
def test_verificar_una_evidencia(texto, numero):
    assert _r(texto) == ("comando", "verificar_evidencia", None, (), {"numero": numero})


@pytest.mark.parametrize("texto", ["verifica la evidencia", "¿la evidencia fue alterada?",
                                   "verifica la evidencia 5 y la 6"])
def test_verificar_sin_un_numero_claro_pide_el_numero(texto):
    assert _r(texto)[1:4] == ("verificar_evidencia", None, ("numero",))


@pytest.mark.parametrize("texto", ["¿cuántas evidencias hay?", "verifica las evidencias", "muéstrame la evidencia 5"])
def test_otras_frases_de_evidencias_no_son_verificar(texto):
    assert _r(texto)[1] != "verificar_evidencia"


@pytest.mark.parametrize("texto, esperado", [
    ("atiende todas", _atender(alcance="todas")),
    ("atiende las incidencias del patio", _atender(zona="Patio", alcance="todas")),
    ("atiende las de sabotaje", _atender(tipo="Sabotaje", alcance="todas")),
    ("marca como atendidas las del ingreso", _atender(zona="Ingreso", alcance="todas")),
    ("atiende la última del patio", _atender(zona="Patio", alcance="ultima")),
    ("atiende las incidencias de sabotaje de la última hora", _atender(tipo="Sabotaje", minutos=60, alcance="todas")),
    ("atiende la incidencia del patio", _atender(zona="Patio", alcance="una")),
])
def test_atender_incidencias_por_filtro(texto, esperado):
    assert _r(texto) == esperado


@pytest.mark.parametrize("texto", ["atiende la incidencia", "marca esa como atendida", "atiende las incidencias",
                                   "atiende esa", "atiende las de la cocina", "atiende las del patio y del ingreso"])
def test_atender_sin_decir_cuales_pide_aclarar_y_no_adivina(texto):
    assert _r(texto)[1:4] == ("atender_incidencias", None, ("referencia",))


@pytest.mark.parametrize("texto", ["atiende la de pánico", "atiende todas las amenazas", "marca el pánico como atendido",
                                   "cierra la amenaza", "resuelve los pánicos", "atiende todas excepto las de pánico",
                                   "atiende las incidencias de pánico del ingreso"])
def test_atender_panico_o_amenaza_es_prohibido(texto):
    assert _r(texto)[0] == "prohibida"


@pytest.mark.parametrize("texto", ["atiende al cliente", "atiende el teléfono", "¿cuántas incidencias se atendieron hoy?"])
def test_otras_frases_con_atender_no_son_atender_incidencias(texto):
    assert _r(texto)[1] != "atender_incidencias"


# ---------------- revision final Fase 2: numeros sueltos ----------------

@pytest.mark.parametrize("texto", ["abre incidencias de las 3", "abre incidencias del 5", "abre evidencias 12"])
def test_un_numero_suelto_no_se_descarta_al_navegar(texto):
    assert _r(texto)[1] != "abrir_pantalla"


@pytest.mark.parametrize("texto", ["atiende la incidencia 12 del patio", "atiende las incidencias 3 y 4"])
def test_un_numero_suelto_al_atender_pide_aclarar(texto):
    assert _r(texto)[1:4] == ("atender_incidencias", None, ("referencia",))


def test_los_numeros_de_un_tiempo_si_se_entienden():
    assert _r("abre incidencias de hace 30 minutos") == _nav("incidencias", minutos=30)
    assert _r("atiende todas las de hace una hora") == _atender(minutos=60, alcance="todas")


# ---------------- pendientes: estado de camaras solo en presente ----------------

@pytest.mark.parametrize("texto", [
    "¿cuántas cámaras cayeron ayer?", "cámaras desconectadas ayer en el patio", "¿cuántas veces se cayó la cámara del patio?",
    "¿qué cámaras se desconectaron hoy?", "cámaras caídas en la última hora", "¿hubo cámaras caídas esta semana?",
    "cámaras caídas en el patio y en el ingreso",
])
def test_una_pregunta_historica_o_ambigua_de_camaras_no_es_el_estado_actual(texto):
    assert _r(texto)[1] != "estado_camaras"


@pytest.mark.parametrize("texto, zona", [
    ("¿está caída la cámara del patio?", "Patio"), ("¿está desconectada la cámara del ingreso?", "Ingreso"),
    ("¿la cámara del pasillo está sin señal?", "Pasillo"),
])
def test_el_estado_de_la_camara_de_una_zona(texto, zona):
    assert _r(texto) == ("comando", "estado_camaras", None, (), {"zona": zona})


@pytest.mark.parametrize("texto", ["¿qué cámaras están caídas?", "¿cuántas cámaras están caídas?", "cámaras desconectadas"])
def test_el_estado_de_todas_las_camaras_sigue_igual(texto):
    assert _r(texto) == ("comando", "estado_camaras", None, (), {})


# ---------------- Fase 3, Tarea 4: referencias ("esa") ----------------

@pytest.mark.parametrize("texto, referencia", [
    ("atiende esa", {}), ("marca esa como atendida", {}), ("atiende la incidencia", {}),
    ("atiende esa incidencia", {}), ("atiende esa de sabotaje", {"tipo": "Sabotaje"}),
    ("atiende esa del patio", {"zona": "Patio"}),
])
def test_una_referencia_suelta_pide_la_referencia_con_sus_filtros(texto, referencia):
    i = interpretar(texto, ZONAS)

    assert (i.accion, i.faltantes, i.ranuras) == ("atender_incidencias", ("referencia",), {"referencia": referencia})


@pytest.mark.parametrize("texto", ["atiende las incidencias", "atiende las de la cocina", "atiende las del patio y del ingreso",
                                   "atiende la incidencia 12 del patio", "atiende todas"])
def test_lo_que_no_es_una_referencia_singular_no_lleva_la_ranura_referencia(texto):
    assert "referencia" not in interpretar(texto, ZONAS).ranuras


# ---------------- Fase 3, Tarea 5: ayuda, saludos y silencio ----------------

@pytest.mark.parametrize("texto, accion", [
    ("silencio", "silencio_on"), ("cállate", "silencio_on"), ("silénciate", "silencio_on"), ("no hables", "silencio_on"),
    ("solo en pantalla", "silencio_on"),
    ("habla otra vez", "silencio_off"), ("puedes hablar", "silencio_off"), ("activa la voz", "silencio_off"),
    ("ya puedes hablar", "silencio_off"),
    ("ayuda", "ayuda"), ("¿qué puedes hacer?", "ayuda"), ("¿qué sabes hacer?", "ayuda"), ("¿cómo te uso?", "ayuda"),
    ("hola", "saludo"), ("buenas tardes", "saludo"), ("gracias", "saludo"), ("adiós", "saludo"),
])
def test_ayuda_saludo_y_silencio_se_reconocen(texto, accion):
    i = interpretar(texto, ZONAS)

    assert (i.tipo, i.accion) == ("comando", accion)


@pytest.mark.parametrize("texto", [
    "hubo silencio en el patio", "ayúdame a vigilar el patio", "¿qué puedes decirme del patio?", "habla con el cliente",
    "gracias por la información de las incidencias del patio", "hola, ¿qué pasó en el patio?", "no hables tanto",
    "¿qué es el silencio?", "dime ayuda", "oye", "por favor",
])
def test_frases_parecidas_no_son_ayuda_saludo_ni_silencio(texto):
    assert interpretar(texto, ZONAS).accion not in ("silencio_on", "silencio_off", "ayuda", "saludo")


# ---------------- Tanda 2, Tarea 1: alias de zona configurables ----------------

def test_un_alias_configurado_se_entiende_como_la_zona():
    from app.services.asistente_reglas import configurar_alias

    configurar_alias({"Patio": ("deposito",)})

    assert _t("acerca el deposito") == ("comando", "zoom_in", "Patio", None, False, ())
    assert _t("acerca la camara del deposito") == ("comando", "zoom_in", "Patio", None, False, ())


def test_dos_zonas_nombradas_siguen_siendo_ambiguas_aunque_una_sea_un_alias():
    from app.services.asistente_reglas import configurar_alias

    configurar_alias({"Patio": ("deposito",)})

    assert _t("acerca el deposito y el ingreso") == ("comando", "zoom_in", None, None, False, ("zona",))


def test_sin_alias_configurados_el_deposito_no_es_una_zona():
    from app.services.asistente_reglas import configurar_alias

    configurar_alias({"Patio": ("deposito",)})
    configurar_alias({})

    assert _t("acerca el deposito")[2] is None


# ---------------- Tanda 2, Tarea 3: Telegram (prueba y ultima evidencia) ----------------

def _tg(texto):
    i = interpretar(texto, ZONAS)
    return (i.tipo, i.accion, i.zona, i.faltantes, dict(i.ranuras))


@pytest.mark.parametrize("texto", [
    "manda una prueba a telegram", "envía un mensaje de prueba por telegram", "mándame una prueba al celular",
    "jarvis manda una prueba al telefono", "pásame una prueba por telegram", "envia una prueba al movil",
])
def test_la_prueba_de_telegram(texto):
    assert _tg(texto) == ("comando", "telegram_prueba", None, (), {})


@pytest.mark.parametrize("texto, ranuras", [
    ("manda la última evidencia del patio al celular", {"ultima": True, "zona": "Patio"}),
    ("envía la última foto a telegram", {"ultima": True, "zona": None}),
    ("manda la ultima evidencia del pasillo por telegram", {"ultima": True, "zona": "Pasillo"}),
    ("manda la evidencia 5 al celular", {"numero": 5}),
    ("envía la foto número 12 a telegram", {"numero": 12}),
])
def test_la_evidencia_a_telegram(texto, ranuras):
    assert _tg(texto) == ("comando", "telegram_evidencia", None, (), ranuras)


@pytest.mark.parametrize("texto", [
    "manda la evidencia al celular", "envía una foto a telegram",
    "manda la última evidencia del patio y del ingreso al celular",      # dos zonas: nunca adivina entre dos
    "manda la evidencia 5 y 6 al celular",
])
def test_si_no_se_sabe_cual_evidencia_se_pregunta_el_numero(texto):
    tipo, accion, zona, faltantes, ranuras = _tg(texto)

    assert (tipo, accion, zona, faltantes, ranuras) == ("comando", "telegram_evidencia", None, ("numero",), {})


@pytest.mark.parametrize("texto", [
    "mandé una prueba ayer", "hubo un mensaje de prueba", "¿mandaron una prueba a telegram ayer?",
    "manda un reporte a telegram", "manda la evidencia del patio de ayer al celular",
    "manda la evidencia al celular de juan", "manda una prueba", "manda la última evidencia del patio",
    "manda las evidencias del patio al celular", "envía una prueba a telegram y toma una foto del patio",
])
def test_lo_que_no_es_una_orden_clara_de_telegram_no_lo_es(texto):
    assert _tg(texto)[1] not in ("telegram_prueba", "telegram_evidencia")


def test_configurar_telegram_sigue_prohibido_y_abrir_telegram_sigue_siendo_una_pantalla():
    assert interpretar("configura telegram", ZONAS).tipo == "prohibida"
    assert interpretar("abre telegram", ZONAS).accion == "abrir_pantalla"


# ---------------- Tanda 2, Tarea 5: reporte de incidencias en PDF ----------------

def _rep(texto):
    i = interpretar(texto, ZONAS, ahora=AHORA)
    return (i.tipo, i.accion, i.orden_explicita, i.ranuras.get("minutos", "sin-ranura"), i.faltantes)


@pytest.mark.parametrize("texto, minutos", [
    ("genera el reporte de hoy", None), ("crea un reporte de la última hora", 60),
    ("prepara el reporte de las últimas 3 horas", 180), ("genera un reporte", None),
    ("haz un reporte de hoy", None), ("saca el reporte de los últimos 30 minutos", 30),
    ("jarvis genera el reporte de incidencias de hoy", None), ("genera un reporte en pdf", None),
])
def test_generar_el_reporte(texto, minutos):
    assert _rep(texto) == ("comando", "generar_reporte", True, minutos, ())


@pytest.mark.parametrize("texto", [
    "genera el reporte de ayer", "genera el reporte de personal de hoy", "genera el reporte de la semana pasada",
    "genera el reporte del patio", "genera el reporte de hoy y de la última hora",
    "¿cuántas incidencias hubo en el reporte?", "el reporte de ayer estaba mal", "hay un reporte nuevo",
    "genera los reportes de hoy",
])
def test_lo_que_no_es_pedir_el_reporte_de_incidencias_de_hoy_o_de_unas_horas_va_a_datos(texto):
    assert interpretar(texto, ZONAS, ahora=AHORA).tipo == "datos"


def test_abrir_reportes_sigue_siendo_una_pantalla():
    assert interpretar("abre reportes", ZONAS, ahora=AHORA).accion == "abrir_pantalla"


# ---------------- Tanda 2, Tarea 6: modo ronda ----------------

@pytest.mark.parametrize("texto", [
    "inicia la ronda", "empieza una ronda de vigilancia", "haz una ronda por las cámaras", "da una ronda",
    "jarvis, inicia una ronda por favor", "comienza la ronda", "arranca la ronda",
])
def test_iniciar_la_ronda(texto):
    assert (interpretar(texto, ZONAS).tipo, interpretar(texto, ZONAS).accion) == ("comando", "ronda_iniciar")


@pytest.mark.parametrize("texto", [
    "detén la ronda", "para la ronda", "termina la ronda", "cancela la ronda", "detener la ronda ya",
    "finaliza la ronda por favor",
])
def test_detener_la_ronda(texto):
    assert (interpretar(texto, ZONAS).tipo, interpretar(texto, ZONAS).accion) == ("comando", "ronda_detener")


@pytest.mark.parametrize("texto", [
    "hubo una ronda del guardia en el patio", "¿a qué hora fue la última ronda?", "inicia la ronda del patio",
    "para la ronda de ayer dime qué pasó", "la ronda terminó bien", "da una ronda de aplausos",
])
def test_hablar_de_una_ronda_no_es_ordenarla(texto):
    assert interpretar(texto, ZONAS).accion not in ("ronda_iniciar", "ronda_detener")


def test_cancelar_el_panico_sigue_prohibido():
    assert interpretar("cancela el pánico", ZONAS).tipo == "prohibida"


def test_un_alias_de_varias_palabras_que_contiene_su_sinonimo_se_reconoce_entero():
    from app.services.asistente_reglas import configurar_alias, quitar_zonas

    configurar_alias({"Estacionamiento": ("parqueo norte",)})

    assert quitar_zonas("la ultima evidencia del parqueo norte al celular", ZONAS).split() == \
        ["la", "ultima", "evidencia", "del", "al", "celular"]
    assert _tg("manda la ultima evidencia del parqueo norte al celular") == \
        ("comando", "telegram_evidencia", None, (), {"ultima": True, "zona": "Estacionamiento"})
