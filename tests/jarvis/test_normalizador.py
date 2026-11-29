import pytest

from app.jarvis.normalizador import normalizar

CASOS = [
    ("Hola, ¿puedes acercar el ingreso?", "acercar el ingreso"),
    ("puedes alejar un poco el estacionamiento por favor", "alejar un poco el estacionamiento"),
    ("mueve la cámara del pasillo a la derecha", "mover la camara del pasillo a la derecha"),
    ("voltea la cámara del ingreso a la izquierda", "voltear la camara del ingreso a la izquierda"),
    ("regresa el zoom a normal en el patio", "regresar el zoom a normal en el patio"),
    # solo la cabeza se lematiza: "tomaron" queda como esta
    ("puedes mostrarme las fotos que se tomaron en el ingreso", "mostrar las fotos que se tomaron en el ingreso"),
    ("acércalo más", "acercar mas"),
    ("regrésalo", "regresar"),
    ("quiero ver todas las cámaras", "ver todas las camaras"),
    ("toma nota de las evidencias del patio", "tomar nota de las evidencias del patio"),
    ("saca una captura del estacionamiento", "sacar una captura del estacionamiento"),
    ("toma una foto del ingreso", "tomar una foto del ingreso"),
    ("¡Sí!", "si"),
    ("cancela", "cancelar"),
    ("gracias", "gracias"),
    ("Buenas, ¿me puedes decir qué pasó?", "decir que paso"),
    ("dime qué pasó en el patio", "decir que paso en el patio"),
    ("Oye, por favor cancela", "cancelar"),
]


@pytest.mark.parametrize("entrada, salida", CASOS)
def test_normalizar(entrada, salida):
    assert normalizar(entrada) == salida


@pytest.mark.parametrize("entrada, _", CASOS)
def test_normalizar_es_idempotente(entrada, _):
    una_vez = normalizar(entrada)

    assert normalizar(una_vez) == una_vez


@pytest.mark.parametrize("palabra", ["dale", "hazlo", "ejecutalo", "olvidalo", "adelante", "acepto", "confirmo"])
def test_las_palabras_de_confirmacion_no_se_lematizan(palabra):
    """'dale' termina en el clitico 'le' y se volveria 'dar'; 'hazlo' se volveria 'hacer'.
    La confirmacion pendiente (Tarea 6) las necesita tal cual."""
    assert normalizar(f"¡{palabra.capitalize()}!") == palabra


def test_una_frase_que_no_empieza_por_un_verbo_conocido_no_se_toca():
    assert normalizar("las fotos del patio") == "las fotos del patio"


def test_solo_se_lematiza_la_cabeza_no_el_resto_de_la_frase():
    assert normalizar("la camara gira a la derecha") == "la camara gira a la derecha"


@pytest.mark.parametrize("entrada", ["", "   ", "¿?", "hola", "por favor"])
def test_una_frase_sin_contenido_queda_vacia(entrada):
    assert normalizar(entrada) == ""


def test_el_normalizador_no_conoce_la_palabra_de_activacion():
    """La quita el nucleo antes de normalizar (quitar_palabra); aqui 'jarvis' es una palabra mas."""
    assert normalizar("jarvis acerca el patio") == "jarvis acerca el patio"


@pytest.mark.parametrize("entrada, esperado", [
    ("apaga la deteccion", "apagar la deteccion"), ("apague la deteccion", "apagar la deteccion"),
    ("desactiva las amenazas", "desactivar las amenazas"), ("desactive las amenazas", "desactivar las amenazas"),
    ("activa la deteccion", "activar la deteccion"), ("enciende la luz", "encender la luz"),
    ("prende la luz", "prender la luz"), ("encienda la luz", "encender la luz"), ("prenda la luz", "prender la luz"),
])
def test_los_verbos_de_encender_y_apagar_se_llevan_al_infinitivo(entrada, esperado):
    assert normalizar(entrada) == esperado


def test_reconectar_se_lleva_al_infinitivo():
    assert normalizar("reconecta la camara del patio") == "reconectar la camara del patio"
    assert normalizar("reconecte la camara") == "reconectar la camara"


@pytest.mark.parametrize("entrada, esperado", [
    ("mira acerca el patio", "acercar el patio"), ("bueno sí", "si"), ("ok toma una foto", "tomar una foto"),
    ("eh, disculpa, aleja el patio", "alejar el patio"), ("entonces cancela", "cancelar"),
    ("oiga abre incidencias", "abrir incidencias"),
])
def test_las_muletillas_de_apertura_se_quitan(entrada, esperado):
    assert normalizar(entrada) == esperado


@pytest.mark.parametrize("entrada, esperado", [
    ("manda una prueba a telegram", "mandar una prueba a telegram"), ("mándame una prueba", "mandar una prueba"),
    ("envía la foto", "enviar la foto"), ("enviame la foto al celular", "enviar la foto al celular"),
    ("pásame la evidencia", "pasar la evidencia"), ("mande una prueba", "mandar una prueba"),
])
def test_mandar_enviar_y_pasar_se_llevan_al_infinitivo(entrada, esperado):
    assert normalizar(entrada) == esperado
