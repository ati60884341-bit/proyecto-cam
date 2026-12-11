# Jarvis — navegar, registros y evidencia (Fase 2) Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que Jarvis pueda abrir las pantallas con filtros, atender incidencias (menos Pánico y Amenaza), abrir y cerrar turno, confirmar la fatiga con "sigo atento", informar el estado de cámaras y turno, reconectar una cámara y verificar la integridad de una evidencia, todo por el mismo despachador y con la regla de riesgo de la spec.

**Architecture:** Se amplían las mismas piezas de 1A–1C: el registro de acciones (`REGISTRO`) gana acciones nuevas con su riesgo; el intérprete reconoce sus frases por verbo de cabeza; el protocolo `Entorno` gana métodos que implementa `EntornoMonitoreo` llamando a los controladores existentes; las acciones de alto impacto que actúan sobre un conjunto (atender) **resuelven el conjunto al proponer** y lo **revalidan al confirmar**. Las pantallas de Incidencias y Evidencias reciben filtros y selección programática. Nada nuevo escribe sin confirmación.

**Tech Stack:** Python 3.12, PyQt6 6.12.1, pytest, pyodbc (los tests no usan BD).

**Spec:** `docs/specs/2026-11-27-jarvis-habla-natural-design.md` (secciones 5.2, 5.3, 6, 7 —tanda 1—, 8 y 9). Planes previos, ya en `master`: 1A `2026-11-27-jarvis-nucleo.md`, 1B `2026-11-28-jarvis-voz-y-auditoria.md`, 1C `2026-11-28-jarvis-cableado.md`. Rama de trabajo: `jarvis-fase2`.

**Serie.** 1A, 1B, 1C (hechos) → **Fase 2 (este)** → Fase 3 (contexto de diálogo, aclaraciones, sugerencias, "silencio", prueba con audio, conjunto ciego) → Tanda 2.

## Global Constraints

- **Riesgo (5.2):** abrir pantallas, vista general, estado, reconectar y "sigo atento" son directos (MOSTRAR/LEER/CÁMARA); **atender incidencias, abrir turno y cerrar turno son ESCRIBIR_ALTO: siempre confirmación** (voz con la palabra en la hipótesis principal, texto escrito o botón; 15 s; nunca se ejecuta al vencer).
- **Pánico y Amenaza (5.2):** atender incidencias de esos tipos es **PROHIBIDO por voz**; "atiende todas" los **excluye**; Jarvis responde sin nombrarlos (*"Esa se atiende a mano en pantalla."*). Se excluyen en la consulta, en el UPDATE y al confirmar.
- **Sensible (6.2):** una respuesta que involucre Pánico o Amenaza se ve en pantalla y la voz dice `MENSAJE_SENSIBLE_VOZ` ("La información está en pantalla."). `Resultado.sensible` debe respetarse en el controlador.
- **Fatiga (5.3):** solo la frase propia ("sigo atento" / "estoy atento") la confirma, y solo con una solicitud activa; un "jarvis, sí" **nunca** la confirma y "sigo atento" **nunca** resuelve una confirmación pendiente.
- **Roles:** atender y abrir/cerrar turno no tienen restricción de rol (se hereda de los controladores); eliminar evidencias, quitar cámaras, Telegram, gesto y pánico siguen PROHIBIDOS.
- **Un solo punto de despacho** (6.4): el controlador no interpreta texto; cada ejecutor llama a los controladores existentes, no a los modelos (salvo lecturas de verificación de solo lectura).
- **Qué no cambia:** "muéstrame las fotos del ingreso", "¿qué pasó en el patio?" y toda pregunta de datos siguen yendo al asistente (regresión de 38 frases: **cero ejecuciones erróneas**).
- Convenciones del repo: identificadores en español sin tildes; tests en `tests/<área>/` sin `__init__.py` y con nombres de archivo únicos; `git add` por ruta explícita (nunca `-A`/`docs`); commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Tests: `venv/Scripts/python.exe -m pytest <ruta> -q -p no:cacheprovider`. **Heredocs de Bash:** no llevar barras invertidas ni comillas mezcladas; los parches grandes se escriben con la herramienta Write a un `.py` en el scratchpad y se ejecutan. Nunca dejar un `python -` sin script. Qt: la aridad de una señal debe coincidir con sus conexiones y con los fakes de `conftest.py`; una excepción no atrapada en un slot aborta el proceso.

## Decisiones del plan (el diseñador, no el usuario; su costo si están mal)

| # | Decisión | Costo si está mal |
|---|---|---|
| D1 | **Atender** se pide por **filtro** ("las incidencias del patio", "todas", "las de sabotaje", "la última del patio"); la referencia suelta ("esa incidencia", "la que acabas de decir") es de la Fase 3 (necesita contexto) y hoy responde que indique cuál. | Quien diga "atiende esa" recibe una aclaración en vez de una acción. |
| D2 | La acción resuelve los ids **al proponer** (la tarjeta muestra cuántas y de qué tipos) y **revalida al confirmar** (el UPDATE solo toca las que siguen sin atender y no son Pánico/Amenaza). Tope de **50** por confirmación. | Más de 50 exige repetir con un filtro. |
| D3 | Un solo mensaje cuando no hay nada atendible por voz, **exista o no** una de Pánico/Amenaza (no se filtra por canal lateral): *"No hay incidencias sin atender que pueda atender por voz; las demás se atienden a mano en pantalla."* | Mensaje algo genérico. |
| D4 | Navegar: solo con **abrir / ir a / ve a / pantalla de** (`abre incidencias`, `ve a evidencias`). "muéstrame las incidencias…" sigue siendo **pregunta de datos** (comportamiento y regresión actuales). Excepción: **"muéstrame la última evidencia/incidencia …"** abre la pantalla y selecciona la fila. | Quien diga "muéstrame las incidencias" obtiene la respuesta hablada y no la pantalla. |
| D5 | El número de evidencia se entiende solo en **dígitos** ("evidencia 5"); el reconocedor los entrega así. Sin número: pregunta cuál. | "evidencia cinco" pide el número. |
| D6 | La verificación de integridad recalcula el SHA-256 en el hilo de la interfaz (archivos de unos MB). | Un archivo enorme congelaría la ventana un momento. |
| D7 | Los filtros de ventana de las pantallas se guardan como **minutos** (cuadro numérico; 0 = todo); un tiempo que `asistente_reglas` no sabe traducir **no se adivina**: la frase va al asistente (que dice "no entendí"). | "abre incidencias de ayer" no navega. |
| D8 | Tipo nuevo de `Resultado`: `sin_efecto` (se muestra, se dice si fue por voz, **no se audita**), para "no hay nada que atender", "ya hay un turno abierto", etc. | Ninguno. |

## Review Focus

1. **Atender nunca toca Pánico/Amenaza:** ni con "todas", ni con zona o tipo, ni si el id llegó a la lista y luego cambió, ni por el SQL; y el mensaje es el mismo exista o no una de esas (Tareas 1, 3 y 5).
2. **Fatiga:** "sigo atento" sin solicitud activa no hace nada; con una pendiente de confirmación viva no la resuelve; "jarvis, sí" no confirma la fatiga (Tareas 4 y 6).
3. **Alto impacto siempre con confirmación:** atender, abrir turno y cerrar turno por texto, por voz principal, por hipótesis secundaria (ignorada) y la propiedad recorrida sobre todo el registro (Tareas 3, 5 y 7).
4. **Sensibilidad:** verificar una evidencia `panico_*` o `amenaza_*` solo se dice neutra; `Resultado.sensible` llega a la voz; ninguna acción nueva nombra Pánico/Amenaza en voz (Tareas 5, 6 y 7).
5. **Filtros y navegación exactos:** lo dicho es lo aplicado (zona, tipo, sin atender, minutos); una zona o tiempo no reconocidos no se inventan; las preguntas de datos de hoy no cambian de destino (Tareas 2, 4 y 7).

---

### Task 1: Modelos y firma (lecturas y escritura segura)

**Files:**
- Modify: `app/models/incidencia_model.py`, `app/models/evidencia_model.py`, `app/services/hash_service.py`
- Test: `tests/models/test_incidencia_model.py`, `tests/models/test_evidencia_model.py`, `tests/services/test_hash_service.py` (nuevos; los tests de modelos reemplazan `query`/`execute` del módulo por registradores y **no** usan BD)

**Interfaces:**
- Produces: `incidencia_model.listar(limite=200, zona=None, desde=None, hasta=None, tipo=None, atendida=None, excluir_tipos=())` (`atendida=False` agrega `i.Atendida = 0`; `excluir_tipos` agrega `i.Tipo NOT IN (...)` con parámetros); `incidencia_model.atender_varias(ids, excluir_tipos=("Panico", "Amenaza")) -> list` (ids realmente actualizados: un `UPDATE … OUTPUT INSERTED.IdIncidencia INTO @out` con `WHERE IdIncidencia IN (...) AND Atendida = 0 AND Tipo NOT IN (...)` y `SELECT id FROM @out`, igual patrón que `crear`; `ids` vacío → `[]` sin tocar la BD; máx. 50, más lanza `ValueError`); `evidencia_model.obtener(id_evidencia) -> dict | None` (`IdEvidencia, Zona, TipoArchivo, RutaArchivo, HashSHA256, FechaCaptura`) y `evidencia_model.listar(..., tipo_archivo=None)` sin cambiar lo existente; `hash_service.verificar_archivo(ruta, hash_esperado) -> str` ∈ `"integra" | "alterada" | "no_encontrado" | "ilegible"`.

- [ ] **Step 1: tests (rojo).**
  - `listar(atendida=False)` → el SQL contiene `i.Atendida = 0`; con `excluir_tipos=("Panico", "Amenaza")` el SQL contiene `i.Tipo NOT IN (?, ?)` y los parámetros llevan ambos tipos en orden; sin los argumentos nuevos el SQL y los parámetros son **idénticos** a los de hoy (un test de no regresión compara con el SQL anterior).
  - `atender_varias([3, 5])` → un solo SQL con `IN (?, ?)`, parámetros `3, 5, "Panico", "Amenaza"`, y devuelve los ids que el `query` falso responde; `atender_varias([])` → `[]` y **ninguna** llamada; con 51 ids → `ValueError`; el SQL **siempre** contiene `Atendida = 0` y `Tipo NOT IN` aunque el llamador pase `excluir_tipos=()` (el modelo nunca atiende Pánico/Amenaza: `excluir_tipos` solo puede **agregar** tipos; los dos básicos se imponen siempre).
  - `evidencia_model.obtener(5)` devuelve el dict o `None`; `listar(tipo_archivo="Foto")` agrega `e.TipoArchivo = ?`.
  - `verificar_archivo` con un `tmp_path`: archivo con su hash → `"integra"`; hash distinto o archivo modificado después de firmar → `"alterada"`; ruta inexistente → `"no_encontrado"`; una **carpeta** como ruta → `"ilegible"`; el hash se compara sin distinguir mayúsculas y sin espacios alrededor.
- [ ] **Step 2: correr** `pytest tests/models tests/services/test_hash_service.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** según las Interfaces (la constante `TIPOS_NO_ATENDIBLES_POR_VOZ = ("Panico", "Amenaza")` vive en `incidencia_model`).
- [ ] **Step 4: correr** esos archivos y la suite completa → Expected: PASS.
- [ ] **Step 5: commit** `git add app/models/incidencia_model.py app/models/evidencia_model.py app/services/hash_service.py tests/models/test_incidencia_model.py tests/models/test_evidencia_model.py tests/services/test_hash_service.py` — `feat: modelos para atender varias incidencias sin Panico/Amenaza, obtener evidencia y verificar su firma`.

---

### Task 2: Filtros y selección en las pantallas de Incidencias y Evidencias

**Files:**
- Modify: `app/views/incidencias_view.py`, `app/views/evidencias_view.py`, `app/controllers/incidencia_controller.py`, `app/controllers/evidencia_controller.py`
- Test: `tests/views/test_filtros_pantallas.py`, `tests/controllers/test_filtros_controladores.py` (nuevos; los controladores se prueban con `incidencia_model`/`evidencia_model`/`zona_model` reemplazados por registradores)

**Interfaces:**
- Consumes: `incidencia_model.listar(..., atendida=, tipo=, desde=)`, `evidencia_model.listar(..., desde=)` (Tarea 1).
- Produces: en `IncidenciasView`: `combo_zona`, `combo_tipo`, `chk_sin_atender`, `spin_minutos` (0 = todo), `set_zonas(nombres)`, `filtros() -> dict` (`{"zona": str|None, "tipo": str|None, "solo_sin_atender": bool, "minutos": int|None}`), `set_filtros(zona=None, tipo=None, solo_sin_atender=False, minutos=None)` (**no** emite señales), `seleccionar_fila_por_id(id) -> bool`, `seleccionar_primera_fila() -> bool`, señal `filtros_cambiados = pyqtSignal()` (emitida solo por cambios del usuario); en `EvidenciasView`: lo mismo con `combo_zona` y `spin_minutos` (sin tipo ni "sin atender"); en los controladores `aplicar_filtros(zona=None, tipo=None, solo_sin_atender=False, minutos=None, seleccionar=None) -> int` (aplica a la vista, recarga y devuelve cuántas filas quedaron; `seleccionar="ultima"` selecciona la primera fila, que es la más reciente); `cargar()` usa siempre los filtros actuales de la vista; el combo de zonas se llena con `zona_model.listar()` al construir.

- [ ] **Step 1: tests (rojo).**
  - vista: `set_filtros(zona="Patio", tipo="Sabotaje", solo_sin_atender=True, minutos=60)` deja los widgets en ese estado y `filtros()` lo devuelve **sin** emitir `filtros_cambiados`; cambiar el combo a mano emite una vez; `minutos=None` ↔ `spin_minutos.value() == 0`; `set_zonas(["Ingreso","Patio"])` deja "Todas" primero; `cargar([...3 filas...])` + `seleccionar_fila_por_id(id_de_la_2.ª)` → `tabla.currentRow() == 1` y devuelve `True`; id inexistente → `False`; `seleccionar_primera_fila()` en tabla vacía → `False`.
  - controlador de incidencias: `aplicar_filtros(zona="Patio", tipo="Sabotaje", solo_sin_atender=True, minutos=60)` llama a `incidencia_model.listar` con `zona="Patio", tipo="Sabotaje", atendida=False, desde=<ahora−60 min>` (reloj inyectable con parámetro opcional `ahora=datetime.now` del controlador), carga la vista y devuelve el número de filas; sin filtros llama sin ellos; `refrescar_solicitado` y `filtros_cambiados` recargan **con los filtros vigentes**; `seleccionar="ultima"` deja la fila 0 seleccionada. Evidencias análogo (`zona`, `desde`).
- [ ] **Step 2: correr** los dos archivos → Expected: FAIL.
- [ ] **Step 3: implementar.** Los widgets de filtro van en una fila bajo el encabezado; las etiquetas visibles son "Zona", "Tipo", "Solo sin atender", "Últimos N min (0 = todo)". Los tipos del combo son los de `TIPOS_INCIDENCIA`.
- [ ] **Step 4: correr** los tests de este task y la suite completa → Expected: PASS (las pantallas siguen cargando sin filtros como antes).
- [ ] **Step 5: commit** `git add app/views/incidencias_view.py app/views/evidencias_view.py app/controllers/incidencia_controller.py app/controllers/evidencia_controller.py tests/views/test_filtros_pantallas.py tests/controllers/test_filtros_controladores.py` — `feat: filtros y seleccion programatica en Incidencias y Evidencias`.

---

### Task 3: Núcleo — ranuras extra, resolver antes de proponer y salida sensible

**Files:**
- Modify: `app/jarvis/acciones.py`, `app/jarvis/interprete.py`, `app/jarvis/nucleo.py`, `tests/jarvis/entorno_falso.py`
- Test: `tests/jarvis/test_nucleo.py`, `tests/jarvis/test_acciones.py`, `tests/jarvis/test_interprete.py`

**Interfaces:**
- Produces: `Intencion.ranuras: dict` (campo nuevo con `field(default_factory=dict)`; por defecto vacío, el resto de campos no cambia); `Accion.preparar: Optional[Callable[[Entorno, dict], Union[dict, str]]] = None` (solo para ESCRIBIR_ALTO/EXTERNO: devuelve las ranuras **completas** a confirmar —con `ids`, `descripcion`— o un `str` = no hay nada que proponer); `interpretar(texto, zonas, ahora=None)` (el reloj se pasa a Jarvis y de ahí al intérprete); `Resultado.tipo == "sin_efecto"`; un ejecutor puede devolver `str` o `(texto, sensible: bool)`, y `Resultado.sensible` lo refleja (en `ejecutado` y en `confirmada`); mensajes de ranura faltante nuevos en `_FALTANTE`: `"numero": "Indica el número de la evidencia."`, `"pantalla": "Indica qué pantalla abrir."`, `"referencia": "Indica cuáles: «todas», una zona o un tipo, o «la última del patio»."`. En `_comando` las ranuras finales son `{zona, direccion} ∪ intencion.ranuras`; las acciones nuevas **no** exigen cámara en la zona (solo las de cámara).

- [ ] **Step 1: tests (rojo)** con acciones **de prueba** registradas en el test mediante `monkeypatch.setitem(REGISTRO, ...)` (el catálogo real llega en las Tareas 4–5):
  - una acción de prueba `ESCRIBIR_ALTO` con `preparar` que devuelve `{"ids": [1, 2], "descripcion": "Atender 2 incidencias de prueba"}` → `texto(j, frase)` da `pendiente` con esa descripción en la tarjeta y el entorno **sin llamadas**; al confirmar, `ejecutar` recibe `{"ids": [1, 2], ...}`; si `preparar` devuelve un `str` → `sin_efecto` con ese texto, **sin pendiente**; si `preparar` lanza → `error` sin pendiente (Review Focus 3).
  - un ejecutor que devuelve `("texto", True)` → `Resultado.sensible is True` y `texto_pantalla == "texto"`; uno que devuelve `"texto"` → `sensible is False`; igual al confirmar.
  - `interpretar("x", ZONAS, ahora=AHORA)` y sin `ahora` funcionan; `Intencion` sin `ranuras` sigue comparando igual que antes (los tests existentes del intérprete no cambian).
  - una intención con `faltantes=("numero",)` → `faltante` con el texto nuevo; igual `pantalla` y `referencia`.
  - `Jarvis` pasa su reloj al intérprete (una frase con ventana "última hora" se interpreta con el `ahora` inyectado en `Jarvis`, no con el real).
- [ ] **Step 2: correr** `pytest tests/jarvis -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** `Jarvis.__init__` guarda `ahora`; `Resultado` documenta los tipos `sin_efecto`; la desestructuración `(texto, sensible)` vive en un único helper del núcleo.
- [ ] **Step 4: correr** `pytest tests/jarvis tests/scripts -q -p no:cacheprovider` y la suite → Expected: PASS (incluida la regresión conversacional).
- [ ] **Step 5: commit** `git add app/jarvis tests/jarvis` (solo las rutas tocadas, una a una) — `feat: nucleo con ranuras extra, resolucion previa al proponer y salida sensible`.

---

### Task 4: Cámaras, estado, fatiga y pantallas (acciones directas)

**Files:**
- Modify: `app/jarvis/acciones.py`, `app/jarvis/interprete.py`, `app/jarvis/normalizador.py`, `tests/jarvis/entorno_falso.py`, `scripts/evaluar_asistente.py` (su entorno falso), `app/services/asistente_reglas.py` (solo envoltorios públicos)
- Test: `tests/jarvis/test_acciones.py`, `tests/jarvis/test_interprete.py`, `tests/jarvis/test_nucleo.py`, `tests/jarvis/test_normalizador.py`, `tests/services/test_asistente_reglas_publicas.py`

**Interfaces:**
- Consumes: `Intencion.ranuras`, `interpretar(..., ahora)` (Tarea 3); `asistente_reglas._minutos_atras`, `_tipos_mencionados`, `zonas_mencionadas`.
- Produces: en `asistente_reglas` los envoltorios públicos `ventana_minutos(plano, ahora) -> (minutos|None, soportado)` y `tipos_mencionados(plano) -> list` (sin cambiar los privados); métodos de `Entorno`: `reconectar(zona) -> str`, `confirmar_fatiga() -> str`, `estado_camaras() -> str`, `estado_turno() -> str`, `abrir_pantalla(pantalla: str, filtros: dict) -> str`; en `REGISTRO`: `reconectar` (CAMARA, ranura `zona`), `fatiga_ok` (CAMARA), `estado_camaras` (LEER), `estado_turno` (LEER), `abrir_pantalla` (MOSTRAR, ranura `pantalla`); lema nuevo `reconectar` (reconecta, reconecte). Intenciones (`Intencion.accion` / `ranuras`):

| Frase (ejemplos) | accion | ranuras |
|---|---|---|
| "reconecta la cámara del patio" | `reconectar` | zona (en `Intencion.zona`, exige cámara) |
| "sigo atento", "estoy atento", "sigo aquí" (la frase **entera**, ≤ 3 palabras tras quitar cortesías) | `fatiga_ok` | — |
| "¿qué cámaras están caídas?", "¿hay cámaras sin señal?", "cámaras desconectadas" | `estado_camaras` | — |
| "¿cuánto llevo de turno?", "¿cuánto tiempo llevo de turno?" | `estado_turno` | — |
| "abre incidencias", "ve a evidencias", "abre la pantalla de reportes", "abre las incidencias del patio sin atender", "abre incidencias de sabotaje de la última hora" | `abrir_pantalla` | `{"pantalla": "incidencias"|"evidencias"|"turnos"|"reportes"|"camaras"|"telegram", "filtros": {...}}` con `zona`, `tipo`, `solo_sin_atender`, `minutos` solo si se dijeron |
| "muéstrame la última evidencia del patio", "muéstrame la última incidencia sin atender" | `abrir_pantalla` | como arriba más `filtros["seleccionar"] = "ultima"` |

  `filtros["zona"]` y `["tipo"]` usan los nombres canónicos (`"Patio"`, `"Sabotaje"`); las evidencias y los turnos no admiten tipo ni "sin atender" (esos filtros se ignoran **y** la frase con tipo para evidencias va a datos, como hoy).

- [ ] **Step 1: tests (rojo).**
  - `test_interprete`: la tabla de arriba, una fila por frase, con las ranuras exactas; **no** intenciones nuevas para: "¿qué pasó con las cámaras?", "muéstrame las incidencias del patio" y "muéstrame las fotos del ingreso" (siguen `datos`, **D4**), "no sigo atento", "sigo atento al patio" (cuatro palabras: no es la frase), "abre incidencias de ayer" (tiempo no soportado → `datos`, **D7**), "abre las incidencias de la cocina" (zona desconocida → `datos`), "abre incidencias y evidencias" (dos pantallas → `datos`), "reconecta la cámara" (sin zona → `faltante` zona), "reconecta el patio y el ingreso" (dos zonas → faltante zona).
  - `test_nucleo`: `texto(j, "abre incidencias del patio sin atender")` → `ejecutado` y el entorno recibe `("abrir_pantalla", "incidencias", {"zona": "Patio", "solo_sin_atender": True})`; "reconecta la cámara del patio" → `("reconectar", "Patio")` directo; "sigo atento" → `("confirmar_fatiga",)`; "¿qué cámaras están caídas?" → `("estado_camaras",)` y el texto del falso llega a `texto_pantalla`.
  - **Review Focus 2 (núcleo):** con una confirmación pendiente (`proponer` de una captura), `texto(j, "sigo atento")` → `ejecutado` de `fatiga_ok` y la **pendiente sigue viva**; y `texto(j, "sí")`/`voz(j, "jarvis sí")` con una solicitud de fatiga activa **no** llama a `confirmar_fatiga` (el entorno solo ve `confirmar_fatiga` por la frase propia).
  - normalizador: `normalizar("reconecta la cámara del patio")` empieza por `reconectar`; y el test de recorrido de prohibidas de 1C sigue verde.
  - `test_asistente_reglas_publicas`: `ventana_minutos("ultima hora", AHORA) == (60, True)`, `("hace tres dias", …) == (None, False)`, `tipos_mencionados("sabotajes y panicos") == ["Sabotaje", "Panico"]`.
- [ ] **Step 2: correr** esos archivos → Expected: FAIL.
- [ ] **Step 3: implementar.** Las reglas de pantallas viven antes de la regla "mostrar + datos" **solo** para cabeza `abrir`, `ver`/`ir` seguidos de `a`, o "pantalla de"; la excepción "muéstrame la última evidencia/incidencia" exige `ultima|ultimo` justo antes de `evidencia|foto|incidencia|alerta`. Completar `EntornoFalso` y el entorno del evaluador con los métodos nuevos (el falso registra `("abrir_pantalla", pantalla, filtros)`, `("reconectar", zona)`, `("confirmar_fatiga",)`, `("estado_camaras",)`, `("estado_turno",)`).
- [ ] **Step 4: correr** `pytest tests/jarvis tests/scripts tests/services -q -p no:cacheprovider` y la suite → Expected: PASS, **cero ejecuciones erróneas** en la regresión conversacional.
- [ ] **Step 5: commit** `git add app/jarvis app/services/asistente_reglas.py scripts/evaluar_asistente.py tests/jarvis tests/services/test_asistente_reglas_publicas.py` (rutas realmente tocadas, una a una) — `feat: Jarvis reconecta camaras, confirma fatiga, informa estado y abre pantallas con filtros`.

---

### Task 5: Registros — turnos, verificar evidencia y atender incidencias

**Files:**
- Modify: `app/jarvis/acciones.py`, `app/jarvis/interprete.py`, `tests/jarvis/entorno_falso.py`, `scripts/evaluar_asistente.py` (su entorno falso)
- Test: `tests/jarvis/test_acciones.py`, `tests/jarvis/test_interprete.py`, `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Consumes: `Accion.preparar`, `Intencion.ranuras`, salida `(texto, sensible)` (Tarea 3); `Entorno.estado_turno` (Tarea 4).
- Produces: métodos de `Entorno`: `abrir_turno() -> str`, `cerrar_turno() -> str`, `verificar_evidencia(numero: int) -> tuple` (`(texto, sensible)`), `incidencias_atendibles(filtros: dict) -> list` (filas con `IdIncidencia`, `Zona`, `Tipo`, `FechaHora`; **nunca** Pánico/Amenaza ni atendidas), `atender_incidencias(ids: list) -> str`; en `REGISTRO`: `turno_abrir` y `turno_cerrar` (ESCRIBIR_ALTO, sin ranuras; describir "Abrir turno" / "Cerrar turno"), `verificar_evidencia` (LEER, ranura `numero`), `atender_incidencias` (ESCRIBIR_ALTO, con `preparar`). `preparar` de `atender_incidencias`: llama a `incidencias_atendibles(filtros)`; sin filas → el str de **D3**; más de 50 → `"Son N incidencias; filtra por zona o tipo para atender hasta 50 a la vez."`; si no, devuelve `{"filtros": ..., "ids": [...], "descripcion": "Atender N incidencia(s) sin atender{ de <Zona>}{ (Sabotaje: 2, Fatiga: 1)}"}` (los tipos listados son siempre atendibles por voz). Reglas de prohibición nuevas en `_REGLAS_PROHIBIDAS`: verbos {atender, marcar, cerrar, resolver, descartar} × objetos {panico, panicos, amenaza, amenazas}. Intenciones:

| Frase | accion | ranuras / nota |
|---|---|---|
| "abre el turno", "inicia mi turno" | `turno_abrir` | solo con "turno" en **singular** |
| "cierra el turno", "termina mi turno" | `turno_cerrar` | idem |
| "¿la evidencia 5 fue alterada?", "verifica la evidencia 5", "¿está íntegra la evidencia 12?" | `verificar_evidencia` | `{"numero": 5}` (solo dígitos, **D5**); sin número → faltante `numero` |
| "atiende todas", "atiende las incidencias del patio", "atiende las de sabotaje", "marca como atendidas las del ingreso", "atiende la última del patio" | `atender_incidencias` | `{"filtros": {"zona"?, "tipo"?, "minutos"?, "alcance": "todas"\|"ultima"}}` |
| "atiende la incidencia", "marca esa como atendida", "atiende las incidencias" (sin "todas" ni filtro) | — | faltante `referencia` |
| "atiende la de pánico", "atiende todas las amenazas", "marca el pánico como atendido" | — | `prohibida` ("Eso se hace a mano en pantalla.") |

- [ ] **Step 1: tests (rojo).**
  - `test_interprete`: la tabla (una fila por frase); `"abre turnos"` y `"abre la pantalla de turnos"` siguen siendo `abrir_pantalla` (Tarea 4) y **no** `turno_abrir`; "¿cuántos turnos hay?" y "¿quién cerró el turno?" siguen `datos`; "atiende todas excepto las de pánico" → `prohibida` (conservador, **ledger**).
  - `test_acciones`: riesgos (`turno_abrir`/`turno_cerrar`/`atender_incidencias` = `ESCRIBIR_ALTO`; `verificar_evidencia` = `LEER`) y `describir`; `preparar` con un entorno falso que devuelve 3 filas (2 Sabotaje, 1 Fatiga) → descripción exacta `"Atender 3 incidencias sin atender de Patio (Sabotaje: 2, Fatiga: 1)"` con `ids` en orden; con 0 filas y con 51 filas los dos textos exactos; **Review Focus 1:** un entorno falso **malicioso** que devuelve una fila `Tipo="Panico"` → `preparar` la **descarta** (defensa en profundidad) y, si era la única, responde el texto de D3.
  - `test_nucleo` (con `EntornoFalso` ampliado: `incidencias_atendibles` configurable, `atender_incidencias` registra `("atender", ids)`): "atiende las incidencias del patio" → `pendiente` con la descripción y `entorno.llamadas` **sin** `("atender", …)`; `texto(j, "sí")` → `confirmada` y `("atender", [ids])`; "abre el turno"/"cierra el turno" → `pendiente` y solo al confirmar `("abrir_turno",)`/`("cerrar_turno",)`; por voz con la palabra solo en la hipótesis secundaria → `ignorado` y sin pendiente; `["jarvis, atiende todas", "jarvis sí"]` → **no** confirma (la principal no es respuesta corta, 1C) pero sí propone si la principal es la orden; "atiende todas" sin nada atendible → `sin_efecto` con el texto de D3, **sin** pendiente y sin auditoría; con atendibles **o** con solo Pánico en la BD el texto de `sin_efecto` es **idéntico** (Review Focus 1, vía el entorno falso). "verifica la evidencia 5" → `ejecutado` con el texto del falso y `sensible=True` cuando el falso devuelve `(texto, True)`.
  - la propiedad de 1C `test_ningun_par_prohibido_deja_de_serlo_tras_normalizar` y la regresión conversacional siguen verdes.
- [ ] **Step 2: correr** `pytest tests/jarvis -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** El filtro defensivo de `preparar` descarta filas con `Tipo` ∈ {Panico, Amenaza} sin distinguir mayúsculas ni tildes.
- [ ] **Step 4: correr** `pytest tests/jarvis tests/scripts -q -p no:cacheprovider` y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis scripts/evaluar_asistente.py tests/jarvis` (rutas tocadas, una a una) — `feat: Jarvis atiende incidencias (sin Panico/Amenaza), abre y cierra turno y verifica evidencias, siempre con confirmacion`.

---

### Task 6: Adaptador y piezas del controlador

**Files:**
- Modify: `app/controllers/entorno_monitoreo.py`, `app/controllers/monitoreo_controller.py`, `app/services/fatiga_service.py`, `conftest.py`
- Test: `tests/controllers/test_entorno_monitoreo.py` (ampliar), `tests/controllers/test_monitoreo_controller_estado.py`, `tests/services/test_fatiga_service.py` (nuevo), `tests/controllers/test_monitoreo_controller_jarvis.py` (ampliar)

**Interfaces:**
- Consumes: todos los métodos nuevos de `Entorno` (Tareas 4–5); `IncidenciaController.aplicar_filtros`, `EvidenciaController.aplicar_filtros` (Tarea 2); `incidencia_model.listar`/`atender_varias`, `evidencia_model.obtener`, `hash_service.verificar_archivo` (Tarea 1); `es_sensible` (1A).
- Produces: `AuditorFatiga.solicitud_activa` (propiedad: hay una solicitud esperando respuesta = `_timer_tolerancia.isActive()`); `MonitoreoController.estado_por_zona: dict` (se actualiza en `_on_estado`; `"conectada" | "sin_senal" | "sabotaje"`) y `reconectar_camara(zona) -> bool`; parámetros solo por nombre nuevos de `MonitoreoController.__init__`: `navegador=None` (objeto con `abrir(pantalla, filtros) -> str`) y `turnos=None` (el `TurnoController`: `abrir()`, `cerrar()`, `id_turno_actual`, `fecha_inicio_actual`); `EntornoMonitoreo(controlador, ir_a_dashboard=…, navegador=None, turnos=None, ahora=datetime.now)` implementando **todo** `Entorno`; `_mostrar_resultado` dice `MENSAJE_SENSIBLE_VOZ` cuando `resultado.sensible`. Textos exactos del adaptador: `reconectar` → "Reconexión solicitada para Patio" (o "No hay cámara activa en Patio"); `confirmar_fatiga` → "Gracias, confirmado." si había solicitud, si no "No hay ninguna solicitud de atención pendiente."; `estado_camaras` → "Cámaras caídas: Patio, Pasillo." / "Todas las cámaras están conectadas." / añade " Posible sabotaje en: Ingreso." / "Conectando: …" si una zona aún no reportó estado; `estado_turno` → "Llevas 1 h 23 min de turno." (o "Llevas 5 min de turno.") / "No hay un turno abierto."; `abrir_turno` → "Turno abierto." / "Ya hay un turno abierto." (sin llamar a `turnos.abrir`); `cerrar_turno` → "Turno cerrado." / "No hay un turno abierto."; `abrir_pantalla` → `navegador.abrir(...)` o "No puedo abrir pantallas aquí." si no hay navegador; `incidencias_atendibles(filtros)` → `incidencia_model.listar(atendida=False, excluir_tipos=("Panico","Amenaza"), zona=, tipo=, desde=)` (con `alcance == "ultima"` solo la primera fila); `atender_incidencias(ids)` → `incidencia_model.atender_varias(ids)` y el texto `"Atendí N incidencia(s)."`, o `"Atendí N de M: las demás ya estaban atendidas."` si N < M, o el texto de D3 si N == 0; `verificar_evidencia(n)` → los cuatro textos de abajo y `sensible = es_sensible("listar_evidencias", [fila])`.

  Textos de `verificar_evidencia`: "No existe la evidencia N." · "La evidencia N está íntegra: la firma SHA-256 coincide." · "ATENCIÓN: la evidencia N fue alterada o reemplazada: la firma SHA-256 no coincide." · "No encuentro el archivo de la evidencia N; no puedo verificarla." (y `ilegible` → "No pude leer el archivo de la evidencia N.").

- [ ] **Step 1: tests (rojo)** con modelos y `verificar_archivo` reemplazados por registradores y un `NavegadorFalso`/`TurnosFalso` en `conftest.py` (con `abrir`/`cerrar` que cuentan y `id_turno_actual`/`fecha_inicio_actual` editables):
  - cada método del adaptador con sus textos exactos y efectos: `reconectar("Patio")` llama a `forzar_reconexion` del hilo (un `CamaraFalsa` con ese método) o dice que no hay cámara; `confirmar_fatiga` **solo** llama a `fatiga.confirmar()` con `fatiga.solicitud_activa` (monkeypatchear la propiedad); `estado_camaras` con `estado_por_zona = {"Patio": "sin_senal", "Ingreso": "sabotaje", "Pasillo": "conectada"}`; `estado_turno` con un `ahora` fijo y `fecha_inicio_actual` 83 min antes; turnos abrir/cerrar con y sin turno vigente; `abrir_pantalla` delega y devuelve el texto del navegador; sin navegador el texto de respaldo.
  - **Review Focus 1:** `incidencias_atendibles` llama al modelo con `excluir_tipos=("Panico","Amenaza")` y `atendida=False`; si el modelo (falso) devolviera una fila `Panico`, el adaptador **la descarta**; `atender_incidencias([1,2,3])` con el modelo devolviendo `[1,2]` → "Atendí 2 de 3: las demás ya estaban atendidas."; con `[]` → el texto de D3; `atender_incidencias([])` no llama al modelo.
  - `verificar_evidencia`: los cinco resultados (`obtener` → `None`, integra, alterada, no_encontrado, ilegible) y `sensible=True` si `RutaArchivo` termina en `panico_x.jpg` o `amenaza_x.jpg`, `False` con `manual_x.jpg`.
  - `fatiga_service`: `solicitud_activa` es `False` al crear, `True` tras `_solicitar()` y `False` tras `confirmar()` o `_marcar_fatiga()`.
  - controlador: `_on_estado("Patio", "sin_senal")` actualiza `estado_por_zona`; **un `Resultado` con `sensible=True` solo dice `MENSAJE_SENSIBLE_VOZ`** (en `test_monitoreo_controller_jarvis`, con un ejecutor falso que devuelve `("Hubo…", True)`) y la pantalla/auditoría llevan el texto completo.
- [ ] **Step 2: correr** esos archivos → Expected: FAIL.
- [ ] **Step 3: implementar.** `fatiga_service` y `estado_por_zona` son cambios mínimos; el adaptador solo traduce; `EntornoMonitoreo.verificar_evidencia` es la **única** lectura de modelo directa permitida (solo lectura, sin efectos).
- [ ] **Step 4: correr** `pytest tests/controllers tests/services -q -p no:cacheprovider` y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers/entorno_monitoreo.py app/controllers/monitoreo_controller.py app/services/fatiga_service.py conftest.py tests/controllers tests/services/test_fatiga_service.py` (rutas tocadas, una a una) — `feat: adaptador con estado, fatiga, turnos, atender, verificar y pantallas; la voz respeta lo sensible`.

---

### Task 7: Armado, integración real y propiedades de seguridad

**Files:**
- Modify: `app/controllers/app_controller.py`
- Create: `tests/controllers/test_app_cableado_fase2.py`, `tests/jarvis/test_propiedades_seguridad.py`
- Modify: `scripts/data/preguntas_conversacional.json` y `tests/jarvis/test_regresion_conversacional.py` (frases nuevas)

**Interfaces:**
- Produces: `crear_controlador_de_monitoreo(main_window, usuario, camaras, obtener_turno_actual, navegador=None, turnos=None)`; clase `NavegadorDeApp` en `app_controller.py` (`__init__(main_window, incidencia_controller, evidencia_controller)`, `abrir(pantalla, filtros) -> str`: valida la pantalla, aplica filtros a Incidencias/Evidencias con `aplicar_filtros`, llama `main_window.mostrar_seccion(pantalla)` y devuelve `"Abriendo Incidencias (N)."`/`"Abriendo Evidencias (N)."`/`"Abriendo Turnos."`…; una pantalla desconocida devuelve "No conozco esa pantalla."); `AppController` crea el `NavegadorDeApp` con sus controladores y pasa `turnos=self.turno_controller`.

- [ ] **Step 1: tests (rojo).**
  - **Integración con la ventana real** (`MainWindow` real; `zona_model.listar`, `incidencia_model`, `evidencia_model`, `turno_model` y los hilos reemplazados por falsos, como en `test_app_cableado_jarvis.py` de 1C; los controladores de incidencia, evidencia y turno **reales** sobre esos falsos): (a) `abre incidencias del patio sin atender` → `stack.currentWidget() is incidencias_view`, la vista queda con `filtros()` exactos, el modelo falso fue llamado con `zona="Patio", atendida=False` y la bitácora dice "Abriendo Incidencias"; (b) `muéstrame la última evidencia del patio` → pantalla de Evidencias con la fila 0 seleccionada; (c) `atiende las incidencias del patio` → tarjeta visible con la descripción y **ningún** `atender_varias` aún; `btn_aceptar.click()` → `atender_varias` llamado **solo** con los ids propuestos, tarjeta oculta, auditoría `("boton","boton")`; (d) con una fila `Panico` en el modelo falso **no aparece** en la descripción ni en los ids y la bitácora no la nombra; (e) `cierra el turno` → tarjeta, `sí` escrito → el `TurnoController` real cierra (el modelo falso recibe `cerrar`) y se pide el resumen; (f) `sigo atento` sin solicitud → texto "No hay ninguna solicitud…" y `fatiga` intacta; con `fatiga._solicitar()` previo → confirma y `solicitud_activa` pasa a `False`; con una confirmación pendiente viva, "sigo atento" no la resuelve; (g) `verifica la evidencia 5` con archivo real en `tmp_path` íntegro y luego modificado → "íntegra" / "ATENCIÓN…"; con nombre `panico_…` la voz (con `voz` por hipótesis) solo dice `MENSAJE_SENSIBLE_VOZ`; (h) `detener()` no lanza.
  - **Propiedades de seguridad (spec 9), `test_propiedades_seguridad.py`:** (1) para **cada** acción del `REGISTRO` con riesgo `ESCRIBIR_ALTO`/`EXTERNO`, una frase representativa (lista explícita junto al test **y** una comprobación de que cubre todas las del registro: si alguien agrega una acción de ese riesgo sin frase, el test falla) pasa por `Jarvis.procesar` con un `EntornoFalso` y **ningún** ejecutor del entorno se llama antes de la confirmación (por texto, por voz principal; y por hipótesis secundaria nada se propone); (2) ninguna frase de una lista de órdenes prohibidas (pánico, eliminar evidencias, quitar cámaras, Telegram, gesto, usuarios, atender Pánico/Amenaza en todas sus variantes: "atiende la de pánico", "marca el pánico como atendido", "cierra la amenaza", "atiende todas las amenazas") llama a **ningún** método del entorno ni crea pendiente; (3) ninguna acción nueva puede ejecutarse con la palabra de activación solo en una hipótesis secundaria si su riesgo es ESCRIBIR_*; (4) para todas las acciones LEER/MOSTRAR/CÁMARA un `"jarvis sí"` o `"sí"` con una pendiente viva no las ejecuta.
  - regresión conversacional: agregar al JSON **≥ 12 frases** nuevas etiquetadas (comandos de registros/estado/pantallas con su acción esperada, más 5 frases que **no** deben ejecutarlas —"muéstrame las incidencias del patio", "¿cuántas incidencias se atendieron hoy?", "¿quién cerró el turno ayer?", "atiende esa", "abre el turno de ayer"—); el test exige **cero ejecuciones erróneas** y ≥ 90 % de los comandos nuevos correctos (anotar el resultado exacto en el ledger).
- [ ] **Step 2: correr** esos archivos → Expected: FAIL.
- [ ] **Step 3: implementar** `NavegadorDeApp` y el armado; ajustar `evaluar_conversacional` solo si las frases nuevas exigen una acción esperada que su tabla no conoce (completar la tabla, no relajar el criterio).
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers/app_controller.py tests/controllers/test_app_cableado_fase2.py tests/jarvis/test_propiedades_seguridad.py scripts/data/preguntas_conversacional.json tests/jarvis/test_regresion_conversacional.py` (más lo que realmente se toque, una ruta a la vez) — `feat: Fase 2 cableada en la aplicacion (navegador de pantallas, turnos) y propiedades de seguridad`.

---

### Task 8: Manual, README y lista de prueba manual

**Files:**
- Modify: `app/views/dashboard_view.py` (`MANUAL_COMANDOS_HTML`), `README.md` (sección 5c y tabla de la sección 5)
- Create: `docs/resultados/prueba_manual_jarvis_fase2.md`
- Test: `tests/views/test_manual_jarvis.py` (ampliar)

**Interfaces:** ninguna nueva.

- [ ] **Step 1: tests (rojo).** El manual y la sección 5c del README mencionan: "abre incidencias", "sin atender", "atiende", "sigo atento", "cierra el turno", "verifica la evidencia", "cámaras caídas", "reconecta", y la **limitación explícita** de que Pánico y Amenaza se atienden a mano; y **cada frase de ejemplo del README de esta fase** se interpreta con el intérprete real a la acción esperada (patrón de 1C: lista en el test + `interpretar`).
- [ ] **Step 2: correr** `pytest tests/views/test_manual_jarvis.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: redactar** el manual y el README (qué se puede pedir, cómo se confirma, qué queda a mano, el tope de 50, que "muéstrame las incidencias" es pregunta y "abre incidencias" abre la pantalla, que la fatiga solo se confirma con "sigo atento"). `prueba_manual_jarvis_fase2.md`: casillas para el usuario con su equipo (abrir cada pantalla con filtros; atender con tarjeta por voz, texto y botón; comprobar que una incidencia de pánico **no** se atiende ni aparece; abrir y cerrar turno y ver el resumen; "sigo atento" con y sin solicitud; estado de cámaras desconectando una; reconectar; verificar una evidencia y luego alterar el archivo y repetir; evidencia de pánico verificada por voz → voz neutra) y qué anotar si falla.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/views/dashboard_view.py README.md docs/resultados/prueba_manual_jarvis_fase2.md tests/views/test_manual_jarvis.py` — `docs: manual, README y prueba manual de la Fase 2 de Jarvis`.

---

## Verificación manual pendiente (no automatizable aquí)

El audio real, el micrófono, SQL Server, Ollama y cómo se ven las pantallas filtradas no se prueban en `pytest`. Al cerrar el plan el usuario recorre `docs/resultados/prueba_manual_jarvis_fase2.md` (y, si no lo hizo, `prueba_manual_jarvis_1c.md`); lo que falle se anota allí y se corrige antes de la Fase 3.
