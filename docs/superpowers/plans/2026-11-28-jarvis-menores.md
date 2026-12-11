# Jarvis — barrido de menores pendientes (1A, 1B, 1C) Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Resolver **todos** los hallazgos menores que quedaron anotados al cerrar los planes 1A, 1B y 1C, cada uno con un test que primero falla.

**Architecture:** Sin diseño nuevo: son correcciones puntuales en los módulos existentes, agrupadas por área para que cada tarea tenga su propia suite verde.

**Tech Stack:** Python 3.12, PyQt6 6.12.1, pytest.

**Spec:** `docs/specs/2026-11-27-jarvis-habla-natural-design.md`. Rama: `jarvis-menores`.

## Global Constraints

- Una corrección = un test que **falla antes** y pasa después; la suite completa (1296 al empezar) sigue verde al cerrar cada tarea.
- Lo sensible falla **cerrado** (ante la duda, la voz calla); lo que cancela falla del lado seguro; lo que escribe nunca se ejecuta por una hipótesis secundaria.
- Convenciones del repo: identificadores en español sin tildes; `git add` por ruta explícita; commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Los parches grandes se escriben con la herramienta Write a un `.py` en el scratchpad (los heredocs de Bash con comillas o barras fallan aquí).

## Inventario (cada fila lleva su test)

| # | Origen | Hallazgo | Arreglo |
|---|---|---|---|
| 1 | 1A M1 | "bórrame las evidencias", "actívame el pánico", "da de baja la cámara" iban a datos | La prohibición mira el verbo con clíticos (`-me/-te/-lo/-la/-le/-se`) y "dar de baja" + cámara |
| 2 | 1C | "prenda roja en la mano…" salía prohibida por la regla del gesto | Las manos solo cuentan junto a "detección"; "gesto(s)" sigue valiendo solo |
| 3 | 1A M4 | "jarvis, ¿sí?" confirmaba una pendiente | Una pregunta (`?`) nunca confirma ni cancela |
| 4 | 1C | "jarvis no no no" no cancelaba | Hasta 3 palabras si todas son del mismo lado |
| 5 | 1C | "apaga la detección de amenazas y toma una foto" solo proponía lo primero y perdía lo segundo | Dos órdenes en una frase → "Dime una orden a la vez." y no se ejecuta ninguna |
| 6 | 1A M5 | Una pendiente guardaba el `dict` de ranuras mutable y no revalidaba la acción al aceptar | Copia profunda al proponer y comprobación al aceptar |
| 7 | 1A M6 | La palabra de activación valía en cualquier posición ("dile a jarvis que…") | Solo al principio (tras saludos/cortesías) o al final (últimas 2 palabras) |
| 8 | 1A M7 | Test débil `test_sí_el_patio_no_confirma…` | Se fortalece (afirma el resultado exacto) |
| 9 | 1C | "Escuché" y la auditoría usaban la hipótesis 1 aunque se ejecutara otra | `Resultado.texto` con lo realmente usado |
| 10 | 1C | El texto **hablado** de la propuesta contenía "Di «jarvis, sí»" (un eco podría confirmar) | La voz solo dice la propuesta y "¿Lo hago?"; las instrucciones quedan en pantalla |
| 11 | 1A M2 | `_total()` abría ante `Decimal`/`str` | Se convierte; lo no numérico cuenta como sensible |
| 12 | 1A M3 | Evidencias ligadas por `IdIncidencia` a un pánico no se marcaban sensibles (solo por nombre de archivo) | `evidencia_model` trae `TipoIncidencia` y `es_sensible` lo usa |
| 13 | 1B | Frases en cola no se decían tras un cuelgue si no llegaba otro `decir()` | `hablando` reanima el gestor si hay cola y el hilo está colgado |
| 14 | 1B | Si Jarvis habla durante la llamada a Google, la orden se descartaba sin aviso | Señal `descartado_por_voz_propia` y mensaje en la interfaz |
| 15 | 1B | `AsistenteThread` con un `str` o `_on_respuesta_asistente` sin 4.º argumento hablaban completo | Fallan cerrado (sensible por defecto) |
| 16 | 1B | El resumen de cierre sensible decía el mensaje genérico (spec 6.2b: "El resumen está en pantalla") | Mensaje propio para la etiqueta RESUMEN |
| 17 | 1B | `cargar_alias` no atrapaba `RecursionError` (JSON muy anidado) | Atrapa cualquier error de lectura |
| 18 | 1B | `guardar_alias` sin `fsync`; `.jarvis_config_*.tmp` huérfano no ignorado por git | `fsync` y regla en `.gitignore`; el llamador ya atrapa `OSError` |
| 19 | 1B | `calibracion` importaba constantes privadas de `confirmacion` | `PALABRAS_DE_CONFIRMACION` público |
| 20 | 1B | Un `42S22` de otra causa dejaba la auditoría apagada hasta reiniciar | Se comprueba `COL_LENGTH`; solo si faltan las columnas se recuerda, y se reintenta a los 60 s |
| 21 | 1C | `capturar_evidencia` y `_aplicar` desde slots sin `try` | Envueltos: error en bitácora, nunca excepción en el slot |
| 22 | 1C | Carrera al arrancar: antes del arranque diferido `amenaza()` veía "sin detector" (dos detectores / "ya estaba apagada") | Estado deseado desde el inicio; "apagar" cancela el arranque diferido |
| 23 | 1C | Tras `detener()` o apagar el micrófono una frase en vuelo aún se ejecutaba | Se desconectan las señales del hilo de voz |
| 24 | 1C | El manual decía "durante la calibración ninguna frase se ejecuta" (las escritas sí) y traía "olívidalo" | Texto corregido y probado |

**Decisión explícita (no es un defecto):** "hace una hora" se entiende como "la última hora": es la convención del asistente desde el Pilar 2 y está documentada; se deja y así se declara.

---

### Task 1: Frases y núcleo (filas 1–10)
**Files:** `app/jarvis/{acciones,normalizador,confirmacion,activacion,nucleo,interprete}.py`; tests `tests/jarvis/test_{acciones,confirmacion,activacion,nucleo,interprete}.py`.
- [ ] Tests (rojo): cada frase de las filas 1–7 y 9–10 con su resultado exacto (`es_prohibida(normalizar(...))`; `procesar` con pendiente viva para 3, 4 y 6; `activacion.contiene_palabra("dile a jarvis que sí")` falso y `"hola jarvis acerca"`/`"acerca el patio jarvis"` verdadero; `Resultado.texto` igual a la hipótesis usada; `texto_hablado` de la propuesta sin "jarvis, sí" y `texto_pantalla` con ella). Fortalecer el test de la fila 8.
- [ ] Implementar; correr `pytest tests -q`; commit `fix: menores del nucleo de Jarvis (prohibidas con clitics, preguntas, compuestas, posicion de la palabra, pendiente inmutable)`.

### Task 2: Sensibilidad (filas 11–12)
**Files:** `app/services/asistente_sensibilidad.py`, `app/models/evidencia_model.py`; tests `tests/services/test_asistente_sensibilidad.py`, `tests/models/test_evidencia_model.py`.
- [ ] Tests (rojo): `Total` como `Decimal("2")`, `"2"`, `"x"`, `None`; una fila de evidencia con `TipoIncidencia="Panico"` y ruta `manual_1.jpg` es sensible; `evidencia_model.listar`/`obtener` traen `TipoIncidencia` (LEFT JOIN a `cam.Incidencias`).
- [ ] Implementar; suite; commit `fix: sensibilidad falla cerrado y evidencias ligadas a un panico por IdIncidencia`.

### Task 3: Voz de salida y de entrada (filas 13–14)
**Files:** `app/services/voz_salida.py`, `app/services/voice_service.py`, `app/controllers/monitoreo_controller.py` (solo la conexión de la señal); tests `tests/services/test_{voz_salida,voice_service}.py`.
- [ ] Tests (rojo): motor colgado + frase en cola + reloj avanzado más allá del límite: leer `gestor.hablando` hace que un hilo nuevo diga la frase; `_atender` con la voz propia activa emite `descartado_por_voz_propia` (antes y después de transcribir) y no emite hipótesis.
- [ ] Implementar; suite; commit `fix: voz de salida reanima la cola tras un cuelgue y la entrada avisa cuando descarta por la voz propia`.

### Task 4: Persistencia y auditoría (filas 17–20)
**Files:** `app/jarvis/calibracion.py`, `app/jarvis/confirmacion.py`, `.gitignore`, `app/models/comando_model.py`; tests `tests/jarvis/test_calibracion.py`, `tests/models/test_comando_model.py`.
- [ ] Tests (rojo): `cargar_alias` con `"[" * 5000` en el JSON devuelve `[]`; `guardar_alias` llama a `os.fsync` (monkeypatch); `.gitignore` contiene `.jarvis_config_*.tmp`; `calibracion.PALABRAS_DE_CONFIRMACION` es la unión pública y `calibracion` no importa nombres con `_`; un `42S22` con las columnas presentes (`COL_LENGTH` ≠ NULL) **se propaga** y no apaga la auditoría; con las columnas ausentes cae al INSERT anterior y reintenta tras 60 s (reloj inyectable).
- [ ] Implementar; suite; commit `fix: persistencia y auditoria mas robustas (alias, fsync, columnas de auditoria)`.

### Task 5: Controlador (filas 15, 16, 21–23)
**Files:** `app/services/asistente_service.py`, `app/services/asistente_sensibilidad.py`, `app/controllers/monitoreo_controller.py`; tests `tests/services/test_asistente_service.py`, `tests/controllers/test_monitoreo_controller_*.py`.
- [ ] Tests (rojo): tarea que devuelve `str` → señal `(texto, True)`; `_on_respuesta_asistente(c, e, "x")` sin 4.º argumento dice el mensaje neutro; resumen sensible con etiqueta RESUMEN dice "El resumen está en pantalla."; `capturar_evidencia` con un hilo que lanza → `False` y evento, sin excepción; `_procesar_comando_manual`/`_on_hipotesis_voz`/botones con un `Jarvis` que lanza → evento `[ERROR]`, sin excepción; con el arranque diferido sin ejecutar, `deteccion_amenaza_activa` es `True`, "activa" no arranca un segundo detector y "apaga" cancela el arranque diferido; tras `_alternar_voz(False)` y tras `detener()`, emitir `hipotesis_reconocidas` no ejecuta nada.
- [ ] Implementar; suite; commit `fix: el controlador falla cerrado, no deja excepciones en slots y desconecta el hilo de voz`.

### Task 6: Documentación (fila 24)
**Files:** `app/views/dashboard_view.py`, `docs/resultados/prueba_manual_jarvis_1c.md`; test `tests/views/test_manual_jarvis.py`.
- [ ] Test (rojo): el manual no contiene "olívidalo" y dice "ninguna frase hablada" en la calibración; la lista de prueba manual 1C también. Corregir; suite; commit `docs: manual y lista de prueba corregidos`.

## Cierre
Revisión final independiente de toda la rama (Opus), una sola pasada de correcciones con RED→GREEN, merge solo con la decisión del usuario.
