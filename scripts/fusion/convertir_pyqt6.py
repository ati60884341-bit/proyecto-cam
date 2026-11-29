"""Convierte codigo PyQt6 a PySide6 (uso unico de la fusion): convertir_pyqt6.py ARCHIVO...

Cambia los nombres de modulo y de senal/slot/propiedad. Avisa de lo que NO convierte solo (sip, QT_VERSION_STR)."""
import re
import sys

CAMBIOS = [
    (re.compile(r"\bPyQt6\b"), "PySide6"),
    (re.compile(r"\bpyqtSignal\b"), "Signal"),
    (re.compile(r"\bpyqtSlot\b"), "Slot"),
    (re.compile(r"\bpyqtProperty\b"), "Property"),
]
AVISOS = [re.compile(r"\bsip\b"), re.compile(r"QT_VERSION_STR|PYQT_VERSION")]


def convertir(texto: str) -> str:
    for patron, reemplazo in CAMBIOS:
        texto = patron.sub(reemplazo, texto)
    return texto


def main(rutas):
    for ruta in rutas:
        with open(ruta, "rb") as f:
            original = f.read().decode("utf-8")
        nuevo = convertir(original)
        if nuevo != original:
            with open(ruta, "wb") as f:
                f.write(nuevo.encode("utf-8"))
        for aviso in AVISOS:
            for numero, linea in enumerate(nuevo.splitlines(), 1):
                if aviso.search(linea):
                    print(f"AVISO {ruta}:{numero}: {linea.strip()[:100]}")
        print(f"{'convertido' if nuevo != original else 'sin cambios'}: {ruta}")


if __name__ == "__main__":
    main(sys.argv[1:])
