# Fusión de `main` (interfaz animada, Imou, IA de personas, app móvil) con `master` (pilar 1, Jarvis, radar) — Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes. Pendiente solo la verificacion manual con hardware: `docs/resultados/prueba_manual_fusion.md`.

> **Para quien ejecute:** usar superpowers:executing-plans (modo nativo). Los pasos usan casillas `- [ ]`.

**Meta:** una sola base de código con TODO lo de `main` (15–17 nov) y TODO lo de `master` (24–29 nov), sin perder la interfaz animada del usuario.

**Spec:** no hay spec aparte: lo pidió el usuario («no se ven mis cambios… haz lo recomendado»: traer lo de `main` a la base actual, por partes y con pruebas).

## Hallazgos que fijan el diseño

- `master` nació el 24-nov como una copia de la «versión feria» que es casi idéntica al **primer commit de `main` (`4a30d08`, 30-oct)**: solo difieren 7 archivos de `app/` y `db/`. El resto de `main` (Radar animado, DVR/NVR, Imou, IA de personas, mapa, QR, PySide6, app Flutter, API) nunca llegó a esta carpeta.
- Por eso git los ve como historias sin relación. **Con `4a30d08` como base explícita** (`git read-tree -m 4a30d08 master origin/main` + `git merge-index -o git-merge-one-file -a`) la fusión de prueba dio solo **22 archivos con ~70 bloques en conflicto** (21 se fusionan solos), no 41.
- `main` usa **PySide6** (59 archivos); `master` usa **PyQt6** (28 archivos + `conftest.py` + 17 tests). El venv actual NO tiene PySide6, ni fastapi/uvicorn/pyjwt.
- `main` tiene su **propio radar animado** (`RadarAnimado`, `PanelMiRed`, tarjetas de equipo) en `app/views/radar_view.py` y `app/controllers/radar_controller.py`; `master` tiene el radar de la Fase 1 (motor `app/deteccion/`, tabla, credenciales, modo demostración). Ambos archivos chocan.

## Global Constraints

- Se **conserva la interfaz de `main`** (animaciones, tarjetas, login QR, inicio, mapa). Lo nuevo de `master` se adapta a ella, no al revés.
- Framework final: **PySide6** (lo de `main`; menos que convertir y la app móvil lo asume). Nada de PyQt6 en el árbol final ni en `requirements.txt`.
- Nada de lo de `master` se pierde: pilar 1 (amenazas), Jarvis (reglas, ronda, alias, reporte PDF, Telegram), radar (motor, categorías, credenciales, demo). Nada de lo de `main` se pierde: Imou nube, IA de personas, línea virtual, mapa, QR, API móvil, manuales, DVR, rebobinado, simulacros.
- Historia: el resultado es un **commit de fusión con dos padres** (`master` y `origin/main`) en la rama `fusion`; así subir a `main` es un avance normal (**sin force-push**).
- Scripts SQL: los de `main` y los de `master` se reúnen en orden único; cada uno se puede correr sobre una BD existente (los de `master`: 07 y 08 siguen siendo opcionales).
- Sin red en pruebas; el tiempo de la suite sigue razonable (< 5 min).

## Review Focus

- Una cámara agregada por el radar nuevo **sigue arrancando video** y aparece en el dashboard animado de `main`.
- Un comando de voz de `main` (Imou, presets por número, rebobinado, simulacro) **sigue funcionando por Jarvis** y no queda tapado por sus reglas de seguridad (riesgo/confirmación).
- La IA de personas de `main` y el detector de amenazas del pilar 1 **no se pisan** (un hilo, un recuadro en vivo, una cadena de custodia).
- La app arranca con y sin SQL Server/ultralytics/mediapipe (degrada con aviso, no con traza).
- Archivos con CRLF/LF mezclados no ensucian el diff ni rompen scripts SQL.

---

### Tarea 1: Fusión mecánica con base explícita

**Files:** todos (índice); crea commit de fusión en la rama `fusion`.

**Interfaces:** Produces: rama `fusion` = árbol fusionado, con marcas de conflicto ya resueltas **solo** en los 21 archivos que se fusionan solos; los 22 con conflicto quedan para las tareas 2–3.

- [ ] **Paso 1:** en la rama `fusion`, `git read-tree -m -u 4a30d08 master origin/main` y `git merge-index -o git-merge-one-file -a`; anotar la lista de archivos con marcas (`grep -l '^<<<<<<< '`).
- [ ] **Paso 2:** instalar en el venv `PySide6`, `fastapi`, `uvicorn[standard]`, `pyjwt` (versiones fijadas en `requirements.txt`); quitar `PyQt6` de `requirements.txt`.
- [ ] **Paso 3:** sin commitear aún, crear el script de apoyo `scripts/fusion/convertir_pyqt6.py` (ver Tarea 3) y la lista de archivos en conflicto.

### Tarea 2: Resolver conflictos de datos y configuración

**Files:** `.gitignore`, `README.md`, `requirements.txt`, `db/01_schema.sql`, `db/02_triggers.sql`, `db/04_test_triggers.sql`, `app/config.py` si aparece.

- [ ] **Paso 1:** `requirements.txt` = unión de ambos (PySide6, fastapi, uvicorn, pyjwt, qrcode, ultralytics==8.4.218, pyyaml, matplotlib…), sin `PyQt6`.
- [ ] **Paso 2:** `db/*.sql`: conservar el esquema de `main` (tablas Dispositivo DVR, BitácoraSitio, PerfilSitio, etc.) **más** el tipo de incidencia `Amenaza` y su protección de custodia de `master`; verificar que cada script sea re-ejecutable (`IF NOT EXISTS`). Probar con `sqlcmd`/pyodbc si hay SQL Server; si no, anotarlo como no verificado.
- [ ] **Paso 3:** `README.md`: conservar las secciones de ambos en orden lógico; numeración única.
- [ ] **Paso 4:** `.gitignore`: unión.

### Tarea 3: PyQt6 → PySide6 en el código de `master`

**Files:** los 28 archivos con `PyQt6` (`app/controllers/{radar_controller,...}`, `app/services/*`, `app/views/*`), `conftest.py`, 17 tests; crea `scripts/fusion/convertir_pyqt6.py`.

**Interfaces:** Produces: `convertir_pyqt6.py ARCHIVO...` (reemplaza `PyQt6`→`PySide6`, `pyqtSignal`→`Signal`, `pyqtSlot`→`Slot`, `pyqtProperty`→`Property`, `QtCore.pyqt*`; avisa de `exec_`, `QAction` movido a `QtGui`, `sip`, enums sin ámbito).

- [ ] **Paso 1:** prueba (rojo): `tests/test_sin_pyqt6.py::test_no_queda_pyqt6` — ningún `.py`/`.spec`/`requirements.txt` fuera de `venv/` contiene `PyQt6`.
- [ ] **Paso 2:** escribir y ejecutar el conversor; revisar a mano lo que avisa.
- [ ] **Paso 3:** `pytest tests -q -x` en grupos (`tests/deteccion`, `tests/jarvis`, `tests/views`, `tests/controllers`, resto); corregir diferencias de PySide6 (señales con nombre, `QMessageBox` mockeado, `QThread.wait`, `QPixmap`/SVG).

### Tarea 4: Resolver conflictos de código (los 15 archivos de `app/`)

**Files (por orden de dificultad):** `monitoreo_controller.py` (12 bloques), `dashboard_view.py` (6), `camaras_view.py` (6), `camara_controller.py` (5), `voice_service.py` (4), `telegram_controller.py` (4), `camera_service.py` (3), y 1 bloque en `main_window.py`, `evidencias_view.py`, `incidencias_view.py`, `zona_frame.py`, `incidencia_model.py`, `camara_model.py`, `app_controller.py`.

- [ ] **Paso 1:** por archivo, leer ambos lados completos y combinar: lo de `main` define la forma de la interfaz; lo de `master` se inserta como funciones/señales aparte. Reglas: ninguna señal ni método renombrado sin dejar alias; el mismo hilo de cámara aloja el detector de amenazas (`master`) y la IA de personas (`main`).
- [ ] **Paso 2:** tras cada archivo, `python -c "import ..."` y sus pruebas.
- [ ] **Paso 3:** `voice_service.py`: los comandos de `main` (Imou, presets por número, rebobinado, simulacro, manuales) se registran como acciones de Jarvis con su nivel de riesgo (ver Tarea 6); prueba de que `normalizar` y el intérprete los reconocen.

### Tarea 5: Radar — interfaz animada de `main` + motor de `master`

**Files:** `app/views/radar_view.py`, `app/controllers/radar_controller.py`, `app/views/UI/radar_animado.py`, `app/views/UI/panel_mi_red.py`, `app/views/UI/iconos_camara.py`, `app/deteccion/*`.

**Interfaces:** Consumes: `app.deteccion.escaneo.escanear`, `perfil_onvif.perfilar`, `registro_camaras_service.*`, `demo.*` (`master`). Produces: `RadarView` de `main` (animación + tarjetas) que muestra IP, marca, modelo, tipo, icono por categoría, motivo, botón «Dar usuario y clave» y la casilla «Modo demostración».

- [ ] **Paso 1:** quedarse con la vista de `main` (animación, tarjetas, panel de mi red) y mover la tabla de `master` a un modo «Detalle» opcional si hace falta; conservar las señales que usa `RadarController` de `master`.
- [ ] **Paso 2:** que el escaneo de la vista de `main` llame al motor por capas de `master` (marca/modelo/tipo/acceso) en vez de su sondeo simple; si la lógica propia de `main` (por ejemplo, detección de grabadores por canales) aporta algo que el motor no tiene, portarla al motor con su prueba.
- [ ] **Paso 3:** pruebas: las 24 de modo demostración y las de controlador deben pasar contra la vista animada (adaptar solo los nombres de widgets); una prueba de humo que arma la vista animada con los 15 equipos de la demostración.

### Tarea 6: Jarvis + voz de `main` + IA de personas

**Files:** `app/jarvis/acciones.py`, `app/jarvis/interprete.py`, `app/services/voice_service.py`, `app/services/asistente_reglas.py`, `app/services/imou_cloud.py`, `app/controllers/entorno_monitoreo.py`.

- [ ] **Paso 1 (prueba):** frases de `main` («abre la cámara 3», «activa el preset 2», «rebobina cinco minutos», «controla la imou del patio») → la acción de Jarvis esperada, con su nivel de riesgo.
- [ ] **Paso 2:** registrarlas en `acciones.py`; todo lo que mueva/graba/envíe por internet (Imou nube) con el riesgo y la confirmación que corresponda; sin credenciales Imou nunca en pantalla ni en bitácora.
- [ ] **Paso 3:** `EntornoMonitoreo` expone Imou, rebobinado y simulacro; `EntornoFalso` los simula; añadir al conjunto ciego de `scripts/conjunto_ciego.py`.

### Tarea 7: Verificación y guía de prueba

**Files:** `docs/resultados/prueba_manual_fusion.md`, `README.md`.

- [ ] **Paso 1:** `pytest -q` completo: Expected: todas pasan (las ~3082 de `master` más las 19 de `main`).
- [ ] **Paso 2:** arranque de humo sin pantalla: `QT_QPA_PLATFORM=offscreen python -c "from app.main import ..."` y la ventana principal; con SQL Server apagado el programa muestra el aviso de conexión, no una traza.
- [ ] **Paso 3:** guía manual de la interfaz animada, el radar (demostración y real), Imou, IA de personas, mapa y QR; qué NO se pudo verificar.

### Tarea 8: Revisión y entrega

- [ ] **Paso 1:** un revisor nuevo en el modelo más capaz sobre el diff completo `master..fusion` y `origin/main..fusion`, con el Review Focus de arriba.
- [ ] **Paso 2:** una sola pasada de correcciones (cada una con prueba rojo→verde y suite verde).
- [ ] **Paso 3:** merge de `fusion` en `master` **solo con orden del usuario**; subir a `origin/main` como avance normal (sin force) **solo con orden del usuario**.
