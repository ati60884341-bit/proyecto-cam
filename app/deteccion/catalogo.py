"""Catalogo de huellas del radar: fabricantes por MAC (OUI), puertos, plantillas RTSP, banners y reglas por modelo.

Todo dato cita su fuente (`https://`). El catalogo INCLUIDO se genera con `scripts/generar_catalogo.py` (la tabla OUI sale
del registro publico del IEEE, no de memoria). Un catalogo mal formado se rechaza entero: nunca se usa a medias."""
import json
import os
import re
from dataclasses import dataclass, field
from typing import Optional

from app.deteccion.modelos import CATEGORIAS

RUTA_INCLUIDO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "catalogo_huellas.json")
MAXIMO_OUI = 5000
MAXIMO_PATRON = 120
MAXIMO_PLANTILLA = 200
PUERTO_ONVIF_POR_DEFECTO = 80

_OUI = re.compile(r"^[0-9A-F]{6}$")
# un grupo que se repite y lleva dentro otro cuantificador o una alternativa ('(a+)+', '(a|aa)+') puede tardar una eternidad
# en fallar (backtracking catastrofico): los patrones llegan del catalogo (ahora tambien por la red) y se evaluan en la interfaz
_PATRON_PELIGROSO = re.compile(r"\((?:\?:)?[^()]*(?:[+*|]|\{\d*,\d*\})[^()]*\)(?:[+*]|\{)")


class CatalogoInvalido(ValueError):
    """El catalogo no cumple el formato: no se usa."""


@dataclass
class Catalogo:
    version: int
    generado: str
    oui: dict
    marcas: dict
    avisos: list = field(default_factory=list)

    def marca_por_mac(self, mac) -> Optional[str]:
        if not isinstance(mac, str):
            return None
        plano = re.sub(r"[^0-9A-Fa-f]", "", mac).upper()
        return self.oui.get(plano[:6]) if len(plano) >= 6 else None

    def marcas_por_alias(self, texto) -> list:
        """Las marcas cuyo nombre aparece (como palabra) en un texto de la red: 'Manufacturer: HIKVISION'."""
        if not isinstance(texto, str) or not texto:
            return []
        plano = texto.lower()
        return [m for m, c in self.marcas.items()
                if any(re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", plano) for a in c.get("alias", []))]

    def config_de(self, marca: str) -> Optional[dict]:
        c = self.marcas.get(marca)
        if c is None:
            return None
        return {"alias": list(c.get("alias", [])), "puertos": [p["puerto"] for p in c["puertos"]],
                "puerto_onvif": c.get("puerto_onvif", PUERTO_ONVIF_POR_DEFECTO),
                "oui_generico": bool(c.get("oui_generico", False)), "fabricante_oui": c.get("fabricante_oui"),
                "rtsp": [r["plantilla"] for r in c.get("rtsp", [])],
                "banners": [b["patron"] for b in c.get("banners", [])],
                "modelos": [dict(m) for m in c.get("modelos", [])]}


def _fuente(entrada, donde):
    fuente = entrada.get("fuente") if isinstance(entrada, dict) else None
    if not isinstance(fuente, str) or not fuente.startswith("https://"):
        raise CatalogoInvalido(f"{donde}: falta la fuente https://")


def _patron(valor, donde):
    if not isinstance(valor, str) or not valor or len(valor) > MAXIMO_PATRON:
        raise CatalogoInvalido(f"{donde}: patron invalido o demasiado largo")
    try:
        re.compile(valor)
    except re.error:
        raise CatalogoInvalido(f"{donde}: el patron no compila") from None
    if _PATRON_PELIGROSO.search(valor):
        raise CatalogoInvalido(f"{donde}: el patron repite un grupo con cuantificadores o alternativas (puede congelar el radar)")


def _puerto(valor, donde):
    if not isinstance(valor, int) or isinstance(valor, bool) or not 1 <= valor <= 65535:
        raise CatalogoInvalido(f"{donde}: puerto fuera de 1-65535")


def _texto(valor, maximo, donde):
    if not isinstance(valor, str) or not 0 < len(valor) <= maximo:
        raise CatalogoInvalido(f"{donde}: texto vacio o de mas de {maximo} caracteres")


def numeros_de_version(texto) -> list:
    """Los numeros de una version o de un texto de firmware ('V5.5.82 build 190121' -> [5, 5, 82, 190121])."""
    return [int(n[:12]) for n in re.findall(r"\d+", str(texto or ""))]


def comparar_version(actual: list, limite: list) -> int:
    """-1, 0 o 1: se comparan solo los primeros N numeros de `actual` (N = cuantos tiene `limite`, rellenando con ceros), asi
    'V5.5.82 build 190121' es igual a '5.5.82' y no mayor."""
    n = len(limite)
    recortado = (list(actual) + [0] * n)[:n]
    return (recortado > limite) - (recortado < limite)


def _limite_de_firmware(aviso, campo):
    """Los numeros del limite `campo` del aviso, o None si no viene; lanza CatalogoInvalido si viene mal."""
    if aviso.get(campo) is None:
        return None
    _texto(aviso[campo], 40, f"avisos.{campo}")
    numeros = numeros_de_version(aviso[campo])
    if not numeros:
        raise CatalogoInvalido(f"avisos.{campo}: debe llevar numeros")
    return numeros


def _aviso(aviso, marcas):
    """Un aviso de firmware: {marca, patron_modelo, id_publico, resumen, fuente_url} y los limites del firmware afectado:
    exactamente UNO de `firmware_hasta` (igual o menor que, inclusivo) o `firmware_antes_de` (estrictamente menor que), y
    opcionalmente `firmware_desde` (igual o mayor que)."""
    if not isinstance(aviso, dict) or not isinstance(aviso.get("marca"), str) or aviso["marca"] not in marcas:
        raise CatalogoInvalido("avisos: cada aviso debe ser un objeto con una marca del catalogo")
    _patron(aviso.get("patron_modelo"), "avisos.patron_modelo")
    hasta = _limite_de_firmware(aviso, "firmware_hasta")
    antes_de = _limite_de_firmware(aviso, "firmware_antes_de")
    desde = _limite_de_firmware(aviso, "firmware_desde")
    if (hasta is None) == (antes_de is None):
        raise CatalogoInvalido("avisos: debe llevar firmware_hasta o firmware_antes_de, uno solo")
    if desde is not None:
        orden = comparar_version(desde, hasta if hasta is not None else antes_de)
        if orden > 0 or (antes_de is not None and orden == 0):
            raise CatalogoInvalido("avisos.firmware_desde: el rango de firmware afectado queda vacio")
    _texto(aviso.get("id_publico"), 40, "avisos.id_publico")
    _texto(aviso.get("resumen"), 300, "avisos.resumen")
    _fuente({"fuente": aviso.get("fuente_url")}, "avisos")


def validar(datos) -> Catalogo:
    if not isinstance(datos, dict):
        raise CatalogoInvalido("el catalogo debe ser un objeto")
    version = datos.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version <= 0:
        raise CatalogoInvalido("version debe ser un entero positivo")
    marcas = datos.get("marcas")
    if not isinstance(marcas, dict):
        raise CatalogoInvalido("marcas debe ser un objeto")
    for nombre, config in marcas.items():
        if not isinstance(config, dict) or not isinstance(config.get("puertos"), list):
            raise CatalogoInvalido(f"{nombre}: falta la lista de puertos")
        for p in config["puertos"]:
            _puerto(p.get("puerto") if isinstance(p, dict) else None, f"{nombre}.puertos")
            _fuente(p, f"{nombre}.puertos")
        if "fabricante_oui" in config and (not isinstance(config["fabricante_oui"], str)
                                           or not 0 < len(config["fabricante_oui"]) <= 60):
            raise CatalogoInvalido(f"{nombre}.fabricante_oui invalido")
        if "puerto_onvif" in config:
            _puerto(config["puerto_onvif"], f"{nombre}.puerto_onvif")
        for r in config.get("rtsp", []):
            plantilla = r.get("plantilla") if isinstance(r, dict) else None
            if not isinstance(plantilla, str) or not plantilla.startswith("rtsp://") or len(plantilla) > MAXIMO_PLANTILLA:
                raise CatalogoInvalido(f"{nombre}.rtsp: plantilla invalida")
            _fuente(r, f"{nombre}.rtsp")
        for b in config.get("banners", []):
            _patron(b.get("patron") if isinstance(b, dict) else None, f"{nombre}.banners")
            _fuente(b, f"{nombre}.banners")
        for m in config.get("modelos", []):
            _patron(m.get("patron") if isinstance(m, dict) else None, f"{nombre}.modelos")
            if m.get("categoria") not in CATEGORIAS:
                raise CatalogoInvalido(f"{nombre}.modelos: categoria desconocida")
            _fuente(m, f"{nombre}.modelos")
    oui = datos.get("oui", {})
    if not isinstance(oui, dict) or len(oui) > MAXIMO_OUI:
        raise CatalogoInvalido("oui invalido o con demasiadas entradas")
    for prefijo, marca in oui.items():
        if not _OUI.match(str(prefijo)) or marca not in marcas:
            raise CatalogoInvalido(f"oui: entrada invalida {prefijo!r}")
    avisos = datos.get("avisos", [])
    if not isinstance(avisos, list):
        raise CatalogoInvalido("avisos debe ser una lista")
    for aviso in avisos:
        _aviso(aviso, marcas)
    return Catalogo(version=version, generado=str(datos.get("generado", "")), oui=dict(oui), marcas=dict(marcas),
                    avisos=list(avisos))


def cargar_incluido() -> Catalogo:
    with open(RUTA_INCLUIDO, encoding="utf-8") as f:
        return validar(json.load(f))
