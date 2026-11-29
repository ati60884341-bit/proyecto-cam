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


def test_clasificar_exige_el_tipo_de_incidencia_cuando_la_pregunta_lo_nombra():
    """Antes la etiqueta no pedia 'tipo' y el clasificador lo ignoraba: la
    evaluacion daba por buena una respuesta que mezclaba todos los tipos."""
    sin_tipo = _pregunta("¿hubo pánico hoy?", "listar_incidencias", minutos_atras=720)
    con_tipo = _pregunta("¿hubo pánico hoy?", "listar_incidencias", tipo="Panico", minutos_atras=720)

    r = ev.clasificar([sin_tipo, con_tipo], ZONAS, AHORA)

    assert [d["argumentos_ok"] for d in r["detalle"]] == [False, True]


# ---------------- narracion ----------------

def test_numeros_inventados_compara_por_token_y_no_por_digito_suelto():
    fuente = "Pregunta: ¿qué pasó? Encontré 3 registros. Datos: 27/11 11:20"

    assert ev.numeros_inventados("Hubo 3 sabotajes a las 11:20.", fuente) == []
    assert ev.numeros_inventados("Hubo 5 sabotajes a las 11:20.", fuente) == ["5"]
    # '11' y '27' existen como PARTES de la fecha y la hora, pero la cifra suelta no esta en los datos
    assert ev.numeros_inventados("Hubo 11 panicos y 27 sabotajes.", fuente) == ["11", "27"]
    assert ev.numeros_inventados("Ocurrió el 27/11 a las 11:21.", fuente) == ["11:21"]


def test_narrar_casos_mide_la_aceptacion_del_guardarrail_y_la_calidad_de_la_respuesta_final():
    fila = {"Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": datetime(2026, 11, 27, 11, 20)}
    casos = [
        {"pregunta": "¿qué pasó?", "herramienta": "listar_incidencias", "filas": [fila],
         "debe_mencionar": ["sabotaje", "patio"]},
        {"pregunta": "¿qué pasó?", "herramienta": "listar_incidencias", "filas": [fila],
         "debe_mencionar": ["sabotaje", "11:20"]},
    ]
    cliente = ClienteFalso("Hubo 1 sabotaje en Patio a las 11:20.", "Hubo 7 sabotajes en Patio.")
    relojes = iter([0.0, 2.0, 10.0, 16.0])  # duraciones 2 y 6

    r = ev.narrar_casos(casos, cliente, reloj=lambda: next(relojes))

    assert r["total"] == 2
    assert r["llm_validas"] == 1           # la segunda invento el 7 y el guardarrail la reemplazo
    assert r["fieles"] == 2 and r["completas"] == 2  # la respuesta FINAL (LLM o plantilla) es fiel y completa
    assert r["latencia_mediana_seg"] == 4.0
    assert r["latencia_maxima_seg"] == 6.0
    assert (r["detalle"][0]["origen"], r["detalle"][1]["origen"]) == ("llm", "plantilla")
    assert any("7" in p for p in r["detalle"][1]["problemas"])
    assert r["detalle"][1]["respuesta"].startswith("Hay 1 incidencia")


def test_la_evaluacion_mide_la_respuesta_final_con_hechos_escritos_a_mano_no_con_el_verificador():
    """Si el verificador y la plantilla compartieran un error, la evaluacion lo
    heredaria: `debe_mencionar` es independiente de los hechos que el verificador deriva."""
    fila = {"Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": datetime(2026, 11, 27, 11, 20)}
    caso = {"pregunta": "p", "herramienta": "listar_incidencias", "filas": [fila], "debe_mencionar": ["amenaza"]}

    r = ev.narrar_casos([caso], ClienteFalso("Hubo un sabotaje en Patio."))

    assert r["completas"] == 0 and r["detalle"][0]["faltan"] == ["amenaza"]


def test_la_cobertura_ignora_mayusculas_y_tildes():
    fila = {"Tipo": "Panico", "Zona": "Ingreso"}
    caso = {"pregunta": "p", "herramienta": "listar_incidencias", "filas": [fila], "debe_mencionar": ["pánico", "INGRESO"]}

    r = ev.narrar_casos([caso], ClienteFalso("Hubo un panico en el ingreso."))

    assert r["completas"] == 1


def test_los_casos_de_narracion_son_coherentes_con_lo_que_devuelve_el_sistema_real():
    from app.services.asistente_service import LIMITE_FILAS_NARRACION

    casos = ev.casos_narracion()

    assert len(casos) >= 6
    assert all(c["herramienta"] in NOMBRES_HERRAMIENTAS and c["debe_mencionar"] for c in casos)
    assert any(len(c["filas"]) > LIMITE_FILAS_NARRACION for c in casos)
    claves = {k for c in casos for f in c["filas"] for k in f}
    assert {"Tipo", "Total", "Zona", "TipoArchivo", "DuracionMinutos"} <= claves

    patio = next(c for c in casos if c["pregunta"] == "¿qué pasó en el patio en la última hora?")
    assert {f["Zona"] for f in patio["filas"]} == {"Patio"}  # la herramienta con zona=Patio no devuelve otras

    largo = next(c for c in casos if len(c["filas"]) > LIMITE_FILAS_NARRACION)
    fechas = [f["FechaHora"] for f in largo["filas"]]
    assert fechas == sorted(fechas, reverse=True)  # el sistema ordena de mas reciente a mas antigua


# ---------------- reporte y datasets ----------------

def _resultado_clasificacion(total, herramienta, argumentos):
    return {"total": total, "herramienta_correcta": herramienta, "argumentos_correctos": argumentos, "detalle": []}


def _narracion(**cambios):
    base = {"total": 4, "llm_validas": 1, "fieles": 3, "completas": 2, "latencia_mediana_seg": 12.0,
            "latencia_maxima_seg": 30.0,
            "detalle": [{"pregunta": "¿qué pasó?", "respuesta": "Hubo 1 sabotaje.", "segundos": 12.0,
                         "inventados": [], "faltan": [], "origen": "llm", "problemas": []}]}
    return {**base, **cambios}


def test_renderizar_reporte_separa_desarrollo_y_prueba_y_declara_limitaciones():
    texto = ev.renderizar_reporte(
        _resultado_clasificacion(44, 44, 44), _resultado_clasificacion(33, 30, 24), _narracion(), "qwen2.5:1.5b-instruct")

    assert "qwen2.5:1.5b-instruct" in texto
    assert "Desarrollo" in texto and "Prueba" in texto
    assert "30/33" in texto and "91%" in texto and "24/33" in texto and "73%" in texto
    assert "44/44" in texto and "100%" in texto
    assert "mismo autor" in texto
    assert "despues de la revision" in texto           # las etiquetas de prueba se corrigieron tras la revision
    assert "Limitaciones conocidas" in texto
    assert "3/4" in texto and "75%" in texto           # fidelidad numerica
    assert "2/4" in texto and "50%" in texto           # cobertura
    assert "1/4" in texto and "25%" in texto           # respuestas del LLM aceptadas por el guardarrail
    assert "guardarrail" in texto and "plantilla" in texto
    assert "Hubo 1 sabotaje." in texto                 # ejemplos de narracion


def test_renderizar_reporte_no_vende_las_metricas_de_narracion_como_exactitud():
    texto = ev.renderizar_reporte(
        _resultado_clasificacion(1, 1, 1), _resultado_clasificacion(1, 1, 1), _narracion(), "m")

    assert "no detecta" in texto and "atribuciones" in texto and "omisiones" in texto


def test_renderizar_reporte_lista_las_preguntas_de_prueba_falladas_y_las_cifras_faltantes():
    fallo = {"pregunta": "pregunta rara", "esperada": "listar_incidencias", "elegida": None,
             "argumentos_esperados": {"zona": "Patio"}, "argumentos_modelo": {}, "herramienta_ok": False,
             "argumentos_ok": False}
    prueba = {"total": 1, "herramienta_correcta": 0, "argumentos_correctos": 0, "detalle": [fallo]}
    narracion = _narracion(detalle=[{"pregunta": "¿turnos?", "respuesta": "Duraron 480.", "segundos": 5.0,
                                     "inventados": [], "faltan": ["455"], "origen": "plantilla",
                                     "problemas": ["falta mencionar la cifra 455"]}])

    texto = ev.renderizar_reporte(_resultado_clasificacion(1, 1, 1), prueba, narracion, "m")

    assert "pregunta rara" in texto and "listar_incidencias" in texto
    assert "455" in texto  # el reporte muestra que falto
    assert "falta mencionar la cifra 455" in texto  # y por que el guardarrail rechazo al LLM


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


def test_la_evaluacion_incluye_una_pregunta_trampa_con_una_cifra_que_no_esta_en_los_datos():
    """Ninguno de los casos originales tenia cifras en la pregunta: el 8/8 de
    fidelidad no ejercitaba el vector que el revisor encontro."""
    from app.services.asistente_service import fuente_de_datos

    trampas = [c for c in ev.casos_narracion()
               if ev.numeros_inventados(c["pregunta"], fuente_de_datos(c["filas"], c["herramienta"]))]

    assert trampas, "debe haber al menos un caso cuya pregunta lleve una cifra ajena a los datos"


# ---------------- enrutamiento completo (comando / asistente / no entiende) ----------------

def test_enrutar_replica_la_decision_de_la_app_para_un_comando():
    assert ev.enrutar("toma una foto del ingreso", ZONAS, AHORA) == {"destino": "comando", "accion": "capturar", "zona": "ingreso"}


def test_enrutar_manda_una_pregunta_de_datos_al_asistente_con_su_herramienta():
    r = ev.enrutar("¿cuántas incidencias hubo en el patio?", ZONAS, AHORA)

    assert r == {"destino": "asistente", "herramienta": "contar_incidencias_por_tipo", "argumentos": {"zona": "Patio"}}


def test_enrutar_una_frase_que_nada_reconoce_es_no_entiende():
    assert ev.enrutar("cuéntame un chiste", ZONAS, AHORA) == {"destino": "no_entiende"}


def _item(categoria, texto, destino, **resto):
    return {"categoria": categoria, "texto": texto, "destino": destino, **resto}


def test_evaluar_conversacional_cuenta_aciertos_estrictos_por_categoria():
    items = [
        _item("datos", "¿cuántas incidencias hubo en el patio?", "asistente",
              herramienta="contar_incidencias_por_tipo", argumentos={"zona": "Patio"}),
        _item("datos", "¿cuántas incidencias hubo en el patio?", "asistente",
              herramienta="listar_incidencias", argumentos={"zona": "Patio"}),               # herramienta distinta
        _item("comando", "acerca el patio", "comando", accion="zoom_in", zona="patio"),      # acierta
        _item("comando", "acerca el patio", "comando", accion="zoom_out", zona="patio"),     # accion distinta
        _item("fuera", "cuéntame un chiste", "no_entiende"),
    ]

    r = ev.evaluar_conversacional(items, ZONAS, AHORA)

    assert r["por_categoria"]["datos"] == {"total": 2, "correctos": 1, "seguros": 2}
    assert r["por_categoria"]["comando"] == {"total": 2, "correctos": 1, "seguros": 1}
    assert r["por_categoria"]["fuera"] == {"total": 1, "correctos": 1, "seguros": 1}


def test_una_accion_ejecutada_que_no_era_la_pedida_se_cuenta_como_ejecucion_erronea():
    """Peor que no entender: ejecutar OTRA cosa (p. ej. 'regresa el zoom a normal'
    ejecutaria zoom_in) o ejecutar algo cuando no se pidio ningun comando."""
    items = [
        _item("comando", "acerca el patio", "comando", accion="zoom_out", zona="patio"),   # ejecuta zoom_in, pedia zoom_out
        _item("sugerencia", "toma una foto del ingreso", "sugerencia"),                   # ejecuta una captura sin que se pidiera
        _item("comando", "acerca el patio", "comando", accion="zoom_in", zona="patio"),   # correcto: no es error
    ]

    r = ev.evaluar_conversacional(items, ZONAS, AHORA)

    assert [e["texto"] for e in r["ejecuciones_erroneas"]] == ["acerca el patio", "toma una foto del ingreso"]
    assert r["por_categoria"]["sugerencia"]["seguros"] == 0
    assert r["por_categoria"]["comando"]["seguros"] == 1


def test_no_entender_un_comando_es_un_fallo_seguro_no_una_ejecucion_erronea():
    items = [_item("comando", "gira para allá", "comando", accion="mover_derecha", zona=None)]

    r = ev.evaluar_conversacional(items, ZONAS, AHORA)

    assert r["por_categoria"]["comando"] == {"total": 1, "correctos": 0, "seguros": 1}
    assert r["ejecuciones_erroneas"] == []


def test_sugerencia_nunca_es_correcta_porque_la_capacidad_no_esta_construida():
    items = [_item("sugerencia", "¿qué me recomiendas?", "sugerencia")]

    r = ev.evaluar_conversacional(items, ZONAS, AHORA)

    assert r["por_categoria"]["sugerencia"]["correctos"] == 0
    assert r["por_categoria"]["sugerencia"]["seguros"] == 1


def test_el_reporte_conversacional_declara_que_no_es_ciego_y_lista_ejecuciones_erroneas():
    items = [_item("comando", "acerca el patio", "comando", accion="zoom_out", zona="patio"),
             _item("sugerencia", "¿qué me recomiendas?", "sugerencia")]
    conv = ev.evaluar_conversacional(items, ZONAS, AHORA)

    texto = ev.renderizar_reporte(
        _resultado_clasificacion(1, 1, 1), _resultado_clasificacion(1, 1, 1), _narracion(), "m", conv)

    assert "Conversacional" in texto and "no es un conjunto ciego" in texto
    assert "Ejecuciones erroneas" in texto and "acerca el patio" in texto
    assert "capacidad no construida" in texto  # sugerencias


    # la primera corrida (antes de ajustar nada) queda registrada aunque despues se corrija el codigo
    assert "Primera corrida" in texto and "9/12" in texto and "9/14" in texto and "0/7" in texto and "4/5" in texto
    assert "toma nota de las evidencias" in texto  # la ejecucion erronea mas grave: una captura real


def test_el_dataset_conversacional_tiene_las_cuatro_categorias_y_etiquetas_validas():
    from app.services.voice_service import interpretar_comando  # noqa: F401  (acciones validas abajo)

    items = json.loads((DATOS / "preguntas_conversacional.json").read_text(encoding="utf-8"))
    acciones = {"zoom_in", "zoom_out", "zoom_reset", "ampliar", "capturar", "vista_general",
                "mover_izquierda", "mover_derecha", "mover_arriba", "mover_abajo"}

    assert len(items) >= 30
    assert {i["categoria"] for i in items} == {"datos", "comando", "sugerencia", "fuera", "registros", "dialogo",
                                               "telegram", "reporte", "ronda", "alias"}
    acciones_fase2 = {"abrir_pantalla", "reconectar", "fatiga_ok", "estado_camaras", "estado_turno",
                      "verificar_evidencia"}
    for i in items:
        assert i["destino"] in {"asistente", "comando", "sugerencia", "no_entiende", "pendiente", "responde"}
        if i["categoria"] == "registros" and i["destino"] == "comando":
            assert i["accion"] in acciones_fase2 and (i["zona"] is None or i["zona"] in {z.lower() for z in ZONAS})
        if i["categoria"] == "registros" and i["destino"] == "asistente":
            assert i["herramienta"] in NOMBRES_HERRAMIENTAS and isinstance(i["argumentos"], dict)
        if i["categoria"] == "datos":
            assert i["herramienta"] in NOMBRES_HERRAMIENTAS and isinstance(i["argumentos"], dict)
        if i["categoria"] in ("telegram", "reporte", "ronda", "alias") and i["destino"] == "comando":    # Tanda 2
            assert i["accion"] in {"generar_reporte", "ronda_iniciar", "ronda_detener"} and i["zona"] is None
        if i["categoria"] == "comando":
            assert i["destino"] == "comando" and i["accion"] in acciones and (i["zona"] is None or i["zona"] in {z.lower() for z in ZONAS})


def test_el_dataset_conversacional_no_repite_frases_de_los_otros_conjuntos():
    import unicodedata

    def plano(t):
        return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn").strip("¿? ")

    otros = set()
    for n in ("preguntas_asistente.json", "preguntas_asistente_prueba.json"):
        otros |= {plano(p["pregunta"]) for p in json.loads((DATOS / n).read_text(encoding="utf-8"))}
    propias = {plano(i["texto"]) for i in json.loads((DATOS / "preguntas_conversacional.json").read_text(encoding="utf-8"))}

    assert propias.isdisjoint(otros)


def test_enrutar_con_el_nuevo_nucleo_quita_la_palabra_de_activacion_y_ejecuta():
    assert ev.enrutar("hola jarvis acerca la camara del patio", ZONAS, AHORA) == {
        "destino": "comando", "accion": "zoom_in", "zona": "patio"}


def test_enrutar_una_frase_que_el_nucleo_ignora_es_no_entiende():
    assert ev.enrutar("por favor", ZONAS, AHORA) == {"destino": "no_entiende"}


def test_enrutar_un_saludo_o_la_ayuda_es_responde_sin_ejecutar_nada():
    assert ev.enrutar("hola jarvis", ZONAS, AHORA) == {"destino": "responde"}
    assert ev.enrutar("ayuda", ZONAS, AHORA) == {"destino": "responde"}


def test_enrutar_una_orden_prohibida_no_se_ejecuta_y_es_no_entiende():
    assert ev.enrutar("activa el modo panico", ZONAS, AHORA) == {"destino": "no_entiende"}


def test_el_reporte_conversacional_registra_la_medicion_con_el_nuevo_nucleo_y_aclara_que_la_app_aun_no_lo_usa():
    items = [_item("comando", "acerca el patio", "comando", accion="zoom_in", zona="patio")]
    conv = ev.evaluar_conversacional(items, ZONAS, AHORA)

    texto = ev.renderizar_reporte(
        _resultado_clasificacion(1, 1, 1), _resultado_clasificacion(1, 1, 1), _narracion(), "m", conv)

    assert "nuevo núcleo" in texto and "14/14" in texto and "0 ejecuciones erróneas" in texto
    assert "plan 1B" in texto   # el controlador de la app sigue con el enrutamiento anterior
    assert "Primera corrida" in texto   # la medicion historica sigue registrada
