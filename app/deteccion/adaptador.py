"""Une el motor de deteccion por capas con la interfaz animada del radar (tarjetas): traduce lo que descubre el motor al
diccionario que muestran las tarjetas y que llevan los botones «Agregar como camara / como DVR-NVR». Logica pura: sin Qt ni red."""
from typing import Optional
from urllib.parse import urlparse

from app.deteccion.modelos import Dispositivo, limpiar_texto

TIPOS = {"fija": "Cámara fija", "ptz": "Cámara PTZ", "camara": "Cámara (tipo por confirmar)", "nvr": "NVR", "dvr": "DVR",
         "canal_dvr": "Canal de DVR/NVR", "desconocida": "Equipo sin identificar"}
ACCESOS = {"completo": "Acceso completo", "sin_credenciales": "Pide usuario y clave", "sin_onvif": "ONVIF no disponible"}
# las marcas que ofrece el desplegable de «Camaras»; cualquier otra entra como "Generico"
MARCAS_DE_LA_APP = ("Hikvision", "Dahua", "Tapo", "Imou", "EZVIZ", "Reolink", "Uniview", "Axis", "Hanwha", "Amcrest")
PUERTO_ONVIF_POR_OMISION = 80


def _puerto_de(xaddr: Optional[str]) -> Optional[int]:
    try:
        partes = urlparse(xaddr or "")
        return (partes.port or PUERTO_ONVIF_POR_OMISION) if partes.hostname else None
    except ValueError:
        return None


def marca_para_la_app(marca: Optional[str]) -> str:
    return marca if marca in MARCAS_DE_LA_APP else "Generico"


def es_grabador(info: dict) -> bool:
    return info.get("categoria") in ("nvr", "dvr") or int(info.get("canales_detectados") or 1) > 1


def info_desde_dispositivo(d: dict) -> dict:
    """`Dispositivo.a_dict()` -> la ficha que muestra la tarjeta. Nunca lleva credenciales."""
    categoria = d.get("categoria") or "desconocida"
    marca = limpiar_texto(d.get("marca")) or "Desconocida"
    canales = int(d.get("canales") or 0)
    if categoria in ("nvr", "dvr"):
        canales = max(canales, 2)
    return {
        "ip": d["ip"], "mac": d.get("mac"), "puerto_onvif": _puerto_de(d.get("xaddr")),
        "marca": marca, "marca_app": marca_para_la_app(marca), "modelo": limpiar_texto(d.get("modelo")) or "Desconocido",
        "firmware": "", "numero_serie": "", "canales_detectados": max(1, canales),
        "tipo_estimado": TIPOS.get(categoria, TIPOS["desconocida"]),
        "metodo": ", ".join(str(f) for f in (d.get("fuentes") or [])) or "Radar",
        "categoria": categoria, "acceso": d.get("acceso") or "sin_onvif", "confianza": d.get("confianza") or "baja",
        "motivos": {k: limpiar_texto(v) for k, v in (d.get("motivos") or {}).items()},
        "tiene_ptz": categoria == "ptz" or None,
    }


def info_desde_perfil(base: dict, perfil) -> dict:
    """La ficha de `base` completada con lo que dijo el equipo tras darle usuario y clave (`PerfilOnvif`)."""
    from app.services import registro_camaras_service as registro      # evita un ciclo al importar

    dispositivo = Dispositivo(ip=base["ip"], marca=base.get("marca") or "Desconocida",
                              categoria=base.get("categoria") or "desconocida")
    caps, marca, modelo = registro._datos(dispositivo, perfil)
    categoria = registro._categoria(dispositivo, caps)
    info = dict(base)
    info.update({
        "marca": marca, "marca_app": marca_para_la_app(marca), "modelo": modelo or "Desconocido",
        "firmware": (caps.firmware if caps else None) or base.get("firmware") or "",
        "canales_detectados": max(1, caps.canales if caps else base.get("canales_detectados") or 1),
        "categoria": categoria, "tipo_estimado": TIPOS.get(categoria, TIPOS["desconocida"]), "acceso": "completo",
        "tiene_ptz": bool(caps.ptz) if caps else base.get("tiene_ptz"), "metodo": "ONVIF con usuario y clave",
        "motivos": {},
    })
    return info
