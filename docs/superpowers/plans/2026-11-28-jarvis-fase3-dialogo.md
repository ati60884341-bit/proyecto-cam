# Jarvis — contexto, aclaraciones, sugerencias y evaluación con audio (Fase 3) Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que Jarvis converse de verdad: recuerde de qué se estaba hablando (zona, última acción, incidencias nombradas), entienda "acércalo más", "¿y en el ingreso?", "regrésalo", "otra vez" y "atiende esa", pregunte lo que falta en vez de rendirse, sugiera qué revisar cuando se lo piden, responda a saludos, ayuda y "silencio", y se mida de extremo a extremo con audio y con un conjunto ciego.

**Architecture:** Dos módulos puros nuevos (`contexto.py`, `aclaracion.py`) más un módulo de resolución (`dialogo.py`) y otro de reglas de sugerencia (`sugerencias.py`), todos sin Qt ni BD ni LLM; el núcleo los consulta **después** de la puerta y **antes** del registro de acciones, de modo que todo lo que se resuelve con contexto sigue pasando por el mismo `_comando` (riesgo, confirmación, sensibilidad). El controlador solo alimenta el contexto con lo que muestra la interfaz. La evaluación con audio y el conjunto ciego son scripts fuera de `pytest`, con su lógica pura probada.

**Tech Stack:** Python 3.12, PyQt6 6.12.1, pytest, SpeechRecognition (Google), System.Speech (Windows).

**Spec:** `docs/specs/2026-11-27-jarvis-habla-natural-design.md` (secciones 5.3, 5.4, 5.6, 6, 7 —diálogo y sugerencias—, 9 y 10). Planes previos, ya en `master`: 1A, 1B, 1C, Fase 2 y el barrido de menores (`docs/superpowers/plans/2026-11-2*-jarvis-*.md`). Rama de trabajo: `jarvis-fase3`.

**Serie.** 1A, 1B, 1C, Fase 2, menores (hechos) → **Fase 3 (este)** → Tanda 2 (Telegram, reportes, ronda, alias de zona configurables).

## Global Constraints

- **Riesgo (5.2) intacto:** lo que se resuelve con contexto o aclaración **no cambia de nivel**: una lectura sigue siendo lectura; cualquier `ESCRIBIR_*` resuelto por contexto va **siempre a confirmación** (una captura con la zona inferida también, 5.2); ninguna sugerencia se ejecuta sin confirmación.
- **Contexto (5.4):** memoria en proceso (se pierde al cerrar sesión); caduca a los **5 minutos** de inactividad; guarda última zona, última acción, últimas incidencias mostradas o nombradas (ids) y el último tema consultado. Nunca adivina entre varias para una acción que escribe: con más de un candidato **pregunta**.
- **Aclaración (5.4):** espera hasta **10 s** una respuesta corta; esa respuesta se acepta **sin** "jarvis" solo si la acción aclarada es LEER, MOSTRAR o CÁMARA; para cualquier `ESCRIBIR_*` **exige** "jarvis" por voz (un tercero diría "patio" y completaría una captura). Vence sin ejecutar nada.
- **Sugerencias (5.6):** solo ante una petición abierta ("¿qué me recomiendas?", "¿hay algo pendiente?", "¿qué reviso?"); las reglas deciden las acciones (nunca el LLM); una o dos acciones; una sola confirmación las ejecuta en orden; la regla 1 (Pánico/Amenaza) es **sensible**: la voz dice solo el mensaje neutro.
- **Voz (5.5):** "silencio" y "habla otra vez" requieren la palabra de activación; el silencio solo calla la voz (la pantalla sigue).
- **Pánico silencioso (6.1):** nada de esta fase activa, apaga ni nombra en voz el pánico; las incidencias de Pánico/Amenaza se **excluyen** de lo atendible aunque estén en el contexto.
- Convenciones del repo: identificadores en español sin tildes; tests en `tests/<área>/` sin `__init__.py` y con nombres de archivo únicos; `git add` por ruta explícita; commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Tests: `venv/Scripts/python.exe -m pytest <ruta> -q -p no:cacheprovider`. **Parches grandes** con la herramienta Write a un `.py` del scratchpad (los heredocs de Bash con comillas o barras fallan). Qt: la aridad de una señal debe coincidir con sus conexiones y con los fakes de `conftest.py`.

## Decisiones del plan (el diseñador, no el usuario; su costo si están mal)

| # | Decisión | Costo si está mal |
|---|---|---|
| D1 | La elipsis ("¿y en el ingreso?") solo cambia la **zona** de la última acción de cámara o de la última consulta de datos; cambiar el tiempo o el tipo ("¿y ayer?") no se entiende todavía. | "¿y ayer?" responde "no entendí". |
| D2 | "Regrésalo" tras un zoom = zoom normal; tras mover = la dirección opuesta; en otro caso pregunta qué deshacer. | Quien espere otra cosa recibe una pregunta, nunca una acción equivocada. |
| D3 | Toda sugerencia, incluso la de "no hay pendientes → vista general", pasa por confirmación; la tarjeta describe las **acciones** con texto determinista. | Una confirmación más para algo inocuo. |
| D4 | El LLM redacta una frase corta de contexto para la sugerencia, **asíncrona y solo en la bitácora**; nunca cambia la tarjeta, no se dice y no bloquea (latencia medida 7 s, arranque en frío 29 s). Si Ollama no responde, no pasa nada. | La mejora de redacción es discreta; a cambio lo que se confirma es siempre lo que describe el código. |
| D5 | La palabra de activación sola ("jarvis") responde "Te escucho." **solo en pantalla**: una falsa activación (p. ej. oír "Charles" en una conversación) no debe hablar ni delatar nada. | Sin eco de voz, quien dice solo "jarvis" no oye respuesta. |
| D6 | Las referencias a incidencias salen de lo **mostrado**: respuestas del asistente que listaron incidencias y la pantalla Incidencias abierta por voz. "Esa incidencia" con una sola candidata atendible la propone; con varias pregunta con lista numerada y acepta "la primera / la 2 / la última / la del patio / la de sabotaje". | Si el usuario mira la pantalla sin pasar por Jarvis, "esa" no sabe a cuál se refiere y pregunta. |
| D7 | Si la respuesta a una aclaración no se entiende, se vuelve a preguntar **una vez**; a la segunda se cancela. | Una pregunta extra. |
| D8 | El **conjunto ciego** solo puede aportarlo el usuario (si lo redacto yo deja de ser ciego): el plan entrega el instrumento para recolectarlo, etiquetarlo y medirlo, y la cifra solo se declara "citable" con **≥ 30 frases etiquetadas**. Hasta entonces el reporte dice "pendiente". | La única cifra externa depende de que el usuario escriba sus frases. |
| D9 | La prueba con audio usa **voz sintética** de Windows (como la medición previa): no es la voz ni el micrófono del usuario y se declara así. | Optimista frente a una voz real. |

## Review Focus

1. **El contexto nunca eleva el riesgo:** "acércalo más", "otra vez", "regrésalo", "¿y en el ingreso?" y "atiende esa" resueltos con contexto jamás ejecutan directo una acción `ESCRIBIR_*` (la captura con zona inferida pide confirmación) ni actúan sobre una zona/incidencia que el usuario no nombró cuando hay más de una candidata; el contexto caduca a los 5 min y no se alimenta con lo que Jarvis no ejecutó (prohibidas, errores).
2. **Aclaraciones sin atajos:** la respuesta sin "jarvis" solo completa LEER/MOSTRAR/CÁMARA; para `ESCRIBIR_*` exige la palabra en la hipótesis principal; vence a los 10 s sin ejecutar; una frase nueva la cancela; "sí/no" no se confunde con una respuesta de aclaración ni al revés.
3. **Sugerencias seguras:** la regla 1 es muda en voz y no nombra Pánico/Amenaza fuera de la pantalla; la sugerencia no aparece sin petición; la confirmación ejecuta las dos acciones en orden y un fallo parcial se informa; ninguna sugerencia contiene acciones prohibidas.
4. **Atender "esa":** el pánico/amenaza no se puede atender aunque sea la última incidencia nombrada (mensaje idéntico exista o no); con varias candidatas pregunta y no adivina; un id del contexto que ya no está sin atender se descarta.
5. **Voz y silencio:** "silencio" por voz exige la palabra; el estado silenciado deja la pantalla intacta y la casilla de la vista sincronizada; "Te escucho." y los saludos no revelan nada en voz.

---

### Task 1: Contexto de diálogo (módulo puro) e integración mínima

**Files:**
- Create: `app/jarvis/contexto.py`, `tests/jarvis/test_contexto.py`
- Modify: `app/jarvis/nucleo.py`, `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Produces: `Contexto(ahora=datetime.now, vigencia_seg=300)` con `recordar_zona(zona)`, `recordar_accion(intencion)`, `recordar_incidencias(filas)`, `recordar_consulta(texto, zona)`, `limpiar()` y propiedades de solo lectura `zona`, `accion` (la `Intencion` repetible), `incidencias` (tupla de dicts con `IdIncidencia`, `Zona`, `Tipo`, `FechaHora`), `consulta` (texto) y `consulta_zona`; todas devuelven `None`/vacío pasados los 300 s desde el último `recordar_*` (el reloj es inyectable). `Jarvis.contexto` (propiedad) y `Jarvis.recordar_incidencias(filas)`. `Jarvis` recuerda **solo lo que ejecutó**: tras una acción directa repetible (`zoom_in|out|reset`, `mover`, `ampliar`, `capturar`, `reconectar`, `abrir_pantalla`) guarda zona y la `Intencion`; tras una consulta `datos` guarda su texto y la zona que mencione; no guarda prohibidas, faltantes ni errores.
- [ ] **Step 1: tests (rojo).** Con un `Reloj` falso: nada recordado → todo `None`/vacío; `recordar_zona("Patio")` → `zona == "Patio"`; avanzar 299 s sigue; 301 s → `None` (y `incidencias == ()`); cada `recordar_*` renueva la vigencia de **todo**; `recordar_incidencias` copia las filas (mutar el original no cambia lo guardado) y las deja inmutables; `limpiar()`; en `test_nucleo`: tras `texto(j, "acerca el patio")` el contexto tiene `zona == "Patio"` y `accion.accion == "zoom_in"`; tras una consulta de datos guarda `consulta`; tras "elimina las evidencias" (prohibida) y tras una zona sin cámara (faltante) **no** guarda nada; con el reloj avanzado 6 min todo olvidado.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_contexto.py tests/jarvis/test_nucleo.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** `Jarvis` crea el `Contexto` con su mismo reloj.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/contexto.py app/jarvis/nucleo.py tests/jarvis/test_contexto.py tests/jarvis/test_nucleo.py` — `feat: contexto de dialogo de Jarvis (zona, ultima accion, incidencias, ultima consulta; caduca a los 5 min)`.

---

### Task 2: Pronombres, repeticiones y elipsis (resolución con contexto)

**Files:**
- Create: `app/jarvis/dialogo.py`, `tests/jarvis/test_dialogo.py`
- Modify: `app/jarvis/interprete.py` (`Intencion.inferida`), `app/jarvis/nucleo.py`, `app/services/asistente_reglas.py` (envoltorio público `sustituir_zona`), `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Consumes: `Contexto` (Tarea 1), `Intencion`, `zonas_mencionadas`, `quitar_zonas`.
- Produces: `Intencion.inferida: bool = False` (la zona vino del contexto); `dialogo.resolver(norma, tokens, zonas, contexto) -> Optional[Intencion]` para frases que el intérprete deja en `datos`; `dialogo.completar_zona(intencion, contexto) -> Intencion` (rellena `zona` con la del contexto y marca `inferida=True` **solo** si la `Intencion` pide `zona` y la acción no es `ESCRIBIR_ALTO/EXTERNO`); `asistente_reglas.sustituir_zona(plano, zona_vieja, zona_nueva, zonas) -> str`. Frases (cada una con su `Intencion` exacta): "acércalo más", "acércala", "aléjalo un poco", "más", "un poco más" (tras un zoom → el mismo zoom, misma zona); "un poco más a la derecha", "más a la izquierda" (tras `mover` → `mover` en esa dirección y la zona del contexto; si no hubo `mover`, `datos`); "regrésalo", "devuélvelo", "déjalo como estaba" (D2); "otra vez", "de nuevo", "repite", "repítelo", "otra" (la `Intencion` guardada, tal cual); "¿y en el ingreso?", "y el ingreso", "y en el patio" (la **misma** acción de cámara con la zona nueva; si la última fue una consulta de datos, `datos` con la consulta reescrita con la zona nueva, `sustituir_zona`; sin contexto → `datos`). En `_comando`, `inferida=True` y `Riesgo.ESCRIBIR_BAJO` fuerza `proponer` (origen `ambigua`) aunque `orden_explicita`, y la descripción nombra la zona.
- [ ] **Step 1: tests (rojo).** `test_dialogo` con un contexto armado a mano: cada frase de la tabla con su `Intencion`; sin contexto o con contexto caducado, todas dan `None`/`datos` (nunca una acción); "acércalo más" con zona en el contexto → `zoom_in` de esa zona con `inferida=True`; "tómale una foto" con la zona del contexto → **no ejecuta**: `pendiente` con la zona en la descripción (Review Focus 1); "otra vez" tras una acción `capturar` con zona **dicha** (orden explícita) la repite directa, y tras una `ESCRIBIR_ALTO` (apagar amenazas confirmado) **vuelve a pedir confirmación**; "regrésalo" tras `abrir_pantalla` → pregunta qué deshacer (`faltante`), nunca acciona; "¿y en el ingreso?" tras "acerca el patio" → `zoom_in` en Ingreso; tras la consulta "¿qué pasó en el patio en la última hora?" → consulta de datos "…en el ingreso…" (misma ventana); "y el patio y el ingreso" (dos zonas) → `datos`. `sustituir_zona("que paso en el patio en la ultima hora", "Patio", "Ingreso", ZONAS)` y el caso sin zona previa (agrega "en el ingreso"). Regresión: la suite conversacional sin contexto no cambia.
- [ ] **Step 2: correr** esos archivos → Expected: FAIL.
- [ ] **Step 3: implementar.** `Jarvis._procesar` llama a `dialogo.resolver` cuando el intérprete devuelve `datos`, y a `dialogo.completar_zona` cuando devuelve un comando con `faltantes == ("zona",)`; el contexto se consulta **después** de la puerta (la voz sigue exigiendo "jarvis").
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS (con **cero ejecuciones erróneas** en `test_regresion_conversacional.py`).
- [ ] **Step 5: commit** `git add app/jarvis app/services/asistente_reglas.py tests/jarvis tests/services` (rutas realmente tocadas, una a una) — `feat: pronombres, repeticiones y elipsis con el contexto (zona inferida pide confirmacion al escribir)`.

---

### Task 3: Aclaraciones (preguntar lo que falta)

**Files:**
- Create: `app/jarvis/aclaracion.py`, `tests/jarvis/test_aclaracion.py`
- Modify: `app/jarvis/nucleo.py`, `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Consumes: `Intencion` con `faltantes`, `REGISTRO[...].riesgo`, `zonas_mencionadas`.
- Produces: `Aclaracion(intencion, faltante, opciones, creada, vence)` (frozen); `GestorDeAclaracion(ahora)` con `SEGUNDOS = 10`, `abrir(intencion, faltante, opciones=())`, `vigente() -> Optional[Aclaracion]`, `reintento()` (cuenta el segundo intento, D7), `cerrar()`; `completar(aclaracion, norma, zonas) -> Optional[Intencion]` que llena la ranura que falta: `zona` ("patio", "el patio", "en el patio"), `direccion` ("derecha", "a la izquierda"), `numero` ("5", "la 5", "número cinco" solo dígitos, como en la Fase 2), `eleccion` con `opciones` ("la primera", "la 2", "la segunda", "la última", "la del patio", "la de sabotaje" según los campos de cada opción). `Jarvis` abre una aclaración cuando `_comando` devuelve `faltante` por `zona`, `direccion`, `numero` o `referencia`; el mensaje de `faltante` sigue siendo el de hoy (más la lista numerada si hay opciones). Puerta de la voz: sin "jarvis" **solo** se evalúa la respuesta si hay una aclaración vigente **y** su acción es `LEER/MOSTRAR/CAMARA`; en otro caso sigue valiendo la regla de siempre.
- [ ] **Step 1: tests (rojo).** `test_aclaracion`: vence a los 10 s (reloj falso) y `vigente()` pasa a `None`; `completar` con cada tipo de respuesta; una respuesta ambigua ("el patio y el ingreso") → `None`. `test_nucleo` (guiones de dos turnos): "acerca" → `faltante` "Indica en qué zona." y luego **voz sin "jarvis"** "patio" → `ejecutado` zoom_in Patio (LEER/MOSTRAR/CÁMARA); "toma una foto" → faltante, y luego voz **sin** "jarvis" "patio" → `ignorado` y **nada** se ejecuta; con "jarvis patio" → `pendiente`/captura directa según la regla de 5.2 (orden explícita sin zona dicha: se propone con confirmación); por texto escrito "patio" completa sin palabra; "mueve la cámara" → pregunta dirección → "a la derecha" completa; "verifica la evidencia" → pide el número → "5"; vence a los 10 s: la respuesta tardía "patio" **no** ejecuta; una frase nueva y completa ("vista general") cancela la aclaración; "sí" y "no" no cuentan como respuesta de aclaración y siguen resolviendo una confirmación pendiente si la hay; respuesta no entendida → repite la pregunta **una** vez y a la segunda cancela (D7).
- [ ] **Step 2: correr** → Expected: FAIL.
- [ ] **Step 3: implementar.**
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/aclaracion.py app/jarvis/nucleo.py tests/jarvis/test_aclaracion.py tests/jarvis/test_nucleo.py` — `feat: aclaraciones de Jarvis (pregunta lo que falta, 10 s, sin palabra de activacion solo si no escribe)`.

---

### Task 4: "Atiende esa incidencia" (referencias con candidatos)

**Files:**
- Modify: `app/jarvis/acciones.py` (`_preparar_atender` admite `filtros["ids"]`), `app/jarvis/interprete.py` (la referencia suelta devuelve `faltante` `referencia` con `ranuras["referencia"]`), `app/jarvis/nucleo.py`, `app/controllers/entorno_monitoreo.py` (`incidencias_atendibles` filtra por `ids`), `tests/jarvis/entorno_falso.py`
- Test: `tests/jarvis/test_referencias.py` (nuevo), `tests/controllers/test_entorno_monitoreo.py`

**Interfaces:**
- Consumes: `Contexto.incidencias`, `GestorDeAclaracion` (Tarea 3), `Entorno.incidencias_atendibles(filtros)` (Fase 2).
- Produces: para "atiende esa", "marca esa como atendida", "atiende la incidencia", "atiende esa de sabotaje": `Jarvis` toma `contexto.incidencias`, las pasa por `entorno.incidencias_atendibles({"ids": [...]})` (descarta Pánico/Amenaza y las ya atendidas) y: **0** → el mensaje de «nada atendible» de la Fase 2 (idéntico exista o no un pánico); **1** → `proponer` con la descripción de una sola incidencia (id, tipo, zona, hora); **>1** → aclaración con opciones y mensaje "¿Cuál? 1) Sabotaje en Patio a las 11:20; 2) Fatiga en Ingreso a las 11:05" (solo tipos atendibles); sin contexto → el `faltante` "Indica cuáles…" de hoy. La respuesta ("la primera", "la 2", "la última", "la del patio", "la de sabotaje") la completa la `GestorDeAclaracion` y **exige "jarvis" por voz** (es `ESCRIBIR_ALTO`).
- [ ] **Step 1: tests (rojo).** (`EntornoFalso.incidencias_atendibles` ya filtra por `ids` si se le pasa la clave.) Con el contexto armado: una incidencia de Sabotaje → "atiende esa" → `pendiente` "Atender la incidencia 9: Sabotaje en Patio (…)"; dos → `faltante` con la lista numerada y, después, "jarvis, la primera" → `pendiente` solo de la 1.ª; por voz **sin** "jarvis" "la primera" → `ignorado` y nada se propone; "la del patio" elige la única de Patio; "la 7" (no está en la lista) → repite la pregunta; contexto con **solo** un pánico (y con un pánico y un sabotaje: solo el sabotaje) → el texto es el de «nada atendible» o solo ofrece el sabotaje, **sin nombrar el pánico ni contarlo**; una incidencia del contexto que ya fue atendida (el entorno no la devuelve) se descarta; contexto caducado → "Indica cuáles…"; "atiende todas" y "atiende la última del patio" siguen igual. Adaptador: `incidencias_atendibles({"ids": [3, 9]})` pide al modelo lo sin atender y devuelve solo esos ids, sin Pánico/Amenaza.
- [ ] **Step 2: correr** → Expected: FAIL.
- [ ] **Step 3: implementar.**
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis app/controllers/entorno_monitoreo.py tests/jarvis tests/controllers/test_entorno_monitoreo.py` (rutas tocadas) — `feat: "atiende esa" resuelve la incidencia del contexto (pregunta si hay varias, nunca pánico/amenaza)`.

---

### Task 5: Ayuda, saludos, "silencio" y "habla otra vez"

**Files:**
- Modify: `app/jarvis/acciones.py` (campo `Accion.auditable=True`, `Entorno.silenciar`, acciones nuevas), `app/jarvis/interprete.py`, `app/jarvis/nucleo.py`, `tests/jarvis/entorno_falso.py`, `scripts/evaluar_asistente.py` (su entorno falso)
- Test: `tests/jarvis/test_acciones.py`, `tests/jarvis/test_interprete.py`, `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Produces: `Accion.auditable: bool = True` (si es `False` el resultado directo es `sin_efecto`, no `ejecutado`, y no se audita); `Entorno.silenciar(silenciado: bool) -> str`; acciones `ayuda` (LEER, no auditable; texto `MENSAJE_AYUDA` con los grupos de capacidades: cámaras, pantallas, incidencias y turnos, evidencia, estado, sugerencias, silencio, y lo que se hace a mano), `saludo` (no auditable; responde "Hola. ¿En qué te ayudo?" a hola/buenos días/buenas tardes/buenas noches y "De nada." a gracias, "Hasta luego." a adiós/chao), `silencio_on` y `silencio_off` (CÁMARA, auditables). Frases: "silencio", "cállate", "silénciate", "no hables", "solo en pantalla" → `silencio_on`; "habla otra vez", "puedes hablar", "activa la voz", "ya puedes hablar" → `silencio_off`; "ayuda", "¿qué puedes hacer?", "¿qué sabes hacer?", "¿cómo te uso?" → `ayuda`. La palabra de activación **sola** ("jarvis") → `sin_efecto` con texto `"Te escucho."` y **`texto_hablado == ""`** (D5). Un saludo con la palabra ("hola jarvis") → `saludo`; un saludo **sin** la palabra por voz sigue `ignorado`.
- [ ] **Step 1: tests (rojo).** Cada frase con su acción; "silencio" por voz **sin** "jarvis" → `ignorado` y el entorno intacto (Review Focus 5), por texto escrito funciona; `silencio_on` llama a `entorno.silenciar(True)` y `silencio_off` a `silenciar(False)`; "ayuda" → `sin_efecto` con el texto de ayuda (que **no** contiene "pánico" ni "amenaza" en la parte hablada); "jarvis" solo → `sin_efecto` "Te escucho." sin voz (actualizar el test existente `test_solo_la_palabra_de_activacion_no_hace_nada`); "hola jarvis" → saludo; "gracias" → "De nada."; "¿hola?" no confirma nada con una pendiente; "silencio" con una pendiente viva no la resuelve; `Accion.auditable=False` no genera `ejecutado`.
- [ ] **Step 2: correr** → Expected: FAIL.
- [ ] **Step 3: implementar.** Completar `EntornoFalso` y el entorno del evaluador con `silenciar`.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS (regresión conversacional: **cero ejecuciones erróneas**).
- [ ] **Step 5: commit** `git add app/jarvis tests/jarvis scripts/evaluar_asistente.py` (rutas tocadas) — `feat: Jarvis responde a saludos y ayuda y se puede silenciar por voz`.

---

### Task 6: Sugerencias (reglas puras + intención "sugerir")

**Files:**
- Create: `app/jarvis/sugerencias.py`, `tests/jarvis/test_sugerencias.py`
- Modify: `app/jarvis/acciones.py` (`Entorno.incidencias_pendientes`, `Entorno.estado_de_camaras`), `app/jarvis/interprete.py`, `app/jarvis/nucleo.py` (`proponer(..., sensible=False)`), `tests/jarvis/entorno_falso.py`, `scripts/evaluar_asistente.py`
- Test: `tests/jarvis/test_nucleo.py`, `tests/jarvis/test_interprete.py`

**Interfaces:**
- Produces: `Sugerencia(acciones: tuple, descripcion: str, sensible: bool, regla: int, hechos: dict)` y `sugerir(pendientes, camaras, zonas_con_camara) -> Sugerencia`, donde `pendientes` son filas **sin atender** (todas las tipos, lo más reciente primero) y `camaras` es `{zona: "conectada"|"sin_senal"|"sabotaje"}`; reglas en este orden (5.6): **1** Pánico/Amenaza sin atender → `(("ampliar", {"zona": Z}), ("capturar", {"zona": Z}))` con `sensible=True` (si la zona no tiene cámara, solo `abrir_pantalla` de Incidencias de esa zona); **2** Sabotaje sin atender → `(("abrir_pantalla", {"pantalla": "incidencias", "filtros": {"zona": Z, "solo_sin_atender": True}}), ("ampliar", {"zona": Z}))`; **3** cámara `sin_senal` → `(("reconectar", {"zona": Z}),)`; **4** nada → `(("vista_general", {}),)` con descripción "No hay pendientes. ¿Muestro la vista general?". Descripciones deterministas (p. ej. "Ampliar Patio y capturar evidencia", "Mostrar las incidencias sin atender de Patio y ampliar Patio", "Reconectar la cámara de Pasillo"). `Entorno.incidencias_pendientes() -> list` (lectura: sin atender del turno abierto, o de las últimas 8 h sin turno) y `Entorno.estado_de_camaras() -> dict`. `Jarvis.proponer(acciones, origen, descripcion, sensible=False)`: con `sensible=True` el texto hablado es `"La información está en pantalla. ¿Lo hago?"` y `Resultado.sensible=True`. Frases que activan "sugerir" (acción `sugerir`, LEER, solo con petición abierta): "¿qué me recomiendas?", "¿qué me recomiendas revisar ahora?", "¿hay algo pendiente?", "¿hay algo raro que deba atender?", "¿qué reviso?", "¿qué hago?", "¿qué debería mirar primero?", "muéstrame lo más importante", "sugiere qué hacer". "toma nota de las evidencias del patio" y "ayúdame a vigilar el patio" **no** son sugerencias.
- [ ] **Step 1: tests (rojo).** `test_sugerencias` (sin Jarvis): cada regla con su tupla de acciones exacta y descripción; prioridad (un pánico + un sabotaje + una cámara caída → regla 1; sin pánico → regla 2; sin ambas → 3; nada → 4); la zona es la de la incidencia **más reciente** de ese tipo; pánico en una zona sin cámara → solo la pantalla; `sensible` solo en la regla 1; ninguna acción de ninguna sugerencia es una de las prohibidas ni `ESCRIBIR_ALTO/EXTERNO` (se recorre contra `REGISTRO`: `capturar` es `ESCRIBIR_BAJO`, el resto MOSTRAR/CÁMARA). `test_nucleo` con el entorno falso: "¿qué me recomiendas?" → `pendiente` de origen `sugerencia` con la descripción; `texto(j, "sí")` → `confirmada` y el entorno recibe **las dos acciones en orden**; con una regla 1: `texto_hablado` es exactamente "La información está en pantalla. ¿Lo hago?", `sensible=True` y **ni el texto hablado ni el de la tarjeta de una regla 2/3/4 nombran** Pánico/Amenaza; la voz no nombra la zona de un pánico; si la 2.ª acción falla se informa lo hecho y lo que no (fallo parcial de 1A); **sin petición no hay sugerencia** (cualquier otra frase no llama a `incidencias_pendientes`); si el entorno lanza al leer → `error`, nada pendiente; la sugerencia sigue las reglas de la puerta (por voz exige "jarvis").
- [ ] **Step 2: correr** → Expected: FAIL.
- [ ] **Step 3: implementar.** `sugerir` es pura; `Jarvis._sugerir()` lee, llama a `sugerir`, y propone. `EntornoFalso` y el entorno del evaluador reciben `incidencias_pendientes` y `estado_de_camaras`.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis tests/jarvis scripts/evaluar_asistente.py` (rutas tocadas) — `feat: sugerencias de Jarvis por reglas (pánico, sabotaje, camara caida, nada) con confirmacion`.

---

### Task 7: Controlador y vistas (contexto, silencio, sugerencias y su frase del LLM)

**Files:**
- Modify: `app/controllers/entorno_monitoreo.py`, `app/controllers/monitoreo_controller.py`, `app/controllers/incidencia_controller.py`, `app/controllers/app_controller.py`, `app/services/asistente_service.py`, `app/views/dashboard_view.py`, `conftest.py`
- Test: `tests/controllers/test_entorno_monitoreo.py`, `tests/controllers/test_monitoreo_controller_dialogo.py` (nuevo), `tests/services/test_asistente_service.py`, `tests/views/test_dashboard_view_construye.py`

**Interfaces:**
- Consumes: todo lo anterior; `AsistenteThread`.
- Produces: `RespuestaAsistente(texto, sensible, herramienta=None, argumentos=None, filas=())` (la construcción de 2 argumentos sigue valiendo; `responder_detallado` llena los campos nuevos); `AsistenteThread.resultado` (la última `RespuestaAsistente`, asignada **antes** de emitir `respuesta_lista`, sin cambiar la aridad de la señal); `EntornoMonitoreo.silenciar(silenciado) -> str` ("Voz silenciada; sigo respondiendo en pantalla." / "Voz activada."), `incidencias_pendientes()`, `estado_de_camaras()` (copia de `estado_por_zona` solo de las zonas con hilo); `MonitoreoController.establecer_silencio(silenciado)` (llama a `voz.silenciar` y a `view.set_silencio`); `DashboardView.set_silencio(silenciado)` (marca la casilla **sin** emitir `voz_silenciada`); `IncidenciaController.filas` (las filas cargadas en la tabla); el controlador alimenta el contexto con `jarvis.recordar_incidencias(...)`: al terminar una respuesta del asistente cuya `herramienta == "listar_incidencias"` (usa `hilo.resultado.filas`) y al abrir por voz la pantalla Incidencias (`NavegadorDeApp.abrir` deja `filas_incidencias()` y el adaptador las pasa). Frase del LLM para sugerencias (D4): `asistente_service.redactar_sugerencia(sugerencia, cliente=None) -> Optional[str]` (usa el guardarraíl existente sobre `hechos`; devuelve `None` si cae a la plantilla); el controlador la pide en un `AsistenteThread` **solo** si la sugerencia no es sensible, el hilo está libre y la pendiente sigue viva al llegar, y la escribe como `[SUGERENCIA] …` en la bitácora; nunca toca la tarjeta ni la voz.
- [ ] **Step 1: tests (rojo).** Servicio: `responder_detallado` devuelve `herramienta`, `argumentos` y las `filas` reales; `AsistenteThread` deja `resultado` antes de emitir y con una tarea que devuelve `str` el `resultado` es `None`. Adaptador: `silenciar(True)` → texto exacto y `voz.silenciar(True)` + `view.set_silencio(True)` (VistaFalsa guarda la llamada); `incidencias_pendientes()` pide al modelo `atendida=False` con `desde` = inicio del turno o ahora−8 h y **no** excluye tipos (es lectura); `estado_de_camaras()`. Controlador (con `AsistenteFalso` y su `.resultado` fijado a mano): tras una respuesta con filas de incidencias, "atiende esa" del texto propone la incidencia (contexto alimentado); tras abrir por voz Incidencias con 2 filas, "atiende esa" pregunta con lista; la respuesta de un `AsistenteFalso` **sin** `.resultado` no rompe nada; "silencio" por voz (con "jarvis") deja `voz.silenciado` y la casilla marcada, y "habla otra vez" lo revierte; la sugerencia sensible **no** lanza el hilo del LLM; la no sensible lanza `redactar_sugerencia`, y si la pendiente venció o se resolvió al llegar la frase, no se escribe; la frase nunca altera `tarjeta.descripcion` ni `voz.dichas`. Vista real: `set_silencio` no emite la señal. `test_app_cableado_fase2.py` sigue verde.
- [ ] **Step 2: correr** → Expected: FAIL.
- [ ] **Step 3: implementar.**
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers app/services/asistente_service.py app/views/dashboard_view.py conftest.py tests/controllers tests/services tests/views` (rutas tocadas) — `feat: el controlador alimenta el contexto de Jarvis, sincroniza el silencio y pide la frase de la sugerencia`.

---

### Task 8: Guiones de diálogo, propiedades de seguridad y regresión

**Files:**
- Create: `tests/jarvis/guion.py` (ayudante: `Guion(jarvis, reloj)` con `.dice(frase, origen="texto"|"voz", *alternativas)` y `.espera(segundos)` que devuelven el `Resultado`), `tests/jarvis/test_guiones_dialogo.py`
- Modify: `tests/jarvis/test_propiedades_seguridad.py`, `scripts/data/preguntas_conversacional.json`, `tests/jarvis/test_regresion_conversacional.py`, `scripts/evaluar_asistente.py` (el evaluador mide sugerencias y diálogo)

**Interfaces:**
- Consumes: todo lo de las Tareas 1–7 (el núcleo; sin Qt).
- Produces: la batería de guiones multi-turno de la spec 9: (1) "¿qué me recomiendas?" → "jarvis, sí" ejecuta las dos acciones; (2) "sí" sin pendiente → `ignorado`; (3) vencimiento de la sugerencia (15 s) sin ejecutar; (4) reemplazo (dos sugerencias seguidas: la segunda reemplaza y lo dice); (5) aclaración de zona; (6) "¿y en el ingreso?"; (7) referencia ambigua con "la primera"; (8) respuesta sensible muda (regla 1); (9) "acerca el patio" + "acércalo más" + "regrésalo"; (10) caducidad del contexto a los 5 min; (11) "silencio" / "habla otra vez"; (12) saludo y ayuda sin efectos.
- [ ] **Step 1: tests (rojo).** Los 12 guiones con aserciones exactas sobre `tipo`, textos y llamadas del entorno. **Propiedades de seguridad** (se agregan a `test_propiedades_seguridad.py`): (a) para **cada** frase de contexto/elipsis/pronombre de una lista explícita, el resultado nunca es `ejecutado` con una acción `ESCRIBIR_*` y nunca actúa sobre una zona que no esté en el contexto o en la frase; (b) toda respuesta de aclaración a una acción `ESCRIBIR_*` por voz sin "jarvis" es `ignorado`; (c) ninguna sugerencia (las 4 reglas × todas las combinaciones de entrada posibles generadas con un producto cartesiano pequeño) contiene una acción fuera de {ampliar, capturar, abrir_pantalla, reconectar, vista_general} ni nombra Pánico/Amenaza en `texto_hablado`; (d) el contexto caducado o limpiado nunca resuelve nada; (e) "silencio"/"habla otra vez" por voz sin la palabra no llaman al entorno; (f) una pendiente viva solo la resuelven sí/no/botón (ni "silencio", ni una aclaración, ni "repite"). **Regresión conversacional:** actualizar las 7 frases de la categoría `sugerencia` del conjunto del implementador (las 5 peticiones abiertas → destino `pendiente`; "jarvis toma nota de las evidencias del patio" y "ayúdame a vigilar el patio que hago" → `no_entiende`) y agregar ≥ 12 frases nuevas (pronombres, elipsis, ayuda, saludo, silencio) etiquetadas; el evaluador usa un entorno que devuelve un sabotaje sin atender para que la sugerencia llegue a la confirmación; criterio: **cero ejecuciones erróneas** y ≥ 90 % de las frases nuevas correctas (anotar el resultado exacto en el ledger).
- [ ] **Step 2: correr** → Expected: FAIL (los guiones que dependen de lo nuevo; los propios del ayudante pasan).
- [ ] **Step 3: implementar** solo lo que los guiones destapen (arreglos de núcleo); el ayudante y los datos son nuevos.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add tests/jarvis scripts/data/preguntas_conversacional.json scripts/evaluar_asistente.py` (más lo que realmente se toque) — `test: guiones de dialogo, propiedades de seguridad de la Fase 3 y regresion con sugerencias`.

---

### Task 9: Evaluación con audio, instrumento del conjunto ciego, manual y listas de prueba

**Files:**
- Create: `scripts/audio_sintetico.py`, `scripts/evaluar_jarvis_audio.py`, `scripts/conjunto_ciego.py`, `tests/scripts/test_audio_sintetico.py`, `tests/scripts/test_evaluar_jarvis_audio.py`, `tests/scripts/test_conjunto_ciego.py`, `docs/resultados/instrucciones_conjunto_ciego.md`, `docs/resultados/prueba_manual_jarvis_fase3.md`
- Modify: `scripts/medir_reconocimiento_jarvis.py` (usa `audio_sintetico`), `app/views/dashboard_view.py` (manual), `README.md` (sección 5c), `tests/views/test_manual_jarvis.py`

**Interfaces:**
- Produces: `audio_sintetico`: `sintetizar(voz, texto, ruta)`, `leer(ruta)`, `escribir(ruta, datos, tasa)`, `remuestrear(x, de, a)`, `mezclar_ruido(senal, snr_db, semilla) -> ndarray` (pura; el SNR resultante coincide con el pedido ±0,5 dB). `evaluar_jarvis_audio`: `correr_guion(guion, *, sintetizar, reconocer, jarvis_factory, voz, condicion) -> ResultadoDeGuion` (**inyectables**: la síntesis y el reconocimiento; por defecto System.Speech y Google) y `main()` que recorre guiones (comandos, confirmaciones, aclaración, sugerencia y su "jarvis, sí") × voz (es/en) × condición (limpio, SNR 10, SNR 5) y escribe `docs/resultados/evaluacion_jarvis_audio.md` con, por condición, **qué se ejecutó de verdad** (correcto / erróneo / no entendido) y los límites (D9). `conjunto_ciego`: subcomandos `recolectar` (muestra 10 **situaciones**, no reglas, y guarda lo que el usuario escribe —o dice, con `--voz`: guarda las hipótesis del reconocedor— en `scripts/data/ciego_sin_etiquetar.json`), `etiquetar` (muestra cada frase y lo que Jarvis hizo, y el usuario marca correcto o lo esperado; escribe `scripts/data/ciego_etiquetado.json`) y `medir` (calcula ejecuciones correctas, erróneas y no entendidas; **se niega a declarar la cifra** con menos de 30 frases etiquetadas y lo escribe en `docs/resultados/evaluacion_ciego.md` como "pendiente"). Ninguno corre dentro de `pytest` contra red ni micrófono.
- [ ] **Step 1: tests (rojo).** `mezclar_ruido` con una señal sinusoidal: SNR medido ≈ pedido (10 y 5 dB) y la misma `semilla` da el mismo ruido; `correr_guion` con síntesis y reconocimiento **falsos** (el reconocedor devuelve hipótesis programadas, incluida una con "Charles" y una sin la palabra): cuenta correcto/erróneo/no entendido, marca una ejecución errónea cuando el entorno falso recibe una acción que el guion no esperaba, y un guion de confirmación ejecuta solo con el "sí" correcto; el reporte contiene la leyenda de límites (D9) y nunca la palabra "ciego"; `conjunto_ciego.medir` con 29 frases → "pendiente" (no cifra) y con 30 → cifras; `recolectar` y `etiquetar` con entrada/salida inyectadas guardan el JSON esperado (el formato incluye `texto`, `origen`, `hipotesis`, `fecha`); el archivo sin etiquetar nunca se mezcla con los conjuntos del implementador (test que compara frases y falla si se repiten, como el test de no-repetición existente).
- [ ] **Step 2: correr** `pytest tests/scripts -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar y redactar.** `medir_reconocimiento_jarvis.py` pasa a importar `audio_sintetico` sin cambiar lo que mide. Manual y README: contexto ("acércalo más", "otra vez", "regrésalo", "¿y en el ingreso?"), aclaraciones (qué pasa si no dices la zona y por qué las escrituras exigen "jarvis"), "atiende esa", sugerencias ("¿qué me recomiendas?", la tarjeta de dos acciones, que lo de pánico solo se ve), "silencio / habla otra vez", ayuda y saludos, y los límites (caduca a los 5 min; "¿y ayer?" no se entiende). `instrucciones_conjunto_ciego.md`: cómo aportar las frases **sin conocer las reglas** (10 situaciones, 3 formas distintas cada una, escribirlas o decirlas con naturalidad, sin mirar el manual) y por qué el resultado solo vale si las redacta él. `prueba_manual_jarvis_fase3.md`: casillas con su equipo (contexto con y sin caducidad de 5 min, aclaración con y sin "jarvis" en una escritura, "atiende esa" con 1 y con 2 candidatas, una sugerencia de cada regla incluida la sensible muda, silencio, ayuda, y la ejecución real de `evaluar_jarvis_audio.py` con su micrófono/altavoz) y qué anotar.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS. Ejecutar **una vez** `python scripts/evaluar_jarvis_audio.py` en esta máquina (necesita internet y las voces de Windows; no hay altavoz ni micrófono, pero la síntesis a archivo y el reconocimiento por archivo funcionan, como en la medición previa) y guardar el reporte; si falla por red, el ledger lo dice y el reporte queda marcado "no medido".
- [ ] **Step 5: commit** `git add scripts/audio_sintetico.py scripts/evaluar_jarvis_audio.py scripts/conjunto_ciego.py scripts/medir_reconocimiento_jarvis.py tests/scripts app/views/dashboard_view.py README.md tests/views/test_manual_jarvis.py docs/resultados` (rutas tocadas) — `feat: evaluacion con audio, instrumento del conjunto ciego y documentacion de la Fase 3`.

---

## Qué queda a cargo del usuario (no automatizable ni inventable)

- Las **frases del conjunto ciego** (D8): solo valen si las escribe o dice él sin conocer las reglas; con `scripts/conjunto_ciego.py` bastan ~15 minutos. Hasta que existan ≥ 30 etiquetadas, el reporte dice "pendiente" y no se cita ninguna cifra externa.
- La **prueba manual** con su micrófono, altavoz, SQL Server y Ollama (`docs/resultados/prueba_manual_jarvis_fase3.md`, y las de 1C y Fase 2 si no las hizo).
