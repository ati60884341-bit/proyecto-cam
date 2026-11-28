import numpy as np
import pytest

from app.controllers.entorno_monitoreo import EntornoMonitoreo
from conftest import CamaraFalsa


class DialogoFalso:
    instancias = []

    def __init__(self, zona, padre=None):
        self.zona = zona
        self.cerrado = False
        self.mostrado = False
        DialogoFalso.instancias.append(self)

    def show(self):
        self.mostrado = True

    def raise_(self):
        pass

    def close(self):
        self.cerrado = True

    def isVisible(self):
        return self.mostrado and not self.cerrado


class CamaraConImagen(CamaraFalsa):
    def capturar_snapshot(self):
        return np.zeros((4, 4, 3), dtype=np.uint8)


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    DialogoFalso.instancias = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.ZonaAmpliadaDialog", DialogoFalso)
    controlador, vista = construir_controlador()
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.camaras_por_zona["Patio"] = {"TipoConexion": "USB", "Marca": "x", "UrlConexion": "0"}
    saltos = []
    entorno = EntornoMonitoreo(controlador, ir_a_dashboard=lambda: saltos.append("dashboard"))
    return type("Ctx", (), dict(c=controlador, v=vista, e=entorno, saltos=saltos))


def test_zoom_cambia_el_factor_y_devuelve_el_texto_del_controlador(ctx):
    assert ctx.e.zoom("Patio", "zoom_in") == "Zoom en Patio ajustado a x1.5"
    assert ctx.c.factor_zoom["Patio"] == 1.5
    assert ctx.e.zoom("Patio", "zoom_out") == "Zoom en Patio ajustado a x1.0"
    ctx.e.zoom("Patio", "zoom_in")
    ctx.e.zoom("Patio", "zoom_in")
    assert ctx.e.zoom("Patio", "zoom_reset") == "Zoom en Patio ajustado a x1.0"
    assert ctx.c.factor_zoom["Patio"] == 1.0


def test_mover_una_camara_usb_dice_que_no_soporta_ptz_sin_lanzar_hilos(ctx):
    texto = ctx.e.mover("Patio", "derecha")

    assert "no soporta movimiento PTZ" in texto
    assert ctx.c.hilo_ptz is None


def test_ampliar_abre_el_dialogo_de_la_zona(ctx):
    assert ctx.e.ampliar("Patio") == "Ampliando Patio"

    assert ctx.c.dialogos_ampliados["Patio"].mostrado


def test_vista_general_cierra_las_ventanas_ampliadas_vuelve_al_dashboard_y_no_toca_el_zoom(ctx):
    ctx.e.ampliar("Patio")
    ctx.e.zoom("Patio", "zoom_in")

    assert ctx.e.vista_general() == "Mostrando la vista general"

    assert [d.cerrado for d in DialogoFalso.instancias] == [True]
    assert ctx.saltos == ["dashboard"]
    assert ctx.c.factor_zoom["Patio"] == 1.5


def test_capturar_informa_si_se_guardo_o_no(ctx, monkeypatch):
    monkeypatch.setattr(ctx.c, "capturar_evidencia", lambda zona: True)
    assert ctx.e.capturar("Patio") == "Evidencia capturada en Patio"

    monkeypatch.setattr(ctx.c, "capturar_evidencia", lambda zona: False)
    assert ctx.e.capturar("Patio") == "No pude capturar: no hay imagen en Patio"


def test_capturar_evidencia_devuelve_false_sin_imagen_y_true_al_guardar(ctx, monkeypatch):
    ctx.c.zonas_por_nombre["Patio"] = {"IdZona": 3}
    assert ctx.c.capturar_evidencia("Patio") is False          # el CamaraFalsa no tiene imagen
    assert ctx.c.capturar_evidencia("Inexistente") is False

    ctx.c.hilos_camara["Patio"] = CamaraConImagen()
    guardadas = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.cv2.imwrite", lambda ruta, frame: guardadas.append(ruta))
    monkeypatch.setattr("app.controllers.monitoreo_controller.firmar_archivo", lambda ruta: "a" * 64)
    monkeypatch.setattr("app.controllers.monitoreo_controller.evidencia_model.crear", lambda *a, **k: 1)

    assert ctx.c.capturar_evidencia("Patio") is True
    assert len(guardadas) == 1


def test_amenaza_apaga_y_enciende_y_avisa_si_ya_estaba(ctx):
    assert ctx.c.deteccion_amenaza_activa is True

    assert ctx.e.amenaza(False) == "Detección de amenazas apagada"
    assert ctx.c.detector_amenaza is None and ctx.c.deteccion_amenaza_activa is False
    assert ctx.v.deteccion_amenaza_marcada == [False]

    assert ctx.e.amenaza(False) == "La detección de amenazas ya estaba apagada"
    assert ctx.v.deteccion_amenaza_marcada == [False]           # no se vuelve a tocar

    assert ctx.e.amenaza(True) == "Detección de amenazas activada"
    assert ctx.c.deteccion_amenaza_activa is True
    assert ctx.e.amenaza(True) == "La detección de amenazas ya estaba activa"


def test_zonas_con_camara_son_las_de_los_hilos(ctx):
    assert ctx.e.zonas_con_camara() == ["Patio"]
