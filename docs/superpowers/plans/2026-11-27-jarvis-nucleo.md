# Jarvis — núcleo puro (Fase 1A) Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir y probar el núcleo de Jarvis sin Qt ni voz (normalizador, palabra de activación, registro de acciones con riesgo, intérprete, confirmación pendiente, sensibilidad, despachador) y demostrar con el conjunto conversacional que desaparecen las ejecuciones erróneas.

**Architecture:** Paquete nuevo `app/jarvis/` sin dependencias de Qt ni de la BD. El mundo exterior entra por un `Entorno` inyectado (cámaras, zonas); los datos siguen resolviéndose en el asistente existente (`asistente_reglas` + `asistente_service`). Toda acción pasa por un registro con nivel de riesgo y un único despachador.

**Tech Stack:** Python 3.12, pytest, módulos existentes `app/services/asistente_*`. PyQt6 solo en la Tarea 1.

**Spec:** `docs/specs/2026-11-27-jarvis-habla-natural-design.md` (secciones 5, 6, 7 y 13). Rama de trabajo: `jarvis-habla-natural` (ya existe, con el spec).

**Serie de planes.** 1A (este) → **1B** integración (controlador, STT con hipótesis y palabra de activación, gestor de voz, tarjeta de confirmación, calibración, auditoría SQL, `keep_alive`) → Fase 2 → Fase 3 → Tanda 2. Cada plan se escribe cuando el anterior ya fijó las interfaces que consume. **Fuera de 1A:** voz, UI, base de datos, tiempos vagos del asistente de datos, aclaraciones y contexto (Fase 3).

## Global Constraints

- **Riesgo** (spec 5.2): `LEER`, `MOSTRAR`, `CAMARA` → directo. `ESCRIBIR_BAJO` (capturar) → directo **solo** con orden explícita (verbo con su objeto pegado) **y** zona dicha; si no, confirmación. `ESCRIBIR_ALTO` y `EXTERNO` → siempre confirmación (no hay acciones de ese nivel en 1A, pero el despachador las trata así).
- **PROHIBIDAS por voz** (inalcanzables; Jarvis responde "Eso se hace a mano en pantalla." **sin nombrar** lo pedido): pánico, eliminar evidencias, quitar cámaras, configuración de Telegram, activar/apagar la detección de gesto, crear usuarios.
- **Confirmación** (5.3): una sola pendiente; una nueva **reemplaza** a la anterior; vence a los **15 s** y **nunca se ejecuta al vencer**; un "sí/no" sin pendiente **se ignora**; se resuelve por voz (con palabra de activación), por texto escrito (sin ella) o por botón; se registra cómo (`voz`/`texto`/`boton`/`directa`).
- **Palabra de activación:** la voz la exige; el texto escrito no. Variantes base medidas: `jarvis`, `yarvis`, `harvis`, `jarbis`, `yarbis`, **`charles`** (el inglés se transcribe así, 0/8 sin ella), más alias de calibración. Se compara sin tildes ni mayúsculas, por token.
- **Sensible** (6.2): Pánico y Amenaza; la voz nunca los dice.
- El núcleo **no usa LLM**, no accede a la BD ni a Qt, y **`Jarvis.procesar` nunca lanza** una excepción al llamador.
- Convenciones del repo: identificadores en español sin tildes; tests sin BD (`tests/<área>/`, sin `__init__.py`, nombres de archivo únicos); `git add` por ruta explícita (nunca `-A`/`docs`); commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Comando de tests: `venv/Scripts/python.exe -m pytest <ruta> -q`.

## Review Focus

Entradas que el spec implica y los tests de cada tarea ejercitan a propósito:

1. Verbo de comando como cabeza con objeto de **datos**: "muéstrame las fotos del ingreso" y "toma nota de las evidencias del patio" jamás amplían la cámara ni capturan (Tarea 5, 8).
2. "sí/no" sueltos: sin pendiente se ignoran; "sí el patio" no confirma; tras vencer no ejecuta (Tarea 6, 8).
3. Zona ausente, ambigua o dos zonas en un comando que escribe: nunca adivinar (Tarea 5, 8).
4. Un `Entorno` que lanza al ejecutar: no se propaga y no deja una pendiente a medias (Tarea 8).
5. Varias hipótesis del reconocedor: se ejecuta **solo** el texto de la hipótesis elegida, nunca una mezcla ni la que no tiene palabra de activación (Tarea 3, 8).

---

### Task 1: Arreglar `DashboardView` con PyQt6 y fijar la versión

**Files:**
- Modify: `app/views/dashboard_view.py:136`, `requirements.txt`
- Test: `tests/views/test_dashboard_view_construye.py` (directorio nuevo)

**Interfaces:**
- Produces: `DashboardView(camaras)` se construye con el PyQt6 instalado (6.12.1).

- [ ] **Step 1: test (rojo).** `test_dashboard_view_se_construye_sin_camaras`: con `QT_QPA_PLATFORM=offscreen` y `QApplication.instance() or QApplication([])`, `DashboardView([])` no lanza y `vista.combo_microfono.sizeAdjustPolicy() == QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon`. Si el constructor exige claves en cada cámara, usar el diccionario mínimo que lee `_construir_*` (ver `dashboard_view.py`).
- [ ] **Step 2: correr** `pytest tests/views -q` → Expected: FAIL con `AttributeError: ... AdjustToMinimumContentsLength`.
- [ ] **Step 3: implementar** el cambio de nombre en `dashboard_view.py:136` y fijar `PyQt6==6.12.1` en `requirements.txt`.
- [ ] **Step 4: correr** `pytest tests/views -q` y la suite completa → Expected: PASS.
- [ ] **Step 5: commit** `git add app/views/dashboard_view.py requirements.txt tests/views/test_dashboard_view_construye.py` — `fix: DashboardView se construye con PyQt6 (enum inexistente) y se fija la version`.

---

### Task 2: Normalizador

**Files:**
- Create: `app/jarvis/__init__.py` (vacío), `app/jarvis/normalizador.py`
- Test: `tests/jarvis/test_normalizador.py`

**Interfaces:**
- Produces: `normalizar(texto: str) -> str` — minúsculas, sin tildes ni puntuación (`¿?¡!,.;:`), espacios simples; quita cortesías y muletillas; **solo el primer verbo** (la cabeza) pasa a infinitivo y pierde sus clíticos.

- [ ] **Step 1: tests (rojo).** Tabla `entrada → salida` exacta:
  - "Hola, ¿puedes acercar el ingreso?" → `acercar el ingreso`  *(el normalizador no conoce la palabra de activación: el núcleo la quita antes con `quitar_palabra`, Tarea 8)*
  - "puedes alejar un poco el estacionamiento por favor" → `alejar un poco el estacionamiento`
  - "mueve la cámara del pasillo a la derecha" → `mover la camara del pasillo a la derecha`
  - "voltea la cámara del ingreso a la izquierda" → `voltear la camara del ingreso a la izquierda`
  - "regresa el zoom a normal en el patio" → `regresar el zoom a normal en el patio`
  - "puedes mostrarme las fotos que se tomaron en el ingreso" → `mostrar las fotos que se tomaron en el ingreso` *(solo la cabeza se lematiza: "tomaron" queda)*
  - "acércalo más" → `acercar mas`; "regrésalo" → `regresar`
  - "quiero ver todas las cámaras" → `ver todas las camaras`
  - "toma nota de las evidencias del patio" → `tomar nota de las evidencias del patio`
  - "saca una captura del estacionamiento" → `sacar una captura del estacionamiento`
  - "¡Sí!" → `si`; "cancela" → `cancelar`; "¡Dale!" → `dale`; "gracias" → `gracias`
  - Idempotencia: `normalizar(normalizar(x)) == normalizar(x)` para todas las anteriores.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_normalizador.py -q` → Expected: FAIL (módulo no definido).
- [ ] **Step 3: implementar** `normalizar` con: tabla `FORMAS_A_INFINITIVO` (imperativos tú/usted y presente de: acercar, alejar, mover, girar, voltear, rotar, apuntar, ampliar, mostrar, ver, tomar, sacar, capturar, regresar, restablecer, quitar, resetear, hacer, abrir, cerrar, marcar, atender, confirmar, cancelar, repetir, decir, dar); lista de cortesías a quitar en cualquier posición (`hola`, `oye`, `buenas`, `buenos dias/tardes/noches`, `por favor`, `porfa`, `puedes`, `podrias`, `me puedes`, `me podrias`, `quiero`, `necesito`, `quisiera`, `me gustaria`, `si puedes`); quitar clíticos finales (`me te lo la los las se le`) de la cabeza si el resto es una forma conocida. Palabras desconocidas no se tocan.
- [ ] **Step 4: correr** el test y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/__init__.py app/jarvis/normalizador.py tests/jarvis/test_normalizador.py` — `feat: normalizador de frases de Jarvis`.

---

### Task 3: Palabra de activación

**Files:**
- Create: `app/jarvis/activacion.py`
- Test: `tests/jarvis/test_activacion.py`

**Interfaces:**
- Consumes: `normalizar` solo para comparar (Tarea 2).
- Produces:
  - `VARIANTES_BASE: frozenset[str]`
  - `contiene_palabra(texto: str, alias: Iterable[str] = ()) -> bool` — por **token** (alias de varias palabras, como `"ya hardy"`, por secuencia de tokens); sin tildes ni mayúsculas.
  - `elegir_hipotesis(hipotesis: Sequence[str], alias=()) -> str | None` — la **primera** hipótesis (en el orden recibido) que contiene la palabra; si ninguna, `None`.
  - `quitar_palabra(texto: str, alias=()) -> str` — quita la palabra (y una coma pegada) conservando el resto.

- [ ] **Step 1: tests (rojo)** con transcripciones **medidas** (`docs/resultados/medicion_voz_y_latencia.md`):
  - `contiene_palabra("Hola Charles acerca la cámara del patio")` es True; `"Oye ya Hardy marca esa incidencia"` es False sin alias y True con `alias=["ya hardy"]`; `"Jarvis, toma una foto"` True; `"chárles"` True.
  - No hay falsos positivos por subcadena: `"jarvisimo"`, `"marvis"`, `"carlos"` → False.
  - `elegir_hipotesis(["ya Hardy toma una foto del patio", "jarvis toma una foto del patio"])` devuelve la segunda; `elegir_hipotesis(["toma una foto del patio"])` es `None`.
  - **Review Focus 5:** `elegir_hipotesis(["toma una foto del patio", "jarvis hola"])` devuelve `"jarvis hola"` (jamás la primera, que no tiene la palabra).
  - `quitar_palabra("Hola Jarvis, acerca el patio")` → `"Hola acerca el patio"` (sin coma sobrante); `quitar_palabra("acerca el patio")` queda igual.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_activacion.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar** `VARIANTES_BASE = {jarvis, yarvis, harvis, jarbis, yarbis, charles}` y las tres funciones; tokenizar con el mismo criterio que `normalizar` (sin tildes, minúsculas, sin puntuación).
- [ ] **Step 4: correr** el test y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/activacion.py tests/jarvis/test_activacion.py` — `feat: palabra de activacion con variantes medidas (incluye charles) y eleccion de hipotesis`.

---

### Task 4: Registro de acciones y prohibidas

**Files:**
- Create: `app/jarvis/acciones.py`
- Test: `tests/jarvis/test_acciones.py`

**Interfaces:**
- Produces:
  - `class Riesgo(Enum)`: `LEER, MOSTRAR, CAMARA, ESCRIBIR_BAJO, ESCRIBIR_ALTO, EXTERNO`.
  - `class Entorno(Protocol)`: `zoom(zona: str, accion: str) -> str` (`accion` ∈ `zoom_in|zoom_out|zoom_reset`), `mover(zona: str, direccion: str) -> str`, `ampliar(zona: str) -> str`, `vista_general() -> str`, `capturar(zona: str) -> str`, `zonas_con_camara() -> list[str]`. Cada método devuelve el texto de resultado.
  - `@dataclass(frozen=True) class Accion`: `nombre: str`, `riesgo: Riesgo`, `ranuras_obligatorias: tuple[str, ...]`, `ejecutar: Callable[[Entorno, dict], str]`, `describir: Callable[[dict], str]`.
  - `REGISTRO: dict[str, Accion]` con exactamente: `zoom_in`, `zoom_out`, `zoom_reset`, `mover`, `ampliar`, `vista_general`, `capturar`.
  - `es_prohibida(texto_normalizado: str) -> bool`.

- [ ] **Step 1: tests (rojo).**
  - Riesgos: `zoom_*` y `mover` → `CAMARA`; `ampliar` y `vista_general` → `MOSTRAR`; `capturar` → `ESCRIBIR_BAJO`. Ranuras obligatorias: `capturar` → `("zona",)`; `mover` → `("zona", "direccion")`; `vista_general` → `()`.
  - Con un `EntornoFalso` que registra llamadas: `REGISTRO["zoom_in"].ejecutar(e, {"zona": "Patio"})` llama `e.zoom("Patio", "zoom_in")` y devuelve su texto; ídem `mover` (`{"zona":"Patio","direccion":"derecha"}`), `ampliar`, `vista_general`, `capturar`.
  - `describir({"zona": "Ingreso"})` de `capturar` contiene "Ingreso" y "evidencia".
  - Propiedad de seguridad: ningún nombre del registro contiene `panico`, `eliminar`, `quitar_camara`, `gesto` ni `telegram`, y todo `Accion.riesgo` es un `Riesgo`.
  - `es_prohibida` True para: "activa el modo panico", "dispara el panico silencioso", "elimina las evidencias", "borra la evidencia 5", "quita la camara del patio", "apaga la deteccion de gesto", "desactiva la deteccion de manos", "cambia la configuracion de telegram", "crea un usuario"; False para: "quitar el zoom", "tomar una foto del patio", "apagar la deteccion de amenazas" (es de la Fase 2, con confirmación), "acerca el patio".
- [ ] **Step 2: correr** `pytest tests/jarvis/test_acciones.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar** el enum, el protocolo, el registro (cada `ejecutar` delega en el método del `Entorno`) y `es_prohibida` con patrones sobre texto ya normalizado.
- [ ] **Step 4: correr** el test y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/acciones.py tests/jarvis/test_acciones.py` — `feat: registro de acciones con nivel de riesgo y lista de prohibidas`.

---

### Task 5: Intérprete

**Files:**
- Create: `app/jarvis/interprete.py`
- Modify: `app/services/asistente_reglas.py` (publicar `zonas_mencionadas`: renombrar `_zonas_mencionadas` y actualizar su uso interno)
- Test: `tests/jarvis/test_interprete.py`

**Interfaces:**
- Consumes: `normalizar` (T2), `es_prohibida` (T4), `zonas_mencionadas(plano, zonas) -> list[str]` (soporta plurales y sinónimos como "entrada" → Ingreso).
- Produces:
  - `@dataclass(frozen=True) class Intencion`: `tipo: str` (`"comando"|"datos"|"prohibida"`), `accion: str | None = None`, `zona: str | None = None`, `direccion: str | None = None`, `orden_explicita: bool = False`, `faltantes: tuple[str, ...] = ()`.
  - `interpretar(texto: str, zonas: Sequence[str]) -> Intencion`. La **cabeza** (primer token normalizado) decide la acción; el resto llena las ranuras; todo lo que no sea un comando reconocido es `"datos"` (el asistente de datos ya responde "no entendí").

- [ ] **Step 1: tests (rojo).** Tabla `texto → (tipo, accion, zona, direccion, orden_explicita, faltantes)`, zonas `["Ingreso","Patio","Estacionamiento","Pasillo"]`:
  - comandos: "jarvis acerca la camara del patio" → `("comando","zoom_in","Patio",None,False,())`; "puedes alejar un poco el estacionamiento por favor" → `zoom_out`/Estacionamiento; "¿puedes acercar el ingreso?" → `zoom_in`/Ingreso; "mueve la camara del pasillo a la derecha" → `mover`/Pasillo/`derecha`; "gira la camara del patio hacia arriba" → `mover`/Patio/`arriba`; "voltea la camara del ingreso a la izquierda" → `mover`/Ingreso/`izquierda`; "apunta la camara del estacionamiento hacia abajo" → `mover`/Estacionamiento/`abajo`; "quiero ver todas las camaras" → `vista_general`; "hola jarvis mostrar todo por favor" → `vista_general`; "vista general" → `vista_general`; "muestrame el patio en pantalla completa" → `ampliar`/Patio; "toma una foto del ingreso" → `capturar`/Ingreso/`orden_explicita=True`; "jarvis saca una captura del estacionamiento" → `capturar`/Estacionamiento/True; "regresa el zoom a normal en el patio" → `zoom_reset`/Patio; "quita el zoom del ingreso" → `zoom_reset`/Ingreso; "zoom normal en el patio" → `zoom_reset`; "jarvis haz zoom en el pasillo" → `zoom_in`/Pasillo; "acerca la camara de la entrada" → `zoom_in`/Ingreso (sinónimo).
  - faltantes: "acercalo" → `("comando","zoom_in",None,None,False,("zona",))`; "toma una foto" → `capturar`, `faltantes=("zona",)`; "toma una foto del patio y del ingreso" → `capturar`, `zona=None`, `faltantes=("zona",)` (**Review Focus 3**); "mueve la camara del patio" → `mover`/Patio, `faltantes=("direccion",)`.
  - **Review Focus 1 (datos):** "puedes mostrarme las fotos que se tomaron en el ingreso", "muestrame las fotos del ingreso", "toma nota de las evidencias del patio", "hay evidencias en el patio", "¿tomaron fotos en el patio hace 10 minutos?", "¿qué pasó en el patio?", "cuantas fotos hay del patio", "hola jarvis", "gracias" → `tipo == "datos"`.
  - prohibidas: "activa el modo panico", "elimina las evidencias" → `tipo == "prohibida"`.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_interprete.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar.** Orden: (1) `es_prohibida` → `prohibida`; (2) "vista general" en cualquier posición, o cabeza `mostrar|ver` con `todo|todas|todos|general` y sin zona → `vista_general`; (3) cabeza `mostrar|ver` + sustantivo de datos (`fotos|evidencias|incidencias|alertas|eventos|turnos|resumen`) → `datos`; (4) `acercar`→`zoom_in`, `alejar`→`zoom_out`, `hacer`+`zoom`/cabeza `zoom` → `zoom_in`, (`regresar|restablecer|quitar|resetear`+`zoom`) o `zoom normal|original` → `zoom_reset`; (5) `mover|girar|voltear|rotar|apuntar` → `mover` con dirección `izquierda|derecha|arriba|abajo`; (6) `ampliar`, o `pantalla completa`, o cabeza `mostrar|ver` + zona → `ampliar`; (7) cabeza `tomar|sacar|capturar|hacer` + objeto (`foto|fotos|fotografia|captura|imagen|imagenes|evidencia|evidencias`) en los 3 tokens siguientes → `capturar` con `orden_explicita=True` (el objeto debe estar pegado al verbo: "tomar nota…" no cuenta); (8) todo lo demás → `datos`. Zona: `zonas_mencionadas` sobre el texto normalizado; 2 o más → `zona=None` y `faltantes=("zona",)`. Faltantes: `zoom_*`, `ampliar`, `mover`, `capturar` requieren `zona`; `mover` además `direccion`.
- [ ] **Step 4: correr** el test y la suite completa (incluye los tests existentes de `asistente_reglas`) → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/interprete.py app/services/asistente_reglas.py tests/jarvis/test_interprete.py` — `feat: interprete de intenciones de Jarvis (cabeza del verbo + ranuras)`.

---

### Task 6: Confirmación pendiente

**Files:**
- Create: `app/jarvis/confirmacion.py`
- Test: `tests/jarvis/test_confirmacion.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Pendiente`: `acciones: tuple[tuple[str, dict], ...]` (nombre en `REGISTRO` + ranuras), `origen: str` (`"alto_impacto"|"sugerencia"|"ambigua"`), `descripcion: str`, `creada: datetime`, `vence: datetime`.
  - `class GestorDeConfirmacion` con `SEGUNDOS = 15`, `__init__(ahora: Callable[[], datetime] = datetime.now)`, `proponer(acciones, origen, descripcion) -> Pendiente` (reemplaza la anterior y la deja en `.reemplazada`), `pendiente() -> Pendiente | None` (None si venció; la vencida queda guardada), `respuesta(texto_normalizado: str) -> str | None` (`"aceptar"|"cancelar"|None`), `aceptar() -> Pendiente | None`, `cancelar() -> Pendiente | None`, `tomar_vencida() -> Pendiente | None` (la devuelve **una sola vez**).

- [ ] **Step 1: tests (rojo)** con reloj inyectado:
  - `proponer` fija `vence == creada + 15 s`; a los 14 s `pendiente()` existe; a los 15 s es `None`.
  - **Review Focus 2:** `aceptar()` pasados 15 s devuelve `None` (**nunca ejecuta al vencer**); `tomar_vencida()` devuelve la pendiente una vez y luego `None`.
  - `proponer` dos veces: queda la segunda y `reemplazada` es la primera.
  - `respuesta`: `si|dale|confirmo|hazlo|ejecutalo|ejecuta|adelante|acepto` → `"aceptar"`; `no|cancelar|olvidalo` → `"cancelar"`; "si el patio" → `None`; "no se" → `None`; "si por favor" → `"aceptar"`; **sin pendiente** `respuesta("si")` → `None`.
  - `aceptar()`/`cancelar()` limpian la pendiente.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_confirmacion.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar.** `respuesta` exige que **todos** los tokens de la frase (≤ 3) pertenezcan al conjunto de aceptar o al de cancelar (más `por favor`/`porfa`).
- [ ] **Step 4: correr** el test y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/confirmacion.py tests/jarvis/test_confirmacion.py` — `feat: gestor de confirmacion pendiente (15 s, reemplazo, nunca ejecuta al vencer)`.

---

### Task 7: Sensibilidad y respuesta detallada del asistente

**Files:**
- Create: `app/services/asistente_sensibilidad.py`
- Modify: `app/services/asistente_service.py` (agregar `RespuestaAsistente`, `responder_detallado`, `generar_resumen_turno_detallado`; `responder` y `generar_resumen_turno` siguen devolviendo `str`)
- Test: `tests/services/test_asistente_sensibilidad.py`; añadir casos a `tests/services/test_asistente_service.py`

**Interfaces:**
- Produces:
  - `es_sensible(herramienta: str, filas: list[dict]) -> bool`: `listar_incidencias` → alguna fila con `Tipo` ∈ {Panico, Amenaza} (sin distinguir mayúsculas); `listar_evidencias` → algún `RutaArchivo` cuyo nombre de archivo empiece por `panico_` o `amenaza_` (así nombra `amenaza_` el detector; **verificar en `activar_panico` el prefijo del pánico** y usar ese); `contar_incidencias_por_tipo` y `resumen_turno` → alguna categoría Panico/Amenaza con `Total > 0`; `contar_incidencias_por_zona` y `listar_historial_turnos` → False.
  - `MENSAJE_SENSIBLE_VOZ = "La información está en pantalla."`
  - `RespuestaAsistente = namedtuple("RespuestaAsistente", "texto sensible")`; `responder_detallado(texto, cliente=None, ahora=None) -> RespuestaAsistente`; `generar_resumen_turno_detallado(desde, hasta, cliente=None) -> RespuestaAsistente`.

- [ ] **Step 1: tests (rojo).** `es_sensible`: incidencias con un Pánico → True; solo Sabotaje → False; evidencias `C:/x/amenaza_Patio_2026.jpg` → True, `patio_1.jpg` → False; conteo por tipo `[{"Tipo":"Panico","Total":1}]` → True, `[{"Tipo":"Panico","Total":0}]` → False; **conteo por zona con total alto → False** (no nombra tipos); historial → False; tolerar filas sin la clave. `responder_detallado` con `ejecutar_herramienta` falso que devuelve una fila de Pánico → `sensible=True` y `texto` idéntico al de `responder`; con Sabotaje → False; con `MENSAJE_NO_ENTENDI`, "sin registros" y "sin zonas" → False. `generar_resumen_turno_detallado` con conteo que incluye Amenaza → `sensible=True`. `responder(...)` sigue devolviendo exactamente el mismo `str` que antes (los tests existentes de `test_asistente_service.py` pasan sin tocarlos).
- [ ] **Step 2: correr** `pytest tests/services/test_asistente_sensibilidad.py tests/services/test_asistente_service.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar** `es_sensible`; `responder_detallado` con la lógica actual de `responder` calculando `sensible = es_sensible(nombre, filas)` sobre las filas **antes** de narrar; `responder = lambda: responder_detallado(...).texto`; ídem el resumen (`herramienta="resumen_turno"` sobre `conteo`).
- [ ] **Step 4: correr** los dos archivos y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/services/asistente_sensibilidad.py app/services/asistente_service.py tests/services/test_asistente_sensibilidad.py tests/services/test_asistente_service.py` — `feat: respuestas sensibles (Panico/Amenaza) marcadas para no decirse en voz`.

---

### Task 8: Núcleo despachador

**Files:**
- Create: `app/jarvis/nucleo.py`
- Test: `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Consumes: `normalizar` (T2), `quitar_palabra`/`elegir_hipotesis` (T3), `REGISTRO`/`Riesgo`/`Entorno` (T4), `interpretar` (T5), `GestorDeConfirmacion`/`Pendiente` (T6).
- Produces:
  - `@dataclass(frozen=True) class Entrada`: `texto: str`, `origen: str = "texto"` (`"voz"|"texto"`), `hipotesis: tuple[str, ...] = ()` (voz: alternativas en orden; si está vacía se usa `texto`).
  - `@dataclass(frozen=True) class Resultado`: `tipo: str` ∈ `ejecutado|pendiente|datos|ignorado|faltante|prohibida|error|confirmada|cancelada|vencida`, `texto_pantalla: str = ""`, `texto_hablado: str = ""`, `accion: str | None = None` (con dirección: `mover_derecha`), `zona: str | None = None`, `consulta: str | None = None` (texto para el asistente de datos, sin la palabra de activación), `pendiente: Pendiente | None = None`, `sensible: bool = False`, `confirmada_por: str | None = None` (`voz|texto|boton|directa`).
  - `class Jarvis`: `__init__(entorno: Entorno, zonas: Callable[[], Sequence[str]], alias: Iterable[str] = (), ahora: Callable[[], datetime] = datetime.now)`, `procesar(entrada: Entrada) -> Resultado`, `proponer(acciones, origen, descripcion) -> Resultado` (`tipo="pendiente"`; la usarán sugerencias y Fase 2), `aceptar_por_boton() -> Resultado`, `cancelar_por_boton() -> Resultado`, `revisar_vencimiento() -> Resultado | None`.

- [ ] **Step 1: tests (rojo)** con `EntornoFalso` (registra llamadas; zonas con cámara = las 4; opción de lanzar excepción):
  - Cámara directa: texto "acerca la camara del patio" → `tipo="ejecutado"`, `accion="zoom_in"`, `zona="Patio"`, `confirmada_por="directa"`, y `e.zoom("Patio","zoom_in")` llamado una vez; texto `texto_pantalla` = el que devuelve el entorno.
  - **Voz:** sin palabra de activación → `tipo="ignorado"` y el entorno intacto; "Hola Charles toma una foto del patio" → ejecuta `capturar("Patio")`; solo "jarvis" → `ignorado`. **Review Focus 5:** `hipotesis=("ya Hardy toma una foto del patio", "hola jarvis toma una foto del ingreso")` → captura **Ingreso** (no Patio); `hipotesis=("toma una foto del patio", "jarvis hola")` → no captura nada.
  - Captura sin zona → `tipo="faltante"` y nada ejecutado; con dos zonas → `faltante`, nada ejecutado (**Focus 3**); zona sin cámara → `faltante`.
  - **Focus 1:** "toma nota de las evidencias del patio" y "muestrame las fotos del ingreso" → `tipo="datos"`, `consulta` sin "jarvis", entorno intacto.
  - Prohibida: "activa el modo panico" → `tipo="prohibida"`, entorno intacto y `"panico" not in texto_pantalla.lower()`.
  - Pendiente (vía `proponer`): `proponer([("capturar", {"zona":"Patio"})], "sugerencia", "Capturar evidencia en Patio")` → `pendiente` con `vence = ahora + 15 s`, nada ejecutado; voz "jarvis si" → ejecuta y `tipo="confirmada"`, `confirmada_por="voz"`; texto "si" → `confirmada_por="texto"`; `aceptar_por_boton()` → `"boton"`; "jarvis no" → `cancelada` sin ejecutar; con voz **sin** palabra de activación "si" → `ignorado` y la pendiente sigue; **sin pendiente** "si" (texto y voz) → `ignorado` (**Focus 2**); `proponer` de nuevo reemplaza y el `Resultado` lo dice en `texto_pantalla`.
  - Vencimiento: pasados 15 s `revisar_vencimiento()` devuelve `Resultado(tipo="vencida")` **una sola vez** y `aceptar_por_boton()` no ejecuta nada (**Focus 2**).
  - **Focus 4:** `EntornoFalso.zoom` lanza `RuntimeError` → `procesar` devuelve `tipo="error"` sin propagar; aceptar una pendiente cuyo ejecutor lanza → `tipo="error"` y no queda pendiente.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_nucleo.py -q` → Expected: FAIL.
- [ ] **Step 3: implementar** según el spec 5.1: (voz) elegir hipótesis → quitar palabra → normalizar → (si hay pendiente o la frase es sí/no) resolver por `GestorDeConfirmacion.respuesta` → interpretar → por riesgo: `CAMARA/MOSTRAR` directo; `capturar` directo solo con `orden_explicita` y zona válida, si no pendiente con `origen="ambigua"`; `ESCRIBIR_ALTO/EXTERNO` siempre pendiente; `datos` → `Resultado("datos", consulta=...)`. Mensajes de faltante: "Indica en qué zona." / "Indica hacia dónde." / "No hay cámara en esa zona." Todo `ejecutar` dentro de `try/except` (con `traceback.print_exc()`).
- [ ] **Step 4: correr** el test y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/nucleo.py tests/jarvis/test_nucleo.py` — `feat: nucleo de Jarvis (puerta, interprete, riesgo, confirmacion) sin Qt`.

---

### Task 9: Evaluación con el nuevo núcleo

**Files:**
- Modify: `scripts/evaluar_asistente.py` (`enrutar` usa `Jarvis`), `tests/scripts/test_evaluar_asistente.py`, `docs/resultados/evaluacion_asistente.md` (regenerado)
- Create: `tests/jarvis/test_regresion_conversacional.py`

**Interfaces:**
- Consumes: `Jarvis`, `Entrada`, `Resultado` (T8); `interpretar_pregunta` (datos).
- Produces: `enrutar(texto, zonas, ahora) -> dict` con la misma forma que hoy (`destino` ∈ `comando|asistente|no_entiende`, más `pendiente`); un `ejecutado` → `{"destino":"comando","accion":<accion>,"zona":<zona en minúscula>}`; `pendiente` → `{"destino":"pendiente"}`; `datos` → clasificado con `interpretar_pregunta` (`asistente` o `no_entiende`); `prohibida|faltante|ignorado|error` → `no_entiende`.

- [ ] **Step 1: tests (rojo).**
  - `tests/jarvis/test_regresion_conversacional.py`: corre las 38 frases de `scripts/data/preguntas_conversacional.json` por `enrutar` con un entorno de registro. Exige: **cero ejecuciones erróneas**; categoría `comando` ≥ 13 de 14 correctas; los 3 casos que fallaron en la primera corrida pasan: "jarvis toma nota de las evidencias del patio" no ejecuta nada, "regresa el zoom a normal en el patio" → `zoom_reset`, "puedes mostrarme las fotos que se tomaron en el ingreso" → `asistente`/`listar_evidencias`; y "¿puedes acercar el ingreso?", "mueve…", "voltea…" y "quiero ver todas las camaras" ejecutan el comando correcto.
  - En `test_evaluar_asistente.py`: `enrutar("toma una foto del ingreso", ZONAS, AHORA)` sigue dando `{"destino":"comando","accion":"capturar","zona":"ingreso"}`; `enrutar("hola jarvis acerca la camara del patio")` → `comando`/`zoom_in`/`patio`; `enrutar("cuéntame un chiste")` → `no_entiende`.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_regresion_conversacional.py tests/scripts -q` → Expected: FAIL (el evaluador aún usa el enrutamiento viejo).
- [ ] **Step 3: implementar** `enrutar` con un `EntornoDeEvaluacion` que registra la última acción; conservar `PRIMERA_CORRIDA_CONVERSACIONAL` y añadir una nota fija "Con el nuevo núcleo (Plan 1A)" con las cifras medidas.
- [ ] **Step 4: correr** los tests y la suite completa → Expected: PASS. Luego `python scripts/evaluar_asistente.py` (requiere Ollama) para regenerar el reporte, y verificar que la sección 3 muestra cero ejecuciones erróneas.
- [ ] **Step 5: commit** `git add scripts/evaluar_asistente.py tests/scripts/test_evaluar_asistente.py tests/jarvis/test_regresion_conversacional.py docs/resultados/evaluacion_asistente.md` — `feat: la evaluacion conversacional mide el nuevo nucleo de Jarvis`.
