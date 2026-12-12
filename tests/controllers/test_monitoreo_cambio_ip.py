"""Radar Fase 2A: una camara con MAC conocida que cae a sin_senal se vuelve a encontrar si cambio de IP."""
import types

import pytest

URL = "rtsp://admin:s3creta@192.168.1.10:554/stream"


def camara(**cambios):
    datos = {"IdCamara": 7, "Clave": "Patio", "Nombre": "Patio", "IdZona": 1, "TipoConexion": "RTSP",
             "UrlConexion": URL, "Ip": "192.168.1.10", "Mac": "AA:BB:CC:DD:EE:01"}
    datos.update(cambios)
    return datos


class HiloIpFalso:
    creados = []

    termina = True                       # lo que devuelve wait(): False = sigue vivo tras la espera

    def __init__(self, zona, mac, rango, *a, **k):
        self.zona, self.mac, self.rango, self.corriendo = zona, mac, rango, True
        self.ip_actual = k.get("ip_actual")
        self.finished = types.SimpleNamespace(connect=lambda f: None)
        self.encontrada = types.SimpleNamespace(connect=lambda f: None, disconnect=lambda *a: None)
        HiloIpFalso.creados.append(self)

    def start(self):
        pass

    def isRunning(self):
        return self.corriendo

    def cancelar(self):
        pass

    def wait(self, *_):
        return HiloIpFalso.termina


@pytest.fixture
def ctl(construir_controlador, monkeypatch):
    HiloIpFalso.creados, HiloIpFalso.termina = [], True
    monkeypatch.setattr("app.controllers.monitoreo_controller.BusquedaIpThread", HiloIpFalso)
    monkeypatch.setattr("app.controllers.monitoreo_controller.rango_local", lambda: "192.168.1.0/24")
    controlador, vista = construir_controlador()
    controlador.camaras_por_zona = {"Patio": camara()}
    return types.SimpleNamespace(c=controlador, v=vista)


def test_sin_senal_con_mac_lanza_una_busqueda(ctl):
    ctl.c._on_estado("Patio", "sin_senal")

    assert [(h.zona, h.mac, h.rango) for h in HiloIpFalso.creados] == [("Patio", "AA:BB:CC:DD:EE:01", "192.168.1.0/24")]


def test_con_una_busqueda_en_curso_no_lanza_otra(ctl):
    ctl.c._on_estado("Patio", "sin_senal")
    ctl.c.camaras_por_zona["Otra"] = camara(IdCamara=8, Clave="Otra", Nombre="Otra")

    ctl.c._on_estado("Otra", "sin_senal")

    assert len(HiloIpFalso.creados) == 1


def test_sin_senal_repetida_dentro_del_minuto_no_vuelve_a_buscar(ctl):
    ctl.c._on_estado("Patio", "sin_senal")
    HiloIpFalso.creados[0].corriendo = False

    ctl.c._on_estado("Patio", "sin_senal")

    assert len(HiloIpFalso.creados) == 1


@pytest.mark.parametrize("cambios", [{"TipoConexion": "USB", "UrlConexion": "0"}, {"Mac": None}, {"Mac": ""}])
def test_camara_usb_o_sin_mac_no_busca(ctl, cambios):
    ctl.c.camaras_por_zona["Patio"] = camara(**cambios)

    ctl.c._on_estado("Patio", "sin_senal")

    assert HiloIpFalso.creados == []


def test_otros_estados_no_buscan(ctl):
    ctl.c._on_estado("Patio", "conectada")

    assert HiloIpFalso.creados == []


@pytest.fixture
def con_cambio(ctl, monkeypatch):
    actualizaciones, retirados, iniciados, programados = [], [], [], []
    monkeypatch.setattr("app.models.camara_model.actualizar_ip", lambda *a: actualizaciones.append(a))
    ctl.c.hilos_camara = {"Patio": "hilo-viejo"}
    ctl.c._on_estado("Patio", "sin_senal")                         # la busqueda en curso a la que responde _al_encontrar_ip
    ctl.c._retirar_hilo = retirados.append
    ctl.c._iniciar_hilo_camara = iniciados.append
    ctl.c._programar_arranque_nativo = programados.append
    return types.SimpleNamespace(ctl=ctl, actualizaciones=actualizaciones, retirados=retirados, iniciados=iniciados,
                                 programados=programados)


def test_al_encontrar_otra_ip_actualiza_bd_url_y_reinicia_la_camara(con_cambio):
    c = con_cambio.ctl.c

    c._al_encontrar_ip("Patio", "192.168.1.77")

    nueva = "rtsp://admin:s3creta@192.168.1.77:554/stream"
    assert con_cambio.actualizaciones == [(7, "192.168.1.77", nueva)]
    assert c.camaras_por_zona["Patio"]["UrlConexion"] == nueva and c.camaras_por_zona["Patio"]["Ip"] == "192.168.1.77"
    assert con_cambio.retirados == ["hilo-viejo"]
    assert con_cambio.iniciados == [] and len(con_cambio.programados) == 1       # va por la cola de arranque nativo
    con_cambio.programados[0]()
    assert con_cambio.iniciados == [c.camaras_por_zona["Patio"]]


def test_pregunta_antes_de_cambiar_la_ip_y_sin_clave(con_cambio):
    con_cambio.ctl.c._al_encontrar_ip("Patio", "192.168.1.77")

    assert con_cambio.ctl.v.preguntas == [("Patio", "192.168.1.10", "192.168.1.77")]


def test_si_el_usuario_dice_no_no_se_toca_nada_ni_se_vuelve_a_preguntar(con_cambio):
    c = con_cambio.ctl.c
    con_cambio.ctl.v.acepta_cambio_ip = False

    c._al_encontrar_ip("Patio", "192.168.1.77")
    c._al_encontrar_ip("Patio", "192.168.1.77")                    # la busqueda se repite cada minuto

    assert len(con_cambio.ctl.v.preguntas) == 1
    assert con_cambio.actualizaciones == [] and con_cambio.retirados == [] and con_cambio.programados == []
    assert c.camaras_por_zona["Patio"]["UrlConexion"] == URL
    c._al_encontrar_ip("Patio", "192.168.1.88")                    # otra IP distinta si se pregunta
    assert len(con_cambio.ctl.v.preguntas) == 2


def test_la_bitacora_dice_el_cambio_sin_la_clave(con_cambio):
    con_cambio.ctl.c._al_encontrar_ip("Patio", "192.168.1.77")

    eventos = con_cambio.ctl.v.eventos

    assert eventos == ["[CAMARA] Patio cambió de IP: 192.168.1.10 → 192.168.1.77"]
    assert "s3creta" not in " ".join(eventos)


def test_si_reaparece_en_la_misma_ip_no_toca_nada(con_cambio):
    con_cambio.ctl.c._al_encontrar_ip("Patio", "192.168.1.10")

    assert con_cambio.actualizaciones == [] and con_cambio.retirados == [] and con_cambio.iniciados == []
    assert con_cambio.ctl.v.eventos == []


def test_al_cerrar_con_una_busqueda_que_no_termino_se_guarda_el_hilo_vivo(ctl):
    HiloIpFalso.termina = False
    ctl.c._on_estado("Patio", "sin_senal")
    hilo = HiloIpFalso.creados[0]

    ctl.c._cortar_busqueda_ip()

    assert ctl.c._hilo_ip is None and hilo in ctl.c._hilos_retirados      # no se suelta un QThread vivo


def test_al_cerrar_con_una_busqueda_terminada_no_guarda_nada(ctl):
    ctl.c._on_estado("Patio", "sin_senal")

    ctl.c._cortar_busqueda_ip()

    assert not getattr(ctl.c, "_hilos_retirados", [])


def test_la_busqueda_recibe_la_ip_actual_de_la_camara(ctl):
    ctl.c._on_estado("Patio", "sin_senal")

    assert HiloIpFalso.creados[0].ip_actual == "192.168.1.10"


def test_si_la_camara_de_la_zona_cambio_durante_la_busqueda_no_se_toca_nada(con_cambio):
    c = con_cambio.ctl.c
    c.camaras_por_zona["Patio"] = camara(IdCamara=99)            # la reemplazaron mientras se buscaba

    c._al_encontrar_ip("Patio", "192.168.1.77")

    assert con_cambio.actualizaciones == [] and con_cambio.retirados == [] and con_cambio.programados == []
    assert c.camaras_por_zona["Patio"]["UrlConexion"] == URL
