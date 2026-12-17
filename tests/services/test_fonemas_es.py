"""Convertidor propio de texto en espanol a fonemas (IPA) para las voces Piper.
Reemplaza a espeak-ng (GPL): el codigo y las reglas son nuestros."""
import pytest

from app.services.fonemas_es import a_fonemas, numero_a_palabras


@pytest.mark.parametrize("texto, esperado", [
    ("hola", "ˈola"),
    ("casa", "kˈasa"),
    ("mañana", "maɲˈana"),
    ("queso", "kˈeso"),
    ("perro", "pˈero"),
    ("caro", "kˈaɾo"),
    ("rojo", "rˈoxo"),
    ("chico", "tʃˈiko"),
    ("llave", "ʝˈaβe"),
    ("gato", "ɡˈato"),
    ("lago", "lˈaɣo"),
    ("dado", "dˈaðo"),
    ("lobo", "lˈoβo"),
    ("bueno", "bwˈeno"),
    ("jamás", "xamˈas"),
    ("teléfono", "telˈefono"),
    ("camión", "kamjˈon"),
    ("papel", "papˈel"),
    ("casas", "kˈasas"),
    ("hay", "ˈai"),
    ("guerra", "ɡˈera"),
    ("pingüino", "piŋɡwˈino"),
    ("examen", "eksˈamen"),
])
def test_palabras_sueltas_en_variante_latinoamericana(texto, esperado):
    assert a_fonemas(texto) == esperado


def test_la_variante_de_espana_distingue_c_z_y_ll():
    assert a_fonemas("cielo", variante="es") == "θjˈelo"
    assert a_fonemas("llave", variante="es") == "ʎˈaβe"
    assert a_fonemas("cielo") == "sjˈelo"


def test_la_puntuacion_se_conserva_y_los_espacios_separan_palabras():
    assert a_fonemas("hola, señor.") == "ˈola, seɲˈoɾ."


def test_mayusculas_y_signos_de_apertura_no_cambian_el_resultado():
    assert a_fonemas("¿Hola?") == "ˈola?"
    assert a_fonemas("CASA") == a_fonemas("casa")


def test_articulos_y_preposiciones_van_sin_acento_para_no_sonar_entrecortado():
    assert a_fonemas("el patio en la noche") == "el pˈatjo en la nˈotʃe"
    assert a_fonemas("que") == "ke"
    assert a_fonemas("sol") == "sˈol"       # una palabra con contenido si lleva acento


def test_los_numeros_se_dicen_como_palabras():
    assert a_fonemas("3") == a_fonemas("tres")


def test_un_simbolo_raro_se_ignora_sin_romper():
    assert a_fonemas("hola @ casa") == "ˈola kˈasa"
    assert a_fonemas("") == ""


@pytest.mark.parametrize("numero, palabras", [
    (0, "cero"), (1, "uno"), (15, "quince"), (21, "veintiuno"), (30, "treinta"),
    (31, "treinta y uno"), (100, "cien"), (101, "ciento uno"), (555, "quinientos cincuenta y cinco"),
    (1000, "mil"), (2025, "dos mil veinticinco"), (21000, "veintiun mil"),
    (1000000, "un millon"),
])
def test_numero_a_palabras(numero, palabras):
    assert numero_a_palabras(numero) == palabras
