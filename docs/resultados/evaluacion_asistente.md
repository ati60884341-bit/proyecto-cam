# Evaluacion del asistente conversacional (Pilar 2)

Enfoque: **reglas deterministas eligen la consulta; el LLM local solo redacta la respuesta** (modelo `qwen2.5:1.5b-instruct` en Ollama). Antecedente: el tool-calling nativo con ese modelo dio 0/12 en el spike (ver adenda del spec).

## 1. Clasificacion de preguntas (reglas, sin LLM)

> **Desarrollo**: las preguntas que se miraron al escribir las reglas (no es una medida independiente). **Prueba**: conjunto congelado en git antes de implementar las reglas; **la cifra citable es la de Prueba**. Limitacion declarada: ambos conjuntos los redacto el mismo autor del clasificador, asi que la cifra de Prueba es optimista frente a preguntas escritas por terceros.

### Desarrollo (44 preguntas)

| Metrica | Resultado |
|---|---|
| Herramienta correcta | 44/44 (100%) |
| Herramienta y argumentos correctos | 44/44 (100%) |

### Prueba (33 preguntas)

| Metrica | Resultado |
|---|---|
| Herramienta correcta | 33/33 (100%) |
| Herramienta y argumentos correctos | 33/33 (100%) |

## 2. Narracion (LLM local, datos fijos)

> Mide **latencia** y **fidelidad numerica** (todo numero que el LLM escribe debe existir en los datos o en la pregunta; heuristica: no detecta cifras escritas con letras). La calidad de la prosa es subjetiva y se muestra con ejemplos, no con un porcentaje.

| Metrica | Resultado |
|---|---|
| Fidelidad numerica | 8/8 (100%) |
| Latencia mediana | 9.5 s |
| Latencia maxima | 44.7 s |

| Pregunta | Respuesta | Segundos | Cifras ajenas a los datos |
|---|---|---|---|
| ¿qué pasó en el patio en la última hora? | En la última hora, hubo un sabotaje en el patio a las 11:20, luego un panico en el ingreso a las 11:35 y finalmente una amenaza en el patio a las 11:50. | 29.9 | - |
| ¿hubo alguna incidencia en el ingreso? | Hubo una incidencia de panico en el ingreso. Un botón de panico fue presionado. | 9.8 | - |
| ¿cuántas incidencias de cada tipo hubo hoy? | Habíamos 4 incidencias de sabotaje, 2 de panico y 1 de amenaza hoy. | 8.9 | - |
| ¿en qué zona hubo más incidencias? | En la zona del Patio hubo más incidencias, con un total de 5. | 7.6 | - |
| ¿qué evidencias hay del patio? | Hay dos registros de la zona del patio. Uno es una foto capturada a las 11:22 y el otro es una video grabación a las 11:51, ambas realizadas por el operador uno. | 14.4 | - |
| ¿cuánto duraron los últimos turnos? | Los últimos turnos d duraron 480 minutos. | 9.2 | - |
| dame las últimas incidencias | Las últimas incidencias son: Sabotaje en el Patio, severidad normal, ocurrida el 27/11 a las 08:00, 08:07, 08:14, 08:21, 08:28, 08:35, 09:42, 09:49 y 09:56. | 44.7 | - |
| ¿cuántas incidencias hubo en cada zona? | En la zona del Patio hubo 1 incidencia. | 6.1 | - |
