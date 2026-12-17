from unittest.mock import MagicMock

import pyodbc
import pytest

from app import config
from app.controllers import arranque_controller
from app.database import instalacion
from app.views.UI import dialogo_primer_admin

LOCAL, EXPRESS = "localhost", r"localhost\SQLEXPRESS"


class _Sql:
    """SQL Server falso: `servidores` = {nombre: tiene_la_base}; `tablas` = tablas que tiene la base."""

    def __init__(self, servidores, tablas=0, falla_en=None):
        self.servidores = dict(servidores)
        self.tablas = tablas
        self.falla_en = falla_en
        self.sentencias, self.confirmado, self.deshecho = [], False, False

    def conectar(self, cadena, autocommit=True, timeout=0):
        servidor = cadena.split("SERVER=")[1].split(";")[0]
        if servidor not in self.servidores:
            raise pyodbc.OperationalError("08001", "no responde")
        return _Conexion(self, servidor)


class _Conexion:
    def __init__(self, sql, servidor):
        self.sql, self.servidor = sql, servidor

    def cursor(self):
        return _Cursor(self)

    def commit(self):
        self.sql.confirmado = True

    def rollback(self):
        self.sql.deshecho = True

    def close(self):
        pass


class _Cursor:
    def __init__(self, conexion):
        self.sql, self.servidor, self._valor = conexion.sql, conexion.servidor, None

    def execute(self, sentencia, *params):
        sql = self.sql
        if sql.falla_en and sql.falla_en in sentencia:
            raise pyodbc.ProgrammingError("42000", "fallo simulado")
        sql.sentencias.append(sentencia)
        if "DB_ID" in sentencia:
            self._valor = 5 if sql.servidores[self.servidor] else None
        elif "sys.tables" in sentencia:
            self._valor = sql.tablas
        elif sentencia.startswith("CREATE DATABASE"):
            sql.servidores[self.servidor] = True
        return self

    def fetchval(self):
        return self._valor

    def nextset(self):
        return False


@pytest.fixture
def entorno(monkeypatch):
    """Conexion local de Windows, sin CAM_DB_SERVER, con la configuracion restaurada al terminar."""
    monkeypatch.delenv("CAM_DB_SERVER", raising=False)
    for nombre, valor in (("DB_USER", None), ("DB_SERVER", LOCAL), ("DB_NAME", "base_x"),
                          ("CONNECTION_STRING", config.CONNECTION_STRING)):
        monkeypatch.setattr(config, nombre, valor)

    def _con(**estado):
        sql = _Sql(**estado)
        monkeypatch.setattr(instalacion.pyodbc, "connect", sql.conectar)
        return sql

    return _con


def _creadas(sql):
    return [s for s in sql.sentencias if s.startswith("CREATE DATABASE")]


def test_usa_el_servidor_que_ya_tiene_la_base_aunque_otro_responda_antes(entorno):
    sql = entorno(servidores={LOCAL: False, EXPRESS: True}, tablas=15)

    instalacion.preparar()

    assert config.DB_SERVER == EXPRESS
    assert f"SERVER={EXPRESS};" in config.CONNECTION_STRING
    assert _creadas(sql) == []


def test_una_base_con_tablas_no_se_toca(entorno):
    sql = entorno(servidores={LOCAL: True}, tablas=15)

    instalacion.preparar()

    assert all(s.lstrip().startswith("SELECT") for s in sql.sentencias)


def test_sin_base_la_crea_y_la_llena_en_una_transaccion(entorno):
    sql = entorno(servidores={EXPRESS: False})

    instalacion.preparar()

    todo = "\n".join(sql.sentencias)
    assert _creadas(sql) == ["CREATE DATABASE [base_x]"]
    assert "CREATE TABLE cam.Usuarios" in todo and "cam.ZonaAlias" in todo
    assert "DROP DATABASE" not in todo and "bd_cam_seguridad" not in todo
    assert "INSERT INTO cam.Usuarios" not in todo          # ninguna clave conocida
    assert sql.confirmado and not sql.deshecho


def test_base_vacia_de_un_intento_anterior_se_completa(entorno):
    sql = entorno(servidores={LOCAL: True}, tablas=0)

    instalacion.preparar()

    assert _creadas(sql) == [] and sql.confirmado


def test_si_algo_falla_se_deshace_todo(entorno):
    sql = entorno(servidores={LOCAL: False}, falla_en="INSERT INTO cam.Zonas")

    with pytest.raises(pyodbc.Error):
        instalacion.preparar()

    assert sql.deshecho and not sql.confirmado


def test_sin_sql_server(entorno):
    entorno(servidores={})

    with pytest.raises(instalacion.SinServidor):
        instalacion.preparar()


def test_con_servidor_indicado_solo_se_prueba_ese(entorno, monkeypatch):
    entorno(servidores={LOCAL: True}, tablas=15)
    monkeypatch.setenv("CAM_DB_SERVER", "otro")

    with pytest.raises(instalacion.SinServidor):
        instalacion.preparar()


def test_con_usuario_de_red_no_se_crea_nada(entorno, monkeypatch):
    sql = entorno(servidores={})
    monkeypatch.setattr(config, "DB_USER", "cam_app")

    instalacion.preparar()

    assert sql.sentencias == []


def _dialogo(monkeypatch, clave, repetida, nombre="Ana", usuario="ana"):
    creado = MagicMock()
    monkeypatch.setattr(dialogo_primer_admin.usuario_model, "crear", creado)
    dialogo = dialogo_primer_admin.DialogoPrimerAdmin()
    for campo, texto in ((dialogo.txt_nombre, nombre), (dialogo.txt_usuario, usuario),
                         (dialogo.txt_clave, clave), (dialogo.txt_repetir, repetida)):
        campo.setText(texto)
    dialogo.btn_crear.click()
    return dialogo, creado


@pytest.mark.parametrize("datos, aviso", [
    (("corta1", "corta1"), "8"),
    (("clavelarga1", "clavelarga2"), "coinciden"),
    (("clavelarga1", "clavelarga1", " "), "Complete"),
])
def test_primer_administrador_rechaza_datos_invalidos(monkeypatch, datos, aviso):
    dialogo, creado = _dialogo(monkeypatch, *datos)

    creado.assert_not_called()
    assert aviso in dialogo.lbl_error.text()


def test_primer_administrador_se_crea(monkeypatch):
    dialogo, creado = _dialogo(monkeypatch, "clavelarga1", "clavelarga1")

    creado.assert_called_once_with("Ana", "ana", "clavelarga1", "Administrador")
    assert dialogo.result() == dialogo.DialogCode.Accepted


def _arranque(monkeypatch, usuarios=True, falla=None, respuesta_dialogo=True, reintentar=False):
    preparar = MagicMock(side_effect=falla)
    monkeypatch.setattr(arranque_controller.instalacion, "preparar", preparar)
    monkeypatch.setattr(arranque_controller.instalacion, "hay_usuarios", lambda: usuarios)
    dialogo = MagicMock()
    dialogo.return_value.exec.return_value = respuesta_dialogo
    monkeypatch.setattr(arranque_controller, "DialogoPrimerAdmin", dialogo)
    monkeypatch.setattr(arranque_controller, "_reintentar", MagicMock(side_effect=[reintentar, False]))
    return arranque_controller.preparar_arranque(None), preparar, dialogo


def test_arranque_con_usuarios_va_directo_al_login(monkeypatch):
    sigue, _, dialogo = _arranque(monkeypatch)

    assert sigue is True
    dialogo.assert_not_called()


def test_arranque_sin_usuarios_pide_el_administrador_y_cancelar_sale(monkeypatch):
    sigue, _, dialogo = _arranque(monkeypatch, usuarios=False, respuesta_dialogo=False)

    assert sigue is False
    dialogo.assert_called_once()


def test_arranque_sin_servidor_permite_reintentar_o_salir(monkeypatch):
    sigue, preparar, _ = _arranque(monkeypatch, falla=instalacion.SinServidor(), reintentar=True)

    assert sigue is False
    assert preparar.call_count == 2
