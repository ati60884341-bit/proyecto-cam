# Pilar 2 — Asistente Conversacional Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un asistente local (Ollama) que responde preguntas en lenguaje natural sobre incidencias/evidencias/turnos y genera un resumen narrado del turno (botón y cierre automático), hablado por TTS.

**Architecture:** El LLM nunca genera SQL: elige una de 5 funciones de solo lectura vía tool-calling nativo de Ollama (`/api/chat`), el código las ejecuta con filtros y el modelo narra el resultado. Una compuerta `es_pregunta` delante de `interpretar_comando` manda preguntas al asistente; la llamada corre en un `QThread` propio (`AsistenteThread`, mismo patrón que `DetectorAmenazaThread`). El resumen es una función única (`generar_resumen_turno`) con dos disparadores.

**Tech Stack:** Python 3.12, PyQt6, pyodbc/SQL Server, `requests` (ya en requirements) contra Ollama en `localhost`, modelo `qwen2.5:1.5b-instruct`, pytest.

**Spec:** `docs/specs/2026-11-27-pilar-conversacional-design.md`

## Global Constraints

- Solo el LLM es local; la voz sigue con `recognize_google` (no se toca `AsistenteVozThread`).
- Herramientas del modelo **solo de lectura**: nunca `atender`, `eliminar`, `cerrar`, `crear`, `registrar`, `actualizar_estado`, `desactivar`.
- `interpretar_comando` NO se modifica.
- Sin dependencias nuevas (`requests` ya existe); `numpy<2` intacto.
- Config en `app/config.py`, no hardcodeada: `OLLAMA_URL = "http://localhost:11434"`, `OLLAMA_MODELO = "qwen2.5:1.5b-instruct"`, `OLLAMA_TIMEOUT_SEG = 60`.
- `ComandosVoz.Resultado` es `NVARCHAR(200)`: al registrar se trunca a 200; el texto mostrado/hablado va completo.
- Fechas relativas: el modelo da `minutos_atras` (int); el código calcula `desde`. Se inyecta la hora actual en el prompt. Sin memoria conversacional (cada llamada es independiente).
- Fakes de tests con QObject llevan las señales REALES (misma aridad) y el atributo completo del objeto real (lecciones del Pilar 1: aridad de señales y excepción en slot = abort silencioso del proceso).
- Tests de modelos SQL: se monkeypatchea `query` del módulo y se aserta SQL + parámetros (no hay BD en pytest).
- Comando de tests: `venv/Scripts/python.exe -m pytest tests -q` (desde `ProyectoCAM/`).
- Rama: `pilar-conversacional` desde `master`. Commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Ledger: `.superpowers/sdd/2026-11-27-pilar-conversacional/progress.md`, un `Ruling:` por cada desviación.

## Decisiones del plan (llamadas propias, ver Rulings)

- `conteo_por_zona` y `listar_historial` reciben solo `desde`/`hasta` (el filtro `zona` no tiene sentido en ellos); el spec decía "los mismos opcionales".
- La compuerta amplía la lista del spec con pedidos de datos imperativos ("dime", "dame", "cuéntame", "lista", "muéstrame las fotos/evidencias/incidencias").
- `TurnoController` recibe `al_cerrar_turno(fecha_inicio, fecha_fin)` (sin `id_turno`: no hace falta).
- Sin turno abierto, el botón de resumen usa las últimas 8 horas (`RESUMEN_HORAS_SIN_TURNO = 8`).
- Una sola petición a la vez: si el asistente está ocupado, se avisa y no se encola.

## Review Focus

1. "¿cuántas evidencias hay en el patio?" / "muéstrame las fotos del ingreso" no deben llegar a `capturar` (que escribe archivo+fila): Task 2 (gate) y Task 5 (controller, voz y texto).
2. El modelo devuelve una herramienta inexistente o argumentos malos (`minutos_atras: "una hora"`, argumento extra): mensaje amable, nunca excepción: Task 3.
3. Ollama caído / timeout / JSON inválido: "asistente no disponible"; cerrar turno igual cierra; el resto de comandos sigue: Task 3, 5, 6.
4. Consulta sin filas: no se pide al modelo narrar la nada (respuesta fija, sin llamada al LLM): Task 3.
5. Filas con `datetime` (FechaHora) deben serializarse a JSON para el mensaje de herramienta: Task 2.

---

### Task 1: Spike de factibilidad (descartable)

**Files:**
- Create: `scripts/spike_asistente.py` (descartable; se borra o se reemplaza en Task 4)

**Interfaces:**
- Consumes: Ollama en `localhost:11434` con `qwen2.5:1.5b-instruct`.
- Produces: números de latencia/acierto que deciden si el plan sigue (no se importa desde otro task).

Spike: sin TDD, etiquetado descartable (spec: primera tarea del plan).

- [ ] **Step 1: Verificar Ollama.** Run `ollama --version` y `ollama list`. Si falta Ollama o el modelo, DETENERSE y pedir al usuario instalarlo (https://ollama.com/download) y correr `ollama pull qwen2.5:1.5b-instruct`. No instalar software por cuenta propia.
- [ ] **Step 2: Escribir `scripts/spike_asistente.py`.** Un script que define inline 2 herramientas (`listar_incidencias(zona, minutos_atras)`, `contar_incidencias_por_tipo(zona, minutos_atras)`), 12 preguntas en español con la herramienta esperada, llama `POST /api/chat` (`stream: false`, `temperature: 0`, hora actual en el system prompt) y imprime por pregunta: herramienta elegida, ✔/✘, segundos. Al final imprime aciertos y mediana de latencia.
- [ ] **Step 3: Ejecutar con la app de cámaras abierta** (mide bajo la carga real: 4 hilos de cámara + YOLO). Run: `venv/Scripts/python.exe scripts/spike_asistente.py`.
- [ ] **Step 4: Decidir y registrar en el ledger.** Seguir si aciertos ≥ 6/12 y mediana de latencia < `OLLAMA_TIMEOUT_SEG` (60 s). Si no: DETENERSE y reportar al usuario los números con opciones (modelo mayor, o opción 3 del spec: clasificar intención + extraer parámetros por reglas). Este umbral es solo de continuidad del plan, no la métrica de la tesis.
- [ ] **Step 5: Commit** `git add scripts/spike_asistente.py docs/specs/2026-11-27-pilar-conversacional-design.md docs/superpowers/plans/2026-11-27-pilar-conversacional.md` → `chore: spike de factibilidad del asistente + spec y plan del Pilar 2`.

### Task 2: Filtros en modelos, herramientas de solo lectura y compuerta de preguntas

**Files:**
- Modify: `app/models/incidencia_model.py` (`listar`, `conteo_por_tipo`, `conteo_por_zona`), `app/models/evidencia_model.py` (`listar`), `app/models/turno_model.py` (`listar_historial`), `app/config.py`
- Create: `app/services/asistente_herramientas.py`
- Test: `tests/models/test_filtros_modelos.py`, `tests/services/test_asistente_herramientas.py`

**Interfaces:**
- Produces (modelos, todos compatibles hacia atrás):
  - `incidencia_model.listar(limite=200, zona=None, desde=None, hasta=None)`
  - `incidencia_model.conteo_por_tipo(zona=None, desde=None, hasta=None)`
  - `incidencia_model.conteo_por_zona(desde=None, hasta=None)`
  - `evidencia_model.listar(limite=200, zona=None, desde=None, hasta=None)`
  - `turno_model.listar_historial(desde=None, hasta=None)` (filtra `h.FechaCierre`)
- Produces (`asistente_herramientas.py`):
  - `HERRAMIENTAS: list[dict]` — esquema Ollama (`{"type": "function", "function": {"name", "description", "parameters"}}`), 5 funciones: `listar_incidencias(zona, minutos_atras, limite)`, `listar_evidencias(zona, minutos_atras, limite)`, `contar_incidencias_por_tipo(zona, minutos_atras)`, `contar_incidencias_por_zona(minutos_atras)`, `listar_historial_turnos(minutos_atras)`. Todos los parámetros opcionales.
  - `LIMITE_FILAS_HERRAMIENTA = 20`
  - `ejecutar_herramienta(nombre: str, argumentos: dict, ahora: datetime) -> list[dict]` — lanza `ValueError` si el nombre no está en la lista blanca o `minutos_atras`/`limite` no son enteros positivos; ignora argumentos desconocidos.
  - `filas_a_json(filas: list[dict]) -> str` — `json.dumps(..., default=str, ensure_ascii=False)`.
  - `es_pregunta(texto: str) -> bool`

- [ ] **Step 1: Tests de modelos** en `tests/models/test_filtros_modelos.py` (crear `tests/models/` con `__init__`-less como el resto). Monkeypatch `app.models.<modulo>.query` para capturar `(sql, params)`. Tests: `test_incidencia_listar_sin_filtros_mantiene_parametros_y_no_agrega_where` (params == `(200,)`, `"WHERE" not in sql`); `test_incidencia_listar_con_zona_y_rango` (`"z.Nombre = ?"`, `"i.FechaHora >= ?"`, `"i.FechaHora <= ?"` en sql; params == `(50, "Patio", desde, hasta)`); `test_evidencia_listar_filtra_por_FechaCaptura`; `test_conteo_por_tipo_filtra_zona_y_desde`; `test_conteo_por_zona_filtra_desde`; `test_listar_historial_filtra_FechaCierre`.
- [ ] **Step 2: Run** `venv/Scripts/python.exe -m pytest tests/models -q` → FAIL (TypeError: parámetros inesperados).
- [ ] **Step 3: Implementar los filtros** en los 5 modelos: WHERE dinámico con `?` parametrizado, mismo orden de columnas/ORDER BY; sin filtros el SQL y los params quedan idénticos a hoy.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Tests de herramientas** en `tests/services/test_asistente_herramientas.py` (monkeypatch los modelos en `app.services.asistente_herramientas`): `test_ejecutar_listar_incidencias_traduce_minutos_atras_a_desde` (con `ahora` fijo, `minutos_atras=60` → modelo recibe `desde == ahora - 60min`, `zona="Patio"`, `hasta=None`); `test_ejecutar_trunca_filas_a_LIMITE_FILAS_HERRAMIENTA` (30 filas → 20); `test_nombre_fuera_de_la_lista_blanca_lanza_ValueError` (`"atender"`, `"eliminar"`); `test_minutos_atras_no_entero_lanza_ValueError` (`"una hora"`, `-5`, `True`); `test_argumentos_desconocidos_se_ignoran`; `test_herramientas_solo_exponen_las_cinco_de_lectura` (nombres del esquema == conjunto esperado); `test_filas_a_json_serializa_datetime` (Review Focus 5); `test_es_pregunta` parametrizado — True: `"¿qué pasó en el patio?"`, `"cuántas evidencias hay en el patio"`, `"que paso en el patio"` (sin tilde, primera palabra), `"hubo amenazas hoy"`, `"dame el resumen"`, `"muéstrame las fotos del ingreso"`, `"dime las incidencias"`; False: `"capturar evidencia en patio"`, `"patio ampliar"`, `"haz zoom que se vea mejor"`, `"vista general"`, `"ingreso mover derecha"`.
- [ ] **Step 6: Run** → FAIL (módulo no existe).
- [ ] **Step 7: Implementar `asistente_herramientas.py`** con las firmas de Interfaces. `es_pregunta`: normaliza a minúsculas; True si hay `¿`/`?`; o palabra interrogativa con tilde (`qué|cuántos|cuántas|cuándo|cuál|cuáles|dónde|quién|quiénes`) o sin tilde solo si es la primera palabra; o `hubo`, `resumen`; o `dime|dame|cuéntame|cuentame|lista|lístame|listame`; o `muéstrame (las|los) (fotos|evidencias|incidencias|alertas)`. Agregar las 3 constantes de Ollama a `app/config.py`.
- [ ] **Step 8: Run** `venv/Scripts/python.exe -m pytest tests -q` → PASS (incluye los 15 previos).
- [ ] **Step 9: Commit** `feat: filtros de solo lectura en modelos, herramientas del asistente y compuerta de preguntas`.

### Task 3: Cliente Ollama, selección de herramienta, respuesta y resumen

**Files:**
- Create: `app/services/asistente_service.py`
- Test: `tests/services/test_asistente_service.py`

**Interfaces:**
- Consumes: `HERRAMIENTAS`, `ejecutar_herramienta`, `filas_a_json` (Task 2); `incidencia_model.listar/conteo_por_tipo` con filtros.
- Produces:
  - `class AsistenteNoDisponible(Exception)`
  - `class OllamaCliente`: `__init__(self, url=OLLAMA_URL, modelo=OLLAMA_MODELO, timeout=OLLAMA_TIMEOUT_SEG)`; `chat(self, mensajes: list[dict], herramientas: list[dict] | None = None) -> dict` devuelve el `message` de Ollama (`content`, opcional `tool_calls`); `POST {url}/api/chat` con `stream: False`, `options: {"temperature": 0}`; `requests.RequestException`, HTTP no-2xx o JSON sin `message` → `AsistenteNoDisponible`.
  - `elegir_herramienta(texto: str, cliente, ahora: datetime) -> tuple[str, dict] | None` — primera `tool_call` como `(nombre, argumentos)` o `None` si el modelo no pidió herramienta.
  - `responder(texto: str, cliente=None, ahora=None) -> str`
  - `generar_resumen_turno(desde: datetime, hasta: datetime | None, cliente=None) -> str`
  - `class AsistenteThread(QThread)`: `respuesta_lista = pyqtSignal(str)`, `no_disponible = pyqtSignal(str)`; `__init__(self, tarea, parent=None)` con `tarea: Callable[[], str]`.

- [ ] **Step 1: Tests** (fake de cliente: clase con `chat(mensajes, herramientas=None)` que devuelve mensajes encolados y registra las llamadas; `requests.post` monkeypatcheado en `app.services.asistente_service.requests`): `test_ollama_cliente_manda_modelo_herramientas_y_stream_false`; `test_ollama_cliente_connection_error_lanza_AsistenteNoDisponible`; `test_ollama_cliente_timeout_y_http_500_y_json_sin_message_lanzan_AsistenteNoDisponible`; `test_elegir_herramienta_devuelve_nombre_y_argumentos`; `test_elegir_herramienta_sin_tool_calls_devuelve_None`; `test_responder_ejecuta_herramienta_y_hace_segunda_llamada_con_resultado` (segunda llamada sin `herramientas`, con mensaje `role: "tool"` cuyo contenido es el JSON; retorna el `content` de la segunda); `test_responder_sin_herramienta_devuelve_el_contenido_directo`; `test_responder_herramienta_inexistente_devuelve_mensaje_amable_sin_excepcion` (Review Focus 2; también `minutos_atras: "una hora"`); `test_responder_consulta_sin_filas_no_llama_al_modelo_por_segunda_vez` (respuesta fija "No encontré registros para esa consulta."; Review Focus 4); `test_responder_propaga_AsistenteNoDisponible`; `test_generar_resumen_sin_incidencias_no_llama_al_modelo` ("Sin incidencias en el turno."); `test_generar_resumen_con_incidencias_manda_filas_y_conteo_al_modelo`; `test_asistente_thread_emite_respuesta_lista`; `test_asistente_thread_emite_no_disponible_ante_AsistenteNoDisponible`; `test_asistente_thread_emite_no_disponible_ante_cualquier_excepcion` (el hilo nunca deja escapar una excepción). Los thread tests llaman `hilo.run()` directo, como los del detector.
- [ ] **Step 2: Run** `venv/Scripts/python.exe -m pytest tests/services/test_asistente_service.py -q` → FAIL.
- [ ] **Step 3: Implementar `asistente_service.py`.** System prompt en español: rol, "usa SIEMPRE una herramienta para datos del sistema, nunca inventes", hora actual `ahora:%Y-%m-%d %H:%M`, nombres de zona de `zona_model.listar()` (captura tolerante: si falla la BD, lista vacía). `responder` ejecuta solo la primera tool_call (YAGNI). `generar_resumen_turno` lee `incidencia_model.listar(limite=50, desde=desde, hasta=hasta)` y `conteo_por_tipo(desde=desde, hasta=hasta)`, y pide una narración breve estilo "entrega de turno" sin herramientas.
- [ ] **Step 4: Run** → PASS; luego suite completa `venv/Scripts/python.exe -m pytest tests -q`.
- [ ] **Step 5: Commit** `feat: cliente Ollama, seleccion de herramienta, respuesta y resumen de turno`.

### Task 4: Conjunto de evaluación etiquetado y reporte

**Files:**
- Create: `scripts/data/preguntas_asistente.json`, `scripts/evaluar_asistente.py`, `docs/resultados/evaluacion_asistente.md` (generado)
- Test: `tests/scripts/test_evaluar_asistente.py`
- Delete: `scripts/spike_asistente.py`

**Interfaces:**
- Consumes: `elegir_herramienta`, `OllamaCliente` (Task 3).
- Produces: `evaluar(preguntas: list[dict], cliente, ahora: datetime) -> dict` con `total`, `herramienta_correcta`, `argumentos_correctos` (cuenta de aciertos), `latencia_mediana_seg`, `detalle` (lista por pregunta); `renderizar_reporte(resultado: dict, modelo: str) -> str`; `main()`.

- [ ] **Step 1: Dataset.** `preguntas_asistente.json`: ≥ 40 entradas `{"pregunta", "herramienta", "argumentos"}` (argumentos esperados exactos: `zona` capitalizada y/o `minutos_atras`), cubriendo las 5 herramientas, zonas Ingreso/Patio/Estacionamiento/Pasillo, tiempos ("última hora"=60, "hoy"=desde medianoche NO se evalúa: usar solo expresiones en minutos/horas), fraseos variados y con/sin tilde.
- [ ] **Step 2: Tests** de `evaluar` con cliente falso: `test_evaluar_cuenta_herramienta_y_argumentos_por_separado`; `test_evaluar_pregunta_sin_herramienta_cuenta_como_fallo`; `test_evaluar_calcula_latencia_mediana`; `test_renderizar_reporte_incluye_modelo_porcentajes_y_nota_de_alcance` (la nota dice que mide la selección de función, no la calidad de la prosa).
- [ ] **Step 3: Run** `venv/Scripts/python.exe -m pytest tests/scripts -q` → FAIL.
- [ ] **Step 4: Implementar `evaluar_asistente.py`**; `main()` carga el JSON, corre contra el Ollama real, escribe `docs/resultados/evaluacion_asistente.md` (la nota de alcance va dentro del script para que sobreviva a regenerar, lección del Pilar 1).
- [ ] **Step 5: Run** tests → PASS. Luego correr la evaluación real: `venv/Scripts/python.exe scripts/evaluar_asistente.py`. El % obtenido se reporta tal cual; si es bajo, anotarlo en el ledger y avisar al usuario (no se maquilla).
- [ ] **Step 6: Commit** `feat: evaluacion formal del asistente (preguntas etiquetadas) y reporte`.

### Task 5: Enrutamiento en MonitoreoController y botón de resumen

**Files:**
- Modify: `app/controllers/monitoreo_controller.py` (`_procesar_comando_manual`, `_on_comando_voz_reconocido`, nuevos métodos), `app/views/dashboard_view.py`, `conftest.py`
- Test: `tests/controllers/test_monitoreo_controller_asistente.py`

**Interfaces:**
- Consumes: `es_pregunta`; `AsistenteThread`, `responder`, `generar_resumen_turno`, `AsistenteNoDisponible`; `turno_model.turno_abierto(id_usuario)`.
- Produces:
  - `DashboardView.resumen_solicitado = pyqtSignal()` y `self.btn_resumen = QPushButton("Generar resumen del turno")` dentro del grupo del asistente.
  - `MonitoreoController.generar_resumen(desde, hasta=None)` (público: lo usa Task 6).
  - `MonitoreoController._iniciar_asistente(tarea, comando, etiqueta)` / `_on_respuesta_asistente(comando, etiqueta, respuesta)` / `_on_asistente_no_disponible(comando, mensaje)` / `_decir(texto)` (envuelve el `threading.Thread(target=hablar...)` para poder parchearlo).
  - `conftest.py`: `AsistenteFalso(QObject)` con señales reales `respuesta_lista(str)`, `no_disponible(str)`, `started`/`finished` (QObject reales o SimpleNamespace con `connect`), `start()`, `isRunning()`, `deleteLater()`, y atributo `tarea`; `VistaFalsa` gana `resumen_solicitado = pyqtSignal()`; `construir_controlador` también parchea `AsistenteThread` por `AsistenteFalso`.

- [ ] **Step 1: Tests** (`comando_model.registrar` y `_decir` monkeypatcheados; `capturar_evidencia` reemplazado por registrador): `test_pregunta_por_texto_va_al_asistente_y_no_al_regex` (`"¿cuántas evidencias hay en el patio?"` → un `AsistenteFalso` iniciado, `capturar_evidencia` NO llamado; Review Focus 1); `test_pregunta_por_voz_con_accion_capturar_no_captura` (`_on_comando_voz_reconocido("capturar", "patio", "¿cuántas evidencias hay en el patio?")`); `test_comando_imperativo_sigue_por_el_camino_de_siempre` (`"capturar evidencia en patio"`: `comando_model.registrar` llamado de inmediato, sin asistente); `test_comando_desconocido_no_pregunta_va_al_asistente` (`"blablabla"`); `test_respuesta_se_registra_se_muestra_y_se_habla` (emitir `respuesta_lista("Hubo 1 sabotaje")`: `registrar(1, texto, respuesta)`, evento `[ASISTENTE] ...`, `_decir` con la respuesta completa); `test_respuesta_larga_se_trunca_a_200_al_registrar_pero_se_habla_completa`; `test_no_disponible_registra_aviso_y_no_rompe` (evento con el mensaje, comando posterior `"patio ampliar"` sigue funcionando; Review Focus 3); `test_segunda_pregunta_con_asistente_ocupado_avisa_y_no_inicia_otro_hilo`; `test_boton_resumen_usa_inicio_del_turno_abierto` (`turno_model.turno_abierto` → `{"IdTurno": 5, "FechaInicio": X}`; la tarea del hilo, al ejecutarse con `generar_resumen_turno` parcheado, recibe `desde == X`); `test_boton_resumen_sin_turno_usa_ultimas_8_horas`.
- [ ] **Step 2: Run** `venv/Scripts/python.exe -m pytest tests/controllers/test_monitoreo_controller_asistente.py -q` → FAIL.
- [ ] **Step 3: Implementar.** En `_procesar_comando_manual` y `_on_comando_voz_reconocido`: si `es_pregunta(texto)` o `accion == "desconocido"` → `_iniciar_asistente(lambda: responder(texto), texto, "ASISTENTE")` y `return` antes de ejecutar nada. `_iniciar_asistente` rechaza con evento "Asistente ocupado, espera la respuesta anterior." si `self.hilo_asistente` corre; conecta `respuesta_lista`/`no_disponible` con lambdas de la aridad exacta de cada señal (1 argumento str) y `finished` → `deleteLater` y limpia `self.hilo_asistente`. `generar_resumen` usa etiqueta `RESUMEN` y comando `"[resumen de turno]"`. La vista conecta `btn_resumen.clicked` → `resumen_solicitado.emit`; el controlador conecta `view.resumen_solicitado` a un slot que calcula `desde` (turno abierto o `now - 8h`, constante `RESUMEN_HORAS_SIN_TURNO = 8` en config). Agregar la línea de ayuda "Preguntas libres: ..." al `MANUAL_COMANDOS_HTML`.
- [ ] **Step 4: Run** → PASS; suite completa → PASS.
- [ ] **Step 5: Verificar la vista real** con `QT_QPA_PLATFORM=offscreen venv/Scripts/python.exe -c "from PyQt6.QtWidgets import QApplication; a=QApplication([]); from app.views.dashboard_view import DashboardView as D; d=D([]); hits=[]; d.resumen_solicitado.connect(lambda: hits.append(1)); d.btn_resumen.click(); print(hits)"` → imprime `[1]`.
- [ ] **Step 6: Commit** `feat: enrutamiento de preguntas al asistente y boton de resumen de turno`.

### Task 6: Resumen automático al cerrar turno, wiring y documentación

**Files:**
- Modify: `app/controllers/turno_controller.py`, `app/controllers/app_controller.py`, `README.md`
- Test: `tests/controllers/test_turno_controller.py`

**Interfaces:**
- Consumes: `MonitoreoController.generar_resumen(desde, hasta)` (Task 5).
- Produces: `TurnoController.__init__(self, view, usuario, al_cerrar_turno=None)`; atributo `fecha_inicio_actual`; `al_cerrar_turno(fecha_inicio: datetime, fecha_fin: datetime)` se invoca al final de `cerrar()`, solo si había turno abierto.

- [ ] **Step 1: Tests** con `VistaTurnoFalsa(QObject)` (señales reales `abrir_turno_solicitado`, `cerrar_turno_solicitado`, `refrescar_solicitado`; `set_turno_abierto`, `cargar_historial` registradores) y `turno_model` monkeypatcheado: `test_cerrar_con_turno_abierto_cierra_y_llama_al_callback_con_inicio_y_fin`; `test_el_callback_corre_despues_de_actualizar_la_vista` (orden: `cerrar` modelo → `set_turno_abierto(False)` → `cargar_historial` → callback); `test_cerrar_sin_turno_abierto_no_llama_al_callback`; `test_callback_que_lanza_excepcion_no_impide_el_cierre_ni_la_propaga` (Review Focus 3: cierre ya hecho, sin excepción escapando del slot); `test_abrir_guarda_fecha_inicio_del_turno`.
- [ ] **Step 2: Run** `venv/Scripts/python.exe -m pytest tests/controllers/test_turno_controller.py -q` → FAIL.
- [ ] **Step 3: Implementar** en `TurnoController`: `fecha_inicio_actual` (del turno abierto en `__init__`; tras `abrir()` de `turno_model.turno_abierto(...)["FechaInicio"]`); en `cerrar()` capturar `inicio = self.fecha_inicio_actual` antes de limpiar, hacer lo de hoy y al final, `try: al_cerrar_turno(inicio, datetime.now()) except Exception: traceback.print_exc()`. En `AppController`: `TurnoController(..., al_cerrar_turno=lambda ini, fin: self.monitoreo_controller.generar_resumen(ini, fin))` (se resuelve en la llamada, no en la construcción).
- [ ] **Step 4: Run** suite completa → PASS.
- [ ] **Step 5: README.** Agregar sección breve: requisitos del asistente (instalar Ollama y `ollama pull qwen2.5:1.5b-instruct`), preguntas de ejemplo, botón de resumen, cierre de turno, y la limitación declarada (la voz usa Google; el texto escrito es 100% offline).
- [ ] **Step 6: Prueba manual (no automatizable aquí)**: con SQL Server y Ollama arriba, abrir la app, escribir `¿qué pasó en el patio en la última hora?`, pulsar el botón de resumen, cerrar un turno. Anotar en el ledger qué se verificó y qué no.
- [ ] **Step 7: Commit** `feat: resumen automatico al cerrar turno, wiring y documentacion del asistente`.

---

## Self-Review (hecha)

- **Cobertura del spec:** LLM local/Ollama (T1,3); tool-calling nativo (T3); solo lectura (T2 lista blanca + test); filtros (T2); compuerta de preguntas (T2,T5); asíncrono con `QThread` y callback (T3,T5); resumen con doble disparador (T5,T6); cierre no espera al LLM (T6: callback lanza un hilo, `cerrar()` ya terminó); sin memoria (constraint, una llamada por pregunta); degradación (T3,T5,T6); `minutos_atras` + hora actual (T2,T3); truncado a 200 (T5); evaluación + spike (T1,T4); documentar limitación de voz (T6).
- **Desviaciones del spec** registradas arriba (conteo_por_zona/historial sin `zona`; compuerta ampliada; `al_cerrar_turno` sin `id_turno`).
- **Consistencia de nombres:** `ejecutar_herramienta`, `elegir_herramienta`, `responder`, `generar_resumen_turno`, `AsistenteThread`, `AsistenteNoDisponible`, `es_pregunta`, `generar_resumen` usados igual en todas las tareas.
- **Proporción:** el plan especifica firmas, nombres de test y valores; los cuerpos los escribe quien implementa.
- **Sin verificar por automatización:** el wiring real de `AppController` y la UI en vivo (T6 Step 6, manual); la latencia real solo se conoce tras el spike (T1).
