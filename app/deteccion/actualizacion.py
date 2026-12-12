"""Actualizacion del catalogo de huellas desde un archivo FIRMADO publicado en GitHub.

Reglas (spec 6): firma Ed25519 valida, version MAYOR que la vigente y esquema valido (`catalogo.validar`); si algo falla o no
hay internet, se queda con el ultimo catalogo bueno (la cache y, si no hay, el incluido). La descarga es un GET sin
parametros, solo https, sin seguir redirecciones, con tiempo limite y tope de tamano: nunca envia datos de la instalacion.
Sin clave publica configurada la actualizacion esta desactivada y no descarga nada."""
import json
import os
import time
from dataclasses import dataclass
from typing import Optional

import requests

from app.config import BASE_DIR
from app.deteccion import firma
from app.deteccion.catalogo import Catalogo, cargar_incluido, validar

URL_CATALOGO = "https://raw.githubusercontent.com/ati60884341-bit/proyecto-cam/main/catalogo/catalogo_huellas.json"
URL_FIRMA = URL_CATALOGO + ".sig"
RUTA_CACHE = os.path.join(BASE_DIR, "catalogo_huellas_cache.json")      # la firma va en RUTA_CACHE + ".sig"
MAXIMO_BYTES = 2 * 1024 * 1024
TIMEOUT_SEG = 5                      # por lectura: un servidor que goteaba podia alargar la descarga sin limite
PLAZO_TOTAL_SEG = 15                 # tope de TODA la descarga


@dataclass
class ResultadoActualizacion:
    estado: str          # actualizado | al_dia | sin_internet | firma_invalida | catalogo_invalido | sin_clave
    version: int         # la version vigente tras el intento
    mensaje: str         # en español, para la pantalla


def descargar_https(url: str, maximo: int = MAXIMO_BYTES, timeout: float = TIMEOUT_SEG,
                    plazo: float = PLAZO_TOTAL_SEG) -> Optional[bytes]:
    """Los bytes de `url` o None ante cualquier fallo (no https, estado distinto de 200, redireccion, mas de `maximo` bytes o
    de `plazo` segundos en total, red)."""
    if not str(url).startswith("https://"):
        return None
    try:
        respuesta = requests.get(url, timeout=timeout, stream=True, allow_redirects=False,
                                 headers={"User-Agent": "CAM-Catalogo"})
        try:
            if respuesta.status_code != 200:
                return None
            inicio, datos = time.monotonic(), bytearray()
            for trozo in respuesta.iter_content(chunk_size=65536):
                datos += trozo
                if len(datos) > maximo or time.monotonic() - inicio > plazo:
                    return None
            return bytes(datos)
        finally:
            respuesta.close()
    except Exception:
        return None


def _leer_cache(ruta: str, clave: bytes) -> Optional[Catalogo]:
    """El catalogo de la cache si su firma valida con `clave` y cumple el esquema; None si no (nunca lanza)."""
    try:
        with open(ruta, "rb") as f:
            contenido = f.read(MAXIMO_BYTES + 1)
        with open(ruta + ".sig", "rb") as f:
            sello = f.read(1024).decode("ascii").strip()
        if len(contenido) > MAXIMO_BYTES or not firma.verificar_firma(contenido, sello, clave):
            return None
        return validar(json.loads(contenido))
    except Exception:
        return None


def cargar_catalogo(ruta_cache: str = RUTA_CACHE, clave_publica: Optional[bytes] = None) -> Catalogo:
    """El catalogo vigente: el de la cache si es valido y de version MAYOR que el incluido; si no, el incluido. Solo lanza
    si no existe ni el incluido ni una cache valida."""
    clave = clave_publica or firma.cargar_clave_publica()
    cache = _leer_cache(ruta_cache, clave) if clave else None
    try:
        incluido = cargar_incluido()
    except Exception:
        if cache is not None:
            return cache
        raise
    return cache if cache is not None and cache.version > incluido.version else incluido


def _escribir(ruta: str, datos: bytes):
    temporal = ruta + ".tmp"
    with open(temporal, "wb") as f:
        f.write(datos)
    os.replace(temporal, ruta)


def actualizar_catalogo(descargar=descargar_https, clave_publica: Optional[bytes] = None,
                        ruta_cache: str = RUTA_CACHE) -> ResultadoActualizacion:
    clave = clave_publica or firma.cargar_clave_publica()
    if clave is None:
        return ResultadoActualizacion("sin_clave", 0, "La actualización del catálogo está desactivada "
                                                      "(no hay clave pública configurada).")
    vigente = cargar_catalogo(ruta_cache, clave).version
    contenido, sello = descargar(URL_CATALOGO), descargar(URL_FIRMA)
    if contenido is None or sello is None:
        return ResultadoActualizacion("sin_internet", vigente,
                                      f"No se pudo consultar el catálogo; se usa el guardado (versión {vigente}).")
    try:
        firmado = firma.verificar_firma(contenido, sello.decode("ascii").strip(), clave)
    except UnicodeDecodeError:
        firmado = False
    if not firmado:
        return ResultadoActualizacion("firma_invalida", vigente,
                                      "El catálogo descargado no tiene una firma válida: se ignora.")
    try:
        nuevo = validar(json.loads(contenido))
    except Exception:
        return ResultadoActualizacion("catalogo_invalido", vigente,
                                      "El catálogo descargado no cumple el formato: se ignora.")
    if nuevo.version <= vigente:
        return ResultadoActualizacion("al_dia", vigente, f"El catálogo ya está al día (versión {vigente}).")
    os.makedirs(os.path.dirname(os.path.abspath(ruta_cache)), exist_ok=True)
    _escribir(ruta_cache, contenido)
    _escribir(ruta_cache + ".sig", sello)
    return ResultadoActualizacion("actualizado", nuevo.version, f"Catálogo actualizado a la versión {nuevo.version}.")
