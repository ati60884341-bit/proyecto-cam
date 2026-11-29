"""Interprete de intenciones de Jarvis: comando, datos o prohibida.

La CABEZA de la frase (su primer verbo, ya en infinitivo gracias al normalizador) decide la accion y
el resto llena las ranuras (zona, direccion). Todo lo que no sea un comando reconocido es 'datos': el
asistente de datos ya responde 'no entendi' cuando no sabe. Ante duda sobre una accion que escribe
(dos zonas, sin zona) NUNCA se adivina: se marca la ranura como faltante."""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Sequence

from app.jarvis.acciones import es_prohibida
from app.jarvis.activacion import quitar_palabra
from app.jarvis import funciones_camara
from app.jarvis.normalizador import normalizar
from app.services.asistente_herramientas import sin_tildes
from app.services.asistente_reglas import _BASE as _NUMEROS_EN_PALABRAS
from app.services.asistente_reglas import quitar_tipos, quitar_zonas, tipos_mencionados, ventana_minutos, zonas_mencionadas


@dataclass(frozen=True)
class Intencion:
    tipo: str                      # "comando" | "datos" | "prohibida"
    accion: Optional[str] = None   # zoom_in | zoom_out | zoom_reset | mover | ampliar | vista_general | capturar |
                                   # amenaza_on | amenaza_off
    zona: Optional[str] = None
    direccion: Optional[str] = None
    orden_explicita: bool = False
    faltantes: tuple = ()
    ranuras: dict = field(default_factory=dict)   # ranuras extra (pantalla, filtros, numero...)
    inferida: bool = False         # la zona o la accion vino del CONTEXTO, no de lo que dijo el usuario


_DIRECCIONES = ("izquierda", "derecha", "arriba", "abajo")
_VERBOS_MOVER = {"mover", "girar", "voltear", "rotar", "apuntar", "inclinar"}
_VERBOS_REINICIAR = {"regresar", "restablecer", "quitar", "resetear", "volver", "devolver"}
_VERBOS_VER = {"mostrar", "ver"}
_VERBOS_ENCENDER = {"activar", "encender", "prender"}
_VERBOS_APAGAR = {"apagar", "desactivar"}
_VERBOS_CAPTURA = {"tomar", "sacar", "capturar", "hacer"}
_TODO = {"todo", "todas", "todos", "general"}
_DATOS = {"foto", "fotos", "fotografia", "fotografias", "evidencia", "evidencias", "incidencia", "incidencias",
          "alerta", "alertas", "evento", "eventos", "turno", "turnos", "resumen", "imagen", "imagenes"}
# Solo el objeto en SINGULAR es una orden de capturar: "toma las fotos / fotos del patio" pide fotos que ya existen.
_OBJETOS_CAPTURA = {"foto", "fotografia", "captura", "imagen", "evidencia"}
_ARTICULOS = {"una", "la", "el", "un", "otra"}
# referencias al pasado o a lo ya guardado: la frase es una consulta, no una orden de capturar ("la
# captura es la unica accion que escribe")
_REFERENCIA_AL_PASADO = {"ayer", "anoche", "anteayer", "carpeta", "guardada", "guardadas", "guardado", "guardados",
                         "anterior", "anteriores", "pasado", "pasada", "paso"}
_NECESITAN_ZONA = {"zoom_in", "zoom_out", "zoom_reset", "mover", "ampliar", "capturar", "reconectar"}


# ---- Fase 2: pantallas, estado y fatiga ----
_PANTALLAS = {"incidencias": "incidencias", "evidencias": "evidencias", "turnos": "turnos", "reportes": "reportes",
              "reporte": "reportes", "camaras": "camaras", "telegram": "telegram"}
_NOMBRE_TRAS_ULTIMA = {"evidencia": "evidencias", "foto": "evidencias", "incidencia": "incidencias",
                       "alerta": "incidencias"}
_PANTALLAS_CON_FILTROS = {"incidencias", "evidencias"}
_VERBOS_DE_NAVEGAR = {"mostrar", "ver", "abrir", "ir"}
_RELLENO_NAVEGACION = {"de", "del", "la", "las", "el", "los", "en", "a", "al", "por", "favor", "pantalla", "pestana",
                       "un", "una"}
_PALABRAS_DE_TIEMPO = {"ultima", "ultimo", "ultimas", "ultimos", "hora", "horas", "minuto", "minutos", "min",
                       "mins", "hoy", "media", "hace", "y", "dia", "dias", "uno", "una", "un", "dos", "tres", "cuatro", "cinco",
                       "seis", "siete", "ocho", "nueve", "diez", "quince", "veinte", "treinta", "cuarenta",
                       "cincuenta", "sesenta"}
_SIN_ATENDER = re.compile(r"\b(sin atender|pendientes?|no atendidas?)\b")
_PALABRAS_SIN_ATENDER = {"sin", "atender", "pendiente", "pendientes", "no", "atendida", "atendidas"}
_FRASES_DE_FATIGA = {"sigo atento", "sigo atenta", "estoy atento", "estoy atenta", "sigo aqui", "aqui sigo"}
_CAMARAS = re.compile(r"\bcamaras?\b")
_CAMARA_CAIDA = re.compile(r"\b(caidas?|desconectadas?|sin senal|sin conexion)\b")
# el estado es el de AHORA: una pregunta historica ('cayeron ayer', 'cuantas veces') no se responde con el estado actual
_HISTORIA_DE_CAMARAS = {"ayer", "anteayer", "hoy", "anoche", "antes", "semana", "semanas", "mes", "meses", "veces",
                        "cayo", "cayeron", "desconecto", "desconectaron", "historial"}
_LLEVO_DE_TURNO = re.compile(r"\bcuanto (tiempo )?llevo\b.*\bturno\b|\bhace cuanto (abri|abrio|inicie)\b.*\bturno\b")


def _abrir_pantalla(norma, tokens, zonas, ahora):
    """Intencion de abrir una pantalla con filtros, o None si la frase no lo es o no se entiende TODA (un filtro que
    no se sabe traducir no se ignora: se devuelve None y la frase va a datos). Solo con 'abrir', 'ver/ir a',
    'pantalla de' o 'la ultima evidencia/incidencia': 'muestrame las incidencias' sigue siendo una pregunta."""
    cabeza = tokens[0]
    ultima = next((i for i in range(len(tokens) - 1)
                   if tokens[i] in ("ultima", "ultimo") and tokens[i + 1] in _NOMBRE_TRAS_ULTIMA), None)
    abre = cabeza == "abrir"
    ir_a = cabeza in ("ver", "ir") and len(tokens) > 1 and tokens[1] == "a"
    pantalla_de = cabeza in _VERBOS_DE_NAVEGAR and re.search(r"\b(pantalla|pestana) (de|del)\b", norma)
    por_ultima = cabeza in _VERBOS_DE_NAVEGAR and ultima is not None
    if not (abre or ir_a or pantalla_de or por_ultima):
        return None
    pantallas = {_PANTALLAS[t] for t in tokens[1:] if t in _PANTALLAS}
    if ultima is not None:
        pantallas.add(_NOMBRE_TRAS_ULTIMA[tokens[ultima + 1]])
    if len(pantallas) != 1:
        return None
    pantalla = next(iter(pantallas))
    mencionadas = zonas_mencionadas(norma, zonas)
    tipos = tipos_mencionados(norma)
    solo_sin_atender = bool(_SIN_ATENDER.search(norma))
    minutos, soportado = ventana_minutos(norma, ahora or datetime.now())
    if not soportado or len(mencionadas) > 1 or len(tipos) > 1:
        return None
    if pantalla not in _PANTALLAS_CON_FILTROS and (mencionadas or tipos or solo_sin_atender or minutos):
        return None
    if pantalla == "evidencias" and (tipos or solo_sin_atender):
        return None
    # todo lo que sobra de la frase debe ser relleno: una palabra que no se entendio ('la cocina') anula la navegacion
    resto = quitar_tipos(quitar_zonas(" ".join(tokens[1:]), zonas)).split()
    permitido = _RELLENO_NAVEGACION | set(_PANTALLAS) | set(_NOMBRE_TRAS_ULTIMA) | {"ultima", "ultimo"}
    if solo_sin_atender:
        permitido |= _PALABRAS_SIN_ATENDER
    if minutos:
        permitido |= _PALABRAS_DE_TIEMPO
    if any(t not in permitido and not (t.isdigit() and minutos) for t in resto):
        return None
    filtros = {}
    if mencionadas:
        filtros["zona"] = mencionadas[0]
    if tipos:
        filtros["tipo"] = tipos[0]
    if solo_sin_atender:
        filtros["solo_sin_atender"] = True
    if minutos:
        filtros["minutos"] = minutos
    if ultima is not None:
        filtros["seleccionar"] = "ultima"
    return Intencion("comando", accion="abrir_pantalla", ranuras={"pantalla": pantalla, "filtros": filtros})


_ABRIR_TURNO = {"abrir", "iniciar", "inicia", "empezar", "empieza", "comenzar", "comienza"}
_CERRAR_TURNO = {"cerrar", "terminar", "termina", "finalizar", "finaliza"}
_RELLENO_TURNO = {"el", "mi", "un", "turno", "ya", "ahora"}
_PALABRAS_DE_VERIFICAR = {"alterada", "alterado", "integra", "integro", "adulterada", "manipulada", "modificada",
                          "verificar", "verifica", "comprobar", "comprueba", "autentica"}
_YA_ATENDIDA = {"atendida", "atendidas", "atendido", "atendidos"}
_PISTAS_DE_INCIDENCIA = {"incidencia", "incidencias", "alerta", "alertas", "evento", "eventos", "todas", "todos",
                         "ultima", "ultimo", "esa", "ese", "las", "los"} | _YA_ATENDIDA
_PLURAL_DE_ATENDER = {"las", "los", "incidencias", "alertas", "eventos"} | _YA_ATENDIDA
_RELLENO_ATENDER = {"de", "del", "la", "las", "el", "los", "en", "a", "al", "por", "favor", "como", "todas", "todos",
                    "ultima", "ultimo", "esa", "ese", "incidencia", "incidencias", "alerta", "alertas", "evento",
                    "eventos", "pendiente", "pendientes", "sin", "atender", "y"} | _YA_ATENDIDA
_UNIDADES_DE_TIEMPO = {"hora", "horas", "minuto", "minutos", "dia", "dias"}
# 'esa', 'la incidencia': una sola, la que se acaba de mostrar; con estas palabras ya no es una referencia singular
_NO_SINGULARES = {"las", "los", "incidencias", "alertas", "eventos", "atendidas", "atendidos", "todas", "todos"}


def _atender_incidencias(norma, tokens, zonas, ahora):
    """Atender por FILTRO (zona, tipo, tiempo, 'todas', 'la ultima'). Lo que no se entiende entero o no dice cuales
    se pregunta ('referencia'): nunca se adivina para una accion que escribe."""
    palabras = set(tokens)
    mencionadas = zonas_mencionadas(norma, zonas)
    tipos = tipos_mencionados(norma)
    if not (palabras & _PISTAS_DE_INCIDENCIA or mencionadas or tipos):
        return None                                  # 'atiende al cliente' no es de incidencias
    pedir_cual = Intencion("comando", accion="atender_incidencias", faltantes=("referencia",))
    minutos, soportado = ventana_minutos(norma, ahora or datetime.now())
    if not soportado or len(mencionadas) > 1 or len(tipos) > 1:
        return pedir_cual
    resto = quitar_tipos(quitar_zonas(" ".join(tokens[1:]), zonas)).split()
    permitido = _RELLENO_ATENDER | (_PALABRAS_DE_TIEMPO if minutos else set())
    if any(t not in permitido and not (t.isdigit() and minutos) for t in resto):
        return pedir_cual
    ultima = any(t in ("ultima", "ultimo") and (i + 1 >= len(tokens) or tokens[i + 1] not in _UNIDADES_DE_TIEMPO)
                 for i, t in enumerate(tokens))
    if (not ultima and not minutos and not palabras & _NO_SINGULARES and len(mencionadas) <= 1 and len(tipos) <= 1
            and (palabras & {"esa", "ese"} or not (mencionadas or tipos))):
        # 'atiende esa (de sabotaje)': se resuelve con las incidencias del CONTEXTO; con los filtros que dijo
        referencia = {}
        if mencionadas:
            referencia["zona"] = mencionadas[0]
        if tipos:
            referencia["tipo"] = tipos[0]
        return Intencion("comando", accion="atender_incidencias", faltantes=("referencia",),
                         ranuras={"referencia": referencia})
    if ultima:
        alcance = "ultima"
    elif palabras & {"todas", "todos"} or palabras & _PLURAL_DE_ATENDER:
        alcance = "todas"
    else:
        alcance = "una"
    filtros = {"alcance": alcance}
    if mencionadas:
        filtros["zona"] = mencionadas[0]
    if tipos:
        filtros["tipo"] = tipos[0]
    if minutos:
        filtros["minutos"] = minutos
    if not (mencionadas or tipos or minutos) and not (palabras & {"todas", "todos"} or ultima):
        return pedir_cual                           # 'atiende esa' / 'atiende las incidencias': cuales?
    return Intencion("comando", accion="atender_incidencias", ranuras={"filtros": filtros})


# ---- Fase 3: ayuda, saludos y silencio (frases COMPLETAS: 'hubo silencio en el patio' es una pregunta) ----
_SILENCIO_ON = {"silencio", "callate", "silenciate", "silenciar", "no hables", "solo en pantalla", "solo pantalla"}
_SILENCIO_OFF = {"habla otra vez", "habla de nuevo", "hablar", "habla", "ya hablar", "activar la voz", "activar voz"}
_AYUDA = {"ayuda", "que hacer", "que sabes hacer", "como te uso", "como usarte"}
_SALUDO_PALABRAS = {"hola", "buenos", "buenas", "dias", "tardes", "noches", "que", "tal", "como", "estas", "hey", "ey",
                    "oye", "buen", "dia"}
_SALUDO_INICIAL = {"hola", "buenos", "buenas", "buen"}
_GRACIAS = {"gracias", "muchas gracias", "mil gracias", "gracias por todo"}
_DESPEDIDAS = {"adios", "chao", "chau", "hasta luego", "hasta pronto", "nos vemos"}


_RELLENO_DE_SUGERIR = r"(?: (?:revisar|ahora|primero|mirar|hacer|hoy|ver))*"
_SUGERIR = tuple(re.compile(patron) for patron in (
    r"que (?:me )?(?:recomiendas|sugieres|recomienda|sugiere)" + _RELLENO_DE_SUGERIR,
    r"que (?:camara |zona |incidencia )?(?:debo|deberia|tengo que|tendria que) (?:revisar|mirar|atender|ver|hacer)"
    r"(?: primero| ahora)*",
    r"que (?:reviso|miro|atiendo|hago|veo)(?: primero| ahora)*",
    r"hay algo(?: raro| pendiente| importante| urgente| sospechoso)?"
    r"(?: que (?:deba|debo|deberia|tenga que) (?:atender|revisar|mirar|ver))?",
    r"mostrar lo mas (?:importante|urgente)",
    r"sugiere(?:me)? que (?:hacer|accion tomar|accion hacer)(?: con (?:el|la) ultim[oa] \w+)?",
))   # peticiones ABIERTAS, frase entera: 'que hago con la evidencia 5' o 'ayudame a vigilar el patio' no lo son


def _respuesta_de_saludo(texto):
    """'hola', 'buenos dias', 'gracias', 'chao': la respuesta fija, o None. Solo la frase ENTERA (nada mas)."""
    plano = " ".join(re.sub(r"[¿?¡!,.;:()\"'«»]", " ", sin_tildes(texto.lower())).split())
    if plano in _GRACIAS:
        return "De nada."
    if plano in _DESPEDIDAS:
        return "Hasta luego."
    palabras = plano.split()
    if palabras and palabras[0] in _SALUDO_INICIAL and set(palabras) <= _SALUDO_PALABRAS:
        return "Hola. ¿En qué te ayudo?"
    return None


# ---- Tanda 2: Telegram (frase COMPLETA: verbo de enviar + destino; configurarlo es PROHIBIDA y no llega aqui) ----
_VERBOS_DE_ENVIAR = {"mandar", "enviar", "pasar"}
_DESTINOS_TELEGRAM = {"telegram", "celular", "telefono", "movil"}
_RELLENO_TELEGRAM = {"un", "una", "el", "la", "al", "a", "de", "del", "por", "en", "mi", "mensaje", "favor", "y",
                     "numero", "nro"}
_OBJETOS_EVIDENCIA = {"evidencia", "foto", "fotografia", "imagen", "captura"}   # solo SINGULAR: 'las evidencias' no es una
# 'cinco' no se adivina (solo se aceptan digitos: asi se decidio en las aclaraciones): se pregunta el numero. 'un/una' no
# cuentan: 'manda una foto' es un articulo.
_NUMERO_EN_PALABRAS = set(_NUMEROS_EN_PALABRAS) - {"un", "una"}


def _telegram(norma, tokens, zonas):
    """'manda una prueba a telegram' / 'manda la ultima evidencia del patio al celular'. Toda palabra que sobra anula
    la frase ('mande una prueba ayer' no es una orden); si no se sabe CUAL evidencia (ninguna indicada, dos zonas o dos
    numeros) se pregunta el numero: nunca se adivina para lo que saca informacion del equipo."""
    if tokens[0] not in _VERBOS_DE_ENVIAR:
        return None
    palabras = set(tokens[1:])
    if not palabras & _DESTINOS_TELEGRAM:
        return None
    mencionadas = zonas_mencionadas(norma, zonas)
    resto = quitar_zonas(" ".join(tokens[1:]), zonas).split()
    objetos = palabras & _OBJETOS_EVIDENCIA
    if "prueba" in palabras and not objetos:
        if mencionadas or any(t not in _RELLENO_TELEGRAM | _DESTINOS_TELEGRAM | {"prueba"} for t in resto):
            return None
        return Intencion("comando", accion="telegram_prueba")
    if not objetos or any(t not in _RELLENO_TELEGRAM | _DESTINOS_TELEGRAM | _OBJETOS_EVIDENCIA | _NUMERO_EN_PALABRAS
                          | {"ultima", "ultimo"} and not t.isdigit() for t in resto):
        return None
    numeros = [int(t) for t in tokens if t.isdigit()]
    ultima = bool(palabras & {"ultima", "ultimo"})
    pedir_numero = Intencion("comando", accion="telegram_evidencia", faltantes=("numero",))
    if len(numeros) > 1 or len(mencionadas) > 1 or (numeros and ultima) or palabras & _NUMERO_EN_PALABRAS:
        return pedir_numero
    if numeros:
        return Intencion("comando", accion="telegram_evidencia", ranuras={"numero": numeros[0]})
    if ultima:
        return Intencion("comando", accion="telegram_evidencia",
                         ranuras={"ultima": True, "zona": mencionadas[0] if mencionadas else None})
    return pedir_numero


# ---- Tanda 2: reporte de incidencias en PDF (hoy o las ultimas N horas/minutos; todo lo demas no se entiende) ----
_VERBOS_DE_REPORTE = {"generar", "genera", "crear", "crea", "preparar", "prepara", "hacer", "sacar", "armar", "arma"}
_RELLENO_REPORTE = {"el", "un", "una", "de", "del", "la", "las", "los", "en", "pdf", "favor", "por", "para", "incidencias",
                    "reporte"}
_PALABRAS_DE_PERIODO = {"ultima", "ultimo", "ultimas", "ultimos", "hora", "horas", "minuto", "minutos", "min", "mins"}


def _reporte(norma, tokens, ahora):
    """'genera el reporte de hoy' / 'de la ultima hora' / 'de las ultimas 3 horas'. Un periodo que no se sabe traducir
    ('ayer', 'la semana pasada') o una palabra de mas ('de personal', 'del patio') anula la frase: no se adivina."""
    if tokens[0] not in _VERBOS_DE_REPORTE or "reporte" not in tokens:
        return None
    palabras = set(tokens[1:])
    minutos, soportado = ventana_minutos(norma, ahora or datetime.now())
    if not soportado or ("hoy" in palabras and palabras & _PALABRAS_DE_PERIODO):
        return None
    permitido = _RELLENO_REPORTE | _PALABRAS_DE_TIEMPO
    if any(t not in permitido and not (t.isdigit() and minutos) for t in tokens[1:]):
        return None
    if "hoy" in palabras or minutos is None:
        minutos = None                                   # por defecto (y con 'hoy') el reporte es de hoy
    return Intencion("comando", accion="generar_reporte", orden_explicita=True, ranuras={"minutos": minutos})


# ---- Tanda 2: modo ronda (frase COMPLETA: 'la ronda del guardia' o 'a que hora fue la ultima ronda' son preguntas) ----
_INICIAR_RONDA = {"iniciar", "inicia", "empezar", "empieza", "comenzar", "comienza", "arrancar", "arranca", "hacer",
                  "dar", "lanzar", "lanza"}
_DETENER_RONDA = {"detener", "deten", "parar", "para", "terminar", "termina", "cancelar", "finalizar", "finaliza",
                  "acabar", "acaba"}
_RELLENO_RONDA = {"el", "la", "una", "un", "de", "vigilancia", "por", "las", "camaras", "favor", "ya", "ahora", "ronda"}


def _ronda(tokens):
    if "ronda" not in tokens or any(t not in _RELLENO_RONDA for t in tokens[1:]):
        return None
    if tokens[0] in _INICIAR_RONDA:
        return Intencion("comando", accion="ronda_iniciar")
    if tokens[0] in _DETENER_RONDA:
        return Intencion("comando", accion="ronda_detener")
    return None


def _comando(accion, zona, direccion=None, orden_explicita=False, zona_ambigua=False):
    faltantes = []
    if accion in _NECESITAN_ZONA and (zona is None or zona_ambigua):
        faltantes.append("zona")
    if accion == "mover" and direccion is None:
        faltantes.append("direccion")
    return Intencion("comando", accion=accion, zona=None if zona_ambigua else zona, direccion=direccion,
                     orden_explicita=orden_explicita, faltantes=tuple(faltantes))


def _objeto_pegado_al_verbo(tokens):
    """'tomar una foto' / 'sacar captura' si; 'tomar nota de evidencias' no: el objeto va pegado."""
    i = 1
    if len(tokens) > i and tokens[i] in _ARTICULOS:
        i += 1
    return len(tokens) > i and tokens[i] in _OBJETOS_CAPTURA


def interpretar(texto: str, zonas: Sequence[str], ahora=None) -> Intencion:
    # el nucleo ya quita la palabra de activacion; aqui tambien (es idempotente) para que la
    # frase se pueda interpretar sola
    saludo = _respuesta_de_saludo(quitar_palabra(texto))
    if saludo is not None:
        return Intencion("comando", accion="saludo", ranuras={"respuesta": saludo})
    norma = normalizar(quitar_palabra(texto))
    tokens = norma.split()
    if not tokens:
        return Intencion("datos")
    if es_prohibida(norma):
        return Intencion("prohibida")

    if any(patron.fullmatch(norma) for patron in _SUGERIR):
        return Intencion("comando", accion="sugerir")
    if norma in _AYUDA:
        return Intencion("comando", accion="ayuda")
    if norma in _SILENCIO_ON:
        return Intencion("comando", accion="silencio_on")
    if norma in _SILENCIO_OFF:
        return Intencion("comando", accion="silencio_off")

    cabeza, palabras = tokens[0], set(tokens)
    mencionadas = zonas_mencionadas(norma, zonas)
    zona = mencionadas[0] if len(mencionadas) == 1 else None
    ambigua = len(mencionadas) > 1

    def comando(accion, direccion=None, orden_explicita=False):
        return _comando(accion, zona, direccion, orden_explicita, ambigua)

    if palabras & {"amenaza", "amenazas"}:
        if cabeza in _VERBOS_ENCENDER:
            return Intencion("comando", accion="amenaza_on")
        if cabeza in _VERBOS_APAGAR:
            return Intencion("comando", accion="amenaza_off")

    if norma in _FRASES_DE_FATIGA:
        return Intencion("comando", accion="fatiga_ok")
    # posiciones guardadas (presets) y funciones propias de la camara (nube Imou): solo ordenes que nombran una camara
    if funciones_camara.es_orden(tokens) and (zona is not None or ambigua or palabras & {"camara", "camaras"}):
        funcion, numero = funciones_camara.interpretar(norma)
        if funcion is not None:
            ranuras = {"numero": numero} if funcion.startswith("preset") else {"funcion": funcion}
            faltantes = ("zona",) if (zona is None or ambigua) else ()
            return Intencion("comando", accion=funciones_camara.nombre_de_accion(funcion), zona=None if ambigua else zona,
                             orden_explicita=funcion == "preset_guardar", faltantes=faltantes, ranuras=ranuras)

    pantalla = _abrir_pantalla(norma, tokens, zonas, ahora)
    if pantalla is not None:
        return pantalla
    telegram = _telegram(norma, tokens, zonas)
    if telegram is not None:
        return telegram
    reporte = _reporte(norma, tokens, ahora)
    if reporte is not None:
        return reporte
    ronda = _ronda(tokens)
    if ronda is not None:
        return ronda

    if "turno" in tokens and tokens[1:] and all(t in _RELLENO_TURNO for t in tokens[1:]):
        if cabeza in _ABRIR_TURNO:
            return Intencion("comando", accion="turno_abrir")
        if cabeza in _CERRAR_TURNO:
            return Intencion("comando", accion="turno_cerrar")
    if "evidencia" in palabras and palabras & _PALABRAS_DE_VERIFICAR:
        numeros = [int(t) for t in tokens if t.isdigit()]
        if len(numeros) == 1:
            return Intencion("comando", accion="verificar_evidencia", ranuras={"numero": numeros[0]})
        return Intencion("comando", accion="verificar_evidencia", faltantes=("numero",))
    if cabeza == "atender" or (cabeza == "marcar" and palabras & _YA_ATENDIDA):
        atencion = _atender_incidencias(norma, tokens, zonas, ahora)
        if atencion is not None:
            return atencion

    if "vista general" in norma or (cabeza in _VERBOS_VER and palabras & _TODO and not mencionadas):
        return _comando("vista_general", None)
    if cabeza in _VERBOS_VER and palabras & _DATOS:
        return Intencion("datos")

    if "zoom" in palabras and (cabeza in _VERBOS_REINICIAR or palabras & {"normal", "original"}
                               or "sin" in palabras):
        return comando("zoom_reset")
    if cabeza == "reconectar":
        return comando("reconectar")
    if cabeza == "alejar" or (cabeza == "zoom" and "out" in palabras):
        return comando("zoom_out")
    if cabeza == "acercar" or (cabeza in ("hacer", "zoom") and "zoom" in palabras):
        return comando("zoom_in")

    if cabeza in _VERBOS_MOVER:
        direcciones = [d for d in _DIRECCIONES if d in palabras]
        # dos direcciones distintas ("a la derecha no a la izquierda") son ambiguas: nunca gana una por azar
        return comando("mover", direccion=direcciones[0] if len(direcciones) == 1 else None)

    if cabeza == "ampliar" or "pantalla completa" in norma or (cabeza in _VERBOS_VER and mencionadas):
        return comando("ampliar")

    if not palabras & _REFERENCIA_AL_PASADO and (
            cabeza == "capturar" or (cabeza in _VERBOS_CAPTURA and _objeto_pegado_al_verbo(tokens))):
        return comando("capturar", orden_explicita=True)

    if _LLEVO_DE_TURNO.search(norma):
        return Intencion("comando", accion="estado_turno")
    if _CAMARAS.search(norma) and _CAMARA_CAIDA.search(norma):
        minutos, soportado = ventana_minutos(norma, ahora or datetime.now())
        mencionadas = zonas_mencionadas(norma, zonas)
        if not (palabras & _HISTORIA_DE_CAMARAS or minutos or not soportado or len(mencionadas) > 1):
            return Intencion("comando", accion="estado_camaras", ranuras={"zona": mencionadas[0]} if mencionadas else {})
    return Intencion("datos")
