"""Radar Fase 2B: firma Ed25519 del catalogo. Nunca lanza ante basura y la clave privada no sale en lo que se imprime."""
import base64
import importlib.util
import os

import pytest

from app.deteccion import firma

CONTENIDO = b'{"version": 2}'


def test_firma_ida_y_vuelta():
    privada, publica = firma.generar_par()

    assert firma.verificar_firma(CONTENIDO, firma.firmar(CONTENIDO, privada), publica) is True


def test_contenido_alterado_o_otra_clave_no_verifican():
    privada, publica = firma.generar_par()
    _, otra_publica = firma.generar_par()
    sello = firma.firmar(CONTENIDO, privada)

    assert firma.verificar_firma(CONTENIDO + b" ", sello, publica) is False
    assert firma.verificar_firma(CONTENIDO, sello, otra_publica) is False


@pytest.mark.parametrize("sello", ["no es base64!!", base64.b64encode(bytes(10)).decode(), None, b"", 5])
def test_una_firma_basura_nunca_lanza(sello):
    _, publica = firma.generar_par()

    assert firma.verificar_firma(CONTENIDO, sello, publica) is False


@pytest.mark.parametrize("clave", [bytes(5), b"", None, "texto"])
def test_una_clave_publica_basura_nunca_lanza(clave):
    privada, _ = firma.generar_par()

    assert firma.verificar_firma(CONTENIDO, firma.firmar(CONTENIDO, privada), clave) is False


def test_cargar_clave_publica(tmp_path):
    _, publica = firma.generar_par()
    bueno, vacio, corto = tmp_path / "a.txt", tmp_path / "b.txt", tmp_path / "c.txt"
    bueno.write_text(base64.b64encode(publica).decode() + "\n")
    vacio.write_text("")
    corto.write_text(base64.b64encode(bytes(10)).decode())

    assert firma.cargar_clave_publica(str(bueno)) == publica
    assert firma.cargar_clave_publica(str(vacio)) is None
    assert firma.cargar_clave_publica(str(corto)) is None
    assert firma.cargar_clave_publica(str(tmp_path / "no_existe.txt")) is None


def test_el_archivo_de_clave_publica_del_repo_se_puede_cargar_o_esta_vacio():
    clave = firma.cargar_clave_publica()

    assert clave is None or len(clave) == 32


def _script():
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "scripts",
                        "firmar_catalogo.py")
    spec = importlib.util.spec_from_file_location("firmar_catalogo", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_el_script_firma_y_verifica_un_archivo(tmp_path, capsys):
    script = _script()
    catalogo = tmp_path / "catalogo_huellas.json"
    catalogo.write_bytes(CONTENIDO)
    clave = tmp_path / "privada.key"

    publica_b64 = script.generar_clave(str(clave))
    privada_b64 = clave.read_text().strip()
    ruta_firma = script.firmar_archivo(str(catalogo), str(clave), str(tmp_path / "salida"))

    assert script.verificar_archivo(str(catalogo), ruta_firma, publica_b64) is True
    catalogo.write_bytes(CONTENIDO + b" ")
    assert script.verificar_archivo(str(catalogo), ruta_firma, publica_b64) is False
    assert privada_b64 not in capsys.readouterr().out and privada_b64 != publica_b64
