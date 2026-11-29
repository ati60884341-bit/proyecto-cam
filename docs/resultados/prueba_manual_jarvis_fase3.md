# Prueba manual de Jarvis — Fase 3 (diálogo, sugerencias y silencio)

Lo que **no** se puede comprobar sin tu equipo: micrófono, altavoz, SQL Server, Ollama y la ventana a la vista. Si no
hiciste todavía `docs/resultados/prueba_manual_jarvis_1c.md` y `docs/resultados/prueba_manual_jarvis_fase2.md`, hazlas antes.
Marca cada casilla y, ante cualquier fallo, anota **qué dijiste, qué oyó Jarvis («Escuché: …»), qué hizo y qué esperabas**.

## 1. Contexto (caduca a los 5 minutos)

- [ ] Di *«jarvis, acerca el patio»* y luego *«jarvis, acércalo más»*: vuelve a acercar **el patio**.
- [ ] *«jarvis, regrésalo»*: el zoom del patio vuelve a normal. Tras *«mueve la cámara del pasillo a la izquierda»*, *«un poco más a la derecha»* y *«regrésalo»* van hacia el lado correcto.
- [ ] *«jarvis, ¿y en el ingreso?»* repite la última acción de cámara en **el ingreso**.
- [ ] Tras *«qué pasó en el patio en la última hora»*, *«¿y en el ingreso?»* repite **la consulta** con esa zona (la respuesta dice la zona y la ventana).
- [ ] *«jarvis, tómale una foto»* con la zona del contexto **no la toma sola**: aparece la **tarjeta amarilla** que nombra la zona; solo al confirmar se guarda. Lo mismo con *«otra vez»* tras una captura.
- [ ] **Caducidad**: acerca el patio, espera **más de 5 minutos** y di *«acércalo más»*: **te pregunta la zona**, no actúa.
- [ ] *«¿y ayer?»* **no se entiende** (es un límite conocido): confirma que responde «no entendí» y no hace nada raro.

## 2. Aclaración de un dato que falta (10 segundos)

Cuando falta un dato, Jarvis hace una aclaración: pregunta y espera una respuesta corta.

- [ ] *«jarvis, acerca»* → *«Indica en qué zona.»*; responde solo **«patio»** (sin «jarvis»): acerca el patio.
- [ ] *«jarvis, toma una foto»* → pregunta la zona; responde **«patio»** sin «jarvis»: **no hace nada** (lo que escribe exige «jarvis»); responde *«jarvis, patio»*: propone la captura con la **tarjeta**.
- [ ] Por **texto escrito** la respuesta no necesita la palabra de activación.
- [ ] Espera **más de 10 segundos** y responde: ya no se ejecuta.
- [ ] Una respuesta que no se entiende: te repite la pregunta **una** vez y a la segunda la cancela.

## 3. «atiende esa»

- [ ] Abre *«abre las incidencias sin atender»* (con una incidencia de **sabotaje**) y di *«jarvis, atiende esa»*: la tarjeta nombra **esa** incidencia (id, tipo, zona, hora).
- [ ] Con **dos o más** incidencias visibles pregunta *«¿Cuál? 1) … 2) …»*: responde *«jarvis, la primera»* / *«la del patio»*; sin «jarvis» no hace nada.
- [ ] Si lo mostrado incluye un **pánico o una amenaza**: nunca aparece en la lista ni se atiende, y no se nombra. Con solo uno, dice que no hay nada que atender por voz.

## 4. Sugerencias («¿qué me recomiendas?», «¿hay algo pendiente?»)

Una de cada regla (necesitas provocarlas):

- [ ] **Pánico o amenaza sin atender** (regla 1, **sensible**): la tarjeta dice *«Ampliar <zona> y capturar evidencia»*; la **voz solo dice «La información está en pantalla. ¿Lo hago?»** (no nombra la zona ni el tipo). Confirmar amplía y captura, y el resultado tampoco se dice en voz.
- [ ] **Sabotaje sin atender** (regla 2): *«Mostrar las incidencias sin atender de <zona> y ampliar <zona>»*; al confirmar se abre Incidencias filtrada y se amplía la zona, **en ese orden**.
- [ ] **Cámara caída** (regla 3): *«Reconectar la cámara de <zona>»*.
- [ ] **Nada pendiente** (regla 4): *«No hay pendientes; mostrar la vista general»*.
- [ ] Sin pedirlo, Jarvis **nunca** sugiere nada. A los 15 s sin responder **no se ejecuta nada**.
- [ ] (Con Ollama) en la bitácora aparece, unos segundos después, una línea **`[SUGERENCIA] …`** con una frase corta; **no cambia la tarjeta** y no se dice en voz. Sin Ollama no pasa nada.

## 5. Silencio, ayuda y saludos

- [ ] *«jarvis, silencio»*: deja de hablar, la **casilla «Silenciar la voz»** queda marcada y la pantalla sigue mostrando todo. *«jarvis, habla otra vez»* la desmarca y vuelve a hablar. Sin decir «jarvis», por voz, no hace nada.
- [ ] Marcar y desmarcar la casilla a mano sigue funcionando.
- [ ] *«jarvis, ayuda»* / *«¿qué puedes hacer?»*: en pantalla el detalle por grupos; en voz solo un resumen corto que **no** nombra pánico ni amenazas.
- [ ] *«hola jarvis»* y *«gracias»* responden; *«jarvis»* a secas muestra **«Te escucho.»** solo en pantalla (no habla).

## 6. Medición con audio (en tu equipo)

- [ ] Ejecuta **`venv\Scripts\python.exe scripts\evaluar_jarvis_audio.py`** (necesita internet y las voces de Windows): escribe `docs/resultados/evaluacion_jarvis_audio.md`. Lee la tabla por condición: **ejecuciones erróneas** debe ser 0 o cercana; las «no entendidas» dependen del reconocedor. Recuerda que es **voz sintética**, no la tuya.
- [ ] Haz el **conjunto ciego** (`docs/resultados/instrucciones_conjunto_ciego.md`): hasta tener 30 frases etiquetadas el reporte dice «pendiente».

## Qué anotar

Por cada casilla que falle: la frase exacta, lo que mostró **«Escuché: …»**, lo que hizo Jarvis, lo que esperabas y si ocurrió
por voz o por texto. Anota también la **latencia** de la frase de sugerencia (Ollama) y si algo se dijo en voz que debía
quedarse solo en pantalla: eso último es lo más grave.
