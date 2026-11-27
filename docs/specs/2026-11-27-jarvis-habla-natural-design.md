# Jarvis: habla natural, control del programa y sugerencias — diseño

Estado: **borrador para aprobación**. Fecha: 2026-11-27. Autor del diseño: el
implementador (asistente de código), con las decisiones del usuario marcadas
como tales. Continúa el [Pilar 2](2026-11-27-pilar-conversacional-design.md)
(asistente de datos con reglas + LLM local + guardarraíl), ya integrado en `master`.

## 1. Intención y por qué

El usuario quiere que el asistente de ProyectoCAM ("Jarvis") se use **como si
se hablara con una persona**: "hola jarvis, ¿puedes acercar el patio?", "¿qué
pasó en las últimas horas?", "jarvis, marca esa incidencia como atendida". Debe
(a) **controlar el programa** por voz, (b) **responder** sobre los datos y (c)
**sugerir qué ejecutar y mostrar** cuando se le dice algo abierto ("¿qué me
recomiendas?"), ejecutándolo solo con confirmación. El usuario pidió que esté
"muy pulido": pocas cosas, bien hechas, seguras y medidas.

Motivo medido (ver `docs/resultados/evaluacion_asistente.md`, sección 3): con 38
frases conversacionales escritas por el implementador, la primera corrida dio
9/12 en preguntas de datos, 9/14 en comandos, 0/7 en sugerencias (no existe), y
**3 ejecuciones erróneas**: una captura real por "toma nota de las evidencias"
(ya corregida), "regresa el zoom a normal" que hace zoom in, y "puedes
mostrarme las fotos" que amplía la cámara en vez de listarlas. Las causas son
estructurales: comandos por palabras clave sueltas, tres lógicas separadas
(comandos / datos / nada) y ninguna noción de riesgo por acción.

## 2. Objetivos, no objetivos y anti-objetivos

**Objetivos**
- Entender habla natural en español (cortesías, conjugaciones, elipsis, "un poco más").
- Un **único punto** por donde pasa toda acción, con **riesgo declarado**; lo que escribe nunca se ejecuta sin la regla de su nivel.
- Confirmar por **voz ("jarvis, sí") o por botón en pantalla**, con vencimiento.
- Sugerencias por reglas, redactadas por el LLM bajo el guardarraíl existente.
- Medible: conjuntos etiquetados, guiones de diálogo y una prueba de extremo a extremo con audio.

**No objetivos** (fuera de esta entrega)
- Sugerencias **proactivas** (Jarvis hablando por su cuenta): solo sugiere cuando se le pide.
- Que el LLM elija acciones (el modelo local falló 0/12 eligiendo funciones; no se reintenta).
- Reconocimiento de voz sin internet, identificación de hablante, varios usuarios simultáneos.
- Cambiar las pantallas existentes, salvo los filtros de Incidencias/Evidencias y la tarjeta de confirmación.

**Anti-objetivos** (aunque "funcione", es un fracaso si ocurre)
- Ejecutar una acción distinta a la pedida, o una que escribe sin que se pidiera.
- Delatar al operador: hablar en voz alta de un pánico o activar/apagar el mecanismo de pánico por voz.
- Que un tercero cerca del micrófono, sin decir "jarvis", ejecute algo.
- Responder con datos de más como si respondieran la pregunta (política ya vigente del Pilar 2).

## 3. Enfoques considerados

- **A. Ampliar lo que hay** (más sinónimos en `interpretar_comando` + módulo de sugerencias en el controlador). Rápido, pero deja tres lógicas con seguridad propia; las ejecuciones erróneas medidas nacen de esas costuras.
- **B. Capa de intenciones única con registro de acciones y riesgo (elegido).** Puerta → normalizador → intérprete → contexto → registro → despacho; las escrituras pasan por un punto central de confirmación.
- **C. LLM que decide la acción.** Descartado: 0/12 medido al elegir funciones y es inadmisible dejarle elegir escrituras.

El usuario eligió **B** ("Con B").

## 4. Decisiones del usuario

- Aceptar sugerencias **por voz y por botón** (opción 3), con vencimiento ~15 s; las acciones que escriben siempre muestran además el botón.
- Alcance de acciones: **cámaras y zonas + navegar la app + modificar registros con confirmación** (opción 3, "Los 3").
- Riesgo: leer/mostrar directo; escribir de bajo impacto (capturar) directo **si es orden explícita**; escribir de alto impacto (atender incidencias, abrir/cerrar turno) **siempre** con confirmación ("Me sirve").
- Incluir **todas** las capacidades propuestas, entregadas en **dos tandas**: la primera con la selección recomendada y la segunda con el resto.

## 5. Arquitectura

### 5.1 Flujo de una frase

```
voz: texto + hipótesis ─┐
texto escrito ──────────┤
                        ▼
   [Puerta]  voz exige "jarvis"; se ignora el micrófono mientras Jarvis habla
        ▼
   [Normalizador]  minúsculas, sin tildes, quita cortesías/muletillas y "jarvis",
                   conjugaciones → infinitivo (tabla), números en palabras
        ▼
   [¿Respuesta a algo pendiente?]  confirmación (sí/no/cancela) o aclaración
        ▼
   [Intérprete]  acción + ranuras (zona, tiempo, tipo, dirección, cantidad, referencia)
        ▼
   [Contexto]  elipsis ("¿y en el ingreso?"), pronombres ("acércalo", "esa incidencia")
        ▼
   [Faltantes]  si falta una ranura obligatoria: pregunta (aclaración)
        ▼
   [Registro de acciones]  nivel de riesgo → ejecutar | pedir confirmación
        ▼
   ResultadoDeAccion { texto_pantalla, texto_hablado, sensible, pendiente? }
```

Todo es **determinista y sin LLM**, salvo la redacción de respuestas de datos y
de sugerencias, que ya pasa por `asistente_verificacion` (guardarraíl + plantilla).

### 5.2 Registro de acciones y riesgo

Cada acción declara: nombre, **nivel de riesgo**, ranuras obligatorias, rol
mínimo, ejecutor (que **llama a los controladores existentes**, nunca a los
modelos directamente, para heredar sus reglas y permisos), una función para
**describirse** en la tarjeta de confirmación, y si su resultado es **sensible**.

| Nivel | Qué es | Regla |
|---|---|---|
| LEER | consultas de datos, estado, verificar integridad | directo |
| MOSTRAR | abrir una pantalla (con filtros), vista general, ampliar | directo |
| CÁMARA | acercar, alejar, restablecer zoom, mover PTZ, reconectar | directo (reversible) |
| ESCRIBIR_BAJO | capturar evidencia | directo si orden explícita; confirmación si viene de una sugerencia o frase ambigua |
| ESCRIBIR_ALTO | atender incidencia(s), abrir/cerrar turno, **apagar** la detección de amenazas | **siempre** confirmación |
| EXTERNO | enviar a Telegram (tanda 2) | **siempre** confirmación |
| PROHIBIDA | pánico, eliminar evidencias, quitar cámaras, configuración de Telegram, activar/apagar la **detección de gesto**, crear usuarios | inalcanzable por voz; si se pide, Jarvis dice que se hace a mano |

Hoy solo el Administrador elimina evidencias y quita cámaras; atender
incidencias y abrir/cerrar turno no tienen restricción de rol. Jarvis hereda
exactamente eso al usar los mismos controladores. La detección de gesto es el
mecanismo del pánico silencioso (el manual dice que no es comando de voz para no
delatar al operador): encenderla o apagarla por voz abriría una vía para
desactivar la protección del operador, por eso es PROHIBIDA.

### 5.3 Confirmación pendiente

- Estado `ConfirmacionPendiente { acciones (1-2), origen, creada, vence }`; **una sola** a la vez; una nueva reemplaza a la anterior y Jarvis lo dice.
- Origen: `alto_impacto` | `sugerencia` | `ambigua`.
- Se resuelve por **voz** ("jarvis, sí / dale / confirmo / hazlo" · "jarvis, no / cancela / olvídalo") o por **botón** Aceptar/Cancelar de una **tarjeta visible desde cualquier pantalla** (cabecera de la ventana principal, con cuenta regresiva).
- Vence a los **15 s** y **nunca se ejecuta al vencer**. Un "sí" sin pendiente se ignora (sin respuesta).
- Se audita quién la resolvió y **cómo** (voz o botón).

### 5.4 Contexto de diálogo

Memoria en proceso (se borra al cerrar sesión): última zona, última acción, últimas
incidencias mostradas/nombradas (ids), último tema consultado. Sirve para
"¿y en el ingreso?", "acércalo más", "un poco más a la derecha", "regrésalo",
"otra vez", "repite" y "esa incidencia". Caduca a los 5 minutos de inactividad.

**Referencias:** "esa incidencia" = la última mencionada si es una sola; "la
última sin atender del patio" se resuelve consultando. Con **más de un candidato
Jarvis pregunta** ("¿cuál? la 1, sabotaje en Patio a las 11:20; la 2…") y acepta
"la primera". Nunca adivina entre varias para una acción que escribe.

**Aclaraciones:** si falta una ranura obligatoria (p. ej. la zona), Jarvis
pregunta y espera hasta 10 s una respuesta corta ("patio"); esa respuesta **no**
exige decir "jarvis".

### 5.5 Voz de entrada (STT) y de salida (TTS)

- **Entrada.** `AsistenteVozThread` deja de interpretar: emite el texto crudo y las
  **hipótesis alternativas** (`recognize_google(..., show_all=True)`); el
  intérprete elige la primera que contenga "jarvis" y se entienda, con variantes
  toleradas del nombre ("yarvis", "harvis", "jarbis"; lista a validar con el
  micrófono real). El comando escrito no exige "jarvis". La interfaz muestra
  **"Escuché: …"** para detectar errores de reconocimiento y un indicador de
  escuchando / activado.
- **Salida.** Un **gestor de voz** con cola y bandera `hablando` reemplaza a
  `hablar()` (que hoy crea un motor por frase en hilos sueltos): una frase a la
  vez, el micrófono se ignora mientras habla y 0,7 s después, comando
  **"silencio"** (solo pantalla) y "habla otra vez". Respuestas sensibles: ver 6.

### 5.6 Sugerencias

Solo ante una petición abierta ("¿qué me recomiendas?", "¿hay algo pendiente?",
"¿qué reviso?"). Reglas en orden de prioridad sobre incidencias **sin atender**
del turno abierto (o de las últimas 8 h sin turno) y el estado de cámaras:

1. Pánico o amenaza sin atender → ampliar la zona + capturar evidencia (**sensible**: voz neutra).
2. Sabotaje sin atender → mostrar las incidencias sin atender de esa zona + ampliar la zona.
3. Cámara caída → reconectar esa zona.
4. Sin pendientes → "No hay pendientes", y ofrece la vista general.

Una sugerencia es **una o dos acciones** mostradas en la tarjeta, que una sola
confirmación ejecuta en orden. El LLM solo redacta la frase (guardarraíl +
plantilla de respaldo); cuáles acciones proponer lo deciden las reglas.

## 6. Seguridad (obligatoria, no opcional)

1. **Pánico silencioso.** Jarvis no lo activa, no lo apaga y no lo nombra en voz.
2. **Información sensible.** Hallazgo: hoy `_decir` habla cualquier respuesta, así que "¿hubo pánico hoy?" se leería en voz alta con el agresor presente. Cualquier respuesta o sugerencia que involucre incidencias de tipo **Pánico o Amenaza** se muestra **solo en pantalla**; la voz dice "La información está en pantalla".
3. **Palabra de activación** para voz (ver 5.1) y micrófono ignorado mientras Jarvis habla.
4. **Un nivel por acción, un solo punto de despacho**: ninguna acción ESCRIBIR_ALTO/EXTERNO se ejecuta sin confirmación; las PROHIBIDAS no existen en el registro.
5. **Auditoría**: cada acción queda en `ComandosVoz`; se agrega la columna `Origen` (`voz`, `texto`, `boton`) y `Confirmada_por` (`voz`, `boton`, `directa`).
6. Roles respetados por reutilizar los controladores; eliminar / quitar cámara / configurar Telegram no existen por voz.
7. Todo error dentro del despacho se atrapa y se informa; un hilo nunca deja escapar una excepción (lección del Pilar 2).

## 7. Catálogo de acciones

### Tanda 1

| Grupo | Acciones | Nivel |
|---|---|---|
| Cámaras | acercar, alejar, zoom normal, mover (4 direcciones, "un poco más"), ampliar, vista general, **reconectar** una zona | CÁMARA / MOSTRAR |
| Captura | capturar evidencia | ESCRIBIR_BAJO |
| Datos | todo lo del asistente actual (incidencias, evidencias, conteos, turnos) | LEER |
| Estado | "¿qué cámaras están caídas?", "¿cuánto llevo de turno?" | LEER |
| Detecciones | **activar** la detección de amenazas (directo); **apagarla** (confirmación) | CÁMARA / ESCRIBIR_ALTO |
| Fatiga | "jarvis, sigo atento" confirma el control de fatiga **solo si hay una confirmación pendiente** | CÁMARA |
| Navegar | abrir Incidencias, Evidencias, Turnos, Reportes, Cámaras, Telegram, con filtros (zona, tipo, solo sin atender, ventana) | MOSTRAR |
| Evidencias | "muéstrame la última evidencia del patio"; **verificar integridad** ("¿la evidencia 5 fue alterada?": recalcula el SHA-256 y compara con el guardado) | MOSTRAR / LEER |
| Registros | atender una o varias incidencias; abrir turno; cerrar turno (mantiene el resumen automático de cierre) | ESCRIBIR_ALTO |
| Diálogo | contexto, aclaraciones, "repite", "regrésalo", "ayuda / ¿qué puedes hacer?", saludos y cortesía, "silencio" | — |
| Sugerencias | las reglas de 5.6 | confirmación |

### Tanda 2 (diseñada, se implementa después)

- **Telegram** ("envía una prueba", "manda la última evidencia al celular"): EXTERNO, siempre confirmación.
- **Reportes** ("genera el reporte de personal de hoy").
- **Modo ronda** (recorre las zonas ampliando cada una unos segundos; "detén la ronda").
- **Alias de zona configurables** en la base de datos ("la entrada", "el parqueo"); en la tanda 1 los sinónimos van en una tabla de código, como en el clasificador de datos.

## 8. Cambios necesarios fuera de Jarvis

- `IncidenciasView` y `EvidenciasView`: **filtros** (zona, tipo, solo sin atender, ventana de tiempo) y selección programática de una fila.
- `MainWindow`: tarjeta de confirmación global; ya expone `mostrar_seccion(clave)`.
- `hash_service`: función de verificación contra el hash guardado.
- Base de datos: columnas de auditoría en `ComandosVoz` mediante un script SQL incremental (como `solo_procedimientos.sql`), sin tocar los datos existentes.
- **Prerrequisito conocido:** con PyQt6 6.12.1 `DashboardView` no se construye (`AdjustToMinimumContentsLength`); sin resolverlo no hay prueba en vivo de nada de esto. Se incluye arreglarlo como primera tarea.

## 9. Evaluación

- **Regresión:** el conjunto conversacional (38 frases) pasa a ser de regresión; meta **cero ejecuciones erróneas** y mejorar los correctos; se agrega el criterio "ninguna acción de riesgo ≥ ESCRIBIR_ALTO se ejecuta sin confirmación".
- **Guiones de diálogo** (pruebas multi-turno, sin voz): sugerir → "jarvis, sí"; "sí" sin pendiente; vencimiento; reemplazo; aclaración de zona; "¿y en el ingreso?"; referencia ambigua; respuesta sensible muda.
- **Propiedades de seguridad** (pruebas que recorren todo el registro): ninguna acción PROHIBIDA es alcanzable; toda respuesta con Pánico/Amenaza es sensible; ninguna escritura alta se ejecuta directa.
- **Extremo a extremo con audio:** un script genera la frase con la voz del sistema, la reproduce, la reconoce con el reconocedor real y mide qué se ejecutó. Requiere micrófono e internet; no corre en `pytest`.
- **Conjunto ciego:** las frases que el usuario escriba sin conocer las reglas; es la única cifra citable como externa.
- Se reportan siempre los **límites** (qué no se comprueba), como en el Pilar 2.

## 10. Entrega

**Tanda 1**, en tres fases, cada una usable y con su revisión:
1. **Núcleo y seguridad:** arreglo de PyQt6; gestor de voz; STT con hipótesis y palabra de activación; normalizador; intérprete; registro de acciones; confirmación pendiente con tarjeta; auditoría; migración de los comandos de cámara y del asistente de datos al registro; regla de información sensible.
2. **Navegar, registros y evidencia:** filtros de pantallas, navegación, atender/turnos, detecciones, fatiga, estado, reconectar, verificación de integridad.
3. **Contexto y sugerencias:** contexto de diálogo, aclaraciones, ayuda y saludos, sugerencias, prueba con audio, conjunto ciego.

**Tanda 2:** Telegram, reportes, ronda, alias configurables.

## 11. Riesgos y lo que no se sabe

- **Reconocimiento de "jarvis"**: Google STT con es-PE puede transcribirlo de formas inesperadas; hay que medirlo con el micrófono real antes de fijar la lista de variantes (no hay dato aún).
- **Latencia** del LLM con cámaras y YOLO activos: nunca medida; las respuestas tienen plantilla de respaldo, y las acciones no dependen del LLM.
- **Ruido ambiente** en el uso real (feria, sala con gente): la palabra de activación lo mitiga pero no está medido.
- La detección de "silencio de Jarvis" para ignorar el micrófono depende del motor de voz de Windows; puede dejar un eco residual.
- `DashboardView` no se construye hoy en este entorno (ver 8): hasta arreglarlo, nada de lo visual se puede probar en vivo.

## 12. Lo que queda al constructor

Nombres de módulos y clases, la tabla exacta de conjugaciones, el formato de la
tarjeta, la lista final de cortesías y muletillas, y el orden de las tareas
dentro de cada fase. No puede cambiar: los niveles de riesgo de 5.2, la lista de
acciones PROHIBIDAS, la regla de información sensible, ni el vencimiento sin
ejecución de 5.3.
