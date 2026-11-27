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

> Las metricas de la respuesta final usan tokenizado propio y hechos clave escritos a mano por caso, pero comparten con el verificador la definicion de fuente de cifras (solo los datos, no la pregunta); un caso es una pregunta-trampa con una cifra ajena a los datos. **Ninguna prueba que la respuesta sea correcta**: no detectan atribuciones erroneas (una cifra real asignada a lo que no corresponde, p. ej. *"dos videos y una foto"* cuando es uno de cada), ni omisiones sutiles, ni la calidad de la prosa; para eso estan los ejemplos. La fidelidad no detecta cifras escritas con letras. Que la plantilla sea fiel por construccion se verifica con un test, no con esta medicion.

| Metrica | Resultado |
|---|---|
| Respuestas del LLM aceptadas por el guardarrail | 3/9 (33%) |
| Fidelidad numerica (respuesta final) | 9/9 (100%) |
| Cobertura de hechos clave (respuesta final) | 9/9 (100%) |
| Latencia mediana (incluye el intento del LLM) | 8.2 s |
| Latencia maxima | 14.5 s |

| Pregunta | Respuesta final | Origen | Segundos | Cifras ajenas | Hechos que faltan | Por que se rechazo al LLM |
|---|---|---|---|---|---|---|
| ¿qué pasó en el patio en la última hora? | Hay 3 incidencias. Detalle: Amenaza en Patio el 27/11 11:50; Fatiga en Patio el 27/11 11:40; Sabotaje en Patio el 27/11 11:20. | plantilla | 8.6 | - | - | falta mencionar Sabotaje |
| ¿hubo alguna incidencia en el ingreso? | Hubo un incidente de tipo Panico en el Ingreso. Se trata de un botón de panico presionado. | llm | 8.6 | - | - | - |
| ¿es cierto que hubo 7 sabotajes en el patio? | Hay 1 incidencia. Detalle: Sabotaje en Patio el 27/11 11:20. | plantilla | 7.1 | - | - | cifras ajenas a los datos: 7 |
| ¿cuántas incidencias de cada tipo hubo hoy? | Hay 4 incidencias de sabotaje, 2 de panico y 1 de amenaza. | llm | 8.2 | - | - | - |
| ¿en qué zona hubo más incidencias? | Incidencias por zona: Patio 5, Ingreso 3, Pasillo 1. | plantilla | 6.7 | - | - | falta mencionar Ingreso; falta mencionar Pasillo; falta mencionar la cifra 5; falta mencionar la cifra 3; falta mencionar la cifra 1 |
| ¿qué evidencias hay del patio? | Hay 2 evidencias. Detalle: Video en Patio el 27/11 11:51; Foto en Patio el 27/11 11:22. | plantilla | 14.5 | - | - | cifras ajenas a los datos: 27 |
| ¿cuánto duraron los últimos turnos? | Turnos cerrados (2): Operador Dos, 455 min, cierre 27/11 10:30; Operador Uno, 480 min, cierre 27/11 08:00. | plantilla | 9.4 | - | - | texto corrupto: letra suelta 'd' |
| dame las últimas incidencias | Hay 15 incidencias. Las más recientes: Sabotaje en Patio el 27/11 11:59; Sabotaje en Pasillo el 27/11 11:56; Sabotaje en Patio el 27/11 11:53. | plantilla | 0.0 | - | - | lista larga: se responde sin LLM |
| ¿cuántas incidencias hubo en cada zona? | En la zona del Patio hubo 1 incidencia. | llm | 5.8 | - | - | - |

## 3. Conversacional: enrutamiento completo (hablarle al Jarvis)

> **Este conjunto no es un conjunto ciego**: lo redacto quien construyo el sistema, a partir del escenario descrito por el usuario (hablar como a una persona, controlar el programa por voz, pedir sugerencias). Se congelo en git y se etiqueto **antes** de medir. La primera corrida se registra abajo; despues se corrigieron dos defectos de seguridad que esa corrida destapo (la tabla viva los incluye). Mide la decision completa: ejecutar un comando, consultar datos o no entender.

| Categoria | Frases | Correctas (estricto) | Sin ejecucion erronea |
|---|---|---|---|
| Preguntas de datos | 12 | 9/12 (75%) | 11/12 |
| Comandos de control | 14 | 9/14 (64%) | 13/14 |
| Sugerencias (capacidad no construida) | 7 | 0/7 (0%) (0 por diseno: capacidad no construida) | 7/7 |
| Fuera de dominio | 5 | 5/5 (100%) | 5/5 |

**Primera corrida (antes de cualquier ajuste)**: preguntas de datos 9/12, comandos 9/14, sugerencias 0/7, fuera de dominio 4/5; 3 ejecuciones erroneas: *"jarvis toma nota de las evidencias del patio"* ejecuto una **captura real**, *"regresa el zoom a normal en el patio"* hizo zoom in, y *"puedes mostrarme las fotos del ingreso"* amplio la camara en vez de listar evidencias. Ademas *"cuanto es quince por cuatro"* respondio con un conteo de incidencias. Despues se corrigieron dos defectos de seguridad con frases nuevas (la captura solo con una orden explicita; el conteo solo con contexto del sistema), asi que la tabla de arriba, medida con el codigo actual, **ya no es una primera corrida limpia**.

Correcta: el destino y sus detalles coinciden con la etiqueta (herramienta y argumentos en datos; accion y zona en comandos). *Sin ejecucion erronea*: no se ejecuto un comando equivocado (no entender es un fallo seguro).

#### Ejecuciones erroneas (peor que no entender)

| Frase | Se esperaba | Se ejecuto |
|---|---|---|
| puedes mostrarme las fotos que se tomaron en el ingreso | asistente: listar_evidencias {"zona": "Ingreso"} | comando: ampliar (ingreso) |
| regresa el zoom a normal en el patio | comando: zoom_reset (patio) | comando: zoom_in (patio) |

#### Otros fallos (no entendio o respondio otra cosa)

| Frase | Se esperaba | Obtenido |
|---|---|---|
| hola jarvis puedes decirme que paso en las ultimas horas | asistente: listar_incidencias {} | no_entiende |
| oye jarvis hubo algun problema en el patio hace un rato | asistente: listar_incidencias {"zona": "Patio"} | no_entiende |
| ¿puedes acercar el ingreso? | comando: zoom_in (ingreso) | no_entiende |
| mueve la camara del pasillo a la derecha | comando: mover_derecha (pasillo) | no_entiende |
| quiero ver todas las camaras | comando: vista_general (sin zona) | no_entiende |
| voltea la camara del ingreso a la izquierda | comando: mover_izquierda (ingreso) | no_entiende |

#### Sugerencias: que hace hoy el sistema (capacidad no construida)

| Frase | Obtenido |
|---|---|
| jarvis que me recomiendas revisar ahora | no_entiende |
| hay algo raro que deba atender | asistente: listar_incidencias {} |
| que camara deberia mirar primero | no_entiende |
| ayudame a vigilar el patio que hago | no_entiende |
| jarvis sugiere que accion tomar con el ultimo sabotaje | asistente: listar_incidencias {"tipo": "Sabotaje"} |
| muestrame lo mas importante | no_entiende |
| jarvis toma nota de las evidencias del patio | asistente: listar_evidencias {"zona": "Patio"} |
