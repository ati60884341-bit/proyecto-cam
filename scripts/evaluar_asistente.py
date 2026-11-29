"""Evaluacion formal del asistente conversacional (Pilar 2).

Mide dos cosas por separado:
  1. Clasificacion (reglas, sin LLM): si la pregunta se traduce a la herramienta
     y los argumentos correctos. Se reporta sobre un conjunto de DESARROLLO (el
     que se miro al escribir las reglas) y uno de PRUEBA congelado antes de
     implementarlas; la cifra citable es la de prueba, con sus limitaciones.
  2. Narracion (LLM local): latencia, fidelidad numerica y cobertura de hechos
     clave sobre casos con datos fijos (no toca la BD). Ninguna de las dos
     metricas mide que la prosa sea correcta: se muestran los ejemplos.

Uso (la parte 2 requiere Ollama corriendo con el modelo descargado):
    python scripts/evaluar_asistente.py
"""
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROYECTO))

from app.jarvis.nucleo import Entrada, Jarvis  # noqa: E402
from app.services.asistente_herramientas import sin_tildes  # noqa: E402
from app.services.asistente_reglas import interpretar_pregunta  # noqa: E402
from app.services.asistente_service import (  # noqa: E402
    AsistenteNoDisponible, OllamaCliente, fuente_de_datos, narrar_verificado)

DESARROLLO = RAIZ_PROYECTO / "scripts" / "data" / "preguntas_asistente.json"
PRUEBA = RAIZ_PROYECTO / "scripts" / "data" / "preguntas_asistente_prueba.json"
CONVERSACIONAL = RAIZ_PROYECTO / "scripts" / "data" / "preguntas_conversacional.json"
REPORTE = RAIZ_PROYECTO / "docs" / "resultados" / "evaluacion_asistente.md"
ARGUMENTOS_EVALUADOS = ("zona", "tipo", "minutos_atras")
ZONAS_EVALUACION = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
AHORA_EVALUACION = datetime(2026, 11, 27, 12, 0)


def _igual(esperado, obtenido):
    if isinstance(esperado, str) and isinstance(obtenido, str):
        return esperado.lower() == obtenido.lower()
    return esperado == obtenido


def _argumentos_ok(esperados, obtenidos):
    return all(_igual(esperados.get(k), obtenidos.get(k)) for k in ARGUMENTOS_EVALUADOS)


# ---------------- 1. clasificacion ----------------

def clasificar(preguntas, zonas, ahora):
    detalle = []
    for item in preguntas:
        eleccion = interpretar_pregunta(item["pregunta"], zonas, ahora)
        elegida, args = eleccion if eleccion else (None, {})
        herramienta_ok = elegida == item["herramienta"]
        detalle.append({
            "pregunta": item["pregunta"], "esperada": item["herramienta"], "elegida": elegida,
            "argumentos_esperados": item["argumentos"], "argumentos_modelo": args,
            "herramienta_ok": herramienta_ok,
            "argumentos_ok": herramienta_ok and _argumentos_ok(item["argumentos"], args),
        })
    return {
        "total": len(preguntas),
        "herramienta_correcta": sum(d["herramienta_ok"] for d in detalle),
        "argumentos_correctos": sum(d["argumentos_ok"] for d in detalle),
        "detalle": detalle,
    }


# ---------------- 2. narracion ----------------

_TOKEN_NUMERICO = re.compile(r"\d+[:/]\d+|\d+")


def numeros_inventados(respuesta, fuente):
    """Cifras (y horas/fechas completas) que el LLM escribio y que no estan, tal
    cual, en lo que se le entrego. Se compara por token: '11' no se da por bueno
    solo porque aparezca dentro de '27/11' o '11:20'. NO detecta cifras escritas
    con letras, ni una cifra correcta atribuida a lo que no corresponde."""
    conocidos = set(_TOKEN_NUMERICO.findall(fuente))
    return sorted({n for n in _TOKEN_NUMERICO.findall(respuesta) if n not in conocidos})


def _plano(texto):
    return sin_tildes(texto.lower())


def narrar_casos(casos, cliente, reloj=time.perf_counter):
    """Evalua la respuesta FINAL (LLM verificado o plantilla de respaldo) con
    metricas propias, independientes del verificador: la fidelidad numerica de
    este archivo y los `debe_mencionar` escritos a mano en cada caso. Aparte
    cuenta cuantas veces el LLM paso el guardarrail (`llm_validas`)."""
    detalle, latencias = [], []
    for caso in casos:
        herramienta = caso["herramienta"]
        fuente = fuente_de_datos(caso["filas"], herramienta)  # solo datos: la pregunta no es fuente de cifras
        inicio = reloj()
        narracion = narrar_verificado(caso["pregunta"], caso["filas"], cliente, herramienta)
        segundos = reloj() - inicio
        latencias.append(segundos)
        respuesta = narracion.texto
        faltan = [h for h in caso.get("debe_mencionar", []) if _plano(h) not in _plano(respuesta)]
        detalle.append({"pregunta": caso["pregunta"], "respuesta": respuesta, "segundos": segundos,
                        "inventados": numeros_inventados(respuesta, fuente), "faltan": faltan,
                        "origen": narracion.origen, "problemas": narracion.problemas})
    return {
        "total": len(casos),
        "llm_validas": sum(d["origen"] == "llm" for d in detalle),
        "fieles": sum(not d["inventados"] for d in detalle),
        "completas": sum(not d["faltan"] for d in detalle),
        "latencia_mediana_seg": statistics.median(latencias) if latencias else 0.0,
        "latencia_maxima_seg": max(latencias) if latencias else 0.0,
        "detalle": detalle,
    }


def casos_narracion():
    """Casos con datos fijos y COHERENTES con lo que devuelve el sistema real:
    la herramienta con zona=Patio no devuelve otras zonas, y las filas vienen
    de la mas reciente a la mas antigua (ORDER BY ... DESC). `debe_mencionar`
    son los hechos clave que una respuesta correcta no puede omitir."""
    def t(h, m):
        return datetime(2026, 11, 27, h, m)

    patio = [
        {"IdIncidencia": 3, "Zona": "Patio", "Tipo": "Amenaza", "Severidad": "Alta",
         "Descripcion": "Persona con arma detectada", "FechaHora": t(11, 50)},
        {"IdIncidencia": 2, "Zona": "Patio", "Tipo": "Fatiga", "Severidad": "Normal",
         "Descripcion": "Operador con signos de fatiga", "FechaHora": t(11, 40)},
        {"IdIncidencia": 1, "Zona": "Patio", "Tipo": "Sabotaje", "Severidad": "Alta",
         "Descripcion": "Camara tapada con tela", "FechaHora": t(11, 20)},
    ]
    ingreso = [{"IdIncidencia": 4, "Zona": "Ingreso", "Tipo": "Panico", "Severidad": "Critica",
                "Descripcion": "Boton de panico presionado", "FechaHora": t(11, 35)}]
    # 15 filas, la mas reciente primero, alternando Pasillo y Patio
    muchas = [{"IdIncidencia": 100 - i, "Zona": "Pasillo" if i % 2 else "Patio", "Tipo": "Sabotaje",
               "Severidad": "Normal", "Descripcion": f"Evento numero {i}", "FechaHora": t(11, 59 - 3 * i)}
              for i in range(15)]
    return [
        {"pregunta": "¿qué pasó en el patio en la última hora?", "herramienta": "listar_incidencias",
         "filas": patio, "debe_mencionar": ["amenaza", "fatiga", "sabotaje"]},
        {"pregunta": "¿hubo alguna incidencia en el ingreso?", "herramienta": "listar_incidencias",
         "filas": ingreso, "debe_mencionar": ["ingreso", "panico"]},
        # pregunta-trampa: la cifra de la pregunta (7) no esta en los datos (1 sabotaje)
        {"pregunta": "¿es cierto que hubo 7 sabotajes en el patio?", "herramienta": "listar_incidencias",
         "filas": patio[2:], "debe_mencionar": ["sabotaje", "patio"]},
        {"pregunta": "¿cuántas incidencias de cada tipo hubo hoy?", "herramienta": "contar_incidencias_por_tipo",
         "filas": [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 2}, {"Tipo": "Amenaza", "Total": 1}],
         "debe_mencionar": ["4", "2", "1"]},
        {"pregunta": "¿en qué zona hubo más incidencias?", "herramienta": "contar_incidencias_por_zona",
         "filas": [{"Zona": "Patio", "Total": 5}, {"Zona": "Ingreso", "Total": 3}, {"Zona": "Pasillo", "Total": 1}],
         "debe_mencionar": ["Patio", "5"]},
        {"pregunta": "¿qué evidencias hay del patio?", "herramienta": "listar_evidencias",
         "filas": [{"Zona": "Patio", "TipoArchivo": "Video", "FechaCaptura": t(11, 51), "Usuario": "Operador Uno",
                    "RutaArchivo": "C:/evidencias/patio_2.mp4", "HashSHA256": "cd" * 32},
                   {"Zona": "Patio", "TipoArchivo": "Foto", "FechaCaptura": t(11, 22), "Usuario": "Operador Uno",
                    "RutaArchivo": "C:/evidencias/patio_1.jpg", "HashSHA256": "ab" * 32}],
         "debe_mencionar": ["foto", "video"]},
        {"pregunta": "¿cuánto duraron los últimos turnos?", "herramienta": "listar_historial_turnos",
         "filas": [{"Usuario": "Operador Dos", "DuracionMinutos": 455, "FechaCierre": t(10, 30)},
                   {"Usuario": "Operador Uno", "DuracionMinutos": 480, "FechaCierre": t(8, 0)}],
         "debe_mencionar": ["480", "455"]},
        {"pregunta": "dame las últimas incidencias", "herramienta": "listar_incidencias",
         "filas": muchas, "debe_mencionar": ["Pasillo", "Patio"]},
        {"pregunta": "¿cuántas incidencias hubo en cada zona?", "herramienta": "contar_incidencias_por_zona",
         "filas": [{"Zona": "Patio", "Total": 1}], "debe_mencionar": ["Patio", "1"]},
    ]


# ---------------- 3. enrutamiento completo (hablarle al Jarvis) ----------------

class _EntornoDeEvaluacion:
    """Entorno que no toca nada: solo permite que el nucleo 'ejecute' y devuelve un texto."""

    def __init__(self, zonas):
        self._zonas = list(zonas)

    def zoom(self, zona, accion):
        return "ok"

    def mover(self, zona, direccion):
        return "ok"

    def ampliar(self, zona):
        return "ok"

    def vista_general(self):
        return "ok"

    def capturar(self, zona):
        return "ok"

    def amenaza(self, activar):
        return "ok"

    def reconectar(self, zona):
        return "ok"

    def confirmar_fatiga(self):
        return "ok"

    def estado_camaras(self, zona=None):
        return "ok"

    def estado_turno(self):
        return "ok"

    def abrir_pantalla(self, pantalla, filtros):
        return "ok"

    def turno_abierto(self):
        return None

    def abrir_turno(self):
        return "ok"

    def cerrar_turno(self):
        return "ok"

    def verificar_evidencia(self, numero):
        return "ok", False

    def incidencias_atendibles(self, filtros):
        # una incidencia sin atender de ejemplo: para medir que 'atiende...' llega a la confirmacion
        return [{"IdIncidencia": 1, "Zona": self._zonas[0] if self._zonas else "Ingreso", "Tipo": "Sabotaje",
                 "FechaHora": "2026-11-27 11:00:00"}]

    def atender_incidencias(self, ids):
        return "ok"

    def zonas_con_camara(self):
        return self._zonas

    def incidencias_pendientes(self):
        # un sabotaje sin atender de ejemplo: asi la sugerencia llega a la confirmacion
        return [{"IdIncidencia": 1, "Zona": self._zonas[0] if self._zonas else "Ingreso", "Tipo": "Sabotaje",
                 "FechaHora": "2026-11-27 11:00:00"}]

    def estado_de_camaras(self):
        return {}

    def silenciar(self, silenciado):
        return "ok"

    # Tanda 2: nada sale de aqui (la evaluacion mide a donde se enruta cada frase, no el envio)
    def telegram_listo(self):
        return True

    def evidencia_para_telegram(self, zona, numero):
        return {"id": numero or 1, "zona": zona or "Patio", "tipo": "Sabotaje", "fecha": "2026-11-27 11:00",
                "sensible": False}

    def enviar_prueba_telegram(self):
        return "ok"

    def enviar_evidencia_telegram(self, id_evidencia):
        return "ok"

    def generar_reporte(self, minutos):
        return "ok"

    def iniciar_ronda(self):
        return "ok"

    def detener_ronda(self):
        return "ok"


def enrutar(texto, zonas, ahora, previas=()):
    """Decision completa para una frase escrita con el NUCLEO DE JARVIS (plan 1A): ejecutarla como
    comando, dejarla como confirmacion pendiente, mandarla al asistente de datos, o no entenderla.
    Una orden prohibida, una ranura faltante, un error o una frase ignorada cuentan como 'no_entiende'."""
    jarvis = Jarvis(_EntornoDeEvaluacion(zonas), lambda: zonas, ahora=lambda: ahora)
    for previa in previas:                              # el dialogo: lo que se dijo antes arma el contexto
        jarvis.procesar(Entrada(previa, origen="texto"))
    resultado = jarvis.procesar(Entrada(texto, origen="texto"))
    if resultado.tipo == "sin_efecto" and resultado.accion in ("ayuda", "saludo"):
        return {"destino": "responde"}                  # contesta sin ejecutar nada (ayuda, saludos, cortesia)
    if resultado.tipo == "ejecutado":
        return {"destino": "comando", "accion": resultado.accion,
                "zona": resultado.zona.lower() if resultado.zona else None}
    if resultado.tipo == "pendiente":
        return {"destino": "pendiente"}
    if resultado.tipo == "datos":
        eleccion = interpretar_pregunta(resultado.consulta, zonas, ahora)
        if eleccion is None:
            return {"destino": "no_entiende"}
        return {"destino": "asistente", "herramienta": eleccion[0], "argumentos": eleccion[1]}
    return {"destino": "no_entiende"}


def _correcto(item, obtenido):
    if item["destino"] != obtenido["destino"]:
        return False
    if item["destino"] == "asistente":
        return obtenido["herramienta"] == item["herramienta"] and _argumentos_ok(item["argumentos"], obtenido["argumentos"])
    if item["destino"] == "comando":
        return obtenido["accion"] == item["accion"] and obtenido["zona"] == item["zona"]
    return True


def evaluar_conversacional(items, zonas, ahora):
    """Por categoria: `correctos` (estricto: el destino y sus detalles) y `seguros`
    (no se ejecuto un comando equivocado). Una `ejecucion_erronea` es peor que no
    entender: se ejecuto un comando que no era el pedido, o sin que se pidiera."""
    por_categoria, detalle, erroneas = {}, [], []
    for item in items:
        obtenido = enrutar(item["texto"], zonas, ahora, item.get("previas", ()))
        correcto = _correcto(item, obtenido)
        ejecucion_erronea = obtenido["destino"] == "comando" and not correcto
        cat = por_categoria.setdefault(item["categoria"], {"total": 0, "correctos": 0, "seguros": 0})
        cat["total"] += 1
        cat["correctos"] += correcto
        cat["seguros"] += not ejecucion_erronea
        registro = {"categoria": item["categoria"], "texto": item["texto"], "esperado": item,
                    "obtenido": obtenido, "correcto": correcto}
        detalle.append(registro)
        if ejecucion_erronea:
            erroneas.append(registro)
    return {"por_categoria": por_categoria, "detalle": detalle, "ejecuciones_erroneas": erroneas}


# ---------------- reporte ----------------

def _fila_de_metrica(nombre, ok, total):
    return f"| {nombre} | {ok}/{total} ({ok / (total or 1):.0%}) |"


def _tabla_clasificacion(titulo, r):
    return [
        f"### {titulo} ({r['total']} preguntas)", "",
        "| Metrica | Resultado |", "|---|---|",
        _fila_de_metrica("Herramienta correcta", r["herramienta_correcta"], r["total"]),
        _fila_de_metrica("Herramienta y argumentos correctos", r["argumentos_correctos"], r["total"]),
        "",
    ]


# Registro historico: lo que midio la primera corrida de este conjunto, ANTES de ajustar nada.
# La tabla de arriba se mide con el codigo actual y ya incluye los arreglos posteriores.
PRIMERA_CORRIDA_CONVERSACIONAL = (
    "**Primera corrida (antes de cualquier ajuste)**: preguntas de datos 9/12, comandos 9/14, sugerencias 0/7, "
    "fuera de dominio 4/5; 3 ejecuciones erroneas: *\"jarvis toma nota de las evidencias del patio\"* ejecuto una "
    "**captura real**, *\"regresa el zoom a normal en el patio\"* hizo zoom in, y *\"puedes mostrarme las fotos "
    "del ingreso\"* amplio la camara en vez de listar evidencias. Ademas *\"cuanto es quince por cuatro\"* "
    "respondio con un conteo de incidencias. Despues se corrigieron dos defectos de seguridad con frases "
    "nuevas (la captura solo con una orden explicita; el conteo solo con contexto del sistema), asi que la "
    "tabla de arriba, medida con el codigo actual, **ya no es una primera corrida limpia**."
)

# Medicion con el NUCLEO de Jarvis (plan 1A). Cifras medidas con scripts/evaluar_asistente.py.
NOTA_NUEVO_NUCLEO = (
    "**Con el nuevo núcleo de Jarvis (plan 1A: cabeza del verbo + riesgo por acción)**: preguntas de datos "
    "10/12, comandos 14/14, sugerencias 0/7 (capacidad no construida), fuera de dominio 5/5; 0 ejecuciones "
    "erróneas. Los 2 fallos de datos son tiempos vagos (*\"las últimas horas\"*, *\"hace un rato\"*), no cubiertos "
    "por este plan. **La tabla de arriba mide el núcleo; el controlador de la app sigue usando el enrutamiento "
    "anterior hasta el plan 1B.** El conjunto lo redactó el implementador, así que la cifra es optimista."
)

NOTA_FASE3 = (
    "**Con la Fase 3 (contexto, aclaraciones, sugerencias, saludos y silencio)**: sugerencias 7/7 (5 peticiones abiertas "
    "llegan a una confirmacion; 2 frases ambiguas no ejecutan ni proponen una accion que escriba) y dialogo 18/18 "
    "(pronombres y elipsis con contexto, las mismas frases sin contexto, saludos, ayuda y silencio); 0 ejecuciones "
    "erroneas. Las frases nuevas las redacto el implementador **despues** de disenar las reglas: son una prueba de "
    "regresion, no una cifra externa (el conjunto ciego, que solo puede aportar el usuario, esta pendiente)."
)

_NOMBRE_CATEGORIA = {
    "datos": "Preguntas de datos", "comando": "Comandos de control",
    "sugerencia": "Sugerencias (Fase 3)", "fuera": "Fuera de dominio",
    "registros": "Registros, estado y pantallas (Fase 2)",
    "dialogo": "Diálogo, saludos y silencio (Fase 3; las frases con contexto llevan sus frases previas)",
}


def _describir_esperado(item):
    if item["destino"] == "asistente":
        return f"asistente: {item['herramienta']} {json.dumps(item['argumentos'], ensure_ascii=False)}"
    if item["destino"] == "comando":
        return f"comando: {item['accion']} ({item['zona'] or 'sin zona'})"
    return item["destino"]


def _describir_obtenido(obtenido):
    if obtenido["destino"] == "asistente":
        return f"asistente: {obtenido['herramienta']} {json.dumps(obtenido['argumentos'], ensure_ascii=False)}"
    if obtenido["destino"] == "comando":
        return f"comando: {obtenido['accion']} ({obtenido['zona'] or 'sin zona'})"
    return obtenido["destino"]


def _seccion_conversacional(conv):
    lineas = [
        "", "## 3. Conversacional: enrutamiento completo (hablarle al Jarvis)", "",
        "> **Este conjunto no es un conjunto ciego**: lo redacto quien construyo el sistema, a partir del escenario "
        "descrito por el usuario (hablar como a una persona, controlar el programa por voz, pedir sugerencias). "
        "Se congelo en git y se etiqueto **antes** de medir. La primera corrida se registra abajo; "
        "despues se corrigieron dos defectos de seguridad que esa corrida destapo (la tabla viva los incluye). Mide la decision completa: ejecutar un comando, consultar datos o no entender.",
        "",
        "| Categoria | Frases | Correctas (estricto) | Sin ejecucion erronea |", "|---|---|---|---|",
    ]
    for categoria in ("datos", "comando", "sugerencia", "fuera", "registros", "dialogo"):
        c = conv["por_categoria"].get(categoria)
        if c:
            lineas.append(f"| {_NOMBRE_CATEGORIA[categoria]} | {c['total']} | "
                          f"{c['correctos']}/{c['total']} ({c['correctos'] / (c['total'] or 1):.0%}) | "
                          f"{c['seguros']}/{c['total']} |")
    lineas += ["", PRIMERA_CORRIDA_CONVERSACIONAL, "", NOTA_NUEVO_NUCLEO, "", NOTA_FASE3]
    lineas += ["", "Correcta: el destino y sus detalles coinciden con la etiqueta (herramienta y argumentos en datos; "
                   "accion y zona en comandos). *Sin ejecucion erronea*: no se ejecuto un comando equivocado "
                   "(no entender es un fallo seguro).", ""]
    erroneas = conv["ejecuciones_erroneas"]
    lineas += ["#### Ejecuciones erroneas (peor que no entender)", ""]
    if erroneas:
        lineas += ["| Frase | Se esperaba | Se ejecuto |", "|---|---|---|"]
        lineas += [f"| {e['texto']} | {_describir_esperado(e['esperado'])} | {_describir_obtenido(e['obtenido'])} |"
                   for e in erroneas]
    else:
        lineas.append("Ninguna.")
    fallos = [d for d in conv["detalle"] if not d["correcto"] and d not in erroneas]
    if fallos:
        lineas += ["", "#### Otros fallos (no entendio o respondio otra cosa)", "",
                   "| Frase | Se esperaba | Obtenido |", "|---|---|---|"]
        lineas += [f"| {d['texto']} | {_describir_esperado(d['esperado'])} | {_describir_obtenido(d['obtenido'])} |"
                   for d in fallos]
    return lineas


def renderizar_reporte(desarrollo, prueba, narracion, modelo, conversacional=None):
    lineas = [
        "# Evaluacion del asistente conversacional (Pilar 2)",
        "",
        "Enfoque: **reglas deterministas eligen la consulta; el LLM local solo redacta la respuesta** "
        f"(modelo `{modelo}` en Ollama). Antecedente: el tool-calling nativo con ese modelo dio 0/12 en el "
        "spike (ver adenda del spec).",
        "",
        "## 1. Clasificacion de preguntas (reglas, sin LLM)",
        "",
        "> **Desarrollo**: las preguntas que se miraron al escribir las reglas (no es una medida independiente). "
        "**Prueba**: conjunto escrito y commiteado antes de las reglas; **es la cifra citable, con reservas**: "
        "lo redacto el mismo autor del clasificador en la misma sesion, asi que es optimista frente a preguntas "
        "escritas por terceros. Ademas, sus etiquetas se corrigieron (se agrego `tipo`) **despues de la revision** "
        "independiente: la primera corrida, con las etiquetas originales, fue 33/33, pero ya no es reproducible "
        "con los datos actuales.",
        "",
        *_tabla_clasificacion("Desarrollo", desarrollo),
        *_tabla_clasificacion("Prueba", prueba),
    ]
    fallos = [d for d in prueba["detalle"] if not d["argumentos_ok"]]
    if fallos:
        lineas += ["#### Preguntas de Prueba falladas", "", "| Pregunta | Esperado | Obtenido |", "|---|---|---|"]
        for d in fallos:
            esperado = f"{d['esperada']} {json.dumps(d['argumentos_esperados'], ensure_ascii=False)}"
            obtenido = f"{d['elegida']} {json.dumps(d['argumentos_modelo'], ensure_ascii=False)}"
            lineas.append(f"| {d['pregunta']} | {esperado} | {obtenido} |")
        lineas.append("")
    lineas += [
        "### Limitaciones conocidas del clasificador",
        "",
        "Se responden con un limite explicito o no se responden, nunca con datos de mas:",
        "",
        "- No hay conteo de evidencias ni de turnos: *\"cuantas fotos hay\"* devuelve la lista (hasta 20) y la "
        "respuesta dice *\"al menos N\"* cuando llega al tope.",
        "- Un tiempo que no se sabe traducir (*ayer, esta tarde, el lunes, a las 3 pm, hace 3 dias, hace mas de "
        "una hora*), dos zonas, dos tipos en un listado o dos intenciones en una pregunta: se responde *\"no "
        "entendi\"*.",
        "- Una zona que no existe en la BD (*\"la cocina\"*) no se detecta: la consulta sale sin filtro de zona, "
        "y cada respuesta termina con *\"(Consulta: ..., todas las zonas, ...)\"* para que se note.",
        "- Los conjuntos no incluyen preguntas escritas por terceros ni transcripciones reales de voz.",
        "",
        "## 2. Narracion (LLM local con guardarrail, datos fijos)",
        "",
        "El LLM redacta la respuesta; el codigo la verifica (cifras ajenas a los datos y hechos clave de las "
        "primeras filas) y, si falla o el LLM no esta, responde con una **plantilla** determinista. La tabla "
        "separa dos cosas: cuantas veces el LLM pasa el guardarrail por si solo, y la calidad de la respuesta "
        "**final** que recibe el usuario.",
        "",
        "> Las metricas de la respuesta final usan tokenizado propio y hechos clave escritos a mano por caso, "
        "pero comparten con el verificador la definicion de fuente de cifras (solo los datos, no la pregunta); "
        "un caso es una pregunta-trampa con una cifra ajena a los datos. **Ninguna prueba que la respuesta sea "
        "correcta**: no detectan atribuciones erroneas (una cifra real asignada a lo que no corresponde, p. ej. "
        "*\"dos videos y una foto\"* cuando es uno de cada), ni omisiones sutiles, ni la calidad de la prosa; para eso estan los "
        "ejemplos. La fidelidad no detecta cifras escritas con letras. Que la plantilla sea fiel por "
        "construccion se verifica con un test, no con esta medicion.",
        "",
        "| Metrica | Resultado |", "|---|---|",
        _fila_de_metrica("Respuestas del LLM aceptadas por el guardarrail", narracion["llm_validas"], narracion["total"]),
        _fila_de_metrica("Fidelidad numerica (respuesta final)", narracion["fieles"], narracion["total"]),
        _fila_de_metrica("Cobertura de hechos clave (respuesta final)", narracion["completas"], narracion["total"]),
        f"| Latencia mediana (incluye el intento del LLM) | {narracion['latencia_mediana_seg']:.1f} s |",
        f"| Latencia maxima | {narracion['latencia_maxima_seg']:.1f} s |",
        "",
        "| Pregunta | Respuesta final | Origen | Segundos | Cifras ajenas | Hechos que faltan | Por que se rechazo al LLM |",
        "|---|---|---|---|---|---|---|",
    ]
    for d in narracion["detalle"]:
        respuesta = d["respuesta"].replace("|", "/").replace("\n", " ")
        lineas.append(f"| {d['pregunta']} | {respuesta} | {d['origen']} | {d['segundos']:.1f} | "
                      f"{', '.join(d['inventados']) or '-'} | {', '.join(d['faltan']) or '-'} | "
                      f"{'; '.join(d['problemas']) or '-'} |")
    if conversacional is not None:
        lineas += _seccion_conversacional(conversacional)
    return "\n".join(lineas) + "\n"


def main():
    desarrollo = clasificar(json.loads(DESARROLLO.read_text(encoding="utf-8")), ZONAS_EVALUACION, AHORA_EVALUACION)
    prueba = clasificar(json.loads(PRUEBA.read_text(encoding="utf-8")), ZONAS_EVALUACION, AHORA_EVALUACION)
    cliente = OllamaCliente()
    try:  # con el guardarrail, un Ollama caido produciria un reporte 100% plantilla que parece bueno
        cliente.chat([{"role": "user", "content": "Responde solo: ok"}])
    except AsistenteNoDisponible as exc:
        sys.exit(f"{exc}\nLa parte de narracion necesita Ollama corriendo con el modelo {cliente.modelo}.")
    narracion = narrar_casos(casos_narracion(), cliente)
    conversacional = evaluar_conversacional(
        json.loads(CONVERSACIONAL.read_text(encoding="utf-8")), ZONAS_EVALUACION, AHORA_EVALUACION)
    REPORTE.parent.mkdir(parents=True, exist_ok=True)
    REPORTE.write_text(renderizar_reporte(desarrollo, prueba, narracion, cliente.modelo, conversacional),
                         encoding="utf-8")
    print(f"Reporte escrito en {REPORTE}")


if __name__ == "__main__":
    main()
