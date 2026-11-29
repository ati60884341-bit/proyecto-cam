"""Huella por capas: de las pistas que dio un equipo (MAC, puertos, banners, scopes ONVIF...) a un `Dispositivo`.

Cada pista SUMA peso a una marca; solo gana una marca con suficiente evidencia y clara ventaja sobre la segunda. Si las pistas
se contradicen o no alcanzan, la marca es "Desconocida" y `motivos["marca"]` dice por que: NUNCA se elige una al azar. Este
modulo no conoce credenciales ni ONVIF: solo interpreta lo que ya se recolecto."""
import re
from typing import Optional

from app.deteccion import ws_discovery
from app.deteccion.catalogo import Catalogo
from app.deteccion.modelos import Dispositivo, limpiar_texto

# pesos iniciales; se ajustan con el conjunto simulado de la evaluacion (Tarea 11) y se documentan alli
PESOS = {"onvif_info": 3.0, "modelo_regla": 2.5, "scopes": 2.0, "banner": 2.0, "oui": 2.0, "oui_generico": 1.0,
         "puerto": 1.5}
UMBRAL = 2.0              # evidencia minima para nombrar una marca
DIFERENCIA_MINIMA = 1.0   # ventaja minima sobre la segunda marca
CONFIANZA_ALTA = 4.5
PUERTOS_GENERICOS = frozenset({80, 443, 554, 8080, 8554})     # no distinguen ninguna marca

_MAC = re.compile(r"^[0-9A-F]{2}(?::[0-9A-F]{2}){5}$")


def _mac(valor) -> Optional[str]:
    if not isinstance(valor, str):
        return None
    mac = valor.strip().upper().replace("-", ":")
    return mac if _MAC.match(mac) else None


def _puertos(valor) -> list:
    puertos = set()
    for p in valor or []:
        try:
            n = int(p)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= 65535:
            puertos.add(n)
    return sorted(puertos)


def _texto(*partes) -> str:
    return " ".join(limpiar_texto(p) for p in partes if isinstance(p, str))


class _Pistas:
    def __init__(self):
        self.puntos: dict = {}            # marca -> peso acumulado
        self.fuentes: dict = {}           # marca -> [fuentes]

    def sumar(self, marca: str, fuente: str, peso: float):
        self.puntos[marca] = self.puntos.get(marca, 0.0) + peso
        lista = self.fuentes.setdefault(marca, [])
        if fuente not in lista:
            lista.append(fuente)


def _puertos_exclusivos(catalogo: Catalogo) -> dict:
    """{puerto: marca} de los puertos que solo declara UNA marca (y no son genericos)."""
    duenos: dict = {}
    for marca in catalogo.marcas:
        for p in catalogo.config_de(marca)["puertos"]:
            if p not in PUERTOS_GENERICOS:
                duenos.setdefault(p, set()).add(marca)
    return {p: next(iter(m)) for p, m in duenos.items() if len(m) == 1}


def _regla_de_modelo(catalogo: Catalogo, marca: str, modelo: Optional[str]) -> Optional[str]:
    if not modelo:
        return None
    for regla in catalogo.config_de(marca)["modelos"]:
        if re.search(regla["patron"], modelo, re.IGNORECASE):
            return regla["categoria"]
    return None


def identificar(crudo: dict, catalogo: Catalogo) -> Dispositivo:
    ip = limpiar_texto(crudo.get("ip"))
    mac = _mac(crudo.get("mac"))
    puertos = _puertos(crudo.get("puertos"))
    info = crudo.get("onvif_info") or {}
    scopes = ws_discovery.parsear_scopes([s for s in (crudo.get("scopes") or []) if isinstance(s, str)])
    http, rtsp = crudo.get("http") or {}, crudo.get("rtsp") or {}
    tipos = [limpiar_texto(t) for t in (crudo.get("tipos") or []) if isinstance(t, str)] + scopes["type"]
    xaddr = crudo.get("xaddr") if isinstance(crudo.get("xaddr"), str) else None

    modelo = limpiar_texto(info.get("Model")) or scopes["hardware"] or None
    pistas = _Pistas()

    for marca in catalogo.marcas_por_alias(_texto(info.get("Manufacturer"), info.get("Model"))):
        pistas.sumar(marca, "onvif_info", PESOS["onvif_info"])
    for marca in catalogo.marcas_por_alias(_texto(scopes["name"], scopes["hardware"])):
        pistas.sumar(marca, "scopes", PESOS["scopes"])
    textos_banner = _texto(http.get("server"), http.get("titulo"), rtsp.get("server"))
    por_banner = {m for m in catalogo.marcas
                  if any(re.search(p, textos_banner, re.IGNORECASE) for p in catalogo.config_de(m)["banners"])}
    for marca in sorted(por_banner | set(catalogo.marcas_por_alias(textos_banner))):     # una sola vez por marca
        pistas.sumar(marca, "banner", PESOS["banner"])
    marca_oui = catalogo.marca_por_mac(mac) if mac else None
    if marca_oui:
        generico = catalogo.config_de(marca_oui)["oui_generico"]
        pistas.sumar(marca_oui, "oui", PESOS["oui_generico"] if generico else PESOS["oui"])
    exclusivos = _puertos_exclusivos(catalogo)
    for p in puertos:
        if p in exclusivos:
            pistas.sumar(exclusivos[p], "puertos", PESOS["puerto"])
    for marca in catalogo.marcas:
        if _regla_de_modelo(catalogo, marca, modelo):
            pistas.sumar(marca, "modelo_regla", PESOS["modelo_regla"])

    marca, confianza, motivos = _decidir(pistas, catalogo, marca_oui, bool(mac or puertos or scopes["name"] or http or rtsp
                                                                           or info or xaddr or tipos))
    fuentes = pistas.fuentes.get(marca, []) if marca != "Desconocida" else []
    acceso = ("completo" if info else "sin_credenciales" if (xaddr or crudo.get("onvif_auth")) else "sin_onvif")
    if not modelo:
        motivos["modelo"] = ("pide usuario y clave para decir su modelo" if acceso == "sin_credenciales"
                             else "ONVIF apagado o sin usuario y clave: no informa su modelo")
    categoria = _categoria(catalogo, marca, modelo, tipos, int(crudo.get("canales") or 0), puertos, rtsp, motivos)
    url = None
    if marca != "Desconocida" and ip:
        plantillas = catalogo.config_de(marca)["rtsp"]
        url = plantillas[0].format(ip=ip, puerto=554) if plantillas else None
    return Dispositivo(ip=ip, mac=mac, marca=marca, modelo=modelo, categoria=categoria, confianza=confianza,
                       fuentes=fuentes, acceso=acceso, motivos=motivos, puertos=puertos,
                       canales=max(0, int(crudo.get("canales") or 0)), xaddr=limpiar_texto(xaddr, 300) or None,
                       url_rtsp_sugerida=url)


def _decidir(pistas: _Pistas, catalogo: Catalogo, marca_oui, hay_pistas: bool):
    ordenadas = sorted(pistas.puntos.items(), key=lambda x: (-x[1], x[0]))
    motivos: dict = {}
    if not ordenadas:
        if marca_oui is None and not hay_pistas:
            motivos["marca"] = "no responde a ninguna prueba"
        else:
            motivos["marca"] = "las pistas no coinciden con ninguna marca conocida"
        return "Desconocida", "baja", motivos
    mejor, puntos = ordenadas[0]
    segunda = ordenadas[1][1] if len(ordenadas) > 1 else 0.0
    if len(ordenadas) > 1 and puntos - segunda < DIFERENCIA_MINIMA and puntos >= UMBRAL:
        motivos["marca"] = f"pistas contradictorias entre {mejor} y {ordenadas[1][0]}"
        return "Desconocida", "baja", motivos
    if puntos < UMBRAL:
        if marca_oui and catalogo.config_de(marca_oui)["oui_generico"]:
            fabricante = catalogo.config_de(marca_oui)["fabricante_oui"] or marca_oui
            motivos["marca"] = f"la MAC es de {fabricante}: puede ser cualquier producto de ese fabricante"
        else:
            motivos["marca"] = "pistas insuficientes para nombrar la marca"
        return "Desconocida", "baja", motivos
    confianza = "alta" if puntos >= CONFIANZA_ALTA and len(pistas.fuentes[mejor]) >= 2 else "media"
    return mejor, confianza, motivos


def _categoria(catalogo, marca, modelo, tipos, canales, puertos, rtsp, motivos) -> str:
    regla = _regla_de_modelo(catalogo, marca, modelo) if marca != "Desconocida" else None
    if regla:
        return regla
    if any(t.lower() == "networkvideorecorder" for t in tipos):
        return "nvr"
    if canales > 1:
        return "nvr"
    if any(t.lower() in ("networkvideotransmitter", "video_encoder") for t in tipos) or rtsp:
        motivos["categoria"] = "es una camara; si es fija o PTZ se confirma con usuario y clave"
        return "camara"
    motivos["categoria"] = "no se pudo clasificar el equipo"
    return "desconocida"
