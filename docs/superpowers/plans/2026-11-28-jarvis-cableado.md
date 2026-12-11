# Jarvis — cableado en la aplicación (Fase 1C) Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el programa real use a Jarvis: el controlador de monitoreo despacha toda frase (escrita o hablada) por `Jarvis.procesar`, las respuestas se dicen por el gestor de voz, la confirmación se ve en una tarjeta global con cuenta regresiva y botones, el reconocimiento entrega hipótesis, la palabra de activación se calibra con un botón y el manual describe cómo hablarle.

**Architecture:** Un adaptador `EntornoMonitoreo` implementa el protocolo `Entorno` del núcleo llamando al controlador existente (hereda sus reglas). El controlador deja de tener su propio enrutamiento: construye una `Entrada`, llama a `Jarvis.procesar` y aplica el `Resultado` (pantalla, voz, auditoría, tarjeta). Todo lo nuevo recibe sus dependencias por parámetro (gestor de voz, tarjeta, reloj, ruta de alias) para probarse sin audio, red ni BD. Como el catálogo de la Fase 1 no tenía todavía ninguna acción que pida confirmación, se añade **apagar/activar la detección de amenazas** como primer cliente real del camino confirmar-por-voz/botón/vencer.

**Tech Stack:** Python 3.12, PyQt6 6.12.1, pytest, pyttsx3, SpeechRecognition.

**Spec:** `docs/specs/2026-11-27-jarvis-habla-natural-design.md` (secciones 5.1–5.5, 6, 8 y 13). Planes previos, ya en `master`: `docs/superpowers/plans/2026-11-27-jarvis-nucleo.md` (1A) y `docs/superpowers/plans/2026-11-28-jarvis-voz-y-auditoria.md` (1B). Rama de trabajo: `jarvis-cableado`.

**Serie.** 1A núcleo (hecho) → 1B soporte (hecho) → **1C cableado (este)** → Fase 2 (navegar, atender incidencias, turnos, fatiga "sigo atento", estado, reconectar, verificar integridad) → Fase 3 (contexto, aclaraciones, sugerencias, prueba con audio) → Tanda 2.

## Global Constraints

- **Un solo punto de despacho** (5.1/6.4): ninguna frase llega a un ejecutor sin pasar por `Jarvis.procesar`; el controlador **no** interpreta texto. Se retiran `_procesar_comando_manual`→`interpretar_comando`, `_derivar_al_asistente`, `_ejecutar_comando` y `_on_comando_voz_reconocido`.
- **Confirmación** (5.3): una sola pendiente, 15 s, **nunca se ejecuta al vencer**; se resuelve por voz ("jarvis, sí"), por texto escrito o por botón; un "sí/no" sin pendiente se ignora. La **tarjeta es visible desde cualquier pantalla** (cabecera de la ventana principal) con cuenta regresiva.
- **Voz de entrada** (5.5): la voz exige la palabra de activación; el micrófono se ignora mientras Jarvis habla y hasta 0,7 s después (`GestorDeVoz.hablo_desde`); la interfaz muestra **"Escuché: …"**.
- **Voz de salida** (5.5, 6.2): todo lo que Jarvis dice pasa por `GestorDeVoz`; lo sensible se dice como `MENSAJE_SENSIBLE_VOZ` ("La información está en pantalla."). Las órdenes escritas no se dicen en voz alta (como hoy); las habladas y las preguntas al asistente sí.
- **Auditoría** (6.5): cada acción ejecutada, confirmada, cancelada, vencida, prohibida o fallida queda en `ComandosVoz` con `origen` ∈ `voz|texto|boton` y `confirmada_por` ∈ `voz|texto|boton|directa`. Un fallo de la BD al auditar **no** aborta el slot.
- **Detección de amenazas** (5.2): activar = CÁMARA (directo); **apagar = ESCRIBIR_ALTO (siempre confirmación)**. La detección de **gesto** (pánico silencioso) sigue PROHIBIDA y no puede volverse alcanzable al añadir verbos nuevos.
- **Calibración** (5.5): 5 repeticiones, alias en ≥ 2; guardado atómico en `jarvis_config.json`; durante la calibración **ninguna frase se ejecuta**.
- **Qt:** la aridad de una señal debe coincidir con sus conexiones y con los fakes de `conftest.py`; una excepción no atrapada en un slot o hilo aborta el proceso. Los tests no usan micrófono, altavoz, red ni BD; los que crean widgets corren con la `QApplication` de `conftest.py`.
- Convenciones del repo: identificadores en español sin tildes; tests en `tests/<área>/` sin `__init__.py` y con nombres de archivo únicos; `git add` por ruta explícita (nunca `-A`/`docs`); commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Tests: `venv/Scripts/python.exe -m pytest <ruta> -q -p no:cacheprovider`. **Heredocs de Bash:** no llevar barras invertidas; para parches con ellas usar la herramienta Write. Nunca dejar un `python -` sin script.

## Decisiones del plan (el diseñador, no el usuario; su costo si están mal)

| # | Decisión | Costo si está mal |
|---|---|---|
| D1 | Se incluye **apagar/activar la detección de amenazas** (adelantada de la Fase 2) porque es la única acción de alto impacto sin dependencias nuevas y deja la confirmación probada de punta a punta. | Si no se quería adelantar: se quitan 2 entradas del registro y la Tarea 2; la tarjeta queda sin cliente hasta la Fase 2. |
| D2 | Confirmación por voz con varias hipótesis (Tarea 1): entre las hipótesis que traen la palabra, **cualquier "no" cancela**; un "sí" acepta solo si la hipótesis **principal** trae la palabra. | Un "no" mal oído como "sí" en una alternativa cancela de más (el lado seguro); se puede repetir. |
| D3 | La calibración **reemplaza** los alias guardados solo si encuentra alguno nuevo; si no encuentra, conserva los anteriores. Para borrarlos: borrar `jarvis_config.json`. | Un alias viejo malo podría quedarse hasta borrar el archivo. |
| D4 | Las órdenes **escritas** no se dicen en voz alta; las habladas y las respuestas del asistente sí (comportamiento actual). | Quien escribe y espera voz tendría que pedirla; se cambia en una línea. |
| D5 | Casilla "Silenciar la voz de Jarvis" como sustituto de la orden "silencio" (que es de la Fase 3). | Ninguno relevante. |
| D6 | `interpretar_comando` (voice_service) y `debe_derivarse_al_asistente` **se quedan** (las usan tests y el evaluador antiguos) pero ya no se llaman desde la app; se retiran `hablar()` y la señal `comando_reconocido`. | Código muerto menor; se borra cuando el evaluador migre. |

## Review Focus

1. **Confirmar por voz:** hipótesis `["jarvis y", "jarvis sí"]` confirma; `["no", "jarvis sí"]` (principal sin palabra) **no**; `["jarvis no", "jarvis sí"]` cancela; una pendiente vencida no se ejecuta ni con un "sí" tardío (Tareas 1 y 7).
2. **Nada de alto impacto sin confirmación:** "apaga la detección de amenazas" jamás apaga directo, ni desde una hipótesis secundaria, ni por el botón de otra pendiente ya resuelta; y los verbos nuevos del normalizador no dejan pasar "enciende el pánico" / "apaga el gesto" (Tareas 2 y 7).
3. **Lo sensible no se dice:** ninguna respuesta del asistente ni resumen con Pánico/Amenaza llega a `GestorDeVoz` con su texto; y Jarvis no se escucha a sí mismo (`esta_hablando` y `hablo_desde` cableados al hilo de voz) (Tareas 6 y 8).
4. **Nada aborta la app:** un ejecutor que lanza, una BD de auditoría caída, una tarjeta o un temporizador tras `detener()`, y un archivo de alias ilegible dan un mensaje en pantalla, no una excepción en un slot (Tareas 6, 7 y 9).
5. **Calibración sin efectos:** durante la calibración ninguna frase (ni "jarvis, acerca el patio") se ejecuta; sin micrófono no arranca; un archivo no escribible no borra los alias vivos; y el apagado deja los temporizadores detenidos (Tarea 9).

---

### Task 1: Confirmar por voz con varias hipótesis y exponer la pendiente

**Files:**
- Modify: `app/jarvis/nucleo.py`
- Test: `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Consumes: `Jarvis._procesar`, `elegir_hipotesis`, `clasificar_respuesta` (1A).
- Produces: `Jarvis.pendiente() -> Optional[Pendiente]` (la viva o `None`; la usa la tarjeta). En `_procesar`, con **voz y pendiente viva**: sean H₁…Hₙ las hipótesis que contienen la palabra de activación y `c(Hᵢ) = clasificar_respuesta(normalizar(quitar_palabra(Hᵢ)))`; **si algún `c` es `cancelar` → cancelar**; si no, y la hipótesis **principal** (la primera de `entrada.hipotesis`) contiene la palabra y algún `c` es `aceptar` → aceptar con origen voz; si no, el flujo normal de hoy. Texto escrito y sin pendiente: sin cambios.

- [ ] **Step 1: tests (rojo)** en `test_nucleo.py`, con una pendiente creada por `jarvis.proponer((("vista_general", {}),), "alto_impacto", "Mostrar la vista general")` y la función `voz(j, frase, *alternativas)` ya existente:
  - `voz(j, "jarvis y", "jarvis sí")` → `tipo == "confirmada"`, `confirmada_por == "voz"`, `entorno.llamadas == [("vista_general",)]`. **Es el caso medido con Google real** (primera "jarvis y", segunda "jarvis sí").
  - `voz(j, "no", "jarvis sí")` → `ignorado`; la pendiente sigue (`jarvis.pendiente()` no es `None`); el entorno intacto.
  - `voz(j, "jarvis no", "jarvis sí")` y `voz(j, "jarvis sí", "jarvis no")` → `cancelada`; entorno intacto; `pendiente()` es `None`.
  - `voz(j, "no", "jarvis no")` → `cancelada` (cancelar es el lado seguro aunque la principal no traiga la palabra).
  - `voz(j, "jarvis y", "jarvis")` → no confirma ni cancela; la pendiente sigue.
  - sin pendiente: `voz(j, "jarvis y", "jarvis sí")` → `ignorado` (un "sí" sin pendiente no significa nada) y el entorno intacto.
  - `texto(j, "sí")` con pendiente sigue confirmando con `confirmada_por == "texto"`.
  - `pendiente()` devuelve la `Pendiente` tras `proponer`, `None` tras aceptar, cancelar o vencer (con el `Reloj` falso avanzado 15 s).
- [ ] **Step 2: correr** `pytest tests/jarvis/test_nucleo.py -q -p no:cacheprovider` → Expected: FAIL (`pendiente` no existe; el primer caso no confirma).
- [ ] **Step 3: implementar** `Jarvis.pendiente()` (delegando en el gestor, con la misma protección de excepciones que `revisar_vencimiento`) y un método privado que aplique la regla anterior al comienzo de la rama de voz de `_procesar`.
- [ ] **Step 4: correr** `pytest tests/jarvis -q -p no:cacheprovider` y la suite completa → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/nucleo.py tests/jarvis/test_nucleo.py` — `feat: confirmar por voz con varias hipotesis (cancelar gana) y exponer la pendiente`.

---

### Task 2: Activar y apagar la detección de amenazas (primer uso real de la confirmación)

**Files:**
- Modify: `app/jarvis/normalizador.py`, `app/jarvis/acciones.py`, `app/jarvis/interprete.py`, `tests/jarvis/entorno_falso.py`, y cualquier otra clase que implemente `Entorno` (buscar con Grep `def capturar(self` y `zonas_con_camara` en `scripts/` y `tests/`)
- Test: `tests/jarvis/test_normalizador.py`, `tests/jarvis/test_acciones.py`, `tests/jarvis/test_interprete.py`, `tests/jarvis/test_nucleo.py`

**Interfaces:**
- Consumes: `REGISTRO`, `Riesgo`, `es_prohibida`, `interpretar`.
- Produces: `Entorno.amenaza(activar: bool) -> str`; `REGISTRO["amenaza_on"]` (`Riesgo.CAMARA`, sin ranuras; describir "Activar la detección de amenazas") y `REGISTRO["amenaza_off"]` (`Riesgo.ESCRIBIR_ALTO`, sin ranuras; describir "Apagar la detección de amenazas"); `Intencion.accion ∈ {"amenaza_on", "amenaza_off"}` sin ranuras faltantes; lemas nuevos en el normalizador: `activar` (activa, active), `desactivar` (desactiva, desactive), `apagar` (apaga, apague), `encender` (enciende, encienda), `prender` (prende, prenda).

- [ ] **Step 1: tests (rojo).**
  - `test_normalizador`: `normalizar("apaga la detección")` empieza por `apagar`; igual para las otras 4 familias y sus formas.
  - **Review Focus 2, test de seguridad (parametrizado):** para cada verbo del grupo {activa, active, activar, enciende, encienda, encender, prende, prenda, prender} y cada objeto de {"el pánico", "la alarma", "el gesto", "los gestos", "las manos"} se espera `es_prohibida(normalizar(f"{verbo} {objeto}")) is True` **cuando el par ya era prohibido antes del cambio** (pánico/alarma con activa/enciende/prende; gesto/manos con activa/enciende/prende/apaga/desactiva) y, en general, que **ningún** par prohibido de `_REGLAS_PROHIBIDAS` deje de serlo tras la lematización: un test recorre cada regla (cada verbo × cada objeto) normalizando `f"{verbo} el {objeto}"` y exige `es_prohibida`. Además `es_prohibida(normalizar("apaga la detección de amenazas"))` y `("activa la detección de amenazas")` son `False`.
  - `test_interprete` (con `ZONAS`): "apaga la detección de amenazas", "desactiva las amenazas", "por favor apaga la detección de amenazas" → `comando`/`amenaza_off`, sin faltantes; "activa la detección de amenazas", "enciende las amenazas" → `amenaza_on`; "¿se apagó la detección de amenazas?", "¿cuántas amenazas hubo hoy?", "apaga la detección" (sin objeto), "apaga el gesto" → **no** son `amenaza_*` (datos o prohibida).
  - `test_acciones`: los dos registros con su `Riesgo`; `describir` con los textos exactos; `amenaza_on.ejecutar(entorno, {})` llama `entorno.amenaza(True)`.
  - `test_nucleo`: "apaga la detección de amenazas" escrito → `pendiente`, `origen "alto_impacto"`, el entorno **sin llamadas**; luego `texto(j, "sí")` → `confirmada` y `entorno.llamadas == [("amenaza", False)]`; por voz con la palabra solo en una hipótesis secundaria (`voz(j, "apaga la detección de amenazas", "jarvis apaga la detección de amenazas")`) → `ignorado` y **sin pendiente**; "activa la detección de amenazas" → `ejecutado` directo con `("amenaza", True)`.
- [ ] **Step 2: correr** esos cuatro archivos → Expected: FAIL.
- [ ] **Step 3: implementar.** En el normalizador agregar los 5 lemas a `_VERBOS`; en `_REGLAS_PROHIBIDAS` añadir `encender` y `prender` (y sus formas ya presentes se conservan) a los conjuntos de verbos de las reglas de pánico/alarma y de gesto, de modo que el test de recorrido pase; en el intérprete, antes de la regla de captura, reconocer cabeza ∈ {activar, encender, prender} → `amenaza_on` y cabeza ∈ {apagar, desactivar} → `amenaza_off` **solo si** el texto contiene `amenaza` o `amenazas`; agregar `amenaza(self, activar)` a `Entorno` y al `EntornoFalso` (devuelve `"Detección de amenazas activada"` / `"Detección de amenazas apagada"` y registra `("amenaza", activar)`).
- [ ] **Step 4: correr** `pytest tests/jarvis tests/scripts -q -p no:cacheprovider` (incluye `test_regresion_conversacional.py`: **cero ejecuciones erróneas** y ≥ 13/14 comandos) y la suite completa → Expected: PASS. Si el evaluador tiene su propio entorno falso, completarlo con `amenaza`.
- [ ] **Step 5: commit** `git add app/jarvis tests/jarvis scripts tests/scripts` (solo las rutas realmente tocadas, listadas una a una) — `feat: activar y apagar la deteccion de amenazas por Jarvis (apagar pide confirmacion)`.

---

### Task 3: Sesión de calibración (pura)

**Files:**
- Modify: `app/jarvis/calibracion.py`
- Test: `tests/jarvis/test_calibracion.py`

**Interfaces:**
- Consumes: `calcular_alias`, `REPETICIONES`, `VARIANTES_BASE`, `contiene_palabra` (importar de `activacion`).
- Produces: `@dataclass(frozen=True) ResultadoCalibracion(alias: list, reconocidas: int, total: int)` con `resumen() -> str`; `class SesionDeCalibracion` con `__init__(self, repeticiones=REPETICIONES)`, `agregar(self, hipotesis: Sequence[str]) -> bool` (devuelve `True` cuando ya están todas; después de completa ignora lo que llegue y sigue devolviendo `True`), propiedad `restantes -> int`, `resultado() -> ResultadoCalibracion`. `reconocidas` = repeticiones en las que alguna hipótesis contiene la palabra **con solo la lista base** (sin alias).

- [ ] **Step 1: tests (rojo).**
  - Con los datos medidos `MEDIDO` (en el archivo): tras 5 `agregar`, `resultado().alias == ["ya hardy"]`, `reconocidas == 2`, `total == 5`; `agregar` devuelve `False` en las 4 primeras y `True` en la 5.ª; `restantes` baja de 5 a 0; una 6.ª llamada no cambia el resultado.
  - `agregar([])` cuenta como una repetición vacía (no reconocida).
  - `resumen()`: con alias → contiene `"ya hardy"` y `"2 de 5"`; sin alias y `reconocidas >= 3` → contiene `"No hacen falta"`; sin alias y `reconocidas < 3` → contiene `"otro micrófono"`.
- [ ] **Step 2: correr** `pytest tests/jarvis/test_calibracion.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** las dos clases; mensajes en español, el de alias nombra los alias separados por coma.
- [ ] **Step 4: correr** el archivo y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/jarvis/calibracion.py tests/jarvis/test_calibracion.py` — `feat: sesion de calibracion de la palabra de activacion`.

---

### Task 4: Adaptador `EntornoMonitoreo` y los métodos del controlador que necesita

**Files:**
- Create: `app/controllers/entorno_monitoreo.py`, `tests/controllers/test_entorno_monitoreo.py`
- Modify: `app/controllers/monitoreo_controller.py`, `app/views/dashboard_view.py` (`set_deteccion_amenaza`), `conftest.py` (`VistaFalsa.set_deteccion_amenaza`), `tests/views/test_dashboard_view_construye.py`

**Interfaces:**
- Consumes: `Entorno` (1A + `amenaza`, Tarea 2); del controlador: `_ajustar_zoom(zona, accion)`, `_mover_camara(zona, direccion)`, `ampliar_zona(zona)`, `hilos_camara`, `dialogos_ampliados`, `_alternar_deteccion_amenaza(activar)`, `detector_amenaza`.
- Produces: `EntornoMonitoreo(controlador, ir_a_dashboard=lambda: None)` implementando todo `Entorno`; en `MonitoreoController`: `capturar_evidencia(zona) -> bool` (`True` si guardó la foto; `False` si no hay cámara, zona o imagen; sigue siendo un slot válido de `capturar_evidencia = pyqtSignal(str)`), `cerrar_ventanas_ampliadas()`, `deteccion_amenaza_activa` (propiedad: `detector_amenaza is not None`), `establecer_deteccion_amenaza(activar) -> None` (llama a `_alternar_deteccion_amenaza` y a `view.set_deteccion_amenaza(activar)`); `DashboardView.set_deteccion_amenaza(activo)` marca la casilla **sin** emitir `deteccion_amenaza_alternada`.

- [ ] **Step 1: tests (rojo)** con `construir_controlador` y `CamaraFalsa`:
  - `zoom("Patio", "zoom_in")` → `factor_zoom["Patio"] == 1.5` y devuelve el texto de `_ajustar_zoom`; `zoom_out` y `zoom_reset` análogos.
  - `mover("Patio", "derecha")` con cámara USB (`TipoConexion` ≠ RTSP en `camaras_por_zona`) → texto "no soporta movimiento PTZ"; sin lanzar hilos.
  - `ampliar("Patio")` → crea `dialogos_ampliados["Patio"]` (monkeypatchear `ZonaAmpliadaDialog` con un falso) y devuelve `"Ampliando Patio"`.
  - `vista_general()` → cierra (`close()`) cada diálogo ampliado, llama a `ir_a_dashboard` una vez y devuelve `"Mostrando la vista general"`; no toca `factor_zoom`.
  - `capturar("Patio")` → `"Evidencia capturada en Patio"` si el controlador guarda, y `"No pude capturar: no hay imagen en Patio"` si no (monkeypatchear `capturar_evidencia` para devolver `True`/`False`); además un test del propio `capturar_evidencia` real: cámara sin imagen (`capturar_snapshot` → `None`, el `CamaraFalsa` actual) → `False`, y con un frame `numpy` y `cv2.imwrite`/`evidencia_model.crear`/`firmar_archivo` monkeypatcheados → `True`.
  - `amenaza(False)` con el detector activo → texto "Detección de amenazas apagada", `detector_amenaza is None`, y `VistaFalsa.set_deteccion_amenaza` llamada con `False`; `amenaza(False)` con el detector ya apagado → "La detección de amenazas ya estaba apagada" sin tocar nada; `amenaza(True)` análogo ("activada" / "ya estaba activa").
  - `zonas_con_camara()` == `list(hilos_camara)`.
  - vista real: `DashboardView([]).set_deteccion_amenaza(False)` deja `chk_amenaza.isChecked() is False` sin emitir la señal (conectar un contador).
- [ ] **Step 2: correr** los dos archivos → Expected: FAIL.
- [ ] **Step 3: implementar.** El adaptador es delgado (cada método llama al controlador y devuelve texto); `capturar_evidencia` devuelve el booleano sin cambiar su efecto; `VistaFalsa.set_deteccion_amenaza` registra las llamadas en una lista.
- [ ] **Step 4: correr** los tests de este task y la suite completa → Expected: PASS (los tests de controlador existentes siguen verdes: nada de ruteo cambia todavía).
- [ ] **Step 5: commit** `git add app/controllers/entorno_monitoreo.py app/controllers/monitoreo_controller.py app/views/dashboard_view.py conftest.py tests/controllers/test_entorno_monitoreo.py tests/views/test_dashboard_view_construye.py` — `feat: adaptador EntornoMonitoreo para Jarvis (zoom, mover, ampliar, vista general real, capturar, amenazas)`.

---

### Task 5: Tarjeta de confirmación en la ventana principal

**Files:**
- Create: `app/views/UI/tarjeta_confirmacion.py`, `tests/views/test_tarjeta_confirmacion.py`
- Modify: `app/views/main_window.py`

**Interfaces:**
- Produces: `TarjetaConfirmacion(QFrame)` con señales `aceptada = pyqtSignal()` y `cancelada = pyqtSignal()`, atributos `lbl_texto`, `btn_aceptar` ("Aceptar"), `btn_cancelar` ("Cancelar"), métodos `mostrar(descripcion: str, segundos: int)`, `actualizar_segundos(segundos: int)`, `ocultar()`; texto `f"{descripcion} — ¿lo hago? ({segundos} s)"`; oculta al crearse. `MainWindow.tarjeta_confirmacion` colocada **encima** del `QStackedWidget` (columna derecha en un `QVBoxLayout`), de modo que no cambia con `mostrar_seccion`.

- [ ] **Step 1: tests (rojo).**
  - oculta al crearse (`isHidden()` es `True`); `mostrar("Apagar la detección de amenazas", 15)` → `isHidden()` es `False` y `lbl_texto.text()` es exactamente `"Apagar la detección de amenazas — ¿lo hago? (15 s)"`; `actualizar_segundos(7)` cambia solo el número; `ocultar()` la oculta.
  - `btn_aceptar.click()` emite `aceptada` una vez; `btn_cancelar.click()` emite `cancelada` una vez.
  - **Visible desde cualquier pantalla:** con `MainWindow({"NombreCompleto": "A", "Rol": "Administrador", "IdUsuario": 1}, [])`, tras `tarjeta_confirmacion.mostrar("x", 15)`, para cada clave de `mostrar_seccion` (dashboard, incidencias, evidencias, turnos, camaras, telegram, reportes) la tarjeta sigue con `isHidden() is False` y está **antes** del stack en el layout (índice menor).
- [ ] **Step 2: correr** `pytest tests/views/test_tarjeta_confirmacion.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** la tarjeta con estilo propio y legible (fondo ámbar, texto oscuro, botón Aceptar verde y Cancelar neutro) y colocarla en `MainWindow`.
- [ ] **Step 4: correr** el archivo y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/views/UI/tarjeta_confirmacion.py app/views/main_window.py tests/views/test_tarjeta_confirmacion.py` — `feat: tarjeta de confirmacion visible desde cualquier pantalla`.

---

### Task 6: El controlador despacha por Jarvis (texto), habla por el gestor y audita

**Files:**
- Modify: `app/controllers/monitoreo_controller.py`, `conftest.py`, `tests/controllers/test_monitoreo_controller_asistente.py`
- Test: `tests/controllers/test_monitoreo_controller_jarvis.py` (nuevo)

**Interfaces:**
- Consumes: `Jarvis`, `Entrada`, `Resultado` (1A); `GestorDeVoz`; `cargar_alias`, `RUTA_CONFIG_JARVIS`; `EntornoMonitoreo` (Tarea 4); `iniciar_calentamiento`; `comando_model.registrar(id, comando, resultado, origen=None, confirmada_por=None)` (1B).
- Produces: nuevos parámetros **solo por nombre** de `MonitoreoController.__init__`: `gestor_voz=None` (por defecto un `GestorDeVoz()` real), `tarjeta=None`, `ahora=datetime.now`, `ir_a_dashboard=None`, `ruta_alias=RUTA_CONFIG_JARVIS`; atributos `self.voz`, `self.jarvis`, `self.entorno`; `_atender(entrada) -> None`; `_aplicar(entrada, resultado, origen=None) -> None`; `_procesar_comando_manual(texto)` ahora hace `self._atender(Entrada(texto, "texto"))`. En `conftest.py`: `GestorDeVozFalso` (`dichas`, `decir`, `silenciar`, `silenciado`, `hablando` atributo editable, `hablo_desde(t0)` configurable, `detener` con bandera), `TarjetaFalsa` (QObject con `aceptada`/`cancelada`, y `mostrar`/`actualizar_segundos`/`ocultar` que guardan `visible`, `descripcion`, `segundos`); `construir_controlador(camaras=None, usuario=None, **extra)` pasa por defecto `gestor_voz=GestorDeVozFalso()`, `tarjeta=TarjetaFalsa()`, `ruta_alias=<tmp único>` y monkeypatchea `iniciar_calentamiento` (cuenta llamadas); el teardown detiene también el temporizador de confirmación (Tarea 7). Tabla de `_aplicar` por `resultado.tipo`:

| tipo | pantalla (`registrar_evento`) | voz | auditoría |
|---|---|---|---|
| `ignorado` | solo si trae texto | solo si trae texto y origen voz | no |
| `faltante` | sí | si origen voz | no |
| `datos` | — (lo muestra el asistente) | — (la dice el asistente) | la hace el asistente (`confirmada_por="directa"`) |
| `ejecutado`, `confirmada` | sí | si origen voz | sí, con `confirmada_por` del resultado |
| `pendiente` | sí (la tarjeta, Tarea 7) | si origen voz | no |
| `cancelada`, `vencida`, `prohibida`, `error` | sí | si origen voz | sí (`confirmada_por=None`) |

  Formato del evento: `[VOZ] "<comando>" -> <texto>` si el origen es voz, `[BOTON]` si es botón, `[COMANDO]` en otro caso. `origen` de la auditoría = `"voz"` / `"texto"` / `"boton"`. Texto de la BD truncado a 200. Un `registrar` que lanza se atrapa y deja `[AUDITORIA] no se pudo registrar` en la bitácora.

- [ ] **Step 1: tests (rojo)** en `test_monitoreo_controller_jarvis.py` (fixture `ctx` como el de `test_monitoreo_controller_asistente.py`: cámara `CamaraFalsa` en Patio, `registrar` y `capturar_evidencia` reemplazados por registradores, guardando también `origen`/`confirmada_por` en `ctx.auditoria`):
  - texto `"acerca el patio"` → `factor_zoom["Patio"] == 1.5`; evento `[COMANDO]`; un registro `(1, "acerca el patio", "Zoom en Patio ajustado a x1.5")` con auditoría `("texto", "directa")`; **la voz no dijo nada**.
  - `ctx.c._atender(Entrada("jarvis, acerca el patio", "voz", ("jarvis, acerca el patio",)))` → mismo zoom; evento `[VOZ]`; `voz.dichas == ["Zoom en Patio ajustado a x1.5"]`; auditoría `("voz", "directa")`.
  - voz **sin** la palabra → no hay efectos, ni evento, ni voz, ni registro.
  - **Prohibidas:** `"elimina las evidencias del patio"` y `"activa el pánico"` → evento con `MENSAJE_PROHIBIDA`, registro de auditoría, **ningún** efecto (`capturas == []`, hilo asistente no creado, `factor_zoom` intacto).
  - **Review Focus 4:** si `capturar_evidencia` lanza, `_procesar_comando_manual("toma una foto del patio")` **no propaga**; evento y registro con `MENSAJE_ERROR`. Si `comando_model.registrar` lanza, tampoco propaga y aparece `[AUDITORIA]`.
  - pregunta `"¿cuántas evidencias hay en el patio?"` → un `AsistenteFalso` cuya tarea llama a `responder_detallado` (monkeypatchear y comprobar el texto recibido); al emitir `respuesta_lista("Hay 2", False)` la auditoría es `("texto", "directa")` y la voz dice `"Hay 2"`; con `True` la voz dice solo `MENSAJE_SENSIBLE_VOZ`. (Adaptar los tests existentes del archivo de asistente: `registrar` con `origen`/`confirmada_por` por defecto, `_on_comando_voz_reconocido` → `_atender(Entrada(..., "voz", ...))`, y el texto `"Mostrando vista general de las zonas"` → `"Mostrando la vista general"`; **ninguna aserción se debilita**; listar cada cambio en el cuerpo del commit.)
  - `"vista general"` escrito llama a `ir_a_dashboard` (pasar un contador por `construir_controlador(ir_a_dashboard=...)`).
  - alias guardados: `ruta_alias` con `{"alias": ["ya hardy"]}` → `_atender(Entrada("ya hardy acerca el patio", "voz", ("ya hardy acerca el patio",)))` ejecuta el zoom; con un archivo corrupto, arranca sin alias y no lanza.
  - el calentamiento se pidió una vez al construir; `detener()` llama a `voz.detener()`.
- [ ] **Step 2: correr** `pytest tests/controllers -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** Construir `self.voz`, `self.entorno` y `self.jarvis` (con `zonas=lambda: list(self.zonas_por_nombre)` para que vea las zonas agregadas en caliente y `alias=cargar_alias(ruta_alias)`); llamar a `iniciar_calentamiento()` al final de `__init__`; `_decir(texto)` pasa a `self.voz.decir(texto)`; `_iniciar_asistente(tarea, comando, etiqueta, origen="texto")` guarda el origen y `_on_respuesta_asistente` audita con él (`confirmada_por="directa"`); el botón de resumen usa origen `"boton"` y el resumen automático de cierre `None` (`generar_resumen(desde, hasta=None, origen=None)`); `_atender`/`_aplicar` según la tabla. **Eliminar** `_derivar_al_asistente`, `_ejecutar_comando`, `_on_comando_voz_reconocido` y los `import` que queden sin uso (`threading`, `hablar`, `interpretar_comando`, `debe_derivarse_al_asistente`).
- [ ] **Step 4: correr** `pytest tests/controllers -q -p no:cacheprovider` y la suite completa → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers/monitoreo_controller.py conftest.py tests/controllers/test_monitoreo_controller_jarvis.py tests/controllers/test_monitoreo_controller_asistente.py` — `feat: el controlador despacha por Jarvis, habla por el gestor de voz y audita origen y confirmacion`.

---

### Task 7: Tarjeta, cuenta regresiva y botones en el controlador

**Files:**
- Modify: `app/controllers/monitoreo_controller.py`, `conftest.py`
- Test: `tests/controllers/test_monitoreo_controller_confirmacion.py`

**Interfaces:**
- Consumes: `Jarvis.pendiente()`, `aceptar_por_boton()`, `cancelar_por_boton()`, `revisar_vencimiento()` (1A/Tarea 1); `TarjetaConfirmacion`/`TarjetaFalsa`.
- Produces: `_sincronizar_tarjeta()` (muestra la pendiente viva con `ceil(segundos restantes)`, o la oculta; arranca/detiene `self._timer_confirmacion`, `QTimer` de 500 ms), `_tick_confirmacion()` (revisa el vencimiento: si venció, aplica el resultado `vencida`, oculta la tarjeta y, solo si la propuesta fue por voz, la dice; si no, actualiza los segundos), `_aceptar_por_boton()` / `_cancelar_por_boton()` (aplican el resultado con `origen="boton"`); `_aplicar` llama a `_sincronizar_tarjeta()` al terminar; si `tarjeta` es `None` el controlador funciona sin tarjeta; `detener()` detiene el temporizador. Las señales `tarjeta.aceptada`/`cancelada` se conectan a esos dos métodos al construir.

- [ ] **Step 1: tests (rojo)** con reloj inyectado (`ahora=reloj`; avanzar con `reloj.t`/el `Reloj` falso de `tests/jarvis/reloj_falso.py` copiado a un helper local de controladores) y el detector de amenazas falso del fixture (`detector_amenaza` ya vive tras el arranque):
  - `"apaga la detección de amenazas"` escrito → tarjeta mostrada con `descripcion == "Apagar la detección de amenazas"` y `segundos == 15`; `controlador.deteccion_amenaza_activa` sigue `True`; la auditoría **no** tiene registros; el evento menciona la confirmación.
  - `"sí"` escrito → `deteccion_amenaza_activa is False`, tarjeta oculta, auditoría `("texto", "texto")` con texto "Detección de amenazas apagada".
  - botón Aceptar (`tarjeta.aceptada.emit()`) → apagada; auditoría `("boton", "boton")`. Botón Cancelar → sigue activa; auditoría `cancelada`; tarjeta oculta.
  - **Review Focus 1 — vence:** avanzar el reloj 15 s → `_tick_confirmacion()` → tarjeta oculta, evento "venció", sigue activa; un `"sí"` escrito después **no** hace nada (`ignorado`); avanzar 5 s y `_tick_confirmacion()` actualiza `tarjeta.segundos == 10`.
  - **voz:** `_atender(Entrada("jarvis, apaga la detección de amenazas", "voz", ("jarvis, apaga la detección de amenazas",)))` → `voz.dichas[-1]` contiene `"¿Lo hago?"`; luego `_atender(Entrada("jarvis y", "voz", ("jarvis y", "jarvis sí")))` → apagada con auditoría `("voz", "voz")`; con `("no", "jarvis sí")` **no** apaga y la tarjeta sigue; con `("jarvis no", "jarvis sí")` se cancela.
  - **Review Focus 2:** voz con la palabra solo en la hipótesis secundaria (`("apaga la detección de amenazas", "jarvis apaga la detección de amenazas")`) → no hay tarjeta ni pendiente; `"activa la detección de amenazas"` con el detector apagado lo enciende directo.
  - reemplazo: una segunda propuesta cambia la descripción de la tarjeta y la voz avisa "Reemplazo la confirmación anterior".
  - `detener()` deja `_timer_confirmacion.isActive() is False`; con `tarjeta=None` todo lo anterior (menos lo visual) funciona.
- [ ] **Step 2: correr** el archivo → Expected: FAIL.
- [ ] **Step 3: implementar** según las Interfaces; `_tick_confirmacion` jamás propaga (envolver en try/except que deja un evento).
- [ ] **Step 4: correr** `pytest tests/controllers -q -p no:cacheprovider` y la suite → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers/monitoreo_controller.py conftest.py tests/controllers/test_monitoreo_controller_confirmacion.py` — `feat: tarjeta de confirmacion con cuenta regresiva, botones y vencimiento sin ejecutar`.

---

### Task 8: Voz de entrada con hipótesis, "Escuché", silencio y retiro del camino anterior

**Files:**
- Modify: `app/controllers/monitoreo_controller.py`, `app/services/voice_service.py`, `app/views/dashboard_view.py`, `conftest.py`, `tests/services/test_voice_service.py`, `tests/views/test_dashboard_view_construye.py`
- Test: `tests/controllers/test_monitoreo_controller_voz.py`

**Interfaces:**
- Consumes: `AsistenteVozThread(device_index, esta_hablando, hablo_desde)` y su señal `hipotesis_reconocidas(object)` (1B); `GestorDeVoz.hablando`, `.hablo_desde`, `.silenciar`.
- Produces: `_alternar_voz(activar, indice_microfono=None)` crea el hilo con `esta_hablando=lambda: self.voz.hablando` y `hablo_desde=self.voz.hablo_desde` y conecta `hipotesis_reconocidas → _on_hipotesis_voz`; `_on_hipotesis_voz(hipotesis: list)` pone `view.lbl_escucho` en `Escuché: «<primera hipótesis>»` y llama a `_atender(Entrada(hipotesis[0], "voz", tuple(hipotesis)))`; `DashboardView.lbl_escucho` (QLabel), `DashboardView.chk_silencio` ("Silenciar la voz de Jarvis (solo pantalla)") y la señal `voz_silenciada = pyqtSignal(bool)` conectada a `self.voz.silenciar`; en `voice_service` se **eliminan** `hablar()` y la señal `comando_reconocido` (y su `interpretar_comando` dentro de `_atender`); en `conftest.py` `AsistenteVozFalso` (QObject con `hipotesis_reconocidas(object)`, `error_reconocimiento(str)`, `escuchando(bool)`, `no_entendido()`, `started`, `finished`; guarda `esta_hablando` y `hablo_desde`; `start`, `isRunning`, `detener`, `wait`, `deleteLater`) y `VistaFalsa` con `lbl_estado_voz`, `lbl_escucho`, `lbl_calibracion` y `voz_silenciada` (los `QLabel` falsos con `setText` que guarda el último texto); el fixture monkeypatchea `AsistenteVozThread` en el módulo del controlador.

- [ ] **Step 1: tests (rojo).**
  - controlador: activar el micrófono crea un `AsistenteVozFalso`; con `voz.hablando = True` su `esta_hablando()` devuelve `True`; su `hablo_desde` **es** `voz.hablo_desde`. Emitir `hipotesis_reconocidas(["Charles acerca el patio"])` con cámara en Patio → zoom aplicado (la palabra de activación en inglés se transcribe "Charles") y `lbl_escucho.text == "Escuché: «Charles acerca el patio»"`; `["acerca el patio"]` por voz → no se ejecuta, pero el "Escuché" sí se muestra; `["jarvis y", "jarvis sí"]` con una pendiente → confirma (Review Focus 1). Apagar el micrófono llama a `detener()` del hilo y deja "Asistente apagado". `no_entendido` y `escuchando` actualizan `lbl_estado_voz`. `voz_silenciada.emit(True)` → `voz.silenciar(True)` y las siguientes respuestas habladas no suenan (con el gestor falso: `silenciado True`).
  - **Review Focus 3:** un `datos` sensible por voz solo dice `MENSAJE_SENSIBLE_VOZ` (cubierto en la Tarea 6, repetido aquí por la vía de voz completa: hipótesis → `AsistenteFalso` → `respuesta_lista(texto, True)` → `voz.dichas == [MENSAJE_SENSIBLE_VOZ]`).
  - `test_voice_service.py`: quitar lo que usaba `comando_reconocido`; ahora `_atender` solo emite `hipotesis_reconocidas`/`no_entendido`; verificar que `AsistenteVozThread` ya no tiene `comando_reconocido` ni el módulo `hablar`.
  - vista real: `DashboardView([])` tiene `lbl_escucho`, `chk_silencio`, y marcar la casilla emite `voz_silenciada(True)`.
- [ ] **Step 2: correr** los archivos tocados → Expected: FAIL.
- [ ] **Step 3: implementar** (en `_alternar_voz` conservar los mensajes de estado actuales, incluido el aviso "Conectando microfono...").
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers/monitoreo_controller.py app/services/voice_service.py app/views/dashboard_view.py conftest.py tests/controllers/test_monitoreo_controller_voz.py tests/services/test_voice_service.py tests/views/test_dashboard_view_construye.py` — `feat: la voz entra por hipotesis a Jarvis, muestra lo escuchado y se puede silenciar; se retira el camino anterior`.

---

### Task 9: Botón de calibración

**Files:**
- Modify: `app/controllers/monitoreo_controller.py`, `app/views/dashboard_view.py`, `conftest.py` (`VistaFalsa.calibracion_solicitada = pyqtSignal()`)
- Test: `tests/controllers/test_monitoreo_controller_calibracion.py`, `tests/views/test_dashboard_view_construye.py`

**Interfaces:**
- Consumes: `SesionDeCalibracion` (Tarea 3), `guardar_alias`, `cargar_alias`, `Jarvis.actualizar_alias`; `_on_hipotesis_voz` y las señales `no_entendido` del hilo (Tarea 8).
- Produces: `DashboardView.btn_calibrar` ("Calibrar «jarvis»"), `lbl_calibracion` y la señal `calibracion_solicitada = pyqtSignal()`; en el controlador `_calibrar()` (arranca o, si ya hay una sesión, **cancela**), `_terminar_calibracion()`, `_cancelar_calibracion(motivo)`, `self._sesion_calibracion` (`None` fuera de la calibración) y `self._timer_calibracion` (`QTimer` de un solo disparo, 60 s). Mientras `_sesion_calibracion` no es `None`, `_on_hipotesis_voz` y `no_entendido` **alimentan la sesión y no llaman a Jarvis**; `lbl_calibracion` muestra `Di «jarvis» (quedan N)`; al completar, si hay alias nuevos se guardan (D3) y se aplican con `jarvis.actualizar_alias(cargar_alias(ruta))`, y se muestra `resultado().resumen()` en `lbl_calibracion` y en la bitácora.

- [ ] **Step 1: tests (rojo)** con `ruta_alias` temporal:
  - sin micrófono activo (`hilo_voz is None`) → `_calibrar()` no crea sesión y la bitácora dice que active el micrófono primero.
  - con micrófono: `_calibrar()` crea la sesión y `lbl_calibracion` indica 5; alimentar los 5 intentos de `MEDIDO` (copiar el dato del test de la Tarea 3) vía `_on_hipotesis_voz`/`no_entendido` → el archivo contiene `{"alias": ["ya hardy"]}`, `_sesion_calibracion is None`, y después `_atender(Entrada("ya hardy acerca el patio", "voz", ("ya hardy acerca el patio",)))` **sí** ejecuta el zoom (antes de calibrar no).
  - **Review Focus 5:** si uno de los intentos es `["jarvis acerca el patio"]`, **no** hay zoom ni auditoría; un "no entendido" cuenta como intento vacío.
  - una segunda pulsación durante la sesión la **cancela** (`_sesion_calibracion is None`, nada escrito); `_cancelar_calibracion("tiempo")` también (simula el vencimiento de 60 s) y el archivo previo queda intacto.
  - sin alias nuevos (todos los intentos reconocidos con la base) → el archivo anterior se conserva y el mensaje es "No hacen falta alias…"; con una ruta no escribible (carpeta inexistente) → mensaje "No pude guardar la calibración", sin excepción y los alias vivos del `jarvis` no cambian.
  - `detener()` durante una calibración detiene `_timer_calibracion` y no deja la sesión colgada.
  - vista real: `btn_calibrar.click()` emite `calibracion_solicitada` una vez.
- [ ] **Step 2: correr** → Expected: FAIL.
- [ ] **Step 3: implementar** (la señal de la vista se conecta a `_calibrar`; el temporizador se crea con padre `None` y se detiene en `detener()` y al terminar/cancelar).
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers/monitoreo_controller.py app/views/dashboard_view.py conftest.py tests/controllers/test_monitoreo_controller_calibracion.py tests/views/test_dashboard_view_construye.py` — `feat: boton para calibrar la palabra de activacion (5 intentos, alias persistentes)`.

---

### Task 10: Armado en `AppController`, prueba de integración real, manual y README

**Files:**
- Modify: `app/controllers/app_controller.py`, `app/views/dashboard_view.py` (`MANUAL_COMANDOS_HTML`), `README.md`
- Create: `tests/controllers/test_app_cableado_jarvis.py`, `tests/views/test_manual_jarvis.py`, `docs/resultados/prueba_manual_jarvis_1c.md`

**Interfaces:**
- Produces: función de módulo `crear_controlador_de_monitoreo(main_window, usuario, camaras, obtener_turno_actual)` en `app_controller.py` que construye `MonitoreoController(main_window.dashboard_view, usuario, camaras, obtener_turno_actual, tarjeta=main_window.tarjeta_confirmacion, ir_a_dashboard=lambda: main_window.mostrar_seccion("dashboard"))`; `AppController.__init__` la usa en lugar de construirlo en línea.

- [ ] **Step 1: tests (rojo).**
  - integración (`test_app_cableado_jarvis.py`): `MainWindow` **real** + `crear_controlador_de_monitoreo` con `DetectorAmenazaThread`, `AsistenteThread`, `GestorDeVoz` (en el módulo del controlador) y `iniciar_calentamiento` reemplazados por los falsos, `cargar_alias` (en el módulo del controlador) devolviendo `[]` para no leer el `jarvis_config.json` real y `comando_model.registrar` por un registrador: (a) `dashboard_view.comando_manual_enviado.emit("apaga la detección de amenazas")` → `tarjeta_confirmacion.isHidden() is False`, el detector sigue vivo; (b) `tarjeta_confirmacion.btn_aceptar.click()` → detector detenido, tarjeta oculta, auditoría `("boton", "boton")`; (c) con `mostrar_seccion("incidencias")` activa, `comando_manual_enviado.emit("vista general")` → `stack.currentWidget() is dashboard_view`; (d) `comando_manual_enviado.emit("elimina las evidencias")` no toca nada y deja `MENSAJE_PROHIBIDA` en `dashboard_view.texto_log`; (e) `detener()` no lanza y deja el temporizador parado.
  - `test_manual_jarvis.py`: `MANUAL_COMANDOS_HTML` contiene "jarvis", "sí", "15 segundos", "Calibrar", "Escuché", "silencio"/"Silenciar", "apaga la detección de amenazas" y **no** contiene "No hace falta ninguna palabra de activacion"; el README contiene la sección "Jarvis" con los mismos puntos.
- [ ] **Step 2: correr** → Expected: FAIL.
- [ ] **Step 3: implementar y redactar.** Manual: la voz se activa diciendo **"jarvis"** (o la variante calibrada; en inglés suele entenderse "Charles") y se habla normal ("jarvis, ¿puedes acercar el patio?"); el campo de texto **no** exige la palabra; qué hace cada orden de cámara; **confirmaciones** (tarjeta, "jarvis, sí / dale / confirmo", "jarvis, no / cancela", botones, 15 s, no se ejecuta al vencer); lo que **no** se puede por voz y se hace a mano (pánico, eliminar evidencias, quitar cámaras, configurar Telegram, gesto, crear usuarios); "Escuché: …"; calibrar (5 veces "jarvis"); silenciar; apagar/activar la detección de amenazas; la palabra de activación **no es un control de acceso**. README: sección "Jarvis" (puntos iguales, más `jarvis_config.json` local por equipo, cómo borrarlo, dónde se audita, límites medidos: ver `docs/resultados/medicion_voz_y_latencia.md`). `prueba_manual_jarvis_1c.md`: lista de comprobación para el usuario con su equipo (micrófono real, altavoz, SQL Server, Ollama): orden escrita, orden hablada, "Charles", calibración, apagar amenazas con "sí" por voz / por botón / vencer, "elimina las evidencias", pregunta sensible muda, silenciar, y qué anotar si falla.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` (suite completa) y la conversacional `tests/jarvis/test_regresion_conversacional.py` → Expected: PASS, cero ejecuciones erróneas.
- [ ] **Step 5: commit** `git add app/controllers/app_controller.py app/views/dashboard_view.py README.md tests/controllers/test_app_cableado_jarvis.py tests/views/test_manual_jarvis.py docs/resultados/prueba_manual_jarvis_1c.md` — `feat: Jarvis cableado en la aplicacion (AppController), manual y README actualizados`.

---

## Verificación manual pendiente (no automatizable aquí)

El audio real, el micrófono y las ventanas visibles no se prueban en `pytest`. Al cerrar el plan el usuario recorre `docs/resultados/prueba_manual_jarvis_1c.md`; lo que falle se anota allí y se corrige antes de la Fase 2.
