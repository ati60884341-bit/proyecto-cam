import json
from datetime import datetime
from pathlib import Path

from scripts import evaluar_asistente as ev

AHORA = datetime(2026, 11, 27, 12, 0)
DATASET = Path(__file__).resolve().parents[2] / "scripts" / "data" / "preguntas_asistente.json"


class ClienteFalso:
    def __init__(self, *respuestas):
        self._respuestas = list(respuestas)

    def chat(self, mensajes, herramientas=None):
        return self._respuestas.pop(0)


def _llamada(nombre, argumentos):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": nombre, "arguments": argumentos}}]}


def _pregunta(herramienta, **argumentos):
    return {"pregunta": "p", "herramienta": herramienta, "argumentos": argumentos}


def test_evaluar_cuenta_herramienta_y_argumentos_por_separado():
    preguntas = [
        _pregunta("listar_incidencias", zona="Patio", minutos_atras=60),   # todo bien
        _pregunta("listar_incidencias", zona="Patio", minutos_atras=60),   # herramienta bien, args mal
        _pregunta("listar_incidencias", zona="Patio"),                     # herramienta mal
    ]
    cliente = ClienteFalso(
        _llamada("listar_incidencias", {"zona": "patio", "minutos_atras": 60}),
        _llamada("listar_incidencias", {"zona": "Patio", "minutos_atras": 30}),
        _llamada("listar_evidencias", {"zona": "Patio"}),
    )

    r = ev.evaluar(preguntas, cliente, AHORA)

    assert (r["total"], r["herramienta_correcta"], r["argumentos_correctos"]) == (3, 2, 1)
    assert [d["herramienta_ok"] for d in r["detalle"]] == [True, True, False]
    assert [d["argumentos_ok"] for d in r["detalle"]] == [True, False, False]


def test_evaluar_ignora_argumentos_extra_como_limite():
    cliente = ClienteFalso(_llamada("listar_incidencias", {"zona": "Patio", "limite": 5}))

    r = ev.evaluar([_pregunta("listar_incidencias", zona="Patio")], cliente, AHORA)

    assert r["argumentos_correctos"] == 1


def test_evaluar_pregunta_sin_herramienta_cuenta_como_fallo():
    cliente = ClienteFalso({"role": "assistant", "content": "No sé"})

    r = ev.evaluar([_pregunta("listar_incidencias")], cliente, AHORA)

    assert (r["herramienta_correcta"], r["argumentos_correctos"]) == (0, 0)
    assert r["detalle"][0]["elegida"] is None


def test_evaluar_calcula_latencia_mediana():
    relojes = iter([0.0, 1.0, 10.0, 13.0, 20.0, 22.0])  # duraciones 1, 3, 2
    cliente = ClienteFalso(*[_llamada("listar_incidencias", {})] * 3)

    r = ev.evaluar([_pregunta("listar_incidencias")] * 3, cliente, AHORA, reloj=lambda: next(relojes))

    assert r["latencia_mediana_seg"] == 2.0


def test_renderizar_reporte_incluye_modelo_porcentajes_y_nota_de_alcance():
    resultado = {"total": 4, "herramienta_correcta": 3, "argumentos_correctos": 2,
                 "latencia_mediana_seg": 1.5, "detalle": []}

    texto = ev.renderizar_reporte(resultado, "qwen2.5:1.5b-instruct")

    assert "qwen2.5:1.5b-instruct" in texto
    assert "75%" in texto and "50%" in texto
    assert "no la calidad de la prosa" in texto


def test_dataset_etiquetado_cubre_las_cinco_herramientas_y_tiene_al_menos_40_preguntas():
    preguntas = json.loads(DATASET.read_text(encoding="utf-8"))

    assert len(preguntas) >= 40
    assert {p["herramienta"] for p in preguntas} == {
        "listar_incidencias", "listar_evidencias", "contar_incidencias_por_tipo",
        "contar_incidencias_por_zona", "listar_historial_turnos",
    }
