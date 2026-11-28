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

    assert respuesta.startswith("Hubo un sabotaje en Patio a las 11:20.")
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


def test_la_narracion_limita_las_filas_enviadas_pero_declara_el_total():
    filas = [dict(FILA, Descripcion=f"d{i}") for i in range(20)]

    texto = svc.mensajes_de_narracion("¿qué pasó en el patio?", filas, "listar_incidencias")[-1]["content"]

    assert "al menos 20" in texto  # 20 es el tope de lectura, no el total real
    assert "Encontré 20" not in texto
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

    respuesta = svc.responder("¿qué pasó en el patio?", cliente, AHORA)

    assert respuesta.startswith("No encontré registros para esa consulta")
    assert "zona Patio" in respuesta  # dice QUE se consulto, para que un filtro mal entendido se note
    assert cliente.llamadas == []


def test_responder_sin_filas_no_necesita_ollama(herramienta, monkeypatch):
    """Sin datos no hay nada que narrar: ni siquiera se construye el cliente."""
    herramienta([])
    monkeypatch.setattr(svc, "OllamaCliente", lambda: pytest.fail("no debe crear el cliente"))

    assert svc.responder("¿qué pasó en el patio?", ahora=AHORA).startswith(svc.MENSAJE_SIN_REGISTROS)


def test_responder_narracion_vacia_cae_a_la_plantilla(herramienta):
    herramienta([FILA])

    respuesta = svc.responder("¿qué pasó en el patio?", ClienteFalso(_texto("   ")), AHORA)

    assert respuesta.startswith("Hay 1 incidencia. Detalle: Sabotaje en Patio el 27/11 11:20.")


def test_responder_argumentos_rechazados_por_la_herramienta_devuelven_mensaje_amable(monkeypatch):
    def _rechaza(nombre, args, ahora):
        raise ValueError("argumento invalido")

    monkeypatch.setattr(svc, "ejecutar_herramienta", _rechaza)

    assert svc.responder("¿qué pasó en el patio?", ClienteFalso(), AHORA) == svc.MENSAJE_NO_PUDE_RESPONDER


def test_si_ollama_no_esta_disponible_se_responde_con_la_plantilla_en_vez_de_fallar(herramienta):
    class Caido:
        def chat(self, mensajes):
            raise svc.AsistenteNoDisponible("sin Ollama")

    herramienta([FILA])

    respuesta = svc.responder("¿qué pasó en el patio?", Caido(), AHORA)

    assert respuesta.startswith("Hay 1 incidencia. Detalle: Sabotaje en Patio el 27/11 11:20.")
    assert "(Consulta: " in respuesta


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
    hilo.respuesta_lista.connect(lambda texto, sensible: respuestas.append((texto, sensible)))
    hilo.no_disponible.connect(caidas.append)
    hilo.run()
    return respuestas, caidas


def test_asistente_thread_trata_un_str_como_sensible_porque_no_se_sabe_Review_1B():
    """Una tarea que devuelve un str (p. ej. el viejo `responder`) no declara su sensibilidad: falla CERRADO."""
    assert _correr(lambda: "listo") == ([("listo", True)], [])


def test_asistente_thread_pasa_la_bandera_de_una_RespuestaAsistente():
    assert _correr(lambda: svc.RespuestaAsistente("x", True)) == ([("x", True)], [])
    assert _correr(lambda: svc.RespuestaAsistente("y", False)) == ([("y", False)], [])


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


# ---------------- revision final: totales honestos, alcance visible, zonas vacias ----------------

def _encabezado(herramienta, total):
    filas = [dict(FILA, Descripcion=f"d{i}") for i in range(total)]
    return svc.mensajes_de_narracion("pregunta", filas, herramienta)[1]["content"]


def test_encabezado_exacto_cuando_hay_menos_filas_que_el_tope_de_lectura():
    assert "Encontré 3 registros." in _encabezado("listar_incidencias", 3)
    assert "Encontré 1 registro." in _encabezado("listar_incidencias", 1)


def test_encabezado_entre_el_tope_de_narracion_y_el_de_lectura_declara_el_total_y_lo_recortado():
    texto = _encabezado("listar_incidencias", 12)

    assert "Encontré 12 registros" in texto and f"los {svc.LIMITE_FILAS_NARRACION} más recientes" in texto


def test_encabezado_en_el_tope_de_lectura_dice_al_menos_porque_el_total_real_se_desconoce():
    assert "al menos 20" in _encabezado("listar_evidencias", svc.LIMITE_FILAS_HERRAMIENTA)


@pytest.mark.parametrize("herramienta", ["contar_incidencias_por_tipo", "contar_incidencias_por_zona"])
def test_en_los_conteos_las_filas_son_categorias_y_no_se_llaman_registros(herramienta):
    texto = _encabezado(herramienta, 3)

    assert "registros" not in texto and "3 categorías" in texto
    assert "recientes" not in _encabezado(herramienta, 12)  # van ordenadas por total, no por fecha


@pytest.mark.parametrize("herramienta, argumentos, esperado", [
    ("listar_incidencias", {"zona": "Patio", "tipo": "Panico", "minutos_atras": 60},
     "incidencias de tipo Panico, zona Patio, última hora"),
    ("listar_incidencias", {}, "incidencias, todas las zonas, sin límite de tiempo"),
    ("listar_evidencias", {"zona": "Ingreso", "minutos_atras": 30}, "evidencias, zona Ingreso, últimos 30 min"),
    ("contar_incidencias_por_tipo", {"minutos_atras": 120}, "conteo por tipo, todas las zonas, últimas 2 h"),
    ("contar_incidencias_por_zona", {"tipo": "Sabotaje"}, "conteo por zona de tipo Sabotaje, sin límite de tiempo"),
    ("listar_historial_turnos", {"minutos_atras": 90}, "turnos cerrados, últimos 90 min"),
])
def test_la_descripcion_de_la_consulta_dice_exactamente_que_se_pidio_a_la_bd(herramienta, argumentos, esperado):
    assert svc.descripcion_de_consulta(herramienta, argumentos) == esperado


def test_la_respuesta_narrada_termina_con_el_alcance_de_la_consulta(herramienta):
    herramienta([FILA])

    respuesta = svc.responder("¿hubo pánico hoy?", ClienteFalso(_texto("Hubo un sabotaje en Patio.")), AHORA)

    assert respuesta == "Hubo un sabotaje en Patio. (Consulta: incidencias de tipo Panico, todas las zonas, últimas 12 h.)"


def test_una_zona_que_el_sistema_no_reconoce_se_nota_en_el_alcance(herramienta):
    """'en la cocina' no es una zona: la consulta sale sin filtro de zona y el
    alcance lo muestra, en vez de pasar por una respuesta sobre 'la cocina'."""
    herramienta([FILA])

    respuesta = svc.responder("¿qué pasó en la cocina?", ClienteFalso(_texto("Hubo uno.")), AHORA)

    assert "todas las zonas" in respuesta


def test_sin_zonas_en_la_bd_no_se_responde_nada_en_vez_de_responder_sin_filtro(monkeypatch):
    monkeypatch.setattr(svc.zona_model, "listar", lambda: [])
    monkeypatch.setattr(svc, "ejecutar_herramienta", lambda *a: pytest.fail("no debe consultar la BD"))
    cliente = ClienteFalso()

    assert svc.responder("¿qué pasó en el patio?", cliente, AHORA) == svc.MENSAJE_SIN_ZONAS
    assert cliente.llamadas == []


def test_si_la_consulta_de_zonas_falla_tampoco_se_responde_sin_filtro(monkeypatch):
    def _falla():
        raise RuntimeError("BD caida")

    monkeypatch.setattr(svc.zona_model, "listar", _falla)

    assert svc.responder("¿qué pasó en el patio?", ClienteFalso(), AHORA) == svc.MENSAJE_SIN_ZONAS


# ---------------- guardarrail: el LLM redacta, el codigo verifica ----------------

def test_una_narracion_que_cubre_los_hechos_se_devuelve_tal_cual_y_se_marca_como_llm(herramienta):
    cliente = ClienteFalso(_texto("Hubo un sabotaje en Patio a las 11:20."))

    narracion = svc.narrar_verificado("¿qué pasó?", [FILA], cliente, "listar_incidencias")

    assert narracion.texto == "Hubo un sabotaje en Patio a las 11:20."
    assert narracion.origen == "llm" and narracion.problemas == []


@pytest.mark.parametrize("texto_llm, razon", [
    ("Hubo un incidente.", "falta mencionar"),                       # omite tipo y zona
    ("Hubo 9 sabotajes en Patio.", "cifras ajenas"),                  # cifra inventada
    ("", "respuesta vacia"),
])
def test_una_narracion_que_no_pasa_el_verificador_se_reemplaza_por_la_plantilla(texto_llm, razon):
    cliente = ClienteFalso(_texto(texto_llm))

    narracion = svc.narrar_verificado("¿qué pasó?", [FILA], cliente, "listar_incidencias")

    assert narracion.origen == "plantilla"
    assert narracion.texto == "Hay 1 incidencia. Detalle: Sabotaje en Patio el 27/11 11:20."
    assert any(razon in p for p in narracion.problemas)


def test_el_caso_medido_de_los_turnos_ahora_responde_con_los_dos_turnos():
    """Medicion real: el LLM contesto 'Los ultimos turnos d duraron 455 minutos',
    omitiendo el turno de 480."""
    filas = [{"Usuario": "Operador Dos", "DuracionMinutos": 455, "FechaCierre": datetime(2026, 11, 27, 10, 30)},
             {"Usuario": "Operador Uno", "DuracionMinutos": 480, "FechaCierre": datetime(2026, 11, 27, 8, 0)}]
    cliente = ClienteFalso(_texto("Los últimos turnos d duraron 455 minutos."))

    narracion = svc.narrar_verificado("¿cuánto duraron los últimos turnos?", filas, cliente, "listar_historial_turnos")

    assert narracion.origen == "plantilla"
    assert "455" in narracion.texto and "480" in narracion.texto


def test_cualquier_excepcion_del_cliente_cae_a_la_plantilla_y_no_se_traga_en_silencio(capsys):
    class Roto:
        def chat(self, mensajes):
            raise AttributeError("'NoneType' object has no attribute 'get'")

    narracion = svc.narrar_verificado("¿qué pasó?", [FILA], Roto(), "listar_incidencias")

    assert narracion.origen == "plantilla"
    assert "NoneType" in capsys.readouterr().err  # queda rastro del fallo inesperado


def test_el_prompt_pide_decir_el_total_y_nombrar_tipos_y_zonas():
    sistema = svc.mensajes_de_narracion("p", [FILA], "listar_incidencias")[0]["content"].lower()

    assert "total" in sistema and "tipo" in sistema and "zona" in sistema


def test_resumen_con_llm_que_omite_los_totales_cae_a_la_plantilla(monkeypatch):
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: [FILA])
    monkeypatch.setattr(svc.incidencia_model, "conteo_por_tipo",
                        lambda **kw: [{"Tipo": "Sabotaje", "Total": 4}, {"Tipo": "Panico", "Total": 2}])
    cliente = ClienteFalso(_texto("Fue un turno movido."))

    resumen = svc.generar_resumen_turno(AHORA, None, cliente)

    assert resumen == "Resumen del turno: 6 incidencias. Sabotaje 4, Panico 2."
    assert "Total de incidencias del turno: 6" in cliente.llamadas[0][-1]["content"]


def test_resumen_con_llm_que_cubre_los_totales_se_devuelve_tal_cual(monkeypatch):
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: [FILA])
    monkeypatch.setattr(svc.incidencia_model, "conteo_por_tipo", lambda **kw: [{"Tipo": "Sabotaje", "Total": 4}])
    cliente = ClienteFalso(_texto("Hubo 4 sabotajes en el turno."))

    assert svc.generar_resumen_turno(AHORA, None, cliente) == "Hubo 4 sabotajes en el turno."


def test_resumen_con_ollama_caido_responde_con_la_plantilla(monkeypatch):
    class Caido:
        def chat(self, mensajes):
            raise svc.AsistenteNoDisponible("sin Ollama")

    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: [FILA])
    monkeypatch.setattr(svc.incidencia_model, "conteo_por_tipo", lambda **kw: [{"Tipo": "Sabotaje", "Total": 1}])

    assert svc.generar_resumen_turno(AHORA, None, Caido()) == "Resumen del turno: 1 incidencias. Sabotaje 1."


# ---------------- listas largas: sin LLM ----------------

def test_un_listado_de_mas_de_tres_filas_se_responde_con_la_plantilla_sin_llamar_al_llm():
    """Medido: con 15 filas el prompt es largo (62 s, paso el timeout) y el LLM
    nunca puede detallar mas de lo que ya detalla la plantilla."""
    filas = [dict(FILA, Descripcion=f"d{i}") for i in range(svc.LIMITE_HECHOS + 1)]
    cliente = ClienteFalso()

    narracion = svc.narrar_verificado("¿qué pasó?", filas, cliente, "listar_incidencias")

    assert cliente.llamadas == []
    assert narracion.origen == "plantilla"
    assert narracion.texto.startswith(f"Hay {svc.LIMITE_HECHOS + 1} incidencias.")
    assert any("sin LLM" in p for p in narracion.problemas)


def test_un_listado_de_hasta_tres_filas_si_pasa_por_el_llm():
    filas = [dict(FILA, Descripcion=f"d{i}") for i in range(svc.LIMITE_HECHOS)]
    cliente = ClienteFalso(_texto("Hubo 3 sabotajes en Patio."))

    narracion = svc.narrar_verificado("¿qué pasó?", filas, cliente, "listar_incidencias")

    assert len(cliente.llamadas) == 1


@pytest.mark.parametrize("herramienta", ["contar_incidencias_por_tipo", "contar_incidencias_por_zona"])
def test_los_conteos_siempre_pasan_por_el_llm_aunque_tengan_varias_categorias(herramienta):
    filas = [{"Tipo": f"T{i}", "Zona": f"Z{i}", "Total": i + 1} for i in range(6)]
    cliente = ClienteFalso(_texto("respuesta"))

    svc.narrar_verificado("¿cuántas?", filas, cliente, herramienta)

    assert len(cliente.llamadas) == 1


# ---------------- revision enfocada: la fuente de cifras son los datos, no la pregunta ----------------

@pytest.mark.parametrize("pregunta", [
    "¿es cierto que hubo 7 sabotajes en el patio?", "¿hubo 9 sabotajes en el patio?",
    "¿confirmas que hubo 6 sabotajes en el patio?",
])
def test_una_cifra_escrita_por_el_usuario_no_cuenta_como_dato(pregunta):
    """Medido con el LLM real: con 1 sabotaje en los datos, '¿es cierto que hubo 7
    sabotajes?' recibio 'Si, hay 7 sabotajes en el patio.' y el verificador la
    acepto porque la cifra venia en la pregunta."""
    cifra = next(c for c in "9 7 6".split() if c in pregunta)
    cliente = ClienteFalso(_texto(f"Sí, hay {cifra} sabotajes en el patio."))

    narracion = svc.narrar_verificado(pregunta, [FILA], cliente, "listar_incidencias")

    assert narracion.origen == "plantilla"
    assert any(cifra in p for p in narracion.problemas)
    assert cifra not in narracion.texto.replace("27/11", "")  # la plantilla dice lo que hay: 1 incidencia


def test_los_limites_internos_del_encabezado_no_son_cifras_validas():
    """'como maximo 20' y 'los 10 mas recientes' son del sistema, no de los datos."""
    cliente = ClienteFalso(_texto("Hay 20 sabotajes en Patio."))

    narracion = svc.narrar_verificado("¿qué pasó?", [FILA], cliente, "listar_incidencias")

    assert narracion.origen == "plantilla"


def test_en_los_conteos_la_suma_es_una_cifra_valida_y_esta_en_el_prompt():
    """El prompt pide 'di el total' pero la suma no estaba en la fuente: el LLM
    correcto (11) era rechazado."""
    filas = [{"Zona": "Patio", "Total": 6}, {"Zona": "Ingreso", "Total": 3}, {"Zona": "Pasillo", "Total": 2}]
    cliente = ClienteFalso(_texto("Total: 11 incidencias. Patio 6, Ingreso 3 y Pasillo 2."))

    narracion = svc.narrar_verificado("¿qué zona tuvo más?", filas, cliente, "contar_incidencias_por_zona")

    assert narracion.origen == "llm", narracion.problemas
    assert "Total general: 11" in cliente.llamadas[0][-1]["content"]


def test_en_el_resumen_los_numeros_de_las_descripciones_no_cuentan_como_datos(monkeypatch):
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: [dict(FILA, Descripcion="buffer de 8s")])
    monkeypatch.setattr(svc.incidencia_model, "conteo_por_tipo", lambda **kw: [{"Tipo": "Sabotaje", "Total": 4}])
    cliente = ClienteFalso(_texto("Hubo 4 sabotajes y 8 alertas."))

    resumen = svc.generar_resumen_turno(AHORA, None, cliente)

    assert resumen == "Resumen del turno: 4 incidencias. Sabotaje 4."


def test_la_narracion_de_un_listado_corto_devuelve_texto_en_llm_y_se_puede_inspeccionar():
    filas = [dict(FILA, Descripcion=f"d{i}") for i in range(svc.LIMITE_HECHOS)]
    cliente = ClienteFalso(_texto("Hubo 3 sabotajes en Patio."))

    narracion = svc.narrar_verificado("¿qué pasó?", filas, cliente, "listar_incidencias")

    assert narracion.origen == "llm" and narracion.texto == "Hubo 3 sabotajes en Patio."


# ---------------- respuestas sensibles (Panico / Amenaza no se dicen en voz) ----------------

def test_responder_detallado_marca_como_sensible_una_respuesta_con_un_panico(herramienta):
    herramienta([dict(FILA, Tipo="Panico")])
    detallada = svc.responder_detallado("¿qué pasó en el patio?", ClienteFalso(_texto("Hubo un panico en Patio.")), AHORA)

    assert detallada.sensible is True
    assert detallada.texto == svc.responder("¿qué pasó en el patio?", ClienteFalso(_texto("Hubo un panico en Patio.")), AHORA)


def test_responder_detallado_no_marca_una_respuesta_sin_panico_ni_amenaza(herramienta):
    herramienta([FILA])

    detallada = svc.responder_detallado("¿qué pasó en el patio?", ClienteFalso(_texto("Hubo un sabotaje en Patio.")), AHORA)

    assert detallada.sensible is False


def test_un_listado_largo_con_un_panico_tambien_es_sensible_aunque_no_pase_por_el_llm(herramienta):
    herramienta([dict(FILA, Tipo="Sabotaje")] * 5 + [dict(FILA, Tipo="Amenaza")])

    detallada = svc.responder_detallado("¿qué pasó en el patio?", ClienteFalso(), AHORA)

    assert detallada.sensible is True


@pytest.mark.parametrize("pregunta", ["¿cuál es la capital de Francia?"])
def test_los_mensajes_fijos_no_son_sensibles(pregunta):
    assert svc.responder_detallado(pregunta, ClienteFalso(), AHORA).sensible is False


def test_sin_registros_no_es_sensible(herramienta):
    herramienta([])

    assert svc.responder_detallado("¿qué pasó en el patio?", ClienteFalso(), AHORA).sensible is False


def test_sin_zonas_no_es_sensible(monkeypatch):
    monkeypatch.setattr(svc.zona_model, "listar", lambda: [])

    detallada = svc.responder_detallado("¿qué pasó en el patio?", ClienteFalso(), AHORA)

    assert detallada.texto == svc.MENSAJE_SIN_ZONAS and detallada.sensible is False


def test_responder_sigue_devolviendo_solo_el_texto(herramienta):
    herramienta([FILA])

    respuesta = svc.responder("¿qué pasó en el patio?", ClienteFalso(_texto("Hubo un sabotaje en Patio.")), AHORA)

    assert isinstance(respuesta, str) and respuesta.startswith("Hubo un sabotaje en Patio.")


def _resumen(monkeypatch, conteo):
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: [FILA])
    monkeypatch.setattr(svc.incidencia_model, "conteo_por_tipo", lambda **kw: conteo)


def test_el_resumen_de_turno_con_una_amenaza_es_sensible(monkeypatch):
    _resumen(monkeypatch, [{"Tipo": "Sabotaje", "Total": 3}, {"Tipo": "Amenaza", "Total": 1}])

    detallado = svc.generar_resumen_turno_detallado(AHORA, None, ClienteFalso(_texto("Hubo 3 sabotajes y 1 amenaza.")))

    assert detallado.sensible is True and isinstance(detallado.texto, str)


def test_el_resumen_de_turno_sin_panico_ni_amenaza_no_es_sensible(monkeypatch):
    _resumen(monkeypatch, [{"Tipo": "Sabotaje", "Total": 3}])

    detallado = svc.generar_resumen_turno_detallado(AHORA, None, ClienteFalso(_texto("Hubo 3 sabotajes.")))

    assert detallado.sensible is False


def test_el_resumen_sin_incidencias_no_es_sensible(monkeypatch):
    monkeypatch.setattr(svc.incidencia_model, "listar", lambda **kw: [])

    r = svc.generar_resumen_turno_detallado(AHORA, None, ClienteFalso())

    assert (r.texto, r.sensible) == (svc.MENSAJE_SIN_INCIDENCIAS_TURNO, False)


def test_generar_resumen_turno_sigue_devolviendo_solo_el_texto(monkeypatch):
    _resumen(monkeypatch, [{"Tipo": "Sabotaje", "Total": 3}])

    resumen = svc.generar_resumen_turno(AHORA, None, ClienteFalso(_texto("Hubo 3 sabotajes.")))

    assert resumen == "Hubo 3 sabotajes."


# ---------------- revision final (C1, I1): sensibilidad por la consulta ----------------

@pytest.mark.parametrize("pregunta", ["cuantos panicos hubo por zona", "que zona tuvo mas panicos",
                                      "cuantas amenazas hubo en cada zona"])
def test_un_conteo_por_zona_filtrado_por_panico_o_amenaza_es_sensible(herramienta, pregunta):
    herramienta([{"Zona": "Ingreso", "Total": 2}])

    detallada = svc.responder_detallado(pregunta, ClienteFalso(), AHORA)

    assert detallada.sensible is True


def test_hubo_panico_sin_registros_tambien_es_sensible_no_hay_canal_lateral(herramienta):
    herramienta([])

    detallada = svc.responder_detallado("hubo panico hoy", ClienteFalso(), AHORA)

    assert detallada.texto.startswith(svc.MENSAJE_SIN_REGISTROS) and detallada.sensible is True


def test_sin_registros_de_otro_tipo_no_es_sensible(herramienta):
    herramienta([])

    assert svc.responder_detallado("hubo sabotajes hoy", ClienteFalso(), AHORA).sensible is False


# ---------------- keep_alive y calentamiento del LLM (arranque en frio medido: 28.9 s) ----------------

def test_el_cuerpo_de_chat_lleva_keep_alive_y_conserva_el_resto(monkeypatch):
    enviados = {}

    def _post(url, json=None, timeout=None):
        enviados.update(json=json)
        return RespuestaFalsa(cuerpo={"message": {"role": "assistant", "content": "x"}})

    monkeypatch.setattr(svc.requests, "post", _post)

    svc.OllamaCliente().chat([{"role": "user", "content": "hola"}])

    assert svc.OLLAMA_KEEP_ALIVE == "30m"
    assert enviados["json"]["keep_alive"] == "30m"
    assert enviados["json"]["stream"] is False and "tools" not in enviados["json"]
    assert enviados["json"]["options"]["temperature"] == 0


def test_calentar_hace_una_sola_llamada_corta_y_devuelve_True():
    cliente = ClienteFalso(_texto("ok"))

    assert svc.calentar(cliente) is True
    assert len(cliente.llamadas) == 1
    assert len(cliente.llamadas[0][-1]["content"]) < 40


@pytest.mark.parametrize("excepcion", [svc.AsistenteNoDisponible("sin Ollama"), RuntimeError("bug"), KeyError("x")])
def test_calentar_nunca_lanza_si_el_llm_falla(excepcion):
    class Roto:
        def chat(self, mensajes):
            raise excepcion

    assert svc.calentar(Roto()) is False


def test_iniciar_calentamiento_corre_en_otro_hilo_y_no_bloquea(monkeypatch):
    import threading

    hilos = []
    monkeypatch.setattr(svc, "calentar", lambda cliente=None: hilos.append(threading.get_ident()))

    hilo = svc.iniciar_calentamiento()
    hilo.join(3)

    assert hilos and hilos[0] != threading.get_ident()
    assert hilo.daemon is True and not hilo.is_alive()


# ---------------- Fase 3, Tarea 7: respuesta detallada, resultado del hilo y frase de sugerencia ----------------

def test_responder_detallado_devuelve_la_herramienta_los_argumentos_y_las_filas_reales(herramienta):
    herramienta([FILA])

    r = svc.responder_detallado("¿qué pasó en el patio?", ClienteFalso(_texto("Hubo un sabotaje en Patio.")), AHORA)

    assert r.herramienta == "listar_incidencias" and r.argumentos == {"zona": "Patio"} and list(r.filas) == [FILA]


def test_responder_detallado_sin_resultado_deja_los_campos_nuevos_vacios(monkeypatch):
    r = svc.responder_detallado("blablabla", ClienteFalso(), AHORA)

    assert (r.herramienta, r.argumentos, tuple(r.filas)) == (None, None, ())


def test_la_respuesta_asistente_de_dos_argumentos_sigue_valiendo():
    r = svc.RespuestaAsistente("x", True)

    assert (r.texto, r.sensible, r.herramienta, r.argumentos, r.filas) == ("x", True, None, None, ())


def test_asistente_thread_deja_el_resultado_antes_de_emitir():
    visto = []
    detalle = svc.RespuestaAsistente("x", False, "listar_incidencias", {"zona": "Patio"}, [FILA])
    hilo = svc.AsistenteThread(lambda: detalle)
    hilo.respuesta_lista.connect(lambda texto, sensible: visto.append(hilo.resultado))

    hilo.run()

    assert visto == [detalle] and hilo.resultado is detalle


def test_asistente_thread_con_una_tarea_que_devuelve_str_deja_resultado_en_none():
    hilo = svc.AsistenteThread(lambda: "listo")

    hilo.run()

    assert hilo.resultado is None


def test_asistente_thread_sin_correr_no_tiene_resultado():
    assert svc.AsistenteThread(lambda: "x").resultado is None


# ---------------- redactar_sugerencia ----------------

from app.jarvis.sugerencias import sugerir as _sugerir

_SABOTAJE = {"IdIncidencia": 9, "Tipo": "Sabotaje", "Zona": "Patio", "FechaHora": "2026-11-27 11:20:00"}


def _sugerencia(regla):
    if regla == 1:
        return _sugerir([dict(_SABOTAJE, Tipo="Panico")], {}, ["Patio"])
    if regla == 2:
        return _sugerir([_SABOTAJE], {}, ["Patio"])
    if regla == 3:
        return _sugerir([], {"Patio": "sin_senal"}, ["Patio"])
    return _sugerir([], {}, ["Patio"])


def test_redactar_sugerencia_devuelve_la_frase_del_llm_si_pasa_el_guardarrail():
    cliente = ClienteFalso(_texto("Hay un sabotaje pendiente en Patio; conviene revisarlo."))

    assert svc.redactar_sugerencia(_sugerencia(2), cliente) == "Hay un sabotaje pendiente en Patio; conviene revisarlo."


def test_redactar_sugerencia_de_camara_caida():
    cliente = ClienteFalso(_texto("La cámara de Patio perdió la señal; conviene reconectarla."))

    assert "Patio" in svc.redactar_sugerencia(_sugerencia(3), cliente)


@pytest.mark.parametrize("respuesta", [
    "Hay 7 sabotajes en Patio.",                       # cifra inventada
    "Conviene revisar la entrada.",                    # no menciona la zona
    "",                                                 # vacia
    "No hay nada urgente en Patio.",                   # negacion
    "El sabotaje en Patio ya fue atendido.",           # afirmacion no verificable
    "<b>Patio</b> en peligro",                         # marcado
])
def test_redactar_sugerencia_devuelve_none_si_el_guardarrail_rechaza(respuesta):
    assert svc.redactar_sugerencia(_sugerencia(2), ClienteFalso(_texto(respuesta))) is None


def test_redactar_sugerencia_devuelve_none_si_el_llm_no_esta():
    class Caido:
        def chat(self, mensajes):
            raise svc.AsistenteNoDisponible("sin Ollama")

    assert svc.redactar_sugerencia(_sugerencia(2), Caido()) is None


@pytest.mark.parametrize("regla", [1, 4])
def test_una_sugerencia_sensible_o_sin_nada_que_decir_no_consulta_al_llm(regla):
    class Prohibido:
        def chat(self, mensajes):
            pytest.fail("no debe consultar al LLM")

    assert svc.redactar_sugerencia(_sugerencia(regla), Prohibido()) is None
