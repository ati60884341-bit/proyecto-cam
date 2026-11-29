import json
from datetime import datetime

import pytest

from scripts import conjunto_ciego as cc

AHORA = datetime(2026, 11, 28, 12, 0, 0)
ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


# ---------------- recolectar ----------------

def test_hay_10_situaciones_y_ninguna_es_una_regla_ni_una_frase_hecha():
    assert len(cc.SITUACIONES) == 10 and len(set(cc.SITUACIONES)) == 10
    for situacion in cc.SITUACIONES:
        assert not situacion.lower().startswith(("di ", "escribe ", "usa "))        # se describe una situacion, no se dicta


def test_recolectar_guarda_lo_escrito_con_el_formato_esperado(tmp_path):
    salida = tmp_path / "sin_etiquetar.json"
    respuestas = iter(["acerca la del patio", "quiero ver mas de cerca el patio", "zoom al patio"] * 10)

    n = cc.recolectar(lambda situacion, numero: next(respuestas), lambda: AHORA, salida)

    guardado = json.loads(salida.read_text(encoding="utf-8"))
    assert n == 30 and len(guardado) == 30
    primero = guardado[0]
    assert set(primero) == {"situacion", "texto", "origen", "hipotesis", "fecha"}
    assert (primero["texto"], primero["origen"], primero["hipotesis"], primero["fecha"]) == (
        "acerca la del patio", "texto", [], "2026-11-28T12:00:00")
    assert primero["situacion"] == cc.SITUACIONES[0]


def test_recolectar_por_voz_guarda_las_hipotesis_del_reconocedor(tmp_path):
    salida = tmp_path / "sin_etiquetar.json"

    cc.recolectar(lambda situacion, numero: ["jarvis acerca el patio", "jarvis acerca el patio "], lambda: AHORA, salida,
                  situaciones=["una"], formas=1)

    guardado = json.loads(salida.read_text(encoding="utf-8"))[0]
    assert guardado["origen"] == "voz" and guardado["texto"] == "jarvis acerca el patio"
    assert guardado["hipotesis"] == ["jarvis acerca el patio", "jarvis acerca el patio "]


def test_recolectar_se_salta_lo_vacio_y_agrega_a_lo_ya_guardado(tmp_path):
    salida = tmp_path / "sin_etiquetar.json"
    cc.recolectar(lambda s, n: "primera frase", lambda: AHORA, salida, situaciones=["una"], formas=1)

    n = cc.recolectar(lambda s, i: ["", "  ", "segunda frase"][i], lambda: AHORA, salida, situaciones=["otra"], formas=3)

    assert n == 1
    assert [x["texto"] for x in json.loads(salida.read_text(encoding="utf-8"))] == ["primera frase", "segunda frase"]


# ---------------- etiquetar ----------------

def _sin_etiquetar(tmp_path, *frases):
    ruta = tmp_path / "sin_etiquetar.json"
    ruta.write_text(json.dumps([{"situacion": "s", "texto": f, "origen": "texto", "hipotesis": [],
                                 "fecha": "2026-11-28T12:00:00"} for f in frases], ensure_ascii=False), encoding="utf-8")
    return ruta


def test_etiquetar_marca_correcto_o_lo_esperado_y_guarda_lo_que_jarvis_hizo(tmp_path):
    entrada = _sin_etiquetar(tmp_path, "acerca el patio", "toma nota del patio", "zoom al ingreso")
    salida = tmp_path / "etiquetado.json"
    hizo = {"acerca el patio": {"destino": "comando", "accion": "zoom_in", "zona": "patio"},
            "toma nota del patio": {"destino": "comando", "accion": "capturar", "zona": "patio"},
            "zoom al ingreso": {"destino": "asistente", "herramienta": "listar_incidencias", "argumentos": {}}}
    respuestas = iter(["s", "no_entiende", "comando:zoom_in:ingreso"])
    vistos = []

    n = cc.etiquetar(lambda item, obtenido: vistos.append((item["texto"], obtenido["destino"])) or next(respuestas),
                     entrada, salida, ZONAS, AHORA, enrutar=lambda texto: hizo[texto])

    guardado = json.loads(salida.read_text(encoding="utf-8"))
    assert n == 3 and [g["correcto"] for g in guardado] == [True, False, False]
    assert guardado[0]["obtenido"]["destino"] == "comando" and guardado[0]["esperado"]["destino"] == "comando"
    assert guardado[1]["esperado"] == {"destino": "no_entiende"} and guardado[1]["obtenido"]["accion"] == "capturar"
    assert guardado[2]["esperado"] == {"destino": "comando", "accion": "zoom_in", "zona": "ingreso"}
    assert vistos[0] == ("acerca el patio", "comando")
    assert {"texto", "origen", "hipotesis", "fecha", "obtenido", "esperado", "correcto"} <= set(guardado[0])


def test_etiquetar_usa_por_defecto_el_nucleo_de_jarvis(tmp_path):
    entrada = _sin_etiquetar(tmp_path, "acerca el patio")
    salida = tmp_path / "etiquetado.json"

    cc.etiquetar(lambda item, obtenido: "s", entrada, salida, ZONAS, AHORA)

    obtenido = json.loads(salida.read_text(encoding="utf-8"))[0]["obtenido"]
    assert (obtenido["destino"], obtenido["accion"], obtenido["zona"]) == ("comando", "zoom_in", "patio")


def test_etiquetar_no_vuelve_a_pedir_lo_ya_etiquetado(tmp_path):
    entrada = _sin_etiquetar(tmp_path, "acerca el patio", "vista general")
    salida = tmp_path / "etiquetado.json"
    cc.etiquetar(lambda item, obtenido: "s", entrada, salida, ZONAS, AHORA)

    pedidas = []
    n = cc.etiquetar(lambda item, obtenido: pedidas.append(item["texto"]) or "s", entrada, salida, ZONAS, AHORA)

    assert n == 0 and pedidas == []


def test_etiquetar_con_una_etiqueta_invalida_la_vuelve_a_pedir(tmp_path):
    entrada = _sin_etiquetar(tmp_path, "acerca el patio")
    salida = tmp_path / "etiquetado.json"
    respuestas = iter(["quizas", "123", "s"])

    cc.etiquetar(lambda item, obtenido: next(respuestas), entrada, salida, ZONAS, AHORA)

    assert json.loads(salida.read_text(encoding="utf-8"))[0]["correcto"] is True


# ---------------- medir ----------------

def _etiquetado(correctas, erroneas, no_entendidas, otras=0):
    filas = []
    for i in range(correctas):
        filas.append({"texto": f"c{i}", "obtenido": {"destino": "comando"}, "esperado": {"destino": "comando"}, "correcto": True})
    for i in range(erroneas):
        filas.append({"texto": f"e{i}", "obtenido": {"destino": "comando"}, "esperado": {"destino": "no_entiende"}, "correcto": False})
    for i in range(no_entendidas):
        filas.append({"texto": f"n{i}", "obtenido": {"destino": "no_entiende"}, "esperado": {"destino": "comando"}, "correcto": False})
    for i in range(otras):
        filas.append({"texto": f"o{i}", "obtenido": {"destino": "asistente"}, "esperado": {"destino": "pendiente"}, "correcto": False})
    return filas


def test_con_menos_de_30_frases_etiquetadas_no_se_declara_ninguna_cifra(tmp_path):
    reporte = tmp_path / "ciego.md"

    r = cc.medir(_etiquetado(20, 5, 4), reporte, AHORA)          # 29 frases

    assert r["pendiente"] is True and r["total"] == 29 and "correctas" not in r
    texto = reporte.read_text(encoding="utf-8")
    assert "pendiente" in texto.lower() and "29" in texto and "%" not in texto


def test_con_30_o_mas_frases_se_calculan_las_cifras_y_se_escribe_el_reporte(tmp_path):
    reporte = tmp_path / "ciego.md"

    r = cc.medir(_etiquetado(24, 2, 3, otras=1), reporte, AHORA)           # 30 frases

    assert r["pendiente"] is False and r["total"] == 30
    assert (r["correctas"], r["erroneas"], r["no_entendidas"], r["otras"]) == (24, 2, 3, 1)
    texto = reporte.read_text(encoding="utf-8")
    assert "24/30" in texto and "80%" in texto and "pendiente" not in texto.lower().replace("«pendiente»", "")


def test_el_reporte_lista_las_ejecuciones_erroneas_frase_por_frase(tmp_path):
    reporte = tmp_path / "ciego.md"

    cc.medir(_etiquetado(28, 2, 0), reporte, AHORA)

    texto = reporte.read_text(encoding="utf-8")
    assert "e0" in texto and "e1" in texto


def test_medir_sin_archivo_de_etiquetas_es_pendiente_con_cero(tmp_path):
    r = cc.medir([], tmp_path / "ciego.md", AHORA)

    assert r["pendiente"] is True and r["total"] == 0


# ---------------- el conjunto ciego nunca se mezcla con el del implementador ----------------

def test_frases_repetidas_detecta_la_misma_frase_aunque_cambien_tildes_signos_y_mayusculas(tmp_path):
    ciego = _sin_etiquetar(tmp_path, "¿Qué pasó en el Patio?", "frase propia del usuario")
    conjunto = tmp_path / "impl.json"
    conjunto.write_text(json.dumps([{"texto": "que paso en el patio"}, {"pregunta": "otra cosa"}]), encoding="utf-8")

    assert cc.frases_repetidas(ciego, [conjunto]) == ["¿Qué pasó en el Patio?"]


def test_el_archivo_real_sin_etiquetar_si_existe_no_repite_frases_del_implementador():
    assert cc.frases_repetidas(cc.SIN_ETIQUETAR, cc.CONJUNTOS_DEL_IMPLEMENTADOR) == []


def test_los_conjuntos_del_implementador_existen():
    assert all(c.exists() for c in cc.CONJUNTOS_DEL_IMPLEMENTADOR)
