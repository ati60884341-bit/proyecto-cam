"""Radar, modo demostracion en la vista y el controlador: se activa con una casilla, usa equipos simulados y NO toca la red ni la
base de datos; al apagarlo vuelve a lo real."""
import pytest
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.deteccion import demo
from app.views.radar_view import RadarView
from test_radar_controller import CAT, Entorno, esperar
from app.controllers.radar_controller import RadarController


@pytest.fixture
def montar(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(demo, "PAUSA_POR_PASO", 0)              # sin esperas: los tests no esperan una animacion
    creados = []

    def construir(rol="Administrador"):
        e = Entorno(dispositivos=[])
        vista = RadarView()
        vista.set_zonas(["Ingreso", "Patio"])
        c = RadarController(vista, {"IdUsuario": 1, "Rol": rol}, escanear=e.escanear, perfilar=e.perfilar,
                            registrar=e.registrar, dar_credenciales=e.dar_credenciales, canales_de=e.canales_de,
                            on_camara_agregada=e.agregadas.append, on_aviso=e.avisos.append,
                            al_cambiar=lambda: e.cambios.append(1), catalogo=CAT, zonas=lambda: ["Ingreso", "Patio"])
        e.vista, e.c = vista, c
        creados.append(c)
        return e

    yield construir
    for c in creados:
        c.detener()


def escanear(e, rango="192.168.1.0/24"):
    e.vista.escanear_solicitado.emit(rango)
    esperar(e)


def ip_de(e, texto):
    for fila in range(e.vista.tabla.rowCount()):
        if texto in e.vista.tabla.item(fila, 4).text():
            return e.vista.tabla.item(fila, 1).text()


def test_la_casilla_existe_y_avisa_con_una_senal(montar):
    e = montar()
    cambios = []
    e.vista.demo_alternado.connect(cambios.append)

    e.vista.chk_demo.setChecked(True)
    e.vista.chk_demo.setChecked(False)

    assert cambios == [True, False] and "demostración" in e.vista.chk_demo.text().lower()


def test_en_demostracion_el_escaneo_muestra_equipos_simulados_y_no_llama_al_escaner_real(montar):
    e = montar()
    e.vista.chk_demo.setChecked(True)

    escanear(e)

    assert e.escaneos == [] and e.vista.tabla.rowCount() >= 12
    assert "demostración" in e.vista.lbl_estado.text().lower() or "equipos" in e.vista.lbl_estado.text()
    tipos = {e.vista.tabla.item(f, 4).text() for f in range(e.vista.tabla.rowCount())}
    assert {"NVR", "DVR", "Cámara fija", "Cámara PTZ"} <= tipos


def test_el_estado_dice_el_usuario_y_la_clave_de_la_demostracion(montar):
    e = montar()

    e.vista.chk_demo.setChecked(True)

    texto = e.vista.lbl_estado.text()
    assert demo.USUARIO_DEMO in texto and demo.CLAVE_DEMO in texto and "no se guarda" in texto.lower()


def test_registrar_en_demostracion_no_llama_al_registro_real_ni_arranca_video(montar):
    e = montar()
    e.vista.chk_demo.setChecked(True)
    escanear(e)
    ip = ip_de(e, "Cámara PTZ")

    e.vista.registrar_solicitado.emit({"ip": ip, "zona": "Patio"})
    QApplication.processEvents()

    assert e.registros == [] and e.agregadas == [] and e.cambios == []
    assert any("demostración" in a.lower() for a in e.avisos)


def test_dar_credenciales_de_demostracion_completa_la_camara_y_muestra_los_canales_del_nvr(montar):
    e = montar()
    e.vista.chk_demo.setChecked(True)
    escanear(e)
    ip = ip_de(e, "NVR")
    e.vista.registrar_solicitado.emit({"ip": ip, "zona": "Ingreso"})
    QApplication.processEvents()
    filas_antes = e.vista.tabla.rowCount()

    e.vista.credenciales_solicitadas.emit({"ip": ip, "usuario": demo.USUARIO_DEMO, "clave": demo.CLAVE_DEMO})
    e.c._hilo_perfil.wait(5000)
    QApplication.processEvents()
    QApplication.processEvents()

    assert e.vista.tabla.rowCount() == filas_antes + 16 and e.perfiles == [] and e.agregadas == []
    assert e.vista.tabla.item(0, 0) is not None


def test_una_clave_equivocada_en_demostracion_se_rechaza(montar):
    e = montar()
    e.vista.chk_demo.setChecked(True)
    escanear(e)
    ip = ip_de(e, "Cámara PTZ")
    e.vista.registrar_solicitado.emit({"ip": ip, "zona": "Patio"})
    QApplication.processEvents()

    e.vista.credenciales_solicitadas.emit({"ip": ip, "usuario": "admin", "clave": "mala"})
    e.c._hilo_perfil.wait(5000)
    QApplication.processEvents()

    assert "incorrectos" in e.vista.lbl_estado.text() and "mala" not in e.vista.lbl_estado.text()


def test_apagar_la_demostracion_vuelve_al_escaner_real_y_limpia_la_tabla(montar):
    e = montar()
    e.vista.chk_demo.setChecked(True)
    escanear(e)

    e.vista.chk_demo.setChecked(False)
    assert e.vista.tabla.rowCount() == 0
    escanear(e)

    assert e.escaneos == ["192.168.1.0/24"] and "demostración" not in e.vista.lbl_estado.text().lower()


def test_un_operador_no_puede_activar_la_demostracion_ni_escanear(montar):
    e = montar(rol="Operador")

    e.vista.demo_alternado.emit(True)
    e.vista.escanear_solicitado.emit("192.168.1.0/24")
    QApplication.processEvents()

    assert e.c._hilo is None and e.vista.tabla.rowCount() == 0


def test_la_demostracion_tambien_valida_el_rango(montar):
    e = montar()
    e.vista.chk_demo.setChecked(True)

    e.vista.escanear_solicitado.emit("8.8.8.0/24")
    QApplication.processEvents()

    assert e.c._hilo is None and "privadas" in e.vista.lbl_estado.text()
