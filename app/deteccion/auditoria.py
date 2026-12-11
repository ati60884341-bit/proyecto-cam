"""Auditoria pasiva de un equipo del radar: mira lo que el equipo ya deja ver SIN enviar una sola clave.

Cada hallazgo lleva textos fijos (el banner del equipo es hostil y nunca se copia). Sin pentesting: ni claves por defecto
ni pruebas activas. Solo redes privadas."""
from dataclasses import dataclass
from typing import Optional

from app.deteccion.escaneo import RedReal
from app.deteccion.red import RangoNoPermitido, es_privada

PUERTOS_AUDITORIA = (21, 23, 80, 443, 554, 8080, 8443)
_ORDEN = {"alta": 0, "media": 1, "baja": 2, "info": 3}


@dataclass
class Hallazgo:
    codigo: str
    gravedad: str                # alta | media | baja | info
    titulo: str
    explicacion: str
    recomendacion: str

    def a_dict(self) -> dict:
        return {"codigo": self.codigo, "gravedad": self.gravedad, "titulo": self.titulo,
                "explicacion": self.explicacion, "recomendacion": self.recomendacion}


_TEXTOS = {
    "rtsp_sin_clave": Hallazgo("rtsp_sin_clave", "alta", "Video RTSP sin clave",
                               "Cualquiera en la red puede ver el video sin usuario ni clave.",
                               "Active la autenticacion RTSP en la camara."),
    "telnet_abierto": Hallazgo("telnet_abierto", "alta", "Telnet abierto",
                               "Telnet envia usuario y clave sin cifrar y suele ser una puerta de entrada.",
                               "Desactive Telnet en la camara."),
    "ftp_abierto": Hallazgo("ftp_abierto", "media", "FTP abierto",
                            "FTP envia usuario y clave sin cifrar.", "Desactive FTP o use SFTP."),
    "web_solo_http": Hallazgo("web_solo_http", "baja", "Administracion web solo por HTTP",
                              "La pagina de administracion viaja sin cifrar: la clave puede verse en la red.",
                              "Active HTTPS en la camara si lo permite."),
    "onvif_sin_clave": Hallazgo("onvif_sin_clave", "info", "ONVIF responde sin clave",
                                "El equipo entrega su marca y modelo a cualquiera en la red.",
                                "Si no lo necesita, exija autenticacion ONVIF."),
}


def auditar(ip: str, puerto_onvif: Optional[int] = None, red=None, cancelar=lambda: False) -> list:
    """Los hallazgos de seguridad de `ip`, del mas grave al menos. Lanza RangoNoPermitido (sin tocar la red) si no es privada."""
    if not es_privada(ip):
        raise RangoNoPermitido("La auditoria solo se hace en redes privadas.")
    red = red or RedReal()
    abiertos = (red.barrer([ip], list(PUERTOS_AUDITORIA), cancelar, lambda *_: None) or {}).get(ip, [])
    codigos = []
    if 554 in abiertos:
        banner = red.rtsp(ip, 554)
        if banner and banner.get("sin_clave"):
            codigos.append("rtsp_sin_clave")
    if 23 in abiertos:
        codigos.append("telnet_abierto")
    if 21 in abiertos:
        codigos.append("ftp_abierto")
    if not {443, 8443} & set(abiertos) and any(p in abiertos and red.http(ip, p) for p in (80, 8080)):
        codigos.append("web_solo_http")
    if puerto_onvif and red.onvif_info_sin_clave(ip, f"http://{ip}:{puerto_onvif}/onvif/device_service"):
        codigos.append("onvif_sin_clave")
    return sorted((_TEXTOS[c] for c in codigos), key=lambda h: _ORDEN[h.gravedad])
