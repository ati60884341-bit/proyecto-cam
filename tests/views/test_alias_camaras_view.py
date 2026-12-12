"""Tanda 2, Tarea 2: el grupo «Alias de zona» de la pantalla Camaras (solo la vista)."""
import pytest
from PySide6.QtWidgets import QMessageBox

from app.views.camaras_view import CamarasView

FILAS = [{"IdAlias": 4, "IdZona": 2, "Zona": "Patio", "Alias": "deposito"},
         {"IdAlias": 5, "IdZona": 3, "Zona": "Estacionamiento", "Alias": "parqueo norte"}]


@pytest.fixture
def vista(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)   # nada modal en los tests
    v = CamarasView()
    v.set_zonas_disponibles(["Ingreso", "Patio", "Estacionamiento"])
    v.permitir_alias(True)
    return v


def _emisiones(senal):
    recibidas = []
    senal.connect(lambda *args: recibidas.append(args[0] if len(args) == 1 else args))
    return recibidas


def test_cargar_alias_llena_la_tabla_con_zona_y_alias_y_oculta_el_id(vista):
    vista.cargar_alias(FILAS)

    assert vista.tabla_alias.rowCount() == 2
    assert [vista.tabla_alias.item(f, c).text() for f in (0, 1) for c in (1, 2)] == \
        ["Patio", "deposito", "Estacionamiento", "parqueo norte"]
    assert vista.tabla_alias.isColumnHidden(0) and vista.tabla_alias.item(0, 0).text() == "4"


def test_cargar_alias_otra_vez_reemplaza_las_filas(vista):
    vista.cargar_alias(FILAS)
    vista.cargar_alias(FILAS[:1])

    assert vista.tabla_alias.rowCount() == 1


def test_agregar_alias_emite_la_zona_y_el_alias(vista):
    emitidas = _emisiones(vista.agregar_alias_solicitado)
    vista.combo_alias_zona.setCurrentText("Patio")
    vista.campo_alias.setText("  deposito ")

    vista.btn_agregar_alias.click()

    assert emitidas == [{"zona": "Patio", "alias": "deposito"}]


def test_agregar_alias_con_el_campo_vacio_no_emite(vista):
    emitidas = _emisiones(vista.agregar_alias_solicitado)
    vista.campo_alias.setText("   ")

    vista.btn_agregar_alias.click()

    assert emitidas == []


def test_el_combo_de_alias_ofrece_las_mismas_zonas_que_el_de_camaras(vista):
    assert [vista.combo_alias_zona.itemText(i) for i in range(vista.combo_alias_zona.count())] == \
        ["Ingreso", "Patio", "Estacionamiento"]


def test_quitar_alias_sin_seleccion_no_emite_y_con_seleccion_emite_el_id(vista):
    emitidas = _emisiones(vista.quitar_alias_solicitado)
    vista.cargar_alias(FILAS)
    assert vista.btn_quitar_alias.isEnabled() is False
    vista.btn_quitar_alias.click()
    assert emitidas == []

    vista.tabla_alias.selectRow(1)
    assert vista.btn_quitar_alias.isEnabled() is True
    vista.btn_quitar_alias.click()

    assert emitidas == [5]


def test_permitir_alias_false_oculta_la_edicion_pero_deja_ver_la_lista(vista):
    vista.cargar_alias(FILAS)

    vista.permitir_alias(False)

    assert vista.edicion_alias.isHidden() is True and vista.tabla_alias.isHidden() is False
    vista.permitir_alias(True)
    assert vista.edicion_alias.isHidden() is False


def test_un_no_administrador_no_puede_quitar_aunque_seleccione(vista):
    vista.cargar_alias(FILAS)
    vista.permitir_alias(False)
    vista.tabla_alias.selectRow(0)

    assert vista.btn_quitar_alias.isEnabled() is False


def test_limpiar_alias_vacia_el_campo(vista):
    vista.campo_alias.setText("deposito")

    vista.limpiar_alias()

    assert vista.campo_alias.text() == ""


def test_la_vista_se_libera_al_soltarla_sin_esperar_al_recolector_de_basura():
    """Una lambda que capture `self` y se conecte a una senal de un hijo crea un ciclo: la vista sobrevive hasta el cierre del
    proceso y se destruye DESPUES de la QApplication, y Qt aborta al azar (pytest terminaba con codigo 127 aunque pasaran
    todos los tests). Con conexiones a metodos no hay ciclo y la vista se libera al soltarla."""
    import gc
    import weakref

    gc.disable()                                   # sin esto el recolector podria romper el ciclo y ocultar el defecto
    try:
        v = CamarasView()
        referencia = weakref.ref(v)
        del v
        assert referencia() is None
    finally:
        gc.enable()
        gc.collect()
