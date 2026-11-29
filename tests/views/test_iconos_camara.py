"""Radar, Tarea 9: un icono propio (SVG embebido, sin recursos externos) por categoria de equipo."""
import itertools

import pytest
from PySide6.QtGui import QIcon

from app.deteccion.modelos import CATEGORIAS
from app.views.UI import iconos_camara


def imagen(icono, tamano=32):
    return icono.pixmap(tamano, tamano).toImage()


def test_hay_un_icono_para_cada_categoria_del_modelo():
    assert tuple(iconos_camara.CATEGORIAS_CON_ICONO) == CATEGORIAS


@pytest.mark.parametrize("categoria", CATEGORIAS)
def test_cada_categoria_da_un_icono_no_nulo_y_con_algo_dibujado(categoria):
    icono = iconos_camara.icono(categoria)

    assert isinstance(icono, QIcon) and not icono.isNull()
    img = imagen(icono)
    assert not img.isNull() and any(img.pixelColor(x, y).alpha() > 0 for x in range(32) for y in range(32))


def test_los_siete_iconos_son_distintos_entre_si():
    imagenes = {c: imagen(iconos_camara.icono(c)) for c in CATEGORIAS}

    for a, b in itertools.combinations(CATEGORIAS, 2):
        assert imagenes[a] != imagenes[b], (a, b)


@pytest.mark.parametrize("categoria", [None, "", "loquesea", 5, "PTZ"])
def test_una_categoria_rara_da_el_icono_de_desconocida(categoria):
    assert imagen(iconos_camara.icono(categoria)) == imagen(iconos_camara.icono("desconocida"))


def test_el_tamano_se_respeta():
    assert iconos_camara.icono("ptz", 48).pixmap(48, 48).width() == 48


def test_los_iconos_no_dependen_de_archivos_externos():
    import inspect

    fuente = inspect.getsource(iconos_camara)
    assert "http://" not in fuente.replace("http://www.w3.org/2000/svg", "") and ".png" not in fuente
