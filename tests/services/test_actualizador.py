import hashlib
import io

from app.services import actualizador

CONTENIDO = b"instalador de prueba" * 100


class _Respuesta(io.BytesIO):
    def __init__(self, datos):
        super().__init__(datos)
        self.headers = {"Content-Length": str(len(datos))}


def _descargar(monkeypatch, tmp_path, recibido, **esperado):
    monkeypatch.setattr(actualizador.urllib.request, "urlopen", lambda *a, **k: _Respuesta(recibido))
    destino = tmp_path / "Setup.exe"
    hilo = actualizador.HiloDescargarActualizacion("https://ejemplo.test/Setup.exe", str(destino), **esperado)
    listos, fallos = [], []
    hilo.terminado.connect(listos.append)
    hilo.fallo.connect(fallos.append)
    hilo.run()
    return destino, listos, fallos


def test_descarga_completa_e_identica_se_entrega(monkeypatch, tmp_path):
    destino, listos, fallos = _descargar(
        monkeypatch, tmp_path, CONTENIDO,
        tamano=len(CONTENIDO), sha256=hashlib.sha256(CONTENIDO).hexdigest(),
    )

    assert listos == [str(destino)]
    assert fallos == []
    assert destino.read_bytes() == CONTENIDO


def test_descarga_cortada_no_se_entrega_y_se_borra(monkeypatch, tmp_path):
    destino, listos, fallos = _descargar(monkeypatch, tmp_path, CONTENIDO[:500], tamano=len(CONTENIDO))

    assert listos == []
    assert len(fallos) == 1 and "incompleta" in fallos[0]
    assert not destino.exists()


def test_archivo_distinto_al_publicado_no_se_entrega_y_se_borra(monkeypatch, tmp_path):
    alterado = b"X" + CONTENIDO[1:]

    destino, listos, fallos = _descargar(
        monkeypatch, tmp_path, alterado,
        tamano=len(CONTENIDO), sha256=hashlib.sha256(CONTENIDO).hexdigest(),
    )

    assert listos == []
    assert len(fallos) == 1 and "no coincide" in fallos[0]
    assert not destino.exists()


def test_buscar_actualizacion_entrega_la_huella_publicada(monkeypatch):
    monkeypatch.setattr(actualizador, "_pedir_json", lambda url: {
        "tag_name": "v99.0.0",
        "assets": [{"name": "Setup.exe", "browser_download_url": "https://ejemplo.test/Setup.exe",
                    "size": 10, "digest": "sha256:ABC123"}],
    })

    assert actualizador.buscar_actualizacion()["sha256"] == "abc123"


def test_buscar_actualizacion_sin_huella_publicada(monkeypatch):
    monkeypatch.setattr(actualizador, "_pedir_json", lambda url: {
        "tag_name": "v99.0.0",
        "assets": [{"name": "Setup.exe", "browser_download_url": "https://ejemplo.test/Setup.exe",
                    "digest": None}],
    })

    assert actualizador.buscar_actualizacion()["sha256"] == ""


def test_el_dialogo_pide_comprobar_tamano_y_huella(monkeypatch):
    from app.views.UI import dialogo_actualizacion

    pedido = {}

    class _Hilo:
        def __init__(self, url, destino, parent=None, tamano=0, sha256=""):
            pedido.update(tamano=tamano, sha256=sha256)
            self.progreso = self.terminado = self.fallo = self

        def connect(self, *_):
            pass

        def start(self):
            pass

    monkeypatch.setattr(dialogo_actualizacion, "HiloDescargarActualizacion", _Hilo)
    dialogo = dialogo_actualizacion.DialogoActualizacion({
        "version": "99.0.0", "notas": "", "url_instalador": "https://ejemplo.test/Setup.exe",
        "nombre_archivo": "Setup.exe", "tamano": 10, "sha256": "abc123",
    })

    dialogo._iniciar_descarga()

    assert pedido == {"tamano": 10, "sha256": "abc123"}
