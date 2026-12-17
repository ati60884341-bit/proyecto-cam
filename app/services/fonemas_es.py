"""Texto en espanol -> fonemas (IPA) para las voces Piper, con reglas propias.

Existe para NO depender de espeak-ng (GPL): el espanol se escribe casi como se pronuncia, asi que unas pocas reglas
cubren lo importante (consonantes, diptongos, lenicion de b/d/g, acento). Los simbolos son los que las voces Piper
en espanol conocen. No pretende ser perfecto: numeros y abreviaturas raras pueden sonar distinto a espeak."""
import re

_VOCALES = "aeiou"
_ACENTUADAS = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u"}
_PUNTUACION = ",.;:!?-()"
# monosilabos que en la frase van sin acento (articulos, preposiciones, pronombres atonos...)
_ATONAS = frozenset("el la los las un una unos unas de del al en con por para que y o a e u se su sus mi mis tu tus "
                    "lo le les me te nos como ni sin si".split())
_TOKENS = re.compile(r"[a-záéíóúüñ]+|\d+|\s+|.")

_UNIDADES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once",
             "doce", "trece", "catorce", "quince", "dieciseis", "diecisiete", "dieciocho", "diecinueve", "veinte",
             "veintiuno", "veintidos", "veintitres", "veinticuatro", "veinticinco", "veintiseis", "veintisiete",
             "veintiocho", "veintinueve"]
_DECENAS = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
_CENTENAS = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos", "setecientos",
             "ochocientos", "novecientos"]
_CON_TILDE = {"dieciseis": "dieciséis", "veintidos": "veintidós", "veintitres": "veintitrés",
              "veintiseis": "veintiséis", "veintiun": "veintiún", "millon": "millón", "millones": "millones"}


def _menor_de_mil(n):
    if n < 30:
        return _UNIDADES[n]
    if n < 100:
        decena, unidad = divmod(n, 10)
        return _DECENAS[decena] + (f" y {_UNIDADES[unidad]}" if unidad else "")
    if n == 100:
        return "cien"
    centena, resto = divmod(n, 100)
    return _CENTENAS[centena] + (f" {_menor_de_mil(resto)}" if resto else "")


def numero_a_palabras(n, acentos=False):
    """0 a 999.999.999. `acentos=True` escribe 'veintidós', 'millón'... (para que el acento caiga bien al hablar)."""
    n = int(n)
    if n < 1000:
        texto = _menor_de_mil(n)
    elif n < 1_000_000:
        miles, resto = divmod(n, 1000)
        pref = "" if miles == 1 else _apocope(_menor_de_mil(miles)) + " "
        texto = f"{pref}mil" + (f" {_menor_de_mil(resto)}" if resto else "")
    else:
        millones, resto = divmod(n, 1_000_000)
        pref = "un millon" if millones == 1 else f"{_apocope(numero_a_palabras(millones))} millones"
        texto = pref + (f" {numero_a_palabras(resto)}" if resto else "")
    if acentos:
        texto = " ".join(_CON_TILDE.get(p, p) for p in texto.split())
    return texto


def _apocope(texto):
    """'veintiuno mil' -> 'veintiun mil'; 'uno millones' -> 'un millones'."""
    return re.sub(r"uno$", "un", texto)


def _a_letras(palabra):
    """Lista de (letra_base, acentuada). La dieresis (ü) queda como 'ü' para marcar que la u se pronuncia."""
    return [(_ACENTUADAS.get(c, c), c in _ACENTUADAS) for c in palabra]


def _consonantes_y_vocales(letras, variante):
    """Primer paso: consonantes ya en IPA y vocales como ('v', letra, acentuada)."""
    s = [c for c, _ in letras]
    acento = {i: a for i, (_, a) in enumerate(letras)}
    seseo = variante != "es"
    salida = []
    ultimo = None          # ultimo fonema emitido (para la lenicion de b/d/g y la r)

    def emitir(fonema):
        nonlocal ultimo
        salida.append(fonema)
        ultimo = fonema

    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        sig = s[i + 1] if i + 1 < n else ""
        sig2 = s[i + 2] if i + 2 < n else ""
        if c in _VOCALES:
            salida.append(("v", c, acento[i]))
            ultimo = "V"
        elif c == "ü":
            salida.append(("v", "u", False))
            ultimo = "V"
        elif c == "h":
            pass
        elif c == "c":
            if sig == "h":
                emitir("tʃ")
                i += 1
            elif sig in ("e", "i"):
                emitir("s" if seseo else "θ")
            else:
                emitir("k")
        elif c == "q":
            emitir("k")
            if sig == "u":
                i += 1
        elif c == "g" and sig in ("e", "i"):
            emitir("x")
        elif c == "g":
            emitir("ɡ" if ultimo in (None, "n", "ŋ") else "ɣ")
            if sig == "u" and sig2 in ("e", "i"):
                i += 1                       # 'gue', 'gui': la u no suena
        elif c == "j":
            emitir("x")
        elif c == "x":
            if ultimo is None:
                emitir("s")
            else:
                emitir("k")
                emitir("s")
        elif c == "y":
            if i == n - 1:
                salida.append(("v", "i", False))
                ultimo = "V"
            else:
                emitir("ʝ")
        elif c == "l":
            if sig == "l":
                emitir("ʝ" if seseo else "ʎ")
                i += 1
            else:
                emitir("l")
        elif c == "r":
            if sig == "r":
                emitir("r")
                i += 1
            elif ultimo in (None, "n", "l", "s"):
                emitir("r")
            else:
                emitir("ɾ")
        elif c == "n":
            sigue_velar = sig in ("g", "k", "q") or (sig == "c" and sig2 not in ("e", "i", "h"))
            emitir("ŋ" if sigue_velar and not (sig == "g" and sig2 in ("e", "i")) else "n")
        elif c == "ñ":
            emitir("ɲ")
        elif c == "z":
            emitir("s" if seseo else "θ")
        elif c in ("b", "v"):
            emitir("b" if ultimo in (None, "m", "n") else "β")
        elif c == "d":
            emitir("d" if ultimo in (None, "n", "l") else "ð")
        elif c in "pftmksw":
            emitir(c)
        i += 1
    return salida


def _grupos_de_vocales(items):
    """Segundo paso: cada racha de vocales se reparte en nucleos (diptongos con semivocal, hiatos).
    Devuelve (fonemas, posiciones de nucleos, nucleos acentuados)."""
    fonemas, nucleos, acentuados = [], [], []
    i = 0
    while i < len(items):
        if not isinstance(items[i], tuple):
            fonemas.append(items[i])
            i += 1
            continue
        racha = []
        while i < len(items) and isinstance(items[i], tuple):
            racha.append(items[i])
            i += 1
        grupos, pendientes = [], []
        for _, letra, acc in racha:
            if letra in "aeo" or acc:
                grupos.append({"pre": pendientes, "nuc": (letra, acc), "post": []})
                pendientes = []
            else:
                pendientes.append(letra)
        if pendientes:
            if grupos:
                grupos[-1]["post"] = pendientes
            else:
                grupos.append({"pre": pendientes[:-1], "nuc": (pendientes[-1], False), "post": []})
        for g in grupos:
            fonemas.extend("j" if v == "i" else "w" for v in g["pre"])
            nucleos.append(len(fonemas))
            acentuados.append(g["nuc"][1])
            fonemas.append(g["nuc"][0])
            fonemas.extend(g["post"])
    return fonemas, nucleos, acentuados


def _palabra(palabra, variante):
    letras = _a_letras(palabra)
    items = _consonantes_y_vocales(letras, variante)
    fonemas, nucleos, acentuados = _grupos_de_vocales(items)
    if not nucleos or palabra in _ATONAS:
        return "".join(fonemas)
    if any(acentuados):
        marcada = acentuados.index(True)
    elif len(nucleos) == 1:
        marcada = 0
    else:
        ultima = letras[-1][0]
        marcada = len(nucleos) - 1 if ultima not in "aeiouns" else len(nucleos) - 2
    fonemas.insert(nucleos[marcada], "ˈ")
    return "".join(fonemas)


def a_fonemas(texto, variante="mx"):
    """`variante`: 'mx' (latinoamericana: seseo, ll=ʝ) o 'es' (Espana: z/ce/ci=θ, ll=ʎ)."""
    partes = []
    for token in _TOKENS.findall(texto.lower()):
        if token[0].isalpha():
            partes.append(_palabra(token, variante))
        elif token.isdigit():
            partes.append(a_fonemas(numero_a_palabras(int(token), acentos=True), variante))
        elif token.isspace():
            partes.append(" ")
        elif token in _PUNTUACION:
            partes.append(token)
    return re.sub(r" +", " ", "".join(partes)).strip()
