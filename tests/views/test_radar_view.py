"""Radar, Tarea 9: la vista del radar (iconos, tabla de equipos, registro y credenciales). Texto de la red = texto plano."""
import pytest
from PyQt6.QtWidgets import QMessageBox

from app.views.radar_view import RadarDialog, RadarView


def d(ip="192.168.1.10", marca="Hikvision", modelo="DS-2DE4425IW-DE", categoria="ptz", acceso="sin_credenciales",
      confianza="alta", motivos=None, **extra):
    base = {"ip": ip, "mac": "A4:14:37:00:00:10", "marca": marca, "modelo": modelo, "categoria": categoria,
            "confianza": confianza, "fuentes": ["oui"], "acceso": acceso, "motivos": motivos or {}, "puertos": [554],
            "canales": 0, "xaddr": None, "url_rtsp_sugerida": None}
    base.update(extra)
    return base


@pytest.fixture
def vista(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    v = RadarView()
    v.set_zonas(["Ingreso", "Patio"])
    return v


def capturar(senal):
    recibidas = []
    senal.connect(lambda *a: recibidas.append(a[0] if len(a) == 1 else a))
    return recibidas


def textos(vista, fila):
    return [vista.tabla.item(fila, c).text() if vista.tabla.item(fila, c) else "" for c in range(vista.tabla.columnCount())]


def test_mostrar_dispositivo_agrega_una_fila_con_icono_y_textos_legibles(vista):
    vista.mostrar_dispositivo(d(motivos={"modelo": "pide usuario y clave"}))

    fila = textos(vista, 0)
    assert vista.tabla.rowCount() == 1 and not vista.tabla.item(0, 0).icon().isNull()
    assert fila[1:4] == ["192.168.1.10", "Hikvision", "DS-2DE4425IW-DE"] and "PTZ" in fila[4]
    assert "usuario y clave" in fila[5] and fila[6] == "alta" and "pide usuario y clave" in fila[7]


def test_el_mismo_equipo_dos_veces_actualiza_su_fila(vista):
    vista.mostrar_dispositivo(d(modelo=None))
    vista.mostrar_dispositivo(d(modelo="DS-2DE4425IW-DE", acceso="completo"))

    assert vista.tabla.rowCount() == 1 and textos(vista, 0)[3] == "DS-2DE4425IW-DE"


def test_el_texto_hostil_de_la_red_se_muestra_como_texto_plano(vista):
    vista.mostrar_dispositivo(d(modelo="<b>negrita</b><img src=x>", marca="<script>x</script>"))

    assert textos(vista, 0)[3] == "<b>negrita</b><img src=x>" and textos(vista, 0)[2] == "<script>x</script>"


def test_un_equipo_sin_modelo_muestra_un_guion_y_la_razon_en_el_motivo(vista):
    vista.mostrar_dispositivo(d(modelo=None, categoria="camara", motivos={"modelo": "ONVIF apagado", "categoria": "tipo por confirmar"}))

    fila = textos(vista, 0)
    assert fila[3] == "—" and "ONVIF apagado" in fila[7] and "por confirmar" in fila[4]


def test_escaneando_alterna_los_botones_y_el_barrido(vista):
    vista.set_escaneando(True)
    assert vista.btn_escanear.isEnabled() is False and vista.btn_cancelar.isEnabled() is True
    assert vista.radar.activo is True
    vista.set_escaneando(False)
    assert vista.btn_escanear.isEnabled() is True and vista.btn_cancelar.isEnabled() is False
    assert vista.radar.activo is False


def test_escanear_emite_el_rango_y_con_el_rango_vacio_no_emite(vista):
    emitidas = capturar(vista.escanear_solicitado)
    vista.set_rango("   ")
    vista.btn_escanear.click()
    vista.set_rango(" 192.168.1.0/24 ")
    vista.btn_escanear.click()

    assert emitidas == ["192.168.1.0/24"]


def test_cancelar_emite(vista):
    emitidas = capturar(vista.cancelar_solicitado)
    vista.set_escaneando(True)

    vista.btn_cancelar.click()

    assert len(emitidas) == 1


def test_registrar_exige_fila_y_zona_y_emite_ip_y_zona(vista):
    emitidas = capturar(vista.registrar_solicitado)
    vista.btn_registrar.click()                                   # sin fila
    vista.mostrar_dispositivo(d())
    vista.tabla.selectRow(0)
    vista.combo_zona.setCurrentText("   ")
    vista.btn_registrar.click()                                   # sin zona
    vista.combo_zona.setCurrentText("Patio")
    vista.btn_registrar.click()

    assert emitidas == [{"ip": "192.168.1.10", "zona": "Patio"}]


def test_credenciales_emiten_y_limpian_el_campo_de_clave(vista):
    emitidas = capturar(vista.credenciales_solicitadas)
    vista.mostrar_dispositivo(d())
    vista.tabla.selectRow(0)
    vista.campo_usuario.setText("admin")
    vista.campo_clave.setText("")
    vista.btn_credenciales.click()                                # sin clave: no emite
    vista.campo_clave.setText("s3creta")
    vista.btn_credenciales.click()

    assert emitidas == [{"ip": "192.168.1.10", "usuario": "admin", "clave": "s3creta"}]
    assert vista.campo_clave.text() == ""


def test_el_campo_de_clave_oculta_lo_que_se_escribe(vista):
    from PyQt6.QtWidgets import QLineEdit

    assert vista.campo_clave.echoMode() == QLineEdit.EchoMode.Password


def test_un_canal_de_dvr_se_identifica_por_su_numero_y_emite_el_canal(vista):
    emitidas = capturar(vista.registrar_solicitado)
    vista.mostrar_dispositivo(d(ip="192.168.1.40", categoria="canal_dvr", modelo="DS-7216", motivos={"canal": "canal 3 de DS-7216"},
                                canales=1))
    vista.mostrar_dispositivo(d(ip="192.168.1.40", categoria="nvr", modelo="DS-7216"))
    vista.mostrar_dispositivo(d(ip="192.168.1.40", categoria="canal_dvr", modelo="DS-7216", motivos={"canal": "canal 4 de DS-7216"}))

    assert vista.tabla.rowCount() == 3                            # el equipo y sus canales no se pisan
    vista.tabla.selectRow(0)
    vista.combo_zona.setCurrentText("Ingreso")
    vista.btn_registrar.click()

    assert emitidas == [{"ip": "192.168.1.40", "zona": "Ingreso", "canal": 3}]


def test_limpiar_vacia_la_tabla_y_el_radar(vista):
    vista.mostrar_dispositivo(d())

    vista.limpiar()

    assert vista.tabla.rowCount() == 0 and vista.radar.cantidad_de_equipos == 0


def test_permitir_escanear_false_oculta_los_controles(vista):
    vista.permitir_escanear(False)

    for panel in (vista.panel_escaneo, vista.panel_registro, vista.panel_credenciales):
        assert panel.isHidden() is True
    vista.permitir_escanear(True)
    assert vista.panel_escaneo.isHidden() is False


def test_la_barra_muestra_el_catalogo_y_el_estado(vista):
    vista.set_catalogo("Catálogo v1 del 2026-11-29 · actualización: Fase 2")
    vista.set_estado("Escaneando 192.168.1.0/24…")

    assert "Fase 2" in vista.lbl_catalogo.text() and "Escaneando" in vista.lbl_estado.text()
    assert vista.lbl_estado.textFormat().name == "PlainText"


def test_el_barrido_se_detiene_al_ocultar_la_vista(vista):
    vista.show()
    vista.set_escaneando(True)

    vista.hide()

    assert vista.radar.activo is False


def test_el_dialogo_avisa_al_cerrarse():
    dialogo = RadarDialog()
    cierres = []
    dialogo.cerrado.connect(lambda: cierres.append(1))

    dialogo.close()

    assert cierres == [1] and isinstance(dialogo.vista, RadarView)
