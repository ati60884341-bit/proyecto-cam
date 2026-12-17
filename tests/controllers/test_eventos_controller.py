from datetime import datetime

from PySide6.QtWidgets import QApplication

from app.controllers.eventos_controller import EventosController

QApplication.instance() or QApplication([])


class _Vista:
    def __init__(self, visible=True):
        self.visible = visible
        self.recibidos = []

    def isVisible(self):
        return self.visible

    def set_eventos(self, eventos, ahora):
        self.recibidos.append(eventos)


def test_los_eventos_que_llegan_se_pasan_a_la_vista():
    vista = _Vista()
    controlador = EventosController(vista, listar=lambda: [])

    controlador._eventos_listos([{"Tipo": "Sabotaje"}])

    assert vista.recibidos == [[{"Tipo": "Sabotaje"}]]
    controlador.detener()


def test_no_consulta_mientras_la_pantalla_no_se_ve():
    consultas = []
    vista = _Vista(visible=False)
    controlador = EventosController(vista, listar=lambda: consultas.append(1) or [])

    controlador.actualizar()

    assert consultas == [] and controlador._hilo is None
    controlador.detener()


def test_la_consulta_corre_en_un_hilo_y_entrega_el_resultado():
    vista = _Vista()
    controlador = EventosController(vista, listar=lambda: [{"Tipo": "Panico"}])

    controlador.actualizar()
    controlador._hilo.wait(3000)
    QApplication.processEvents()

    assert vista.recibidos == [[{"Tipo": "Panico"}]]
    controlador.detener()


def test_si_la_base_falla_la_tira_no_se_rompe():
    def falla():
        raise RuntimeError("sin base")

    vista = _Vista()
    controlador = EventosController(vista, listar=falla)

    controlador.actualizar()
    controlador._hilo.wait(3000)
    QApplication.processEvents()

    assert vista.recibidos == []
    controlador.detener()
