"""Registro de acciones de Jarvis, cada una con su NIVEL DE RIESGO (spec 5.2).

Todo lo que Jarvis puede hacer esta aqui y pasa por un unico despachador (nucleo.py). Las acciones
PROHIBIDAS por voz (panico, eliminar, quitar camaras, configuracion de Telegram, la deteccion de
gesto -que es el mecanismo del panico silencioso-, crear usuarios) NO existen en el registro:
`es_prohibida` las reconoce para responder 'eso se hace a mano', sin ejecutarlas ni nombrarlas."""
from dataclasses import dataclass
from enum import Enum
from collections import Counter
from typing import Callable, NamedTuple, Optional, Protocol, Union

from app.services.asistente_herramientas import sin_tildes


class Riesgo(Enum):
    LEER = "leer"
    MOSTRAR = "mostrar"
    CAMARA = "camara"
    ESCRIBIR_BAJO = "escribir_bajo"
    ESCRIBIR_ALTO = "escribir_alto"
    EXTERNO = "externo"


class Rechazo(Exception):
    """El entorno NO pudo cumplir una accion ya confirmada por una razon que el usuario debe leer (la evidencia cambio,
    ya no existe...): el nucleo la informa como error con ESTE texto en vez del mensaje generico."""


class Entorno(Protocol):
    """Lo que Jarvis necesita del programa; cada metodo devuelve el texto del resultado.
    Lo implementa el controlador de monitoreo (plan 1B) y un falso en las pruebas."""

    def zoom(self, zona: str, accion: str) -> str: ...   # accion: zoom_in | zoom_out | zoom_reset
    def mover(self, zona: str, direccion: str) -> str: ...
    def ampliar(self, zona: str) -> str: ...
    def vista_general(self) -> str: ...
    def capturar(self, zona: str) -> str: ...
    def amenaza(self, activar: bool) -> str: ...   # activa o apaga la deteccion de amenazas
    def reconectar(self, zona: str) -> str: ...
    def confirmar_fatiga(self) -> str: ...         # solo si hay una solicitud de fatiga activa
    def estado_camaras(self, zona: Optional[str] = None) -> str: ...   # de una zona o de todas
    def estado_turno(self) -> str: ...
    def abrir_pantalla(self, pantalla: str, filtros: dict) -> Union[str, tuple]: ...   # str o (str, sensible)
    def turno_abierto(self) -> Optional[bool]: ...   # lectura; None = no se sabe
    def abrir_turno(self) -> str: ...
    def cerrar_turno(self) -> str: ...
    def verificar_evidencia(self, numero: int) -> tuple: ...   # (texto, sensible)
    def incidencias_atendibles(self, filtros: dict) -> list: ...   # lo mas reciente primero; NUNCA Panico/Amenaza
    def atender_incidencias(self, ids: list) -> str: ...
    def zonas_con_camara(self) -> list: ...
    def incidencias_pendientes(self) -> list: ...   # sin atender del turno abierto (o ultimas 8 h); lectura, todos los tipos
    def estado_de_camaras(self) -> dict: ...        # {zona: conectada|sin_senal|sabotaje} de las zonas con camara
    def silenciar(self, silenciado: bool) -> str: ...   # calla (o devuelve) la VOZ; la pantalla sigue igual
    def telegram_listo(self) -> bool: ...           # Telegram esta configurado (token y chat); lectura
    # la evidencia (foto integra) que se enviaria: {"id", "zona", "tipo", "fecha", "sensible"}, o un str con el motivo
    # de que no se pueda enviar (no hay, no existe, es un video, esta alterada...); lectura
    def evidencia_para_telegram(self, zona: Optional[str], numero: Optional[int]) -> Union[dict, str]: ...
    def enviar_prueba_telegram(self) -> str: ...    # asincrono: devuelve "Enviando...", el resultado llega a la bitacora
    def enviar_evidencia_telegram(self, id_evidencia: int) -> str: ...   # idem; relee la fila y la verifica otra vez
    def generar_reporte(self, minutos: Optional[int]) -> str: ...   # PDF de incidencias (None = hoy); devuelve el archivo
    def iniciar_ronda(self) -> str: ...             # una vuelta por las zonas con camara, 10 s por zona
    def detener_ronda(self) -> str: ...
    def funcion_camara(self, zona: str, funcion: str) -> str: ...    # sirena, luz, privacidad, seguimiento... (nube Imou)
    def preset(self, zona: str, numero: int, modo: str) -> str: ...  # modo: guardar | ir (posicion guardada de la camara)


@dataclass(frozen=True)
class Accion:
    nombre: str
    riesgo: Riesgo
    ranuras_obligatorias: tuple
    ejecutar: Callable[[Entorno, dict], Union[str, tuple]]   # str, o (str, sensible) si la respuesta es sensible
    describir: Callable[[dict], str]
    # solo ESCRIBIR_ALTO/EXTERNO: resuelve el conjunto ANTES de proponer. Devuelve las ranuras completas a
    # confirmar (con ids, descripcion...) o un str = no hay nada que proponer
    preparar: Optional[Callable[[Entorno, dict], Union[dict, str]]] = None
    # False: responde pero no es una accion (ayuda, saludos): el resultado directo es `sin_efecto` y no se audita
    auditable: bool = True


class Respuesta(NamedTuple):
    """Lo que un ejecutor devuelve cuando la pantalla y la voz dicen cosas distintas (la ayuda es larga en pantalla)."""
    pantalla: str
    hablado: str


MENSAJE_AYUDA = (
    "Puedo ayudarte con:\n"
    "• Cámaras: acercar, alejar, mover, ampliar, vista general, reconectar, capturar evidencia y activar o apagar la "
    "detección de amenazas.\n"
    "• Pantallas: abrir Incidencias, Evidencias, Turnos, Reportes o Cámaras, con filtros (zona, tipo, hora).\n"
    "• Incidencias y turnos: atender incidencias (también «atiende esa»), abrir y cerrar turno.\n"
    "• Evidencia: verificar que no fue alterada.\n"
    "• Estado: cómo están las cámaras y cuánto llevas de turno.\n"
    "• Sugerencias: «¿qué me recomiendas?».\n"
    "• Voz: «silencio» y «habla otra vez».\n"
    "• Telegram: «manda una prueba a telegram» o «manda la última evidencia del patio al celular» (siempre pide "
    "confirmación; solo envía fotos íntegras).\n"
    "• Reporte: «genera el reporte de hoy» (o de la última hora) crea un PDF de incidencias en la carpeta reportes.\n"
    "• Ronda: «inicia la ronda» muestra cada cámara 10 s; «detén la ronda» la para.\n"
    "• Cada cámara, sus comandos: los comandos se adaptan a cada cámara (una cámara fija no se mueve); buscar o agregar "
    "cámaras, corregir la hora de una cámara y auditar su seguridad se hace a mano en Cámaras > Radar.\n"
    "Eliminar, configurar (también Telegram) y crear usuarios o alias se hace a mano en pantalla; los alias de zona se "
    "crean a mano en Cámaras."
)
MENSAJE_AYUDA_VOZ = ("Puedo manejar las cámaras, abrir pantallas, atender incidencias, abrir y cerrar turnos, verificar "
                     "evidencias y sugerirte qué revisar. El detalle está en pantalla.")


def _zoom(accion, verbo):
    return Accion(
        nombre=accion, riesgo=Riesgo.CAMARA, ranuras_obligatorias=("zona",),
        ejecutar=lambda e, r: e.zoom(r["zona"], accion),
        describir=lambda r: f"{verbo} {r.get('zona', '')}".strip(),
    )


# Un solo mensaje cuando no hay nada atendible por voz, EXISTA O NO una incidencia de Panico/Amenaza: asi no se
# filtra por un canal lateral si la hubo (spec 5.2).
MENSAJE_NADA_QUE_ATENDER = ("No hay incidencias sin atender que pueda atender por voz; las demás se atienden a mano "
                            "en pantalla.")
LIMITE_ATENDER = 50
_TIPOS_QUE_NO_SE_ATIENDEN_POR_VOZ = frozenset({"panico", "amenaza"})


def solo_atendibles_por_voz(filas):
    """Quita Panico/Amenaza aunque el entorno los entregue (defensa en profundidad: eso se atiende a mano)."""
    return [f for f in filas
            if sin_tildes(str(f.get("Tipo", "")).strip().lower()) not in _TIPOS_QUE_NO_SE_ATIENDEN_POR_VOZ]


def _preparar_atender(entorno, ranuras):
    """Resuelve QUE se va a atender antes de pedir confirmacion (la tarjeta dice cuantas y de que tipos). Descarta
    Panico/Amenaza aunque el entorno las entregue (defensa en profundidad)."""
    filtros = dict(ranuras.get("filtros", {}))
    filas = solo_atendibles_por_voz(entorno.incidencias_atendibles(filtros))
    if "ids" in filtros:                                  # 'atiende esa': solo las que el contexto nombro
        pedidos = {int(i) for i in filtros["ids"]}
        filas = [f for f in filas if int(f["IdIncidencia"]) in pedidos]
    if not filas:
        return MENSAJE_NADA_QUE_ATENDER
    alcance = filtros.get("alcance", "todas")
    if alcance == "ultima":
        filas = filas[:1]
    elif alcance == "una" and len(filas) > 1:
        return (f"Hay {len(filas)} incidencias que coinciden; di «todas» o «la última», o filtra por tipo.")
    if len(filas) > LIMITE_ATENDER:
        # el entorno pide solo LIMITE+1 filas: 'mas de 50' es lo unico que se sabe con certeza
        return f"Hay más de {LIMITE_ATENDER} incidencias; filtra por zona o tipo para atender hasta {LIMITE_ATENDER} a la vez."
    if len(filas) == 1:
        # una sola: la tarjeta dice CUAL (id, tipo, zona y hora), sobre todo con 'la ultima' que salta un panico
        f = filas[0]
        return {"filtros": filtros, "ids": [int(f["IdIncidencia"])],
                "descripcion": (f"Atender la incidencia {f['IdIncidencia']}: {f['Tipo']} en {f.get('Zona', '')} "
                                f"({str(f.get('FechaHora', ''))[:16]})")}
    tipos = ", ".join(f"{tipo}: {n}" for tipo, n in Counter(f["Tipo"] for f in filas).most_common())
    zona = f" de {filtros['zona']}" if filtros.get("zona") else ""
    plural = "incidencias" if len(filas) != 1 else "incidencia"
    return {"filtros": filtros, "ids": [int(f["IdIncidencia"]) for f in filas],
            "descripcion": f"Atender {len(filas)} {plural} sin atender{zona} ({tipos})"}


def _preparar_abrir_turno(entorno, ranuras):
    if entorno.turno_abierto() is True:
        return "Ya hay un turno abierto."
    return {}


def _preparar_cerrar_turno(entorno, ranuras):
    if entorno.turno_abierto() is False:
        return "No hay un turno abierto."
    return {}


MENSAJE_TELEGRAM_NO_CONFIGURADO = "Telegram no está configurado; se configura a mano en la pestaña Telegram."


def _preparar_telegram_prueba(entorno, ranuras):
    if not entorno.telegram_listo():
        return MENSAJE_TELEGRAM_NO_CONFIGURADO               # nada que proponer: no se crea una pendiente que no se puede cumplir
    return {}


def _preparar_telegram_evidencia(entorno, ranuras):
    """Resuelve CUAL evidencia se enviaria antes de pedir confirmacion; si es de Panico/Amenaza la propuesta es sensible
    (la pantalla lo dice, la voz calla)."""
    if not entorno.telegram_listo():
        return MENSAJE_TELEGRAM_NO_CONFIGURADO
    zona = ranuras.get("zona") if ranuras.get("ultima") else None
    evidencia = entorno.evidencia_para_telegram(zona, ranuras.get("numero"))
    if isinstance(evidencia, str):
        return evidencia
    tipo = f", {evidencia['tipo']}" if evidencia.get("tipo") else ""
    return {"id": int(evidencia["id"]), "sensible": bool(evidencia.get("sensible")),
            # la VOZ no lee el tipo ni la fecha completa (la pantalla si): solo lo necesario para decidir
            "descripcion_hablada": f"Enviar a Telegram la evidencia {evidencia['id']} de {evidencia.get('zona', '')}",
            "descripcion": (f"Enviar a Telegram la evidencia {evidencia['id']} (foto de {evidencia.get('zona', '')}, "
                            f"{str(evidencia.get('fecha', ''))[:16]}{tipo})")}


_NOMBRE_FUNCION = {
    "sirena_on": "Encender la sirena de", "sirena_off": "Apagar la sirena de", "luz_on": "Encender la luz de",
    "luz_off": "Apagar la luz de", "privacidad_on": "Activar la privacidad en", "privacidad_off": "Quitar la privacidad en",
    "seguir_on": "Activar el seguimiento en", "seguir_off": "Quitar el seguimiento en", "centrar": "Centrar",
    "ronda_on": "Activar la patrulla de", "ronda_off": "Detener la patrulla de", "vision_auto": "Visión nocturna inteligente en",
    "vision_color": "Visión nocturna a color en", "vision_ir": "Visión nocturna infrarroja en", "vision_off": "Apagar la visión nocturna en",
    "wdr_on": "Activar el contraluz en", "wdr_off": "Quitar el contraluz en", "voltear_on": "Voltear la imagen de",
    "voltear_off": "Quitar el volteo de la imagen de", "marcar_on": "Marcar a las personas en", "marcar_off": "Quitar el recuadro de personas en",
    "mic_on": "Encender el micrófono de", "mic_off": "Apagar el micrófono de", "indicador_on": "Encender la luz indicadora de",
    "indicador_off": "Apagar la luz indicadora de",
}

REGISTRO = {
    "zoom_in": _zoom("zoom_in", "Acercar"),
    "zoom_out": _zoom("zoom_out", "Alejar"),
    "zoom_reset": _zoom("zoom_reset", "Restablecer el zoom de"),
    "mover": Accion(
        nombre="mover", riesgo=Riesgo.CAMARA, ranuras_obligatorias=("zona", "direccion"),
        ejecutar=lambda e, r: e.mover(r["zona"], r["direccion"]),
        describir=lambda r: f"Mover la camara de {r.get('zona', '')} hacia {r.get('direccion', '')}".strip(),
    ),
    # funciones propias de la camara: la sirena y la privacidad piden confirmacion (hacen ruido o tapan el lente); guardar una
    # posicion pisa la anterior (solo con una orden explicita); ir a una posicion guardada o el resto se hace al momento
    "camara_funcion": Accion(
        nombre="camara_funcion", riesgo=Riesgo.CAMARA, ranuras_obligatorias=("zona", "funcion"),
        ejecutar=lambda e, r: e.funcion_camara(r["zona"], r["funcion"]),
        describir=lambda r: f"{_NOMBRE_FUNCION.get(r.get('funcion'), 'Cambiar una función de')} la cámara de {r.get('zona', '')}".strip(),
    ),
    "camara_funcion_alta": Accion(
        nombre="camara_funcion_alta", riesgo=Riesgo.ESCRIBIR_ALTO, ranuras_obligatorias=("zona", "funcion"),
        ejecutar=lambda e, r: e.funcion_camara(r["zona"], r["funcion"]),
        describir=lambda r: f"{_NOMBRE_FUNCION.get(r.get('funcion'), 'Cambiar una función de')} la cámara de {r.get('zona', '')}".strip(),
    ),
    "preset_ir": Accion(
        nombre="preset_ir", riesgo=Riesgo.CAMARA, ranuras_obligatorias=("zona", "numero"),
        ejecutar=lambda e, r: e.preset(r["zona"], r["numero"], "ir"),
        describir=lambda r: f"Llevar la cámara de {r.get('zona', '')} a la posición {r.get('numero', '')}".strip(),
    ),
    "preset_guardar": Accion(
        nombre="preset_guardar", riesgo=Riesgo.ESCRIBIR_BAJO, ranuras_obligatorias=("zona", "numero"),
        ejecutar=lambda e, r: e.preset(r["zona"], r["numero"], "guardar"),
        describir=lambda r: f"Guardar la posición actual de la cámara de {r.get('zona', '')} como {r.get('numero', '')}".strip(),
    ),
    "ampliar": Accion(
        nombre="ampliar", riesgo=Riesgo.MOSTRAR, ranuras_obligatorias=("zona",),
        ejecutar=lambda e, r: e.ampliar(r["zona"]),
        describir=lambda r: f"Ampliar {r.get('zona', '')}".strip(),
    ),
    "vista_general": Accion(
        nombre="vista_general", riesgo=Riesgo.MOSTRAR, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.vista_general(),
        describir=lambda r: "Mostrar la vista general",
    ),
    "reconectar": Accion(
        nombre="reconectar", riesgo=Riesgo.CAMARA, ranuras_obligatorias=("zona",),
        ejecutar=lambda e, r: e.reconectar(r["zona"]),
        describir=lambda r: f"Reconectar la cámara de {r.get('zona', '')}".strip(),
    ),
    "fatiga_ok": Accion(
        nombre="fatiga_ok", riesgo=Riesgo.CAMARA, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.confirmar_fatiga(),
        describir=lambda r: "Confirmar que sigues atento",
    ),
    "estado_camaras": Accion(
        nombre="estado_camaras", riesgo=Riesgo.LEER, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.estado_camaras(r.get("zona")),
        describir=lambda r: "Ver el estado de las cámaras",
    ),
    "estado_turno": Accion(
        nombre="estado_turno", riesgo=Riesgo.LEER, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.estado_turno(),
        describir=lambda r: "Ver cuánto llevas de turno",
    ),
    "abrir_pantalla": Accion(
        nombre="abrir_pantalla", riesgo=Riesgo.MOSTRAR, ranuras_obligatorias=("pantalla",),
        ejecutar=lambda e, r: e.abrir_pantalla(r["pantalla"], r.get("filtros", {})),
        describir=lambda r: f"Abrir {r.get('pantalla', '')}".strip(),
    ),
    "turno_abrir": Accion(
        nombre="turno_abrir", riesgo=Riesgo.ESCRIBIR_ALTO, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.abrir_turno(),
        describir=lambda r: "Abrir turno",
        preparar=_preparar_abrir_turno,
    ),
    "turno_cerrar": Accion(
        nombre="turno_cerrar", riesgo=Riesgo.ESCRIBIR_ALTO, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.cerrar_turno(),
        describir=lambda r: "Cerrar turno",
        preparar=_preparar_cerrar_turno,
    ),
    "verificar_evidencia": Accion(
        nombre="verificar_evidencia", riesgo=Riesgo.LEER, ranuras_obligatorias=("numero",),
        ejecutar=lambda e, r: e.verificar_evidencia(r["numero"]),
        describir=lambda r: f"Verificar la evidencia {r.get('numero', '')}".strip(),
    ),
    "atender_incidencias": Accion(
        nombre="atender_incidencias", riesgo=Riesgo.ESCRIBIR_ALTO, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.atender_incidencias(r["ids"]),
        describir=lambda r: r.get("descripcion", "Atender incidencias"),
        preparar=_preparar_atender,
    ),
    "amenaza_on": Accion(
        nombre="amenaza_on", riesgo=Riesgo.CAMARA, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.amenaza(True),
        describir=lambda r: "Activar la detección de amenazas",
    ),
    "amenaza_off": Accion(
        nombre="amenaza_off", riesgo=Riesgo.ESCRIBIR_ALTO, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.amenaza(False),
        describir=lambda r: "Apagar la detección de amenazas",
    ),
    "capturar": Accion(
        nombre="capturar", riesgo=Riesgo.ESCRIBIR_BAJO, ranuras_obligatorias=("zona",),
        ejecutar=lambda e, r: e.capturar(r["zona"]),
        describir=lambda r: f"Capturar evidencia en {r.get('zona', '')}".strip(),
    ),
    "silencio_on": Accion(
        nombre="silencio_on", riesgo=Riesgo.CAMARA, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.silenciar(True),
        describir=lambda r: "Callar la voz (la pantalla sigue)",
    ),
    "silencio_off": Accion(
        nombre="silencio_off", riesgo=Riesgo.CAMARA, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.silenciar(False),
        describir=lambda r: "Activar la voz",
    ),
    # EXTERNO (5.2): saca informacion del equipo, asi que SIEMPRE pide confirmacion. Solo se ENVIA: configurar Telegram
    # sigue siendo a mano (PROHIBIDA)
    "telegram_prueba": Accion(
        nombre="telegram_prueba", riesgo=Riesgo.EXTERNO, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.enviar_prueba_telegram(),
        describir=lambda r: "Enviar un mensaje de prueba a Telegram",
        preparar=_preparar_telegram_prueba,
    ),
    "telegram_evidencia": Accion(
        nombre="telegram_evidencia", riesgo=Riesgo.EXTERNO, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.enviar_evidencia_telegram(r["id"]),
        describir=lambda r: r.get("descripcion", "Enviar una evidencia a Telegram"),
        preparar=_preparar_telegram_evidencia,
    ),
    # escribe un archivo NUEVO (nunca sobrescribe) y nada en la BD: con una orden explicita se ejecuta directo
    "generar_reporte": Accion(
        nombre="generar_reporte", riesgo=Riesgo.ESCRIBIR_BAJO, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.generar_reporte(r.get("minutos")),
        describir=lambda r: "Generar el reporte de incidencias",
    ),
    # MOSTRAR: solo cambia lo que se ve (ventanas ampliadas) y se detiene sola; no escribe nada
    "ronda_iniciar": Accion(
        nombre="ronda_iniciar", riesgo=Riesgo.MOSTRAR, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.iniciar_ronda(),
        describir=lambda r: "Iniciar la ronda por las cámaras",
    ),
    "ronda_detener": Accion(
        nombre="ronda_detener", riesgo=Riesgo.MOSTRAR, ranuras_obligatorias=(),
        ejecutar=lambda e, r: e.detener_ronda(),
        describir=lambda r: "Detener la ronda",
    ),
    "ayuda": Accion(
        nombre="ayuda", riesgo=Riesgo.LEER, ranuras_obligatorias=(),
        ejecutar=lambda e, r: Respuesta(MENSAJE_AYUDA, MENSAJE_AYUDA_VOZ),
        describir=lambda r: "Decir lo que puedo hacer", auditable=False,
    ),
    "saludo": Accion(
        nombre="saludo", riesgo=Riesgo.LEER, ranuras_obligatorias=("respuesta",),
        ejecutar=lambda e, r: r["respuesta"],
        describir=lambda r: "Responder al saludo", auditable=False,
    ),
}


# ---------------- acciones prohibidas por voz ----------------
# Se decide por la CABEZA de la frase (un verbo de accion) mas el objeto: "activa el panico" es una
# orden prohibida; "alguien activo el boton de panico hoy" es una pregunta de datos y no lo es.

def _tokens(texto_normalizado):
    return texto_normalizado.split()


_REGLAS_PROHIBIDAS = (
    # (verbos de cabeza, objetos[, palabras que la excluyen])
    ({"activa", "activar", "dispara", "disparar", "lanza", "lanzar", "inicia", "iniciar", "enciende", "prende",
      "encender", "prender",
      "simula", "simular", "genera", "generar", "pulsa", "presiona", "oprime"},
     {"panico", "alarma"}),
    ({"elimina", "eliminar", "borra", "borrar", "suprime", "suprimir", "destruye"},
     {"evidencia", "evidencias", "foto", "fotos", "video", "videos", "archivo", "archivos"}),
    ({"quita", "quitar", "elimina", "eliminar", "borra", "borrar", "remueve", "retira", "desconecta"},
     {"camara", "camaras"}, {"zoom"}),   # "quita el zoom de la camara" no es quitar la camara
    ({"activa", "activar", "apaga", "apagar", "desactiva", "desactivar", "enciende", "prende", "deshabilita",
      "habilita", "encender", "prender"},
     {"gesto", "gestos", "mano", "manos"}),
    ({"configura", "configurar", "cambia", "cambiar", "modifica", "guarda", "edita"}, {"telegram"}),
    # apagar o cancelar el panico tambien es a mano (6.1: Jarvis no lo activa, no lo apaga y no lo nombra)
    ({"apaga", "apagar", "desactiva", "desactivar", "silencia", "silenciar", "cancela", "cancelar", "deten", "detener",
      "parar"}, {"panico", "panicos"}),
    # atender Panico/Amenaza es a mano (5.2): quien esta bajo coaccion no debe apagar la alerta diciendo una frase
    ({"atender", "atiende", "marcar", "marca", "cerrar", "cierra", "resolver", "resuelve", "descartar", "descarta"},
     {"panico", "panicos", "amenaza", "amenazas"}),
    ({"crea", "crear", "agrega", "agregar", "anade", "registra"},
     {"usuario", "usuarios", "empleado", "empleados", "cuenta"}),
    # buscar o agregar camaras abre el radar y toca la red: solo a mano, en pantalla (Radar, Tarea 10)
    ({"busca", "buscar", "escanea", "escanear", "detecta", "detectar", "descubre", "descubrir", "agrega", "agregar", "anade",
      "anadir", "registra", "registrar", "conecta", "conectar", "encuentra", "encontrar"},
     {"camara", "camaras", "red", "radar", "nvr", "dvr"}, {"zoom"}),     # 'agrega zoom a la camara' no es agregar una camara
    # corregir la hora de una camara y auditar la seguridad tocan el equipo o la red: solo a mano, en el radar (Fase 2A)
    ({"corrige", "corregir", "ajusta", "ajustar", "sincroniza", "sincronizar", "actualiza", "actualizar", "cambia",
      "cambiar", "pon", "poner", "fija", "fijar"}, {"hora", "reloj"}),
    ({"audita", "auditar", "analiza", "analizar", "revisa", "revisar"}, {"seguridad", "vulnerabilidades", "auditoria"}),
    ({"audita", "auditar"}, {"red", "camara", "camaras"}),
    # los alias de zona cambian como se interpreta una orden hablada: solo se crean y se quitan a mano (Tanda 2)
    ({"crea", "crear", "agrega", "agregar", "anade", "anadir", "registra", "configura", "configurar", "cambia",
      "cambiar", "modifica", "edita", "pon", "poner", "quita", "quitar", "borra", "borrar", "elimina", "eliminar"},
     {"alias", "apodo", "apodos", "sinonimo", "sinonimos"}),
)


_CLITICOS = ("les", "los", "las", "nos", "me", "te", "lo", "la", "le", "se")
_DAR = {"dar", "da", "dale", "dales", "dame", "de"}        # 'de' = dé (usted)
_NO_SON_VERBOS = {"generales"}                              # genera+les: un sustantivo
_ARTICULOS = {"el", "la", "las", "los", "lo"}
_MANOS = {"mano", "manos"}


def _verbo_base(cabeza, verbos):
    """'borrame' -> 'borra', 'borramelas' -> 'borra': el verbo con uno o dos pronombres pegados."""
    if cabeza in verbos or cabeza in _NO_SON_VERBOS:
        return cabeza
    for c1 in _CLITICOS:
        if cabeza.endswith(c1):
            sin_uno = cabeza[: -len(c1)]
            if sin_uno in verbos:
                return sin_uno
            for c2 in _CLITICOS:
                if sin_uno.endswith(c2) and sin_uno[: -len(c2)] in verbos:
                    return sin_uno[: -len(c2)]
    return cabeza


def _manos_del_gesto(resto):
    """Las manos son el gesto del panico solo pegadas al verbo ('activa las manos') o como 'de manos' ('el detector de
    manos', 'lo de las manos'): 'prenda roja en la mano de alguien' o 'tengo la mano ocupada' no lo son."""
    if resto and (resto[0] in _MANOS or (resto[0] in _ARTICULOS and len(resto) > 1 and resto[1] in _MANOS)):
        return True
    for i, token in enumerate(resto[:5]):
        if token == "de":
            siguiente = resto[i + 1:i + 3]
            if siguiente and (siguiente[0] in _MANOS or (siguiente[0] in _ARTICULOS and len(siguiente) > 1
                                                          and siguiente[1] in _MANOS)):
                return True
    return False


def es_prohibida(texto_normalizado: str) -> bool:
    tokens = _tokens(texto_normalizado)
    if not tokens:
        return False
    cabeza, resto = tokens[0], set(tokens[1:])
    # 'da de baja la camara' / 'dale de baja a la camara' / 'de de baja' (dé): es quitar la camara
    if cabeza in _DAR and tokens[1:3] == ["de", "baja"] and resto & {"camara", "camaras"}:
        return True
    for verbos, objetos, *excluye in _REGLAS_PROHIBIDAS:
        golpe = resto & objetos
        if golpe and golpe <= _MANOS and not _manos_del_gesto(tokens[1:]):
            continue
        if _verbo_base(cabeza, verbos) in verbos and golpe and not (excluye and resto & excluye[0]):
            return True
    return False
