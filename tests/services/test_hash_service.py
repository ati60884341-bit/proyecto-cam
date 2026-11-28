import hashlib

from app.services import hash_service


def _firmado(tmp_path, contenido=b"evidencia"):
    ruta = tmp_path / "foto.jpg"
    ruta.write_bytes(contenido)
    return str(ruta), hashlib.sha256(contenido).hexdigest()


def test_un_archivo_con_su_firma_es_integro(tmp_path):
    ruta, firma = _firmado(tmp_path)

    assert hash_service.verificar_archivo(ruta, firma) == "integra"


def test_la_comparacion_ignora_mayusculas_y_espacios(tmp_path):
    ruta, firma = _firmado(tmp_path)

    assert hash_service.verificar_archivo(ruta, "  " + firma.upper() + " ") == "integra"


def test_un_archivo_modificado_despues_de_firmar_esta_alterado(tmp_path):
    ruta, firma = _firmado(tmp_path)
    (tmp_path / "foto.jpg").write_bytes(b"otra cosa")

    assert hash_service.verificar_archivo(ruta, firma) == "alterada"


def test_un_archivo_inexistente_no_se_encuentra(tmp_path):
    assert hash_service.verificar_archivo(str(tmp_path / "no_existe.jpg"), "abc") == "no_encontrado"


def test_una_carpeta_es_ilegible(tmp_path):
    assert hash_service.verificar_archivo(str(tmp_path), "abc") == "ilegible"
