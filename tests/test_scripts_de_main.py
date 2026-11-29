"""Ejecuta, uno por uno y en un proceso aparte, los tests de la rama "main" que son scripts (los que dicen en su primera linea como correrlos con python).

Cada script imprime una linea «OK ...» al pasar y falla con AssertionError/Traceback. Algunos terminan con os._exit y, con
algunas versiones de PySide6 en Windows, ese cierre da un codigo 127 aunque todo paso: se acepta 0 o 127, pero NUNCA un
Traceback ni la falta de la linea «OK»."""
import os
import pathlib
import subprocess
import sys

import pytest

CARPETA = pathlib.Path(__file__).parent
# 127 / 0xC0000005 / 0xC000041D: el cierre con os._exit de algunos scripts revienta en esta combinacion de PySide6 y Windows
CODIGOS_DE_CIERRE_ACEPTADOS = (0, 127, 0xC0000005, 0xC000041D)
SCRIPTS = sorted(p for p in CARPETA.glob("test_*.py") if "Correr con" in p.read_text(encoding="utf-8")[:200])


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_script_de_main(script):
    r = subprocess.run([sys.executable, "-u", str(script)], capture_output=True, text=True, timeout=180, cwd=CARPETA.parent,
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    salida = (r.stdout or "") + (r.stderr or "")
    if script.name == "test_tipo_simulacro.py" and "IntegrityError" in salida:
        pytest.skip("la base no tiene corrido db/13_tipo_simulacro.sql")
    assert "Traceback" not in salida and "AssertionError" not in salida, salida[-1500:]
    assert r.returncode in CODIGOS_DE_CIERRE_ACEPTADOS, f"codigo {r.returncode}\n{salida[-1500:]}"
    assert "OK" in salida, f"el script no informo OK:\n{salida[-800:]}"
