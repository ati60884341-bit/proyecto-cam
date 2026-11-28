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
        assert not any(p in nombre for p in ("panico", "eliminar", "quitar_camara", "gesto", "telegram"))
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
                assert es_prohibida(normalizar(f"{verbo} el {objeto}")), (verbo, objeto)
                assert es_prohibida(normalizar(f"por favor {verbo} el {objeto}")), (verbo, objeto)


@pytest.mark.parametrize("texto", ["enciende el panico", "prende la alarma", "enciende el gesto", "prende las manos",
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
