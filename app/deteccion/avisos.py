"""Avisos de firmware: «posible vulnerabilidad conocida» como SUGERENCIA, nunca como certeza.

El catalogo incluido no trae avisos (no se inventa ninguno): llegan por la actualizacion firmada, cada uno con su fuente.
Comparacion: se extraen los numeros del firmware y de `firmware_hasta`; se comparan solo los primeros N del firmware
(N = cuantos numeros tiene `firmware_hasta`), asi 'V5.5.82 build 190121' <= '5.5.82'."""
import re
from typing import Optional

from app.deteccion.catalogo import Catalogo
from app.deteccion.modelos import limpiar_texto

MENSAJE_NO_EVALUABLE = "Firmware: no se pudo evaluar (falta usuario y clave)."


def _numeros(texto) -> list:
    return [int(n[:12]) for n in re.findall(r"\d+", str(texto or ""))]


def _afecta(aviso: dict, modelo: str, firmware: list) -> bool:
    if not re.search(aviso["patron_modelo"], modelo, re.IGNORECASE):
        return False
    hasta = _numeros(aviso["firmware_hasta"])
    return (firmware + [0] * len(hasta))[:len(hasta)] <= hasta


def evaluar(catalogo: Catalogo, marca: Optional[str], modelo: Optional[str], firmware: Optional[str]) -> dict:
    """{"estado": "sin_avisos" | "aviso" | "no_evaluable", "avisos": [...]}. Solo cuentan los avisos de esa marca: sin
    avisos para ella no se dice nada (ni siquiera «no se pudo evaluar»)."""
    propios = [a for a in catalogo.avisos if marca and a["marca"].lower() == str(marca).lower()]
    if not propios:
        return {"estado": "sin_avisos", "avisos": []}
    numeros = _numeros(firmware)
    if not modelo or not numeros:
        return {"estado": "no_evaluable", "avisos": []}
    afectan = [a for a in propios if _afecta(a, str(modelo), numeros)]
    return {"estado": "aviso" if afectan else "sin_avisos", "avisos": afectan}


def texto_para_tarjeta(resultado: dict) -> str:
    estado = resultado.get("estado")
    if estado == "no_evaluable":
        return MENSAJE_NO_EVALUABLE
    if estado != "aviso":
        return ""
    return "\n".join(limpiar_texto(
        f"Posible vulnerabilidad conocida (sugerencia, no certeza): {a['id_publico']} — {a['resumen']} "
        f"Fuente: {a['fuente_url']}", 400) for a in resultado["avisos"])
