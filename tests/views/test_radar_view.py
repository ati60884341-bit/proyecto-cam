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


# ---------------- Fase 2A: hora y seguridad en la tarjeta ----------------
from PySide6.QtWidgets import QMessageBox

HORA_CUIDADO = {"hora_camara_utc": "x", "referencia_utc": "y", "fuente": "internet", "diferencia_seg": 12.0,
                "desviada": True, "reloj_equipo_desviado": False}


def cuidado(**k):
    base = {"ip": "192.168.1.20", "hora": dict(HORA_CUIDADO), "mensaje_hora": None, "hallazgos": []}
    base.update(k)
    return base


def tarjeta_con(info, c=None):
    return TarjetaEquipo(info, lambda: None, lambda: None, lambda: None, al_revisar=lambda: None,
                         al_corregir=lambda: None, cuidado=c)


def botones(t):
    return [b.text().strip() for b in t.findChildren(QPushButton)]


def test_la_tarjeta_siempre_ofrece_revisar_hora_y_seguridad():
    assert "Revisar hora y seguridad" in botones(tarjeta_con(ficha()))


def test_el_boton_corregir_solo_aparece_con_hora_desviada_de_internet():
    desviada = cuidado()
    del_equipo = cuidado(hora=dict(HORA_CUIDADO, fuente="equipo"))
    en_hora = cuidado(hora=dict(HORA_CUIDADO, desviada=False, diferencia_seg=1.0))
    sin_hora = cuidado(hora=None, mensaje_hora="Falta usuario y clave para leer la hora.")

    assert "Corregir hora" in botones(tarjeta_con(ficha(), desviada))
    for c in (del_equipo, en_hora, sin_hora, None):
        assert "Corregir hora" not in botones(tarjeta_con(ficha(), c))


def test_la_tarjeta_dice_la_diferencia_de_hora_y_los_hallazgos():
    hallazgo = {"codigo": "telnet_abierto", "gravedad": "alta", "titulo": "Telnet abierto", "explicacion": "e",
                "recomendacion": "r"}

    juntos = " | ".join(textos(tarjeta_con(ficha(), cuidado(hallazgos=[hallazgo]))))

    assert "12 s" in juntos and "Telnet abierto" in juntos
    assert "Sin hallazgos" in " | ".join(textos(tarjeta_con(ficha(), cuidado())))
    assert "No se pudo auditar" in " | ".join(textos(tarjeta_con(ficha(), cuidado(hallazgos=None))))


def test_un_resultado_con_html_o_control_se_muestra_como_texto_plano():
    hostil = "<b>negrita</b>" + chr(27) + "[31m"
    hallazgo = {"codigo": "x", "gravedad": "alta", "titulo": hostil, "explicacion": hostil, "recomendacion": hostil}

    t = tarjeta_con(ficha(), cuidado(hallazgos=[hallazgo], hora=None, mensaje_hora=hostil))

    etiquetas = [e for e in t.findChildren(QLabel) if "negrita" in e.text()]
    assert etiquetas
    for e in etiquetas:
        assert e.textFormat() == Qt.TextFormat.PlainText and chr(27) not in e.text()


def test_revisar_emite_ip_y_credenciales_y_corregir_pide_la_clave(monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: avisos.append(a))
    vista = RadarView()
    vista.agregar_dispositivo(ficha())
    vista.mostrar_cuidado("192.168.1.20", cuidado())
    revisar, corregir = [], []
    vista.revisar_solicitado.connect(revisar.append)
    vista.corregir_hora_solicitado.connect(corregir.append)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    tarjeta_real = vista.findChildren(QFrame, "tarjetaRadar")[0]
    por_texto = {b.text().strip(): b for b in tarjeta_real.findChildren(QPushButton)}

    por_texto["Revisar hora y seguridad"].click()
    por_texto["Corregir hora"].click()
    assert revisar == [{"ip": "192.168.1.20", "usuario": "admin", "clave": ""}] and corregir == [] and avisos

    vista.campo_clave.setText("s3creta")
    por_texto["Corregir hora"].click()
    assert corregir == [{"ip": "192.168.1.20", "usuario": "admin", "clave": "s3creta"}]


# ---------------- Fase 2B: catalogo y aviso de firmware ----------------
def test_abierto_se_emite_una_sola_vez_por_sesion():
    vista = RadarView()
    emisiones = []
    vista.abierto.connect(lambda: emisiones.append(1))

    vista.show()
    vista.hide()
    vista.show()
    vista.close()

    assert emisiones == [1]


def test_el_boton_actualizar_catalogo_emite_la_senal():
    vista = RadarView()
    pedidos = []
    vista.actualizar_catalogo_solicitado.connect(lambda: pedidos.append(1))

    vista.btn_catalogo.click()

    assert pedidos == [1] and "catálogo" in vista.btn_catalogo.text().lower()


def test_la_tarjeta_muestra_el_aviso_de_firmware_como_texto_plano():
    info = ficha()
    info["aviso_firmware"] = "Posible vulnerabilidad conocida: <b>CVE-1</b>" + chr(27) + "[31m"

    t = tarjeta(info)                                      # se guarda: si no, sus etiquetas se destruyen antes de mirarlas
    etiquetas = [e for e in t.findChildren(QLabel) if "vulnerabilidad" in e.text()]

    assert etiquetas and all(e.textFormat() == Qt.TextFormat.PlainText and chr(27) not in e.text() for e in etiquetas)


def test_sin_aviso_de_firmware_la_tarjeta_no_dice_nada_de_vulnerabilidades():
    assert not any("vulnerabilidad" in x.lower() for x in textos(tarjeta(ficha())))


def test_varios_avisos_de_firmware_conservan_sus_saltos_de_linea():
    info = ficha()
    info["aviso_firmware"] = "Primer aviso. Fuente: https://x/a" + chr(10) + "Segundo aviso." + chr(27)

    t = tarjeta(info)
    etiqueta = next(e for e in t.findChildren(QLabel) if "Primer aviso" in e.text())

    assert etiqueta.text() == "Primer aviso. Fuente: https://x/a" + chr(10) + "Segundo aviso."


def test_los_botones_secundarios_van_bajo_el_texto_y_no_en_la_fila_de_los_de_agregar():
    """Probar con usuario/clave, Revisar hora y seguridad y Corregir hora no deben ir en la fila de la derecha: ahi solo caben
    los de «Agregar» (con todos juntos, «Agregar como DVR/NVR» quedaba cortado por el borde de la ventana)."""
    t = tarjeta_con(ficha(acceso="sin_credenciales"), cuidado())
    t.adjustSize()
    por_texto = {b.text().strip(): b for b in t.findChildren(QPushButton)}
    detalle = next(e for e in t.findChildren(QLabel) if "192.168.1.20" in e.text())
    inferior_del_detalle = detalle.mapTo(t, detalle.rect().bottomLeft()).y()

    for secundario in ("Probar con usuario/clave", "Revisar hora y seguridad", "Corregir hora"):
        boton = por_texto[secundario]
        assert boton.mapTo(t, boton.rect().topLeft()).y() >= inferior_del_detalle, secundario
    for principal in ("Agregar como camara", "Agregar como DVR/NVR"):
        assert por_texto[principal].mapTo(t, por_texto[principal].rect().topLeft()).x() >             por_texto["Revisar hora y seguridad"].mapTo(t, por_texto["Revisar hora y seguridad"].rect().topLeft()).x()


def test_un_equipo_de_marca_conocida_sin_onvif_ofrece_probar_con_usuario_y_clave():
    """Una Tapo se reconoce por su MAC pero el descubrimiento (multicast, sobre todo por Wi-Fi) no ve su ONVIF: sin este boton
    no habria forma de leer su modelo y firmware con las credenciales."""
    t = tarjeta_con(ficha(marca="Tapo", acceso="sin_onvif"))
    assert "Probar con usuario/clave" in {b.text().strip() for b in t.findChildren(QPushButton)}


def test_un_equipo_con_acceso_completo_no_ofrece_probar_con_usuario_y_clave():
    t = tarjeta_con(ficha(marca="Hikvision", acceso="completo"))
    assert "Probar con usuario/clave" not in {b.text().strip() for b in t.findChildren(QPushButton)}
