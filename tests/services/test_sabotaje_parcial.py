"""Camara tapada a medias, tapada con poca luz, y camara que dejo de ver (cuadros sinteticos)."""
import numpy as np
import pytest

from app.services import camera_service
from app.services.camera_service import CamaraThread


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _textura(brillo, contraste):
    """Escena con detalle en TODA la imagen (cada cuadro de la cuadricula tiene bordes)."""
    y, x = np.mgrid[0:240, 0:320].astype(np.float32)
    img = brillo + contraste * np.sin(x / 7.0) * np.sin(y / 5.0)
    img += np.random.default_rng(3).normal(0, contraste / 8, img.shape)
    gris = np.clip(img, 0, 255).astype(np.uint8)
    return np.dstack([gris] * 3)


def escena(brillo=110, contraste=40):
    return _textura(brillo, contraste)


def tapar(frame, columnas=None, filas=None, valor=3):
    """Pone negro (con algo de ruido) en una parte del cuadro: columnas/filas son (desde, hasta) en cuartos."""
    resultado = frame.copy()
    c0, c1 = columnas or (0, 4)
    f0, f1 = filas or (0, 4)
    zona = resultado[f0 * 60:f1 * 60, c0 * 80:c1 * 80]
    zona[:] = np.clip(valor + np.random.default_rng(5).normal(0, 0.8, zona.shape), 0, 255).astype(np.uint8)
    return resultado


@pytest.fixture
def hilo(monkeypatch):
    reloj = Reloj()
    monkeypatch.setattr(camera_service.time, "time", reloj)
    h = CamaraThread(1, "w", "w", "USB", "0")
    h.reloj = reloj
    h.estados, h.vision = [], []
    h.estado_cambiado.connect(h.estados.append)
    h.sin_vision.connect(h.vision.append)
    h._exportar_evidencia_sabotaje = lambda *a, **k: None
    h._iniciar_aprendizaje()
    return h


def pasar(h, frame, segundos, fps=12):
    for _ in range(int(segundos * fps)):
        h.reloj.t += 1 / fps
        h._actualizar_sabotaje(frame)


def test_mitad_tapada_avisa_despues_de_unos_segundos(hilo):
    pasar(hilo, escena(), 5)

    pasar(hilo, tapar(escena(), columnas=(0, 2)), 2)
    assert "sabotaje" not in hilo.estados            # aun puede ser alguien que pasa

    pasar(hilo, tapar(escena(), columnas=(0, 2)), 3)
    assert hilo.estados.count("sabotaje") == 1


def test_tapada_en_una_esquina_cuenta_si_es_un_tercio_o_mas(hilo):
    pasar(hilo, escena(), 5)

    pasar(hilo, tapar(escena(), columnas=(0, 4), filas=(0, 2)), 6)     # arriba: la mitad de los cuadros

    assert hilo.estados.count("sabotaje") == 1


def test_una_persona_que_pasa_no_dispara(hilo):
    pasar(hilo, escena(), 5)

    pasar(hilo, tapar(escena(), columnas=(1, 2)), 20)                  # una columna: la cuarta parte

    assert "sabotaje" not in hilo.estados


def test_tapada_a_medias_unos_segundos_y_destapada_no_dispara_ni_ensucia_la_referencia(hilo):
    pasar(hilo, escena(), 5)
    pasar(hilo, tapar(escena(), columnas=(0, 2)), 2)
    pasar(hilo, escena(), 5)
    assert "sabotaje" not in hilo.estados

    pasar(hilo, tapar(escena()), 1)                                    # y despues SI la tapan entera

    assert hilo.estados.count("sabotaje") == 1


def oscurecer(frame, columnas, factor):
    """Baja el brillo de unas columnas (en cuartos) conservando su detalle, como una hoja que da sombra."""
    resultado = frame.astype(np.float32)
    resultado[:, columnas[0] * 80:columnas[1] * 80] *= factor
    return resultado.astype(np.uint8)


def test_media_lente_en_sombra_con_detalle_avisa(hilo):
    pasar(hilo, escena(), 5)

    pasar(hilo, oscurecer(escena(), (0, 2), 0.55), 6)                  # la mitad izquierda a 55% de brillo, aun con textura

    assert hilo.estados.count("sabotaje") == 1


def test_bajar_la_luz_de_toda_la_imagen_no_es_tapar_a_medias(hilo):
    pasar(hilo, escena(brillo=110), 5)

    pasar(hilo, oscurecer(escena(brillo=110), (0, 4), 0.75), 10)       # toda la imagen al 75%

    assert "sabotaje" not in hilo.estados


def test_subir_la_exposicion_con_una_parte_saturada_no_es_tapar(hilo):
    """Al encender la webcam la exposicion sube: lo ya muy claro se satura y 'sube menos' que el resto."""
    def mitades(izquierda, derecha):
        return np.hstack([_textura(izquierda, 40)[:, :160], _textura(derecha, 40)[:, 160:]])

    pasar(hilo, mitades(235, 80), 5)

    pasar(hilo, mitades(255, 160), 10)

    assert "sabotaje" not in hilo.estados


def test_tapada_con_poca_luz_avisa(hilo):
    pasar(hilo, escena(brillo=18, contraste=6), 5)                     # cuarto casi a oscuras, pero se ve algo

    pasar(hilo, tapar(escena(brillo=18, contraste=6), valor=2), 1)

    assert hilo.estados.count("sabotaje") == 1


def test_mitad_tapada_con_poca_luz_avisa(hilo):
    pasar(hilo, escena(brillo=18, contraste=6), 5)

    pasar(hilo, tapar(escena(brillo=18, contraste=6), columnas=(0, 2), valor=2), 6)

    assert hilo.estados.count("sabotaje") == 1


def test_cambio_de_luz_normal_no_dispara(hilo):
    pasar(hilo, escena(brillo=110), 5)

    pasar(hilo, escena(brillo=85), 10)                                 # atardece: baja la luz, el detalle sigue

    assert "sabotaje" not in hilo.estados


def test_imagen_casi_negra_mas_de_30_segundos_avisa_que_no_ve_nada(hilo):
    negra = tapar(escena(), valor=2)
    pasar(hilo, negra, 29)
    assert hilo.vision == []

    pasar(hilo, negra, 3)

    assert hilo.vision == [True]
    assert "sabotaje" not in hilo.estados                              # solo aviso: sin sirena ni incidencia


def test_el_aviso_de_camara_ciega_se_quita_al_volver_la_imagen(hilo):
    negra = tapar(escena(), valor=2)
    pasar(hilo, negra, 32)

    pasar(hilo, escena(brillo=20, contraste=8), 3)

    assert hilo.vision == [True, False]


def test_un_cuarto_con_poca_luz_pero_visible_no_es_camara_ciega(hilo):
    pasar(hilo, escena(brillo=25, contraste=8), 60)

    assert hilo.vision == []


def test_tapada_de_golpe_no_se_repite_como_camara_ciega(hilo):
    pasar(hilo, escena(), 5)
    pasar(hilo, tapar(escena()), 40)

    assert hilo.estados.count("sabotaje") == 1
    assert hilo.vision == []                                           # ya hay una alerta de sabotaje


def test_reconectar_limpia_el_aviso_de_camara_ciega(hilo):
    pasar(hilo, tapar(escena(), valor=2), 32)

    hilo._iniciar_aprendizaje()

    assert hilo.vision == [True, False]
