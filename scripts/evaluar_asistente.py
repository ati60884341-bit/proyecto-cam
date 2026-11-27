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

from app.services.asistente_herramientas import sin_tildes  # noqa: E402
from app.services.asistente_reglas import interpretar_pregunta  # noqa: E402
from app.services.asistente_service import (  # noqa: E402
    AsistenteNoDisponible, OllamaCliente, mensajes_de_narracion, narrar)

DESARROLLO = RAIZ_PROYECTO / "scripts" / "data" / "preguntas_asistente.json"
PRUEBA = RAIZ_PROYECTO / "scripts" / "data" / "preguntas_asistente_prueba.json"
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
    detalle, latencias = [], []
    for caso in casos:
        herramienta = caso.get("herramienta")
        fuente = mensajes_de_narracion(caso["pregunta"], caso["filas"], herramienta)[1]["content"]
        inicio = reloj()
        respuesta = narrar(caso["pregunta"], caso["filas"], cliente, herramienta)
        segundos = reloj() - inicio
        latencias.append(segundos)
        faltan = [h for h in caso.get("debe_mencionar", []) if _plano(h) not in _plano(respuesta)]
        detalle.append({"pregunta": caso["pregunta"], "respuesta": respuesta, "segundos": segundos,
                        "inventados": numeros_inventados(respuesta, fuente), "faltan": faltan})
    return {
        "total": len(casos),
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


def renderizar_reporte(desarrollo, prueba, narracion, modelo):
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
        "## 2. Narracion (LLM local, datos fijos)",
        "",
        "> Dos metricas automaticas, **ninguna prueba que la respuesta sea correcta**: *fidelidad numerica* (toda "
        "cifra, hora o fecha que escribe el LLM existe tal cual en los datos o en la pregunta; no detecta cifras "
        "escritas con letras ni una cifra real atribuida a lo que no corresponde) y *cobertura* (la respuesta "
        "menciona los hechos clave del caso; no detecta que esten mal asociados). No detectan omisiones sutiles "
        "ni atribuciones erroneas: la calidad de la prosa se juzga leyendo los ejemplos de abajo.",
        "",
        "| Metrica | Resultado |", "|---|---|",
        _fila_de_metrica("Fidelidad numerica", narracion["fieles"], narracion["total"]),
        _fila_de_metrica("Cobertura de hechos clave", narracion["completas"], narracion["total"]),
        f"| Latencia mediana | {narracion['latencia_mediana_seg']:.1f} s |",
        f"| Latencia maxima | {narracion['latencia_maxima_seg']:.1f} s |",
        "",
        "| Pregunta | Respuesta | Segundos | Cifras ajenas a los datos | Hechos clave que faltan |",
        "|---|---|---|---|---|",
    ]
    for d in narracion["detalle"]:
        respuesta = d["respuesta"].replace("|", "/").replace("\n", " ")
        lineas.append(f"| {d['pregunta']} | {respuesta} | {d['segundos']:.1f} | "
                      f"{', '.join(d['inventados']) or '-'} | {', '.join(d['faltan']) or '-'} |")
    return "\n".join(lineas) + "\n"


def main():
    desarrollo = clasificar(json.loads(DESARROLLO.read_text(encoding="utf-8")), ZONAS_EVALUACION, AHORA_EVALUACION)
    prueba = clasificar(json.loads(PRUEBA.read_text(encoding="utf-8")), ZONAS_EVALUACION, AHORA_EVALUACION)
    cliente = OllamaCliente()
    try:
        narracion = narrar_casos(casos_narracion(), cliente)
    except AsistenteNoDisponible as exc:
        sys.exit(f"{exc}\nLa parte de narracion necesita Ollama corriendo con el modelo {cliente.modelo}.")
    REPORTE.parent.mkdir(parents=True, exist_ok=True)
    REPORTE.write_text(renderizar_reporte(desarrollo, prueba, narracion, cliente.modelo), encoding="utf-8")
    print(f"Reporte escrito en {REPORTE}")


if __name__ == "__main__":
    main()
