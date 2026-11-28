"""Instrumento del CONJUNTO CIEGO: frases que escribe o dice el USUARIO sin conocer las reglas de Jarvis.

Por que existe: las frases de prueba del implementador (scripts/data/preguntas_conversacional.json) las redacto quien
conoce las reglas, asi que su cifra es optimista. Una cifra externa solo la puede dar quien NO las conoce: tu. Este
script recolecta esas frases, te deja etiquetar que esperabas y mide. **No se declara ninguna cifra con menos de 30
frases etiquetadas** (el reporte dice «pendiente»).

Uso (ver docs/resultados/instrucciones_conjunto_ciego.md):
    python scripts/conjunto_ciego.py recolectar [--voz]   # 10 situaciones x 3 formas; sin mirar el manual
    python scripts/conjunto_ciego.py etiquetar            # que esperabas para cada frase
    python scripts/conjunto_ciego.py medir                # cifras (o «pendiente»)
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROYECTO))

from app.services.asistente_herramientas import sin_tildes  # noqa: E402
from scripts import evaluar_asistente as ev  # noqa: E402

DATOS = RAIZ_PROYECTO / "scripts" / "data"
SIN_ETIQUETAR = DATOS / "ciego_sin_etiquetar.json"
ETIQUETADO = DATOS / "ciego_etiquetado.json"
REPORTE = RAIZ_PROYECTO / "docs" / "resultados" / "evaluacion_ciego.md"
CONJUNTOS_DEL_IMPLEMENTADOR = [DATOS / "preguntas_asistente.json", DATOS / "preguntas_asistente_prueba.json",
                               DATOS / "preguntas_conversacional.json"]
MINIMO_PARA_DECLARAR = 30
FORMAS_POR_SITUACION = 3

# Situaciones (lo que QUIERES lograr), nunca las frases ni las reglas: cada quien lo dice a su manera.
SITUACIONES = [
    "Quieres ver con más detalle lo que pasa en una de las cámaras.",
    "Quieres saber si pasó algo raro mientras no estabas mirando.",
    "Quieres dejar una foto como constancia de lo que ves ahora mismo.",
    "Terminaste de revisar una incidencia y quieres darla por resuelta.",
    "Quieres que el programa deje de hablar un rato, pero que siga mostrando todo.",
    "No sabes por dónde empezar y quieres que te diga qué conviene revisar.",
    "Quieres ver la lista de lo que todavía nadie ha atendido.",
    "Una cámara dejó de mostrar imagen y quieres que lo vuelva a intentar.",
    "Empieza o termina tu guardia y quieres registrarlo.",
    "Dudas de si una foto guardada fue modificada después.",
]


def _momento(ahora):
    """`ahora` puede ser un datetime o una funcion que lo da."""
    return ahora() if callable(ahora) else ahora


def _ahora_iso(ahora):
    return _momento(ahora).isoformat(timespec="seconds")


def _leer(ruta):
    ruta = Path(ruta)
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else []


def _guardar(ruta, datos):
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------- recolectar ----------------

def recolectar(pedir, ahora, salida=SIN_ETIQUETAR, situaciones=SITUACIONES, formas=FORMAS_POR_SITUACION):
    """Pide `formas` frases por situacion y las AGREGA a `salida`. `pedir(situacion, numero)` devuelve un str (escrito) o
    una lista de hipotesis (por voz); vacio = se salta. Devuelve cuantas frases guardo."""
    guardadas = _leer(salida)
    nuevas = 0
    for situacion in situaciones:
        for numero in range(formas):
            respuesta = pedir(situacion, numero)
            if isinstance(respuesta, str):
                texto, origen, hipotesis = respuesta.strip(), "texto", []
            else:
                hipotesis = [h for h in (respuesta or []) if h and h.strip()]
                texto, origen = (hipotesis[0].strip() if hipotesis else ""), "voz"
            if not texto:
                continue
            guardadas.append({"situacion": situacion, "texto": texto, "origen": origen, "hipotesis": hipotesis,
                              "fecha": _ahora_iso(ahora)})
            nuevas += 1
    _guardar(salida, guardadas)
    return nuevas


# ---------------- etiquetar ----------------

_DESTINOS_SIMPLES = {"no_entiende", "pendiente", "responde"}


def _parsear_etiqueta(texto):
    """'' / 's' / 'ok' -> None (lo que hizo Jarvis era lo esperado). 'no_entiende', 'pendiente', 'responde',
    'asistente[:herramienta]', 'comando[:accion[:zona]]' -> dict. Otra cosa -> ValueError."""
    t = texto.strip().lower()
    if t in ("", "s", "si", "sí", "ok", "correcto"):
        return None
    partes = t.split(":")
    if partes[0] in _DESTINOS_SIMPLES and len(partes) == 1:
        return {"destino": partes[0]}
    if partes[0] == "asistente" and len(partes) <= 2:
        return {"destino": "asistente", **({"herramienta": partes[1]} if len(partes) == 2 and partes[1] else {})}
    if partes[0] == "comando" and len(partes) <= 3:
        esperado = {"destino": "comando"}
        if len(partes) >= 2 and partes[1]:
            esperado["accion"] = partes[1]
        if len(partes) == 3 and partes[2]:
            esperado["zona"] = partes[2]
        return esperado
    raise ValueError(f"etiqueta no valida: {texto!r}")


def _coincide(obtenido, esperado):
    if obtenido.get("destino") != esperado.get("destino"):
        return False
    for clave in ("accion", "zona", "herramienta"):
        if clave in esperado and str(obtenido.get(clave) or "").lower() != str(esperado[clave]).lower():
            return False
    return True


def etiquetar(pedir, entrada=SIN_ETIQUETAR, salida=ETIQUETADO, zonas=ev.ZONAS_EVALUACION,
              ahora=lambda: ev.AHORA_EVALUACION, enrutar=None):
    """Para cada frase aun sin etiquetar: muestra que hizo Jarvis y pide la etiqueta (`pedir(item, obtenido)`); guarda
    despues de CADA frase (se puede cortar y seguir otro dia). Devuelve cuantas etiqueto ahora."""
    enrutar = enrutar or (lambda texto: ev.enrutar(texto, list(zonas), _momento(ahora)))
    hechas = _leer(salida)
    vistas = {(h["texto"], h["origen"]) for h in hechas}
    nuevas = 0
    for item in _leer(entrada):
        if (item["texto"], item["origen"]) in vistas:
            continue
        obtenido = enrutar(item["texto"])
        while True:
            try:
                esperado = _parsear_etiqueta(pedir(item, obtenido))
                break
            except ValueError:
                continue
        correcto = esperado is None or _coincide(obtenido, esperado)
        hechas.append({"situacion": item.get("situacion"), "texto": item["texto"], "origen": item["origen"],
                       "hipotesis": item.get("hipotesis", []), "fecha": item["fecha"], "obtenido": obtenido,
                       "esperado": dict(obtenido) if esperado is None else esperado, "correcto": bool(correcto)})
        _guardar(salida, hechas)
        nuevas += 1
    return nuevas


# ---------------- medir ----------------

def _describir(decision):
    """Una decision (lo obtenido o lo esperado) en una linea; tolera los campos que falten."""
    destino = decision.get("destino", "?")
    if destino == "comando":
        return f"comando: {decision.get('accion', '?')} ({decision.get('zona') or 'sin zona'})"
    if destino == "asistente":
        return f"asistente: {decision.get('herramienta', '?')}"
    return destino


def medir(etiquetado, reporte=REPORTE, ahora=datetime.now):
    """Cuenta ejecuciones correctas, erroneas (se ejecuto un comando que no era), no entendidas y otras discrepancias
    seguras. Con menos de MINIMO_PARA_DECLARAR frases NO declara cifra: el reporte dice «pendiente»."""
    total = len(etiquetado)
    fecha = _momento(ahora).strftime("%Y-%m-%d")
    if total < MINIMO_PARA_DECLARAR:
        resultado = {"pendiente": True, "total": total}
        lineas = ["# Evaluación con frases propias del usuario (conjunto ciego)", "", f"Fecha: {fecha}", "",
                  f"**Pendiente**: hay {total} frases etiquetadas y hacen falta al menos {MINIMO_PARA_DECLARAR} para "
                  "declarar una cifra. Hasta entonces **no se cita ninguna cifra externa**: las frases de prueba que "
                  "las redactó quien construyó el sistema no sustituyen a las tuyas.", "",
                  "Cómo aportarlas: `docs/resultados/instrucciones_conjunto_ciego.md`.", ""]
    else:
        correctas = [e for e in etiquetado if e["correcto"]]
        erroneas = [e for e in etiquetado if not e["correcto"] and e["obtenido"]["destino"] == "comando"]
        no_entendidas = [e for e in etiquetado if not e["correcto"] and e["obtenido"]["destino"] == "no_entiende"
                         and e["esperado"]["destino"] != "no_entiende"]
        otras = total - len(correctas) - len(erroneas) - len(no_entendidas)
        resultado = {"pendiente": False, "total": total, "correctas": len(correctas), "erroneas": len(erroneas),
                     "no_entendidas": len(no_entendidas), "otras": otras}
        pct = lambda n: f"{n}/{total} ({n / total:.0%})"          # noqa: E731
        lineas = ["# Evaluación con frases propias del usuario (conjunto ciego)", "", f"Fecha: {fecha}", "",
                  "> Las frases las escribió o dijo el usuario **sin conocer las reglas**, y él mismo etiquetó lo que "
                  "esperaba: es la única cifra externa. Aun así es una muestra pequeña de una sola persona.", "",
                  "| Resultado | Frases |", "|---|---|",
                  f"| Correctas (Jarvis hizo lo esperado) | {pct(len(correctas))} |",
                  f"| **Ejecuciones erróneas** (ejecutó un comando que no era; lo peor) | {pct(len(erroneas))} |",
                  f"| No entendidas (esperaba una acción y no la hizo) | {pct(len(no_entendidas))} |",
                  f"| Otras discrepancias seguras (p. ej. consulta en vez de confirmación) | {pct(otras)} |", ""]
        for titulo, filas in (("Ejecuciones erróneas", erroneas), ("No entendidas", no_entendidas)):
            lineas += [f"#### {titulo}", ""]
            if filas:
                lineas += ["| Frase | Esperaba | Jarvis hizo |", "|---|---|---|"]
                lineas += [f"| {e['texto']} | {_describir(e['esperado'])} | "
                           f"{_describir(e['obtenido'])} |" for e in filas]
            else:
                lineas.append("Ninguna.")
            lineas.append("")
    Path(reporte).write_text("\n".join(lineas), encoding="utf-8")
    return resultado


# ---------------- el conjunto ciego nunca se mezcla con el del implementador ----------------

def _clave(frase):
    return " ".join(re.sub(r"[¿?¡!,.;:()\"'«»]", " ", sin_tildes(str(frase).lower())).split())


def frases_repetidas(sin_etiquetar=SIN_ETIQUETAR, conjuntos=CONJUNTOS_DEL_IMPLEMENTADOR):
    """Frases del conjunto ciego que tambien estan, tal cual, en los del implementador (deberia dar lista vacia)."""
    del_implementador = set()
    for conjunto in conjuntos:
        for item in _leer(conjunto):
            for campo in ("texto", "pregunta"):
                if item.get(campo):
                    del_implementador.add(_clave(item[campo]))
    return [item["texto"] for item in _leer(sin_etiquetar) if _clave(item["texto"]) in del_implementador]


# ---------------- linea de comandos ----------------

def _pedir_por_consola(situacion, numero):
    if numero == 0:
        print(f"\nSituación: {situacion}")
    return input(f"  Forma {numero + 1} de decirlo (Enter para saltar): ")


def _pedir_por_voz(situacion, numero):                       # pragma: no cover  (necesita microfono e internet)
    import speech_recognition as sr

    if numero == 0:
        print(f"\nSituación: {situacion}")
    reconocedor = sr.Recognizer()
    with sr.Microphone() as fuente:
        input(f"  Forma {numero + 1}: pulsa Enter y habla (di «jarvis» como lo harías)...")
        grabacion = reconocedor.listen(fuente, timeout=10, phrase_time_limit=8)
    try:
        respuesta = reconocedor.recognize_google(grabacion, language="es-PE", show_all=True)
    except sr.UnknownValueError:
        return []
    return [a.get("transcript", "") for a in (respuesta or {}).get("alternative", [])] if respuesta else []


def _pedir_etiqueta(item, obtenido):                          # pragma: no cover  (interactivo)
    print(f"\nFrase: {item['texto']!r}\n  Jarvis hizo: {_describir(obtenido)}")
    return input("  ¿Era lo esperado? Enter = sí; o escribe lo que esperabas "
                 "(no_entiende | pendiente | responde | asistente[:herramienta] | comando[:accion[:zona]]): ")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    comando = argv[0] if argv else ""
    if comando == "recolectar":
        n = recolectar(_pedir_por_voz if "--voz" in argv else _pedir_por_consola, datetime.now)
        print(f"\nGuardé {n} frases en {SIN_ETIQUETAR}.")
    elif comando == "etiquetar":
        print(f"Etiqueté {etiquetar(_pedir_etiqueta)} frases nuevas (guardadas en {ETIQUETADO}).")
    elif comando == "medir":
        r = medir(_leer(ETIQUETADO))
        print("PENDIENTE" if r["pendiente"] else f"{r['correctas']}/{r['total']} correctas", f"— reporte: {REPORTE}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
