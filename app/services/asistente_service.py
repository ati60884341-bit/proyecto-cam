import threading
import traceback
from collections import namedtuple
from datetime import datetime

import requests
from PyQt6.QtCore import QThread, pyqtSignal

from app.config import OLLAMA_KEEP_ALIVE, OLLAMA_MODELO, OLLAMA_TIMEOUT_SEG, OLLAMA_URL
from app.models import incidencia_model, zona_model
from app.services.asistente_herramientas import LIMITE_FILAS_HERRAMIENTA, ejecutar_herramienta, filas_a_json, sin_tildes
from app.services.asistente_reglas import interpretar_pregunta
from app.services.asistente_sensibilidad import es_sensible
from app.services.asistente_verificacion import LIMITE_HECHOS, plantilla, problemas

MENSAJE_NO_PUDE_RESPONDER = "No pude responder esa pregunta."
MENSAJE_SIN_REGISTROS = "No encontré registros para esa consulta."
MENSAJE_SIN_INCIDENCIAS_TURNO = "Sin incidencias en el turno."
MENSAJE_SIN_ZONAS = "No pude consultar las zonas del sistema."
MENSAJE_NO_ENTENDI = (
    "No entendí la pregunta. Intenta, por ejemplo: «¿qué pasó en el patio en la última hora?» "
    "o «¿cuántas incidencias hubo por zona?»."
)

# Medido: en CPU cada token de prompt cuesta ~45 ms, asi que el LLM recibe un
# resumen acotado de los datos, no todas las filas ni los campos pesados.
LIMITE_FILAS_NARRACION = 10
_CAMPOS_PESADOS = {"RutaArchivo", "HashSHA256"}
_LARGO_MAXIMO_TEXTO = 100

_SISTEMA_NARRADOR = (
    "Eres el asistente de un sistema de videovigilancia (CAM). Responde en espanol, en 1 a 3 frases "
    "cortas que se puedan leer en voz alta, usando SOLO los datos entregados. Di el total y, de cada "
    "registro, su tipo y su zona. Si hay conteos, di los numeros exactos. No inventes ni agregues "
    "datos que no estan en la informacion, ni afirmes si algo fue atendido o su gravedad, y no uses "
    "negaciones: siempre hay al menos un registro."
)


class AsistenteNoDisponible(Exception):
    pass


class OllamaCliente:
    def __init__(self, url=OLLAMA_URL, modelo=OLLAMA_MODELO, timeout=OLLAMA_TIMEOUT_SEG):
        self.url = url
        self.modelo = modelo
        self.timeout = timeout

    def chat(self, mensajes):
        cuerpo = {"model": self.modelo, "messages": mensajes, "stream": False, "options": {"temperature": 0},
                  "keep_alive": OLLAMA_KEEP_ALIVE}
        try:
            respuesta = requests.post(f"{self.url}/api/chat", json=cuerpo, timeout=self.timeout)
            respuesta.raise_for_status()
            return respuesta.json()["message"]
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            raise AsistenteNoDisponible(f"Asistente no disponible: {exc}") from exc


def calentar(cliente=None):
    """Una llamada minima para que Ollama deje el modelo cargado en memoria: la primera pregunta real no
    paga el arranque en frio (medido: 28.9 s). Nunca lanza: un calentamiento fallido no es un error."""
    try:
        (cliente or OllamaCliente()).chat([{"role": "user", "content": "Responde solo: ok"}])
        return True
    except Exception:
        return False


def iniciar_calentamiento(cliente=None):
    """Calienta el LLM en un hilo aparte (la UI no espera) y devuelve el hilo ya iniciado."""
    hilo = threading.Thread(target=lambda: calentar(cliente), daemon=True)
    hilo.start()
    return hilo


def _nombres_de_zonas():
    try:
        return [z["Nombre"] for z in zona_model.listar()]
    except Exception:
        return []


def _valor_compacto(valor):
    if isinstance(valor, datetime):
        return f"{valor:%d/%m %H:%M}"
    if isinstance(valor, str) and len(valor) > _LARGO_MAXIMO_TEXTO:
        return valor[:_LARGO_MAXIMO_TEXTO] + "..."
    return valor


def _compactar(filas):
    """Quita ids y campos pesados (ruta, hash), acorta fechas y textos y
    limita la cantidad de filas: lo justo para que el LLM redacte."""
    return [
        {k: _valor_compacto(v) for k, v in fila.items()
         if k not in _CAMPOS_PESADOS and not (k.startswith("Id") and k[2:3].isupper())}
        for fila in filas[:LIMITE_FILAS_NARRACION]
    ]


_CONTEOS = frozenset({"contar_incidencias_por_tipo", "contar_incidencias_por_zona"})
_LISTADOS = frozenset({"listar_incidencias", "listar_evidencias", "listar_historial_turnos"})


def _total_general(filas):
    return sum(f.get("Total") or 0 for f in filas)


def fuente_de_datos(filas, herramienta):
    """Texto cuyas cifras son las UNICAS que una narracion puede usar: el
    numero de filas, la suma en los conteos y los datos compactados. Deliberadamente
    NO incluye la pregunta del usuario (medido: '¿es cierto que hubo 7 sabotajes?'
    con 1 sabotaje en los datos recibio 'Si, hay 7' y se acepto porque la cifra venia
    en la pregunta) ni los limites internos del encabezado ('como maximo 20')."""
    numeros = [str(len(filas))]
    if herramienta in _CONTEOS or herramienta == "resumen_turno":
        numeros.append(str(_total_general(filas)))
    return " ".join(numeros) + " " + filas_a_json(_compactar(filas))


def _encabezado_de_total(total, herramienta=None, filas=()):
    """Dice solo lo que se sabe. En los conteos las filas son categorias (no
    incidencias). En los listados, llegar al tope de lectura significa que el
    total real se desconoce: declarar ese tope como total seria falso."""
    if herramienta in _CONTEOS:
        return f"Conteo por categoría: {total} categorías. Total general: {_total_general(filas)}."
    if total >= LIMITE_FILAS_HERRAMIENTA:
        return (f"Hay al menos {total} registros (el sistema lee como máximo {LIMITE_FILAS_HERRAMIENTA}). "
                f"Se muestran los {LIMITE_FILAS_NARRACION} más recientes.")
    texto = f"Encontré {total} {'registro' if total == 1 else 'registros'}."
    if total > LIMITE_FILAS_NARRACION:
        texto += f" Se muestran los {LIMITE_FILAS_NARRACION} más recientes."
    return texto


def _ventana(minutos):
    if minutos is None:
        return "sin límite de tiempo"
    if minutos % 60 == 0:
        horas = minutos // 60
        return "última hora" if horas == 1 else f"últimas {horas} h"
    return f"últimos {minutos} min"


def descripcion_de_consulta(herramienta, argumentos):
    """Que se le pidio a la BD, en palabras. Se agrega a cada respuesta para
    que un filtro mal entendido (o una zona no reconocida, que sale sin filtro)
    se note en vez de pasar por una respuesta sobre otra cosa."""
    tipo = argumentos.get("tipo")
    zona = argumentos.get("zona")
    partes = {
        "listar_incidencias": "incidencias" + (f" de tipo {tipo}" if tipo else ""),
        "listar_evidencias": "evidencias",
        "contar_incidencias_por_tipo": "conteo por tipo" + (f" ({tipo})" if tipo else ""),
        "contar_incidencias_por_zona": "conteo por zona" + (f" de tipo {tipo}" if tipo else ""),
        "listar_historial_turnos": "turnos cerrados",
    }[herramienta]
    if herramienta not in ("contar_incidencias_por_zona", "listar_historial_turnos"):
        partes += f", zona {zona}" if zona else ", todas las zonas"
    return f"{partes}, {_ventana(argumentos.get('minutos_atras'))}"


def mensajes_de_narracion(texto, filas, herramienta=None):
    return [
        {"role": "system", "content": _SISTEMA_NARRADOR},
        {"role": "user", "content": (
            f"Pregunta: {texto}\n{_encabezado_de_total(len(filas), herramienta, filas)}\n"
            f"Datos: {filas_a_json(_compactar(filas))}")},
    ]


Narracion = namedtuple("Narracion", "texto origen problemas")


def _narrar_con_guardarrail(mensajes, filas, herramienta, cliente):
    """El LLM redacta; el codigo verifica (cifras ajenas, hechos clave). Si la
    respuesta no pasa, o el LLM falla o no esta, se responde con la plantilla
    determinista. El verificador es un filtro heuristico (ver asistente_verificacion): reduce las
    narraciones malas que llegan al usuario, no garantiza que lo que queda sea cierto."""
    fuente = fuente_de_datos(filas, herramienta)
    try:
        respuesta = (cliente.chat(mensajes).get("content") or "").strip()
    except Exception as exc:  # AsistenteNoDisponible o un fallo inesperado del cliente
        if not isinstance(exc, AsistenteNoDisponible):
            traceback.print_exc()  # un bug no se traga en silencio: queda rastro
        return Narracion(plantilla(herramienta, filas), "plantilla", [f"LLM no disponible: {exc}"])
    razones = problemas(respuesta, filas, herramienta, fuente)
    if razones:
        return Narracion(plantilla(herramienta, filas), "plantilla", razones)
    return Narracion(respuesta, "llm", [])


def narrar_verificado(texto, filas, cliente, herramienta):
    """Narra con el LLM y verifica; ver `_narrar_con_guardarrail`. Un listado de
    mas de LIMITE_HECHOS filas se responde directo con la plantilla: medido, con
    15 filas el prompt tardo 62 s (paso el timeout) y el LLM no puede detallar
    mas de lo que la plantilla ya detalla (total + las primeras filas)."""
    if herramienta in _LISTADOS and len(filas) > LIMITE_HECHOS:
        return Narracion(plantilla(herramienta, filas), "plantilla", ["lista larga: se responde sin LLM"])
    return _narrar_con_guardarrail(mensajes_de_narracion(texto, filas, herramienta), filas, herramienta, cliente)


# herramienta/argumentos/filas: lo que se consulto de verdad (el controlador las usa para recordar las incidencias mostradas)
RespuestaAsistente = namedtuple("RespuestaAsistente", "texto sensible herramienta argumentos filas",
                                defaults=(None, None, ()))


def responder_detallado(texto, cliente=None, ahora=None):
    """Las reglas deciden QUE consultar; el LLM redacta y el codigo lo verifica. Devuelve ademas
    si la respuesta es SENSIBLE (Panico/Amenaza): se muestra en pantalla pero no se dice en voz."""
    ahora = ahora or datetime.now()
    zonas = _nombres_de_zonas()
    if not zonas:
        # sin la lista de zonas no se puede distinguir "en el patio" de nada: responder
        # sin filtro mostraria datos de todas las zonas como si fueran del patio
        return RespuestaAsistente(MENSAJE_SIN_ZONAS, False)
    eleccion = interpretar_pregunta(texto, zonas, ahora)
    if eleccion is None:
        return RespuestaAsistente(MENSAJE_NO_ENTENDI, False)

    nombre, argumentos = eleccion
    try:
        filas = ejecutar_herramienta(nombre, argumentos, ahora)
    except ValueError:
        return RespuestaAsistente(MENSAJE_NO_PUDE_RESPONDER, False)
    consulta = descripcion_de_consulta(nombre, argumentos)
    if not filas:
        # sensible por la CONSULTA aun sin filas: si solo 'hay registros' se ocultara en la voz, el silencio delataria
        return RespuestaAsistente(f"{MENSAJE_SIN_REGISTROS} (Consulta: {consulta}.)",
                                  es_sensible(nombre, [], argumentos), nombre, argumentos, ())

    sensible = es_sensible(nombre, filas, argumentos)  # sobre las filas reales y la consulta, antes de narrar
    narracion = narrar_verificado(texto, filas, cliente or OllamaCliente(), nombre)
    return RespuestaAsistente(f"{narracion.texto} (Consulta: {consulta}.)", sensible, nombre, argumentos, tuple(filas))


def responder(texto, cliente=None, ahora=None):
    return responder_detallado(texto, cliente, ahora).texto


_SISTEMA_SUGERENCIA = (
    "Eres el asistente de un sistema de videovigilancia (CAM). En UNA frase corta en espanol, que se pueda leer en "
    "voz alta, explica por que conviene revisar lo indicado. Usa SOLO los datos entregados, nombra la zona y el tipo, "
    "no inventes cifras, no digas que algo ya fue atendido y evita las palabras no y sin.")


def redactar_sugerencia(sugerencia, cliente=None):
    """Frase corta de contexto para una sugerencia NO sensible (D4). Las REGLAS ya decidieron las acciones: esto solo
    redacta, y solo se muestra en la bitacora. Nunca lanza: devuelve None si el LLM no esta o el guardarrail la
    rechaza (cifras ajenas, negaciones, marcado, no nombra la zona). La regla 1 (sensible) y la 4 (nada que decir) no
    consultan al LLM."""
    zona = sugerencia.hechos.get("zona")
    if sugerencia.sensible or sugerencia.regla not in (2, 3) or not zona:
        return None
    if sugerencia.regla == 2:
        filas = [{"Tipo": "Sabotaje", "Zona": zona, "FechaHora": sugerencia.hechos.get("fecha", "")}]
        datos = f"Hay {sugerencia.hechos.get('total', 1)} incidencia(s) de sabotaje pendiente(s); la mas reciente es en {zona}."
        herramienta = "listar_incidencias"
    else:
        filas = []
        datos = f"La camara de {zona} esta caida: perdio la senal."
        herramienta = "estado_camara"
    mensajes = [{"role": "system", "content": _SISTEMA_SUGERENCIA}, {"role": "user", "content": datos}]
    try:
        respuesta = ((cliente or OllamaCliente()).chat(mensajes).get("content") or "").strip()
    except Exception:
        return None
    if problemas(respuesta, filas, herramienta, datos + " " + str(sugerencia.hechos.get("fecha", ""))):
        return None
    if sin_tildes(zona.lower()) not in sin_tildes(respuesta.lower()):
        return None
    return respuesta


def generar_resumen_turno(desde, hasta, cliente=None):
    return generar_resumen_turno_detallado(desde, hasta, cliente).texto


def generar_resumen_turno_detallado(desde, hasta, cliente=None):
    incidencias = incidencia_model.listar(limite=LIMITE_FILAS_NARRACION, desde=desde, hasta=hasta)
    if not incidencias:
        return RespuestaAsistente(MENSAJE_SIN_INCIDENCIAS_TURNO, False)
    conteo = incidencia_model.conteo_por_tipo(desde=desde, hasta=hasta)
    total = sum(c["Total"] for c in conteo)
    cliente = cliente or OllamaCliente()
    mensajes = [
        {"role": "system", "content": (
            "Eres el asistente de un sistema de videovigilancia. Redacta en espanol, en 2 o 3 frases "
            "habladas, un reporte de entrega de turno a partir de los datos: di el total y, de cada tipo, "
            "su cifra. No inventes nada.")},
        {"role": "user", "content": (
            f"Total de incidencias del turno: {total}.\n"
            f"Incidencias más recientes (hasta {LIMITE_FILAS_NARRACION}): {filas_a_json(_compactar(incidencias))}\n"
            f"Conteo por tipo: {filas_a_json(conteo)}")},
    ]
    narracion = _narrar_con_guardarrail(mensajes, conteo, "resumen_turno", cliente)
    return RespuestaAsistente(narracion.texto, es_sensible("resumen_turno", conteo))


class AsistenteThread(QThread):
    """Corre una llamada lenta al LLM fuera del hilo de la UI. Nunca deja
    escapar una excepcion: en un hilo, un fallo no atrapado cae al
    excepthook de PyQt y puede abortar el proceso entero sin traceback."""

    respuesta_lista = pyqtSignal(str, bool)   # texto, sensible (la voz no debe leer lo sensible)
    no_disponible = pyqtSignal(str)

    def __init__(self, tarea, parent=None):
        super().__init__(parent)
        self._tarea = tarea
        self.resultado = None      # la ultima RespuestaAsistente (con herramienta y filas); None si la tarea devolvio un str

    def run(self):
        try:
            resultado = self._tarea()
            if isinstance(resultado, RespuestaAsistente):
                self.resultado = resultado            # ANTES de emitir: el slot que recibe el texto ya puede leerlo
                self.respuesta_lista.emit(resultado.texto, resultado.sensible)
            else:
                self.respuesta_lista.emit(str(resultado), True)     # sin declarar su sensibilidad: falla cerrado
        except AsistenteNoDisponible as exc:
            self.no_disponible.emit(str(exc))
        except Exception as exc:
            self.no_disponible.emit(f"Error inesperado del asistente: {exc}")
