"""Radar fusionado: la interfaz animada de «main» (tarjetas) con el motor de deteccion por capas y el modo demostracion.
Los escaneos son siempre simulados (demo o inyectados): ningun test toca la red."""
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QMessageBox, QPushButton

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


# ---------------- Fase 2A: hora y seguridad (revisar y corregir) ----------------
import threading

from app.deteccion import salud
from app.deteccion.adaptador import info_desde_dispositivo
from app.deteccion.auditoria import Hallazgo

IP_C = "192.168.1.20"
HORA_C = {"hora_camara_utc": "x", "referencia_utc": "y", "fuente": "internet", "diferencia_seg": 12.0,
          "desviada": True, "reloj_equipo_desviado": False}
HALLAZGO_C = Hallazgo("telnet_abierto", "alta", "Telnet abierto", "e", "r")
DATOS = {"ip": IP_C, "usuario": "admin", "clave": "s3creta"}


def esperar_cuidado(c, segundos=10):
    fin = time.time() + segundos
    while time.time() < fin and c._hilo_cuidado is not None and c._hilo_cuidado.isRunning():
        QApplication.processEvents()
        time.sleep(0.01)
    for _ in range(3):
        QApplication.processEvents()


def con_equipo(c):
    ficha = info_desde_dispositivo({"ip": IP_C, "marca": "Hikvision", "categoria": "fija", "xaddr": f"http://{IP_C}:2020/x"})
    c._infos[IP_C] = ficha
    c.view.agregar_dispositivo(ficha)
    return c


def textos_visibles(c):
    return [e.text() for t in tarjetas(c) for e in t.findChildren(QLabel)] + [c.view.lbl_progreso.text()] + c.avisos


def revision(c, hora=None, hallazgos=None, error_hora=None):
    def revisar_hora(ip, puerto, usuario, clave):
        if error_hora:
            raise error_hora
        return hora or HORA_C

    return dict(revisar_hora=revisar_hora, auditar=lambda ip, puerto: [HALLAZGO_C] if hallazgos is None else hallazgos)


def test_solo_el_administrador_revisa_y_corrige(montar):
    c = con_equipo(montar(rol="Vigilante", **revision(None)))

    c.revisar(DATOS)
    c.corregir_hora(DATOS)

    assert c._hilo_cuidado is None and c.view.lbl_progreso.text() == MENSAJE_SOLO_ADMIN


def test_un_solo_hilo_a_la_vez(montar):
    compuerta, llamadas = threading.Event(), []

    def lenta(ip, puerto, usuario, clave):
        llamadas.append(ip)
        compuerta.wait(5)
        return HORA_C

    c = con_equipo(montar(revisar_hora=lenta, auditar=lambda ip, puerto: []))
    c.revisar(DATOS)
    primero = c._hilo_cuidado

    c.revisar(DATOS)
    c.corregir_hora(DATOS)
    compuerta.set()
    esperar_cuidado(c)

    assert c._hilo_cuidado is primero and llamadas == [IP_C]


def test_la_revision_usa_el_puerto_onvif_de_la_ficha_y_pinta_la_tarjeta(montar):
    vistos = []
    c = con_equipo(montar(revisar_hora=lambda ip, puerto, u, cl: vistos.append(puerto) or HORA_C,
                          auditar=lambda ip, puerto: [HALLAZGO_C]))

    c.revisar(DATOS)
    esperar_cuidado(c)

    assert vistos == [2020]
    juntos = " | ".join(textos_visibles(c))
    assert "Telnet abierto" in juntos and "12 s" in juntos


def test_hora_desviada_se_avisa_en_la_bitacora(montar):
    c = con_equipo(montar(**revision(None)))

    c.revisar(DATOS)
    esperar_cuidado(c)

    assert f"[RADAR] {IP_C}: la hora de la cámara difiere 12 s de internet" in c.avisos


def test_reloj_del_equipo_desviado_se_avisa(montar):
    c = con_equipo(montar(**revision(None, hora=dict(HORA_C, desviada=False, reloj_equipo_desviado=True))))

    c.revisar(DATOS)
    esperar_cuidado(c)

    assert f"[RADAR] {IP_C}: el reloj de este equipo difiere de internet" in c.avisos
    assert not any("la hora de la cámara difiere" in a for a in c.avisos)


def test_corregir_sin_internet_muestra_por_que_no_y_no_dice_que_corrigio(montar):
    def sin_internet(ip, puerto, usuario, clave):
        raise salud.ErrorHora("Sin internet no hay una hora de referencia verificada.")

    c = con_equipo(montar(corregir=sin_internet, **revision(None)))

    c.corregir_hora(DATOS)
    esperar_cuidado(c)

    assert "Sin internet no hay una hora de referencia verificada." in c.view.lbl_progreso.text()
    assert not any("corregida" in a for a in c.avisos)


def test_corregir_avisa_y_deja_la_hora_en_orden_en_la_tarjeta(montar):
    c = con_equipo(montar(corregir=lambda *a: dict(HORA_C, diferencia_seg=0.0, desviada=False), **revision(None)))
    c.revisar(DATOS)
    esperar_cuidado(c)

    c.corregir_hora(DATOS)
    esperar_cuidado(c)

    assert f"[RADAR] {IP_C}: hora corregida" in c.avisos
    assert "Corregir hora" not in [b.text().strip() for t in tarjetas(c) for b in t.findChildren(QPushButton)]


def test_la_clave_no_aparece_en_nada_de_lo_emitido(montar):
    c = con_equipo(montar(**revision(None, error_hora=salud.ErrorHora("Usuario o clave incorrectos."))))

    c.revisar(DATOS)
    esperar_cuidado(c)
    c.corregir_hora(DATOS)
    esperar_cuidado(c)

    assert not any("s3creta" in texto for texto in textos_visibles(c))


def test_en_demostracion_no_revisa_ni_corrige_ni_toca_la_red(montar):
    def prohibido(*a):
        raise AssertionError("la demostracion no debe tocar la red")

    c = con_equipo(montar(revisar_hora=prohibido, auditar=prohibido, corregir=prohibido))
    c.view.chk_demo.setChecked(True)

    c.revisar(DATOS)
    c.corregir_hora(DATOS)

    assert c._hilo_cuidado is None and "demostración" in c.view.lbl_progreso.text()
    tarjetas(c)         # vacia los deleteLater de las tarjetas que limpio la demostracion (si no, caen en el test siguiente)


# ---------------- Fase 2B: actualizar el catalogo y avisos de firmware ----------------
from app.deteccion.actualizacion import ResultadoActualizacion
from app.deteccion.catalogo import validar as validar_catalogo

FUENTE_C = "https://ejemplo.org/doc"
AVISO_C = {"marca": "Hikvision", "patron_modelo": "^DS-2CD", "firmware_hasta": "5.5.82", "id_publico": "CVE-2021-36260",
           "resumen": "Ejecucion remota.", "fuente_url": "https://nvd.nist.gov/vuln/detail/CVE-2021-36260"}


def catalogo_con_aviso():
    return validar_catalogo({"version": 9, "generado": "2026-12-12", "avisos": [AVISO_C], "oui": {},
                             "marcas": {"Hikvision": {"puertos": [{"puerto": 8000, "fuente": FUENTE_C}]}}})


def esperar_catalogo(c, segundos=10):
    fin = time.time() + segundos
    while time.time() < fin and c._hilo_catalogo is not None and c._hilo_catalogo.isRunning():
        QApplication.processEvents()
        time.sleep(0.01)
    for _ in range(3):
        QApplication.processEvents()


def resultado(estado, version=5, mensaje=None):
    return lambda: ResultadoActualizacion(estado, version, mensaje or f"mensaje {estado}")


def test_solo_el_administrador_actualiza_el_catalogo_y_abrir_el_radar_no_molesta_al_resto(montar):
    c = montar(rol="Vigilante", actualizar=resultado("actualizado"))

    c.view.abierto.emit()
    assert c._hilo_catalogo is None and "administrador" not in c.view.lbl_progreso.text()

    c.actualizar_catalogo()
    assert c._hilo_catalogo is None and c.view.lbl_progreso.text() == MENSAJE_SOLO_ADMIN


def test_abrir_el_radar_como_administrador_consulta_el_catalogo(montar):
    c = montar(actualizar=resultado("al_dia", 3))

    c.view.abierto.emit()
    esperar_catalogo(c)

    assert c.view.lbl_progreso.text() == "mensaje al_dia"


def test_en_demostracion_no_consulta_el_catalogo(montar):
    def prohibido():
        raise AssertionError("la demostracion no debe tocar la red")

    c = montar(actualizar=prohibido)
    c.view.chk_demo.setChecked(True)

    c.actualizar_catalogo()

    assert c._hilo_catalogo is None and "demostración" in c.view.lbl_progreso.text()
    tarjetas(c)


def test_un_solo_hilo_del_catalogo_a_la_vez(montar):
    compuerta, llamadas = threading.Event(), []

    def lenta():
        llamadas.append(1)
        compuerta.wait(5)
        return ResultadoActualizacion("al_dia", 1, "m")

    c = montar(actualizar=lenta)
    c.actualizar_catalogo()
    primero = c._hilo_catalogo

    c.actualizar_catalogo()
    compuerta.set()
    esperar_catalogo(c)

    assert c._hilo_catalogo is primero and llamadas == [1]


@pytest.mark.parametrize("estado,va_a_la_bitacora", [("actualizado", True), ("firma_invalida", True),
                                                     ("catalogo_invalido", True), ("al_dia", False),
                                                     ("sin_internet", False), ("sin_clave", False)])
def test_solo_lo_importante_va_a_la_bitacora(montar, estado, va_a_la_bitacora):
    c = montar(actualizar=resultado(estado))

    c.actualizar_catalogo()
    esperar_catalogo(c)

    assert c.view.lbl_progreso.text() == f"mensaje {estado}"
    assert (f"[RADAR] mensaje {estado}" in c.avisos) is va_a_la_bitacora


def test_una_ficha_con_firmware_afectado_trae_el_aviso_en_la_tarjeta(montar):
    c = montar(catalogo_actual=catalogo_con_aviso)
    info = info_desde_dispositivo({"ip": IP_C, "marca": "Hikvision", "modelo": "DS-2CD2042", "categoria": "fija"})
    info["firmware"] = "5.4.0"

    c._al_reintentar(dict(info))

    juntos = " | ".join(t.text() for card in tarjetas(c) for t in card.findChildren(QLabel))
    assert "Posible vulnerabilidad conocida" in juntos and "CVE-2021-36260" in juntos


def test_con_avisos_y_sin_firmware_la_tarjeta_dice_que_no_pudo_evaluar(montar):
    c = montar(catalogo_actual=catalogo_con_aviso)
    info = info_desde_dispositivo({"ip": IP_C, "marca": "Hikvision", "modelo": "DS-2CD2042", "categoria": "fija"})

    c._al_encontrar(dict(info))

    juntos = " | ".join(t.text() for card in tarjetas(c) for t in card.findChildren(QLabel))
    assert "no se pudo evaluar" in juntos


def test_con_el_catalogo_incluido_sin_avisos_la_tarjeta_no_dice_nada(montar):
    c = montar()
    info = info_desde_dispositivo({"ip": IP_C, "marca": "Hikvision", "modelo": "DS-2CD2042", "categoria": "fija"})
    info["firmware"] = "5.4.0"

    c._al_reintentar(dict(info))

    juntos = " | ".join(t.text() for card in tarjetas(c) for t in card.findChildren(QLabel)).lower()
    assert "vulnerabilidad" not in juntos and "no se pudo evaluar" not in juntos


# ---------------- minors 2A: revision en curso y demostracion ----------------
def test_un_segundo_clic_en_revisar_avisa_que_ya_hay_una_revision_en_curso(montar):
    compuerta = threading.Event()

    def lenta(ip, puerto, usuario, clave):
        compuerta.wait(5)
        return HORA_C

    c = con_equipo(montar(revisar_hora=lenta, auditar=lambda ip, puerto: []))
    c.revisar(DATOS)

    c.revisar(DATOS)
    texto = c.view.lbl_progreso.text()
    compuerta.set()
    esperar_cuidado(c)

    assert texto == "Ya hay una revisión en curso."


def test_un_resultado_que_llega_con_la_demostracion_activa_se_ignora(montar):
    compuerta = threading.Event()

    def lenta(ip, puerto, usuario, clave):
        compuerta.wait(5)
        return HORA_C

    c = con_equipo(montar(revisar_hora=lenta, auditar=lambda ip, puerto: [HALLAZGO_C]))
    c.revisar(DATOS)
    c.view.chk_demo.setChecked(True)                               # se activa la demostracion mientras se revisa
    compuerta.set()
    esperar_cuidado(c)

    assert c._cuidados == {} and not any("la hora de la cámara difiere" in a for a in c.avisos)
    tarjetas(c)
