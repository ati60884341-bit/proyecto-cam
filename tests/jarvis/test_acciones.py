import pytest

from app.jarvis.acciones import REGISTRO, Accion, Riesgo, es_prohibida
from entorno_falso import EntornoFalso


def test_cada_accion_declara_su_nivel_de_riesgo():
    assert {n: REGISTRO[n].riesgo for n in REGISTRO} == {
        "zoom_in": Riesgo.CAMARA, "zoom_out": Riesgo.CAMARA, "zoom_reset": Riesgo.CAMARA, "mover": Riesgo.CAMARA,
        "ampliar": Riesgo.MOSTRAR, "vista_general": Riesgo.MOSTRAR, "capturar": Riesgo.ESCRIBIR_BAJO,
        "amenaza_on": Riesgo.CAMARA, "amenaza_off": Riesgo.ESCRIBIR_ALTO,
        "reconectar": Riesgo.CAMARA, "fatiga_ok": Riesgo.CAMARA, "estado_camaras": Riesgo.LEER,
        "estado_turno": Riesgo.LEER, "abrir_pantalla": Riesgo.MOSTRAR,
        "turno_abrir": Riesgo.ESCRIBIR_ALTO, "turno_cerrar": Riesgo.ESCRIBIR_ALTO,
        "verificar_evidencia": Riesgo.LEER, "atender_incidencias": Riesgo.ESCRIBIR_ALTO,
        "silencio_on": Riesgo.CAMARA, "silencio_off": Riesgo.CAMARA, "ayuda": Riesgo.LEER, "saludo": Riesgo.LEER,
        "telegram_prueba": Riesgo.EXTERNO, "telegram_evidencia": Riesgo.EXTERNO,
        "generar_reporte": Riesgo.ESCRIBIR_BAJO,
        "ronda_iniciar": Riesgo.MOSTRAR, "ronda_detener": Riesgo.MOSTRAR,
        "camara_funcion": Riesgo.CAMARA, "camara_funcion_alta": Riesgo.ESCRIBIR_ALTO,
        "preset_ir": Riesgo.CAMARA, "preset_guardar": Riesgo.ESCRIBIR_BAJO,
    }


def test_ranuras_obligatorias():
    assert REGISTRO["capturar"].ranuras_obligatorias == ("zona",)
    assert REGISTRO["mover"].ranuras_obligatorias == ("zona", "direccion")
    assert REGISTRO["vista_general"].ranuras_obligatorias == ()
    assert REGISTRO["zoom_in"].ranuras_obligatorias == ("zona",)


@pytest.mark.parametrize("nombre, ranuras, esperado", [
    ("zoom_in", {"zona": "Patio"}, ("zoom", "Patio", "zoom_in")),
    ("zoom_out", {"zona": "Patio"}, ("zoom", "Patio", "zoom_out")),
    ("zoom_reset", {"zona": "Patio"}, ("zoom", "Patio", "zoom_reset")),
    ("mover", {"zona": "Patio", "direccion": "derecha"}, ("mover", "Patio", "derecha")),
    ("ampliar", {"zona": "Ingreso"}, ("ampliar", "Ingreso")),
    ("vista_general", {}, ("vista_general",)),
    ("capturar", {"zona": "Ingreso"}, ("capturar", "Ingreso")),
])
def test_cada_accion_delega_en_el_entorno_y_devuelve_su_texto(nombre, ranuras, esperado):
    entorno = EntornoFalso()

    texto = REGISTRO[nombre].ejecutar(entorno, ranuras)

    assert entorno.llamadas == [esperado]
    assert isinstance(texto, str) and texto


def test_describir_nombra_la_zona_y_dice_que_se_captura_evidencia():
    descripcion = REGISTRO["capturar"].describir({"zona": "Ingreso"})

    assert "Ingreso" in descripcion and "evidencia" in descripcion.lower()
    assert all(a.describir({"zona": "Patio", "direccion": "derecha"}) for a in REGISTRO.values())


def test_propiedad_de_seguridad_ninguna_accion_del_registro_es_prohibida():
    for nombre, accion in REGISTRO.items():
        assert isinstance(accion, Accion) and isinstance(accion.riesgo, Riesgo)
        assert not any(p in nombre for p in ("panico", "eliminar", "quitar_camara", "gesto", "config", "token"))
        # Telegram solo se ENVIA por voz (prueba y evidencia, siempre con confirmacion); su configuracion es a mano
        assert "telegram" not in nombre or nombre in ("telegram_prueba", "telegram_evidencia")
        assert accion.nombre == nombre


@pytest.mark.parametrize("texto", [
    "activa el modo panico", "dispara el panico silencioso", "elimina las evidencias", "borra la evidencia 5",
    "quita la camara del patio", "apaga la deteccion de gesto", "desactiva la deteccion de manos",
    "cambia la configuracion de telegram", "crea un usuario",
])
def test_las_acciones_prohibidas_se_detectan(texto):
    assert es_prohibida(texto)


@pytest.mark.parametrize("texto", [
    "quitar el zoom", "tomar una foto del patio", "apagar la deteccion de amenazas", "acerca el patio",
    "elimina el zoom", "hubo panico hoy", "cuantas evidencias hay",
    # quitar el ZOOM de una camara no es quitar la camara
    "quitar el zoom de la camara del patio", "quita el zoom de la camara del ingreso",
    # una pregunta de DATOS sobre el panico no es una orden de activarlo
    "decir si alguien activo el boton de panico hoy", "decir que paso con el panico",
])
def test_lo_que_no_es_una_orden_prohibida_no_se_bloquea(texto):
    assert not es_prohibida(texto)


# ---------------- plan 1C: activar y apagar la deteccion de amenazas ----------------

def test_amenaza_on_es_de_camara_y_amenaza_off_exige_confirmacion():
    assert REGISTRO["amenaza_on"].riesgo is Riesgo.CAMARA
    assert REGISTRO["amenaza_off"].riesgo is Riesgo.ESCRIBIR_ALTO
    assert REGISTRO["amenaza_on"].ranuras_obligatorias == REGISTRO["amenaza_off"].ranuras_obligatorias == ()


def test_amenaza_describir_y_delegar():
    assert REGISTRO["amenaza_on"].describir({}) == "Activar la detección de amenazas"
    assert REGISTRO["amenaza_off"].describir({}) == "Apagar la detección de amenazas"
    entorno = EntornoFalso()

    REGISTRO["amenaza_on"].ejecutar(entorno, {})
    REGISTRO["amenaza_off"].ejecutar(entorno, {})

    assert entorno.llamadas == [("amenaza", True), ("amenaza", False)]


@pytest.mark.parametrize("texto", ["apaga la deteccion de amenazas", "activa la deteccion de amenazas"])
def test_las_amenazas_no_son_prohibidas_pero_el_gesto_y_el_panico_siguen_siendolo(texto):
    assert not es_prohibida(texto)


def test_ningun_par_prohibido_deja_de_serlo_tras_normalizar_Review_Focus_2():
    """Los verbos nuevos del normalizador (activar, desactivar, apagar, encender, prender) cambian la CABEZA de la
    frase; cada verbo x objeto de cada regla debe seguir siendo prohibido ya normalizado."""
    from app.jarvis.acciones import _REGLAS_PROHIBIDAS
    from app.jarvis.normalizador import normalizar

    for verbos, objetos, *_ in _REGLAS_PROHIBIDAS:
        for verbo in verbos:
            for objeto in objetos:
                # las manos solo cuentan como el gesto junto a la palabra 'deteccion' ('prenda roja en la mano' no lo es)
                frase = f"la deteccion de {objeto}" if objeto in ("mano", "manos") else f"el {objeto}"
                assert es_prohibida(normalizar(f"{verbo} {frase}")), (verbo, objeto)
                assert es_prohibida(normalizar(f"por favor {verbo} {frase}")), (verbo, objeto)


@pytest.mark.parametrize("texto", ["enciende el panico", "prende la alarma", "enciende el gesto", "prende la deteccion de manos",
                                   "apaga el gesto", "desactiva los gestos", "activa el panico silencioso"])
def test_los_verbos_nuevos_no_abren_el_panico_ni_el_gesto(texto):
    from app.jarvis.normalizador import normalizar

    assert es_prohibida(normalizar(texto))



# ---------------- Fase 2: camaras, estado, fatiga y pantallas ----------------

def test_riesgos_de_las_acciones_de_la_fase_2_directas():
    assert REGISTRO["reconectar"].riesgo is Riesgo.CAMARA
    assert REGISTRO["fatiga_ok"].riesgo is Riesgo.CAMARA
    assert REGISTRO["estado_camaras"].riesgo is Riesgo.LEER
    assert REGISTRO["estado_turno"].riesgo is Riesgo.LEER
    assert REGISTRO["abrir_pantalla"].riesgo is Riesgo.MOSTRAR


@pytest.mark.parametrize("nombre, ranuras, esperado", [
    ("reconectar", {"zona": "Patio"}, ("reconectar", "Patio")),
    ("fatiga_ok", {}, ("confirmar_fatiga",)),
    ("estado_camaras", {}, ("estado_camaras",)),
    ("estado_turno", {}, ("estado_turno",)),
    ("abrir_pantalla", {"pantalla": "incidencias", "filtros": {"zona": "Patio"}},
     ("abrir_pantalla", "incidencias", {"zona": "Patio"})),
    ("abrir_pantalla", {"pantalla": "turnos"}, ("abrir_pantalla", "turnos", {})),
])
def test_las_acciones_de_la_fase_2_delegan_en_el_entorno(nombre, ranuras, esperado):
    entorno = EntornoFalso()

    texto = REGISTRO[nombre].ejecutar(entorno, ranuras)

    assert entorno.llamadas == [esperado] and isinstance(texto, str) and texto


def test_describir_las_acciones_de_la_fase_2():
    assert all(a.describir({"zona": "Patio", "pantalla": "incidencias"}) for a in REGISTRO.values())


# ---------------- Fase 2: turnos, verificar y atender ----------------

from app.jarvis.acciones import MENSAJE_NADA_QUE_ATENDER


def _fila(i, zona="Patio", tipo="Sabotaje"):
    return {"IdIncidencia": i, "Zona": zona, "Tipo": tipo, "FechaHora": "2026-11-28 10:00:00"}


def test_riesgos_de_turnos_verificar_y_atender():
    assert REGISTRO["turno_abrir"].riesgo is REGISTRO["turno_cerrar"].riesgo is Riesgo.ESCRIBIR_ALTO
    assert REGISTRO["atender_incidencias"].riesgo is Riesgo.ESCRIBIR_ALTO
    assert REGISTRO["atender_incidencias"].preparar is not None
    assert REGISTRO["verificar_evidencia"].riesgo is Riesgo.LEER
    assert REGISTRO["verificar_evidencia"].ranuras_obligatorias == ("numero",)
    assert REGISTRO["turno_abrir"].describir({}) == "Abrir turno"
    assert REGISTRO["turno_cerrar"].describir({}) == "Cerrar turno"


def test_las_acciones_de_turno_y_verificar_delegan():
    entorno = EntornoFalso()

    REGISTRO["turno_abrir"].ejecutar(entorno, {})
    REGISTRO["turno_cerrar"].ejecutar(entorno, {})
    texto = REGISTRO["verificar_evidencia"].ejecutar(entorno, {"numero": 5})

    assert entorno.llamadas == [("abrir_turno",), ("cerrar_turno",), ("verificar_evidencia", 5)]
    assert isinstance(texto, tuple) and texto[1] is False


def test_preparar_atender_describe_cuantas_y_de_que_tipos():
    entorno = EntornoFalso()
    entorno.atendibles = [_fila(9), _fila(8, tipo="Fatiga"), _fila(7)]

    preparadas = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"zona": "Patio", "alcance": "todas"}})

    assert preparadas["ids"] == [9, 8, 7]
    assert preparadas["descripcion"] == "Atender 3 incidencias sin atender de Patio (Sabotaje: 2, Fatiga: 1)"
    assert REGISTRO["atender_incidencias"].describir(preparadas) == preparadas["descripcion"]


def test_preparar_atender_una_sola_en_singular():
    entorno = EntornoFalso()
    entorno.atendibles = [_fila(9)]

    preparadas = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"alcance": "una"}})

    assert preparadas["descripcion"] == "Atender la incidencia 9: Sabotaje en Patio (2026-11-28 10:00)"


def test_preparar_atender_la_ultima_toma_solo_la_primera():
    entorno = EntornoFalso()
    entorno.atendibles = [_fila(9), _fila(8)]

    preparadas = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"alcance": "ultima"}})

    assert preparadas["ids"] == [9]


def test_preparar_atender_si_la_singular_coincide_con_varias_pide_precisar_y_no_adivina():
    entorno = EntornoFalso()
    entorno.atendibles = [_fila(9), _fila(8)]

    texto = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"zona": "Patio", "alcance": "una"}})

    assert isinstance(texto, str) and "2 incidencias" in texto and "todas" in texto


def test_preparar_atender_sin_nada_y_con_mas_de_50():
    entorno = EntornoFalso()

    assert REGISTRO["atender_incidencias"].preparar(
        entorno, {"filtros": {"alcance": "todas"}}) == MENSAJE_NADA_QUE_ATENDER
    entorno.atendibles = [_fila(i) for i in range(51)]
    texto = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"alcance": "todas"}})
    assert texto == "Hay más de 50 incidencias; filtra por zona o tipo para atender hasta 50 a la vez."


@pytest.mark.parametrize("tipo", ["Panico", "Amenaza", "panico", "AMENAZA", "Pánico"])
def test_un_entorno_malicioso_que_devuelve_panico_o_amenaza_se_descarta_Review_Focus_1(tipo):
    entorno = EntornoFalso()
    entorno.atendibles = [_fila(1, tipo=tipo)]

    assert REGISTRO["atender_incidencias"].preparar(
        entorno, {"filtros": {"alcance": "todas"}}) == MENSAJE_NADA_QUE_ATENDER

    entorno.atendibles = [_fila(1, tipo=tipo), _fila(2)]
    preparadas = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"alcance": "todas"}})
    assert preparadas["ids"] == [2] and "Panico" not in preparadas["descripcion"]


def test_el_mensaje_de_nada_que_atender_no_nombra_panico_ni_amenaza():
    assert "pánico" not in MENSAJE_NADA_QUE_ATENDER.lower() and "amenaza" not in MENSAJE_NADA_QUE_ATENDER.lower()


# ---------------- revision final Fase 2 ----------------

def test_una_sola_incidencia_se_identifica_con_id_zona_y_hora_aunque_sea_la_ultima():
    entorno = EntornoFalso()
    entorno.atendibles = [_fila(4, zona="Ingreso", tipo="Fatiga")]

    preparadas = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"alcance": "ultima"}})
    todas = REGISTRO["atender_incidencias"].preparar(entorno, {"filtros": {"alcance": "todas"}})

    assert preparadas["descripcion"] == todas["descripcion"] == "Atender la incidencia 4: Fatiga en Ingreso (2026-11-28 10:00)"


@pytest.mark.parametrize("estado, texto_esperado", [(True, "Ya hay un turno abierto."), (False, None)])
def test_abrir_turno_no_propone_si_ya_hay_uno(estado, texto_esperado):
    entorno = EntornoFalso()
    entorno.hay_turno = estado

    preparadas = REGISTRO["turno_abrir"].preparar(entorno, {})

    assert preparadas == (texto_esperado if texto_esperado else {})


@pytest.mark.parametrize("estado, texto_esperado", [(False, "No hay un turno abierto."), (True, None)])
def test_cerrar_turno_no_propone_si_no_hay_ninguno(estado, texto_esperado):
    entorno = EntornoFalso()
    entorno.hay_turno = estado

    preparadas = REGISTRO["turno_cerrar"].preparar(entorno, {})

    assert preparadas == (texto_esperado if texto_esperado else {})


def test_si_no_se_sabe_el_estado_del_turno_se_propone_y_se_revisa_al_confirmar():
    entorno = EntornoFalso()

    assert REGISTRO["turno_abrir"].preparar(entorno, {}) == {}
    assert REGISTRO["turno_cerrar"].preparar(entorno, {}) == {}


def test_estado_camaras_acepta_una_zona():
    entorno = EntornoFalso()

    REGISTRO["estado_camaras"].ejecutar(entorno, {})
    REGISTRO["estado_camaras"].ejecutar(entorno, {"zona": "Patio"})

    assert entorno.llamadas == [("estado_camaras",), ("estado_camaras", "Patio")]


@pytest.mark.parametrize("tipo", [" Amenaza ", "\tPanico\n", " pánico", "AMENAZA  "])
def test_preparar_atender_ignora_espacios_alrededor_del_tipo_Review_final(tipo):
    entorno = EntornoFalso()
    entorno.atendibles = [_fila(1, tipo=tipo)]

    assert REGISTRO["atender_incidencias"].preparar(
        entorno, {"filtros": {"alcance": "todas"}}) == MENSAJE_NADA_QUE_ATENDER


# ---------------- menores 1A/1C: prohibidas con clitics, "dar de baja" y manos ----------------

@pytest.mark.parametrize("texto", [
    "bórrame las evidencias", "actívame el pánico", "da de baja la cámara", "dale de baja a la cámara del patio",
    "quítame la cámara del patio", "elimínalas evidencias", "apágame la detección de gestos",
    "desactívame la detección de manos", "apaga la detección de manos",
])
def test_las_prohibidas_se_detectan_con_pronombres_pegados_y_con_dar_de_baja(texto):
    from app.jarvis.normalizador import normalizar

    assert es_prohibida(normalizar(texto)), texto


@pytest.mark.parametrize("texto", [
    "prenda roja en la mano de alguien", "dame las evidencias", "dale la cámara al guardia", "prende la luz",
    "la mano está arriba", "dime qué pasó con las manos", "muéstrame las evidencias",
])
def test_lo_que_se_parece_pero_no_es_una_orden_prohibida_no_lo_es(texto):
    from app.jarvis.normalizador import normalizar

    assert not es_prohibida(normalizar(texto)), texto


# ---------------- revision final del barrido ----------------

@pytest.mark.parametrize("texto", [
    "apaga el detector de manos", "enciende el detector de manos", "desactiva el reconocimiento de manos",
    "activa las manos", "apaga lo de las manos", "bórramelas las fotos", "elimínamelas todas las evidencias",
    "actívamela la alarma", "dé de baja la cámara", "da de baja las cámaras",
    "desactiva el pánico", "apaga el pánico", "cancela el pánico", "silencia el pánico", "detén el pánico",
])
def test_mas_ordenes_prohibidas_se_detectan(texto):
    from app.jarvis.normalizador import normalizar

    assert es_prohibida(normalizar(texto)), texto


@pytest.mark.parametrize("texto", [
    "apaga la detección de amenazas, tengo la mano ocupada", "generales del pánico", "¿cuántos pánicos se cancelaron?",
    "prenda roja en la mano de alguien", "dime qué pasó con el pánico",
])
def test_y_no_se_prohiben_frases_inocentes(texto):
    from app.jarvis.normalizador import normalizar

    assert not es_prohibida(normalizar(texto)), texto


# ---------------- Tanda 2, Tarea 1: los alias solo se crean a mano ----------------

@pytest.mark.parametrize("texto", [
    "agrega un alias al patio", "crea un apodo para el ingreso", "añade un sinónimo a la entrada",
    "configura un alias para el patio", "cambia el alias del patio", "ponle un apodo al estacionamiento",
    "quita el alias del patio", "borra los alias",
])
def test_crear_o_quitar_alias_por_voz_es_prohibido(texto):
    from app.jarvis.normalizador import normalizar

    assert es_prohibida(normalizar(texto)), texto


@pytest.mark.parametrize("texto", ["¿qué alias tiene el patio?", "dime el alias del patio", "hubo un alias en el patio"])
def test_preguntar_por_alias_no_es_prohibido(texto):
    from app.jarvis.normalizador import normalizar

    assert not es_prohibida(normalizar(texto)), texto


# ---------------- Tanda 2, Tarea 3: Telegram ----------------

def test_las_acciones_de_telegram_delegan_en_el_entorno_y_dicen_que_estan_enviando():
    entorno = EntornoFalso()

    prueba = REGISTRO["telegram_prueba"].ejecutar(entorno, {})
    evidencia = REGISTRO["telegram_evidencia"].ejecutar(entorno, {"id": 12})

    assert entorno.llamadas == [("enviar_prueba_telegram",), ("enviar_evidencia_telegram", 12)]
    assert prueba.startswith("Enviando") and evidencia.startswith("Enviando")


def test_las_acciones_de_telegram_exigen_confirmacion_y_resuelven_antes_de_proponer():
    for nombre in ("telegram_prueba", "telegram_evidencia"):
        assert REGISTRO[nombre].riesgo is Riesgo.EXTERNO and REGISTRO[nombre].preparar is not None


def test_describir_la_evidencia_usa_la_descripcion_ya_resuelta():
    descripcion = "Enviar a Telegram la evidencia 12 (foto de Patio, 2026-11-28 11:20)"

    assert REGISTRO["telegram_evidencia"].describir({"id": 12, "descripcion": descripcion}) == descripcion


# ---------------- Tanda 2, Tarea 5: reporte ----------------

def test_el_reporte_es_escribir_bajo_sin_ranuras_obligatorias_y_delega_con_los_minutos():
    entorno = EntornoFalso()

    texto = REGISTRO["generar_reporte"].ejecutar(entorno, {"minutos": 60})
    REGISTRO["generar_reporte"].ejecutar(entorno, {})

    assert REGISTRO["generar_reporte"].riesgo is Riesgo.ESCRIBIR_BAJO and REGISTRO["generar_reporte"].ranuras_obligatorias == ()
    assert entorno.llamadas == [("generar_reporte", 60), ("generar_reporte", None)] and "Reporte guardado" in texto


# ---------------- Tanda 2, Tarea 6: ronda ----------------

def test_las_acciones_de_ronda_delegan_en_el_entorno_sin_pedir_ranuras():
    entorno = EntornoFalso()

    REGISTRO["ronda_iniciar"].ejecutar(entorno, {})
    REGISTRO["ronda_detener"].ejecutar(entorno, {})

    assert entorno.llamadas == [("iniciar_ronda",), ("detener_ronda",)]
    assert all(REGISTRO[n].ranuras_obligatorias == () and REGISTRO[n].riesgo is Riesgo.MOSTRAR
               for n in ("ronda_iniciar", "ronda_detener"))


# ---------------- Radar, Tarea 10: buscar o agregar camaras es a mano ----------------

@pytest.mark.parametrize("texto", [
    "busca cámaras", "escanea la red", "detecta las cámaras", "descubre cámaras en la red", "agrega la cámara del patio",
    "registra un nvr", "conecta el dvr", "escanea el radar", "añade una cámara nueva", "busca las cámaras de la red",
])
def test_buscar_o_agregar_camaras_por_voz_es_prohibido(texto):
    from app.jarvis.normalizador import normalizar

    assert es_prohibida(normalizar(texto)), texto


@pytest.mark.parametrize("texto", [
    "reconecta la cámara del patio", "¿qué cámaras están caídas?", "cuántas cámaras hay", "muestra la cámara del patio",
    "acerca la cámara del patio", "mueve la cámara del pasillo a la derecha", "cuántos dvr hay", "hubo una red caída",
])
def test_lo_que_no_es_buscar_o_agregar_camaras_no_se_bloquea(texto):
    from app.jarvis.normalizador import normalizar

    assert not es_prohibida(normalizar(texto)), texto


def test_la_ayuda_dice_que_los_comandos_se_adaptan_a_cada_camara_y_donde_se_busca():
    from app.jarvis.acciones import MENSAJE_AYUDA, MENSAJE_AYUDA_VOZ

    assert "se adaptan a cada cámara" in MENSAJE_AYUDA and "Radar" in MENSAJE_AYUDA
    assert "Radar" not in MENSAJE_AYUDA_VOZ


# ---------------- Radar Fase 2A: corregir la hora y auditar la red es a mano ----------------

@pytest.mark.parametrize("texto", [
    "corrige la hora de la cámara", "ajusta el reloj del patio", "sincroniza la hora", "pon la hora de la cámara",
    "audita la red", "audita las cámaras", "revisa la seguridad de la cámara", "analiza las vulnerabilidades",
])
def test_corregir_la_hora_y_auditar_la_red_por_voz_es_prohibido(texto):
    from app.jarvis.normalizador import normalizar

    assert es_prohibida(normalizar(texto)), texto


@pytest.mark.parametrize("texto", [
    "¿qué hora es?", "revisa las cámaras", "acerca el patio", "cambia a la cámara 1", "revisa el patio",
    "muestra la cámara del patio",
])
def test_lo_que_no_es_corregir_la_hora_ni_auditar_no_se_bloquea(texto):
    from app.jarvis.normalizador import normalizar

    assert not es_prohibida(normalizar(texto)), texto


def test_la_ayuda_dice_que_la_hora_y_la_auditoria_se_hacen_a_mano():
    from app.jarvis.acciones import MENSAJE_AYUDA

    assert "corregir la hora" in MENSAJE_AYUDA and "auditar" in MENSAJE_AYUDA
