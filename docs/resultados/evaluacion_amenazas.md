# Evaluacion del detector de amenazas

> **Nota:** este reporte se generó con los pesos de la *prueba de humo* del
> pipeline (1 época, ~0.2% del set de entrenamiento) — solo para verificar
> que `preparar_dataset_amenazas.py` → `entrenar_amenazas.py` →
> `evaluar_amenazas.py` conectan correctamente de punta a punta. Las
> métricas de abajo NO representan al modelo real: el entrenamiento
> completo (50 épocas, dataset completo) queda pendiente — en este
> hardware (CPU sin GPU) tomaría muchas horas — y debe volver a
> correrse `evaluar_amenazas.py` para obtener el reporte real de la tesis.

## Set de prueba completo

| Clase | Precision | Recall | F1 |
|---|---|---|---|
| Gunmen | 0.000 | 0.000 | 0.000 |
| Rifle | 0.008 | 0.158 | 0.016 |
| blunt object | 0.000 | 0.000 | 0.000 |
| knife | 0.000 | 0.000 | 0.000 |
| knife_attacker | 0.000 | 0.020 | 0.000 |
| person | 0.000 | 0.000 | 0.000 |
| pistol | 0.153 | 0.014 | 0.026 |
| shot-gun | 0.000 | 0.000 | 0.000 |
| submachine-gun | 0.000 | 0.000 | 0.000 |
| **promedio (mAP50)** | - | - | 0.001 |

Matriz de confusion guardada en: `C:\Users\USER\Desktop\claude\ProyectoCAM\runs\detect\val`

## Comparacion por condicion de luz

No se encontraron subcarpetas `luz_buena/` y `luz_mala/` en `dataset/test/` -- el dataset publico usado no distingue condicion de luz. Para ese eje de comparacion hace falta un set de prueba propio, grabado con la camara de Ingreso.
