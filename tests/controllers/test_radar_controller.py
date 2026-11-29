"""Radar fusionado: la interfaz animada de «main» (tarjetas) con el motor de deteccion por capas y el modo demostracion.
Los escaneos son siempre simulados (demo o inyectados): ningun test toca la red."""
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QFrame, QMessageBox

from app.controllers.radar_controller import MENSAJE_SOLO_ADMIN, RadarController
from app.deteccion import demo
from app.deteccion.modelos import Dispositivo
from app.views.radar_view import RadarView


class VistaDestino:
    def __init__(self):
        self.prellenados = []

    def prellenar_desde_radar(self, info):
        self.prellenados.append(info)


def esperar(c, segundos=10):
    fin = time.time() + segundos
    while time.time() < fin and (c.escaneando or (c._hilo_reintento and c._hilo_reintento.isRunning())):
        QApplication.processEvents()
        time.sleep(0.01)
    for _ in range(3):
        QApplication.processEvents()


@pytest.fixture
def montar(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(demo, "PAUSA_POR_PASO", 0)
    monkeypatch.setattr("app.services.radar_service.red_local_cidr", lambda: "192.168.1.0/24")
    creados = []

    def construir(rol="Administrador", **extra):
        vista, camaras, dvr = RadarView(), VistaDestino(), VistaDestino()
        secciones, avisos = [], []
        c = RadarController(vista, camaras, dvr, secciones.append, usuario={"IdUsuario": 1, "Rol": rol},
                            on_aviso=avisos.append, **extra)
        c.secciones, c.avisos, c.camaras, c.dvr = secciones, avisos, camaras, dvr
        creados.append(c)
        return c

    yield construir
    for c in creados:
        c.detener()


def escanear(c, usuario="", clave=""):
    c.view.escanear_solicitado.emit({"escaneo_completo": False, "usuario": usuario or "admin", "clave": clave})
    esperar(c)


def tarjetas(c):
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)       # las tarjetas viejas se borran con deleteLater
    return c.view.findChildren(QFrame, "tarjetaRadar")


def test_la_casilla_de_demostracion_muestra_el_usuario_y_la_clave_de_prueba(montar):
    c = montar()

    c.view.chk_demo.setChecked(True)

    texto = c.view.lbl_progreso.text()
    assert demo.USUARIO_DEMO in texto and demo.CLAVE_DEMO in texto and "no se toca la red" in texto


def test_en_demostracion_el_escaneo_llena_las_tarjetas_con_camaras_nvr_y_dvr_de_varias_marcas(montar):
    c = montar()
    c.view.chk_demo.setChecked(True)

    escanear(c)

    assert len(tarjetas(c)) >= 12
    categorias = {i["categoria"] for i in c._infos.values()}
    assert {"fija", "ptz", "camara", "nvr", "dvr", "desconocida"} <= categorias
    assert len({i["marca"] for i in c._infos.values()} - {"Desconocida"}) >= 8


def test_el_escaneo_real_usa_el_motor_inyectado_y_muestra_sus_hallazgos(montar):
    llamadas = []

    def falso(rango, catalogo, progreso=None, cancelar=lambda: False):
        llamadas.append(rango)
        return [Dispositivo(ip="192.168.1.50", marca="Dahua", categoria="ptz", acceso="completo", canales=1)]

    c = montar(escanear=falso)

    escanear(c)

    assert llamadas == ["192.168.1.0/24"] and list(c._infos) == ["192.168.1.50"]
    assert c._infos["192.168.1.50"]["marca"] == "Dahua"


def test_un_error_del_escaner_se_informa_sin_romper(montar):
    def roto(rango, catalogo, progreso=None, cancelar=lambda: False):
        raise RuntimeError("secreto interno")

    c = montar(escanear=roto)

    escanear(c)

    assert "falló" in c.view.lbl_progreso.text() or "fallo" in c.view.lbl_progreso.text()
    assert "secreto interno" not in c.view.lbl_progreso.text() and not c.escaneando


def test_un_operador_no_escanea_ni_activa_la_demostracion(montar):
    c = montar(rol="Operador")

    c.view.demo_alternado.emit(True)
    c.view.escanear_solicitado.emit({"escaneo_completo": False, "usuario": "admin", "clave": ""})
    QApplication.processEvents()

    assert c._hilo is None and not c.modo_demo and c.view.lbl_progreso.text() == MENSAJE_SOLO_ADMIN


def test_apagar_la_demostracion_vuelve_al_escaner_real_y_limpia_las_tarjetas(montar):
    llamadas = []
    c = montar(escanear=lambda rango, cat, progreso=None, cancelar=lambda: False: llamadas.append(rango) or [])
    c.view.chk_demo.setChecked(True)
    escanear(c)

    c.view.chk_demo.setChecked(False)
    assert tarjetas(c) == [] and not c.modo_demo
    escanear(c)

    assert llamadas == ["192.168.1.0/24"]


def test_dar_usuario_y_clave_de_la_demostracion_completa_la_tarjeta(montar):
    c = montar()
    c.view.chk_demo.setChecked(True)
    escanear(c)
    ip = next(i for i, f in c._infos.items() if f["categoria"] == "nvr")

    c.view.reintentar_solicitado.emit({"ip": ip, "usuario": demo.USUARIO_DEMO, "clave": demo.CLAVE_DEMO})
    esperar(c)

    assert c._infos[ip]["acceso"] == "completo" and c._infos[ip]["canales_detectados"] == 16
    assert any("DEMOSTRACIÓN" in a for a in c.avisos)


def test_una_clave_equivocada_se_dice_sin_mostrarla(montar):
    c = montar()
    c.view.chk_demo.setChecked(True)
    escanear(c)
    ip = next(i for i, f in c._infos.items() if f["categoria"] == "ptz")

    c.view.reintentar_solicitado.emit({"ip": ip, "usuario": "admin", "clave": "mala-clave"})
    esperar(c)

    assert "incorrectos" in c.view.lbl_progreso.text() and "mala-clave" not in c.view.lbl_progreso.text()
    assert c._infos[ip]["acceso"] == "sin_credenciales"


def test_el_escaneo_con_clave_lee_el_perfil_de_los_equipos_que_la_piden(montar):
    c = montar()
    c.view.chk_demo.setChecked(True)

    escanear(c, usuario=demo.USUARIO_DEMO, clave=demo.CLAVE_DEMO)

    leidos = [i for i in c._infos.values() if i["acceso"] == "completo" and i["categoria"] != "desconocida"]
    assert len(leidos) >= 12 and demo.CLAVE_DEMO not in repr(c._infos)


def test_usar_en_camaras_y_en_dvr_llevan_el_hallazgo_a_su_pestana(montar):
    c = montar()
    c.view.chk_demo.setChecked(True)
    escanear(c)
    ip_camara = next(i for i, f in c._infos.items() if f["categoria"] == "fija")
    ip_nvr = next(i for i, f in c._infos.items() if f["categoria"] == "nvr")

    c.view.usar_en_camaras_solicitado.emit(c._infos[ip_camara])
    c.view.usar_en_dvr_solicitado.emit(c._infos[ip_nvr])

    assert c.secciones == ["camaras", "dvr"]
    assert c.camaras.prellenados[0]["ip"] == ip_camara and c.dvr.prellenados[0]["ip"] == ip_nvr


def test_cerrar_la_sesion_cancela_y_espera_el_escaneo(montar, monkeypatch):
    monkeypatch.setattr(demo, "PAUSA_POR_PASO", 0.2)
    c = montar()
    c.view.chk_demo.setChecked(True)
    c.view.escanear_solicitado.emit({"escaneo_completo": False, "usuario": "admin", "clave": ""})

    c.detener()

    assert not c.escaneando
