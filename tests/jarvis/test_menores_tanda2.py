"""Menores de la revision final de la Tanda 2: rechazos al confirmar (#4), voz de la propuesta (#5) y numeros en
palabras en Telegram (#11)."""
import pytest

from app.jarvis.acciones import Rechazo
from guion import nuevo_guion

EVIDENCIA = "jarvis manda la última evidencia del patio al celular"


class _FalloAlEnviar:
    """Entorno cuyo envio de la evidencia se rechaza al CONFIRMAR (la evidencia cambio entre la propuesta y el «sí»)."""


def _con_rechazo(mensaje):
    g, entorno = nuevo_guion()
    entorno.rechazo_telegram = mensaje
    return g, entorno


# ---------------- #4: un rechazo al confirmar no es una confirmacion exitosa ----------------

def test_si_la_evidencia_ya_no_se_puede_enviar_al_confirmar_el_resultado_es_un_error_con_el_motivo():
    g, entorno = _con_rechazo("La evidencia 12 fue alterada o reemplazada (la firma SHA-256 no coincide): no la envío.")
    g.dice(EVIDENCIA, "voz")

    r = g.dice("jarvis sí", "voz")

    assert r.tipo == "error" and r.texto_pantalla.startswith("La evidencia 12 fue alterada")
    assert r.texto_hablado == r.texto_pantalla and entorno.llamadas == []


def test_un_rechazo_de_una_evidencia_sensible_sigue_siendo_mudo_en_voz():
    sensible = {"id": 12, "zona": "Pasillo", "tipo": "Panico", "fecha": "2026-11-28 10:50", "sensible": True}
    g, entorno = nuevo_guion(evidencia_telegram=sensible)
    entorno.rechazo_telegram = "No existe la evidencia 12."
    g.dice("jarvis manda la última evidencia del pasillo al celular", "voz")

    r = g.dice("jarvis sí", "voz")

    assert r.tipo == "error" and r.sensible and r.texto_hablado == "La información está en pantalla."
    assert r.texto_pantalla == "No existe la evidencia 12."


def test_un_rechazo_no_es_un_error_tecnico_y_no_deja_pendiente():
    g, _ = _con_rechazo("No existe la evidencia 12.")
    g.dice(EVIDENCIA, "voz")
    g.dice("jarvis sí", "voz")

    assert g.jarvis.pendiente() is None and g.dice("jarvis sí", "voz").tipo == "ignorado"


def test_rechazo_es_una_excepcion_con_el_mensaje():
    assert str(Rechazo("motivo")) == "motivo" and isinstance(Rechazo("x"), Exception)


# ---------------- #5: la voz de una evidencia NO sensible no lee el tipo ni la fecha completa ----------------

def test_la_voz_de_la_propuesta_de_una_evidencia_normal_no_dice_tipo_ni_fecha_completa():
    g, _ = nuevo_guion()

    propuesta = g.dice(EVIDENCIA, "voz")

    assert "Sabotaje" in propuesta.texto_pantalla and "2026-11-28 11:20" in propuesta.texto_pantalla
    assert propuesta.texto_hablado == "Enviar a Telegram la evidencia 12 de Patio. ¿Lo hago?"
    assert "Sabotaje" not in propuesta.texto_hablado and "2026" not in propuesta.texto_hablado


def test_la_pantalla_sigue_diciendo_todo_y_la_voz_de_una_sugerencia_no_cambia():
    g, _ = nuevo_guion(pendientes=[{"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje",
                                    "FechaHora": "2026-11-28 11:20:00"}])

    r = g.dice("jarvis ¿qué me recomiendas?", "voz")

    assert r.texto_hablado == f"{r.texto_pantalla.split(' Di «jarvis')[0]}"      # sin descripcion hablada aparte


# ---------------- #11: un numero en palabras no se adivina: se pregunta el numero ----------------

@pytest.mark.parametrize("frase", ["manda la evidencia cinco al celular", "envía la foto número tres a telegram",
                                   "manda la evidencia treinta al celular"])
def test_un_numero_en_palabras_pide_el_numero_en_digitos(frase):
    g, entorno = nuevo_guion()

    r = g.dice(frase)

    assert (r.tipo, r.texto_pantalla) == ("faltante", "Indica el número de la evidencia.") and entorno.lecturas == []


def test_una_foto_sigue_siendo_una_foto_y_no_el_numero_uno():
    from app.jarvis.interprete import interpretar

    i = interpretar("manda una foto de la ultima evidencia del patio al celular", ["Ingreso", "Patio"])

    assert i.ranuras == {"ultima": True, "zona": "Patio"} and i.faltantes == ()
