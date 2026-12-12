"""El registro de camaras debe usar el catalogo VIGENTE, no el de la primera vez que lo pidio (tras actualizar, sin reiniciar)."""
from app.services import registro_camaras_service as registro


class CatalogoFalso:
    def __init__(self, version):
        self.version = version


def test_el_catalogo_del_registro_sigue_al_vigente(monkeypatch):
    versiones = iter([1, 2])
    monkeypatch.setattr(registro, "cargar_catalogo", lambda: CatalogoFalso(next(versiones)))

    assert [registro._catalogo().version, registro._catalogo().version] == [1, 2]


def test_si_no_hay_catalogo_devuelve_none_sin_lanzar(monkeypatch):
    def falla():
        raise FileNotFoundError("sin catalogo")

    monkeypatch.setattr(registro, "cargar_catalogo", falla)

    assert registro._catalogo() is None
