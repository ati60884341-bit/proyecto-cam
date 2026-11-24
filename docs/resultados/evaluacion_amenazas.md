# Evaluacion del detector de amenazas

> **Nota:** si `modelos/amenazas_best.pt` es el de la prueba de humo del pipeline (pocas epocas, una fraccion chica del dataset), estas metricas NO representan al modelo real -- son solo la prueba de que `entrenar_amenazas.py` -> `evaluar_amenazas.py` conectan correctamente. Corra el entrenamiento completo (`entrenar_amenazas.py --epochs 50`, dataset completo) antes de usar este reporte como el capitulo de resultados de la tesis.

## Set de prueba completo

| Clase | Precision | Recall | F1 |
|---|---|---|---|
| Gunmen | 0.000 | 0.000 | 0.000 |
| Rifle | 0.009 | 0.123 | 0.017 |
| blunt object | 0.000 | 0.000 | 0.000 |
| knife | 0.000 | 0.000 | 0.000 |
| knife_attacker | 0.000 | 0.014 | 0.000 |
| person | 0.000 | 0.000 | 0.000 |
| pistol | 0.182 | 0.014 | 0.027 |
| shot-gun | 0.000 | 0.000 | 0.000 |
| submachine-gun | 0.000 | 0.000 | 0.000 |
| **mAP50 (promedio)** | - | - | 0.001 |

Matriz de confusion guardada en: `runs\detect\val-3`

## Comparacion por condicion de luz

No se encontraron subcarpetas `luz_buena/images` y `luz_mala/images` en `dataset/test/` -- el dataset publico usado no distingue condicion de luz. Para ese eje de comparacion hace falta un set de prueba propio, grabado con la camara de Ingreso.
