"""Menores de la revision final de la Tanda 2 en los controladores: boton Ampliar y ronda (#8), bitacora de Telegram
(#10), y dos defectos que ya existian: el token en los mensajes de error y la bitacora escrita desde otro hilo."""
import threading

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from app.controllers.telegram_controller import TelegramController
from app.services import telegram_service
from conftest import CamaraFalsa, DialogoFalsoBase


class DialogoFalso(DialogoFalsoBase):
    instancias = []

    def __init__(self, zona, padre=None):
        self.zona, self.mostrado, self.cerrado = zona, False, False
        DialogoFalso.instancias.append(self)

    def show(self):
        self.mostrado, self.cerrado = True, False

    def raise_(self):
        pass

    def close(self):
        self.cerrado = True

    def visible(self):
        return self.mostrado and not self.cerrado


@pytest.fixture
def r(construir_controlador, monkeypatch):
    DialogoFalso.instancias = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.ZonaAmpliadaDialog", DialogoFalso)
    controlador, vista = construir_controlador()
    controlador.hilos_camara.update({"Ingreso": CamaraFalsa(), "Patio": CamaraFalsa(), "Pasillo": CamaraFalsa()})
    abiertas = lambda: sorted(d.zona for d in DialogoFalso.instancias if d.visible())
    return type("R", (), dict(c=controlador, v=vista, abiertas=staticmethod(abiertas)))


# ---------------- #8 ----------------

def test_el_boton_ampliar_del_dashboard_cancela_la_ronda_y_deja_solo_lo_pedido(r):
    r.c.iniciar_ronda(["Ingreso", "Patio"], 10)

    r.v.ampliar_zona.emit("Pasillo")

    assert r.c.ronda_activa is False and r.c._timer_ronda.isActive() is False and r.abiertas() == ["Pasillo"]


def test_el_boton_ampliar_sin_ronda_sigue_ampliando(r):
    r.v.ampliar_zona.emit("Patio")

    assert r.abiertas() == ["Patio"]


def test_la_ronda_solo_cuenta_las_zonas_con_camara_y_no_anuncia_un_inicio_falso(r):
    assert r.c.iniciar_ronda(["Cocina", "Bodega"], 10) is False

    assert not any("[RONDA]" in e for e in r.v.eventos)


def test_la_ronda_ignora_en_su_lista_las_zonas_que_ya_no_tienen_camara(r):
    assert r.c.iniciar_ronda(["Cocina", "Patio"], 10) is True

    assert r.abiertas() == ["Patio"] and "[RONDA] Iniciada: Patio (10 s por zona)." in r.v.eventos


# ---------------- #10 ----------------

def test_la_bitacora_dice_evidencia_enviada_y_no_alerta(r, monkeypatch):
    from app.controllers import entorno_monitoreo

    enviados = []
    monkeypatch.setattr(entorno_monitoreo.telegram_service, "enviar_foto_async",
                        lambda ruta, caption, al_terminar=None: enviados.append(al_terminar))
    monkeypatch.setattr(entorno_monitoreo.evidencia_model, "obtener", lambda i: {
        "IdEvidencia": i, "Zona": "Patio", "TipoArchivo": "Foto", "RutaArchivo": "f.jpg", "HashSHA256": "a" * 64,
        "FechaCaptura": "2026-11-28 11:20:33", "TipoIncidencia": "Sabotaje"})
    monkeypatch.setattr(entorno_monitoreo.hash_service, "verificar_archivo", lambda *a: "integra")

    r.c.entorno.enviar_evidencia_telegram(12)
    enviados[0](True, "Alerta enviada a Telegram.")
    enviados[0](False, "No se pudo enviar la alerta a Telegram: sin red")

    assert "[TELEGRAM] Evidencia 12 enviada a Telegram." in r.v.eventos
    assert "[TELEGRAM] No se pudo enviar la alerta a Telegram: sin red" in r.v.eventos
    assert not any("Alerta enviada" in e for e in r.v.eventos)


# ---------------- el token no se cuela en los mensajes ----------------

def _esperar_callback(lanzar):
    hecho, resultado = threading.Event(), []

    def al_terminar(ok, mensaje):
        resultado.append((ok, mensaje))
        hecho.set()

    lanzar(al_terminar)
    assert hecho.wait(5)
    return resultado[0]


@pytest.fixture
def con_token(monkeypatch):
    monkeypatch.setattr(telegram_service, "cargar_config",
                        lambda: {"bot_token": "123456:SECRETO-ABC", "chat_id": "42", "bot_username": ""})

    def falla(*a, **k):
        raise RuntimeError("404 Client Error for url: https://api.telegram.org/bot123456:SECRETO-ABC/sendMessage")

    monkeypatch.setattr(telegram_service, "_enviar_mensaje_sync", falla)
    monkeypatch.setattr(telegram_service, "_enviar_foto_sync", falla)


def test_un_error_al_enviar_un_mensaje_no_muestra_el_token(con_token):
    ok, mensaje = _esperar_callback(lambda cb: telegram_service.enviar_mensaje_async("hola", al_terminar=cb))

    assert ok is False and "SECRETO" not in mensaje and "404 Client Error" in mensaje


def test_un_error_al_enviar_una_foto_no_muestra_el_token(con_token):
    ok, mensaje = _esperar_callback(lambda cb: telegram_service.enviar_foto_async("f.jpg", "x", al_terminar=cb))

    assert ok is False and "SECRETO" not in mensaje


def test_ocultar_token_deja_pasar_un_texto_sin_token_y_sin_config():
    assert telegram_service.ocultar_token("sin problema", "") == "sin problema"
    assert telegram_service.ocultar_token("a bot9:XYZ b", "9:XYZ") == "a bot*** b"


# ---------------- la bitacora de la pestana Telegram no se toca desde otro hilo ----------------

class VistaTelegram(QObject):
    guardar_solicitado = Signal(dict)
    probar_solicitado = Signal()
    generar_qr_solicitado = Signal(str)

    def __init__(self):
        super().__init__()
        self.eventos = []

    def cargar_config(self, cfg):
        pass

    def registrar_evento(self, texto):
        self.eventos.append((texto, threading.current_thread()))


def test_el_resultado_de_la_prueba_llega_a_la_bitacora_en_el_hilo_de_la_ui(monkeypatch):
    capturado = []
    monkeypatch.setattr(telegram_service, "cargar_config", lambda: {"bot_token": "", "chat_id": "", "bot_username": ""})
    monkeypatch.setattr(telegram_service, "enviar_mensaje_async",
                        lambda texto, al_terminar=None: capturado.append(al_terminar))
    vista = VistaTelegram()
    controlador = TelegramController(vista)

    vista.probar_solicitado.emit()
    hilo = threading.Thread(target=lambda: capturado[0](True, "Mensaje de prueba enviado."))
    hilo.start()
    hilo.join()
    QApplication.processEvents()

    textos = [t for t, _ in vista.eventos]
    assert "Mensaje de prueba enviado." in textos and controlador.view is vista
    assert all(h is threading.main_thread() for _, h in vista.eventos)
