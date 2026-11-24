"""Evaluacion formal del detector de amenazas: precision/recall/F1 y matriz
de confusion sobre el set de prueba (dataset/test), usando los pesos ya
entrenados. Si dataset/test tiene subcarpetas luz_buena/ y luz_mala/,
repite las metricas por condicion de luz.

Uso:
    python scripts/evaluar_amenazas.py
"""
import tempfile
from pathlib import Path

import yaml
from ultralytics import YOLO

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DATA_YAML = RAIZ_PROYECTO / "dataset" / "data.yaml"
PESOS = RAIZ_PROYECTO / "modelos" / "amenazas_best.pt"
REPORTE = RAIZ_PROYECTO / "docs" / "resultados" / "evaluacion_amenazas.md"


def _ruta_relativa(ruta):
    ruta = Path(ruta)
    try:
        return str(ruta.relative_to(RAIZ_PROYECTO))
    except ValueError:
        return str(ruta)


def _tabla_por_clase(metricas):
    nombres = metricas.names
    filas = ["| Clase | Precision | Recall | F1 |", "|---|---|---|---|"]
    for i, idx_clase in enumerate(metricas.box.ap_class_index):
        clase = nombres[int(idx_clase)]
        p, r, f1 = metricas.box.p[i], metricas.box.r[i], metricas.box.f1[i]
        filas.append(f"| {clase} | {p:.3f} | {r:.3f} | {f1:.3f} |")
    filas.append(f"| **mAP50 (promedio)** | - | - | {metricas.box.map50:.3f} |")
    return "\n".join(filas)


def _data_yaml_para_carpeta(carpeta_imagenes):
    """ultralytics resuelve `split` como una clave dentro de data.yaml
    (train/val/test), no como una ruta libre -- para evaluar una condicion
    de luz hace falta un data.yaml temporal cuyo `test:` apunte a esa
    carpeta, reusando nc/names del data.yaml real."""
    base = yaml.safe_load(DATA_YAML.read_text(encoding="utf-8"))
    base["test"] = str(carpeta_imagenes)
    temporal = Path(tempfile.mkstemp(suffix=".yaml")[1])
    temporal.write_text(yaml.safe_dump(base), encoding="utf-8")
    return temporal


def evaluar(titulo, ruta_yaml=DATA_YAML, split="test"):
    modelo = YOLO(str(PESOS))
    metricas = modelo.val(data=str(ruta_yaml), split=split)
    directorio = getattr(metricas, "save_dir", None) or getattr(metricas.confusion_matrix, "save_dir", None)
    return (
        f"## {titulo}\n\n{_tabla_por_clase(metricas)}\n\n"
        f"Matriz de confusion guardada en: `{_ruta_relativa(directorio)}`\n"
    )


def main():
    secciones = [evaluar("Set de prueba completo")]

    dir_test = RAIZ_PROYECTO / "dataset" / "test" / "images"
    luz_buena = dir_test.parent / "luz_buena" / "images"
    luz_mala = dir_test.parent / "luz_mala" / "images"
    if luz_buena.exists() and luz_mala.exists():
        secciones.append(evaluar("Condicion: luz buena", ruta_yaml=_data_yaml_para_carpeta(luz_buena)))
        secciones.append(evaluar("Condicion: luz mala", ruta_yaml=_data_yaml_para_carpeta(luz_mala)))
    else:
        secciones.append(
            "## Comparacion por condicion de luz\n\n"
            "No se encontraron subcarpetas `luz_buena/images` y "
            "`luz_mala/images` en `dataset/test/` -- el dataset publico "
            "usado no distingue condicion de luz. Para ese eje de "
            "comparacion hace falta un set de prueba propio, grabado con "
            "la camara de Ingreso.\n"
        )

    nota = (
        "> **Nota:** si `modelos/amenazas_best.pt` es el de la prueba de "
        "humo del pipeline (pocas epocas, una fraccion chica del dataset), "
        "estas metricas NO representan al modelo real -- son solo la "
        "prueba de que `entrenar_amenazas.py` -> `evaluar_amenazas.py` "
        "conectan correctamente. Corra el entrenamiento completo "
        "(`entrenar_amenazas.py --epochs 50`, dataset completo) antes de "
        "usar este reporte como el capitulo de resultados de la tesis.\n"
    )
    REPORTE.parent.mkdir(parents=True, exist_ok=True)
    REPORTE.write_text(
        "# Evaluacion del detector de amenazas\n\n" + nota + "\n" + "\n".join(secciones),
        encoding="utf-8",
    )
    print(f"Reporte escrito en {REPORTE}")


if __name__ == "__main__":
    main()
