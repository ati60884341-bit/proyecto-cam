"""Tanda 2, Tarea 2: CamaraController y los alias de zona (vista real, servicio y modelos falsos)."""
import pytest
from PySide6.QtWidgets import QMessageBox

from app.controllers import camara_controller as modulo
from app.controllers.camara_controller import CamaraController
from app.views.camaras_view import CamarasView

FILAS = [{"IdAlias": 4, "IdZona": 2, "Zona": "Patio", "Alias": "deposito"}]


class ServicioFalso:
    def __init__(self, respuesta=(True, "Alias «deposito» agregado a Patio.")):
        self.respuesta = respuesta
        self.llamadas = []

    def agregar(self, zona, texto):
        self.llamadas.append(("agregar", zona, texto))
        return self.respuesta

    def quitar(self, id_alias):
        self.llamadas.append(("quitar", id_alias))


@pytest.fixture
def entorno(monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, titulo, texto, *a, **k: avisos.append((titulo, texto)))
    monkeypatch.setattr(modulo.zona_model, "listar", lambda: [{"Nombre": "Patio", "IdZona": 2}])
    monkeypatch.setattr(modulo.camara_model, "listar", lambda: [])
    estado = {"filas": list(FILAS)}
    monkeypatch.setattr(modulo.zona_alias_model, "listar", lambda: list(estado["filas"]))
    servicio = ServicioFalso()
    monkeypatch.setattr(modulo, "alias_zona_service", servicio)

    def construir(rol):
        vista = CamarasView()
        controlador = CamaraController(vista, {"IdUsuario": 1, "Rol": rol}, lambda c: None, lambda z: None)
        return vista, controlador

    return type("E", (), dict(avisos=avisos, servicio=servicio, estado=estado, construir=staticmethod(construir)))


def test_al_arrancar_carga_la_tabla_de_alias(entorno):
    vista, _ = entorno.construir("Administrador")

    assert vista.tabla_alias.rowCount() == 1 and vista.tabla_alias.item(0, 2).text() == "deposito"


def test_sin_la_tabla_de_alias_en_la_bd_la_pantalla_sigue_funcionando(entorno, monkeypatch):
    def sin_tabla():
        raise RuntimeError("Invalid object name 'cam.ZonaAlias'")

    monkeypatch.setattr(modulo.zona_alias_model, "listar", sin_tabla)

    vista, _ = entorno.construir("Administrador")

    assert vista.tabla_alias.rowCount() == 0


def test_el_administrador_agrega_un_alias_y_la_tabla_se_recarga(entorno):
    vista, controlador = entorno.construir("Administrador")
    entorno.estado["filas"].append({"IdAlias": 5, "IdZona": 2, "Zona": "Patio", "Alias": "bodega"})

    vista.combo_alias_zona.setCurrentText("Patio")
    vista.campo_alias.setText("bodega")
    vista.btn_agregar_alias.click()

    assert entorno.servicio.llamadas == [("agregar", "Patio", "bodega")]
    assert vista.tabla_alias.rowCount() == 2 and vista.campo_alias.text() == "" and entorno.avisos == []


def test_un_rechazo_muestra_el_motivo_conserva_el_texto_y_no_recarga(entorno):
    entorno.servicio.respuesta = (False, "«entrada» ya es un nombre de la zona Ingreso; elige otro.")
    vista, _ = entorno.construir("Administrador")
    entorno.estado["filas"].append({"IdAlias": 9, "IdZona": 2, "Zona": "Patio", "Alias": "no_debe_verse"})

    vista.campo_alias.setText("entrada")
    vista.btn_agregar_alias.click()

    assert entorno.avisos == [("Alias no válido", "«entrada» ya es un nombre de la zona Ingreso; elige otro.")]
    assert vista.campo_alias.text() == "entrada" and vista.tabla_alias.rowCount() == 1


def test_un_operador_no_agrega_ni_quita_y_se_le_avisa(entorno):
    vista, controlador = entorno.construir("Operador")

    controlador.agregar_alias({"zona": "Patio", "alias": "bodega"})
    controlador.quitar_alias(4)

    assert entorno.servicio.llamadas == []
    assert [a[1] for a in entorno.avisos] == ["Solo un administrador puede crear alias de zona.",
                                              "Solo un administrador puede quitar alias de zona."]
    assert vista.edicion_alias.isHidden() is True


def test_el_administrador_quita_un_alias_y_la_tabla_se_recarga(entorno):
    vista, _ = entorno.construir("Administrador")
    entorno.estado["filas"].clear()

    vista.tabla_alias.selectRow(0)
    vista.btn_quitar_alias.click()

    assert entorno.servicio.llamadas == [("quitar", 4)] and vista.tabla_alias.rowCount() == 0


def test_un_error_al_quitar_se_informa_sin_propagar(entorno, monkeypatch):
    def falla(id_alias):
        raise RuntimeError("sin conexion")

    monkeypatch.setattr(entorno.servicio, "quitar", falla)
    _, controlador = entorno.construir("Administrador")

    controlador.quitar_alias(4)

    assert entorno.avisos and "sin conexion" in entorno.avisos[0][1]
