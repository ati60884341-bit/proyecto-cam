import json
from datetime import datetime

import pytest
import requests

from app.services import asistente_service as svc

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

    def chat(self, mensajes):
        self.llamadas.append(list(mensajes))
        return self._mensajes.pop(0)


def _texto(contenido):
    return {"role": "assistant", "content": contenido}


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


def test_ollama_cliente_manda_modelo_stream_false_y_temperatura_cero_sin_tools(monkeypatch):
    enviados = {}

    def _post(url, json=None, timeout=None):
        enviados.update(url=url, json=json, timeout=timeout)
        return RespuestaFalsa(cuerpo={"message": {"role": "assistant", "content": "hola"}})

    monkeypatch.setattr(svc.requests, "post", _post)

    mensaje = svc.OllamaCliente().chat([{"role": "user", "content": "hola"}])

    assert mensaje["content"] == "hola"
    assert enviados["url"].endswith("/api/chat")
    assert enviados["json"]["model"] == svc.OLLAMA_MODELO
    assert enviados["json"]["stream"] is False
    assert "tools" not in enviados["json"]
    assert enviados["json"]["options"]["temperature"] == 0
    assert enviados["timeout"] == svc.OLLAMA_TIMEOUT_SEG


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


# ---------------- responder (reglas + LLM que narra) ----------------

FILA = {"IdIncidencia": 7, "Zona": "Patio", "Tipo": "Sabotaje", "Descripcion": "cable cortado",
        "FechaHora": datetime(2026, 11, 27, 11, 20)}


@pytest.fixture
def herramienta(monkeypatch):
    """Reemplaza la ejecucion de la herramienta por un registrador."""
    llamadas = []

    def _instalar(filas):
        monkeypatch.setattr(svc, "ejecutar_herramienta",
                            lambda nombre, args, ahora: llamadas.append((nombre, args)) or filas)
        return llamadas

    return _instalar


def test_responder_elige_la_herramienta_por_reglas_y_el_llm_solo_narra(herramienta):
    llamadas = herramienta([FILA])
    cliente = ClienteFalso(_texto("  Hubo un sabotaje en Patio a las 11:20.  "))

    respuesta = svc.responder("¿qué pasó en el patio en la última hora?", cliente, AHORA)

    assert respuesta == "Hubo un sabotaje en Patio a las 11:20."
    assert llamadas == [("listar_incidencias", {"zona": "Patio", "minutos_atras": 60})]
    assert len(cliente.llamadas) == 1  # una sola llamada al LLM: narrar, no elegir


def test_la_narracion_lleva_la_pregunta_el_total_y_los_datos_sin_campos_pesados(herramienta):
    fila = dict(FILA, RutaArchivo="C:/evidencias/x.jpg", HashSHA256="ab" * 32)
    herramienta([fila, fila])
    cliente = ClienteFalso(_texto("ok"))

    svc.responder("¿qué pasó en el patio?", cliente, AHORA)

    texto = " ".join(m["content"] for m in cliente.llamadas[0])
    assert "¿qué pasó en el patio?" in texto
    assert "2 registros" in texto
    assert "Sabotaje" in texto and "cable cortado" in texto and "27/11 11:20" in texto
    assert "RutaArchivo" not in texto and "HashSHA256" not in texto and "IdIncidencia" not in texto


def test_la_narracion_limita_las_filas_enviadas_pero_declara_el_total(herramienta):
    herramienta([dict(FILA, Descripcion=f"d{i}") for i in range(20)])
    cliente = ClienteFalso(_texto("ok"))

    svc.responder("¿qué pasó en el patio?", cliente, AHORA)

    texto = cliente.llamadas[0][-1]["content"]
    assert "20 registros" in texto
    assert texto.count("Sabotaje") == svc.LIMITE_FILAS_NARRACION
    assert str(svc.LIMITE_FILAS_NARRACION) in texto


def test_responder_pregunta_no_reconocida_no_toca_el_llm_ni_la_bd(monkeypatch):
    monkeypatch.setattr(svc, "ejecutar_herramienta", lambda *a: pytest.fail("no debe consultar la BD"))
    cliente = ClienteFalso()

    assert svc.responder("¿cuál es la capital de Francia?", cliente, AHORA) == svc.MENSAJE_NO_ENTENDI
    assert cliente.llamadas == []
    assert "última hora" in svc.MENSAJE_NO_ENTENDI  # el mensaje enseña como preguntar


def test_responder_consulta_sin_filas_no_llama_al_llm(herramienta):
    herramienta([])
    cliente = ClienteFalso()

    assert svc.responder("¿qué pasó en el patio?", cliente, AHORA) == "No encontré registros para esa consulta."
    assert cliente.llamadas == []


def test_responder_sin_filas_no_necesita_ollama(herramienta, monkeypatch):
    """Sin datos no hay nada que narrar: ni siquiera se construye el cliente."""
    herramienta([])
    monkeypatch.setattr(svc, "OllamaCliente", lambda: pytest.fail("no debe crear el cliente"))

    assert svc.responder("¿qué pasó en el patio?", ahora=AHORA) == svc.MENSAJE_SIN_REGISTROS


def test_responder_narracion_vacia_devuelve_mensaje_amable(herramienta):
    herramienta([FILA])

    assert svc.responder("¿qué pasó en el patio?", ClienteFalso(_texto("   ")), AHORA) == svc.MENSAJE_NO_PUDE_RESPONDER


def test_responder_argumentos_rechazados_por_la_herramienta_devuelven_mensaje_amable(monkeypatch):
    def _rechaza(nombre, args, ahora):
        raise ValueError("argumento invalido")

    monkeypatch.setattr(svc, "ejecutar_herramienta", _rechaza)

    assert svc.responder("¿qué pasó en el patio?", ClienteFalso(), AHORA) == svc.MENSAJE_NO_PUDE_RESPONDER


def test_responder_propaga_AsistenteNoDisponible(herramienta):
    class Caido:
        def chat(self, mensajes):
            raise svc.AsistenteNoDisponible("sin Ollama")

    herramienta([FILA])

    with pytest.raises(svc.AsistenteNoDisponible):
        svc.responder("¿qué pasó en el patio?", Caido(), AHORA)


def test_el_prompt_del_sistema_prohibe_inventar_y_pide_frases_cortas(herramienta):
    herramienta([FILA])
    cliente = ClienteFalso(_texto("ok"))

    svc.responder("¿qué pasó en el patio?", cliente, AHORA)

    sistema = cliente.llamadas[0][0]["content"].lower()
    assert cliente.llamadas[0][0]["role"] == "system"
    assert "no inventes" in sistema and "frases" in sistema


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
    cliente = ClienteFalso(_texto("En tu turno hubo 1 sabotaje en Patio."))

    resumen = svc.generar_resumen_turno(AHORA, None, cliente)

    assert resumen == "En tu turno hubo 1 sabotaje en Patio."
    assert recibido["desde"] == AHORA and recibido["hasta"] is None
    texto = " ".join(m["content"] for m in cliente.llamadas[0])
    assert "Sabotaje" in texto and "Patio" in texto


def test_el_resumen_limita_las_filas_enviadas_y_declara_el_total_del_conteo(monkeypatch):
    """Latencia medida: ~45 ms por token de prompt en CPU; 50 filas crudas
    superarian el timeout de 60 s."""
    filas = [dict(FILA, Descripcion=f"d{i}") for i in range(50)]
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: filas)
    monkeypatch.setattr(svc.incidencia_model, "conteo_por_tipo", lambda **kw: [{"Tipo": "Sabotaje", "Total": 50}])
    cliente = ClienteFalso(_texto("ok"))

    svc.generar_resumen_turno(AHORA, None, cliente)

    texto = cliente.llamadas[0][-1]["content"]
    assert texto.count("Sabotaje") == svc.LIMITE_FILAS_NARRACION + 1  # N filas + el conteo
    assert '"Total": 50' in texto
    assert "IdIncidencia" not in texto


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
