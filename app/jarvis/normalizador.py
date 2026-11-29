"""Normalizador de frases para Jarvis: deja el texto en una forma estable para el interprete.

Minusculas, sin tildes ni puntuacion, sin cortesias; y SOLO la cabeza de la frase (su primer
verbo) pasa a infinitivo y pierde sus clitics ("acercalo" -> "acercar", "mostrarme" -> "mostrar").
No conoce la palabra de activacion: el nucleo la quita antes (activacion.quitar_palabra)."""
import re

from app.services.asistente_herramientas import sin_tildes

# forma -> infinitivo (imperativo tu/usted y el propio infinitivo). Sin tildes.
_VERBOS = {
    "acercar": ("acerca", "acerque"), "alejar": ("aleja", "aleje"), "mover": ("mueve", "mueva"),
    "girar": ("gira", "gire"), "voltear": ("voltea", "voltee"), "rotar": ("rota", "rote"),
    "apuntar": ("apunta", "apunte"), "ampliar": ("amplia", "amplie"), "mostrar": ("muestra", "muestre"),
    "ver": ("ve", "vea"), "tomar": ("toma", "tome"), "sacar": ("saca", "saque"),
    "capturar": ("captura", "capture"), "regresar": ("regresa", "regrese"),
    "restablecer": ("restablece", "restablezca"), "quitar": ("quita", "quite"),
    "resetear": ("resetea", "resetee"), "hacer": ("haz", "haga"), "abrir": ("abre", "abra"),
    "cerrar": ("cierra", "cierre"), "marcar": ("marca", "marque"), "atender": ("atiende", "atienda"),
    "confirmar": ("confirma", "confirme"), "cancelar": ("cancela", "cancele"),
    "repetir": ("repite", "repita"), "decir": ("di", "diga"), "dar": ("da",),
    "activar": ("activa", "active"), "desactivar": ("desactiva", "desactive"), "apagar": ("apaga", "apague"),
    "encender": ("enciende", "encienda"), "prender": ("prende", "prenda"),
    "reconectar": ("reconecta", "reconecte"),
    "mandar": ("manda", "mande"), "enviar": ("envia", "envie"), "pasar": ("pasa", "pase"),
}
_A_INFINITIVO = {forma: inf for inf, formas in _VERBOS.items() for forma in (inf, *formas)}
VERBOS_CONOCIDOS = frozenset(_A_INFINITIVO)   # todas las formas e infinitivos: la calibracion no los acepta como alias

_CLITICOS = ("los", "las", "me", "te", "lo", "la", "se", "le")

# palabras de confirmacion que la Tarea 6 necesita tal cual ("dale" terminaria en el clitico "le")
_PROTEGIDAS = frozenset({"dale", "hazlo", "ejecutalo", "olvidalo", "adelante", "acepto", "confirmo"})

_CORTESIAS = sorted([
    "buenos dias", "buenas tardes", "buenas noches", "buenas", "hola", "oye", "por favor", "porfavor", "porfa",
    "me puedes", "me podrias", "si puedes", "puedes", "podrias", "podria", "quiero", "necesito", "quisiera",
    "me gustaria", "mira", "eh", "ey", "hey", "oiga", "disculpa", "perdona", "perdon", "ok", "okay", "bueno",
    "entonces",
], key=len, reverse=True)
_RE_CORTESIAS = re.compile(r"\b(?:" + "|".join(re.escape(c) for c in _CORTESIAS) + r")\b")
_RE_PUNTUACION = re.compile(r"[¿?¡!,.;:()\"'«»]")


def _lematizar(cabeza):
    if cabeza in _PROTEGIDAS:
        return cabeza
    if cabeza in _A_INFINITIVO:
        return _A_INFINITIVO[cabeza]
    for clitico in _CLITICOS:
        if cabeza.endswith(clitico) and cabeza[: -len(clitico)] in _A_INFINITIVO:
            return _A_INFINITIVO[cabeza[: -len(clitico)]]
    return cabeza


def normalizar(texto):
    plano = sin_tildes(texto.lower())
    plano = _RE_PUNTUACION.sub(" ", plano)
    plano = _RE_CORTESIAS.sub(" ", plano)
    palabras = plano.split()
    if not palabras:
        return ""
    palabras[0] = _lematizar(palabras[0])
    return " ".join(palabras)
