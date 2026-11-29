"""Iconos del radar: un SVG propio (embebido como texto, sin archivos externos) por categoria de equipo.

Cada categoria tiene una silueta distinta para reconocerla de un vistazo: camara fija, domo PTZ, camara por confirmar, NVR,
DVR, canal de un DVR y desconocido."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_CLARO = "#e8eef7"
_ENVOLTURA = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{}</svg>'

_FORMAS = {
    # camara tipo bala: cuerpo, lente y soporte
    "fija": (f'<rect x="6" y="20" width="38" height="22" rx="4" fill="#3a7bd5"/>'
             f'<circle cx="46" cy="31" r="10" fill="#1d3f73" stroke="{_CLARO}" stroke-width="3"/>'
             '<rect x="22" y="42" width="7" height="14" fill="#7f8da3"/>'),
    # domo PTZ: media esfera, base y flechas de giro
    "ptz": (f'<path d="M10 40 A22 22 0 0 1 54 40 Z" fill="#d58a3a"/><rect x="8" y="40" width="48" height="7" fill="#7f8da3"/>'
            f'<circle cx="32" cy="33" r="7" fill="#1d3f73" stroke="{_CLARO}" stroke-width="2"/>'
            f'<path d="M32 4 L39 13 H25Z M32 60 L25 51 H39Z M4 32 L13 25 V39Z M60 32 L51 25 V39Z" fill="{_CLARO}"/>'),
    # camara cuyo tipo aun no se confirma: cuerpo con una marca de interrogacion
    "camara": (f'<rect x="6" y="14" width="40" height="26" rx="4" fill="#4aa3a3"/>'
               f'<circle cx="46" cy="27" r="9" fill="#1f5c5c" stroke="{_CLARO}" stroke-width="3"/>'
               f'<path d="M20 52 q0 -6 6 -6 q6 0 6 5 q0 3 -4 5" fill="none" stroke="{_CLARO}" stroke-width="3"/>'
               f'<circle cx="28" cy="60" r="2" fill="{_CLARO}"/>'),
    # NVR: caja con ranuras de disco horizontales
    "nvr": (f'<rect x="4" y="16" width="56" height="32" rx="3" fill="#2f9e6b"/>'
            f'<rect x="10" y="22" width="30" height="4" fill="{_CLARO}"/><rect x="10" y="30" width="30" height="4" fill="{_CLARO}"/>'
            f'<rect x="10" y="38" width="30" height="4" fill="{_CLARO}"/><circle cx="50" cy="32" r="5" fill="{_CLARO}"/>'),
    # DVR: caja con conectores coaxiales (las camaras analogicas)
    "dvr": (f'<rect x="4" y="18" width="56" height="28" rx="3" fill="#9b59b6"/>'
            f'<circle cx="14" cy="32" r="5" fill="none" stroke="{_CLARO}" stroke-width="3"/>'
            f'<circle cx="30" cy="32" r="5" fill="none" stroke="{_CLARO}" stroke-width="3"/>'
            f'<circle cx="46" cy="32" r="5" fill="none" stroke="{_CLARO}" stroke-width="3"/>'
            f'<rect x="10" y="48" width="44" height="4" fill="#7f8da3"/>'),
    # canal de un DVR/NVR: una ficha con una camara pequena y una pestana numerada
    "canal_dvr": (f'<rect x="8" y="12" width="48" height="40" rx="3" fill="none" stroke="#d5a33a" stroke-width="4"/>'
                  '<rect x="8" y="12" width="14" height="10" fill="#d5a33a"/>'
                  f'<rect x="18" y="28" width="22" height="14" rx="2" fill="#d5a33a"/><circle cx="44" cy="35" r="6" fill="{_CLARO}"/>'),
    "desconocida": (f'<circle cx="32" cy="32" r="24" fill="#5b6575"/>'
                    f'<path d="M23 26 a9 9 0 1 1 13 8 c-3 2 -4 4 -4 8" fill="none" stroke="{_CLARO}" stroke-width="5"/>'
                    f'<circle cx="32" cy="50" r="3.5" fill="{_CLARO}"/>'),
}

CATEGORIAS_CON_ICONO = tuple(_FORMAS)          # mismo orden que modelos.CATEGORIAS (lo comprueba un test)
_CACHE: dict = {}


def icono(categoria, tamano: int = 32) -> QIcon:
    """El icono de la categoria (la de `desconocida` si no se reconoce)."""
    clave = categoria if isinstance(categoria, str) and categoria in _FORMAS else "desconocida"
    if (clave, tamano) not in _CACHE:
        render = QSvgRenderer(QByteArray(_ENVOLTURA.format(_FORMAS[clave]).encode("utf-8")))
        pixmap = QPixmap(tamano, tamano)
        pixmap.fill(Qt.GlobalColor.transparent)
        pintor = QPainter(pixmap)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        render.render(pintor)
        pintor.end()
        _CACHE[(clave, tamano)] = QIcon(pixmap)
    return _CACHE[(clave, tamano)]
