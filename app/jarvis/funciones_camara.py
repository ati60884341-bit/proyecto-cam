"""Funciones propias de cada camara que Jarvis entiende ademas de acercar, alejar y mover: las posiciones guardadas (presets) y
las funciones de la nube Imou (sirena, luz, privacidad, seguimiento, vision nocturna...). Logica pura: sin Qt, sin red.

Las frases son las que ya conocia el programa («patio preset 1 guardar», «camara 2 sirena»), ahora tambien dichas como a una
persona («guarda el preset 1 del patio», «enciende la sirena del patio»). Quien las ejecuta es el entorno; aqui solo se
reconocen y se les pone un nivel de riesgo."""
import re

PRESET_INICIO = 8       # «inicio» es el preset 8 de la camara (la Cruiser no tiene «home» ONVIF)

# funciones de la nube Imou (las mismas claves de app.services.imou_cloud.ACCIONES)
FUNCIONES_NUBE = frozenset({
    "vision_auto", "vision_color", "vision_ir", "vision_off", "wdr_on", "wdr_off", "ronda_on", "ronda_off", "centrar",
    "voltear_on", "voltear_off", "marcar_on", "marcar_off", "mic_on", "mic_off", "indicador_on", "indicador_off",
    "sirena_on", "sirena_off", "luz_on", "luz_off", "privacidad_on", "privacidad_off", "seguir_on", "seguir_off",
})
# lo que cambia la proteccion de la sala o hace ruido: pide confirmacion (privacidad tapa el lente; la sirena asusta)
FUNCIONES_QUE_PIDEN_CONFIRMACION = frozenset({"privacidad_on", "sirena_on"})

# verbos con los que se da una orden de estas (si la frase no empieza asi es una pregunta o un comentario, no una orden)
VERBOS = frozenset({
    "activar", "activa", "encender", "enciende", "prender", "prende", "apagar", "apaga", "desactivar", "desactiva", "quitar",
    "quita", "parar", "para", "detener", "deten", "poner", "pon", "centrar", "centra", "calibrar", "calibra", "seguir",
    "sigue", "rastrear", "rastrea", "patrullar", "patrulla", "voltear", "voltea", "invertir", "invierte", "marcar", "marca",
    "dejar", "deja", "silenciar", "silencia", "callar", "calla", "guardar", "guarda", "grabar", "graba", "memorizar",
    "memoriza", "fijar", "fija", "ir", "ve", "vete", "volver", "vuelve", "regresar", "regresa", "cambiar", "cambia",
    "preset", "inicio", "sirena", "luz", "privacidad", "vision", "contraluz", "microfono", "patrulla",
    "ver", "usar", "usa", "cerrar", "cierra", "tapar", "tapa", "mandar", "manda", "llevar", "lleva",
})
_NUMEROS = {"uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9}


def _con_digitos(texto: str) -> str:
    return " ".join(str(_NUMEROS.get(p, p)) for p in texto.split())


def interpretar(norma: str) -> tuple:
    """(funcion, numero_de_preset) o (None, None). `norma` es la frase normalizada (minusculas, sin tildes ni signos).
    funcion: preset_guardar | preset_ir | una clave de FUNCIONES_NUBE."""
    texto = f" {_con_digitos(norma)} "
    preset = re.search(r"preset\s*(\d+)", texto) or re.search(r"posicion\s*(\d+)", texto)
    if preset:
        numero = int(preset.group(1))
        if re.search(r"guarda|graba|memoriza|fija", texto):
            return "preset_guardar", numero
        return "preset_ir", numero
    apagar = re.search(r"apaga|quita|desactiva|para |parar|deten|sin |normal|deja de", texto)
    if re.search(r"vision|nocturn", texto):
        if re.search(r"color", texto):
            return "vision_color", None
        if re.search(r"infrarroj| ir |blanco y negro", texto):
            return "vision_ir", None
        return ("vision_off" if apagar else "vision_auto"), None
    if re.search(r"contraluz|wdr|rango dinamico", texto):
        return ("wdr_off" if apagar else "wdr_on"), None
    if re.search(r"luz indicadora|indicador|led", texto):
        return ("indicador_off" if apagar else "indicador_on"), None
    if re.search(r"microfono|audio", texto):
        return ("mic_off" if apagar else "mic_on"), None
    if re.search(r"(voltea|invierte|gira)r? (la )?imagen|imagen (volteada|invertida)", texto):
        return ("voltear_off" if apagar else "voltear_on"), None
    if re.search(r"marca|recuadro", texto) and re.search(r"persona|movimiento|recuadro", texto):
        return ("marcar_off" if apagar else "marcar_on"), None
    # «ronda» a secas es la vuelta por las zonas de Jarvis; la de la camara se pide con «patrulla»
    if re.search(r"patrulla|vigila sola", texto):
        return ("ronda_off" if apagar else "ronda_on"), None
    if re.search(r" (centrar|centra|calibra|calibrar) | al centro ", texto):
        return "centrar", None
    if " sirena " in texto:
        return ("sirena_off" if re.search(r"apaga|para|deten|silencia|quita|calla", texto) else "sirena_on"), None
    if re.search(r" (luz|foco|linterna) ", texto):
        return ("luz_off" if re.search(r"apaga|quita", texto) else "luz_on"), None
    if re.search(r"privacidad|tapar lente|cerrar camara", texto):
        return ("privacidad_off" if re.search(r"quita|desactiva|sin privacidad|apaga", texto) else "privacidad_on"), None
    if re.search(r"sigue|segui|rastrea|auto ?zoom", texto):
        return ("seguir_off" if re.search(r"deja|para|deten|no segui|quita|desactiva|apaga", texto) else "seguir_on"), None
    if re.search(r" (inicio|posicion inicial) ", texto):
        if re.search(r"guarda|graba|memoriza|fija", texto):
            return "preset_guardar", PRESET_INICIO
        return "preset_ir", PRESET_INICIO
    return None, None


def es_orden(tokens: list) -> bool:
    """La frase empieza con un verbo de orden (no es una pregunta ni un comentario)."""
    return bool(tokens) and tokens[0] in VERBOS


def nombre_de_accion(funcion: str) -> str:
    """La accion de Jarvis (con su nivel de riesgo) que corresponde a una funcion."""
    if funcion == "preset_guardar":
        return "preset_guardar"
    if funcion == "preset_ir":
        return "preset_ir"
    return "camara_funcion_alta" if funcion in FUNCIONES_QUE_PIDEN_CONFIRMACION else "camara_funcion"

