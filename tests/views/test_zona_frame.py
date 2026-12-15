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
