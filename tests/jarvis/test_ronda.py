"""Tanda 2, Tarea 6: la clase pura Ronda (una vuelta por las zonas, en orden, sin repetirse ni reiniciarse sola)."""
from app.jarvis.ronda import SEGUNDOS_POR_RONDA, Ronda


def test_devuelve_las_zonas_en_orden_y_luego_none_con_la_vuelta_terminada():
    ronda = Ronda(["Ingreso", "Patio", "Pasillo"])

    assert ronda.terminada is False and ronda.actual is None
    assert [ronda.siguiente() for _ in range(3)] == ["Ingreso", "Patio", "Pasillo"]
    assert ronda.terminada is False and ronda.actual == "Pasillo"
    assert ronda.siguiente() is None and ronda.terminada is True and ronda.actual is None


def test_no_se_reinicia_sola_ni_repite():
    ronda = Ronda(["Ingreso"])
    ronda.siguiente()
    ronda.siguiente()

    assert [ronda.siguiente() for _ in range(3)] == [None, None, None] and ronda.terminada is True


def test_con_la_lista_vacia_termina_desde_el_primer_siguiente():
    ronda = Ronda([])

    assert ronda.siguiente() is None and ronda.terminada is True


def test_restantes_son_las_que_faltan_y_no_alteran_la_lista_original():
    zonas = ["Ingreso", "Patio", "Pasillo"]
    ronda = Ronda(zonas)
    ronda.siguiente()

    assert ronda.restantes == ["Patio", "Pasillo"] and zonas == ["Ingreso", "Patio", "Pasillo"]
    ronda.restantes.append("X")                                    # una copia: no se cuela nada en la ronda
    assert ronda.restantes == ["Patio", "Pasillo"]


def test_los_segundos_por_defecto_son_10():
    assert Ronda(["Patio"]).segundos == SEGUNDOS_POR_RONDA == 10 and Ronda(["Patio"], 4).segundos == 4
