import pytest

from app.jarvis.acciones import REGISTRO, Accion, Riesgo, es_prohibida
from entorno_falso import EntornoFalso


def test_cada_accion_declara_su_nivel_de_riesgo():
    assert {n: REGISTRO[n].riesgo for n in REGISTRO} == {
        "zoom_in": Riesgo.CAMARA, "zoom_out": Riesgo.CAMARA, "zoom_reset": Riesgo.CAMARA, "mover": Riesgo.CAMARA,
        "ampliar": Riesgo.MOSTRAR, "vista_general": Riesgo.MOSTRAR, "capturar": Riesgo.ESCRIBIR_BAJO,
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
