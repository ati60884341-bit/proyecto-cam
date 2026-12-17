from datetime import datetime, timedelta

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.views.UI.tira_eventos import TiraEventos, hace

QApplication.instance() or QApplication([])
AHORA = datetime(2026, 12, 17, 21, 40)
_TIRAS = []  # no se destruyen: ver test_main_window_barra


def _evento(minutos, tipo="Sabotaje", zona="Patio", atendida=False):
    return {"Tipo": tipo, "Zona": zona, "FechaHora": AHORA - timedelta(minutes=minutos), "Atendida": atendida}


def _tira():
    tira = TiraEventos()
    _TIRAS.append(tira)
    return tira


def test_hace_dice_cuanto_tiempo_paso():
    assert hace(AHORA - timedelta(seconds=20), AHORA) == "Ahora"
    assert hace(AHORA - timedelta(minutes=2), AHORA) == "Hace 2 min"
    assert hace(AHORA - timedelta(hours=1, minutes=10), AHORA) == "Hace 1 h"
    assert hace(AHORA - timedelta(days=3), AHORA) == "Hace 3 d"


def test_cada_evento_es_una_ficha_con_tipo_zona_y_hace_cuanto():
    tira = _tira()

    tira.set_eventos([_evento(2), _evento(14, tipo="Panico", zona="Entrada")], AHORA)

    assert len(tira.fichas) == 2
    assert tira.fichas[0].lbl_tipo.text() == "Sabotaje" and tira.fichas[0].lbl_zona.text() == "Patio"
    assert tira.fichas[0].lbl_hora.text() == "Hace 2 min"
    assert tira.fichas[1].lbl_tipo.text() == "Panico"


def test_la_ficha_sin_atender_va_en_rojo_y_la_atendida_no():
    tira = _tira()

    tira.set_eventos([_evento(2), _evento(5, atendida=True)], AHORA)

    assert tira.fichas[0].property("pendiente") == "true"
    assert tira.fichas[1].property("pendiente") == "false"


def test_solo_se_muestran_los_seis_mas_recientes():
    tira = _tira()

    tira.set_eventos([_evento(m) for m in range(10)], AHORA)

    assert len(tira.fichas) == 6


def test_sin_eventos_dice_que_no_hay_y_al_llegar_alguno_se_quita_el_aviso():
    tira = _tira()

    tira.set_eventos([], AHORA)
    assert not tira.lbl_vacio.isHidden() and tira.fichas == []
    tira.set_eventos([_evento(1)], AHORA)
    assert tira.lbl_vacio.isHidden() and len(tira.fichas) == 1


def test_actualizar_reemplaza_las_fichas_anteriores():
    tira = _tira()

    tira.set_eventos([_evento(1), _evento(2), _evento(3)], AHORA)
    tira.set_eventos([_evento(9)], AHORA)

    assert len(tira.fichas) == 1 and tira.fichas[0].lbl_hora.text() == "Hace 9 min"


def test_pulsar_una_ficha_avisa_para_abrir_incidencias():
    tira = _tira()
    tira.set_eventos([_evento(1)], AHORA)
    avisos = []
    tira.abrir.connect(lambda: avisos.append(True))

    QTest.mouseClick(tira.fichas[0], Qt.MouseButton.LeftButton, pos=QPoint(5, 5))

    assert avisos == [True]
