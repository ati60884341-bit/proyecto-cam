# Jarvis — voz, auditoría y componentes de soporte (Fase 1B) Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir y probar, sin tocar todavía el cableado de la ventana ni el despacho del controlador, los componentes de soporte de Jarvis: auditoría en BD, `keep_alive` y calentamiento del LLM, gestor de voz de salida, reconocimiento con hipótesis alternativas, calibración de la palabra de activación y la bandera de sensibilidad a través del hilo del asistente.

**Architecture:** Cada componente es una unidad aislada con inyección de dependencias (motor de voz, reconocedor, reloj, archivo de configuración) para probarse sin hardware ni BD. La app **sigue funcionando** al terminar: lo que cambia de contrato (`AsistenteThread` y su señal) se adapta en el controlador con el cambio mínimo; el enrutamiento nuevo y la tarjeta de confirmación son del plan 1C.

**Tech Stack:** Python 3.12, PyQt6 6.12.1, pytest, pyttsx3, SpeechRecognition, pyodbc.

**Spec:** `docs/specs/2026-11-27-jarvis-habla-natural-design.md` (secciones 5.3, 5.5, 6 y 13). Plan previo: `docs/superpowers/plans/2026-11-27-jarvis-nucleo.md` (ya en `master`). Rama de trabajo: `jarvis-voz`.

**Serie.** 1A núcleo (hecho) → **1B (este)** → **1C cableado**: ventana con tarjeta de confirmación, adaptador `EntornoMonitoreo`, el controlador usando `Jarvis.procesar`, gestor de voz y reconocimiento conectados, botón de calibración, textos del manual y README → Fase 2 → Fase 3 → Tanda 2.

## Global Constraints

- **Gestor de voz** (5.5): una frase a la vez, el micrófono se ignora mientras habla **y 0,7 s después** (`COLA_TRAS_VOZ_SEG = 0.7`); una falla del motor de voz es silenciosa y nunca mata al hilo ni deja `hablando` en True.
- **Auditoría** (6.5): columnas `Origen` ∈ `voz|texto|boton` y `ConfirmadaPor` ∈ `voz|texto|boton|directa`; ambas NULL para lo anterior; `Comando` y `Resultado` son NVARCHAR(200). Un script SQL **incremental e idempotente** (como `05_alter_amenaza.sql`); la app no debe romperse si la BD aún no lo corrió.
- **LLM** (5.5, medido): `keep_alive` = `"30m"` y una llamada de calentamiento al abrir sesión (el arranque en frío medido tarda 28,9 s).
- **Calibración** (5.5): se piden **5** repeticiones; un alias es la transcripción que aparece en **≥ 2** de ellas; nunca se aceptan palabras comunes, verbos de comando ni zonas como alias (la palabra de activación no es un control de acceso, y un alias tipo "toma" abriría la puerta en cualquier frase).
- **Sensible** (6.2): la voz de una respuesta sensible dice solo `MENSAJE_SENSIBLE_VOZ` ("La información está en pantalla."); el texto completo va a pantalla.
- **Qt:** la aridad de una señal debe coincidir con sus conexiones y con los fakes de `conftest.py`; una excepción no atrapada en un slot o hilo aborta el proceso. Los tests no usan micrófono, altavoz, red ni BD.
- Convenciones del repo: identificadores en español sin tildes; tests en `tests/<área>/` sin `__init__.py` y con nombres de archivo únicos; `git add` por ruta explícita (nunca `-A`/`docs`); commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Tests: `venv/Scripts/python.exe -m pytest <ruta> -q`. **Ojo con los heredocs de Bash:** no llevar barras invertidas; para parches usar archivos escritos con la herramienta Write.

## Review Focus

1. El micrófono capta la propia voz de Jarvis: una transcripción que llega **mientras habla o dentro de los 0,7 s posteriores** se descarta (Tarea 3 y 4).
2. El hilo de voz de salida debe sobrevivir a un motor que lanza, a texto vacío o enorme y a `detener()` durante una frase; `hablando` nunca queda pegado (Tarea 3).
3. La auditoría no puede ocultar un error real de BD: solo el error de columna inexistente cae al INSERT anterior, una vez, y se recuerda (Tarea 1).
4. La calibración con ruido: transcripciones vacías, repeticiones sin coincidencias, archivo de configuración corrupto o con alias hostiles (palabras comunes, vacío, muy largo); nunca lanzar (Tarea 5).
5. La bandera de sensibilidad cruza el hilo: ninguna respuesta sensible se habla completa, ni siquiera si el hilo emite la señal vieja de un solo argumento o la tarea devuelve un `str` (Tarea 6).

---

### Task 1: Auditoría en `ComandosVoz`

**Files:**
- Create: `db/06_auditoria_comandos.sql`, `tests/models/test_comando_model.py`
- Modify: `db/01_schema.sql` (tabla `cam.ComandosVoz`), `app/models/comando_model.py`, `README.md` (sección de la base de datos: ejecutar `db/06_...` en una BD ya creada)

**Interfaces:**
- Produces: `registrar(id_usuario, comando, resultado, origen=None, confirmada_por=None) -> None`. Trunca `comando` y `resultado` a 200 caracteres. Valida `origen` ∈ {`voz`,`texto`,`boton`} y `confirmada_por` ∈ {`voz`,`texto`,`boton`,`directa`} (si no, `ValueError`).

- [ ] **Step 1: tests (rojo)** con `execute` monkeypatcheado (registra `(sql, params)`):
  - sin auditoría: `registrar(1, "c", "r")` → un INSERT de 3 columnas con `params == (1, "c", "r")` (igual que hoy).
  - con auditoría: el SQL nombra `Origen` y `ConfirmadaPor` y `params == (1, "c", "r", "voz", "directa")`.
  - trunca: un `comando` de 300 caracteres y un `resultado` de 250 llegan con 200; `resultado=None` se conserva.
  - `ValueError` para `origen="x"` y `confirmada_por="x"`; no se llama a `execute`.
  - **Review Focus 3:** si `execute` lanza `pyodbc.ProgrammingError("42S22", "Invalid column name 'Origen'")`, se cae al INSERT de 3 columnas (una vez) y las llamadas siguientes **ni lo intentan** (cuenta de llamadas); cualquier otro `pyodbc.Error` (p. ej. `"23000"`) se propaga.
- [ ] **Step 2: correr** `pytest tests/models/test_comando_model.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar** `registrar` con la bandera de módulo `_sin_columnas_de_auditoria` (None = aún no se sabe). Reconocer el error de columna por SQLSTATE `42S22` en `exc.args[0]` o el texto "Invalid column". Escribir `db/06_auditoria_comandos.sql` idempotente (`USE bd_cam_seguridad; GO`, `IF COL_LENGTH(N'cam.ComandosVoz', N'Origen') IS NULL ALTER TABLE ... ADD ... CHECK (...)`, ídem `ConfirmadaPor`) y agregar las dos columnas a `01_schema.sql`.
- [ ] **Step 4: correr** el test y la suite → Expected: PASS. Si hay `sqlcmd` y SQL Server locales, aplicar el script dos veces y verificar que no falla; si no, **dejarlo anotado como no verificado**.
- [ ] **Step 5: commit** `git add db/01_schema.sql db/06_auditoria_comandos.sql app/models/comando_model.py tests/models/test_comando_model.py README.md` — `feat: auditoria de comandos (origen y quien confirmo) con script incremental`.

---

### Task 2: `keep_alive` y calentamiento del LLM

**Files:**
- Modify: `app/config.py` (`OLLAMA_KEEP_ALIVE = "30m"`), `app/services/asistente_service.py`
- Test: añadir a `tests/services/test_asistente_service.py`

**Interfaces:**
- Produces: el cuerpo de `OllamaCliente.chat` incluye `"keep_alive": OLLAMA_KEEP_ALIVE`; `calentar(cliente=None) -> bool` (hace una llamada mínima y devuelve True; **nunca lanza**: cualquier excepción da False); `iniciar_calentamiento(cliente=None) -> threading.Thread` (hilo daemon ya iniciado que ejecuta `calentar`).

- [ ] **Step 1: tests (rojo).** El cuerpo enviado por `chat` (con `requests.post` falso) contiene `keep_alive == "30m"` y conserva `stream=False`, `temperature=0` y no manda `tools`; `calentar(ClienteFalso(texto))` devuelve True y hace **una** llamada con un mensaje corto; `calentar` con un cliente que lanza `AsistenteNoDisponible` o `RuntimeError` devuelve False sin propagar; `iniciar_calentamiento` ejecuta `calentar` en **otro hilo** (monkeypatchear `calentar` y comparar `threading.get_ident()`) y devuelve el hilo.
- [ ] **Step 2: correr** `pytest tests/services/test_asistente_service.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar** (`calentar` crea `OllamaCliente()` solo si no se le pasa cliente).
- [ ] **Step 4: correr** el archivo y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/config.py app/services/asistente_service.py tests/services/test_asistente_service.py` — `feat: keep_alive del LLM y calentamiento (arranque en frio medido: 28.9 s)`.

---

### Task 3: Gestor de voz de salida

**Files:**
- Create: `app/services/voz_salida.py`
- Test: `tests/services/test_voz_salida.py`

**Interfaces:**
- Produces `class GestorDeVoz`: `COLA_TRAS_VOZ_SEG = 0.7`, `MAXIMO_EN_COLA = 5`; `__init__(fabrica_motor=None, reloj=time.monotonic, iniciar_hilo=True)` (la fábrica por defecto importa `pyttsx3.init` de forma perezosa; sin `pyttsx3` el gestor calla sin fallar); `decir(texto: str) -> None`; `silenciar(silenciado: bool) -> None`; propiedad `silenciado`; propiedad `hablando -> bool` (True mientras habla y 0,7 s después); `detener() -> None`; `_hablar_siguiente() -> bool` (procesa un elemento de la cola de forma síncrona; la usan el hilo y los tests).
- El motor es cualquier objeto con `setProperty(nombre, valor)`, `say(texto)`, `runAndWait()` y `stop()`.

- [ ] **Step 1: tests (rojo)** con un `MotorFalso` que registra llamadas y un reloj inyectado, usando `iniciar_hilo=False` y `_hablar_siguiente()`:
  - `decir("hola")` + `_hablar_siguiente()` → el motor recibió `say("hola")` y `runAndWait()`, y `stop()`.
  - orden FIFO con tres frases; texto vacío o solo espacios se ignora; `decir` con `silenciado=True` no encola.
  - `silenciar(True)` además **vacía** la cola pendiente.
  - `hablando`: False al inicio; True **dentro** de `say` (el `MotorFalso` consulta `gestor.hablando` al ejecutarse); tras terminar sigue True hasta `reloj` + 0,7 s y luego False (**Review Focus 1**).
  - cola acotada: al llegar a 5 pendientes, la más antigua se descarta.
  - **Review Focus 2:** un motor cuyo `runAndWait` lanza no propaga, `hablando` queda coherente (False tras la cola) y la siguiente frase sí se dice; `fabrica_motor` que lanza → falla silenciosa; un texto de 100 000 caracteres no rompe nada.
  - Un test con hilo real y `MotorFalso` bloqueable: `decir` x2 desde el hilo principal, `detener()` con una frase en curso termina (join ≤ 2 s) y no deja el hilo vivo.
- [ ] **Step 2: correr** `pytest tests/services/test_voz_salida.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar.** Hilo consumidor daemon sobre `queue`/`collections.deque` con `threading.Condition`; `try/finally` alrededor de cada frase para registrar la hora de fin y limpiar la bandera; el motor se crea **por frase dentro del hilo consumidor** (así lo exige SAPI/pyttsx3), no en el hilo de la UI.
- [ ] **Step 4: correr** el test y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/services/voz_salida.py tests/services/test_voz_salida.py` — `feat: gestor de voz de salida con cola, estado hablando y silencio`.

---

### Task 4: Reconocimiento con hipótesis alternativas y descarte mientras Jarvis habla

**Files:**
- Modify: `app/services/voice_service.py`
- Test: `tests/services/test_voice_service.py`

**Interfaces:**
- Consumes: la bandera `hablando` del gestor (Tarea 3), pasada como un callable.
- Produces:
  - `transcribir(reconocedor, audio, idioma) -> list[str]`: llama `reconocedor.recognize_google(audio, language=idioma, show_all=True)` y devuelve las transcripciones **en orden, sin duplicados ni vacías**; `UnknownValueError` → `[]`; otras excepciones se propagan.
  - `AsistenteVozThread.__init__(device_index=None, esta_hablando=None, parent=None)`; señal nueva `hipotesis_reconocidas = pyqtSignal(object)` (lista de str); se **mantiene** `comando_reconocido(accion, zona, texto)` hasta el plan 1C.
  - `AsistenteVozThread._atender(audio, reconocedor) -> None`: transcribe y emite; es lo que prueban los tests sin hardware.

- [ ] **Step 1: tests (rojo)** con un `ReconocedorFalso` (devuelve el dict `{"alternative": [{"transcript": "Hola Charles acerca el patio"}, {"transcript": "hola jarvis acerca el patio"}]}`, o `[]`, o lanza):
  - `transcribir` devuelve las dos en orden; quita duplicados y vacías; `[]` y `{}` → `[]`; `UnknownValueError` → `[]`; `RuntimeError` se propaga.
  - `_atender` emite `hipotesis_reconocidas` con la lista y `comando_reconocido(accion, zona, texto)` con la **primera** hipótesis (compat); sin hipótesis emite `no_entendido`.
  - **Review Focus 1:** con `esta_hablando=lambda: True`, `_atender` **no emite nada** (ni siquiera `no_entendido`); si `esta_hablando` pasa a True **después** de transcribir y antes de emitir, también se descarta.
  - `esta_hablando=None` equivale a "nunca habla".
- [ ] **Step 2: correr** `pytest tests/services/test_voice_service.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar.** Mover la transcripción y la emisión de `run()` a `_atender`; en `run()`, antes de `listen()`, si `esta_hablando()` dormir 200 ms (`msleep`) y continuar. `IDIOMA_RECONOCIMIENTO` no cambia. No se toca `interpretar_comando` (sigue vivo para el camino anterior).
- [ ] **Step 4: correr** el test y la suite (incluye los tests de controlador) → Expected: PASS.
- [ ] **Step 5: commit** `git add app/services/voice_service.py tests/services/test_voice_service.py` — `feat: reconocimiento con hipotesis alternativas y descarte mientras Jarvis habla`.

---

### Task 5: Calibración de la palabra de activación

**Files:**
- Create: `app/jarvis/calibracion.py`
- Modify: `app/jarvis/nucleo.py` (`actualizar_alias`), `app/jarvis/normalizador.py` (exponer `VERBOS_CONOCIDOS`), `app/config.py` (`RUTA_CONFIG_JARVIS`), `.gitignore` (`jarvis_config.json`)
- Test: `tests/jarvis/test_calibracion.py`; añadir un caso a `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Produces: `REPETICIONES = 5`, `MINIMO_COINCIDENCIAS = 2`; `calcular_alias(repeticiones: Sequence[Sequence[str]], base=VARIANTES_BASE) -> list[str]` (cada repetición es la lista de hipótesis de **una** vez que se dijo "jarvis"; una transcripción cuenta una vez por repetición; devuelve las normalizadas —sin tildes, minúsculas, sin puntuación— con ≥ `MINIMO_COINCIDENCIAS`, ordenadas por frecuencia y luego alfabéticamente); `cargar_alias(ruta=RUTA_CONFIG_JARVIS) -> list[str]` (nunca lanza); `guardar_alias(alias, ruta=RUTA_CONFIG_JARVIS) -> None` (escritura atómica: archivo temporal + reemplazo); `Jarvis.actualizar_alias(alias: Iterable[str]) -> None`; `normalizador.VERBOS_CONOCIDOS: frozenset[str]` (todas las formas e infinitivos de `_A_INFINITIVO`).

- [ ] **Step 1: tests (rojo)**:
  - datos medidos: `[["ya Hardy","jarvis"],["Ya hardy","Harvey"],["jarvis"],["ya  hardy!"],["hola"]]` → `["ya hardy"]` (`jarvis` está en la base; `harvey` y `hola` aparecen una vez).
  - **Review Focus 4:** nunca devuelve palabras comunes ni de comando ni zonas ni confirmaciones aunque aparezcan en todas las repeticiones: `toma`, `acerca`, `patio`, `ingreso`, `si`, `no`, `el`, `de`, `foto`; ni transcripciones de más de 3 palabras, ni de una letra, ni vacías; una frase como `"toma una foto"` tampoco.
  - repeticiones vacías o `[]` → `[]`; un solo elemento repetido dentro de una misma repetición cuenta una vez.
  - `guardar_alias` + `cargar_alias` hacen ida y vuelta con un `tmp_path`; archivo inexistente, JSON corrupto, JSON con otra forma (`{"alias": "x"}`, `[1,2]`, `null`) → `[]`; `cargar_alias` **descarta** alias hostiles guardados a mano (vacíos, de palabras comunes, > 3 palabras, no-texto).
  - `guardar_alias` no deja un archivo a medias si falla la escritura (simular con una ruta inválida: lanza `OSError` y el archivo anterior intacto).
  - `Jarvis.actualizar_alias(["ya hardy"])`: antes "Oye ya Hardy acerca el patio" por voz → `ignorado`; después → `ejecutado`.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_calibracion.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar.** Reservadas = `VERBOS_CONOCIDOS` ∪ nombres de zona (`ingreso patio estacionamiento pasillo` y sus plurales) ∪ palabras de confirmación de `confirmacion` ∪ una lista corta de artículos, preposiciones y cortesías; un alias se rechaza si **cualquiera** de sus palabras es reservada. `RUTA_CONFIG_JARVIS = os.path.join(BASE_DIR, "jarvis_config.json")`.
- [ ] **Step 4: correr** el test y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/calibracion.py app/jarvis/nucleo.py app/jarvis/normalizador.py app/config.py .gitignore tests/jarvis/test_calibracion.py tests/jarvis/test_nucleo.py` — `feat: calibracion de la palabra de activacion (alias persistentes, sin palabras comunes)`.

---

### Task 6: La bandera de sensibilidad cruza el hilo del asistente

**Files:**
- Modify: `app/services/asistente_service.py` (`AsistenteThread`), `app/controllers/monitoreo_controller.py` (cambio mínimo), `conftest.py` (`AsistenteFalso`)
- Test: `tests/services/test_asistente_service.py`, `tests/controllers/test_monitoreo_controller_asistente.py`

**Interfaces:**
- Consumes: `RespuestaAsistente`, `responder_detallado`, `generar_resumen_turno_detallado` (plan 1A); `MENSAJE_SENSIBLE_VOZ`.
- Produces: `AsistenteThread.respuesta_lista = pyqtSignal(str, bool)` (texto, sensible); `run()` emite `(r.texto, r.sensible)` si la tarea devuelve `RespuestaAsistente`, y `(str(r), False)` si devuelve cualquier otra cosa. En el controlador, `_on_respuesta_asistente(comando, etiqueta, respuesta, sensible=False)` muestra y registra el texto completo pero **dice** `MENSAJE_SENSIBLE_VOZ` cuando `sensible`.

- [ ] **Step 1: tests (rojo).**
  - servicio: `_correr(lambda: "listo")` emite `("listo", False)`; una tarea que devuelve `RespuestaAsistente("x", True)` emite `("x", True)`; `AsistenteNoDisponible` y cualquier excepción siguen yendo a `no_disponible` (str).
  - controlador (con `AsistenteFalso` ya de dos argumentos): una respuesta sensible → `ctx.hablado == ["La información está en pantalla."]`, el log `[ASISTENTE]` y `ctx.registros` llevan el **texto completo**; una no sensible → se habla el texto. **Review Focus 5:** `controlador.generar_resumen(...)` y una pregunta usan las versiones `_detallado` (monkeypatchear y comprobar), de modo que el resumen automático de cierre también puede salir sensible.
  - actualizar los tests existentes del archivo de controlador que hacen `respuesta_lista.emit("texto")` para emitir `("texto", False)`.
- [ ] **Step 2: correr** `pytest tests/services/test_asistente_service.py tests/controllers -q` → Expected: FAIL.
- [ ] **Step 3: implementar.** `conftest.AsistenteFalso.respuesta_lista = pyqtSignal(str, bool)`. En el controlador: la tarea de una pregunta pasa a `lambda: responder_detallado(texto)`, la del resumen a `lambda: generar_resumen_turno_detallado(desde, hasta)`, y la conexión pasa a `lambda respuesta, sensible: self._on_respuesta_asistente(comando, etiqueta, respuesta, sensible)`; `_decir(MENSAJE_SENSIBLE_VOZ if sensible else respuesta)`. No se cambia nada más del controlador (el enrutamiento es del plan 1C).
- [ ] **Step 4: correr** los dos archivos y la suite completa → Expected: PASS.
- [ ] **Step 5: commit** `git add app/services/asistente_service.py app/controllers/monitoreo_controller.py conftest.py tests/services/test_asistente_service.py tests/controllers/test_monitoreo_controller_asistente.py` — `feat: la bandera de sensibilidad cruza el hilo del asistente y la voz la respeta`.
