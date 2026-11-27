"""Mide la latencia de la narracion del asistente (LLM local) SIN y CON la carga del detector
YOLO corriendo a la vez (scripts/carga_yolo.py). Requiere Ollama con el modelo descargado.
La primera llamada tras un rato de inactividad paga la carga del modelo en memoria (arranque
en frio); por eso conviene leer tambien el maximo de la corrida "SIN carga".

Uso: python scripts/medir_latencia_con_carga.py"""
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from scripts import evaluar_asistente as ev  # noqa: E402
from app.services.asistente_service import OllamaCliente  # noqa: E402

CARGA = Path(__file__).with_name("carga_yolo.py")


def correr(etiqueta):
    r = ev.narrar_casos(ev.casos_narracion(), OllamaCliente())
    seg = [d["segundos"] for d in r["detalle"]]
    timeouts = sum(any("timed out" in p for p in d["problemas"]) for d in r["detalle"])
    print(f"[{etiqueta}] mediana={statistics.median(seg):.1f}s  max={max(seg):.1f}s  "
          f"LLM aceptado={r['llm_validas']}/{r['total']}  timeouts={timeouts}", flush=True)
    for d in r["detalle"]:
        print(f"   {d['segundos']:5.1f}s {d['origen']:9s} {d['pregunta'][:55]}", flush=True)


def main():
    print(f"CPU logicas: {os.cpu_count()}", flush=True)
    correr("SIN carga")
    proc = subprocess.Popen([sys.executable, str(CARGA)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    for linea in proc.stdout:
        if "LISTO" in linea:
            break
    time.sleep(8)  # que la carga se estabilice
    try:
        correr("CON carga YOLO")
    finally:
        proc.terminate()
        tasas = [float(l.split(":")[1]) for l in proc.stdout.read().splitlines() if l.startswith("inferencias/s")]
        if tasas:
            print(f"carga YOLO durante la medicion: {statistics.mean(tasas):.1f} inferencias/s")


if __name__ == "__main__":
    main()
