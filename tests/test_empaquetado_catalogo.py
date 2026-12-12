"""El instalador debe llevar el catalogo incluido y la clave publica del catalogo, y las dependencias deben estar declaradas.
Antes de la Fase 2B, CAM.spec no incluia el catalogo: en el .exe el radar no habria encontrado sus datos."""
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def leer(nombre):
    with open(os.path.join(RAIZ, nombre), encoding="utf-8") as f:
        return f.read()


def test_el_instalador_incluye_el_catalogo_y_la_clave_publica_en_su_carpeta_de_datos():
    spec = leer("CAM.spec")

    for archivo in ("catalogo_huellas.json", "clave_publica_catalogo.txt"):
        assert f'("app/deteccion/datos/{archivo}", "app/deteccion/datos")' in spec, archivo
        assert os.path.exists(os.path.join(RAIZ, "app", "deteccion", "datos", archivo)), archivo


def test_cryptography_esta_en_los_requisitos():
    assert "cryptography" in leer("requirements.txt").split()
