"""Modelos del radar de camaras: lo que se descubre (`Dispositivo`) y lo que una camara sabe hacer (`Capacidades`).

Todo lo que llega de la red es HOSTIL (un equipo cualquiera puede decir lo que quiera): `limpiar_texto` lo recorta y le
quita los caracteres de control; la interfaz lo muestra siempre como texto plano. Ningun modelo guarda credenciales."""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

CATEGORIAS = ("fija", "ptz", "camara", "nvr", "dvr", "canal_dvr", "desconocida")
ACCESOS = ("completo", "sin_credenciales", "sin_onvif")
MAXIMO_TEXTO = 100

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def limpiar_texto(valor, maximo: int = MAXIMO_TEXTO) -> str:
    """Texto de la red listo para guardar y mostrar: sin caracteres de control, sin espacios de mas y de `maximo`
    caracteres a lo sumo. Quita solo caracteres de control; el HTML queda tal cual (se muestra como texto plano)."""
    if valor is None:
        return ""
    return _CONTROL.sub("", str(valor)).strip()[:maximo]


@dataclass
class Dispositivo:
    ip: str
    mac: Optional[str] = None
    marca: str = "Desconocida"
    modelo: Optional[str] = None
    categoria: str = "desconocida"
    confianza: str = "baja"                      # alta | media | baja
    fuentes: list = field(default_factory=list)
    acceso: str = "sin_onvif"
    motivos: dict = field(default_factory=dict)  # campo -> por que no se pudo saber
    puertos: list = field(default_factory=list)
    canales: int = 0
    xaddr: Optional[str] = None
    url_rtsp_sugerida: Optional[str] = None

    def a_dict(self) -> dict:
        """Para la interfaz y los logs: nunca contiene credenciales (el modelo no las guarda)."""
        return {"ip": self.ip, "mac": self.mac, "marca": self.marca, "modelo": self.modelo, "categoria": self.categoria,
                "confianza": self.confianza, "fuentes": list(self.fuentes), "acceso": self.acceso,
                "motivos": dict(self.motivos), "puertos": list(self.puertos), "canales": self.canales,
                "xaddr": self.xaddr, "url_rtsp_sugerida": self.url_rtsp_sugerida}


@dataclass
class Capacidades:
    ptz: bool = False
    ptz_zoom: bool = False
    canales: int = 1
    firmware: Optional[str] = None
    hora_camara_utc: Optional[datetime] = None
    perfiles: list = field(default_factory=list)

    def a_dict(self) -> dict:
        return {"ptz": self.ptz, "ptz_zoom": self.ptz_zoom, "canales": self.canales, "firmware": self.firmware,
                "hora_camara_utc": self.hora_camara_utc.isoformat() if self.hora_camara_utc else None,
                "perfiles": [dict(p) for p in self.perfiles]}

    @classmethod
    def desde_dict(cls, datos) -> Optional["Capacidades"]:
        """None si no hay datos (camara anterior a esta funcion: se comporta como siempre)."""
        if datos is None:
            return None
        hora = datos.get("hora_camara_utc")
        try:
            hora = datetime.fromisoformat(hora) if hora else None
        except (TypeError, ValueError):
            hora = None
        return cls(ptz=bool(datos.get("ptz")), ptz_zoom=bool(datos.get("ptz_zoom")), canales=int(datos.get("canales", 1)),
                   firmware=datos.get("firmware"), hora_camara_utc=hora, perfiles=list(datos.get("perfiles") or []))


def nombre_equipo(marca, modelo):
    """«Marca Modelo» sin repetir la marca cuando el modelo ya empieza por ella (Tapo reporta «Tapo C510W»)."""
    marca, modelo = (marca or "").strip(), (modelo or "").strip()
    if marca and f"{modelo} ".lower().startswith(f"{marca} ".lower()):
        return modelo
    return f"{marca} {modelo}".strip()
