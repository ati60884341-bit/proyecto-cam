"""Radar, Tarea 8: camara_model con las columnas del perfil (script 08) y su caida a la consulta anterior."""
import pytest

from app.models import camara_model


@pytest.fixture
def bd(monkeypatch):
    estado = {"consultas": [], "ejecuciones": [], "falla_primera": None, "filas": [{"IdCamara": 1}]}

    def query(sql, params=()):
        estado["consultas"].append((sql, params))
        if estado["falla_primera"] and len(estado["consultas"]) == 1:
            raise estado["falla_primera"]
        return list(estado["filas"])

    def execute(sql, params=(), return_id=False):
        estado["ejecuciones"].append((sql, params, return_id))
        return 77

    monkeypatch.setattr(camara_model, "query", query)
    monkeypatch.setattr(camara_model, "execute", execute)
    return estado


def test_listar_pide_las_columnas_del_perfil(bd):
    filas = camara_model.listar()

    sql = bd["consultas"][0][0]
    assert [f["IdCamara"] for f in filas] == [1] and len(bd["consultas"]) == 1
    for columna in ("c.Modelo", "c.Ip", "c.Mac", "c.Categoria", "c.Firmware", "c.Acceso", "c.Capacidades",
                    "c.IdEquipoPadre", "c.Canal"):
        assert columna in sql
    assert "Estado = N'Activa'" in sql


def test_listar_con_inactivas_no_filtra_el_estado(bd):
    camara_model.listar(incluir_inactivas=True)

    assert "Activa" not in bd["consultas"][0][0]


def test_una_bd_sin_el_script_08_cae_a_la_consulta_anterior(bd):
    bd["falla_primera"] = Exception("('42S22', \"[42S22] Invalid column name 'Modelo'. (207)\")")

    filas = camara_model.listar()

    assert [f["IdCamara"] for f in filas] == [1] and len(bd["consultas"]) == 2
    assert "c.Modelo" not in bd["consultas"][1][0] and "c.UrlConexion" in bd["consultas"][1][0]


def test_otro_error_de_la_bd_se_propaga(bd):
    bd["falla_primera"] = RuntimeError("sin conexion")

    with pytest.raises(RuntimeError):
        camara_model.listar()


def test_crear_detectada_inserta_todo_y_devuelve_el_id(bd):
    nuevo = camara_model.crear_detectada(3, "Cam Patio", "Imou", "IPC-K22", "192.168.1.30", "AA:BB:CC:00:11:22", "ptz",
                                         "completo", "rtsp://a:b@192.168.1.30:554/x", '{"ptz": true}', firmware="V1",
                                         id_equipo_padre=9, canal=2)

    sql, params, return_id = bd["ejecuciones"][0]
    assert nuevo == 77 and return_id is True and "INSERT INTO cam.Camaras" in sql and "OUTPUT INSERTED.IdCamara" in sql
    assert params == (3, "Cam Patio", "Imou", "RTSP", "rtsp://a:b@192.168.1.30:554/x", "IPC-K22", "192.168.1.30",
                      "AA:BB:CC:00:11:22", "ptz", "V1", "completo", '{"ptz": true}', 9, 2)


def test_crear_detectada_sin_url_guarda_null(bd):
    camara_model.crear_detectada(3, "Cam", "Tapo", None, "192.168.1.30", None, "camara", "sin_credenciales", None, None)

    assert bd["ejecuciones"][0][1][4] is None


def test_actualizar_perfil_actualiza_por_id(bd):
    camara_model.actualizar_perfil(5, "rtsp://a:b@h/x", "C210", "V2", "fija", '{"ptz": false}', "completo")

    sql, params, _ = bd["ejecuciones"][0]
    assert "UPDATE cam.Camaras" in sql and "IdCamara = ?" in sql
    assert params == ("rtsp://a:b@h/x", "C210", "V2", "fija", '{"ptz": false}', "completo", 5)
