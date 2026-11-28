from datetime import datetime, timedelta

import pytest

from app.controllers.evidencia_controller import EvidenciaController
from app.controllers.incidencia_controller import IncidenciaController
from app.views.evidencias_view import EvidenciasView
from app.views.incidencias_view import IncidenciasView
from conftest import RelojFalso

FILA_INC = {"IdIncidencia": 1, "Zona": "Patio", "Tipo": "Sabotaje", "Severidad": "Alta", "Descripcion": "x",
            "FechaHora": "2026-11-28 10:00:00", "Atendida": False}
FILA_EV = {"IdEvidencia": 1, "Zona": "Patio", "TipoArchivo": "Foto", "RutaArchivo": "f.jpg", "HashSHA256": "a" * 64,
           "FechaCaptura": "2026-11-28 10:00:00", "Usuario": None}


@pytest.fixture
def modelos(monkeypatch):
    llamadas = {"incidencias": [], "evidencias": []}
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [{"Nombre": "Ingreso"}, {"Nombre": "Patio"}])
    monkeypatch.setattr("app.models.incidencia_model.listar",
                        lambda **kw: llamadas["incidencias"].append(kw) or [FILA_INC, dict(FILA_INC, IdIncidencia=2)])
    monkeypatch.setattr("app.models.evidencia_model.listar",
                        lambda **kw: llamadas["evidencias"].append(kw) or [FILA_EV])
    return llamadas


def test_incidencias_aplicar_filtros_llama_al_modelo_con_lo_pedido(modelos):
    reloj = RelojFalso()
    vista = IncidenciasView()
    controlador = IncidenciaController(vista, ahora=reloj)
    modelos["incidencias"].clear()

    filas = controlador.aplicar_filtros(zona="Patio", tipo="Sabotaje", solo_sin_atender=True, minutos=60)

    assert filas == 2
    assert modelos["incidencias"] == [{"zona": "Patio", "tipo": "Sabotaje", "atendida": False,
                                       "desde": reloj.t - timedelta(minutes=60)}]
    assert vista.filtros() == {"zona": "Patio", "tipo": "Sabotaje", "solo_sin_atender": True, "minutos": 60}
    assert vista.tabla.rowCount() == 2


def test_incidencias_sin_filtros_llama_sin_ellos_y_recarga_con_los_vigentes(modelos):
    vista = IncidenciasView()
    controlador = IncidenciaController(vista)
    assert modelos["incidencias"] == [{}]                      # al construir: sin filtros
    modelos["incidencias"].clear()

    vista.combo_zona.setCurrentIndex(vista.combo_zona.findText("Patio"))     # cambio del usuario
    vista.refrescar_solicitado.emit()

    assert modelos["incidencias"] == [{"zona": "Patio"}, {"zona": "Patio"}]


def test_incidencias_seleccionar_ultima_deja_la_fila_0(modelos):
    vista = IncidenciasView()
    controlador = IncidenciaController(vista)

    controlador.aplicar_filtros(zona="Patio", seleccionar="ultima")

    assert vista.tabla.currentRow() == 0


def test_evidencias_aplicar_filtros_y_recargar(modelos):
    reloj = RelojFalso()
    vista = EvidenciasView()
    controlador = EvidenciaController(vista, {"Rol": "Operador", "IdUsuario": 1}, ahora=reloj)
    modelos["evidencias"].clear()

    filas = controlador.aplicar_filtros(zona="Patio", minutos=30, seleccionar="ultima")

    assert filas == 1 and vista.tabla.currentRow() == 0
    assert modelos["evidencias"] == [{"zona": "Patio", "desde": reloj.t - timedelta(minutes=30)}]
    modelos["evidencias"].clear()
    vista.refrescar_solicitado.emit()
    assert modelos["evidencias"] == [{"zona": "Patio", "desde": reloj.t - timedelta(minutes=30)}]


# ---------------- pendientes: zonas creadas durante la sesion ----------------

ZONAS_CON_COCINA = [{"Nombre": "Ingreso"}, {"Nombre": "Patio"}, {"Nombre": "Cocina"}]


def test_una_zona_creada_en_la_sesion_se_puede_filtrar_en_incidencias(modelos, monkeypatch):
    vista = IncidenciasView()
    controlador = IncidenciaController(vista)
    assert vista.combo_zona.findText("Cocina") == -1
    monkeypatch.setattr("app.models.zona_model.listar", lambda: ZONAS_CON_COCINA)
    modelos["incidencias"].clear()

    controlador.aplicar_filtros(zona="Cocina")

    assert vista.filtros()["zona"] == "Cocina"
    assert modelos["incidencias"] == [{"zona": "Cocina"}]


def test_una_zona_creada_en_la_sesion_se_puede_filtrar_en_evidencias(modelos, monkeypatch):
    vista = EvidenciasView()
    controlador = EvidenciaController(vista, {"Rol": "Operador", "IdUsuario": 1})
    monkeypatch.setattr("app.models.zona_model.listar", lambda: ZONAS_CON_COCINA)
    modelos["evidencias"].clear()

    controlador.aplicar_filtros(zona="Cocina")

    assert vista.filtros()["zona"] == "Cocina" and modelos["evidencias"] == [{"zona": "Cocina"}]


def test_el_boton_actualizar_trae_las_zonas_nuevas_y_conserva_el_filtro(modelos, monkeypatch):
    vista = IncidenciasView()
    controlador = IncidenciaController(vista)      # se guarda: sin referencia, Python lo recoge y se pierde la conexion
    vista.combo_zona.setCurrentIndex(vista.combo_zona.findText("Patio"))
    monkeypatch.setattr("app.models.zona_model.listar", lambda: ZONAS_CON_COCINA)

    vista.refrescar_solicitado.emit()

    assert vista.combo_zona.findText("Cocina") >= 0 and vista.filtros()["zona"] == "Patio"


def test_un_cambio_del_usuario_en_el_filtro_no_vuelve_a_pedir_las_zonas(modelos, monkeypatch):
    """Rehacer el combo mientras el usuario lo esta usando lo descolocaria."""
    vista = IncidenciasView()
    controlador = IncidenciaController(vista)
    pedidas = []
    monkeypatch.setattr("app.models.zona_model.listar", lambda: pedidas.append(1) or ZONAS_CON_COCINA)

    vista.combo_zona.setCurrentIndex(1)

    assert pedidas == []


def test_el_controlador_de_incidencias_guarda_las_filas_cargadas(modelos):
    vista = IncidenciasView()
    controlador = IncidenciaController(vista)

    assert [f["IdIncidencia"] for f in controlador.filas] == [1, 2]
    controlador.aplicar_filtros(zona="Patio")
    assert [f["IdIncidencia"] for f in controlador.filas] == [1, 2]
