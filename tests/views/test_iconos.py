from pathlib import Path

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from app.views.UI import iconos

QApplication.instance() or QApplication([])

NOMBRES = [
    "inicio", "dashboard", "mapa", "busqueda", "incidencias", "evidencias", "turnos", "radar", "camaras", "dvr",
    "telegram", "reportes", "manuales", "microfono", "copiar", "usuario", "campana", "salir", "jarvis", "buscar",
]
TURQUESA = QColor("#36d6c9")


def _alfas_y_colores(nombre, tamano=64):
    imagen = iconos.pixmap_icono(nombre, "#36d6c9", tamano).toImage()
    pixeles = [imagen.pixelColor(x, y) for x in range(tamano) for y in range(tamano)]
    return pixeles


@pytest.mark.parametrize("nombre", NOMBRES)
def test_cada_icono_se_dibuja_en_el_color_pedido_con_trazo_y_relleno_suave(nombre):
    pixeles = _alfas_y_colores(nombre)

    trazo = [p for p in pixeles if p.alpha() > 240]
    relleno = [p for p in pixeles if 30 < p.alpha() < 90]

    assert len(trazo) > 40, "no hay trazo"
    assert len(relleno) > 20, "no hay relleno translucido (estilo duotone)"
    assert all(abs(p.red() - TURQUESA.red()) <= 2 and abs(p.green() - TURQUESA.green()) <= 2 for p in trazo)


@pytest.mark.parametrize("tamano", [16, 19, 40])
def test_el_icono_respeta_el_tamano_pedido(tamano):
    assert iconos.pixmap_icono("camaras", "#ffffff", tamano).size().width() == tamano
    assert iconos.icono("camaras", "#ffffff", tamano).pixmap(tamano, tamano).height() == tamano


def test_un_nombre_desconocido_da_un_pixmap_vacio_sin_romper():
    pixmap = iconos.pixmap_icono("no_existe", "#ffffff", 20)
    assert all(pixmap.toImage().pixelColor(x, y).alpha() == 0 for x in range(20) for y in range(20))


def test_el_aviso_de_licencia_de_los_iconos_esta_en_el_repositorio():
    aviso = (Path(__file__).resolve().parents[2] / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    assert "Phosphor Icons" in aviso and "MIT License" in aviso and "Copyright (c) 2023 Phosphor Icons" in aviso
