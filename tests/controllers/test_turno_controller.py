from datetime import datetime

import pytest
from PyQt6.QtCore import QObject, pyqtSignal

from app.controllers.turno_controller import TurnoController

INICIO = datetime(2026, 11, 27, 8, 0)


class VistaTurnoFalsa(QObject):
    abrir_turno_solicitado = pyqtSignal()
    cerrar_turno_solicitado = pyqtSignal()
    refrescar_solicitado = pyqtSignal()

    def __init__(self, orden):
        super().__init__()
        self._orden = orden

    def set_turno_abierto(self, abierto):
        self._orden.append(f"set_turno_abierto({abierto})")

    def cargar_historial(self, historial):
        self._orden.append("cargar_historial")


@pytest.fixture
def armar(monkeypatch):
    orden = []
    estado = {"abierto": {"IdTurno": 7, "FechaInicio": INICIO}}
    monkeypatch.setattr("app.controllers.turno_controller.turno_model.turno_abierto", lambda id_usuario: estado["abierto"])
    monkeypatch.setattr("app.controllers.turno_controller.turno_model.listar_historial", lambda: [])
    monkeypatch.setattr("app.controllers.turno_controller.turno_model.cerrar",
                        lambda id_turno: orden.append(f"cerrar({id_turno})"))
    monkeypatch.setattr("app.controllers.turno_controller.turno_model.abrir", lambda id_usuario: 9)

    def _construir(al_cerrar_turno=None):
        vista = VistaTurnoFalsa(orden)
        controlador = TurnoController(vista, {"IdUsuario": 1}, al_cerrar_turno=al_cerrar_turno)
        orden.clear()
        return controlador, vista

    return _construir, orden, estado


def test_cerrar_con_turno_abierto_cierra_y_llama_al_callback_con_inicio_y_fin(armar):
    construir, orden, _ = armar
    llamadas = []
    controlador, _ = construir(lambda inicio, fin: llamadas.append((inicio, fin)))

    antes = datetime.now()
    controlador.cerrar()
    despues = datetime.now()

    assert len(llamadas) == 1
    assert llamadas[0][0] == INICIO
    assert antes <= llamadas[0][1] <= despues


def test_el_callback_corre_despues_de_actualizar_la_vista(armar):
    construir, orden, _ = armar
    controlador, _ = construir(lambda inicio, fin: orden.append("callback"))

    controlador.cerrar()

    assert orden == ["cerrar(7)", "set_turno_abierto(False)", "cargar_historial", "callback"]


def test_cerrar_sin_turno_abierto_no_llama_al_callback(armar):
    construir, _, estado = armar
    estado["abierto"] = None
    llamadas = []
    controlador, _ = construir(lambda inicio, fin: llamadas.append(1))

    controlador.cerrar()

    assert llamadas == []


def test_callback_que_lanza_excepcion_no_impide_el_cierre_ni_la_propaga(armar):
    construir, orden, _ = armar

    def explota(inicio, fin):
        raise RuntimeError("asistente roto")

    controlador, _ = construir(explota)

    controlador.cerrar()  # no debe lanzar: dentro de un slot, abortaria el proceso

    assert orden == ["cerrar(7)", "set_turno_abierto(False)", "cargar_historial"]


def test_abrir_guarda_fecha_inicio_del_turno(armar):
    construir, _, estado = armar
    estado["abierto"] = None
    controlador, _ = construir()
    estado["abierto"] = {"IdTurno": 9, "FechaInicio": INICIO}

    controlador.abrir()

    assert controlador.id_turno_actual == 9
    assert controlador.fecha_inicio_actual == INICIO


def test_sin_callback_cerrar_sigue_funcionando_como_antes(armar):
    construir, orden, _ = armar
    controlador, _ = construir()

    controlador.cerrar()

    assert orden == ["cerrar(7)", "set_turno_abierto(False)", "cargar_historial"]
