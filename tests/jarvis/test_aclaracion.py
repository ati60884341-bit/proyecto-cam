import pytest

from app.jarvis.aclaracion import Aclaracion, GestorDeAclaracion, completar
from app.jarvis.interprete import Intencion
from app.jarvis.normalizador import normalizar
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]

OPCIONES = ({"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-27 11:20:00"},
            {"IdIncidencia": 7, "Zona": "Ingreso", "Tipo": "Fatiga", "FechaHora": "2026-11-27 11:05:00"},
            {"IdIncidencia": 5, "Zona": "Pasillo", "Tipo": "Fatiga", "FechaHora": "2026-11-27 10:40:00"})


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def gestor(reloj):
    return GestorDeAclaracion(reloj)


def ac(faltante, intencion=None, opciones=()):
    intencion = intencion or Intencion("comando", accion="zoom_in", faltantes=(faltante,))
    return Aclaracion(intencion, faltante, tuple(opciones), None, None)


def completa(aclaracion, frase):
    return completar(aclaracion, normalizar(frase), ZONAS)


# ---------------- gestor ----------------

def test_sin_abrir_nada_no_hay_aclaracion(gestor):
    assert gestor.vigente() is None


def test_abrir_deja_una_aclaracion_vigente_10_segundos(gestor, reloj):
    intencion = Intencion("comando", accion="zoom_in", faltantes=("zona",))
    abierta = gestor.abrir(intencion, "zona")

    assert gestor.SEGUNDOS == 10 and gestor.vigente() is abierta
    assert (abierta.intencion, abierta.faltante, abierta.opciones) == (intencion, "zona", ())
    assert (abierta.vence - abierta.creada).total_seconds() == 10
    reloj.avanzar(9)
    assert gestor.vigente() is abierta
    reloj.avanzar(2)
    assert gestor.vigente() is None


def test_abrir_otra_reemplaza_a_la_anterior(gestor):
    gestor.abrir(Intencion("comando", accion="zoom_in", faltantes=("zona",)), "zona")
    segunda = gestor.abrir(Intencion("comando", accion="mover", zona="Patio", faltantes=("direccion",)), "direccion")

    assert gestor.vigente() is segunda


def test_cerrar_la_quita(gestor):
    gestor.abrir(Intencion("comando", accion="zoom_in", faltantes=("zona",)), "zona")
    gestor.cerrar()

    assert gestor.vigente() is None


def test_un_reintento_se_concede_una_sola_vez_y_renueva_los_10_segundos(gestor, reloj):
    gestor.abrir(Intencion("comando", accion="zoom_in", faltantes=("zona",)), "zona")
    reloj.avanzar(8)

    assert gestor.reintento() is True
    reloj.avanzar(8)                                   # 16 s desde la apertura, 8 desde la repregunta
    assert gestor.vigente() is not None
    assert gestor.reintento() is False


def test_el_reintento_sin_aclaracion_no_se_concede(gestor):
    assert gestor.reintento() is False


def test_abrir_reinicia_el_contador_de_reintentos(gestor):
    gestor.abrir(Intencion("comando", accion="zoom_in", faltantes=("zona",)), "zona")
    gestor.reintento()
    gestor.abrir(Intencion("comando", accion="zoom_in", faltantes=("zona",)), "zona")

    assert gestor.reintento() is True


# ---------------- completar: zona ----------------

@pytest.mark.parametrize("frase", ["patio", "el patio", "en el patio", "la camara del patio", "Patio."])
def test_completar_zona(frase):
    r = completa(ac("zona"), frase)

    assert (r.zona, r.faltantes, r.accion, r.inferida) == ("Patio", (), "zoom_in", False)


@pytest.mark.parametrize("frase", ["el patio y el ingreso", "cocina", "derecha", "", "quiero ver todo el patio ahora mismo"])
def test_completar_zona_ambigua_o_desconocida_no_completa(frase):
    assert completa(ac("zona"), frase) is None


def test_completar_zona_de_una_captura_ya_no_es_una_orden_explicita_con_zona_dicha():
    capturar = Intencion("comando", accion="capturar", orden_explicita=True, faltantes=("zona",))

    r = completa(ac("zona", capturar), "patio")

    assert (r.zona, r.orden_explicita) == ("Patio", False)          # 5.2: sin zona dicha en la orden, se confirma


def test_completar_zona_deja_las_demas_faltantes():
    mover = Intencion("comando", accion="mover", faltantes=("zona", "direccion"))

    r = completa(ac("zona", mover), "patio")

    assert (r.zona, r.faltantes) == ("Patio", ("direccion",))


# ---------------- completar: direccion ----------------

@pytest.mark.parametrize("frase, direccion", [("derecha", "derecha"), ("a la izquierda", "izquierda"),
                                              ("hacia arriba", "arriba"), ("un poco abajo", "abajo")])
def test_completar_direccion(frase, direccion):
    mover = Intencion("comando", accion="mover", zona="Patio", faltantes=("direccion",))

    r = completa(ac("direccion", mover), frase)

    assert (r.direccion, r.faltantes, r.zona) == (direccion, (), "Patio")


@pytest.mark.parametrize("frase", ["a la derecha y arriba", "al fondo", "patio", ""])
def test_completar_direccion_ambigua_no_completa(frase):
    mover = Intencion("comando", accion="mover", zona="Patio", faltantes=("direccion",))

    assert completa(ac("direccion", mover), frase) is None


# ---------------- completar: numero ----------------

@pytest.mark.parametrize("frase, numero", [("5", 5), ("la 5", 5), ("numero 12", 12), ("la evidencia 7", 7)])
def test_completar_numero(frase, numero):
    verificar = Intencion("comando", accion="verificar_evidencia", faltantes=("numero",))

    r = completa(ac("numero", verificar), frase)

    assert r.ranuras["numero"] == numero and r.faltantes == ()


@pytest.mark.parametrize("frase", ["cinco", "numero cinco", "5 y 6", "patio", "5 patio"])
def test_completar_numero_solo_acepta_un_digito_suelto(frase):
    verificar = Intencion("comando", accion="verificar_evidencia", faltantes=("numero",))

    assert completa(ac("numero", verificar), frase) is None


# ---------------- completar: eleccion ----------------

def elegir(frase):
    atender = Intencion("comando", accion="atender_incidencias", faltantes=("referencia",))
    return completa(ac("eleccion", atender, OPCIONES), frase)


@pytest.mark.parametrize("frase, id_", [
    ("la primera", 9), ("primera", 9), ("la 1", 9), ("la segunda", 7), ("la 2", 7), ("2", 7), ("la tercera", 5),
    ("la ultima", 5), ("la del patio", 9), ("la de sabotaje", 9), ("la de pasillo", 5),
    ("la de fatiga del ingreso", 7),
])
def test_elegir_una_opcion(frase, id_):
    r = elegir(frase)

    assert r.faltantes == () and r.ranuras["filtros"] == {"alcance": "una", "ids": [id_]}


@pytest.mark.parametrize("frase", ["la 7", "la 4", "la 0", "la de fatiga", "la del patio y la del ingreso", "la primera y la ultima",
                                   "la del estacionamiento", "patio ingreso", "", "cualquiera"])
def test_una_eleccion_ambigua_o_fuera_de_la_lista_no_elige(frase):
    assert elegir(frase) is None


def test_el_gestor_guarda_las_opciones(gestor):
    abierta = gestor.abrir(Intencion("comando", accion="atender_incidencias", faltantes=("referencia",)), "eleccion",
                           OPCIONES)

    assert [o["IdIncidencia"] for o in abierta.opciones] == [9, 7, 5]
