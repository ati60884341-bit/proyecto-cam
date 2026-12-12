"""Firma Ed25519 del catalogo de huellas actualizable.

La clave PUBLICA va dentro de la app (`datos/clave_publica_catalogo.txt`, base64 de 32 bytes); la PRIVADA la guarda el
mantenedor fuera del repo. La firma se guarda en base64. `verificar_firma` nunca lanza: ante cualquier problema es False."""
import base64
import os
from typing import Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

RUTA_CLAVE_PUBLICA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "clave_publica_catalogo.txt")
_CRUDO = dict(encoding=serialization.Encoding.Raw)


def generar_par() -> tuple:
    """(privada, publica): 32 bytes crudos cada una."""
    privada = Ed25519PrivateKey.generate()
    return (privada.private_bytes(format=serialization.PrivateFormat.Raw, encryption_algorithm=serialization.NoEncryption(),
                                  **_CRUDO),
            privada.public_key().public_bytes(format=serialization.PublicFormat.Raw, **_CRUDO))


def firmar(contenido: bytes, clave_privada: bytes) -> str:
    return base64.b64encode(Ed25519PrivateKey.from_private_bytes(clave_privada).sign(contenido)).decode("ascii")


def verificar_firma(contenido: bytes, firma_b64, clave_publica) -> bool:
    try:
        sello = base64.b64decode(firma_b64, validate=True)
        Ed25519PublicKey.from_public_bytes(clave_publica).verify(sello, contenido)
        return True
    except Exception:
        return False


def cargar_clave_publica(ruta: str = RUTA_CLAVE_PUBLICA) -> Optional[bytes]:
    """Los 32 bytes de la clave publica, o None si falta, esta vacia o no es valida (la actualizacion queda desactivada)."""
    try:
        with open(ruta, encoding="ascii") as f:
            clave = base64.b64decode(f.read().strip(), validate=True)
    except Exception:
        return None
    return clave if len(clave) == 32 else None
