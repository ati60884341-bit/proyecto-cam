"""Entrena (fine-tuning) el modelo de deteccion de amenazas.

Uso:
    python scripts/entrenar_amenazas.py --epochs 50
    python scripts/entrenar_amenazas.py --epochs 1 --fraction 0.002   # smoke test, ~20 imagenes
"""
import argparse
import shutil
from pathlib import Path

from ultralytics import YOLO

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DATA_YAML = RAIZ_PROYECTO / "dataset" / "data.yaml"
DESTINO_PESOS = RAIZ_PROYECTO / "modelos" / "amenazas_best.pt"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--fraction", type=float, default=1.0, help="Fraccion del set de entrenamiento a usar (1.0 = todo)")
    parser.add_argument("--modelo-base", default="yolov8n.pt")
    args = parser.parse_args()

    modelo = YOLO(args.modelo_base)
    resultado = modelo.train(
        data=str(DATA_YAML),
        epochs=args.epochs,
        imgsz=640,
        fraction=args.fraction,
    )

    pesos_entrenados = Path(resultado.save_dir) / "weights" / "best.pt"
    DESTINO_PESOS.parent.mkdir(exist_ok=True)
    shutil.copy(pesos_entrenados, DESTINO_PESOS)
    print(f"Pesos copiados a {DESTINO_PESOS}")


if __name__ == "__main__":
    main()
