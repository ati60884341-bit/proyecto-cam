import json
from datetime import datetime

import pytest
import requests

from app.services import asistente_service as svc
from app.services.asistente_herramientas import HERRAMIENTAS

AHORA = datetime(2026, 11, 27, 12, 0)


@pytest.fixture(autouse=True)
def sin_bd(monkeypatch):
    """Ningun test de este archivo debe tocar SQL Server."""
    monkeypatch.setattr(svc.zona_model, "listar", lambda: [{"Nombre": "Ingreso"}, {"Nombre": "Patio"}])


class ClienteFalso:
    """Mismo contrato que OllamaCliente.chat: devuelve el `message` de Ollama."""

    def __init__(self, *mensajes):
        self._mensajes = list(mensajes)
        self.llamadas = []

    def chat(self, mensajes, herramientas=None):
        self.llamadas.append((list(mensajes), herramientas))
        return self._mensajes.pop(0)


def _tool_call(nombre, argumentos):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": nombre, "arguments": argumentos}}]}


# ---------------- OllamaCliente ----------------

class RespuestaFalsa:
    def __init__(self, status=200, cuerpo=None, json_invalido=False):
        self.status_code = status
        self._cuerpo = cuerpo
        self._json_invalido = json_invalido

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        if self._json_invalido:
            raise ValueError("no es json")
        return self._cuerpo


def test_ollama_cliente_manda_modelo_herramientas_y_stream_false(monkeypatch):
    enviados = {}

    def _post(url, json=None, timeout=None):
        enviados.update(url=url, json=json, timeout=timeout)
        return RespuestaFalsa(cuerpo={"message": {"role": "assistant", "content": "hola"}})

    monkeypatch.setattr(svc.requests, "post", _post)

    mensaje = svc.OllamaCliente().chat([{"role": "user", "content": "hola"}], HERRAMIENTAS)

    assert mensaje["content"] == "hola"
    assert enviados["url"].endswith("/api/chat")
    assert enviados["json"]["model"] == svc.OLLAMA_MODELO
    assert enviados["json"]["stream"] is False
    assert enviados["json"]["tools"] == HERRAMIENTAS
    assert enviados["json"]["options"]["temperature"] == 0
    assert enviados["timeout"] == svc.OLLAMA_TIMEOUT_SEG


def test_ollama_cliente_sin_herramientas_no_manda_campo_tools(monkeypatch):
    enviados = {}
    monkeypatch.setattr(svc.requests, "post", lambda url, json=None, timeout=None: (
        enviados.update(json=json), RespuestaFalsa(cuerpo={"message": {"content": "x"}}))[1])

    svc.OllamaCliente().chat([{"role": "user", "content": "hola"}])

    assert "tools" not in enviados["json"]


def test_ollama_cliente_connection_error_lanza_AsistenteNoDisponible(monkeypatch):
    def _post(*a, **k):
        raise requests.ConnectionError("rechazado")

    monkeypatch.setattr(svc.requests, "post", _post)

    with pytest.raises(svc.AsistenteNoDisponible):
        svc.OllamaCliente().chat([])


@pytest.mark.parametrize("respuesta", [
    RespuestaFalsa(status=500),
    RespuestaFalsa(json_invalido=True),
    RespuestaFalsa(cuerpo={"sin_message": 1}),
])
def test_ollama_cliente_http_500_json_invalido_o_sin_message_lanzan_AsistenteNoDisponible(monkeypatch, respuesta):
    monkeypatch.setattr(svc.requests, "post", lambda *a, **k: respuesta)

    with pytest.raises(svc.AsistenteNoDisponible):
        svc.OllamaCliente().chat([])


def test_ollama_cliente_timeout_lanza_AsistenteNoDisponible(monkeypatch):
    def _post(*a, **k):
        raise requests.Timeout("lento")

    monkeypatch.setattr(svc.requests, "post", _post)

    with pytest.raises(svc.AsistenteNoDisponible):
        svc.OllamaCliente().chat([])


# ---------------- elegir_herramienta / responder ----------------

def test_elegir_herramienta_devuelve_nombre_y_argumentos():
    cliente = ClienteFalso(_tool_call("listar_incidencias", {"zona": "Patio", "minutos_atras": 60}))

    assert svc.elegir_herramienta("¿qué pasó en el patio?", cliente, AHORA) == (
        "listar_incidencias", {"zona": "Patio", "minutos_atras": 60})
    mensajes, herramientas = cliente.llamadas[0]
    assert herramientas == HERRAMIENTAS
    assert "2026-11-27 12:00" in mensajes[0]["content"]
    assert "Patio" in mensajes[0]["content"]


def test_elegir_herramienta_sin_tool_calls_devuelve_None():
    cliente = ClienteFalso({"role": "assistant", "content": "Hola"})

    assert svc.elegir_herramienta("hola", cliente, AHORA) is None


def test_responder_ejecuta_herramienta_y_hace_segunda_llamada_con_resultado(monkeypatch):
    fila = {"Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": datetime(2026, 11, 27, 11, 20)}
    monkeypatch.setattr(svc, "ejecutar_herramienta", lambda nombre, args, ahora: [fila])
    cliente = ClienteFalso(
        _tool_call("listar_incidencias", {"zona": "Patio"}),
        {"role": "assistant", "content": "  Hubo un sabotaje en Patio a las 11:20.  "},
    )

    respuesta = svc.responder("¿qué pasó en el patio?", cliente, AHORA)

    assert respuesta == "Hubo un sabotaje en Patio a las 11:20."
    segunda_llamada, herramientas = cliente.llamadas[1]
    assert herramientas is None
    assert segunda_llamada[-1]["role"] == "tool"
    assert json.loads(segunda_llamada[-1]["content"]) == [
        {"Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-27 11:20:00"}]


def test_responder_sin_herramienta_devuelve_el_contenido_directo():
    cliente = ClienteFalso({"role": "assistant", "content": "Soy el asistente de CAM."})

    assert svc.responder("hola", cliente, AHORA) == "Soy el asistente de CAM."
    assert len(cliente.llamadas) == 1


@pytest.mark.parametrize("llamada", [
    _tool_call("atender", {"id": 1}),
    _tool_call("listar_incidencias", {"minutos_atras": "una hora"}),
])
def test_responder_herramienta_inexistente_o_argumentos_malos_devuelve_mensaje_amable(llamada):
    cliente = ClienteFalso(llamada)

    respuesta = svc.responder("pregunta rara", cliente, AHORA)

    assert respuesta == svc.MENSAJE_NO_PUDE_RESPONDER
    assert len(cliente.llamadas) == 1


def test_responder_consulta_sin_filas_no_llama_al_modelo_por_segunda_vez(monkeypatch):
    monkeypatch.setattr(svc, "ejecutar_herramienta", lambda nombre, args, ahora: [])
    cliente = ClienteFalso(_tool_call("listar_incidencias", {"zona": "Patio"}))

    assert svc.responder("¿qué pasó en el patio?", cliente, AHORA) == "No encontré registros para esa consulta."
    assert len(cliente.llamadas) == 1


def test_responder_propaga_AsistenteNoDisponible():
    class Caido:
        def chat(self, mensajes, herramientas=None):
            raise svc.AsistenteNoDisponible("sin Ollama")

    with pytest.raises(svc.AsistenteNoDisponible):
        svc.responder("hola", Caido(), AHORA)


# ---------------- resumen de turno ----------------

def test_generar_resumen_sin_incidencias_no_llama_al_modelo(monkeypatch):
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: [])
    cliente = ClienteFalso()

    assert svc.generar_resumen_turno(AHORA, None, cliente) == "Sin incidencias en el turno."
    assert cliente.llamadas == []


def test_generar_resumen_con_incidencias_manda_filas_y_conteo_al_modelo(monkeypatch):
    recibido = {}
    filas = [{"Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": datetime(2026, 11, 27, 11, 20)}]
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: recibido.update(kw) or filas)
    monkeypatch.setattr(svc.incidencia_model, "conteo_por_tipo", lambda **kw: [{"Tipo": "Sabotaje", "Total": 1}])
    cliente = ClienteFalso({"role": "assistant", "content": "En tu turno hubo 1 sabotaje en Patio."})

    resumen = svc.generar_resumen_turno(AHORA, None, cliente)

    assert resumen == "En tu turno hubo 1 sabotaje en Patio."
    assert recibido["desde"] == AHORA and recibido["hasta"] is None
    mensajes, herramientas = cliente.llamadas[0]
    assert herramientas is None
    texto = " ".join(m["content"] for m in mensajes)
    assert "Sabotaje" in texto and "Patio" in texto


# ---------------- AsistenteThread ----------------

def _correr(tarea):
    hilo = svc.AsistenteThread(tarea)
    respuestas, caidas = [], []
    hilo.respuesta_lista.connect(respuestas.append)
    hilo.no_disponible.connect(caidas.append)
    hilo.run()
    return respuestas, caidas


def test_asistente_thread_emite_respuesta_lista():
    assert _correr(lambda: "listo") == (["listo"], [])


def test_asistente_thread_emite_no_disponible_ante_AsistenteNoDisponible():
    def tarea():
        raise svc.AsistenteNoDisponible("sin Ollama")

    respuestas, caidas = _correr(tarea)

    assert respuestas == [] and caidas == ["sin Ollama"]


def test_asistente_thread_emite_no_disponible_ante_cualquier_excepcion():
    def tarea():
        raise RuntimeError("bug inesperado")

    respuestas, caidas = _correr(tarea)

    assert respuestas == [] and len(caidas) == 1 and "bug inesperado" in caidas[0]
