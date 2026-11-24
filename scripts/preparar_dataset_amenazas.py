"""Prepara el dataset de amenazas (armas) para entrenar el modelo.

Dataset elegido: "Yolo Weapon Detection" (version 9), Roboflow Universe,
https://universe.roboflow.com/weapon-detect-qbsiw/yolo-weapon-detection/dataset/9
Licencia: CC BY 4.0. Clases: Gunmen, Rifle, blunt object, knife,
knife_attacker, person, pistol, shot-gun, submachine-gun. 10833 imagenes,
ya viene dividido en train/valid/test (formato YOLOv8) por Roboflow.

Uso:
    python scripts/preparar_dataset_amenazas.py --zip "ruta/al/export.zip"
"""
import argparse
import zipfile
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DIR_DATASET = RAIZ_PROYECTO / "dataset"


def extraer(ruta_zip):
    DIR_DATASET.mkdir(exist_ok=True)
    with zipfile.ZipFile(ruta_zip) as z:
        z.extractall(DIR_DATASET)


def corregir_data_yaml():
    """El data.yaml que exporta Roboflow usa rutas relativas (../train/images)
    pensadas para otro layout; se reescribe para que apunten a las carpetas
    reales junto al propio data.yaml (train/images, valid/images, test/images)."""
    ruta_yaml = DIR_DATASET / "data.yaml"
    contenido = ruta_yaml.read_text(encoding="utf-8")

    lineas = contenido.splitlines()
    nuevas = []
    for linea in lineas:
        if linea.startswith("train:"):
            nuevas.append("train: train/images")
        elif linea.startswith("val:"):
            nuevas.append("val: valid/images")
        elif linea.startswith("test:"):
            nuevas.append("test: test/images")
        else:
            nuevas.append(linea)
    ruta_yaml.write_text("\n".join(nuevas) + "\n", encoding="utf-8")


def contar_imagenes(split):
    carpeta = DIR_DATASET / split / "images"
    if not carpeta.exists():
        return 0
    return sum(1 for _ in carpeta.iterdir())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", required=True, help="Ruta al .zip exportado de Roboflow (formato YOLOv8)")
    args = parser.parse_args()

    print(f"Extrayendo {args.zip} en {DIR_DATASET} ...")
    extraer(args.zip)
    corregir_data_yaml()

    print("Listo. data.yaml:")
    print((DIR_DATASET / "data.yaml").read_text(encoding="utf-8"))
    for split in ("train", "valid", "test"):
        print(f"  {split}: {contar_imagenes(split)} imagenes")


if __name__ == "__main__":
    main()
