import pyodbc
import pytest

from app.models import comando_model

SQL_ANTERIOR = "INSERT INTO cam.ComandosVoz (IdUsuario, Comando, Resultado) VALUES (?, ?, ?)"


class RelojFalso:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture(autouse=True)
def olvidar_el_estado_del_modulo(monkeypatch):
    comando_model._sin_columnas_de_auditoria = None
    # por defecto la BD NO tiene las columnas (COL_LENGTH nulo): el respaldo es el comportamiento esperado
    monkeypatch.setattr(comando_model, "query", lambda sql, params=(): [{"Origen": None, "ConfirmadaPor": None}])
    monkeypatch.setattr(comando_model, "_reloj", RelojFalso())
    yield
    comando_model._sin_columnas_de_auditoria = None


@pytest.fixture
def ejecuciones(monkeypatch):
    llamadas = []
    monkeypatch.setattr(comando_model, "execute", lambda sql, params=(): llamadas.append((sql, params)))
    return llamadas


def test_sin_auditoria_inserta_las_tres_columnas_de_siempre(ejecuciones):
    comando_model.registrar(1, "acerca el patio", "ok")

    assert ejecuciones == [(SQL_ANTERIOR, (1, "acerca el patio", "ok"))]


def test_con_auditoria_inserta_origen_y_quien_confirmo(ejecuciones):
    comando_model.registrar(1, "c", "r", origen="voz", confirmada_por="directa")

    sql, params = ejecuciones[0]
    assert "Origen" in sql and "ConfirmadaPor" in sql
    assert params == (1, "c", "r", "voz", "directa")


def test_la_auditoria_puede_llevar_solo_uno_de_los_dos_datos(ejecuciones):
    comando_model.registrar(1, "c", "r", origen="texto")

    assert ejecuciones[0][1] == (1, "c", "r", "texto", None)


def test_trunca_comando_y_resultado_a_200_porque_son_NVARCHAR_200(ejecuciones):
    comando_model.registrar(1, "c" * 300, "r" * 250)

    _, params = ejecuciones[0]
    assert len(params[1]) == 200 and len(params[2]) == 200


def test_un_resultado_None_se_conserva(ejecuciones):
    comando_model.registrar(1, "c", None)

    assert ejecuciones[0][1] == (1, "c", None)


@pytest.mark.parametrize("campo, valor", [("origen", "x"), ("origen", "directa"), ("confirmada_por", "x"),
                                          ("confirmada_por", "")])
def test_un_valor_de_auditoria_invalido_no_llega_a_la_bd(ejecuciones, campo, valor):
    with pytest.raises(ValueError):
        comando_model.registrar(1, "c", "r", **{campo: valor})

    assert ejecuciones == []


@pytest.mark.parametrize("origen, confirmada_por", [("voz", "voz"), ("texto", "texto"), ("boton", "boton"),
                                                    ("voz", "directa"), (None, None)])
def test_los_valores_validos_de_auditoria(ejecuciones, origen, confirmada_por):
    comando_model.registrar(1, "c", "r", origen=origen, confirmada_por=confirmada_por)

    assert len(ejecuciones) == 1


def test_con_la_bd_sin_migrar_cae_al_insert_anterior_una_vez_y_lo_recuerda(monkeypatch):
    """Review Focus 3: solo el error de columna inexistente cae al INSERT anterior, y la app no insiste."""
    llamadas = []

    def execute(sql, params=()):
        llamadas.append(sql)
        if "Origen" in sql:
            raise pyodbc.ProgrammingError("42S22", "[42S22] Invalid column name 'Origen'.")

    monkeypatch.setattr(comando_model, "execute", execute)

    comando_model.registrar(1, "c", "r", origen="voz", confirmada_por="directa")
    assert [("Origen" in s) for s in llamadas] == [True, False]       # intento y respaldo
    assert llamadas[1] == SQL_ANTERIOR

    comando_model.registrar(1, "c2", "r2", origen="voz", confirmada_por="directa")
    assert [("Origen" in s) for s in llamadas] == [True, False, False]  # ya no lo intenta


def test_un_error_real_de_la_bd_no_se_oculta_ni_se_recuerda(monkeypatch):
    llamadas = []

    def execute(sql, params=()):
        llamadas.append(sql)
        raise pyodbc.IntegrityError("23000", "[23000] violacion de clave")

    monkeypatch.setattr(comando_model, "execute", execute)

    with pytest.raises(pyodbc.IntegrityError):
        comando_model.registrar(1, "c", "r", origen="voz")
    assert len(llamadas) == 1                              # no hubo respaldo
    assert comando_model._sin_columnas_de_auditoria is None  # y no se marco la BD como sin migrar


def test_un_error_de_columna_del_insert_anterior_tambien_se_propaga(monkeypatch):
    def execute(sql, params=()):
        raise pyodbc.ProgrammingError("42S22", "[42S22] Invalid column name 'Comando'.")

    monkeypatch.setattr(comando_model, "execute", execute)

    with pytest.raises(pyodbc.ProgrammingError):
        comando_model.registrar(1, "c", "r")   # sin auditoria: no hay respaldo posible


# ---------------- menores 1B: un 42S22 de otra causa no apaga la auditoria ----------------

def _execute_que_falla_con_origen(llamadas):
    def execute(sql, params=()):
        llamadas.append(sql)
        if "Origen" in sql:
            raise pyodbc.ProgrammingError("42S22", "[42S22] Invalid column name 'Otra'.")

    return execute


def test_un_42S22_con_las_columnas_presentes_es_un_error_real_y_no_apaga_la_auditoria(monkeypatch):
    llamadas = []
    monkeypatch.setattr(comando_model, "execute", _execute_que_falla_con_origen(llamadas))
    monkeypatch.setattr(comando_model, "query",
                        lambda sql, params=(): [{"Origen": 40, "ConfirmadaPor": 40}])      # COL_LENGTH: existen las dos

    with pytest.raises(pyodbc.ProgrammingError):
        comando_model.registrar(1, "c", "r", origen="voz")

    assert len(llamadas) == 1                                  # no hubo respaldo
    assert comando_model._sin_columnas_de_auditoria is None    # y la auditoria sigue activa para la proxima


def test_si_la_comprobacion_de_columnas_falla_se_propaga_el_error_original(monkeypatch):
    monkeypatch.setattr(comando_model, "execute", _execute_que_falla_con_origen([]))

    def query_roto(sql, params=()):
        raise pyodbc.OperationalError("08S01", "conexion perdida")

    monkeypatch.setattr(comando_model, "query", query_roto)

    with pytest.raises(pyodbc.ProgrammingError):
        comando_model.registrar(1, "c", "r", origen="voz")
    assert comando_model._sin_columnas_de_auditoria is None


def test_sin_las_columnas_se_reintenta_a_los_60_segundos_por_si_se_corrio_la_migracion(monkeypatch):
    llamadas = []
    monkeypatch.setattr(comando_model, "execute", _execute_que_falla_con_origen(llamadas))
    reloj = comando_model._reloj

    comando_model.registrar(1, "c", "r", origen="voz")
    comando_model.registrar(1, "c", "r", origen="voz")
    assert [("Origen" in s) for s in llamadas] == [True, False, False]       # recordado: no insiste

    reloj.t += 61
    comando_model.registrar(1, "c", "r", origen="voz")

    assert [("Origen" in s) for s in llamadas][3:] == [True, False]         # volvio a intentar (y cayo al respaldo)


def test_si_tras_la_migracion_el_reintento_funciona_la_auditoria_vuelve(monkeypatch):
    llamadas = []
    estado = {"migrada": False}

    def execute(sql, params=()):
        llamadas.append(sql)
        if "Origen" in sql and not estado["migrada"]:
            raise pyodbc.ProgrammingError("42S22", "[42S22] Invalid column name 'Origen'.")

    monkeypatch.setattr(comando_model, "execute", execute)
    comando_model.registrar(1, "c", "r", origen="voz")
    estado["migrada"] = True
    comando_model._reloj.t += 61

    comando_model.registrar(1, "c", "r", origen="voz")

    assert "Origen" in llamadas[-1] and comando_model._sin_columnas_de_auditoria is False


def test_si_solo_existe_una_de_las_dos_columnas_se_trata_como_sin_migrar(monkeypatch):
    """06_auditoria_comandos.sql agrega las columnas en lotes separados: con una sola, el INSERT nuevo falla siempre."""
    llamadas = []
    monkeypatch.setattr(comando_model, "execute", _execute_que_falla_con_origen(llamadas))
    monkeypatch.setattr(comando_model, "query", lambda sql, params=(): [{"Origen": 40, "ConfirmadaPor": None}])

    comando_model.registrar(1, "c", "r", origen="voz")

    assert [("Origen" in s) for s in llamadas] == [True, False]          # cayo al INSERT anterior y guardo la fila
    assert comando_model._sin_columnas_de_auditoria is True
