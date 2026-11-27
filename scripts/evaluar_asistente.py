"""Evaluacion formal del asistente conversacional (Pilar 2).

Mide dos cosas por separado:
  1. Clasificacion (reglas, sin LLM): si la pregunta se traduce a la herramienta
     y los argumentos correctos. Se reporta sobre un conjunto de DESARROLLO (el
     que se miro al escribir las reglas) y uno de PRUEBA congelado antes de
     implementarlas; la cifra honesta es la de prueba.
  2. Narracion (LLM local): latencia y fidelidad numerica sobre casos con datos
     fijos (no toca la BD).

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

def numeros_inventados(respuesta, fuente):
    """Cifras que el LLM escribio y que no estan en lo que se le entrego.
    Heuristica: no detecta numeros escritos con letras ni valida que la cifra
    este bien ubicada, solo que exista en los datos o en la pregunta."""
    conocidos = set(re.findall(r"\d+", fuente))
    return sorted({n for n in re.findall(r"\d+", respuesta) if n not in conocidos})


def narrar_casos(casos, cliente, reloj=time.perf_counter):
    detalle, latencias = [], []
    for caso in casos:
        fuente = mensajes_de_narracion(caso["pregunta"], caso["filas"])[1]["content"]
        inicio = reloj()
        respuesta = narrar(caso["pregunta"], caso["filas"], cliente)
        segundos = reloj() - inicio
        latencias.append(segundos)
        detalle.append({"pregunta": caso["pregunta"], "respuesta": respuesta, "segundos": segundos,
                        "inventados": numeros_inventados(respuesta, fuente)})
    return {
        "total": len(casos),
        "fieles": sum(not d["inventados"] for d in detalle),
        "latencia_mediana_seg": statistics.median(latencias) if latencias else 0.0,
        "latencia_maxima_seg": max(latencias) if latencias else 0.0,
        "detalle": detalle,
    }


def casos_narracion():
    """Casos con datos fijos, uno por forma de datos que devuelven las herramientas."""
    def t(h, m):
        return datetime(2026, 11, 27, h, m)

    incidencias = [
        {"IdIncidencia": 1, "Zona": "Patio", "Tipo": "Sabotaje", "Severidad": "Alta",
         "Descripcion": "Camara tapada con tela", "FechaHora": t(11, 20)},
        {"IdIncidencia": 2, "Zona": "Ingreso", "Tipo": "Panico", "Severidad": "Critica",
         "Descripcion": "Boton de panico presionado", "FechaHora": t(11, 35)},
        {"IdIncidencia": 3, "Zona": "Patio", "Tipo": "Amenaza", "Severidad": "Alta",
         "Descripcion": "Persona con arma detectada", "FechaHora": t(11, 50)},
    ]
    muchas = [{"IdIncidencia": i, "Zona": "Pasillo" if i % 2 else "Patio", "Tipo": "Sabotaje",
               "Severidad": "Normal", "Descripcion": f"Evento numero {i}", "FechaHora": t(8 + i // 6, (i * 7) % 60)}
              for i in range(15)]
    return [
        {"pregunta": "¿qué pasó en el patio en la última hora?", "filas": incidencias},
        {"pregunta": "¿hubo alguna incidencia en el ingreso?", "filas": incidencias[1:2]},
        {"pregunta": "¿cuántas incidencias de cada tipo hubo hoy?",
         "filas": [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 2}, {"Tipo": "Amenaza", "Total": 1}]},
        {"pregunta": "¿en qué zona hubo más incidencias?",
         "filas": [{"Zona": "Patio", "Total": 5}, {"Zona": "Ingreso", "Total": 3}, {"Zona": "Pasillo", "Total": 1}]},
        {"pregunta": "¿qué evidencias hay del patio?",
         "filas": [{"Zona": "Patio", "TipoArchivo": "foto", "FechaCaptura": t(11, 22), "Usuario": "Operador Uno",
                    "RutaArchivo": "C:/evidencias/patio_1.jpg", "HashSHA256": "ab" * 32},
                   {"Zona": "Patio", "TipoArchivo": "video", "FechaCaptura": t(11, 51), "Usuario": "Operador Uno",
                    "RutaArchivo": "C:/evidencias/patio_2.mp4", "HashSHA256": "cd" * 32}]},
        {"pregunta": "¿cuánto duraron los últimos turnos?",
         "filas": [{"Usuario": "Operador Uno", "DuracionMinutos": 480, "FechaCierre": t(8, 0)},
                   {"Usuario": "Operador Dos", "DuracionMinutos": 455, "FechaCierre": t(10, 30)}]},
        {"pregunta": "dame las últimas incidencias", "filas": muchas},
        {"pregunta": "¿cuántas incidencias hubo en cada zona?", "filas": [{"Zona": "Patio", "Total": 1}]},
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
        "**Prueba**: conjunto congelado en git antes de implementar las reglas; **la cifra citable es la de Prueba**. "
        "Limitacion declarada: ambos conjuntos los redacto el mismo autor del clasificador, asi que la cifra de "
        "Prueba es optimista frente a preguntas escritas por terceros.",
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
        "## 2. Narracion (LLM local, datos fijos)",
        "",
        "> Mide **latencia** y **fidelidad numerica** (todo numero que el LLM escribe debe existir en los datos o en "
        "la pregunta; heuristica: no detecta cifras escritas con letras). La calidad de la prosa es subjetiva y se "
        "muestra con ejemplos, no con un porcentaje.",
        "",
        "| Metrica | Resultado |", "|---|---|",
        _fila_de_metrica("Fidelidad numerica", narracion["fieles"], narracion["total"]),
        f"| Latencia mediana | {narracion['latencia_mediana_seg']:.1f} s |",
        f"| Latencia maxima | {narracion['latencia_maxima_seg']:.1f} s |",
        "",
        "| Pregunta | Respuesta | Segundos | Cifras ajenas a los datos |", "|---|---|---|---|",
    ]
    for d in narracion["detalle"]:
        respuesta = d["respuesta"].replace("|", "/").replace("\n", " ")
        lineas.append(f"| {d['pregunta']} | {respuesta} | {d['segundos']:.1f} | {', '.join(d['inventados']) or '-'} |")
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
