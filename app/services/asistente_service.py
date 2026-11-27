import json
from datetime import datetime

import requests
from PyQt6.QtCore import QThread, pyqtSignal

from app.config import OLLAMA_MODELO, OLLAMA_TIMEOUT_SEG, OLLAMA_URL
from app.models import incidencia_model, zona_model
from app.services.asistente_herramientas import HERRAMIENTAS, ejecutar_herramienta, filas_a_json

MENSAJE_NO_PUDE_RESPONDER = "No pude responder esa pregunta."
MENSAJE_SIN_REGISTROS = "No encontré registros para esa consulta."
MENSAJE_SIN_INCIDENCIAS_TURNO = "Sin incidencias en el turno."


class AsistenteNoDisponible(Exception):
    pass


class OllamaCliente:
    def __init__(self, url=OLLAMA_URL, modelo=OLLAMA_MODELO, timeout=OLLAMA_TIMEOUT_SEG):
        self.url = url
        self.modelo = modelo
        self.timeout = timeout

    def chat(self, mensajes, herramientas=None):
        cuerpo = {"model": self.modelo, "messages": mensajes, "stream": False, "options": {"temperature": 0}}
        if herramientas:
            cuerpo["tools"] = herramientas
        try:
            respuesta = requests.post(f"{self.url}/api/chat", json=cuerpo, timeout=self.timeout)
            respuesta.raise_for_status()
            return respuesta.json()["message"]
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            raise AsistenteNoDisponible(f"Asistente no disponible: {exc}") from exc


def _nombres_de_zonas():
    try:
        return [z["Nombre"] for z in zona_model.listar()]
    except Exception:
        return []


def _mensajes_iniciales(texto, ahora):
    zonas = ", ".join(_nombres_de_zonas())
    sistema = (
        "Eres el asistente de un sistema de videovigilancia (CAM). Para cualquier dato del sistema "
        "(incidencias, evidencias, turnos) usa SIEMPRE una herramienta; nunca inventes datos. "
        f"Hora actual: {ahora:%Y-%m-%d %H:%M}. Zonas disponibles: {zonas or 'desconocidas'}. "
        "Expresa los tiempos relativos (\"ultima hora\", \"hace 30 minutos\") en minutos_atras."
    )
    return [{"role": "system", "content": sistema}, {"role": "user", "content": texto}]


def _argumentos_como_dict(argumentos):
    if isinstance(argumentos, str):
        try:
            argumentos = json.loads(argumentos)
        except ValueError:
            return {}
    return argumentos if isinstance(argumentos, dict) else {}


def _pedir_herramienta(texto, cliente, ahora):
    mensajes = _mensajes_iniciales(texto, ahora)
    mensaje = cliente.chat(mensajes, HERRAMIENTAS)
    llamadas = mensaje.get("tool_calls") or []
    if not llamadas:
        return mensajes, mensaje, None
    funcion = llamadas[0]["function"]
    return mensajes, mensaje, (funcion["name"], _argumentos_como_dict(funcion.get("arguments")))


def elegir_herramienta(texto, cliente, ahora):
    return _pedir_herramienta(texto, cliente, ahora)[2]


def responder(texto, cliente=None, ahora=None):
    cliente = cliente or OllamaCliente()
    ahora = ahora or datetime.now()
    mensajes, mensaje, eleccion = _pedir_herramienta(texto, cliente, ahora)
    if eleccion is None:
        return (mensaje.get("content") or "").strip() or MENSAJE_NO_PUDE_RESPONDER

    nombre, argumentos = eleccion
    try:
        filas = ejecutar_herramienta(nombre, argumentos, ahora)
    except ValueError:
        return MENSAJE_NO_PUDE_RESPONDER
    if not filas:
        return MENSAJE_SIN_REGISTROS

    mensajes = mensajes + [mensaje, {"role": "tool", "content": filas_a_json(filas)}]
    return (cliente.chat(mensajes).get("content") or "").strip() or MENSAJE_NO_PUDE_RESPONDER


def generar_resumen_turno(desde, hasta, cliente=None):
    incidencias = incidencia_model.listar(limite=50, desde=desde, hasta=hasta)
    if not incidencias:
        return MENSAJE_SIN_INCIDENCIAS_TURNO
    conteo = incidencia_model.conteo_por_tipo(desde=desde, hasta=hasta)
    cliente = cliente or OllamaCliente()
    mensajes = [
        {"role": "system", "content": (
            "Eres el asistente de un sistema de videovigilancia. Redacta en espanol, en 2 o 3 frases "
            "habladas, un reporte de entrega de turno a partir de los datos. No inventes nada.")},
        {"role": "user", "content": (
            f"Incidencias del turno: {filas_a_json(incidencias)}\nConteo por tipo: {filas_a_json(conteo)}")},
    ]
    return (cliente.chat(mensajes).get("content") or "").strip() or MENSAJE_NO_PUDE_RESPONDER


class AsistenteThread(QThread):
    """Corre una llamada lenta al LLM fuera del hilo de la UI. Nunca deja
    escapar una excepcion: en un hilo, un fallo no atrapado cae al
    excepthook de PyQt y puede abortar el proceso entero sin traceback."""

    respuesta_lista = pyqtSignal(str)
    no_disponible = pyqtSignal(str)

    def __init__(self, tarea, parent=None):
        super().__init__(parent)
        self._tarea = tarea

    def run(self):
        try:
            self.respuesta_lista.emit(self._tarea())
        except AsistenteNoDisponible as exc:
            self.no_disponible.emit(str(exc))
        except Exception as exc:
            self.no_disponible.emit(f"Error inesperado del asistente: {exc}")
