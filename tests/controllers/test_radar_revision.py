"""Radar, revision final (grupo controladores/vistas): el perfil ONVIF en un hilo aparte, no duplicar registros, quitar una camara
sin video sin parar la de la zona, texto de la red como texto plano y la clave tambien en el PTZ."""
import threading

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.controllers import camara_controller as modulo_camaras
from app.controllers.camara_controller import CamaraController
from app.services import ptz_service
from app.views.camaras_view import CamarasView
from app.views.dashboard_view import DashboardView
from test_radar_controller import CLAVE, Entorno, HIK, esperar, montar, registrar  # noqa: F401  (montar es un fixture)


def credenciales(e, ip="192.168.1.10", usuario="admin", clave=CLAVE):
    e.vista.credenciales_solicitadas.emit({"ip": ip, "usuario": usuario, "clave": clave})
    if e.c._hilo_perfil is not None:
        e.c._hilo_perfil.wait(5000)
    QApplication.processEvents()
    QApplication.processEvents()


def escanear(e):
    e.vista.escanear_solicitado.emit("192.168.1.0/24")
    esperar(e)


# ---------------- #5: el perfil ONVIF no corre en el hilo de la interfaz ----------------

def test_el_perfil_se_lee_en_un_hilo_aparte(montar):
    e = montar()
    hilos = []
    original = e.perfilar
    e.c._perfilar = lambda *a: (hilos.append(threading.current_thread()), original(*a))[1]
    escanear(e)
    registrar(e)

    credenciales(e)

    assert len(hilos) == 1 and hilos[0] is not threading.main_thread() and len(e.agregadas) == 1


def test_una_segunda_lectura_con_la_primera_en_curso_se_ignora(montar):
    e = montar()
    liberar, entro = threading.Event(), threading.Event()
    original = e.perfilar

    def lento(*a):
        entro.set()
        liberar.wait(5)
        return original(*a)

    e.c._perfilar = lento
    escanear(e)
    registrar(e)
    e.vista.credenciales_solicitadas.emit({"ip": "192.168.1.10", "usuario": "admin", "clave": CLAVE})
    assert entro.wait(5)

    e.vista.credenciales_solicitadas.emit({"ip": "192.168.1.10", "usuario": "admin", "clave": CLAVE})
    QApplication.processEvents()

    assert "en curso" in e.vista.lbl_estado.text()
    liberar.set()
    e.c._hilo_perfil.wait(5000)
    QApplication.processEvents()
    assert len(e.perfiles) == 1


def test_cerrar_el_controlador_espera_tambien_al_hilo_del_perfil(montar):
    e = montar()
    liberar, entro = threading.Event(), threading.Event()
    original = e.perfilar

    def lento(*a):
        entro.set()
        liberar.wait(5)
        return original(*a)

    e.c._perfilar = lento
    escanear(e)
    registrar(e)
    e.vista.credenciales_solicitadas.emit({"ip": "192.168.1.10", "usuario": "admin", "clave": CLAVE})
    assert entro.wait(5)
    threading.Timer(0.2, liberar.set).start()

    e.c.detener()

    assert not e.c._hilo_perfil.isRunning()


def test_el_hilo_del_perfil_no_guarda_la_clave_al_terminar(montar):
    e = montar()
    escanear(e)
    registrar(e)

    credenciales(e)

    assert e.c._hilo_perfil._clave == ""


# ---------------- #8: cerrar el radar espera lo bastante ----------------

def test_detener_espera_al_hilo_de_escaneo_mucho_mas_de_3_segundos(montar):
    e = montar(bloquear=True)
    e.vista.escanear_solicitado.emit("192.168.1.0/24")
    esperas = []
    hilo = e.c._hilo
    original = hilo.wait
    hilo.wait = lambda ms=0: (esperas.append(ms), original(ms))[1]

    e.c.detener()

    assert esperas and esperas[0] >= 15000 and not hilo.isRunning()


# ---------------- #14: no se registra dos veces el mismo equipo ----------------

def test_registrar_dos_veces_el_mismo_equipo_no_duplica(montar):
    e = montar()
    escanear(e)
    registrar(e)
    registrar(e)

    assert len(e.registros) == 1 and "ya está registrado" in e.vista.lbl_estado.text()


def test_tras_volver_a_escanear_el_equipo_registrado_sigue_registrado(montar):
    e = montar()
    escanear(e)
    registrar(e)
    escanear(e)

    registrar(e)

    assert len(e.registros) == 1


# ---------------- #17: sin el script 08 el mensaje dice que hacer ----------------

def test_sin_el_script_08_el_error_dice_que_hay_que_correrlo(montar):
    e = montar()
    escanear(e)

    def falla(*a, **k):
        raise Exception("('42S22', \"Invalid column name 'Modelo'. (207)\")")

    e.c._registrar = falla
    registrar(e)

    assert "08_camaras_perfil.sql" in e.vista.lbl_estado.text()


# ---------------- #7: quitar una camara sin video no para la camara de la zona ----------------

class ModelosCamaras:
    filas = []


@pytest.fixture
def camaras(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(modulo_camaras.zona_model, "listar", lambda: [])
    monkeypatch.setattr(modulo_camaras.camara_model, "actualizar_estado", lambda *a: None)
    quitadas = []

    def construir(filas):
        monkeypatch.setattr(modulo_camaras.camara_model, "listar", lambda **k: list(filas))
        return CamaraController(CamarasView(), {"IdUsuario": 1, "Rol": "Administrador"}, lambda c: None,
                                quitadas.append)

    return type("C", (), dict(construir=staticmethod(construir), quitadas=quitadas))


BASE = {"IdZona": 3, "Zona": "Patio", "Nombre": "x", "Marca": "Imou", "TipoConexion": "RTSP", "Estado": "Activa"}


def test_quitar_una_camara_sin_credenciales_no_toca_el_monitoreo(camaras):
    c = camaras.construir([{**BASE, "IdCamara": 5, "UrlConexion": None, "Acceso": "sin_credenciales"}])

    c.quitar(5)

    assert camaras.quitadas == []


def test_quitar_una_camara_con_video_sigue_avisando_al_monitoreo(camaras):
    c = camaras.construir([{**BASE, "IdCamara": 5, "UrlConexion": "rtsp://a:b@h/x", "Acceso": "completo"},
                           {**BASE, "IdCamara": 6, "UrlConexion": "0"}])

    c.quitar(5)
    c.quitar(6)

    assert camaras.quitadas == ["Patio", "Patio"]


# ---------------- #3: el texto de la red es texto plano en la bitacora y en los titulos ----------------

def test_la_bitacora_no_interpreta_html_de_la_red():
    vista = DashboardView([])

    vista.registrar_evento('[CAMARA] <h1>ALERTA FALSA</h1><a href="http://evil">clic</a>')

    assert '<h1>ALERTA FALSA</h1>' in vista.texto_log.toPlainText()
    html = vista.texto_log.toHtml()
    assert '<a href="http://evil"' not in html and "&lt;h1&gt;ALERTA FALSA" in html


def test_las_lineas_normales_de_la_bitacora_siguen_igual():
    vista = DashboardView([])

    vista.registrar_evento("[CAMARA] Nueva camara en Patio & Ingreso (x > y)")

    assert vista.texto_log.toPlainText().strip().endswith("[CAMARA] Nueva camara en Patio & Ingreso (x > y)")


def test_el_titulo_de_una_zona_es_texto_plano():
    vista = DashboardView([{"Zona": "Patio", "Nombre": "<b>Cam</b>"}])

    assert vista.zona_widget("Patio").titulo.textFormat() == Qt.TextFormat.PlainText
    vista.agregar_zona_frame({"Zona": "Patio", "Nombre": "<h1>otra</h1>"})
    assert vista.zona_widget("Patio").titulo.text().endswith("<h1>otra</h1>")
    assert vista.zona_widget("Patio").titulo.textFormat() == Qt.TextFormat.PlainText


# ---------------- #6: la clave citada se decodifica para el PTZ ----------------

def test_el_ptz_decodifica_usuario_y_clave_de_la_url():
    host, puerto, usuario, clave = ptz_service._datos_conexion("rtsp://ad%20min:p%40ss%3A%2F%23%3F@192.168.1.10:554/x", "Tapo")

    assert (host, puerto, usuario, clave) == ("192.168.1.10", 2020, "ad min", "p@ss:/#?")


def test_el_ptz_con_una_url_sin_credenciales_sigue_igual():
    assert ptz_service._datos_conexion("rtsp://192.168.1.10/x", "Hikvision") == ("192.168.1.10", 80, None, None)


# ---------------- prohibidas: no se bloquea 'agrega zoom' ----------------

def test_agregar_zoom_a_una_camara_no_es_agregar_una_camara():
    from app.jarvis.acciones import es_prohibida
    from app.jarvis.normalizador import normalizar

    assert not es_prohibida(normalizar("agrega zoom a la cámara del patio"))
    assert es_prohibida(normalizar("agrega la cámara del patio"))
