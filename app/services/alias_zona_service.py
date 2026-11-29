"""Alias de zona configurables (Tanda 2): validacion, carga en el asistente y alta/baja.

Un alias es otro nombre para una zona ("deposito" para el Patio). Cambia como se interpreta una orden hablada, asi
que se valida con mucho cuidado: nunca puede coincidir con otra zona, con un sinonimo existente, con una palabra que
Jarvis ya entiende ni con algo que el normalizador reescriba. Solo el Administrador los crea, y a mano."""
import re

from app.jarvis import aclaracion, activacion, dialogo, interprete, nucleo
from app.jarvis.activacion import VARIANTES_BASE
from app.jarvis.confirmacion import PALABRAS_DE_CONFIRMACION
from app.jarvis.interprete import _DATOS, _DIRECCIONES, _PANTALLAS, _TODO
from app.jarvis.normalizador import VERBOS_CONOCIDOS, normalizar
from app.models import zona_alias_model, zona_model
from app.services.asistente_herramientas import sin_tildes
from app.services.asistente_reglas import (_BASE as _NUMEROS_EN_PALABRAS, _NOMBRES_DE_TIPO, alias_de_zona,
                                           configurar_alias, zonas_mencionadas)

MINIMO_LETRAS = 3
MAXIMO_LETRAS = 40

def _vocabulario_del_interprete():
    """TODA palabra que alguna regla del interprete, el dialogo o el nucleo usa como verbo, relleno, conector, numero o
    tiempo: un alias igual a una de ellas torceria ordenes ('tomar' haria que 'toma una foto' capture en esa zona)."""
    palabras = set(VERBOS_CONOCIDOS) | set(_NUMEROS_EN_PALABRAS)
    for modulo in (interprete, aclaracion, activacion, dialogo, nucleo):
        for nombre, valor in vars(modulo).items():
            if not nombre.startswith("_") or isinstance(valor, str):
                continue
            if isinstance(valor, dict):
                valor = list(valor)
            if isinstance(valor, (set, frozenset, tuple, list)) and valor and all(isinstance(v, str) for v in valor):
                for frase in valor:
                    palabras.update(frase.split())
    return palabras


_TIPOS = {t for tipo in _NOMBRES_DE_TIPO for t in (sin_tildes(tipo.lower()), sin_tildes(tipo.lower()) + "s")}
PALABRAS_RESERVADAS = frozenset(
    set(_DIRECCIONES) | set(_PANTALLAS) | set(_PANTALLAS.values()) | set(_TODO) | set(_DATOS) | _TIPOS
    | set(VARIANTES_BASE) | set(PALABRAS_DE_CONFIRMACION)
    | {"zona", "zonas", "camara", "camaras", "zoom", "hoy", "ayer", "ultima", "ultimo", "si", "no", "sin",
       "prueba", "ronda", "reporte", "alias", "apodo", "telegram"}
    | _vocabulario_del_interprete())

_FORMA_VALIDA = re.compile(r"[a-z]+(?: [a-z]+)*")


def normalizar_alias(texto):
    """Minusculas, sin tildes y con un solo espacio entre palabras (no quita signos ni digitos: eso lo rechaza la validacion)."""
    return " ".join(sin_tildes(texto.lower()).split())


def validar_alias(texto, zona, zonas, ocupados):
    """(True, alias_normalizado) o (False, motivo en espanol). `ocupados` es {alias: zona} de los ya existentes."""
    alias = normalizar_alias(texto)
    if not alias:
        return False, "Escribe un nombre para el alias."
    if not _FORMA_VALIDA.fullmatch(alias):
        return False, "El alias solo puede llevar letras y espacios (sin números ni signos)."
    if len(alias) < MINIMO_LETRAS or len(alias) > MAXIMO_LETRAS:
        return False, f"El alias debe tener entre {MINIMO_LETRAS} y {MAXIMO_LETRAS} letras."
    if alias in ocupados:
        return False, f"«{alias}» ya es un alias de {ocupados[alias]}."
    reservadas = sorted(set(alias.split()) & PALABRAS_RESERVADAS)
    if reservadas:
        return False, f"«{reservadas[0]}» es una palabra que Jarvis ya entiende; elige otro nombre."
    if normalizar(alias) != alias:
        return False, "Jarvis reescribe esa palabra al interpretar las órdenes; elige otro nombre."
    # un nombre que ya es de una zona (propia o ajena) no aporta o confunde; uno que solo CONTIENE el de la propia
    # zona ("parqueo norte" para Estacionamiento) es inofensivo, pero si contiene el de otra zona la orden seria ambigua
    for z in zonas:
        if alias == sin_tildes(z.lower()) or alias in alias_de_zona(z):
            return False, f"«{alias}» ya es un nombre de la zona {z}; elige otro."
    ajenas = [z for z in zonas_mencionadas(alias, zonas) if z != zona]
    if ajenas:
        return False, f"«{alias}» contiene el nombre de la zona {ajenas[0]}; elige otro."
    return True, alias


def cargar_en_asistente(listar=None):
    """Lee los alias de la BD y los registra en el asistente. Devuelve cuantos cargo; si la BD falla o la tabla no
    existe (script 07 sin correr) deja solo los sinonimos de codigo y devuelve 0."""
    try:
        filas = (listar or zona_alias_model.listar)()
        por_zona = {}
        for fila in filas:
            por_zona.setdefault(fila["Zona"], []).append(normalizar_alias(fila["Alias"]))
        configurar_alias(por_zona)
        return sum(len(alias) for alias in por_zona.values())
    except Exception:
        configurar_alias({})
        return 0


def agregar(zona, texto):
    """(ok, mensaje): valida, guarda y recarga el asistente. Nunca propaga un error de BD."""
    try:
        zonas = zona_model.listar()
        fila = next((z for z in zonas if z["Nombre"] == zona), None)
        if fila is None:
            return False, f"No existe la zona {zona}."
        ocupados = {normalizar_alias(a["Alias"]): a["Zona"] for a in zona_alias_model.listar()}
        ok, resultado = validar_alias(texto, zona, [z["Nombre"] for z in zonas], ocupados)
        if not ok:
            return False, resultado
        zona_alias_model.agregar(fila["IdZona"], resultado)
        cargar_en_asistente()
        return True, f"Alias «{resultado}» agregado a {zona}."
    except Exception as error:
        return False, f"No pude guardar el alias: {error}"


def quitar(id_alias):
    zona_alias_model.quitar(id_alias)
    cargar_en_asistente()
