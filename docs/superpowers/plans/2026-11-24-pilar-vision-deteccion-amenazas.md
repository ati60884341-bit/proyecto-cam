# Pilar 1 — Detección de Amenazas por Visión — Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a trained-model (YOLO) weapon/threat detector to CAM's live camera feed, wired into the existing incident/evidence/Telegram pipeline, with a live bounding-box overlay and a formal precision/recall/F1 evaluation.

**Architecture:** A new `DetectorAmenazaThread` (QThread, one shared instance for all 4 zones) consumes frames fed by each `CamaraThread`, runs a fine-tuned YOLO model, and emits detections per zone with a 15s per-zone cooldown. `MonitoreoController` wires it in (always-on, with an off switch), turns a detection into an "Amenaza" incident using the same evidence pipeline sabotage already uses (photo + 8s buffered video), and draws the last detection's boxes on the live video. A separate, non-UI training/evaluation pipeline (plain scripts) produces the model weights and the metrics report that becomes the thesis results chapter.

**Tech Stack:** Python, PyQt6, OpenCV, SQL Server via pyodbc (existing). New: `ultralytics` (YOLO + torch) for inference/training, `pytest` (new — project currently has no test suite) for the new logic.

**Spec:** [docs/specs/2026-11-24-pilar-vision-deteccion-amenazas-design.md](../specs/2026-11-24-pilar-vision-deteccion-amenazas-design.md)

## Global Constraints

- No new hardware budget; must run on the existing PC, possibly without a dedicated GPU.
- Existing stack only: Python, PyQt6, pyodbc, the MVC layout already in `app/`.
- Only the "Ingreso" zone has a real camera; the other 3 are simulated RTSP with no signal — real precision/recall evaluation only possible with Ingreso + a separate test dataset.
- Detector is **on by default**, with a checkbox to turn it off (escape valve if it causes lag).
- 15s cooldown per zone after an "Amenaza" incident fires, mirroring sabotage's existing cooldown.
- Evidence package for "Amenaza" = photo + 8s buffered video, same shape as sabotage (not panic's photo-only).
- "Amenaza" gets the same evidence-deletion lock as "Panico" (chain of custody).
- Live bounding box + class label drawn on the monitoring feed when the model detects something.

## Review Focus

- Ultralytics not installed or weights file missing → app must keep working (degrade with a `no_disponible` signal, like the mediapipe/pyaudio fallbacks already do), never crash. Covered in Task 3.
- A weapon stays in frame for minutes → cooldown must prevent one incident/evidence/Telegram message per processed frame for the whole duration. Covered in Task 3.
- A simulated zone with no real video feeding empty/stale frames into the shared detector queue must not crash the detector thread. Covered in Task 3.
- Turning the detection checkbox off while cameras are connected must disconnect `frame_listo` from the detector cleanly, with no dangling connection that breaks a later reconnect. Covered in Task 4.
- Drawing the overlay box must not corrupt the frame object also used for the evidence buffer/video (same object reference from `frame_listo`). Covered in Task 5.

---

### Task 1: Base de datos — "Amenaza" como tipo válido y protegido

**Files:**
- Modify: `db/01_schema.sql:81` (CHECK constraint on `cam.Incidencias.Tipo`)
- Modify: `db/02_triggers.sql:40-55` (`trg_RegistroNuevaIncidencia`)
- Create: `db/05_alter_amenaza.sql` (migration for an already-created database)
- Modify: `db/04_test_triggers.sql` (append test 7)

**Interfaces:**
- Produces: `cam.Incidencias.Tipo` accepts `'Amenaza'`; `trg_RegistroNuevaIncidencia` inserts into `cam.AlertasPanico` for both `'Panico'` and `'Amenaza'`, which `trg_BloqueoBorradoEvidencias` already keys off of (no change needed there).

- [ ] **Step 1: Update the CHECK constraint for fresh installs**

In `db/01_schema.sql:81`, add `N'Amenaza'` to the `Tipo` CHECK list:
`CHECK (Tipo IN (N'Sabotaje', N'Panico', N'Fatiga', N'Manual', N'ComandoVoz', N'Amenaza'))`.

- [ ] **Step 2: Extend the custody-lock trigger**

In `db/02_triggers.sql`, change `trg_RegistroNuevaIncidencia`'s `WHERE i.Tipo = N'Panico'` to `WHERE i.Tipo IN (N'Panico', N'Amenaza')`. `CREATE OR ALTER` makes this safe to re-run.

- [ ] **Step 3: Write the migration for existing databases**

Create `db/05_alter_amenaza.sql`: look up the existing unnamed CHECK constraint on `cam.Incidencias.Tipo` via `sys.check_constraints` joined to `sys.columns`/`sys.tables`, drop it with dynamic SQL, then `ALTER TABLE cam.Incidencias ADD CONSTRAINT CK_Incidencias_Tipo CHECK (Tipo IN (N'Sabotaje', N'Panico', N'Fatiga', N'Manual', N'ComandoVoz', N'Amenaza'))`. End the script by re-running the updated `CREATE OR ALTER TRIGGER cam.trg_RegistroNuevaIncidencia` from Step 2 (idempotent).

- [ ] **Step 4: Add the regression test**

Append to `db/04_test_triggers.sql`, mirroring tests 1-2:
```sql
----test 7: incidencia de amenaza -> debe crear AlertasPanico y bloquear borrado----
INSERT INTO cam.Incidencias (IdZona, Tipo, Descripcion) VALUES (3, N'Amenaza', N'Prueba de deteccion de amenaza');
SELECT * FROM cam.AlertasPanico WHERE IdZona = 3;

INSERT INTO cam.Evidencias (IdZona, RutaArchivo, TipoArchivo, HashSHA256)
VALUES (3, N'evidencias/test_amenaza.jpg', N'Foto', REPLICATE('b', 64));

BEGIN TRY
    DELETE FROM cam.Evidencias WHERE IdZona = 3;
    PRINT 'ERROR: el borrado NO debio permitirse';
END TRY
BEGIN CATCH
    PRINT 'OK: borrado de evidencia de amenaza bloqueado -> ' + ERROR_MESSAGE();
END CATCH
```

- [ ] **Step 5: Run and verify**

Run: `sqlcmd -S localhost -E -C -i db/05_alter_amenaza.sql` then `sqlcmd -S localhost -E -C -i db/04_test_triggers.sql`.
Expected: test 7 prints `OK: borrado de evidencia de amenaza bloqueado -> ...`.

- [ ] **Step 6: Commit**

```bash
git add db/01_schema.sql db/02_triggers.sql db/05_alter_amenaza.sql db/04_test_triggers.sql
git commit -m "feat(db): Amenaza como tipo de incidencia protegido por cadena de custodia"
```

---

### Task 2: Generalizar la exportación de evidencia en `CamaraThread`

**Files:**
- Modify: `app/services/camera_service.py`
- Test: `tests/services/test_camera_service.py` (new)

**Interfaces:**
- Produces: `CamaraThread.exportar_evidencia(prefijo: str) -> tuple[str | None, str | None]` — returns `(ruta_foto, ruta_video)`, or `(None, None)` if the buffer is empty. Used by Task 4.

- [ ] **Step 1: Write the failing test**

```python
def test_exportar_evidencia_devuelve_rutas_foto_y_video(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.camera_service.EVIDENCIAS_DIR", str(tmp_path))
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")
    for _ in range(5):
        hilo._buffer.append(np.zeros((10, 10, 3), dtype=np.uint8))
    ruta_foto, ruta_video = hilo.exportar_evidencia("prueba")
    assert os.path.exists(ruta_foto)
    assert os.path.exists(ruta_video)

def test_exportar_evidencia_devuelve_none_sin_buffer():
    hilo = CamaraThread(1, "Ingreso", "cam1", "USB", "0")
    assert hilo.exportar_evidencia("prueba") == (None, None)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/services/test_camera_service.py -v`
Expected: FAIL (`AttributeError: 'CamaraThread' object has no attribute 'exportar_evidencia'`).

- [ ] **Step 3: Implement `exportar_evidencia`**

Extract the body of `_exportar_evidencia_sabotaje` (frame selection, `.jpg` write, `.avi` write) into `exportar_evidencia(self, prefijo)`, replacing the hardcoded `f"sabotaje_{self.zona}_{marca_tiempo}"` with `f"{prefijo}_{marca_tiempo}"`, returning `(ruta_foto, ruta_video)` (or `(None, None)` if `self._buffer` is empty). `_exportar_evidencia_sabotaje` becomes:
```python
def _exportar_evidencia_sabotaje(self):
    ruta_foto, ruta_video = self.exportar_evidencia(f"sabotaje_{self.zona}")
    if ruta_foto:
        self.sabotaje_detectado.emit(self.zona, ruta_video, ruta_foto)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/services/test_camera_service.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/services/camera_service.py tests/services/test_camera_service.py
git commit -m "refactor: generalizar exportacion de evidencia de CamaraThread"
```

---

### Task 3: `DetectorAmenazaThread` — detección por modelo, cooldown, cola compartida

**Files:**
- Create: `app/services/amenaza_service.py`
- Modify: `app/config.py` (add `RUTA_MODELO_AMENAZAS`, `UMBRAL_CONFIANZA_AMENAZA`, `COOLDOWN_AMENAZA_SEG`)
- Modify: `requirements.txt` (add `ultralytics`, `pytest`)
- Test: `tests/services/test_amenaza_service.py` (new)

**Interfaces:**
- Consumes: `app.config.RUTA_MODELO_AMENAZAS`, `UMBRAL_CONFIANZA_AMENAZA`, `COOLDOWN_AMENAZA_SEG`.
- Produces: `class DetectorAmenazaThread(QThread)` with:
  - `alimentar_frame(zona: str, frame)` — callable from any thread.
  - `amenaza_detectada = pyqtSignal(str, list)` — `(zona, detecciones)`, each detection a `dict(clase: str, confianza: float, caja: tuple[int,int,int,int])`.
  - `no_disponible = pyqtSignal(str)`.
  - `detener()`.
  - Used by Task 4: `_en_cooldown(zona) -> bool`, `_marcar_disparo(zona) -> None` (private but exercised directly in tests).

- [ ] **Step 1: Write the failing cooldown test**

```python
def test_en_cooldown_bloquea_disparos_repetidos_misma_zona():
    detector = DetectorAmenazaThread()
    assert not detector._en_cooldown("Ingreso")
    detector._marcar_disparo("Ingreso")
    assert detector._en_cooldown("Ingreso")
    assert not detector._en_cooldown("Patio")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/services/test_amenaza_service.py -v`
Expected: FAIL (class/methods don't exist).

- [ ] **Step 3: Implement cooldown bookkeeping**

In `app/services/amenaza_service.py`, create `DetectorAmenazaThread(QThread)` with `self._ultimo_disparo: dict[str, float] = {}` in `__init__`, and `_en_cooldown(self, zona)` returning `(time.time() - self._ultimo_disparo.get(zona, 0.0)) < COOLDOWN_AMENAZA_SEG`, `_marcar_disparo(self, zona)` setting `self._ultimo_disparo[zona] = time.time()`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/services/test_amenaza_service.py -v`
Expected: PASS

- [ ] **Step 5: Write the failing queue test**

```python
def test_alimentar_frame_descarta_el_mas_viejo_cuando_la_cola_esta_llena():
    detector = DetectorAmenazaThread()
    maxsize = detector._cola.maxsize
    for i in range(maxsize):
        detector.alimentar_frame("Ingreso", i)
    detector.alimentar_frame("Ingreso", "nuevo")
    vistos = [detector._cola.get_nowait() for _ in range(maxsize)]
    assert "nuevo" in vistos
    assert len(vistos) == maxsize
```

- [ ] **Step 6: Run, then implement `alimentar_frame`**

Run `pytest`, confirm FAIL, then add `self._cola = queue.Queue(maxsize=4)` in `__init__` and `alimentar_frame(self, zona, frame)` copying `DetectorPanicoThread.alimentar_frame`'s drop-oldest-on-full pattern, queuing `(zona, frame)` tuples. Run again, confirm PASS.

- [ ] **Step 7: Write the failing graceful-degradation test**

```python
def test_no_disponible_si_ultralytics_no_instalado(monkeypatch):
    monkeypatch.setattr("app.services.amenaza_service.DISPONIBLE", False)
    detector = DetectorAmenazaThread()
    mensajes = []
    detector.no_disponible.connect(mensajes.append)
    detector.run()
    assert len(mensajes) == 1
```

- [ ] **Step 8: Run test to verify it fails, then implement `run()`**

Mirror `DetectorPanicoThread.run()`'s structure: module-level `try: from ultralytics import YOLO; DISPONIBLE = True except ImportError: DISPONIBLE = False`. In `run()`: if not `DISPONIBLE` or not `os.path.exists(RUTA_MODELO_AMENAZAS)`, emit `no_disponible` with an explanatory message and return. Otherwise load `YOLO(RUTA_MODELO_AMENAZAS)` once, then loop while `self._activo`: `zona, frame = self._cola.get(timeout=0.5)` (catch `queue.Empty`, `continue`); run `resultado = modelo(frame, conf=UMBRAL_CONFIANZA_AMENAZA, verbose=False)[0]`; build `detecciones` from `resultado.boxes` (`clase=modelo.names[int(caja.cls)]`, `confianza=float(caja.conf)`, `caja=tuple(int(v) for v in caja.xyxy[0])`); if `detecciones` and not `self._en_cooldown(zona)`: `self._marcar_disparo(zona)`; `self.amenaza_detectada.emit(zona, detecciones)`.

Run: `pytest tests/services/test_amenaza_service.py -v`
Expected: PASS (all tests in this file).

- [ ] **Step 9: Add config and dependencies**

In `app/config.py`: `RUTA_MODELO_AMENAZAS = os.path.join(BASE_DIR, "modelos", "amenazas_best.pt")`, `UMBRAL_CONFIANZA_AMENAZA = 0.5`, `COOLDOWN_AMENAZA_SEG = 15.0`. In `requirements.txt`: add `ultralytics` and `pytest`.

- [ ] **Step 10: Commit**

```bash
git add app/services/amenaza_service.py app/config.py requirements.txt tests/services/test_amenaza_service.py
git commit -m "feat: DetectorAmenazaThread con cooldown por zona y degradacion sin ultralytics"
```

---

### Task 4: Conectar el detector en `MonitoreoController` (siempre activo, 4 zonas, incidencia + evidencia + Telegram)

**Files:**
- Modify: `app/controllers/monitoreo_controller.py`
- Test: `tests/controllers/test_monitoreo_controller_amenaza.py` (new)

**Interfaces:**
- Consumes: Task 2's `CamaraThread.exportar_evidencia(prefijo)`; Task 3's `DetectorAmenazaThread` (`amenaza_detectada`, `no_disponible`, `alimentar_frame`, `detener`).
- Produces: `MonitoreoController._on_amenaza_detectada(zona: str, detecciones: list)`; `MonitoreoController._alternar_deteccion_amenaza(activar: bool)` (wired to the view signal added in Task 5).

- [ ] **Step 1: Write the failing incident test**

```python
def test_on_amenaza_detectada_crea_incidencia_y_evidencia_foto_video(monkeypatch, tmp_path):
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])  # __init__ llama esto; evita tocar la BD real
    vista = _VistaFalsa()
    controlador = MonitoreoController(vista, {"IdUsuario": 1}, [], lambda: None)
    controlador.zonas_por_nombre = {"Ingreso": {"IdZona": 1}}
    foto = tmp_path / "f.jpg"; foto.write_bytes(b"x")
    video = tmp_path / "v.avi"; video.write_bytes(b"x")
    hilo_falso = types.SimpleNamespace(exportar_evidencia=lambda prefijo: (str(foto), str(video)))
    controlador.hilos_camara = {"Ingreso": hilo_falso}

    llamadas_incidencia = []
    monkeypatch.setattr("app.models.incidencia_model.crear",
                         lambda *a, **k: llamadas_incidencia.append((a, k)) or 99)
    llamadas_evidencia = []
    monkeypatch.setattr("app.models.evidencia_model.crear",
                         lambda *a, **k: llamadas_evidencia.append((a, k)) or 1)
    monkeypatch.setattr("app.services.hash_service.firmar_archivo", lambda ruta: "hash")
    monkeypatch.setattr("app.services.telegram_service.enviar_foto_async", lambda *a, **k: None)

    controlador._on_amenaza_detectada("Ingreso", [{"clase": "pistola", "confianza": 0.9, "caja": (1, 2, 3, 4)}])

    assert llamadas_incidencia[0][0][1] == "Amenaza"
    assert llamadas_incidencia[0][1]["severidad"] == "Critica"
    assert len(llamadas_evidencia) == 2  # Foto + Video
```
(`_VistaFalsa` is a small `QObject` stub in the test file exposing the Qt signals `MonitoreoController.__init__` connects to, so construction doesn't fail.)

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/controllers/test_monitoreo_controller_amenaza.py -v`
Expected: FAIL (`AttributeError: no attribute '_on_amenaza_detectada'`).

- [ ] **Step 3: Implement `_on_amenaza_detectada`**

Mirror `_on_sabotaje`'s structure: resolve `zona_info = self.zonas_por_nombre.get(zona)`, `hilo = self.hilos_camara.get(zona)`; `ruta_foto, ruta_video = hilo.exportar_evidencia(f"amenaza_{zona}") if hilo else (None, None)`; build `descripcion` listing detected classes (e.g. `", ".join(sorted({d['clase'] for d in detecciones}))`); call `incidencia_model.crear(zona_info["IdZona"], "Amenaza", descripcion, id_camara=..., id_turno=self.obtener_turno_actual(), severidad="Critica")`; same `for ruta, tipo in [(ruta_foto, "Foto"), (ruta_video, "Video")]` evidence-saving loop as `_on_sabotaje`; `QApplication.beep()`; `telegram_service.enviar_foto_async(ruta_foto, f"🔫 AMENAZA detectada en {zona}: {descripcion}\nSHA-256: {hash_foto}", al_terminar=self._puente_telegram.resultado.emit)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/controllers/test_monitoreo_controller_amenaza.py -v`
Expected: PASS

- [ ] **Step 5: Write the failing start/stop test**

```python
def test_detector_amenaza_arranca_por_defecto_y_se_puede_apagar(monkeypatch):
    clases_creadas = []
    class _DetectorFalso:
        def __init__(self): clases_creadas.append(self); self.detenido = False
        def start(self): pass
        def detener(self): self.detenido = True
        amenaza_detectada = types.SimpleNamespace(connect=lambda *a: None)
        no_disponible = types.SimpleNamespace(connect=lambda *a: None)
    monkeypatch.setattr("app.controllers.monitoreo_controller.DetectorAmenazaThread", _DetectorFalso)
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])  # __init__ llama esto; evita tocar la BD real

    vista = _VistaFalsa()
    controlador = MonitoreoController(vista, {"IdUsuario": 1}, [], lambda: None)
    QApplication.processEvents()  # corre el QTimer.singleShot del arranque serializado

    assert controlador.detector_amenaza is not None
    controlador._alternar_deteccion_amenaza(False)
    assert controlador.detector_amenaza is None
    assert clases_creadas[0].detenido
```

- [ ] **Step 6: Run test to verify it fails**

Run: `pytest tests/controllers/test_monitoreo_controller_amenaza.py -v`
Expected: FAIL

- [ ] **Step 7: Wire the detector into `MonitoreoController`**

In `__init__`: add `self.detector_amenaza = None` and a new class constant `PASO_ARRANQUE_AMENAZA_SEG = 2.5`; after the existing camera-startup loop, call `self._programar_arranque_nativo(self._iniciar_detector_amenaza, paso_seg=self.PASO_ARRANQUE_AMENAZA_SEG)`. Add `_iniciar_detector_amenaza(self)`: create `DetectorAmenazaThread()`, connect `amenaza_detectada` to `self._on_amenaza_detectada`, connect `no_disponible` to `lambda msg: self.view.registrar_evento(f"[AMENAZA] {msg}")`, connect every zone's existing `frame_listo` in `self.hilos_camara` to `self.detector_amenaza.alimentar_frame` (via a `zona=zona` default-arg lambda, same style as the panic wiring), `.start()`. In `_iniciar_hilo_camara`, after starting a camera thread, also connect its `frame_listo` to `self.detector_amenaza.alimentar_frame` when `self.detector_amenaza` already exists (mirrors the existing Ingreso+`detector_panico` special case, but for every zone). Add `_alternar_deteccion_amenaza(self, activar)` mirroring `_alternar_deteccion_gesto`: if turning off, disconnect each camera thread's `frame_listo` from `self.detector_amenaza.alimentar_frame`, call `.detener()`, `finished.connect(deleteLater)`, set `self.detector_amenaza = None`; if turning on and it's `None`, call `_iniciar_detector_amenaza()` directly (no need to re-serialize, cameras are already running). Wire `self.view.deteccion_amenaza_alternada.connect(self._alternar_deteccion_amenaza)` in the signal-connection block. Update `detener()` to also stop `self.detector_amenaza` if set.

- [ ] **Step 8: Run test to verify it passes**

Run: `pytest tests/controllers/test_monitoreo_controller_amenaza.py -v`
Expected: PASS

- [ ] **Step 9: Commit**

```bash
git add app/controllers/monitoreo_controller.py tests/controllers/test_monitoreo_controller_amenaza.py
git commit -m "feat: conectar DetectorAmenazaThread a las 4 zonas, siempre activo con interruptor"
```

---

### Task 5: UI — casilla de apagado y recuadro en vivo

**Files:**
- Modify: `app/views/dashboard_view.py` (new `QCheckBox` + `deteccion_amenaza_alternada` signal)
- Modify: `app/controllers/monitoreo_controller.py` (`_on_frame` draws cached boxes; new `_dibujar_detecciones` helper; `_on_amenaza_detectada` caches the latest detections)
- Modify: `app/config.py` (add `VENCIMIENTO_RECUADRO_SEG`)
- Test: `tests/controllers/test_monitoreo_controller_overlay.py` (new)

**Interfaces:**
- Produces: module-level `_dibujar_detecciones(frame_bgr, detecciones: list) -> frame_bgr` in `monitoreo_controller.py`.
- Consumes: Task 4's `_on_amenaza_detectada` (extended here to also populate `self._ultimas_detecciones`).

- [ ] **Step 1: Write the failing drawing test**

```python
def test_dibujar_detecciones_no_falla_y_conserva_tamano():
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    resultado = _dibujar_detecciones(frame, [{"clase": "cuchillo", "confianza": 0.8, "caja": (10, 10, 50, 50)}])
    assert resultado.shape == frame.shape
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/controllers/test_monitoreo_controller_overlay.py -v`
Expected: FAIL (function doesn't exist).

- [ ] **Step 3: Implement `_dibujar_detecciones`**

In `monitoreo_controller.py`, add a module-level function that, for each detection, draws `cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)` and `cv2.putText(frame, f"{clase} {confianza:.0%}", (x1, max(0, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)`, returning `frame`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/controllers/test_monitoreo_controller_overlay.py -v`
Expected: PASS

- [ ] **Step 5: Write the failing expiry test**

```python
def test_on_frame_dibuja_solo_detecciones_recientes(monkeypatch):
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [])  # __init__ llama esto; evita tocar la BD real
    vista = _VistaFalsa()
    controlador = MonitoreoController(vista, {"IdUsuario": 1}, [], lambda: None)
    llamadas = []
    monkeypatch.setattr("app.controllers.monitoreo_controller._dibujar_detecciones",
                         lambda frame, d: llamadas.append(d) or frame)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)

    controlador._ultimas_detecciones["Ingreso"] = (time.time(), [{"clase": "pistola", "confianza": 0.9, "caja": (0, 0, 1, 1)}])
    controlador._on_frame("Ingreso", frame)
    assert len(llamadas) == 1

    controlador._ultimas_detecciones["Ingreso"] = (time.time() - 5, [{"clase": "pistola", "confianza": 0.9, "caja": (0, 0, 1, 1)}])
    controlador._on_frame("Ingreso", frame)
    assert len(llamadas) == 1  # vencida: no se vuelve a llamar
```

- [ ] **Step 6: Run test to verify it fails**

Run: `pytest tests/controllers/test_monitoreo_controller_overlay.py -v`
Expected: FAIL

- [ ] **Step 7: Implement the overlay in `_on_frame`, and cache detections**

Add `self._ultimas_detecciones: dict[str, tuple[float, list]] = {}` in `__init__`. In `_on_amenaza_detectada` (Task 4), add `self._ultimas_detecciones[zona] = (time.time(), detecciones)`. In `_on_frame`, right after receiving `frame` and **before** `_aplicar_zoom` (detections are in the un-zoomed frame's coordinates): `ts_detecciones = self._ultimas_detecciones.get(zona)`; if present and `time.time() - ts_detecciones[0] < VENCIMIENTO_RECUADRO_SEG`, do `frame = _dibujar_detecciones(frame.copy(), ts_detecciones[1])` — **the `.copy()` is required**: `frame` here is the same object `CamaraThread` already appended into its own evidence buffer, and drawing in place would corrupt future evidence captures. Add `VENCIMIENTO_RECUADRO_SEG = 1.5` to `app/config.py`.

- [ ] **Step 8: Run test to verify it passes**

Run: `pytest tests/controllers/test_monitoreo_controller_overlay.py -v`
Expected: PASS

- [ ] **Step 9: Add the checkbox to the dashboard view**

In `app/views/dashboard_view.py`: add `deteccion_amenaza_alternada = pyqtSignal(bool)` next to `deteccion_gesto_alternada`; in the same panel as `chk_gesto`, add:
```python
self.chk_amenaza = QCheckBox("Deteccion de amenazas activa (desmarcar para apagar)")
self.chk_amenaza.setChecked(True)
self.chk_amenaza.toggled.connect(self.deteccion_amenaza_alternada.emit)
p.addWidget(self.chk_amenaza)
self.lbl_estado_amenaza = QLabel("Deteccion de amenazas: activa")
p.addWidget(self.lbl_estado_amenaza)
```

- [ ] **Step 10: Run the full test suite**

Run: `pytest -v`
Expected: all tests PASS.

- [ ] **Step 11: Commit**

```bash
git add app/views/dashboard_view.py app/controllers/monitoreo_controller.py app/config.py tests/controllers/test_monitoreo_controller_overlay.py
git commit -m "feat: casilla para apagar deteccion de amenazas y recuadro en vivo"
```

---

### Task 6: Entrenamiento y evaluación formal del modelo

**Files:**
- Create: `scripts/preparar_dataset_amenazas.py`
- Create: `scripts/entrenar_amenazas.py`
- Create: `scripts/evaluar_amenazas.py`
- Create: `docs/resultados/evaluacion_amenazas.md` (generated output)
- Modify: `.gitignore` (ignore `modelos/*.pt` and `dataset/`)

**Interfaces:**
- Produces: `modelos/amenazas_best.pt`, the file `app.config.RUTA_MODELO_AMENAZAS` already points to (Task 3). No app code depends on this task to run — `DetectorAmenazaThread` degrades gracefully if the file is absent.

- [ ] **Step 1: Pick dataset(s)**

Choose one or more datasets from the spec's candidate list (Roboflow Universe, YOLO format, CC BY 4.0); record the exact URL and license used as a comment at the top of `preparar_dataset_amenazas.py`.

- [ ] **Step 2: Write `preparar_dataset_amenazas.py`**

Organize the downloaded images/labels into `dataset/train`, `dataset/val`, `dataset/test` (YOLO layout) and write `dataset/data.yaml` listing the classes (`pistola`, `cuchillo`, optionally `rifle`).

- [ ] **Step 3: Run and manually verify**

Run: `python scripts/preparar_dataset_amenazas.py`
Expected: `dataset/train/images`, `dataset/val/images` are non-empty; `dataset/data.yaml` lists the right classes.

- [ ] **Step 4: Write `entrenar_amenazas.py`**

Use `ultralytics.YOLO("yolov8n.pt").train(data="dataset/data.yaml", epochs=<arg>, imgsz=640)`; copy the resulting `runs/detect/train/weights/best.pt` to `modelos/amenazas_best.pt`.

- [ ] **Step 5: Smoke test with a tiny subset**

Run: `python scripts/entrenar_amenazas.py --epochs 1 --subset 20`
Expected: finishes without error; `modelos/amenazas_best.pt` exists.

- [ ] **Step 6: Run the full training**

Run: `python scripts/entrenar_amenazas.py --epochs <chosen>` on the full dataset. This is the research/compute step, not a correctness check.

- [ ] **Step 7: Write `evaluar_amenazas.py`**

Load `modelos/amenazas_best.pt`, run inference over `dataset/test`, compute precision/recall/F1 and a confusion matrix; if `dataset/test` has `luz_buena/` and `luz_mala/` subfolders, repeat the metrics per subfolder. Write the results to `docs/resultados/evaluacion_amenazas.md`.

- [ ] **Step 8: Run and verify**

Run: `python scripts/evaluar_amenazas.py`
Expected: `docs/resultados/evaluacion_amenazas.md` exists and contains the metrics tables.

- [ ] **Step 9: Confirm the running app picks up the real model**

Start the app; confirm the monitoring log no longer shows `[AMENAZA] ... no esta instalado` / `no esta disponible`.

- [ ] **Step 10: Commit**

```bash
echo "modelos/*.pt" >> .gitignore
echo "dataset/" >> .gitignore
git add scripts/preparar_dataset_amenazas.py scripts/entrenar_amenazas.py scripts/evaluar_amenazas.py docs/resultados/evaluacion_amenazas.md .gitignore
git commit -m "feat: pipeline de entrenamiento y evaluacion formal del detector de amenazas"
```
