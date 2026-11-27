import json
from datetime import datetime
from pathlib import Path

from app.services.asistente_herramientas import NOMBRES_HERRAMIENTAS
from scripts import evaluar_asistente as ev

AHORA = datetime(2026, 11, 27, 12, 0)
ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
DATOS = Path(__file__).resolve().parents[2] / "scripts" / "data"


class ClienteFalso:
    def __init__(self, *textos):
        self._textos = list(textos)
        self.llamadas = []

    def chat(self, mensajes):
        self.llamadas.append(mensajes)
        return {"role": "assistant", "content": self._textos.pop(0)}


def _pregunta(texto, herramienta, **argumentos):
    return {"pregunta": texto, "herramienta": herramienta, "argumentos": argumentos}


# ---------------- clasificacion ----------------

def test_clasificar_cuenta_herramienta_y_argumentos_por_separado():
    preguntas = [
        _pregunta("¿qué pasó en el patio en la última hora?", "listar_incidencias", zona="Patio", minutos_atras=60),  # todo bien
        _pregunta("¿qué pasó en el patio en la última hora?", "listar_incidencias", zona="Patio", minutos_atras=30),  # args mal
        _pregunta("¿qué pasó en el patio?", "listar_evidencias", zona="Patio"),                                       # herramienta mal
    ]

    r = ev.clasificar(preguntas, ZONAS, AHORA)

    assert (r["total"], r["herramienta_correcta"], r["argumentos_correctos"]) == (3, 2, 1)
    assert [d["herramienta_ok"] for d in r["detalle"]] == [True, True, False]
    assert [d["argumentos_ok"] for d in r["detalle"]] == [True, False, False]


def test_clasificar_pregunta_fuera_de_dominio_esperada_como_None_es_acierto():
    r = ev.clasificar([_pregunta("cuéntame un chiste", None)], ZONAS, AHORA)

    assert (r["herramienta_correcta"], r["argumentos_correctos"]) == (1, 1)
    assert r["detalle"][0]["elegida"] is None


def test_clasificar_pregunta_de_dominio_que_el_sistema_no_reconoce_es_fallo():
    r = ev.clasificar([_pregunta("cuéntame un chiste", "listar_incidencias")], ZONAS, AHORA)

    assert (r["herramienta_correcta"], r["argumentos_correctos"]) == (0, 0)


def test_clasificar_comparacion_de_zona_ignora_mayusculas():
    r = ev.clasificar([_pregunta("incidencias en el patio", "listar_incidencias", zona="patio")], ZONAS, AHORA)

    assert r["argumentos_correctos"] == 1


# ---------------- narracion ----------------

def test_numeros_inventados_detecta_cifras_que_no_estan_en_la_fuente():
    fuente = "Pregunta: ¿cuántos hubo? Encontré 3 registros. Datos: 27/11 11:20"

    assert ev.numeros_inventados("Hubo 3 sabotajes a las 11:20.", fuente) == []
    assert ev.numeros_inventados("Hubo 5 sabotajes a las 11:20.", fuente) == ["5"]


def test_narrar_casos_mide_latencia_fidelidad_y_guarda_el_ejemplo():
    casos = [
        {"pregunta": "¿qué pasó?", "filas": [{"Zona": "Patio", "Tipo": "Sabotaje",
                                              "FechaHora": datetime(2026, 11, 27, 11, 20)}]},
        {"pregunta": "¿qué pasó?", "filas": [{"Zona": "Patio", "Tipo": "Sabotaje",
                                              "FechaHora": datetime(2026, 11, 27, 11, 20)}]},
    ]
    cliente = ClienteFalso("Hubo 1 sabotaje en Patio a las 11:20.", "Hubo 7 sabotajes en Patio.")
    relojes = iter([0.0, 2.0, 10.0, 16.0])  # duraciones 2 y 6

    r = ev.narrar_casos(casos, cliente, reloj=lambda: next(relojes))

    assert r["total"] == 2
    assert r["fieles"] == 1
    assert r["latencia_mediana_seg"] == 4.0
    assert r["latencia_maxima_seg"] == 6.0
    assert r["detalle"][1]["inventados"] == ["7"]
    assert r["detalle"][0]["respuesta"] == "Hubo 1 sabotaje en Patio a las 11:20."


def test_los_casos_de_narracion_cubren_cada_forma_de_datos_y_superan_el_limite_de_filas():
    from app.services.asistente_service import LIMITE_FILAS_NARRACION

    casos = ev.casos_narracion()

    assert len(casos) >= 6
    assert any(len(c["filas"]) > LIMITE_FILAS_NARRACION for c in casos)
    claves = {k for c in casos for f in c["filas"] for k in f}
    assert {"Tipo", "Total", "Zona", "TipoArchivo", "DuracionMinutos"} <= claves


# ---------------- reporte y datasets ----------------

def _resultado_clasificacion(total, herramienta, argumentos):
    return {"total": total, "herramienta_correcta": herramienta, "argumentos_correctos": argumentos, "detalle": []}


def test_renderizar_reporte_separa_desarrollo_y_prueba_y_declara_limitaciones():
    narracion = {"total": 4, "fieles": 3, "latencia_mediana_seg": 12.0, "latencia_maxima_seg": 30.0,
                 "detalle": [{"pregunta": "¿qué pasó?", "respuesta": "Hubo 1 sabotaje.", "segundos": 12.0,
                              "inventados": []}]}

    texto = ev.renderizar_reporte(
        _resultado_clasificacion(44, 44, 44), _resultado_clasificacion(33, 30, 24), narracion, "qwen2.5:1.5b-instruct")

    assert "qwen2.5:1.5b-instruct" in texto
    assert "Desarrollo" in texto and "Prueba" in texto
    assert "30/33" in texto and "91%" in texto and "24/33" in texto and "73%" in texto
    assert "44/44" in texto and "100%" in texto
    assert "mismo autor" in texto           # limitacion declarada
    assert "3/4" in texto and "75%" in texto  # fidelidad numerica
    assert "Hubo 1 sabotaje." in texto      # ejemplos de narracion


def test_renderizar_reporte_lista_las_preguntas_de_prueba_falladas():
    fallo = {"pregunta": "pregunta rara", "esperada": "listar_incidencias", "elegida": None,
             "argumentos_esperados": {"zona": "Patio"}, "argumentos_modelo": {}, "herramienta_ok": False,
             "argumentos_ok": False}
    prueba = {"total": 1, "herramienta_correcta": 0, "argumentos_correctos": 0, "detalle": [fallo]}
    narracion = {"total": 0, "fieles": 0, "latencia_mediana_seg": 0.0, "latencia_maxima_seg": 0.0, "detalle": []}

    texto = ev.renderizar_reporte(_resultado_clasificacion(1, 1, 1), prueba, narracion, "m")

    assert "pregunta rara" in texto and "listar_incidencias" in texto


def test_dataset_de_desarrollo_cubre_las_cinco_herramientas_y_tiene_al_menos_40_preguntas():
    preguntas = json.loads((DATOS / "preguntas_asistente.json").read_text(encoding="utf-8"))

    assert len(preguntas) >= 40
    assert {p["herramienta"] for p in preguntas} == NOMBRES_HERRAMIENTAS


def test_dataset_de_prueba_cubre_las_cinco_herramientas_e_incluye_preguntas_fuera_de_dominio():
    preguntas = json.loads((DATOS / "preguntas_asistente_prueba.json").read_text(encoding="utf-8"))

    assert len(preguntas) >= 30
    assert {p["herramienta"] for p in preguntas if p["herramienta"]} == NOMBRES_HERRAMIENTAS
    assert sum(p["herramienta"] is None for p in preguntas) >= 3


def test_los_datasets_no_comparten_preguntas():
    """Si una pregunta de prueba estuviera en desarrollo, la cifra de prueba mentiria."""
    cargar = lambda n: {p["pregunta"].strip().lower() for p in json.loads((DATOS / n).read_text(encoding="utf-8"))}

    assert cargar("preguntas_asistente.json").isdisjoint(cargar("preguntas_asistente_prueba.json"))
