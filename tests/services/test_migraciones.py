from unittest.mock import MagicMock

import pyodbc
import pytest

from app.controllers import auth_controller
from app.database import migraciones

NUMEROS = ("12", "13", "14", "15", "16", "17")


class _Base:
    """Base de datos falsa: `faltan` son los scripts sin aplicar; `ejecutar` un script con exito lo quita."""

    def __init__(self, faltan=(), sin_permiso=()):
        self.faltan = set(faltan)
        self.sin_permiso = set(sin_permiso)
        self.aplicados = []
        self.lotes = []

    def query(self, sql, params=()):
        return [{f"s{n}": 0 if n in self.faltan else 1 for n in NUMEROS}]

    def ejecutar(self, nombre, lotes):
        numero = nombre[:2]
        if numero in self.sin_permiso:
            raise pyodbc.ProgrammingError("42000", "ALTER TABLE permission denied")
        self.aplicados.append(numero)
        self.lotes += lotes
        self.faltan.discard(numero)


def _con(monkeypatch, **estado):
    base = _Base(**estado)
    monkeypatch.setattr(migraciones, "query", base.query)
    monkeypatch.setattr(migraciones, "_ejecutar", base.ejecutar)
    return base


def test_base_al_dia_no_ejecuta_nada(monkeypatch):
    base = _con(monkeypatch)

    migraciones.aplicar_pendientes()

    assert base.aplicados == []


def test_aplica_solo_lo_que_falta_y_en_orden(monkeypatch):
    base = _con(monkeypatch, faltan={"17", "12", "14"})

    migraciones.aplicar_pendientes()

    assert base.aplicados == ["12", "14", "17"]


def test_los_scripts_no_cambian_de_base_ni_llevan_go(monkeypatch):
    base = _con(monkeypatch, faltan=set(NUMEROS))

    migraciones.aplicar_pendientes()

    assert base.aplicados == list(NUMEROS)
    for lote in base.lotes:
        lineas = [linea.strip().upper() for linea in lote.splitlines()]
        assert "GO" not in lineas
        assert not any(linea.startswith("USE ") for linea in lineas)
        assert "DROP DATABASE" not in lote.upper()


def test_sin_permiso_en_algo_necesario_explica_que_ejecutar(monkeypatch):
    _con(monkeypatch, faltan={"12", "17"}, sin_permiso={"12", "17"})

    with pytest.raises(RuntimeError) as error:
        migraciones.aplicar_pendientes()

    texto = str(error.value)
    assert "12_tipo_grabador.sql" in texto and "17_camaras_perfil.sql" in texto
    assert "permission denied" in texto
    # sin permisos no se ve si 13 y 14 faltan: al administrador se le piden todos (se pueden repetir)
    assert all(nombre in texto for nombre in migraciones.SCRIPTS)


def test_sin_permiso_solo_en_lo_opcional_deja_abrir(monkeypatch):
    _con(monkeypatch, faltan={"15", "16", "17"}, sin_permiso={"15", "16", "17"})

    migraciones.aplicar_pendientes()


def test_un_error_en_una_sentencia_posterior_del_lote_no_se_pierde(monkeypatch):
    conexion = MagicMock()
    cursor = conexion.__enter__.return_value.cursor.return_value
    cursor.nextset.side_effect = pyodbc.ProgrammingError("42000", "fallo en la segunda sentencia")
    monkeypatch.setattr(migraciones, "get_connection", lambda: conexion)

    with pytest.raises(pyodbc.Error):
        migraciones._ejecutar("12_x.sql", ["SELECT 1; SELECT 2;"])


def test_el_login_actualiza_la_base_antes_de_abrir_el_monitoreo(monkeypatch):
    orden = []
    monkeypatch.setattr(auth_controller.migraciones, "aplicar_pendientes", lambda: orden.append("base"))
    monkeypatch.setattr(auth_controller, "AppController", lambda usuario: orden.append("monitoreo") or MagicMock())
    controlador = MagicMock()

    auth_controller.AuthController._iniciar_sesion(controlador, {"IdUsuario": 1})

    assert orden == ["base", "monitoreo"]


def test_si_la_base_no_se_puede_actualizar_el_login_lo_dice(monkeypatch):
    def _falla():
        raise RuntimeError("ejecute db/12")

    monkeypatch.setattr(auth_controller.migraciones, "aplicar_pendientes", _falla)
    monkeypatch.setattr(auth_controller, "AppController", MagicMock())
    controlador = MagicMock()

    auth_controller.AuthController._iniciar_sesion(controlador, {"IdUsuario": 1})

    assert "ejecute db/12" in controlador.login_view.mostrar_error.call_args[0][0]
    auth_controller.AppController.assert_not_called()
