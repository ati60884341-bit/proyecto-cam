"""«Probar con usuario/clave»: recorre los puertos ONVIF comunes hasta que uno responde."""
from app.deteccion import perfil_onvif
from app.services.radar_service import ReintentoCredencialesThread


def correr(perfilar, monkeypatch):
    monkeypatch.setattr("app.deteccion.adaptador.info_desde_perfil", lambda info, perfil: dict(info, perfil=perfil))
    hilo = ReintentoCredencialesThread("192.168.100.242", usuario="u", clave="c", perfilar=perfilar)
    resultados, fallos = [], []
    hilo.resultado.connect(resultados.append)
    hilo.fallo.connect(fallos.append)
    hilo.run()
    return resultados, fallos


def test_un_error_de_perfil_en_un_puerto_cerrado_no_impide_probar_el_siguiente(monkeypatch):
    """Windows en espanol traduce 'conexion rechazada' con otro texto: llega como ErrorPerfil, no como ErrorSinOnvif. La
    Tapo responde en el 2020, que va despues del 80, 8080 y 8899."""
    intentados = []

    def perfilar(ip, puerto, usuario, clave):
        intentados.append(puerto)
        if puerto != 2020:
            raise perfil_onvif.ErrorPerfil("No se pudo leer el perfil ONVIF (ConnectionError).")
        return "perfil-tapo"

    resultados, fallos = correr(perfilar, monkeypatch)

    assert intentados == [80, 8080, 2020]
    assert fallos == [] and resultados[0]["puerto_onvif"] == 2020 and resultados[0]["perfil"] == "perfil-tapo"


def test_usuario_o_clave_incorrectos_detiene_la_busqueda_sin_probar_mas_puertos(monkeypatch):
    intentados = []

    def perfilar(ip, puerto, usuario, clave):
        intentados.append(puerto)
        raise perfil_onvif.ErrorAutenticacion("Usuario o clave incorrectos.")

    resultados, fallos = correr(perfilar, monkeypatch)

    assert intentados == [80] and resultados == [] and fallos == ["Usuario o clave incorrectos."]


def test_si_ningun_puerto_responde_el_mensaje_es_el_del_ultimo_error_de_perfil(monkeypatch):
    def perfilar(ip, puerto, usuario, clave):
        raise perfil_onvif.ErrorPerfil("x")

    resultados, fallos = correr(perfilar, monkeypatch)

    assert resultados == [] and fallos == ["No se pudo leer el perfil (ErrorPerfil)."]
