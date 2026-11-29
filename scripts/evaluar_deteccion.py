"""Evaluacion del radar sobre dispositivos SIMULADOS (scripts/data/dispositivos_simulados.json).

No hay equipos reales: cada dispositivo es una simulacion escrita por el implementador (con prefijos MAC reales del registro del
IEEE y datos de fabricante citados cuando existen; el resto se marca `sintetico`). Mide marca, modelo y categoria por escenario
(sin clave, con clave, ONVIF apagado). Para cada campo distingue: correcto, por confirmar (el sistema dijo que no lo sabe, que
es lo honesto) y erroneo (dijo algo distinto de lo cierto: lo grave).

Uso: python scripts/evaluar_deteccion.py   (escribe docs/resultados/evaluacion_deteccion.md)"""
import json
import os
import sys
from datetime import date

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from app.deteccion import huella  # noqa: E402
from app.deteccion.catalogo import cargar_incluido  # noqa: E402
from app.deteccion.modelos import Capacidades  # noqa: E402
from app.services.registro_camaras_service import _categoria  # noqa: E402

DATOS = os.path.join(RAIZ, "scripts", "data", "dispositivos_simulados.json")
REPORTE = os.path.join(RAIZ, "docs", "resultados", "evaluacion_deteccion.md")
CAMPOS = ("marca", "modelo", "categoria")
ESCENARIOS = ("sin_clave", "con_clave", "onvif_apagado")
FRASE_DE_LIMITE = "simulación escrita por el implementador"


def obtener(item: dict, catalogo) -> dict:
    """Lo que el sistema concluye de un dispositivo simulado. Con credenciales la categoria sale de las capacidades leidas."""
    d = huella.identificar(dict(item["crudo"]), catalogo)
    categoria = d.categoria
    if "perfil" in item:
        p = item["perfil"]
        categoria = _categoria(d, Capacidades(ptz=p["ptz"], ptz_zoom=p["ptz"], canales=p.get("canales", 1)))
    return {"marca": d.marca, "modelo": d.modelo, "categoria": categoria}


def clasificar(campo: str, esperado, obtenido) -> str:
    """'correcto' | 'por_confirmar' (dijo que no lo sabe) | 'erroneo' (dijo algo distinto de lo cierto)."""
    if campo == "marca":
        if obtenido == esperado:
            return "correcto"
        return "por_confirmar" if obtenido == "Desconocida" else "erroneo"
    if campo == "modelo":
        if esperado is None:
            return "correcto" if obtenido is None else "erroneo"
        if obtenido is None:
            return "por_confirmar"
        return "correcto" if str(obtenido).casefold() == str(esperado).casefold() else "erroneo"
    if obtenido == esperado:
        return "correcto"
    return "por_confirmar" if obtenido in ("camara", "desconocida") else "erroneo"


def evaluar(items: list, catalogo) -> dict:
    por_campo = {c: {e: {"total": 0, "correctos": 0, "por_confirmar": 0, "erroneos": 0} for e in ESCENARIOS} for c in CAMPOS}
    errores, por_confirmar = [], []
    for item in items:
        obtenido = obtener(item, catalogo)
        for campo in CAMPOS:
            resultado = clasificar(campo, item["esperado"][campo], obtenido[campo])
            celda = por_campo[campo][item["escenario"]]
            celda["total"] += 1
            celda[{"correcto": "correctos", "por_confirmar": "por_confirmar", "erroneo": "erroneos"}[resultado]] += 1
            registro = {"id": item["id"], "escenario": item["escenario"], "campo": campo, "esperado": item["esperado"][campo],
                        "obtenido": obtenido[campo]}
            if resultado == "erroneo":
                errores.append(registro)
            elif resultado == "por_confirmar":
                por_confirmar.append(registro)
    return {"total": len(items), "por_campo": por_campo, "errores": errores, "por_confirmar": por_confirmar}


def _fila(celda):
    t = celda["total"] or 1
    return (f"{celda['correctos']}/{celda['total']} ({celda['correctos'] / t:.0%}) | {celda['por_confirmar']} | "
            f"{celda['erroneos']}")


def reporte(resultado: dict, catalogo, items: list) -> str:
    marcas = sorted({i["esperado"]["marca"] for i in items if i["esperado"]["marca"] != "Desconocida"})
    lineas = [
        "# Evaluación del radar de cámaras (dispositivos simulados)", "",
        f"Generado el {date.today().isoformat()} con el catálogo v{catalogo.version} ({catalogo.generado}).", "",
        f"> **Esto es una {FRASE_DE_LIMITE}**, no la precisión sobre equipos reales: no hay equipos. Los prefijos MAC son reales "
        "(registro público del IEEE) y los puertos citan su fuente; los demás datos (scopes, banners, modelos) son simulados "
        "y los ítems `sintetico` lo declaran. La precisión sobre equipos reales **no está medida**: la guía "
        "`docs/resultados/prueba_manual_deteccion.md` queda lista para hacerlo.", "",
        f"{resultado['total']} dispositivos simulados de {len(marcas)} marcas ({', '.join(marcas)}). "
        "«Por confirmar» = el sistema dijo que no lo sabe (lo honesto); «erróneo» = dijo algo distinto de lo cierto (lo grave).",
        ""]
    for campo in CAMPOS:
        lineas += [f"## {campo.capitalize()}", "", "| Escenario | Correctos | Por confirmar | Erróneos |", "|---|---|---|---|"]
        for escenario in ESCENARIOS:
            lineas.append(f"| {escenario} | {_fila(resultado['por_campo'][campo][escenario])} |")
        lineas.append("")
    erroneos_marca = [e for e in resultado["errores"] if e["campo"] == "marca"]
    lineas += [f"**Marcas erróneas (nombrar una marca que no es): {len(erroneos_marca)}.**", ""]
    if resultado["errores"]:
        lineas += ["### Errores", "", "| Dispositivo | Campo | Esperado | Obtenido |", "|---|---|---|---|"]
        lineas += [f"| {e['id']} | {e['campo']} | {e['esperado']} | {e['obtenido']} |" for e in resultado["errores"]]
        lineas.append("")
    lineas += ["### Lo que el sistema declaró no saber", "", "| Dispositivo | Campo | Esperado | Obtenido |", "|---|---|---|---|"]
    lineas += [f"| {e['id']} | {e['campo']} | {e['esperado']} | {e['obtenido']} |" for e in resultado["por_confirmar"]]
    lineas += ["", "## Pesos usados", "",
               f"`PESOS` = {huella.PESOS}; `UMBRAL` = {huella.UMBRAL}; `DIFERENCIA_MINIMA` = {huella.DIFERENCIA_MINIMA}; "
               f"`CONFIANZA_ALTA` = {huella.CONFIANZA_ALTA}. Se eligieron antes de armar este conjunto y **no se ajustaron "
               "para que las cifras salieran bien** (ajustar pesos con un conjunto escrito por el mismo autor sería circular).",
               "", "## Límites", "",
               "- Sin clave, el modelo y el tipo exacto casi nunca se conocen: lo normal es «por confirmar».",
               "- Sin reglas de modelo verificadas, un DVR no se distingue de un NVR.",
               "- Las analógicas solo aparecen como canales de su DVR (se conocen con credenciales).",
               "- Imou no tiene prefijo MAC propio en el registro del IEEE: sin ONVIF ni otra pista queda como Desconocida.",
               "- Las cámaras de nube sin ONVIF no se ven en la red.", ""]
    return "\n".join(lineas)


def main() -> int:
    with open(DATOS, encoding="utf-8") as f:
        items = json.load(f)
    catalogo = cargar_incluido()
    resultado = evaluar(items, catalogo)
    os.makedirs(os.path.dirname(REPORTE), exist_ok=True)
    with open(REPORTE, "w", encoding="utf-8") as f:
        f.write(reporte(resultado, catalogo, items))
    print(f"Reporte escrito en {REPORTE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
