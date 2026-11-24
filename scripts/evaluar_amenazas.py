"""Evaluacion formal del detector de amenazas: precision/recall/F1 y matriz
de confusion sobre el set de prueba (dataset/test), usando los pesos ya
entrenados. Si dataset/test tiene subcarpetas luz_buena/ y luz_mala/,
repite las metricas por condicion de luz.

Uso:
    python scripts/evaluar_amenazas.py
"""
from pathlib import Path

from ultralytics import YOLO

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DATA_YAML = RAIZ_PROYECTO / "dataset" / "data.yaml"
PESOS = RAIZ_PROYECTO / "modelos" / "amenazas_best.pt"
REPORTE = RAIZ_PROYECTO / "docs" / "resultados" / "evaluacion_amenazas.md"


def _tabla_por_clase(metricas):
    nombres = metricas.names
    filas = ["| Clase | Precision | Recall | F1 |", "|---|---|---|---|"]
    for i, idx_clase in enumerate(metricas.box.ap_class_index):
        clase = nombres[int(idx_clase)]
        p, r, f1 = metricas.box.p[i], metricas.box.r[i], metricas.box.f1[i]
        filas.append(f"| {clase} | {p:.3f} | {r:.3f} | {f1:.3f} |")
    filas.append(f"| **promedio (mAP50)** | - | - | {metricas.box.map50:.3f} |")
    return "\n".join(filas)


def evaluar(split, titulo):
    modelo = YOLO(str(PESOS))
    metricas = modelo.val(data=str(DATA_YAML), split=split)
    return f"## {titulo}\n\n{_tabla_por_clase(metricas)}\n\n" \
           f"Matriz de confusion guardada en: `{metricas.confusion_matrix.save_dir if hasattr(metricas.confusion_matrix, 'save_dir') else metricas.save_dir}`\n"


def main():
    secciones = [evaluar("test", "Set de prueba completo")]

    dir_test = RAIZ_PROYECTO / "dataset" / "test" / "images"
    luz_buena = dir_test.parent / "luz_buena"
    luz_mala = dir_test.parent / "luz_mala"
    if luz_buena.exists() and luz_mala.exists():
        secciones.append(evaluar("luz_buena", "Condicion: luz buena"))
        secciones.append(evaluar("luz_mala", "Condicion: luz mala"))
    else:
        secciones.append(
            "## Comparacion por condicion de luz\n\n"
            "No se encontraron subcarpetas `luz_buena/` y `luz_mala/` en "
            "`dataset/test/` -- el dataset publico usado no distingue "
            "condicion de luz. Para ese eje de comparacion hace falta un "
            "set de prueba propio, grabado con la camara de Ingreso.\n"
        )

    REPORTE.parent.mkdir(parents=True, exist_ok=True)
    REPORTE.write_text(
        "# Evaluacion del detector de amenazas\n\n" + "\n".join(secciones),
        encoding="utf-8",
    )
    print(f"Reporte escrito en {REPORTE}")


if __name__ == "__main__":
    main()
