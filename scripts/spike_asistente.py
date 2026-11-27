"""SPIKE DESCARTABLE: mide si qwen2.5:1.5b-instruct elige bien herramientas
y en cuanto tiempo, contra el Ollama local. No es parte de la tesis."""
import statistics
import time
from datetime import datetime

import requests

URL = "http://localhost:11434/api/chat"
MODELO = "qwen2.5:1.5b-instruct"

HERRAMIENTAS = [
    {"type": "function", "function": {
        "name": "listar_incidencias",
        "description": "Lista incidencias registradas, opcionalmente de una zona y de los ultimos N minutos.",
        "parameters": {"type": "object", "properties": {
            "zona": {"type": "string", "description": "Ingreso, Patio, Estacionamiento o Pasillo"},
            "minutos_atras": {"type": "integer", "description": "ventana en minutos hacia atras"},
        }}}},
    {"type": "function", "function": {
        "name": "contar_incidencias_por_tipo",
        "description": "Cuenta incidencias agrupadas por tipo (Sabotaje, Panico, Amenaza...).",
        "parameters": {"type": "object", "properties": {
            "zona": {"type": "string"},
            "minutos_atras": {"type": "integer"},
        }}}},
]

PREGUNTAS = [
    ("¿qué pasó en el patio en la última hora?", "listar_incidencias"),
    ("¿hubo alguna incidencia en el ingreso en los últimos 30 minutos?", "listar_incidencias"),
    ("muéstrame las incidencias del estacionamiento", "listar_incidencias"),
    ("¿qué pasó en el pasillo hace 2 horas?", "listar_incidencias"),
    ("dame las últimas incidencias", "listar_incidencias"),
    ("¿cuántos sabotajes hubo en total?", "contar_incidencias_por_tipo"),
    ("¿cuántas incidencias de cada tipo hubo en el patio?", "contar_incidencias_por_tipo"),
    ("cuenta las incidencias por tipo de la última hora", "contar_incidencias_por_tipo"),
    ("¿cuántas amenazas y pánicos hubo hoy en el ingreso?", "contar_incidencias_por_tipo"),
    ("¿hubo algo raro en el patio?", "listar_incidencias"),
    ("resumen de incidencias por tipo en el estacionamiento", "contar_incidencias_por_tipo"),
    ("¿qué incidencias ocurrieron en el ingreso hace 15 minutos?", "listar_incidencias"),
]


def main():
    aciertos, tiempos = 0, []
    for pregunta, esperada in PREGUNTAS:
        mensajes = [
            {"role": "system", "content": (
                "Eres el asistente de un sistema de videovigilancia. Para datos del sistema usa SIEMPRE "
                f"una herramienta, nunca inventes. Hora actual: {datetime.now():%Y-%m-%d %H:%M}.")},
            {"role": "user", "content": pregunta},
        ]
        inicio = time.time()
        r = requests.post(URL, json={"model": MODELO, "messages": mensajes, "tools": HERRAMIENTAS,
                                     "stream": False, "options": {"temperature": 0}}, timeout=120)
        r.raise_for_status()
        segundos = time.time() - inicio
        llamadas = r.json()["message"].get("tool_calls") or []
        elegida = llamadas[0]["function"]["name"] if llamadas else None
        args = llamadas[0]["function"]["arguments"] if llamadas else None
        ok = elegida == esperada
        aciertos += ok
        tiempos.append(segundos)
        print(f"{'OK ' if ok else 'XX '} {segundos:5.1f}s  {elegida} {args}  <- {pregunta}")
    print(f"\nAciertos: {aciertos}/{len(PREGUNTAS)}  mediana: {statistics.median(tiempos):.1f}s")


if __name__ == "__main__":
    main()
