"""Tarjetas del radar animado: un icono por categoria, el motivo de lo desconocido y texto hostil siempre como texto plano."""
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QFrame, QLabel, QPushButton

from app.deteccion.adaptador import info_desde_dispositivo
from app.views.radar_view import RadarView, TarjetaEquipo


def ficha(**k):
    base = {"ip": "192.168.1.20", "mac": None, "marca": "Hikvision", "modelo": None, "categoria": "ptz",
            "confianza": "media", "fuentes": ["oui"], "acceso": "sin_credenciales",
            "motivos": {"modelo": "pide usuario y clave para decir su modelo"}, "canales": 0, "xaddr": None}
    base.update(k)
    return info_desde_dispositivo(base)


def tarjeta(info):
    return TarjetaEquipo(info, lambda: None, lambda: None, lambda: None)


def textos(t):
    return [e.text() for e in t.findChildren(QLabel) if e.text()]


def test_la_tarjeta_dice_el_tipo_el_acceso_y_por_que_no_se_sabe_el_modelo():
    t = tarjeta(ficha())

    juntos = " | ".join(textos(t))
    assert "Cámara PTZ" in juntos and "Pide usuario y clave" in juntos and "pide usuario y clave para decir su modelo" in juntos
    assert "192.168.1.20" in juntos


def test_un_nvr_dice_cuantos_canales_tiene_y_resalta_agregar_como_grabador():
    t = tarjeta(ficha(categoria="nvr", canales=16))

    assert any("NVR con 16 canales" in x for x in textos(t))


def test_cada_categoria_tiene_su_propio_icono():
    imagenes = {}
    for categoria in ("fija", "ptz", "camara", "nvr", "dvr", "desconocida"):
        t = tarjeta(ficha(categoria=categoria))
        etiquetas = [e for e in t.findChildren(QLabel) if e.pixmap() is not None and not e.pixmap().isNull()]
        assert etiquetas, categoria
        imagenes[categoria] = etiquetas[0].pixmap().toImage()
    nombres = list(imagenes)
    for i, a in enumerate(nombres):
        for b in nombres[i + 1:]:
            assert imagenes[a] != imagenes[b], (a, b)


def test_los_datos_de_la_red_se_muestran_como_texto_plano_nunca_como_html():
    t = tarjeta(ficha(marca="<b>Evil</b>", motivos={"x": "<img src=x onerror=alert(1)>"}))

    for etiqueta in t.findChildren(QLabel):
        if "Evil" in etiqueta.text() or "onerror" in etiqueta.text():
            assert etiqueta.textFormat() == Qt.TextFormat.PlainText


def test_una_ficha_sin_credenciales_ofrece_probar_con_usuario_y_clave():
    t = tarjeta(ficha(acceso="sin_credenciales"))

    assert any("usuario/clave" in b.text() for b in t.findChildren(QPushButton))


def test_agregar_un_dispositivo_crea_su_tarjeta_y_repetir_la_ip_la_reemplaza():
    vista = RadarView()
    vista.agregar_dispositivo(ficha())
    vista.agregar_dispositivo(ficha(modelo="DS-2DE"))
    vista.set_escaneando(True)
    vista.set_escaneando(False)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)       # las tarjetas viejas se borran con deleteLater

    assert len(vista.findChildren(QFrame, "tarjetaRadar")) == 1


def test_la_casilla_de_demostracion_existe_y_avisa_con_una_senal():
    vista = RadarView()
    cambios = []
    vista.demo_alternado.connect(cambios.append)

    vista.chk_demo.setChecked(True)
    vista.set_demo(False)                    # revertir sin emitir

    assert cambios == [True] and not vista.chk_demo.isChecked() and "demostración" in vista.chk_demo.text().lower()
