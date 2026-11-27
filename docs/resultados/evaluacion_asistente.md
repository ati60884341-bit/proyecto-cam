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

## 2. Narracion (LLM local con guardarrail, datos fijos)

El LLM redacta la respuesta; el codigo la verifica (cifras ajenas a los datos y hechos clave de las primeras filas) y, si falla o el LLM no esta, responde con una **plantilla** determinista. La tabla separa dos cosas: cuantas veces el LLM pasa el guardarrail por si solo, y la calidad de la respuesta **final** que recibe el usuario.

> Las metricas de la respuesta final son independientes del verificador (implementacion propia de la fidelidad numerica y hechos clave escritos a mano por caso). **Ninguna prueba que la respuesta sea correcta**: no detectan atribuciones erroneas (una cifra real asignada a lo que no corresponde, p. ej. *"dos videos y una foto"* cuando es uno de cada), ni omisiones sutiles, ni la calidad de la prosa; para eso estan los ejemplos. La fidelidad no detecta cifras escritas con letras. Que la plantilla sea fiel por construccion se verifica con un test, no con esta medicion.

| Metrica | Resultado |
|---|---|
| Respuestas del LLM aceptadas por el guardarrail | 4/8 (50%) |
| Fidelidad numerica (respuesta final) | 8/8 (100%) |
| Cobertura de hechos clave (respuesta final) | 8/8 (100%) |
| Latencia mediana (incluye el intento del LLM) | 9.2 s |
| Latencia maxima | 14.4 s |

| Pregunta | Respuesta final | Origen | Segundos | Cifras ajenas | Hechos que faltan | Por que se rechazo al LLM |
|---|---|---|---|---|---|---|
| ¿qué pasó en el patio en la última hora? | Hay 3 incidencias. Detalle: Amenaza en Patio el 27/11 11:50; Fatiga en Patio el 27/11 11:40; Sabotaje en Patio el 27/11 11:20. | plantilla | 9.0 | - | - | falta mencionar Sabotaje |
| ¿hubo alguna incidencia en el ingreso? | Hubo un incidente de tipo Panico en el Ingreso. | llm | 9.4 | - | - | - |
| ¿cuántas incidencias de cada tipo hubo hoy? | Habíamos 4 incidencias de sabotaje, 2 de panico y 1 de amenaza. | llm | 9.8 | - | - | - |
| ¿en qué zona hubo más incidencias? | Incidencias por zona: Patio 5, Ingreso 3, Pasillo 1. | plantilla | 7.9 | - | - | falta mencionar Patio; falta mencionar Pasillo; falta mencionar la cifra 5; falta mencionar la cifra 3; falta mencionar la cifra 1 |
| ¿qué evidencias hay del patio? | Hay 2 evidencias. Detalle: Video en Patio el 27/11 11:51; Foto en Patio el 27/11 11:22. | plantilla | 14.4 | - | - | cifras ajenas a los datos: 27 |
| ¿cuánto duraron los últimos turnos? | Los últimos turnos duraron 455 minutos y 480 minutos respectivamente. | llm | 10.5 | - | - | - |
| dame las últimas incidencias | Hay 15 incidencias. Las más recientes: Sabotaje en Patio el 27/11 11:59; Sabotaje en Pasillo el 27/11 11:56; Sabotaje en Patio el 27/11 11:53. | plantilla | 0.0 | - | - | lista larga: se responde sin LLM |
| ¿cuántas incidencias hubo en cada zona? | En la zona del Patio hubo 1 incidencia. | llm | 6.8 | - | - | - |
