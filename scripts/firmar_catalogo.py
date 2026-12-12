"""Herramienta del MANTENEDOR del catalogo de huellas (no se usa en la app).

  generar-clave --salida RUTA          escribe la clave PRIVADA (base64) en RUTA e imprime la PUBLICA (base64).
                                       Guarda la privada FUERA del repo; pega la publica en
                                       app/deteccion/datos/clave_publica_catalogo.txt
  firmar CATALOGO --clave RUTA [--salida CARPETA]
                                       escribe <CATALOGO>.sig (firma en base64) en CARPETA (por omision junto al catalogo)
  verificar CATALOGO --firma RUTA --publica BASE64"""
import argparse
import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.deteccion import firma  # noqa: E402
from app.deteccion.catalogo import validar  # noqa: E402


def generar_clave(salida: str) -> str:
    """Escribe la privada (base64) en `salida` y devuelve la publica (base64)."""
    privada, publica = firma.generar_par()
    with open(salida, "w", encoding="ascii") as f:
        f.write(base64.b64encode(privada).decode("ascii") + "\n")
    return base64.b64encode(publica).decode("ascii")


def firmar_archivo(catalogo: str, ruta_clave: str, carpeta_salida=None) -> str:
    """Firma los bytes exactos del catalogo; devuelve la ruta del .sig. Lanza CatalogoInvalido (y no firma nada) si el
    catalogo no cumple el formato: la app lo rechazaria en silencio."""
    with open(ruta_clave, encoding="ascii") as f:
        privada = base64.b64decode(f.read().strip(), validate=True)
    with open(catalogo, "rb") as f:
        contenido = f.read()
    validar(json.loads(contenido))
    sello = firma.firmar(contenido, privada)
    carpeta = carpeta_salida or os.path.dirname(os.path.abspath(catalogo))
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, os.path.basename(catalogo) + ".sig")
    with open(ruta, "w", encoding="ascii") as f:
        f.write(sello + "\n")
    return ruta


def verificar_archivo(catalogo: str, ruta_firma: str, publica_b64: str) -> bool:
    with open(catalogo, "rb") as f:
        contenido = f.read()
    with open(ruta_firma, encoding="ascii") as f:
        sello = f.read().strip()
    try:
        publica = base64.b64decode(publica_b64, validate=True)
    except Exception:
        return False
    return firma.verificar_firma(contenido, sello, publica)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    g = sub.add_parser("generar-clave")
    g.add_argument("--salida", required=True)
    f = sub.add_parser("firmar")
    f.add_argument("catalogo")
    f.add_argument("--clave", required=True)
    f.add_argument("--salida")
    v = sub.add_parser("verificar")
    v.add_argument("catalogo")
    v.add_argument("--firma", required=True)
    v.add_argument("--publica", required=True)
    args = ap.parse_args(argv)
    if args.orden == "generar-clave":
        print("Clave publica (pegala en app/deteccion/datos/clave_publica_catalogo.txt):")
        print(generar_clave(args.salida))
        print(f"La clave privada quedo en {args.salida}: guardala FUERA del repo y no la compartas.")
        return 0
    if args.orden == "firmar":
        print(f"Firma escrita en {firmar_archivo(args.catalogo, args.clave, args.salida)}")
        return 0
    ok = verificar_archivo(args.catalogo, args.firma, args.publica)
    print("Firma VALIDA" if ok else "Firma INVALIDA")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
