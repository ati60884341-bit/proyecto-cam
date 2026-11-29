"""Tanda 2, Tarea 6: la ronda en el controlador de monitoreo. Sin esperar tiempo real: el `timeout` del temporizador se
dispara a mano; las ventanas ampliadas son falsas."""
import pytest

from app.controllers.monitoreo_controller import SEGUNDOS_POR_RONDA
from conftest import CamaraFalsa, DialogoFalsoBase


class DialogoFalso(DialogoFalsoBase):
    instancias = []

    def __init__(self, zona, padre=None):
        self.zona = zona
        self.cerrado = False
        self.mostrado = False
        DialogoFalso.instancias.append(self)

    def show(self):
        self.mostrado, self.cerrado = True, False

    def raise_(self):
        pass

    def close(self):
        self.cerrado = True

    def visible(self):
        return self.mostrado and not self.cerrado


@pytest.fixture
def r(construir_controlador, monkeypatch):
    DialogoFalso.instancias = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.ZonaAmpliadaDialog", DialogoFalso)
    controlador, vista = construir_controlador()
    controlador.hilos_camara.update({"Ingreso": CamaraFalsa(), "Patio": CamaraFalsa(), "Pasillo": CamaraFalsa()})

    def abiertas():
        return sorted(d.zona for d in DialogoFalso.instancias if d.visible())

    def tick():
        controlador._timer_ronda.timeout.emit()

    return type("R", (), dict(c=controlador, v=vista, e=controlador.entorno, abiertas=staticmethod(abiertas),
                              tick=staticmethod(tick)))


def test_iniciar_amplia_la_primera_al_instante_y_arranca_el_temporizador_de_10_s(r):
    assert SEGUNDOS_POR_RONDA == 10

    assert r.c.iniciar_ronda(["Ingreso", "Patio"]) is True

    assert r.c.ronda_activa is True and r.abiertas() == ["Ingreso"]
    assert r.c._timer_ronda.isActive() and r.c._timer_ronda.interval() == 10000


def test_cada_tick_cierra_la_zona_y_amplia_la_siguiente(r):
    r.c.iniciar_ronda(["Ingreso", "Patio", "Pasillo"], 10)

    r.tick()
    assert r.abiertas() == ["Patio"]
    r.tick()
    assert r.abiertas() == ["Pasillo"]


def test_tras_la_ultima_zona_y_un_tick_mas_termina_sin_dejar_nada_vivo(r):
    r.c.iniciar_ronda(["Ingreso", "Patio"], 10)
    r.tick()
    assert r.abiertas() == ["Patio"]

    r.tick()

    assert r.c.ronda_activa is False and r.c._timer_ronda.isActive() is False and r.abiertas() == []
    assert "[RONDA] terminada" in r.v.eventos


def test_una_segunda_orden_con_la_ronda_viva_no_la_reinicia_ni_apila_temporizadores(r):
    r.c.iniciar_ronda(["Ingreso", "Patio"], 10)
    temporizador, ronda = r.c._timer_ronda, r.c._ronda

    assert r.c.iniciar_ronda(["Pasillo"], 10) is False

    assert r.c._timer_ronda is temporizador and r.c._ronda is ronda and r.abiertas() == ["Ingreso"]


def test_detener_la_ronda_para_el_temporizador_y_cierra_las_ventanas(r):
    r.c.iniciar_ronda(["Ingreso", "Patio"], 10)

    assert r.c.detener_ronda() is True

    assert r.c._timer_ronda.isActive() is False and r.c.ronda_activa is False and r.abiertas() == []
    assert r.c.detener_ronda() is False


def test_el_apagado_del_controlador_detiene_la_ronda(r):
    r.c.iniciar_ronda(["Ingreso", "Patio"], 10)
    r.c.hilos_camara.clear()                        # las camaras falsas no tienen hilo que detener

    r.c.detener()

    assert r.c._timer_ronda.isActive() is False and r.c.ronda_activa is False


def test_una_zona_que_pierde_la_camara_a_mitad_de_ronda_se_salta(r):
    r.c.iniciar_ronda(["Ingreso", "Patio", "Pasillo"], 10)
    del r.c.hilos_camara["Patio"]

    r.tick()

    assert r.abiertas() == ["Pasillo"]


def test_si_las_demas_zonas_ya_no_tienen_camara_la_ronda_termina_sin_colgarse(r):
    r.c.iniciar_ronda(["Ingreso", "Patio", "Pasillo"], 10)
    del r.c.hilos_camara["Patio"], r.c.hilos_camara["Pasillo"]

    r.tick()

    assert r.c.ronda_activa is False and r.c._timer_ronda.isActive() is False and r.abiertas() == []


def test_sin_zonas_no_arranca(r):
    assert r.c.iniciar_ronda([], 10) is False

    assert r.c.ronda_activa is False and r.c._timer_ronda.isActive() is False


def test_si_ninguna_zona_tiene_camara_al_arrancar_no_queda_ronda_viva(r):
    assert r.c.iniciar_ronda(["Cocina"], 10) is False

    assert r.c.ronda_activa is False and r.c._timer_ronda.isActive() is False


def test_se_puede_iniciar_otra_ronda_despues_de_terminar_una(r):
    r.c.iniciar_ronda(["Ingreso"], 10)
    r.tick()

    assert r.c.iniciar_ronda(["Patio"], 10) is True and r.abiertas() == ["Patio"]


# ---------------- el entorno (lo que Jarvis ve) ----------------

def test_el_entorno_sin_camaras_no_inicia(r):
    r.c.hilos_camara.clear()

    assert r.e.iniciar_ronda() == "No hay cámaras activas." and r.c.ronda_activa is False


def test_el_entorno_inicia_con_las_zonas_de_las_camaras_activas(r):
    texto = r.e.iniciar_ronda()

    assert texto == "Ronda iniciada: Ingreso, Patio, Pasillo. 10 s por zona." and r.c.ronda_activa is True
    for tipo in ("sabotaje", "panico", "amenaza"):
        assert tipo not in texto.lower()


def test_el_entorno_con_una_ronda_en_curso_lo_dice_y_no_apila(r):
    r.e.iniciar_ronda()
    temporizador = r.c._timer_ronda

    assert r.e.iniciar_ronda() == "Ya hay una ronda en curso." and r.c._timer_ronda is temporizador


def test_el_entorno_detener_sin_ronda_lo_dice(r):
    assert r.e.detener_ronda() == "No hay una ronda en curso."


def test_el_entorno_detener_con_ronda_la_para(r):
    r.e.iniciar_ronda()

    assert r.e.detener_ronda() == "Ronda detenida." and r.c.ronda_activa is False


def test_ampliar_por_orden_del_usuario_cancela_la_ronda_y_deja_solo_lo_pedido(r):
    r.e.iniciar_ronda()

    r.e.ampliar("Pasillo")

    assert r.c.ronda_activa is False and r.c._timer_ronda.isActive() is False and r.abiertas() == ["Pasillo"]


def test_vista_general_por_orden_del_usuario_cancela_la_ronda(r):
    r.e.iniciar_ronda()

    r.e.vista_general()

    assert r.c.ronda_activa is False and r.c._timer_ronda.isActive() is False and r.abiertas() == []


def test_una_alerta_no_toca_la_ronda(r):
    r.e.iniciar_ronda()

    r.c._on_estado("Patio", "sabotaje")             # una alerta llega a mitad de ronda

    assert r.c.ronda_activa is True and r.abiertas() == ["Ingreso"]


def test_de_punta_a_punta_por_texto(r):
    r.v.comando_manual_enviado.emit("inicia la ronda")
    assert r.c.ronda_activa is True and r.abiertas() == ["Ingreso"]

    r.v.comando_manual_enviado.emit("detén la ronda")
    assert r.c.ronda_activa is False and r.abiertas() == []
