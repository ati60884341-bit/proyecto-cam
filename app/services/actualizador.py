"""Busca si hay una version mas nueva publicada como GitHub Release de este
mismo repositorio, y la descarga. Sin dependencias nuevas: solo
urllib/json de la libreria estandar (igual criterio que el Radar de
camaras y el diagnostico de red)."""

import hashlib
import json
import os
import urllib.error
import urllib.request

from PySide6.QtCore import QThread, Signal

from app.version import VERSION

REPOSITORIO = "ati60884341-bit/proyecto-cam"
URL_ULTIMA_RELEASE = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
TIMEOUT_SEG = 5


def _version_a_tupla(texto):
    texto = (texto or "").strip().lstrip("vV")
    partes = []
    for trozo in texto.split("."):
        numero = "".join(c for c in trozo if c.isdigit())
        partes.append(int(numero) if numero else 0)
    while len(partes) < 3:
        partes.append(0)
    return tuple(partes[:3])


def _pedir_json(url):
    peticion = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "ProyectoCAM-actualizador"},
    )
    with urllib.request.urlopen(peticion, timeout=TIMEOUT_SEG) as respuesta:
        return json.loads(respuesta.read().decode("utf-8"))


def buscar_actualizacion():
    """None si no hay actualizacion disponible - incluye los casos "no hay
    internet", "GitHub no responde" y "todavia no se publico ninguna
    release" (nunca interrumpe el login por esto). Si hay una version mas
    nueva que la instalada (VERSION) Y esa release tiene un instalador
    .exe adjunto, devuelve:
    {"version": "1.2.0", "notas": str, "url_instalador": str,
     "nombre_archivo": str, "tamano": int, "sha256": str}"""
    try:
        datos = _pedir_json(URL_ULTIMA_RELEASE)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, OSError):
        return None

    version_remota = datos.get("tag_name", "")
    if _version_a_tupla(version_remota) <= _version_a_tupla(VERSION):
        return None

    instalador = next(
        (a for a in datos.get("assets", []) if a.get("name", "").lower().endswith(".exe")), None,
    )
    if instalador is None:
        return None  # release sin instalador adjunto: no hay de donde bajarlo

    return {
        "version": version_remota.lstrip("vV"),
        "notas": datos.get("body") or "",
        "url_instalador": instalador["browser_download_url"],
        "nombre_archivo": instalador["name"],
        "tamano": instalador.get("size", 0),
        # huella que calcula GitHub al subir el archivo ("sha256:<hex>")
        "sha256": (instalador.get("digest") or "").lower().removeprefix("sha256:"),
    }


class HiloBuscarActualizacion(QThread):
    """Corre buscar_actualizacion() fuera del hilo de la UI: es una llamada
    de red, no debe congelar el programa ni atrasar el login mientras
    responde (o mientras se queda esperando el timeout)."""

    encontrada = Signal(dict)
    sin_novedad = Signal()

    def run(self):
        info = buscar_actualizacion()
        if info:
            self.encontrada.emit(info)
        else:
            self.sin_novedad.emit()


class HiloDescargarActualizacion(QThread):
    progreso = Signal(int, int)  # bytes leidos, bytes totales (0 si no se informo)
    terminado = Signal(str)      # ruta local del instalador ya descargado
    fallo = Signal(str)

    def __init__(self, url, destino, parent=None, tamano=0, sha256=""):
        super().__init__(parent)
        self.url = url
        self.destino = destino
        self.tamano = tamano
        self.sha256 = sha256

    def run(self):
        try:
            peticion = urllib.request.Request(self.url, headers={"User-Agent": "ProyectoCAM-actualizador"})
            os.makedirs(os.path.dirname(self.destino), exist_ok=True)
            with urllib.request.urlopen(peticion, timeout=15) as respuesta:
                total = int(respuesta.headers.get("Content-Length") or 0)
                leidos = 0
                huella = hashlib.sha256()
                with open(self.destino, "wb") as archivo:
                    while True:
                        bloque = respuesta.read(256 * 1024)
                        if not bloque:
                            break
                        archivo.write(bloque)
                        huella.update(bloque)
                        leidos += len(bloque)
                        self.progreso.emit(leidos, total)
            self._comprobar(leidos, huella.hexdigest())
            self.terminado.emit(self.destino)
        except Exception as exc:
            self.fallo.emit(str(exc))

    def _comprobar(self, leidos, huella):
        """Una conexion cortada no da error al leer: sin esto se ejecutaria
        un instalador a medias."""
        if self.tamano and leidos != self.tamano:
            motivo = "La descarga quedo incompleta. Intente de nuevo."
        elif self.sha256 and huella != self.sha256:
            motivo = "El archivo descargado no coincide con el publicado. Intente de nuevo."
        else:
            return
        os.remove(self.destino)
        raise ValueError(motivo)
