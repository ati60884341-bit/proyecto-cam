"""Reporte de incidencias en PDF (Tanda 2): lo que ya muestra la pantalla Reportes (por tipo y por zona) mas la lista
de incidencias del periodo. Usa matplotlib (`Figure` + `PdfPages`, sin pyplot: no abre ventanas ni guarda estado
global). Cada reporte es un archivo NUEVO: nunca sobrescribe otro."""
import os
from datetime import datetime, timedelta
from typing import Optional

from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from app.models import incidencia_model

LIMITE_INCIDENCIAS = 200
FILAS_POR_PAGINA = 38
_A4 = (8.27, 11.69)
_COLOR_TIPO = "#3a7bd5"          # los mismos colores de la pantalla Reportes
_COLOR_ZONA = "#d53a3a"
_COLUMNAS = ("Zona", "Tipo", "Fecha y hora", "Atendida")


def _etiqueta(minutos):
    if minutos is None:
        return "hoy"
    if minutos % 60 == 0:
        horas = minutos // 60
        return "última hora" if horas == 1 else f"últimas {horas} horas"
    return "último minuto" if minutos == 1 else f"últimos {minutos} minutos"


def datos_del_reporte(minutos: Optional[int], ahora: datetime, conteo_por_tipo=None, conteo_por_zona=None, listar=None):
    """Los datos del periodo: `minutos` hacia atras desde `ahora`, o HOY (desde la medianoche) si es None. Las
    funciones del modelo se inyectan para probar sin BD. Pide una fila de mas para saber si hubo que recortar."""
    conteo_por_tipo = conteo_por_tipo or incidencia_model.conteo_por_tipo
    conteo_por_zona = conteo_por_zona or incidencia_model.conteo_por_zona
    listar = listar or incidencia_model.listar
    desde = (ahora.replace(hour=0, minute=0, second=0, microsecond=0) if minutos is None
             else ahora - timedelta(minutes=minutos))
    por_tipo = list(conteo_por_tipo(desde=desde, hasta=ahora))
    por_zona = list(conteo_por_zona(desde=desde, hasta=ahora))
    filas = list(listar(limite=LIMITE_INCIDENCIAS + 1, desde=desde, hasta=ahora))
    return {"desde": desde, "hasta": ahora, "etiqueta": _etiqueta(minutos), "por_tipo": por_tipo, "por_zona": por_zona,
            "incidencias": filas[:LIMITE_INCIDENCIAS], "total": sum(int(r["Total"]) for r in por_tipo),
            "truncado": len(filas) > LIMITE_INCIDENCIAS}


def _portada(datos):
    figura = Figure(figsize=_A4)
    figura.text(0.5, 0.95, "Reporte de incidencias", ha="center", fontsize=20, fontweight="bold")
    figura.text(0.5, 0.915, f"Periodo: {datos['etiqueta']} ({datos['desde']:%Y-%m-%d %H:%M} a {datos['hasta']:%Y-%m-%d %H:%M})",
                ha="center", fontsize=11)
    figura.text(0.5, 0.89, f"Total de incidencias: {datos['total']}", ha="center", fontsize=11)
    for posicion, titulo, filas, clave, color in ((0.55, "Incidencias por tipo", datos["por_tipo"], "Tipo", _COLOR_TIPO),
                                                  (0.12, "Incidencias por zona", datos["por_zona"], "Zona", _COLOR_ZONA)):
        ejes = figura.add_axes((0.12, posicion, 0.78, 0.26))
        if filas:
            ejes.bar([str(r[clave]) for r in filas], [r["Total"] for r in filas], color=color)
        else:
            ejes.text(0.5, 0.5, "Sin incidencias en el periodo", ha="center", va="center", transform=ejes.transAxes)
            ejes.set_xticks([])
        ejes.set_title(titulo)
        ejes.yaxis.set_major_locator(MaxNLocator(integer=True))      # son conteos: nada de 2.5 incidencias
        ejes.tick_params(axis="x", rotation=30)
    return figura


def _fecha(valor):
    return f"{valor:%Y-%m-%d %H:%M}" if isinstance(valor, datetime) else str(valor)[:16]


def _pagina_de_tabla(filas, numero, de, truncado):
    figura = Figure(figsize=_A4)
    figura.text(0.5, 0.96, f"Incidencias del periodo (página {numero} de {de})", ha="center", fontsize=13,
                fontweight="bold")
    ejes = figura.add_axes((0.06, 0.06, 0.88, 0.86))
    ejes.axis("off")
    celdas = [[str(f.get("Zona", "")), str(f.get("Tipo", "")), _fecha(f.get("FechaHora", "")),
               "Sí" if f.get("Atendida") else "No"] for f in filas]
    tabla = ejes.table(cellText=celdas, colLabels=_COLUMNAS, loc="upper center", cellLoc="left")
    tabla.auto_set_font_size(False)
    tabla.set_fontsize(9)
    tabla.scale(1, 1.5)
    if truncado and numero == de:
        figura.text(0.5, 0.025, f"Se muestran las {LIMITE_INCIDENCIAS} incidencias más recientes del periodo; hubo más.",
                    ha="center", fontsize=9, style="italic")
    return figura


def _ruta_nueva(carpeta, ahora):
    base = f"reporte_{ahora:%Y%m%d_%H%M%S}"
    candidatos = [f"{base}.pdf"] + [f"{base}_{n}.pdf" for n in range(2, 1000)]
    return [os.path.join(carpeta, nombre) for nombre in candidatos]


def generar_pdf(datos: dict, carpeta: str, ahora: datetime) -> str:
    """Escribe el PDF y devuelve su ruta. Nunca sobrescribe (se crea con 'x'; si el nombre existe, agrega _2, _3...).
    Si algo falla al dibujar no deja un archivo a medias: lo borra y propaga el error."""
    os.makedirs(carpeta, exist_ok=True)
    for ruta in _ruta_nueva(carpeta, ahora):
        try:
            archivo = open(ruta, "xb")
        except FileExistsError:
            continue
        break
    else:
        raise OSError("No hay un nombre libre para el reporte.")
    try:
        with archivo, PdfPages(archivo) as pdf:
            pdf.savefig(_portada(datos))
            filas = datos["incidencias"]
            paginas = [filas[i:i + FILAS_POR_PAGINA] for i in range(0, len(filas), FILAS_POR_PAGINA)]
            for numero, pagina in enumerate(paginas, 1):
                pdf.savefig(_pagina_de_tabla(pagina, numero, len(paginas), datos["truncado"]))
    except BaseException:
        try:
            os.remove(ruta)
        except OSError:
            pass
        raise
    return ruta
