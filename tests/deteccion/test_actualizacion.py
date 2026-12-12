"""Radar Fase 2B: actualizar el catalogo desde un archivo firmado. Descarga falsa: ni un paquete real, ni una clave real."""
import json

import pytest

from app.deteccion import actualizacion, firma
from app.deteccion.actualizacion import URL_CATALOGO, URL_FIRMA

FUENTE = "https://ejemplo.org/doc"
PRIVADA, PUBLICA = firma.generar_par()


def catalogo_json(version, **cambios):
    datos = {"version": version, "generado": "2026-12-12", "avisos": [], "oui": {},
             "marcas": {"Hikvision": {"puertos": [{"puerto": 8000, "fuente": FUENTE}]}}}
    datos.update(cambios)
    return json.dumps(datos).encode()


def publicar(contenido, privada=PRIVADA):
    """Lo que habria en GitHub: {url: bytes} con el catalogo y su firma."""
    return {URL_CATALOGO: contenido, URL_FIRMA: firma.firmar(contenido, privada).encode()}


class Descarga:
    def __init__(self, archivos):
        self.archivos, self.llamadas = archivos, []

    def __call__(self, url):
        self.llamadas.append(url)
        return self.archivos.get(url)


@pytest.fixture
def cache(tmp_path):
    return str(tmp_path / "cache.json")


def actualizar(archivos, cache, clave=PUBLICA):
    return actualizacion.actualizar_catalogo(descargar=Descarga(archivos), clave_publica=clave, ruta_cache=cache)


def test_actualiza_con_firma_valida_y_version_mayor(cache):
    r = actualizar(publicar(catalogo_json(5)), cache)

    assert (r.estado, r.version) == ("actualizado", 5) and "5" in r.mensaje
    assert actualizacion.cargar_catalogo(cache, PUBLICA).version == 5


@pytest.mark.parametrize("version", [5, 4, 1])
def test_misma_version_o_menor_es_al_dia_y_no_cambia_la_cache(cache, version):
    actualizar(publicar(catalogo_json(5)), cache)
    antes = open(cache, "rb").read()

    r = actualizar(publicar(catalogo_json(version)), cache)

    assert (r.estado, r.version) == ("al_dia", 5) and open(cache, "rb").read() == antes


def test_firma_valida_con_esquema_invalido_se_rechaza_y_no_toca_la_cache(cache):
    r = actualizar(publicar(catalogo_json(9, marcas={"Hikvision": {"sin": "puertos"}})), cache)

    assert r.estado == "catalogo_invalido"
    assert actualizacion.cargar_catalogo(cache, PUBLICA).version == 1
    import os
    assert not os.path.exists(cache) and not os.path.exists(cache + ".sig")


def test_un_json_que_no_es_json_firmado_es_catalogo_invalido(cache):
    assert actualizar(publicar(b"esto no es json"), cache).estado == "catalogo_invalido"


def test_firma_incorrecta_se_rechaza(cache):
    archivos = publicar(catalogo_json(5))
    archivos[URL_CATALOGO] = catalogo_json(6)            # alterado despues de firmar

    assert actualizar(archivos, cache).estado == "firma_invalida"
    assert actualizar(publicar(catalogo_json(5), privada=firma.generar_par()[0]), cache).estado == "firma_invalida"


@pytest.mark.parametrize("falta", [URL_CATALOGO, URL_FIRMA])
def test_sin_internet_o_firma_ausente_deja_todo_como_esta(cache, falta):
    archivos = publicar(catalogo_json(5))
    archivos[falta] = None

    r = actualizar(archivos, cache)

    assert r.estado == "sin_internet" and r.version == 1


def test_sin_clave_publica_no_descarga_nada(cache, monkeypatch):
    monkeypatch.setattr("app.deteccion.firma.cargar_clave_publica", lambda *a: None)
    descarga = Descarga(publicar(catalogo_json(5)))

    r = actualizacion.actualizar_catalogo(descargar=descarga, ruta_cache=cache)

    assert r.estado == "sin_clave" and descarga.llamadas == []


def test_cache_corrupta_o_con_firma_que_ya_no_valida_se_ignora(cache):
    firma_ok = firma.firmar(catalogo_json(7), PRIVADA)
    casos = [
        (b"{ roto", b"cualquier cosa"),                                                       # JSON ilegible
        (catalogo_json(7), firma.firmar(catalogo_json(7), firma.generar_par()[0]).encode()),  # firmada con otra clave
        (catalogo_json(8), firma_ok.encode()),                                                # JSON nuevo con firma vieja
        (catalogo_json(7), b"no es base64!!"),
    ]
    for contenido, sello in casos:
        open(cache, "wb").write(contenido)
        open(cache + ".sig", "wb").write(sello)

        assert actualizacion.cargar_catalogo(cache, PUBLICA).version == 1


def test_la_cache_valida_pero_no_mayor_que_el_incluido_se_ignora(cache):
    actualizar(publicar(catalogo_json(5)), cache)
    open(cache, "wb").write(catalogo_json(1))
    open(cache + ".sig", "wb").write(firma.firmar(catalogo_json(1), PRIVADA).encode())

    assert actualizacion.cargar_catalogo(cache, PUBLICA).version == 1


def test_sin_cache_ni_clave_se_usa_el_incluido(cache):
    assert actualizacion.cargar_catalogo(cache, None).version >= 1


# ---------------- la descarga ----------------
class Respuesta:
    def __init__(self, estado=200, trozos=(b"hola",)):
        self.status_code, self._trozos, self.leidos, self.cerrada = estado, trozos, 0, False

    def iter_content(self, chunk_size=1):
        for trozo in self._trozos:
            self.leidos += 1
            yield trozo

    def close(self):
        self.cerrada = True


class Get:
    def __init__(self, respuesta=None, error=None):
        self.respuesta, self.error, self.llamadas = respuesta, error, []

    def __call__(self, url, **kwargs):
        self.llamadas.append((url, kwargs))
        if self.error:
            raise self.error
        return self.respuesta


def con_get(monkeypatch, get):
    monkeypatch.setattr("app.deteccion.actualizacion.requests.get", get)
    return get


def test_descargar_solo_acepta_https_y_no_llama_si_no(monkeypatch):
    get = con_get(monkeypatch, Get(Respuesta()))

    assert actualizacion.descargar_https("http://ejemplo.org/x") is None and get.llamadas == []


@pytest.mark.parametrize("estado", [302, 301, 404, 500])
def test_descargar_rechaza_redirecciones_y_errores(monkeypatch, estado):
    respuesta = Respuesta(estado)
    con_get(monkeypatch, Get(respuesta))

    assert actualizacion.descargar_https("https://ejemplo.org/x") is None and respuesta.cerrada


def test_descargar_corta_una_respuesta_enorme_en_cuanto_pasa_el_tope(monkeypatch):
    respuesta = Respuesta(trozos=[b"x" * 60] * 1000)
    con_get(monkeypatch, Get(respuesta))

    assert actualizacion.descargar_https("https://ejemplo.org/x", maximo=100) is None
    assert respuesta.leidos == 2 and respuesta.cerrada                      # no leyo los 1000 trozos


def test_descargar_ante_una_excepcion_devuelve_none(monkeypatch):
    con_get(monkeypatch, Get(error=OSError("sin red")))

    assert actualizacion.descargar_https("https://ejemplo.org/x") is None


def test_descargar_ok_devuelve_los_bytes_sin_redirecciones_ni_parametros(monkeypatch):
    get = con_get(monkeypatch, Get(Respuesta(trozos=[b"ho", b"la"])))

    assert actualizacion.descargar_https("https://ejemplo.org/x") == b"hola"
    url, kwargs = get.llamadas[0]
    assert url == "https://ejemplo.org/x" and kwargs["allow_redirects"] is False and kwargs["stream"] is True
    assert kwargs["timeout"] == actualizacion.TIMEOUT_SEG and "params" not in kwargs and "data" not in kwargs


def test_descargar_corta_si_la_descarga_tarda_mas_que_el_plazo_total(monkeypatch):
    reloj = [0.0]

    class Lenta(Respuesta):
        def iter_content(self, chunk_size=1):
            for trozo in self._trozos:
                self.leidos += 1
                reloj[0] += 10                    # cada trozo tarda 10 s: un servidor que gotea
                yield trozo

    respuesta = Lenta(trozos=[b"x"] * 100)
    monkeypatch.setattr("app.deteccion.actualizacion.time.monotonic", lambda: reloj[0])
    con_get(monkeypatch, Get(respuesta))

    assert actualizacion.descargar_https("https://ejemplo.org/x", plazo=25) is None
    assert respuesta.leidos <= 4 and respuesta.cerrada
