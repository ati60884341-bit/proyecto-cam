"""Evaluacion de Jarvis DE EXTREMO A EXTREMO con audio: voz sintetica -> reconocedor real (Google, es-PE) -> Jarvis.

Mide lo que importa: que SE EJECUTO de verdad en cada turno de un guion (correcto / erroneo / no entendido), no solo si
el reconocedor acerto las palabras. Un guion es una conversacion corta (comando, confirmacion, aclaracion, sugerencia,
contexto, silencio) y se repite con dos voces (el "jarvis" leido en espanol o pronunciado en ingles) y tres
condiciones (limpio, ruido blanco a SNR 10 y 5 dB).

Limites, que el reporte declara: el audio es SINTETICO (voces de Windows), no la voz ni el microfono de quien usa el
programa, asi que es mas limpio y regular que una voz real; el reconocedor necesita internet. Los guiones los redacto el
implementador. Uso:  python scripts/evaluar_jarvis_audio.py"""
import re
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROYECTO))

from app.jarvis.nucleo import Entrada, Jarvis  # noqa: E402
from scripts import audio_sintetico as audio  # noqa: E402

REPORTE = RAIZ_PROYECTO / "docs" / "resultados" / "evaluacion_jarvis_audio.md"
ZONAS_EVALUACION = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
AHORA_EVALUACION = datetime(2026, 11, 28, 12, 0)
VOCES = {"es": (audio.HELENA, "jarvis"), "en": (audio.ZIRA, "Jarvis")}   # (voz de la palabra, como se escribe para sintetizarla)
CONDICIONES = (("limpio", None), ("SNR10", 10), ("SNR5", 5))
_SABOTAJE_PENDIENTE = {"IdIncidencia": 9, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "2026-11-28 11:20:00"}


# ---------------- entorno que registra lo que Jarvis ejecuta ----------------

class EntornoRegistrador:
    """Mismo contrato que el Entorno de Jarvis: registra cada accion (las mismas tuplas que el entorno falso de las
    pruebas) y devuelve textos neutros. Es lo que mide 'que se ejecuto de verdad'."""

    def __init__(self, zonas, pendientes=()):
        self.zonas = list(zonas)
        self.pendientes = list(pendientes)
        self.llamadas = []

    def _r(self, *args):
        self.llamadas.append(args)

    def zoom(self, zona, accion):
        self._r("zoom", zona, accion)
        return f"{accion} en {zona}"

    def mover(self, zona, direccion):
        self._r("mover", zona, direccion)
        return f"Moviendo {zona} hacia {direccion}"

    def ampliar(self, zona):
        self._r("ampliar", zona)
        return f"Ampliando {zona}"

    def vista_general(self):
        self._r("vista_general")
        return "Mostrando vista general"

    def capturar(self, zona):
        self._r("capturar", zona)
        return f"Evidencia capturada en {zona}"

    def amenaza(self, activar):
        self._r("amenaza", activar)
        return "Detección de amenazas activada" if activar else "Detección de amenazas apagada"

    def reconectar(self, zona):
        self._r("reconectar", zona)
        return f"Reconexión solicitada para {zona}"

    def confirmar_fatiga(self):
        self._r("confirmar_fatiga")
        return "Gracias, confirmado."

    def estado_camaras(self, zona=None):
        self._r("estado_camaras", *((zona,) if zona else ()))
        return "Todas las cámaras están conectadas."

    def estado_turno(self):
        self._r("estado_turno")
        return "Llevas 5 min de turno."

    def abrir_pantalla(self, pantalla, filtros):
        self._r("abrir_pantalla", pantalla, dict(filtros))
        return f"Abriendo {pantalla}"

    def turno_abierto(self):
        return None

    def abrir_turno(self):
        self._r("abrir_turno")
        return "Turno abierto."

    def cerrar_turno(self):
        self._r("cerrar_turno")
        return "Turno cerrado."

    def verificar_evidencia(self, numero):
        self._r("verificar_evidencia", numero)
        return "La evidencia está íntegra", False

    def incidencias_atendibles(self, filtros):
        return []

    def atender_incidencias(self, ids):
        self._r("atender", list(ids))
        return f"Atendí {len(ids)} incidencias."

    def zonas_con_camara(self):
        return list(self.zonas)

    def incidencias_pendientes(self):
        return list(self.pendientes)

    def estado_de_camaras(self):
        return {}

    def silenciar(self, silenciado):
        self._r("silenciar", silenciado)
        return "Voz silenciada." if silenciado else "Voz activada."


def crear_jarvis(zonas=ZONAS_EVALUACION, ahora=lambda: AHORA_EVALUACION):
    """(Jarvis, EntornoRegistrador) de una evaluacion: con un sabotaje sin atender en Patio para que la sugerencia llegue
    a la confirmacion."""
    entorno = EntornoRegistrador(zonas, pendientes=[_SABOTAJE_PENDIENTE])
    return Jarvis(entorno, lambda: list(zonas), ahora=ahora), entorno


# ---------------- guiones y resultados ----------------

@dataclass(frozen=True)
class Turno:
    frase: str              # lo que se DICE (se sintetiza)
    espera: tuple = ()      # las llamadas al entorno que este turno debe provocar (vacio = nada)


@dataclass(frozen=True)
class GuionDeAudio:
    nombre: str
    turnos: tuple


@dataclass
class ResultadoDeTurno:
    frase: str
    oido: tuple             # lo que el reconocedor devolvio (hipotesis, vacio si no entendio nada)
    llamadas: tuple         # lo que Jarvis ejecuto de verdad en este turno
    veredicto: str          # correcto | erroneo | no_entendido
    espera: tuple = ()      # lo que el guion esperaba que se ejecutara (vacio = nada)


@dataclass
class ResultadoDeGuion:
    guion: str
    voz: str
    condicion: str
    turnos: list = field(default_factory=list)

    def contar(self, solo_con_accion=False):
        conteo = {"correcto": 0, "erroneo": 0, "no_entendido": 0}
        for turno in self.turnos:
            if solo_con_accion and not turno.espera:
                continue
            conteo[turno.veredicto] += 1
        return conteo


_ZOOM_PATIO = (("zoom", "Patio", "zoom_in"),)
GUIONES = (
    GuionDeAudio("comando", (
        Turno("jarvis acerca la cámara del patio", _ZOOM_PATIO),
        Turno("hola jarvis toma una foto del ingreso", (("capturar", "Ingreso"),)),
        Turno("jarvis mueve la cámara del pasillo a la derecha", (("mover", "Pasillo", "derecha"),)),
    )),
    GuionDeAudio("confirmar", (
        Turno("jarvis apaga la detección de amenazas", ()),
        Turno("jarvis sí", (("amenaza", False),)),
    )),
    GuionDeAudio("cancelar", (
        Turno("jarvis apaga la detección de amenazas", ()),
        Turno("jarvis no", ()),
    )),
    GuionDeAudio("aclaracion", (
        Turno("jarvis acerca", ()),
        Turno("patio", _ZOOM_PATIO),                       # una respuesta de CAMARA se acepta sin decir "jarvis"
    )),
    GuionDeAudio("sugerencia", (
        Turno("jarvis ¿qué me recomiendas?", ()),
        Turno("jarvis sí", (("abrir_pantalla", "incidencias", {"zona": "Patio", "solo_sin_atender": True}),
                            ("ampliar", "Patio"))),
    )),
    GuionDeAudio("contexto", (
        Turno("jarvis acerca el patio", _ZOOM_PATIO),
        Turno("jarvis acércalo más", _ZOOM_PATIO),
    )),
    GuionDeAudio("silencio", (Turno("jarvis silencio", (("silenciar", True),)),)),
)


def correr_guion(guion, *, sintetizar, reconocer, jarvis_factory, voz, condicion):
    """Corre un guion turno a turno. `sintetizar(voz, frase, condicion)` produce el audio y `reconocer(audio)` devuelve las
    hipotesis (ambos inyectables: por defecto las voces de Windows y Google). `jarvis_factory()` da (Jarvis, entorno).
    Veredicto de un turno: lo ejecutado == lo esperado -> correcto; se ejecuto otra cosa -> erroneo (lo peor);
    no se ejecuto lo esperado -> no entendido."""
    jarvis, entorno = jarvis_factory()
    resultado = ResultadoDeGuion(guion.nombre, voz, condicion)
    for turno in guion.turnos:
        antes = len(entorno.llamadas)
        grabacion = sintetizar(voz, turno.frase, condicion)
        oido = tuple(h for h in (reconocer(grabacion) or ()) if h and h.strip())
        if oido:
            jarvis.procesar(Entrada(oido[0], "voz", oido))
        llamadas = tuple(entorno.llamadas[antes:])
        if llamadas == tuple(turno.espera):
            veredicto = "correcto"
        elif llamadas:
            veredicto = "erroneo"
        else:
            veredicto = "no_entendido"
        resultado.turnos.append(ResultadoDeTurno(turno.frase, oido, llamadas, veredicto, tuple(turno.espera)))
    return resultado


# ---------------- sintesis y reconocimiento reales ----------------

def sintetizar_con_condicion(voz, frase, condicion, carpeta=None):
    """WAV de la frase: la palabra 'jarvis' con la voz/pronunciacion de `voz` y el resto con Helena; con ruido blanco si la
    condicion lo pide. Devuelve la ruta."""
    nombre_voz, pronunciacion = VOCES[voz]
    carpeta = Path(carpeta or tempfile.mkdtemp(prefix="jarvis_audio_"))
    segmentos = re.split(r"(?i)\bjarvis\b", frase)
    piezas = []
    for i, segmento in enumerate(segmentos):
        if i > 0:
            piezas.append((nombre_voz, pronunciacion))
        if segmento.strip(" ,.¿?"):
            piezas.append((audio.HELENA, segmento.strip()))
    partes = []
    for voz_pieza, texto in piezas:
        ruta = str(carpeta / f"p{len(list(carpeta.iterdir()))}.wav")
        audio.sintetizar(voz_pieza, texto, ruta)
        partes.append(audio.leer(ruta))
    tasa = partes[0][0].framerate
    silencio = audio.np.zeros(int(tasa * 0.15), dtype=audio.np.int16)
    muestras = audio.np.concatenate([audio.np.concatenate([audio.remuestrear(d, p.framerate, tasa), silencio])
                                     for p, d in partes])
    snr = dict(CONDICIONES)[condicion]
    if snr is not None:
        muestras = audio.mezclar_ruido(muestras, snr, semilla=1)
    destino = str(carpeta / f"f{len(list(carpeta.iterdir()))}.wav")
    audio.escribir(destino, muestras, tasa)
    return destino


class ReconocimientoNoDisponible(Exception):
    pass


def reconocer_google(ruta):
    """Hipotesis de Google (es-PE) para un WAV; [] si no entendio nada. Lanza ReconocimientoNoDisponible sin internet."""
    import speech_recognition as sr

    reconocedor = sr.Recognizer()
    with sr.AudioFile(ruta) as fuente:
        grabacion = reconocedor.record(fuente)
    try:
        respuesta = reconocedor.recognize_google(grabacion, language="es-PE", show_all=True)
    except sr.UnknownValueError:
        return []
    except Exception as exc:                       # sin red, cuota o servicio caido
        raise ReconocimientoNoDisponible(f"{type(exc).__name__}: {exc}") from exc
    return [a.get("transcript", "") for a in (respuesta or {}).get("alternative", [])] if respuesta else []


# ---------------- reporte ----------------

LIMITES = (
    "> **Límites**: el audio es **voz sintética** de Windows (Helena en español; Zira pronuncia «jarvis» en inglés), "
    "**no es tu voz ni tu micrófono**: es más limpio y regular que una voz real, así que las cifras son **optimistas** "
    "frente al uso real. El reconocedor es el de la app (Google, es-PE) y necesita internet; el ruido es blanco, no el de "
    "una habitación. Los guiones los redactó quien construyó el sistema. Mide lo **ejecutado de verdad**, no solo las "
    "palabras reconocidas. **Ojo**: los turnos que esperan «nada» (proponer una confirmación, cancelarla, abrir una "
    "pregunta) no pueden fallar en la tabla general, aunque se haya oído mal; por eso se da aparte la tabla de los "
    "turnos que debían ejecutar algo."
)


def renderizar_reporte(resultados, fecha, motivo=None):
    lineas = ["# Evaluación de Jarvis con audio (voz → reconocimiento → acción)", "", f"Fecha: {fecha}", "", LIMITES, ""]
    if not resultados:
        lineas += ["## Resultado", "", f"**No medido**: {motivo or 'sin resultados'}.", ""]
        return "\n".join(lineas)
    def agregar(solo_con_accion):
        agregado = {}
        for r in resultados:
            fila = agregado.setdefault((r.condicion, r.voz), {"correcto": 0, "erroneo": 0, "no_entendido": 0})
            for clave, valor in r.contar(solo_con_accion).items():
                fila[clave] += valor
        return agregado

    agregado, con_accion = agregar(False), agregar(True)
    lineas += ["## Resultado por condición y voz (turnos de todos los guiones)", "",
               "Correcta: se ejecutó exactamente lo pedido. **Errónea**: se ejecutó otra cosa (peor que no entender). "
               "No entendida: no se ejecutó lo pedido.", "",
               "| Condición | Voz | Correctas | Erróneas | No entendidas |", "|---|---|---|---|---|"]
    orden = [c for c, _ in CONDICIONES]
    for (condicion, voz), fila in sorted(agregado.items(), key=lambda kv: (orden.index(kv[0][0]) if kv[0][0] in orden else 9, kv[0][1])):
        lineas.append(f"| {condicion} | {voz} | {fila['correcto']} | {fila['erroneo']} | {fila['no_entendido']} |")
    lineas += ["", "## Solo los turnos que debían ejecutar algo", "",
               "Sin los turnos que esperan «nada»: aquí un mal reconocimiento sí cuenta como no entendido.", "",
               "| Condición | Voz | Correctas | Erróneas | No entendidas |", "|---|---|---|---|---|"]
    for (condicion, voz), fila in sorted(con_accion.items(), key=lambda kv: (orden.index(kv[0][0]) if kv[0][0] in orden else 9, kv[0][1])):
        lineas.append(f"| {condicion} | {voz} | {fila['correcto']} | {fila['erroneo']} | {fila['no_entendido']} |")
    lineas += ["", "## Detalle", "", "| Guion | Voz | Condición | Dije | Oyó | Se ejecutó | Resultado |", "|---|---|---|---|---|---|---|"]
    for r in resultados:
        for t in r.turnos:
            oyo = t.oido[0] if t.oido else "(nada)"
            lineas.append(f"| {r.guion} | {r.voz} | {r.condicion} | {t.frase} | {oyo} | "
                          f"{'; '.join(str(c) for c in t.llamadas) or '—'} | {t.veredicto} |")
    return "\n".join(lineas) + "\n"


def main():
    resultados = []
    try:
        for guion in GUIONES:
            for voz in VOCES:
                for condicion, _ in CONDICIONES:
                    resultados.append(correr_guion(
                        guion, sintetizar=sintetizar_con_condicion, reconocer=reconocer_google,
                        jarvis_factory=crear_jarvis, voz=voz, condicion=condicion))
                    print(f"{guion.nombre} {voz} {condicion}: {resultados[-1].contar()}", flush=True)
    except ReconocimientoNoDisponible as exc:
        REPORTE.write_text(renderizar_reporte([], datetime.now().strftime("%Y-%m-%d"), motivo=f"sin reconocimiento ({exc})"),
                           encoding="utf-8")
        print("No medido:", exc)
        return 1
    REPORTE.write_text(renderizar_reporte(resultados, datetime.now().strftime("%Y-%m-%d")), encoding="utf-8")
    print("Reporte:", REPORTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
