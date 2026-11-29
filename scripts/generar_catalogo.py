"""Genera `app/deteccion/datos/catalogo_huellas.json`.

La tabla OUI (prefijo de MAC -> fabricante) sale del CSV publico del IEEE (https://standards-oui.ieee.org/oui/oui.csv),
filtrada a los fabricantes de video: NO se escribe de memoria. Los puertos y plantillas RTSP de cada marca se escriben aqui
a mano y CADA UNO lleva la URL de su fuente; un dato sin fuente verificada no se incluye (lo que falta: banners y reglas por
modelo, hasta verificarlos).

Uso: python scripts/generar_catalogo.py --oui oui.csv [--salida RUTA] [--version N] [--fecha AAAA-MM-DD]"""
import argparse
import csv
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.deteccion.catalogo import RUTA_INCLUIDO, validar  # noqa: E402

_HIK = "https://www.hikvision.com/content/dam/hikvision/ca/bulletin/technical-bulletin/camera/port_forwarding.pdf"
_HIK_RTSP = "https://supportusa.hikvision.com/support/solutions/articles/17000129064-how-do-i-get-my-rtsp-stream-"
_DAHUA_RTSP = "https://dahuawiki.com/Remote_Access/RTSP_via_VLC"
_DAHUA_PUERTOS = "https://alskyline.com/kb/configure-dahua-nvr-ip-cameras-rtsp"
_TAPO = "https://www.tp-link.com/support/faq/2680/"
_AXIS = "https://developer.axis.com/vapix/network-video/video-streaming/"

# Marcas escritas a mano. `oui` = patron del nombre de la organizacion en el registro del IEEE. Un OUI de TP-Link vale para
# TODO producto TP-Link (routers incluidos): por eso Tapo es `oui_generico` y pesa menos.
MARCAS = {
    "Hikvision": {"oui": r"hikvision", "alias": ["hikvision"],
                  "puertos": [{"puerto": 80, "fuente": _HIK}, {"puerto": 8000, "fuente": _HIK},
                              {"puerto": 554, "fuente": _HIK}],
                  "rtsp": [{"plantilla": "rtsp://{ip}:{puerto}/Streaming/channels/101", "fuente": _HIK_RTSP}]},
    "Dahua": {"oui": r"dahua", "alias": ["dahua"],
              "puertos": [{"puerto": 37777, "fuente": _DAHUA_PUERTOS}, {"puerto": 554, "fuente": _DAHUA_RTSP}],
              "rtsp": [{"plantilla": "rtsp://{ip}:{puerto}/cam/realmonitor?channel=1&subtype=0", "fuente": _DAHUA_RTSP}]},
    "Tapo": {"oui": r"^tp-link", "alias": ["tapo", "tp-link"], "oui_generico": True, "fabricante_oui": "TP-Link",
             "puerto_onvif": 2020,
             "puertos": [{"puerto": 2020, "fuente": _TAPO}, {"puerto": 554, "fuente": _TAPO}],
             "rtsp": [{"plantilla": "rtsp://{ip}:{puerto}/stream1", "fuente": _TAPO}]},
    "Axis": {"oui": r"^axis communications", "alias": ["axis"], "puertos": [],
             "rtsp": [{"plantilla": "rtsp://{ip}:{puerto}/axis-media/media.amp", "fuente": _AXIS}]},
    "EZVIZ": {"oui": r"ezviz", "alias": ["ezviz"], "puertos": []},
    "Uniview": {"oui": r"uniview", "alias": ["uniview", "unv"], "puertos": []},
    "Reolink": {"oui": r"reolink", "alias": ["reolink"], "puertos": []},
    "Hanwha": {"oui": r"hanwha", "alias": ["hanwha", "wisenet", "samsung techwin"], "puertos": []},
    "Amcrest": {"oui": r"^amcrest", "alias": ["amcrest"], "puertos": []},
    "Imou": {"oui": r"imou", "alias": ["imou"], "puertos": []},
}


def oui_desde_csv(ruta: str) -> dict:
    """{prefijo de 6 hex: marca} de las filas del CSV del IEEE cuyo fabricante casa con una marca de MARCAS."""
    patrones = {marca: re.compile(c["oui"], re.IGNORECASE) for marca, c in MARCAS.items()}
    resultado = {}
    with open(ruta, encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            prefijo = (fila.get("Assignment") or "").strip().upper()
            if fila.get("Registry") != "MA-L" or not re.fullmatch(r"[0-9A-F]{6}", prefijo):
                continue
            nombre = fila.get("Organization Name") or ""
            marca = next((m for m, p in patrones.items() if p.search(nombre)), None)
            if marca:
                resultado[prefijo] = marca
    return resultado


def construir(oui: dict, version: int, fecha: str) -> dict:
    marcas = {nombre: {k: v for k, v in c.items() if k != "oui"} for nombre, c in MARCAS.items()}
    return {"version": version, "generado": fecha, "oui": dict(sorted(oui.items())), "marcas": marcas, "avisos": []}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--oui", required=True, help="CSV del IEEE (oui.csv)")
    ap.add_argument("--salida", default=RUTA_INCLUIDO)
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("--fecha", default=date.today().isoformat())
    args = ap.parse_args(argv)
    datos = construir(oui_desde_csv(args.oui), args.version, args.fecha)
    validar(datos)                                    # nunca se escribe un catalogo que la validacion rechazaria
    os.makedirs(os.path.dirname(args.salida), exist_ok=True)
    with open(args.salida, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"Catalogo escrito en {args.salida}: version {args.version}, {len(datos['oui'])} prefijos OUI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
