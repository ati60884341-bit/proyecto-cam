"""Registro de acciones de Jarvis, cada una con su NIVEL DE RIESGO (spec 5.2).

Todo lo que Jarvis puede hacer esta aqui y pasa por un unico despachador (nucleo.py). Las acciones
PROHIBIDAS por voz (panico, eliminar, quitar camaras, configuracion de Telegram, la deteccion de
gesto -que es el mecanismo del panico silencioso-, crear usuarios) NO existen en el registro:
`es_prohibida` las reconoce para responder 'eso se hace a mano', sin ejecutarlas ni nombrarlas."""
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional, Protocol, Union


class Riesgo(Enum):
    LEER = "leer"
    MOSTRAR = "mostrar"
    CAMARA = "camara"
    ESCRIBIR_BAJO = "escribir_bajo"
    ESCRIBIR_ALTO = "escribir_alto"
    EXTERNO = "externo"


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
    def estado_camaras(self) -> str: ...
    def estado_turno(self) -> str: ...
    def abrir_pantalla(self, pantalla: str, filtros: dict) -> str: ...
    def zonas_con_camara(self) -> list: ...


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


def _zoom(accion, verbo):
    return Accion(
        nombre=accion, riesgo=Riesgo.CAMARA, ranuras_obligatorias=("zona",),
        ejecutar=lambda e, r: e.zoom(r["zona"], accion),
        describir=lambda r: f"{verbo} {r.get('zona', '')}".strip(),
    )


REGISTRO = {
    "zoom_in": _zoom("zoom_in", "Acercar"),
    "zoom_out": _zoom("zoom_out", "Alejar"),
    "zoom_reset": _zoom("zoom_reset", "Restablecer el zoom de"),
    "mover": Accion(
        nombre="mover", riesgo=Riesgo.CAMARA, ranuras_obligatorias=("zona", "direccion"),
        ejecutar=lambda e, r: e.mover(r["zona"], r["direccion"]),
        describir=lambda r: f"Mover la camara de {r.get('zona', '')} hacia {r.get('direccion', '')}".strip(),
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
        ejecutar=lambda e, r: e.estado_camaras(),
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
    ({"crea", "crear", "agrega", "agregar", "anade", "registra"},
     {"usuario", "usuarios", "empleado", "empleados", "cuenta"}),
)


def es_prohibida(texto_normalizado: str) -> bool:
    tokens = _tokens(texto_normalizado)
    if not tokens:
        return False
    cabeza, resto = tokens[0], set(tokens[1:])
    for verbos, objetos, *excluye in _REGLAS_PROHIBIDAS:
        if cabeza in verbos and resto & objetos and not (excluye and resto & excluye[0]):
            return True
    return False
