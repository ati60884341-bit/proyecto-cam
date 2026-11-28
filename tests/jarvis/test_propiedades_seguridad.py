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
              "silencio_on": "silencio", "silencio_off": "habla otra vez", "ayuda": "ayuda", "saludo": "hola"}
    directas = {n for n, a in REGISTRO.items() if a.riesgo not in ESCRITURAS}

    assert directas <= set(frases)
    for nombre in directas:
        assert interpretar(frases[nombre], ZONAS).accion == nombre, nombre
