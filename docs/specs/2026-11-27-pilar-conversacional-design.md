# Pilar 2 — Asistente Conversacional (CAM, proyecto de tesis)

## Contexto y por qué

CAM ya tiene comandos de voz y texto (`voice_service.py`): `interpretar_comando`
reconoce frases fijas por expresiones regulares (zoom, mover cámara PTZ,
ampliar zona, capturar evidencia) y, si no matchea nada, devuelve
`"desconocido"` — lo que hoy termina mostrando literalmente "Comando no
reconocido" (`monitoreo_controller.py:490`). Esto limita el sistema a una
lista fija de órdenes y no deja preguntar nada sobre los datos que el
sistema ya tiene (incidencias, evidencias, turnos).

La tesis se organiza en dos pilares más un capítulo de apoyo:

- **Pilar 1 (completo, en `master`):** detección de amenazas por visión.
- **Pilar 2 (este documento):** asistente conversacional local — preguntas
  en lenguaje natural sobre los datos del sistema + resumen narrado de
  turno, ambos hablados por TTS.
- **Capítulo de apoyo (diseño aparte, al final):** pentesting del propio
  sistema.

Este documento cubre **solo el Pilar 2**.

## Goals

- Responder preguntas libres por voz o texto (p. ej. "¿qué pasó en el
  patio en la última hora?") usando un LLM **local**, sin depender de
  internet, reemplazando el fallback "Comando no reconocido" cuando
  `interpretar_comando` devuelve `"desconocido"`.
- Generar un **resumen narrado del turno** (tipo "entrega de turno"),
  reutilizando una sola función tanto desde un botón manual como
  automáticamente al cerrar turno.
- Evaluación formal con el mismo rigor que el Pilar 1: un conjunto de
  preguntas etiquetadas (pregunta → función esperada) y un porcentaje de
  acierto medible, no solo "probé unas preguntas a mano".
- El modelo solo puede **leer** datos — nunca ejecutar ni sugerir una
  función que modifique la base de datos.

## Non-goals (por ahora)

- No hay memoria conversacional multi-turno: cada pregunta se resuelve de
  forma aislada (stateless), igual que un comando de voz hoy.
- No se toca `interpretar_comando` para los comandos ya reconocidos (zoom,
  mover cámara, ampliar, capturar evidencia) — el LLM entra **solo**
  cuando el regex no reconoce nada.
- No se construye el capítulo de pentesting en este documento.
- No se agregan nuevas acciones de **escritura** ejecutables por voz o
  texto (p. ej. "cierra el turno", "atiende la incidencia 5") — eso
  quedaría, si se decide alguna vez, como una extensión posterior y
  explícitamente evaluada por separado, no colada dentro de este pilar.

## Anti-goals

- No dejar que el modelo ejecute o pueda ser inducido a ejecutar una
  función que modifique datos — rompería las garantías de cadena de
  custodia que ya protegen la evidencia en el Pilar 1. Un modelo chico que
  a veces se equivoca no puede tener ese poder.
- No perseguir un chat conversacional ambicioso (memoria, contexto largo)
  que el hardware disponible (CPU sin GPU dedicada, modelo ~1.5B) no
  sostendría de forma confiable — mejor algo acotado y confiable que
  algo impresionante pero inconsistente.

## Constraints

- Mismo PC de siempre, probablemente sin GPU dedicada: el LLM debe
  responder en un tiempo razonable solo con CPU.
- Stack existente a reusar, no reescribir: `voice_service.py`
  (`interpretar_comando`, `AsistenteVozThread`, `hablar`),
  `comando_model.py`, `incidencia_model.py`, `turno_model.py`,
  `monitoreo_controller.py`, `turno_controller.py`.
- `incidencia_model.listar()` hoy solo acepta `limite` (sin filtro por
  zona ni fecha) — no alcanza para responder preguntas acotadas en zona o
  tiempo; necesita extenderse.
- Tiempo disponible: amplio, sin fecha de entrega apremiante.

## Approaches considered

Para el único punto con alternativas reales de construcción — cómo el LLM
indica qué función de datos quiere usar:

1. **Tool-calling nativo de Ollama (elegido).** Se describen las funciones
   disponibles (nombre + parámetros) en la llamada a la API de Ollama, y
   el modelo devuelve un JSON estructurado (`{"name": ..., "arguments":
   {...}}`). Qwen2.5 está entrenado para este formato, así que no requiere
   parsing propio frágil, y es directamente evaluable (se compara el JSON
   devuelto contra el esperado).
2. **Formato de texto inventado y parseado con regex.** Más portable entre
   modelos, pero más frágil (el modelo puede escribir el formato mal) y
   reinventa algo que la Opción 1 ya resuelve.
3. **Clasificar intención + extraer parámetros por separado.** El LLM
   solo elige una categoría de una lista fija; el código extrae
   zona/fecha con reglas simples, parecido a `interpretar_comando` hoy.
   Menos flexible para preguntas con fraseo variado, que es justamente lo
   que se busca agregar.

Se elige la opción 1.

## Decisiones ya tomadas

- **Runtime del LLM:** Ollama (API HTTP en `localhost`) — evita compilar
  librerías de IA nativas en Windows y mantiene todo 100% local.
- **Modelo candidato:** Qwen2.5 1.5B instruct (buen desempeño en español,
  tamaño razonable en CPU). El nombre exacto del modelo vive en
  configuración, no hardcodeado, para poder subir de tamaño si el hardware
  mejora sin tocar código.
- **Arquitectura de acceso a datos:** Opción B confirmada — el modelo
  elige entre funciones Python ya existentes y probadas; nunca genera SQL
  libre.
- **Mecanismo de tool-calling:** API nativa de "tools" de Ollama (opción 1
  de las consideradas arriba).
- **Alcance de herramientas expuestas al modelo — solo lectura:**
  listar incidencias (con filtros nuevos), listar evidencias, conteos por
  tipo/zona, historial de turnos. Nunca `atender()`, `eliminar()`,
  `cerrar()` ni ninguna función de escritura.
- **Extensión de `incidencia_model.listar()`:** se agregan parámetros
  opcionales `zona=None, desde=None, hasta=None`, compatible hacia atrás
  con las llamadas existentes que no los pasan.
- **Punto de enganche en el controlador:** hoy tanto el texto manual
  (`_procesar_comando_manual`) como la voz (`_on_comando_voz_reconocido`)
  llaman a `_ejecutar_comando(accion, zona)`, que no recibe el texto
  original cuando `accion == "desconocido"`. Esa rama pasa a enviar el
  `texto` original al asistente conversacional en vez de devolver
  "Comando no reconocido".
- **Ejecución asíncrona:** la llamada al LLM corre en su propio `QThread`,
  igual patrón que `DetectorAmenazaThread` (Pilar 1) — no se bloquea la
  UI esperando la respuesta. El registro en `comando_model` y la llamada
  a `hablar()` se mueven al callback de la señal de resultado (hoy
  ocurren inline justo después de `_ejecutar_comando`).
- **Resumen narrado de turno — mismo disparador doble decidido con el
  usuario:** una sola función reusable, p. ej.
  `generar_resumen_turno(desde, hasta)`, invocada por dos caminos:
  1. Un botón "Generar resumen" (rango manual, o por defecto desde que
     empezó el turno actual).
  2. Automáticamente dentro de `TurnoController.cerrar()`
     (`turno_controller.py:24`), antes de `view.set_turno_abierto(False)`,
     como reporte de entrega de turno.
- **Sin memoria conversacional:** cada pregunta/resumen es una llamada
  independiente al modelo (stateless).
- **Degradación ante falla:** si Ollama no está corriendo o el modelo no
  responde, el asistente emite un mensaje claro de "no disponible" (mismo
  patrón que `amenaza_service.no_disponible`) sin romper el resto de
  comandos ya reconocidos (zoom, mover, capturar, etc., que no dependen
  del LLM).

## Alcance de "local" (decidido con el usuario)

Solo el **LLM** es local. El reconocimiento de voz sigue usando
`recognize_google` (requiere internet), igual que hoy; el asistente por
**texto escrito** funciona 100% offline. Se documenta en la tesis como
limitación conocida y trabajo futuro (reemplazo por Vosk/Whisper).

## Llamadas del diseñador tras el chequeo del constructor (a revisar)

- **Preguntas que chocan con el regex existente.** `interpretar_comando`
  matchea `captur|evidencia|foto` en cualquier parte del texto, así que
  "¿cuántas evidencias hay en el patio?" dispararía `capturar_evidencia`
  (escribe archivo y fila en BD), lo opuesto a la garantía de solo lectura.
  Solución: una **compuerta de pregunta delante del regex** — si el texto
  empieza con "¿" o contiene una palabra interrogativa (qué, cuántos/as,
  cuándo, hubo, cuál, dónde, quién, resumen), va directo al asistente y
  nunca llega a `interpretar_comando`. `interpretar_comando` queda sin
  cambios; el non-goal original se refiere a esa función, no a lo que
  corre antes. Las frases imperativas ("capturar evidencia en patio")
  siguen por el camino de siempre. Los casos de colisión entran al
  conjunto de evaluación como pruebas de regresión.
- **Cierre de turno.** Cerrar el turno **nunca espera** al LLM: `cerrar()`
  se completa igual que hoy y el resumen llega después, de forma
  asíncrona, se muestra en el registro de eventos y se habla por TTS. Como
  `TurnoController` no tiene hilos ni TTS, emite una señal/callback con
  (id_turno, FechaInicio, FechaFin) que `app_controller` conecta al
  componente que ya maneja el asistente. Si Ollama no responde, el cierre
  igual termina y se muestra un aviso. El resumen **no se persiste en BD**
  en este pilar (evita migración de esquema); queda como mejora futura.
- **Filtros en todas las funciones de lectura.** `evidencia_model.listar`,
  `conteo_por_tipo`, `conteo_por_zona` y `listar_historial` reciben los
  mismos opcionales (`zona`, `desde`, `hasta`), compatibles hacia atrás.
  El resumen de turno usa la **ventana de tiempo** (FechaInicio del turno
  → ahora, desde `turno_model.turno_abierto`), no `IdTurno`, porque hay
  incidencias con `IdTurno` nulo.
- **Fechas relativas.** El modelo no hace aritmética de fechas: las
  herramientas reciben `minutos_atras` (entero) y el código calcula
  `desde`/`hasta`. Además se inyecta la hora actual en el prompt.
- **Barra de evaluación.** Sin umbral mínimo impuesto: se reporta el %
  real con honestidad, como en el Pilar 1. La **primera tarea del plan es
  un spike de factibilidad** (Qwen2.5 1.5B en CPU con las cámaras y YOLO
  activos: latencia y acierto sobre ~20 preguntas). Si es inviable, el
  plan escala a un modelo mayor o a la opción 3 (clasificar intención +
  extraer parámetros por reglas).
- **Resultado largo.** Se trunca a lo que quepa en
  `ComandosVoz.Resultado` (NVARCHAR(200)) al registrar; el texto completo
  se muestra y se habla sin truncar.

## Evaluación

- Igual rigor que el Pilar 1: un conjunto de preguntas etiquetadas
  (pregunta en español → función + argumentos esperados) ejecutado contra
  el modelo real, midiendo % de acierto de selección de función (no
  calidad de la prosa de la respuesta, que es subjetiva).
- La narración final (texto generado a partir de los datos ya obtenidos)
  se reporta aparte, con ejemplos cualitativos — no se le exige una
  métrica numérica, igual que no se le exige al texto de alerta de
  Telegram del Pilar 1.

## Lo que queda para la siguiente conversación / para quien lo construya

- Elegir y confirmar la versión/tag exacta del modelo en Ollama (p. ej.
  `qwen2.5:1.5b-instruct`) a instalar y documentar como requisito previo.
- Redactar el prompt de sistema exacto que describe al modelo las
  herramientas disponibles (nombre, parámetros, cuándo usar cada una).
- Construir el conjunto de preguntas de evaluación etiquetadas.
- Definir un timeout razonable para la respuesta del LLM antes de
  degradar a "asistente no disponible".
- Confirmar en qué vista exacta vive el botón "Generar resumen"
  (dashboard de monitoreo vs. vista de turnos).

## Adenda: resultado del spike y cambio de enfoque (opción 3)

**Resultado del spike (medido, 2026-11-27).** `qwen2.5:1.5b-instruct` en
Ollama 0.40.18, CPU sin GPU: **0/12** aciertos con el prompt del spike y
**0/4** con el prompt de producción (5 herramientas). El modelo no devuelve
`tool_calls`: responde en prosa pidiendo aclaraciones. Latencia 13–48 s por
elección (unos 45 s con las 5 herramientas, porque el prompt crece). Criterio
de la sección Evaluación incumplido → no-go del tool-calling nativo.

**Decisión del usuario:** "reglas + LLM" (opción 3 de *Approaches
considered*). El usuario aprobó el enfoque; esta adenda lo baja a diseño.

**Diseño.**
- `interpretar_pregunta(texto, zonas, ahora)` → `(herramienta, argumentos)`
  o `None`. Determinista, sin LLM, sin red. Reglas sobre texto sin tildes:
  1. *Zona*: el nombre de una zona conocida (lista de la BD) aparece en el texto.
  2. *Tiempo*: "última hora", "media hora", "hace N minutos/horas",
     "últimos N minutos/horas", "hoy" (desde medianoche); N en cifras o en
     palabras (un..doce). Se traduce a `minutos_atras`.
  3. *Herramienta*, por prioridad: turno(s)/guardia → `listar_historial_turnos`;
     foto/video/imagen/evidencia → `listar_evidencias`; "por zona"/"cada
     zona"/"qué zona"/"dónde hubo más" → `contar_incidencias_por_zona`;
     cuánt*/cuenta/total/"por tipo"/desglose → `contar_incidencias_por_tipo`;
     cualquier otra mención del dominio (incidencia, alerta, evento, pasó,
     ocurrió, hubo, sabotaje, pánico, amenaza, novedad…) →
     `listar_incidencias`; sin ninguna → `None`.
- `responder` usa las reglas para elegir la función; el LLM **solo narra**:
  recibe la pregunta y los datos ya obtenidos (filas compactadas, con el
  total calculado en código) y redacta 1–3 frases. Un modelo que redacta no
  necesita seguir el protocolo de funciones, que es justo donde falló.
- Sin función reconocida → mensaje fijo con un ejemplo de pregunta; sin
  filas → mensaje fijo (sin llamar al LLM). Si el LLM no está disponible,
  la tarea avisa como antes (`AsistenteNoDisponible`).
- La lista blanca de lectura, la compuerta `es_pregunta` y el control de
  captura **no cambian**.
- Se retira el tool-calling nativo (`HERRAMIENTAS` como esquema Ollama,
  `elegir_herramienta`): código muerto que prometería lo que no cumple.

**Evaluación (honesta, sin sobreajuste).** El dataset de 44 preguntas pasa a
ser de **desarrollo** (se miró al escribir las reglas). El conjunto de
**prueba** (`preguntas_asistente_prueba.json`, 33 preguntas, incluidas 4
fuera de dominio que deben dar `None`) se escribió y congeló en git *antes*
de implementar. Se reportan ambos por separado; la cifra de la tesis es la de
prueba. Limitación declarada: ambos conjuntos los redactó el mismo autor.
Además se mide la **fidelidad numérica** de la narración (todo número que el
LLM escribe debe existir en los datos o en la pregunta) y su latencia, sobre
casos con datos fijos.

**Costo si esta decisión resulta mala:** las reglas no cubren fraseos
inesperados (se ve en la cifra de prueba); el camino de salida es ampliar
reglas o subir de modelo para volver al tool-calling.

## Adenda 2: guardarrail de la narracion (medicion y decision)

**Medicion (reglas + LLM, qwen2.5:1.5b, 8 casos con datos fijos).** Con
una fila o con conteos el LLM redacta bien; con listas de varias filas omite
filas, mezcla categorias o escribe basura (p. ej. "Los ultimos turnos d
duraron 455 minutos", omitiendo un turno). Cobertura de hechos clave: 5/8.
Fidelidad numerica 8/8 (no detecta omisiones ni atribuciones erroneas).

**Decision del usuario:** guardarrail y merge.

**Diseno.** `asistente_verificacion.py`: `problemas(respuesta, filas,
herramienta, fuente)` rechaza una narracion con cifras/horas/fechas ajenas a
los datos entregados o que no mencione los hechos clave (tipo y zona de las
primeras 3 filas; el total si hay mas filas; cada categoria y total en los
conteos; las duraciones en los turnos). Si la rechaza, o si el LLM falla o no
esta disponible, `plantilla(herramienta, filas)` devuelve una respuesta
determinista con los mismos datos. La plantilla pasa su propio verificador
(test parametrizado sobre los casos de evaluacion). Aplica tambien al
resumen de turno (`resumen_turno`).

**Cambio de comportamiento.** Con Ollama caido ya no se avisa "no disponible"
para preguntas: se responde con la plantilla.

**Hallazgos de la revision independiente del guardarrail (corregidos).** (1) La
fuente de cifras incluia la pregunta del usuario: con 1 sabotaje en los datos, '¿es
cierto que hubo 7 sabotajes?' recibio 'Si, hay 7' del LLM real y se acepto. Ahora la
fuente son solo los datos (`fuente_de_datos`). (2) Una negacion ('no hubo ningun
sabotaje') o una afirmacion de estado/gravedad ('ya atendido', 'leve') pasaba por
contener las palabras clave: ahora se rechazan. (3) En los conteos el prompt pedia el
total pero el verificador lo rechazaba: la suma ahora es una cifra valida. (4) Se
rechazan HTML/enlaces y respuestas de mas de 400 caracteres. El verificador es un
filtro heuristico: reduce las narraciones malas, no garantiza que lo que pasa sea cierto.

**Limites declarados.** No verifica la asociacion de cada hecho a su fila
("dos videos y una foto" cuando es uno de cada), ni numeros escritos con
letras fuera del total, ni la calidad de la prosa. La evaluacion reporta por
separado cuantas veces el LLM pasa el guardarrail y la calidad de la respuesta
final con metricas independientes del verificador.
