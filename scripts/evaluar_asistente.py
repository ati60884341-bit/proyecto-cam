"""Evaluacion formal del asistente: contra el Ollama local, mide si el
modelo elige la herramienta correcta (y sus argumentos) para un conjunto de
preguntas etiquetadas a mano.

Uso (requiere Ollama corriendo con el modelo descargado):
    python scripts/evaluar_asistente.py
"""
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROYECTO))

from app.services.asistente_service import OllamaCliente, elegir_herramienta  # noqa: E402

PREGUNTAS = RAIZ_PROYECTO / "scripts" / "data" / "preguntas_asistente.json"
REPORTE = RAIZ_PROYECTO / "docs" / "resultados" / "evaluacion_asistente.md"
ARGUMENTOS_EVALUADOS = ("zona", "minutos_atras")


def _igual(esperado, obtenido):
    if isinstance(esperado, str) and isinstance(obtenido, str):
        return esperado.lower() == obtenido.lower()
    return esperado == obtenido


def _argumentos_ok(esperados, obtenidos):
    return all(_igual(esperados.get(k), obtenidos.get(k)) for k in ARGUMENTOS_EVALUADOS)


def evaluar(preguntas, cliente, ahora, reloj=time.perf_counter):
    detalle, latencias = [], []
    for item in preguntas:
        inicio = reloj()
        eleccion = elegir_herramienta(item["pregunta"], cliente, ahora)
        segundos = reloj() - inicio
        latencias.append(segundos)
        elegida, args = eleccion if eleccion else (None, {})
        herramienta_ok = elegida == item["herramienta"]
        detalle.append({
            "pregunta": item["pregunta"], "esperada": item["herramienta"], "elegida": elegida,
            "argumentos_esperados": item["argumentos"], "argumentos_modelo": args,
            "herramienta_ok": herramienta_ok,
            "argumentos_ok": herramienta_ok and _argumentos_ok(item["argumentos"], args),
            "segundos": segundos,
        })
    return {
        "total": len(preguntas),
        "herramienta_correcta": sum(d["herramienta_ok"] for d in detalle),
        "argumentos_correctos": sum(d["argumentos_ok"] for d in detalle),
        "latencia_mediana_seg": statistics.median(latencias) if latencias else 0.0,
        "detalle": detalle,
    }


def renderizar_reporte(resultado, modelo):
    total = resultado["total"] or 1
    lineas = [
        "# Evaluacion del asistente conversacional (Pilar 2)",
        "",
        f"Modelo: `{modelo}` (Ollama local). Preguntas etiquetadas: {resultado['total']}.",
        "",
        "> Alcance: esta evaluacion mide la **seleccion de funcion** (y sus argumentos), "
        "no la calidad de la prosa de la respuesta, que es subjetiva y se muestra aparte con ejemplos.",
        "",
        "| Metrica | Resultado |",
        "|---|---|",
        f"| Herramienta correcta | {resultado['herramienta_correcta']}/{resultado['total']} "
        f"({resultado['herramienta_correcta'] / total:.0%}) |",
        f"| Herramienta y argumentos correctos | {resultado['argumentos_correctos']}/{resultado['total']} "
        f"({resultado['argumentos_correctos'] / total:.0%}) |",
        f"| Latencia mediana de la eleccion | {resultado['latencia_mediana_seg']:.1f} s |",
    ]
    fallos = [d for d in resultado["detalle"] if not d["argumentos_ok"]]
    if fallos:
        lineas += ["", "## Preguntas falladas", "", "| Pregunta | Esperado | Obtenido |", "|---|---|---|"]
        for d in fallos:
            esperado = f"{d['esperada']} {json.dumps(d['argumentos_esperados'], ensure_ascii=False)}"
            obtenido = f"{d['elegida']} {json.dumps(d['argumentos_modelo'], ensure_ascii=False)}"
            lineas.append(f"| {d['pregunta']} | {esperado} | {obtenido} |")
    return "\n".join(lineas) + "\n"


def main():
    preguntas = json.loads(PREGUNTAS.read_text(encoding="utf-8"))
    cliente = OllamaCliente()
    resultado = evaluar(preguntas, cliente, datetime.now())
    REPORTE.parent.mkdir(parents=True, exist_ok=True)
    REPORTE.write_text(renderizar_reporte(resultado, cliente.modelo), encoding="utf-8")
    print(f"Reporte escrito en {REPORTE}")


if __name__ == "__main__":
    main()
