import pytest
import speech_recognition as sr

from app.services import voice_service as vs

DOS_ALTERNATIVAS = {"alternative": [{"transcript": "Hola Charles acerca el patio"},
                                    {"transcript": "hola jarvis acerca el patio"}], "final": True}


class ReconocedorFalso:
    """Mismo contrato que sr.Recognizer.recognize_google; puede devolver algo, lanzar, o ejecutar un efecto."""

    def __init__(self, resultado=None, excepcion=None, efecto=None):
        self.resultado = resultado
        self.excepcion = excepcion
        self.efecto = efecto
        self.llamadas = []

    def recognize_google(self, audio, language=None, show_all=False):
        self.llamadas.append((language, show_all))
        if self.efecto:
            self.efecto()
        if self.excepcion:
            raise self.excepcion
        return self.resultado


# ---------------- transcribir ----------------

def test_transcribir_pide_todas_las_hipotesis_y_las_devuelve_en_orden():
    reconocedor = ReconocedorFalso(DOS_ALTERNATIVAS)

    resultado = vs.transcribir(reconocedor, b"audio", "es-PE")

    assert resultado == ["Hola Charles acerca el patio", "hola jarvis acerca el patio"]
    assert reconocedor.llamadas == [("es-PE", True)]


def test_transcribir_quita_duplicados_y_vacias_conservando_el_orden():
    alternativas = {"alternative": [{"transcript": "jarvis sí"}, {"transcript": "  "}, {"transcript": "Jarvis sí"},
                                    {}, {"transcript": "jarvis si"}]}

    assert vs.transcribir(ReconocedorFalso(alternativas), b"", "es-PE") == ["jarvis sí", "jarvis si"]


@pytest.mark.parametrize("resultado", [[], {}, None, {"alternative": []}, "texto suelto"])
def test_transcribir_sin_resultado_devuelve_lista_vacia(resultado):
    assert vs.transcribir(ReconocedorFalso(resultado), b"", "es-PE") == []


def test_transcribir_un_audio_ininteligible_devuelve_lista_vacia():
    assert vs.transcribir(ReconocedorFalso(excepcion=sr.UnknownValueError()), b"", "es-PE") == []


def test_transcribir_propaga_los_errores_reales_para_que_el_hilo_los_informe():
    with pytest.raises(RuntimeError):
        vs.transcribir(ReconocedorFalso(excepcion=RuntimeError("sin internet")), b"", "es-PE")


# ---------------- _atender: emite o descarta ----------------

def _espiar(hilo):
    eventos = {"hipotesis": [], "comando": [], "no_entendido": 0}
    hilo.hipotesis_reconocidas.connect(eventos["hipotesis"].append)
    hilo.no_entendido.connect(lambda: eventos.__setitem__("no_entendido", eventos["no_entendido"] + 1))
    return eventos


def test_atender_emite_las_hipotesis_en_orden_y_ya_no_interpreta():
    hilo = vs.AsistenteVozThread()
    eventos = _espiar(hilo)

    hilo._atender(b"audio", ReconocedorFalso(DOS_ALTERNATIVAS))

    assert eventos["hipotesis"] == [["Hola Charles acerca el patio", "hola jarvis acerca el patio"]]
    assert eventos["no_entendido"] == 0
    assert not hasattr(hilo, "comando_reconocido")       # el camino anterior se retiro (plan 1C)
    assert not hasattr(vs, "hablar")                     # la voz de salida es el GestorDeVoz


def test_atender_sin_hipotesis_emite_no_entendido():
    hilo = vs.AsistenteVozThread()
    eventos = _espiar(hilo)

    hilo._atender(b"audio", ReconocedorFalso([]))

    assert eventos == {"hipotesis": [], "comando": [], "no_entendido": 1}


def test_mientras_jarvis_habla_no_se_emite_nada_ni_siquiera_no_entendido_Review_Focus_1():
    """El microfono capta la propia voz de Jarvis: eso no es una orden ni un error de reconocimiento."""
    hilo = vs.AsistenteVozThread(esta_hablando=lambda: True)
    eventos = _espiar(hilo)
    reconocedor = ReconocedorFalso(DOS_ALTERNATIVAS)

    hilo._atender(b"audio", reconocedor)

    assert eventos == {"hipotesis": [], "comando": [], "no_entendido": 0}
    assert reconocedor.llamadas == []        # ni siquiera se gasta una llamada de reconocimiento


def test_si_jarvis_empieza_a_hablar_mientras_se_transcribe_tambien_se_descarta():
    estado = {"habla": False}
    hilo = vs.AsistenteVozThread(esta_hablando=lambda: estado["habla"])
    eventos = _espiar(hilo)
    reconocedor = ReconocedorFalso(DOS_ALTERNATIVAS, efecto=lambda: estado.update(habla=True))

    hilo._atender(b"audio", reconocedor)

    assert eventos == {"hipotesis": [], "comando": [], "no_entendido": 0}


def test_sin_esta_hablando_equivale_a_nunca_habla():
    hilo = vs.AsistenteVozThread()
    eventos = _espiar(hilo)

    hilo._atender(b"audio", ReconocedorFalso(DOS_ALTERNATIVAS))

    assert len(eventos["hipotesis"]) == 1


def test_atender_propaga_un_error_real_del_reconocedor():
    """El bucle de run() lo atrapa y lo informa por error_reconocimiento."""
    hilo = vs.AsistenteVozThread()

    with pytest.raises(RuntimeError):
        hilo._atender(b"audio", ReconocedorFalso(excepcion=RuntimeError("sin internet")))


# ---------------- revision final (I1): la ventana de escucha ----------------

def test_si_jarvis_hablo_durante_la_escucha_se_descarta_aunque_ya_no_hable():
    """listen() vuelve 0,8 s despues del ultimo sonido: cuando Jarvis acaba de callar, `hablando` ya es False pero
    el audio grabado incluye su voz."""
    consultas = []
    hilo = vs.AsistenteVozThread(esta_hablando=lambda: False,
                                 hablo_desde=lambda t0: consultas.append(t0) or True)
    eventos = _espiar(hilo)
    reconocedor = ReconocedorFalso(DOS_ALTERNATIVAS)

    hilo._atender(b"audio", reconocedor, desde=42.0)

    assert eventos == {"hipotesis": [], "comando": [], "no_entendido": 0}
    assert reconocedor.llamadas == []
    assert consultas == [42.0]


def test_si_empieza_a_hablar_durante_la_transcripcion_tambien_se_descarta_con_la_ventana():
    estado = {"habla": False}
    hilo = vs.AsistenteVozThread(hablo_desde=lambda t0: estado["habla"])
    eventos = _espiar(hilo)
    reconocedor = ReconocedorFalso(DOS_ALTERNATIVAS, efecto=lambda: estado.update(habla=True))

    hilo._atender(b"audio", reconocedor, desde=1.0)

    assert eventos == {"hipotesis": [], "comando": [], "no_entendido": 0}


def test_si_jarvis_no_hablo_en_la_ventana_se_emite_normal():
    hilo = vs.AsistenteVozThread(hablo_desde=lambda t0: False)
    eventos = _espiar(hilo)

    hilo._atender(b"audio", ReconocedorFalso(DOS_ALTERNATIVAS), desde=1.0)

    assert len(eventos["hipotesis"]) == 1


def test_sin_desde_no_se_consulta_la_ventana():
    hilo = vs.AsistenteVozThread(hablo_desde=lambda t0: pytest.fail("no debia consultarse"))
    eventos = _espiar(hilo)

    hilo._atender(b"audio", ReconocedorFalso(DOS_ALTERNATIVAS))

    assert len(eventos["hipotesis"]) == 1


# ---------------- menores 1B: avisar cuando se descarta el audio por la voz propia ----------------

def test_descartar_por_la_voz_propia_avisa_antes_de_transcribir():
    hilo = vs.AsistenteVozThread(esta_hablando=lambda: True)
    avisos = []
    hilo.descartado_por_voz_propia.connect(lambda: avisos.append(1))
    reconocedor = ReconocedorFalso(DOS_ALTERNATIVAS)

    hilo._atender(b"audio", reconocedor)

    assert avisos == [1] and reconocedor.llamadas == []


def test_descartar_por_la_voz_propia_avisa_tambien_si_empieza_a_hablar_durante_la_transcripcion():
    estado = {"habla": False}
    hilo = vs.AsistenteVozThread(esta_hablando=lambda: estado["habla"])
    avisos = []
    hilo.descartado_por_voz_propia.connect(lambda: avisos.append(1))
    eventos = _espiar(hilo)

    hilo._atender(b"audio", ReconocedorFalso(DOS_ALTERNATIVAS, efecto=lambda: estado.update(habla=True)))

    assert avisos == [1] and eventos["hipotesis"] == []


def test_si_no_se_descarta_no_hay_aviso():
    hilo = vs.AsistenteVozThread()
    avisos = []
    hilo.descartado_por_voz_propia.connect(lambda: avisos.append(1))

    hilo._atender(b"audio", ReconocedorFalso(DOS_ALTERNATIVAS))

    assert avisos == []


# ---- volumen real del microfono (lo usa el orbe de Jarvis) ----
def _audio(amplitud, n=1024):
    import numpy as np
    return (np.full(n, amplitud, dtype=np.int16)).tobytes()


def test_el_silencio_da_nivel_cero():
    assert vs.nivel_de_audio(_audio(0)) == 0.0


def test_una_voz_fuerte_da_nivel_uno():
    assert vs.nivel_de_audio(_audio(20000)) == 1.0


def test_una_voz_normal_da_un_nivel_intermedio():
    assert 0.3 < vs.nivel_de_audio(_audio(1500)) < 0.8


def test_sin_datos_el_nivel_es_cero():
    assert vs.nivel_de_audio(b"") == 0.0


def test_el_flujo_con_nivel_avisa_cada_lectura_y_devuelve_los_mismos_datos():
    class Flujo:
        def read(self, n):
            return _audio(1500, n)

        def close(self):
            self.cerrado = True

    niveles = []
    flujo = vs._FlujoConNivel(Flujo(), niveles.append)

    datos = flujo.read(512)

    assert datos == _audio(1500, 512)
    assert niveles == [vs.nivel_de_audio(datos)]
    flujo.close()                                   # el resto del flujo se delega tal cual
    assert flujo._flujo.cerrado is True
