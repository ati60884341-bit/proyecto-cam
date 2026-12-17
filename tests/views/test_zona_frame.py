from PySide6.QtWidgets import QApplication

from app.views.UI.tema import hoja_estilos_global
from app.views.UI.zona_frame import ZonaFrame


def test_los_botones_de_la_tarjeta_no_cortan_su_texto_en_el_ancho_minimo():
    app = QApplication.instance() or QApplication([])
    anterior = app.styleSheet()
    app.setStyleSheet(hoja_estilos_global())
    try:
        tarjeta = ZonaFrame("a", "Camara de prueba")
        tarjeta.resize(tarjeta.minimumWidth(), 300)
        tarjeta.show()
        app.processEvents()
        for boton in (tarjeta.btn_capturar, tarjeta.btn_ampliar, tarjeta.btn_reconectar):
            assert boton.width() >= boton.sizeHint().width(), boton.text()
        tarjeta.close()
    finally:
        app.setStyleSheet(anterior)


def _etiqueta(ancho, alto):
    from PySide6.QtWidgets import QLabel
    QApplication.instance() or QApplication([])
    et = QLabel()
    et.resize(ancho, alto)
    return et


def test_el_cuadro_grande_se_achica_en_dos_pasos_y_queda_del_tamano_de_la_tarjeta(monkeypatch):
    import cv2
    import numpy as np
    from app.views.UI import zona_frame

    llamadas = []
    real = cv2.resize
    monkeypatch.setattr(zona_frame.cv2, "resize", lambda f, d, interpolation=None: (
        llamadas.append((d, interpolation)), real(f, d, interpolation=interpolation))[1])

    pixmap = zona_frame.frame_a_pixmap(np.zeros((720, 1280, 3), np.uint8), _etiqueta(267, 150))

    assert (pixmap.width(), pixmap.height()) == (266, 150)           # int(): trunca igual que antes
    assert len(llamadas) == 2
    (paso1, _), (paso2, _) = llamadas
    assert 1280 % (1280 // paso1[0]) == 0 and 720 % (720 // paso1[1]) == 0 and 1280 // paso1[0] == 720 // paso1[1]   # divisor exacto: via rapida
    assert paso1[0] > paso2[0] and paso2 == (266, 150)


def test_el_cuadro_que_ya_casi_cabe_se_achica_en_un_solo_paso(monkeypatch):
    import cv2
    import numpy as np
    from app.views.UI import zona_frame

    llamadas = []
    real = cv2.resize
    monkeypatch.setattr(zona_frame.cv2, "resize", lambda f, d, interpolation=None: (
        llamadas.append(d), real(f, d, interpolation=interpolation))[1])

    pixmap = zona_frame.frame_a_pixmap(np.zeros((360, 640, 3), np.uint8), _etiqueta(400, 225))

    assert (pixmap.width(), pixmap.height()) == (400, 225)
    assert len(llamadas) == 1
