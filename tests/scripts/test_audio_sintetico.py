import numpy as np
import pytest

from scripts import audio_sintetico as a


def _seno(n=16000, amplitud=10000, tasa=16000, frecuencia=440):
    t = np.arange(n) / tasa
    return (amplitud * np.sin(2 * np.pi * frecuencia * t)).astype(np.int16)


def _snr(limpia, ruidosa):
    s = limpia.astype(np.float64)
    ruido = ruidosa.astype(np.float64) - s
    return 10 * np.log10(np.mean(s ** 2) / np.mean(ruido ** 2))


@pytest.mark.parametrize("snr", [10, 5, 20])
def test_mezclar_ruido_da_el_snr_pedido(snr):
    senal = _seno()

    assert _snr(senal, a.mezclar_ruido(senal, snr, semilla=1)) == pytest.approx(snr, abs=0.5)


def test_la_misma_semilla_da_el_mismo_ruido_y_otra_semilla_otro():
    senal = _seno()

    assert np.array_equal(a.mezclar_ruido(senal, 10, 1), a.mezclar_ruido(senal, 10, 1))
    assert not np.array_equal(a.mezclar_ruido(senal, 10, 1), a.mezclar_ruido(senal, 10, 2))


def test_mezclar_ruido_no_modifica_la_senal_original_y_devuelve_int16_dentro_de_rango():
    senal = _seno(amplitud=32000)
    copia = senal.copy()

    r = a.mezclar_ruido(senal, 5, 1)

    assert np.array_equal(senal, copia) and r.dtype == np.int16 and r.shape == senal.shape


def test_una_senal_en_silencio_se_devuelve_igual():
    assert not a.mezclar_ruido(np.zeros(100, dtype=np.int16), 5, 1).any()


def test_escribir_y_leer_son_inversos(tmp_path):
    senal = _seno(n=800)
    ruta = str(tmp_path / "x.wav")

    a.escribir(ruta, senal, 16000)
    parametros, leida = a.leer(ruta)

    assert parametros.framerate == 16000 and parametros.nchannels == 1 and parametros.sampwidth == 2
    assert np.array_equal(leida, senal)


def test_remuestrear_cambia_la_longitud_en_proporcion_y_no_toca_la_misma_tasa():
    senal = _seno(n=1600, tasa=16000)

    assert a.remuestrear(senal, 16000, 16000) is senal
    assert len(a.remuestrear(senal, 16000, 8000)) == 800
    assert len(a.remuestrear(senal, 16000, 22050)) == int(1600 * 22050 / 16000)


def test_las_voces_de_windows_estan_nombradas():
    assert a.HELENA == "Microsoft Helena Desktop" and a.ZIRA == "Microsoft Zira Desktop"


def test_la_medicion_de_reconocimiento_usa_el_modulo_comun_y_no_duplica_la_sintesis():
    import pathlib

    codigo = (pathlib.Path(a.__file__).parent / "medir_reconocimiento_jarvis.py").read_text(encoding="utf-8")

    assert "audio_sintetico" in codigo
    for definicion in ("def sintetizar(", "def leer(", "def escribir(", "def remuestrear(", "def con_ruido("):
        assert definicion not in codigo, definicion
