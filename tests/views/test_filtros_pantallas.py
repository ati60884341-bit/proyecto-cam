import pytest

from app.views.evidencias_view import EvidenciasView
from app.views.incidencias_view import IncidenciasView

ZONAS = ["Ingreso", "Patio"]


def _incidencia(i, zona="Patio", tipo="Sabotaje"):
    return {"IdIncidencia": i, "Zona": zona, "Tipo": tipo, "Severidad": "Alta", "Descripcion": "x",
            "FechaHora": "2026-11-28 10:00:00", "Atendida": False}


def _evidencia(i, zona="Patio"):
    return {"IdEvidencia": i, "Zona": zona, "TipoArchivo": "Foto", "RutaArchivo": f"f{i}.jpg", "HashSHA256": "a" * 64,
            "FechaCaptura": "2026-11-28 10:00:00", "Usuario": None}


@pytest.fixture
def vista():
    v = IncidenciasView()
    v.set_zonas(ZONAS)
    return v


def test_por_defecto_no_hay_filtros(vista):
    assert vista.filtros() == {"zona": None, "tipo": None, "solo_sin_atender": False, "minutos": None}
    assert vista.combo_zona.itemText(0) == "Todas" and vista.combo_zona.count() == 3


def test_set_filtros_deja_los_widgets_y_no_emite(vista):
    emitidas = []
    vista.filtros_cambiados.connect(lambda: emitidas.append(1))

    vista.set_filtros(zona="Patio", tipo="Sabotaje", solo_sin_atender=True, minutos=60)

    assert vista.filtros() == {"zona": "Patio", "tipo": "Sabotaje", "solo_sin_atender": True, "minutos": 60}
    assert emitidas == []
    vista.set_filtros()
    assert vista.filtros() == {"zona": None, "tipo": None, "solo_sin_atender": False, "minutos": None}
    assert vista.spin_minutos.value() == 0


def test_un_cambio_del_usuario_emite_una_vez(vista):
    emitidas = []
    vista.filtros_cambiados.connect(lambda: emitidas.append(1))

    vista.combo_zona.setCurrentIndex(2)
    vista.chk_sin_atender.setChecked(True)

    assert emitidas == [1, 1]


def test_set_zonas_conserva_la_seleccion(vista):
    vista.set_filtros(zona="Patio")

    vista.set_zonas(["Ingreso", "Patio", "Pasillo"])

    assert vista.filtros()["zona"] == "Patio"


def test_seleccionar_filas(vista):
    vista.cargar([_incidencia(7), _incidencia(8), _incidencia(9)])

    assert vista.seleccionar_fila_por_id(8) is True and vista.tabla.currentRow() == 1
    assert vista.seleccionar_fila_por_id(99) is False
    assert vista.seleccionar_primera_fila() is True and vista.tabla.currentRow() == 0
    vista.cargar([])
    assert vista.seleccionar_primera_fila() is False


def test_evidencias_tiene_zona_y_minutos_y_selecciona():
    v = EvidenciasView()
    v.set_zonas(ZONAS)
    emitidas = []
    v.filtros_cambiados.connect(lambda: emitidas.append(1))

    v.set_filtros(zona="Ingreso", minutos=30)
    assert v.filtros() == {"zona": "Ingreso", "minutos": 30} and emitidas == []
    v.combo_zona.setCurrentIndex(0)
    assert emitidas == [1] and v.filtros()["zona"] is None

    v.cargar([_evidencia(4), _evidencia(5)])
    assert v.seleccionar_fila_por_id(5) is True and v.tabla.currentRow() == 1
    assert v.seleccionar_primera_fila() is True and v.tabla.currentRow() == 0


def test_las_vistas_no_dejan_instrucciones_pass_sueltas():
    import inspect

    from app.views import evidencias_view, incidencias_view

    assert "        pass\n" not in inspect.getsource(evidencias_view)
    assert "        pass\n" not in inspect.getsource(incidencias_view)


def test_la_vista_de_evidencias_se_libera_al_soltarla_sin_esperar_al_recolector_de_basura():
    """Una lambda que capture `self` y se conecte a una senal de un hijo crea un ciclo: la vista sobrevive hasta el cierre del
    proceso y Qt aborta al azar al destruirla (pytest terminaba con codigo 127 aunque pasaran todos los tests)."""
    import gc
    import weakref

    gc.disable()                                   # sin esto el recolector podria romper el ciclo y ocultar el defecto
    try:
        v = EvidenciasView()
        referencia = weakref.ref(v)
        del v
        assert referencia() is None
    finally:
        gc.enable()
        gc.collect()


def test_ver_y_eliminar_siguen_emitiendo_el_id_de_la_fila_elegida():
    v = EvidenciasView()
    v.cargar([_evidencia(7)])
    v.tabla.selectRow(0)
    vistos, eliminados = [], []
    v.ver_solicitado.connect(vistos.append)
    v.eliminar_solicitado.connect(eliminados.append)

    v.btn_ver.click()
    v.btn_eliminar.click()

    assert vistos == [7] and eliminados == [7]
