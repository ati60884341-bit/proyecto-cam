# Evaluacion del asistente conversacional (Pilar 2)

Enfoque: **reglas deterministas eligen la consulta; el LLM local solo redacta la respuesta** (modelo `qwen2.5:1.5b-instruct` en Ollama). Antecedente: el tool-calling nativo con ese modelo dio 0/12 en el spike (ver adenda del spec).

## 1. Clasificacion de preguntas (reglas, sin LLM)

> **Desarrollo**: las preguntas que se miraron al escribir las reglas (no es una medida independiente). **Prueba**: conjunto escrito y commiteado antes de las reglas; **es la cifra citable, con reservas**: lo redacto el mismo autor del clasificador en la misma sesion, asi que es optimista frente a preguntas escritas por terceros. Ademas, sus etiquetas se corrigieron (se agrego `tipo`) **despues de la revision** independiente: la primera corrida, con las etiquetas originales, fue 33/33, pero ya no es reproducible con los datos actuales.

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

### Limitaciones conocidas del clasificador

Se responden con un limite explicito o no se responden, nunca con datos de mas:

- No hay conteo de evidencias ni de turnos: *"cuantas fotos hay"* devuelve la lista (hasta 20) y la respuesta dice *"al menos N"* cuando llega al tope.
- Un tiempo que no se sabe traducir (*ayer, esta tarde, el lunes, a las 3 pm, hace 3 dias, hace mas de una hora*), dos zonas, dos tipos en un listado o dos intenciones en una pregunta: se responde *"no entendi"*.
- Una zona que no existe en la BD (*"la cocina"*) no se detecta: la consulta sale sin filtro de zona, y cada respuesta termina con *"(Consulta: ..., todas las zonas, ...)"* para que se note.
- Los conjuntos no incluyen preguntas escritas por terceros ni transcripciones reales de voz.

## 2. Narracion (LLM local, datos fijos)

> Dos metricas automaticas, **ninguna prueba que la respuesta sea correcta**: *fidelidad numerica* (toda cifra, hora o fecha que escribe el LLM existe tal cual en los datos o en la pregunta; no detecta cifras escritas con letras ni una cifra real atribuida a lo que no corresponde) y *cobertura* (la respuesta menciona los hechos clave del caso; no detecta que esten mal asociados). No detectan omisiones sutiles ni atribuciones erroneas: la calidad de la prosa se juzga leyendo los ejemplos de abajo.

| Metrica | Resultado |
|---|---|
| Fidelidad numerica | 8/8 (100%) |
| Cobertura de hechos clave | 5/8 (62%) |
| Latencia mediana | 9.1 s |
| Latencia maxima | 35.3 s |

| Pregunta | Respuesta | Segundos | Cifras ajenas a los datos | Hechos clave que faltan |
|---|---|---|---|---|
| ¿qué pasó en el patio en la última hora? | En la última hora, se detectó una amenaza con arma en el patio a las 11:50. Luego, un operador mostró signos de fatiga a las 11:40. Finalmente, una cámara fue tapada con tela a las 11:20. | 35.0 | - | sabotaje |
| ¿hubo alguna incidencia en el ingreso? | Hubo una incidencia de panico en el ingreso. Un botón de panico fue presionado. | 10.0 | - | - |
| ¿cuántas incidencias de cada tipo hubo hoy? | Habíamos 4 incidencias de sabotaje, 2 de panico y 1 de amenaza. | 9.1 | - | - |
| ¿en qué zona hubo más incidencias? | En la categoría Patio hubo más incidencias, con un total de 5. | 7.7 | - | - |
| ¿qué evidencias hay del patio? | Hay dos registros de video y una foto del patio. | 9.0 | - | - |
| ¿cuánto duraron los últimos turnos? | Los últimos turnos d duraron 455 minutos. | 8.6 | - | 480 |
| dame las últimas incidencias | Las últimas incidencias son: Sabotaje en el Patio, severidad normal, ocurrida el 27/11 a las 11:59. | 35.3 | - | Pasillo |
| ¿cuántas incidencias hubo en cada zona? | En la zona del Patio hubo 1 incidencia. | 6.1 | - | - |
