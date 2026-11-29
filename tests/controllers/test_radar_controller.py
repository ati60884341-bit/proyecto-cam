"""Radar, Tarea 9: el controlador (hilo de escaneo, registro y credenciales). Escaner, perfil y BD son falsos: ni un paquete real."""
import threading

import pytest
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.controllers.radar_controller import HiloEscaneo, RadarController
from app.deteccion.catalogo import validar
from app.deteccion.modelos import Capacidades, Dispositivo
from app.deteccion.perfil_onvif import ErrorAutenticacion, ErrorPerfil, ErrorSinOnvif, PerfilOnvif
from app.views.radar_view import RadarView

CLAVE = "ZZ-CLAVE-ZZ"
F = "https://ejemplo.org/doc"
CAT = validar({"version": 2, "generado": "2026-11-29", "avisos": [], "oui": {},
               "marcas": {"Hikvision": {"alias": ["hikvision"], "puertos": []},
                          "Tapo": {"alias": ["tapo"], "puertos": [], "puerto_onvif": 2020}}})

HIK = Dispositivo(ip="192.168.1.10", mac="A4:14:37:00:00:10", marca="Hikvision", modelo="DS-2DE4425IW-DE", categoria="ptz",
                  acceso="sin_credenciales", xaddr="http://192.168.1.10:80/onvif/device_service")
TAPO = Dispositivo(ip="192.168.1.30", marca="Tapo", categoria="camara", acceso="sin_credenciales")
NVR = Dispositivo(ip="192.168.1.40", marca="Hikvision", modelo="DS-7216", categoria="nvr", acceso="sin_credenciales")


class Entorno:
    """Todo lo que el controlador usa, falso y observable."""

    def __init__(self, dispositivos=(HIK, TAPO), bloquear=False):
        self.dispositivos, self.bloquear = list(dispositivos), bloquear
        self.escaneos, self.liberar, self.registros, self.credenciales, self.agregadas = [], threading.Event(), [], [], []
        self.avisos, self.cambios, self.estados, self.perfiles, self.errores_perfil = [], [], [], [], None
        self.canales_perfil = 1
        self.url = f"rtsp://admin:{CLAVE}@192.168.1.10:554/Streaming/channels/101"

    def escanear(self, rango, catalogo, progreso=None, cancelar=lambda: False):
        self.escaneos.append(rango)
        if progreso:
            progreso(1, 2)
        if self.bloquear:
            while not cancelar() and not self.liberar.wait(0.01):
                pass
            if cancelar():
                return []
        return list(self.dispositivos)

    def registrar(self, dispositivo, zona, nombre=None, perfil=None, id_equipo_padre=None, canal=None):
        self.registros.append((dispositivo, zona, perfil, id_equipo_padre, canal))
        return {"IdCamara": 100 + len(self.registros), "IdZona": 1, "Zona": zona, "Nombre": nombre or dispositivo.marca,
                "Marca": dispositivo.marca, "Modelo": dispositivo.modelo, "Ip": dispositivo.ip,
                "UrlConexion": perfil.url_rtsp if perfil else None, "Acceso": "completo" if perfil else "sin_credenciales",
                "Categoria": dispositivo.categoria, "TipoConexion": "RTSP", "Estado": "Activa", "IdEquipoPadre": id_equipo_padre,
                "Canal": canal}

    def perfilar(self, ip, puerto, usuario, clave):
        self.perfiles.append((ip, puerto, usuario, clave))
        if self.errores_perfil:
            raise self.errores_perfil
        return PerfilOnvif(marca="Hikvision", modelo="DS-2DE4425IW-DE", firmware="V5",
                           capacidades=Capacidades(ptz=True, ptz_zoom=True, canales=self.canales_perfil, firmware="V5"),
                           url_rtsp=self.url)

    def dar_credenciales(self, camara, perfil):
        self.credenciales.append((camara["IdCamara"], perfil))
        return {**camara, "UrlConexion": perfil.url_rtsp, "Acceso": "completo", "Categoria": "ptz"}

    def canales_de(self, equipo, perfil):
        from app.services.registro_camaras_service import canales_de
        return canales_de(equipo, perfil)


@pytest.fixture
def montar(monkeypatch):
    avisos_modal = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: avisos_modal.append(a))
    creados = []

    def construir(rol="Administrador", **k):
        e = Entorno(**k)
        vista = RadarView()
        vista.set_zonas(["Ingreso", "Patio"])
        estados = []
        original = vista.set_estado
        vista.set_estado = lambda texto: (estados.append(texto), original(texto))
        c = RadarController(vista, {"IdUsuario": 1, "Rol": rol}, escanear=e.escanear, perfilar=e.perfilar,
                            registrar=e.registrar, dar_credenciales=e.dar_credenciales, canales_de=e.canales_de,
                            on_camara_agregada=e.agregadas.append, on_aviso=e.avisos.append,
                            al_cambiar=lambda: e.cambios.append(1), catalogo=CAT, zonas=lambda: ["Ingreso", "Patio"])
        e.vista, e.c, e.estados = vista, c, estados
        creados.append(c)
        return e

    yield construir
    for c in creados:
        c.detener()


def esperar(e):
    if e.c._hilo is not None:
        e.c._hilo.wait(5000)
    QApplication.processEvents()
    QApplication.processEvents()


def escanear(e, rango="192.168.1.0/24"):
    e.vista.escanear_solicitado.emit(rango)
    esperar(e)


# ---------------- escaneo ----------------

def test_un_escaneo_muestra_cada_equipo_y_termina(montar):
    e = montar()

    escanear(e)

    assert e.escaneos == ["192.168.1.0/24"] and e.vista.tabla.rowCount() == 2
    assert "2 equipos" in e.vista.lbl_estado.text() and e.vista.btn_escanear.isEnabled() and not e.vista.radar.activo
    assert "v2" in e.vista.lbl_catalogo.text() and "Fase 2" in e.vista.lbl_catalogo.text()


def test_el_rango_por_defecto_es_el_de_la_red_local_o_uno_de_ejemplo(montar, monkeypatch):
    monkeypatch.setattr("app.controllers.radar_controller.rango_local", lambda *a, **k: "10.4.7.0/24")

    assert montar().vista.campo_rango.text() == "10.4.7.0/24"


def test_un_segundo_escaneo_mientras_corre_no_crea_otro_hilo(montar):
    e = montar(bloquear=True)
    e.vista.escanear_solicitado.emit("192.168.1.0/24")
    primero = e.c._hilo

    e.vista.escanear_solicitado.emit("192.168.1.0/24")

    assert e.c._hilo is primero and len(e.escaneos) <= 1
    e.liberar.set()
    esperar(e)
    assert len(e.escaneos) == 1


def test_cancelar_detiene_el_hilo_y_lo_dice(montar):
    e = montar(bloquear=True)
    e.vista.escanear_solicitado.emit("192.168.1.0/24")

    e.vista.cancelar_solicitado.emit()
    esperar(e)

    assert not e.c._hilo.isRunning() and "cancelado" in e.vista.lbl_estado.text().lower() and e.vista.tabla.rowCount() == 0


def test_un_rango_no_permitido_muestra_el_motivo_y_no_inicia_el_hilo(montar):
    e = montar()

    e.vista.escanear_solicitado.emit("8.8.8.0/24")
    QApplication.processEvents()

    assert e.c._hilo is None and e.escaneos == [] and "privadas" in e.vista.lbl_estado.text()
    e.vista.escanear_solicitado.emit("192.168.0.0/16")
    assert e.c._hilo is None and "grande" in e.vista.lbl_estado.text()


def test_un_operador_no_escanea_ni_registra_ni_da_credenciales_aunque_emita(montar):
    e = montar(rol="Operador")

    e.vista.escanear_solicitado.emit("192.168.1.0/24")
    e.vista.registrar_solicitado.emit({"ip": "192.168.1.10", "zona": "Patio"})
    e.vista.credenciales_solicitadas.emit({"ip": "192.168.1.10", "usuario": "a", "clave": "b"})
    QApplication.processEvents()

    assert e.c._hilo is None and e.escaneos == [] and e.registros == [] and e.perfiles == []
    assert e.vista.panel_escaneo.isHidden() is True and "administrador" in e.vista.lbl_estado.text().lower()


def test_cerrar_el_controlador_cancela_y_espera_el_hilo(montar):
    e = montar(bloquear=True)
    e.vista.escanear_solicitado.emit("192.168.1.0/24")

    e.c.detener()

    assert not e.c._hilo.isRunning()


def test_un_error_inesperado_del_escaner_se_informa_sin_romper(montar):
    e = montar()
    e.c._escanear = lambda *a, **k: (_ for _ in ()).throw(RuntimeError(f"fallo {CLAVE}"))

    escanear(e)

    texto = e.vista.lbl_estado.text()
    assert "falló" in texto and CLAVE not in texto and e.vista.btn_escanear.isEnabled()


def test_el_hilo_emite_dispositivo_progreso_y_terminado():
    recibidos = {"d": [], "p": [], "t": []}
    hilo = HiloEscaneo("192.168.1.0/24", CAT, lambda r, c, progreso=None, cancelar=None: (progreso(1, 2), [HIK])[1])
    hilo.dispositivo.connect(recibidos["d"].append)
    hilo.progreso.connect(lambda h, t: recibidos["p"].append((h, t)))
    hilo.terminado.connect(recibidos["t"].append)

    hilo.run()                                                    # sin arrancar el hilo: se prueba su cuerpo

    assert recibidos["d"][0]["ip"] == "192.168.1.10" and recibidos["p"] == [(1, 2)] and recibidos["t"] == [1]


# ---------------- registro ----------------

AVISO = ("Cámara Hikvision DS-2DE4425IW-DE detectada y registrada en Patio. Para ver su video y usar sus comandos, "
         "ingresa su usuario y clave en Cámaras > Radar.")


def registrar(e, ip="192.168.1.10", zona="Patio", **k):
    e.vista.registrar_solicitado.emit({"ip": ip, "zona": zona, **k})
    QApplication.processEvents()


def test_registrar_sin_credenciales_avisa_exactamente_y_no_arranca_video(montar):
    e = montar()
    escanear(e)

    registrar(e)

    dispositivo, zona, perfil, padre, canal = e.registros[0]
    assert isinstance(dispositivo, Dispositivo) and dispositivo.ip == "192.168.1.10" and zona == "Patio" and perfil is None
    assert e.avisos == [AVISO] and e.agregadas == [] and e.cambios == [1]


def test_el_aviso_sin_modelo_no_deja_dobles_espacios(montar):
    e = montar()
    escanear(e)

    registrar(e, ip="192.168.1.30")

    assert e.avisos == ["Cámara Tapo detectada y registrada en Patio. Para ver su video y usar sus comandos, ingresa su "
                        "usuario y clave en Cámaras > Radar."]


def test_registrar_un_equipo_que_no_se_escaneo_se_ignora(montar):
    e = montar()
    escanear(e)

    registrar(e, ip="192.168.1.99")

    assert e.registros == [] and e.avisos == []


# ---------------- credenciales ----------------

def credenciales(e, ip="192.168.1.10", usuario="admin", clave=CLAVE):
    e.vista.credenciales_solicitadas.emit({"ip": ip, "usuario": usuario, "clave": clave})
    if e.c._hilo_perfil is not None:                       # el perfil se lee en un hilo aparte
        e.c._hilo_perfil.wait(5000)
    QApplication.processEvents()
    QApplication.processEvents()


def test_dar_credenciales_a_una_camara_registrada_la_completa_y_arranca_su_video(montar):
    e = montar()
    escanear(e)
    registrar(e)

    credenciales(e)

    assert e.perfiles == [("192.168.1.10", 80, "admin", CLAVE)]            # el puerto sale de la direccion de servicio
    assert len(e.credenciales) == 1 and e.agregadas[0]["Acceso"] == "completo" and e.agregadas[0]["Zona"] == "Patio"


def test_el_puerto_onvif_de_tapo_sale_del_catalogo(montar):
    e = montar()
    escanear(e)
    registrar(e, ip="192.168.1.30")

    credenciales(e, ip="192.168.1.30")

    assert e.perfiles[0][:2] == ("192.168.1.30", 2020)


def test_dar_credenciales_sin_registrar_primero_pide_registrar(montar):
    e = montar()
    escanear(e)

    credenciales(e)

    assert e.perfiles == [] and "registra" in e.vista.lbl_estado.text().lower()


@pytest.mark.parametrize("error, fragmento", [
    (ErrorAutenticacion("x"), "Usuario o clave incorrectos"), (ErrorSinOnvif("x"), "no responde ONVIF"),
    (ErrorPerfil("No se pudo leer el perfil"), "No se pudo leer el perfil"),
])
def test_un_fallo_del_perfil_se_informa_y_no_completa_la_camara(montar, error, fragmento):
    e = montar()
    escanear(e)
    registrar(e)
    e.errores_perfil = error

    credenciales(e)

    assert fragmento in e.vista.lbl_estado.text() and e.credenciales == [] and e.agregadas == []


def test_la_clave_no_aparece_en_ningun_aviso_estado_ni_texto_de_la_vista(montar):
    e = montar()
    escanear(e)
    registrar(e)
    credenciales(e)
    e.errores_perfil = ErrorAutenticacion(f"rechazada {CLAVE}")
    credenciales(e)

    todo = " ".join(e.avisos + e.estados + [e.vista.lbl_estado.text(), e.vista.lbl_catalogo.text(), e.vista.campo_clave.text()]
                    + [e.vista.tabla.item(f, c).text() for f in range(e.vista.tabla.rowCount())
                       for c in range(e.vista.tabla.columnCount()) if e.vista.tabla.item(f, c)])
    assert CLAVE not in todo


# ---------------- canales de un DVR/NVR ----------------

def preparar_nvr(e):
    e.dispositivos = [NVR]
    e.canales_perfil = 4
    e.url = f"rtsp://admin:{CLAVE}@192.168.1.40:554/Streaming/channels/101"
    escanear(e)
    registrar(e, ip="192.168.1.40", zona="Ingreso")
    credenciales(e, ip="192.168.1.40")


def test_al_dar_credenciales_a_un_grabador_sus_canales_aparecen_en_el_radar(montar):
    e = montar()

    preparar_nvr(e)

    assert e.vista.tabla.rowCount() == 5                                    # el equipo y sus 4 canales


def test_registrar_un_canal_de_hikvision_arranca_su_video_con_la_url_del_canal(montar):
    e = montar()
    preparar_nvr(e)

    registrar(e, ip="192.168.1.40", zona="Patio", canal=3)

    dispositivo, zona, perfil, padre, canal = e.registros[-1]
    assert dispositivo.categoria == "canal_dvr" and (zona, canal) == ("Patio", 3) and padre == 101
    assert perfil.url_rtsp.endswith("/Streaming/channels/301") and e.agregadas[-1]["Canal"] == 3


def test_un_canal_cuya_url_no_se_deduce_se_registra_sin_video_y_se_avisa(montar):
    e = montar()
    preparar_nvr(e)
    e.c._perfiles["192.168.1.40"].url_rtsp = f"rtsp://admin:{CLAVE}@192.168.1.40:554/otra/ruta"

    registrar(e, ip="192.168.1.40", zona="Patio", canal=2)

    dispositivo, zona, perfil, padre, canal = e.registros[-1]
    assert perfil is None and canal == 2 and padre == 101 and len(e.agregadas) == 1
    assert any("canal 2" in a and "URL" in a for a in e.avisos) and CLAVE not in " ".join(e.avisos)
