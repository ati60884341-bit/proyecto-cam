# Radar Fase 2B — catálogo firmado y avisos de firmware Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que CAM pueda actualizar su catálogo de huellas desde un archivo firmado publicado en GitHub (sin confiar en nada que no verifique) y mostrar avisos de firmware como sugerencia en las tarjetas del radar.

**Architecture:** Verificación Ed25519 aislada en `app/deteccion/firma.py`; descarga, verificación, caché y selección del catálogo vigente en `app/deteccion/actualizacion.py` (descarga inyectable, sin Qt); evaluación de avisos en `app/deteccion/avisos.py`; un hilo Qt y el cableado en el radar. Todo falla hacia «me quedo con el último catálogo bueno».

**Tech Stack:** Python 3, PySide6, `cryptography` (Ed25519, dependencia nueva), `requests` (ya en uso), pytest.

**Spec:** `docs/specs/2026-12-11-radar-fase2-design.md` (sección 6) y `docs/specs/2026-11-29-deteccion-camaras-design.md` (sección 6.3). Continúa la entrega 2A (ya en `main`).

## Global Constraints

- Firma **Ed25519** con la librería `cryptography`; la clave **pública** va dentro de la app, la **privada** nunca entra al repo.
- Reglas de aceptación (spec §6): firma válida; `version` mayor que la guardada; esquema válido (`catalogo.validar`). Si algo falla o no hay internet, **se queda con el último bueno** (caché; si no hay, el incluido).
- La descarga es una petición **GET sin parámetros** y nunca envía datos de la instalación a internet. Solo `https://`, sin seguir redirecciones, con tiempo límite y tope de tamaño.
- Los avisos de firmware son **sugerencias**, nunca certezas; el catálogo incluido sigue **sin avisos** (no se inventa ninguna vulnerabilidad).
- Todo texto que venga del catálogo o de la red se muestra como texto plano y se limpia con `modelos.limpiar_texto`.
- Rutas en el repo del catálogo publicado: `catalogo/catalogo_huellas.json` y `catalogo/catalogo_huellas.json.sig` (spec §9).
- Textos de interfaz y bitácora en español. TDD. Estilo del repo: el cambio más chico que resuelve la tarea (CLAUDE.md).

## Review Focus

1. Catálogo con **firma válida pero versión menor o igual** (rollback): se ignora y se queda con el vigente (Tarea 3).
2. Firma válida pero **JSON con esquema inválido**: se rechaza entero y no toca la caché (Tarea 3).
3. Respuesta **gigante o sin fin**: se corta en el tope y no se carga entera en memoria (Tarea 3).
4. **Caché corrupta o con una firma que ya no valida** (la clave cambió): se ignora y se usa el incluido, sin excepción (Tarea 3).
5. **Sin clave pública configurada**: la actualización se desactiva con un mensaje y **no descarga nada** (Tareas 1 y 3).
6. **Firmware con formato raro** (`V5.5.82 build 190121`, vacío, sin dígitos, `N/A`) y marca con otra capitalización: no truena y compara bien (Tarea 2).
7. Un **aviso mal formado** dentro de un catálogo firmado: se rechaza el catálogo entero, como el resto del esquema (Tarea 2).
8. **Escritura de la caché interrumpida** (JSON nuevo con firma vieja): el par no valida y se ignora; nunca se usa a medias (Tarea 3).

---

### Task 1: Firma Ed25519 y herramienta del mantenedor

**Files:**
- Create: `app/deteccion/firma.py`, `scripts/firmar_catalogo.py`, `app/deteccion/datos/clave_publica_catalogo.txt` (vacío a propósito)
- Modify: `requirements.txt` (agregar `cryptography`), `.gitignore` (agregar `*.key`)
- Test: `tests/deteccion/test_firma.py`

**Interfaces:**
- Produces (en `firma.py`):
  - `RUTA_CLAVE_PUBLICA` (ruta de `datos/clave_publica_catalogo.txt`, junto al catálogo incluido).
  - `generar_par() -> tuple[bytes, bytes]`: `(privada, publica)`, 32 bytes crudos cada una.
  - `firmar(contenido: bytes, clave_privada: bytes) -> str`: firma en **base64** (texto).
  - `verificar_firma(contenido: bytes, firma_b64, clave_publica: bytes) -> bool`: `False` ante cualquier problema (base64 inválido, largo, clave inválida, firma incorrecta); nunca lanza.
  - `cargar_clave_publica(ruta: str = RUTA_CLAVE_PUBLICA) -> Optional[bytes]`: los 32 bytes decodificados del base64 del archivo, o `None` si falta, está vacío o no decodifica a 32 bytes.
- `scripts/firmar_catalogo.py`: subcomandos `generar-clave --salida RUTA` (escribe la privada en base64, imprime la pública en base64), `firmar CATALOGO --clave RUTA [--salida CARPETA]` (escribe `<nombre>.sig` en base64) y `verificar CATALOGO --firma RUTA --publica BASE64`; cada uno es una función (`generar_clave`, `firmar_archivo`, `verificar_archivo`) para poder probarla sin la línea de comandos.

- [ ] **Step 1: Escribir los tests** en `tests/deteccion/test_firma.py`:
  - `test_firma_ida_y_vuelta`: `firmar` y `verificar_firma` con un par recién generado → `True`.
  - `test_contenido_alterado_o_otra_clave_no_verifican`: un byte distinto, y la pública de otro par → `False`.
  - `test_basura_nunca_lanza`: firma no base64, firma de 10 bytes, firma `None`, clave pública de 5 bytes → `False` en todos.
  - `test_cargar_clave_publica`: archivo con la pública en base64 → los 32 bytes; archivo vacío, inexistente o con base64 de 10 bytes → `None`.
  - `test_el_archivo_de_clave_publica_del_repo_se_puede_cargar_o_esta_vacio`: `cargar_clave_publica()` devuelve `None` o 32 bytes (nunca lanza).
  - `test_el_script_firma_y_verifica_un_archivo`: con `tmp_path`, `generar_clave` → `firmar_archivo` → `verificar_archivo` da `True`, y alterar el catálogo da `False`; la clave privada **no** aparece en lo que imprime `firmar_archivo`.

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/deteccion/test_firma.py -q -p no:cacheprovider` → FAIL (módulo inexistente).

- [ ] **Step 3: Implementar** `firma.py` con `cryptography.hazmat.primitives.asymmetric.ed25519` (`Ed25519PrivateKey`, `Ed25519PublicKey.from_public_bytes`), y el script como envoltorio delgado de esas funciones. Agregar `cryptography` a `requirements.txt` y `*.key` a `.gitignore`. Instalarla en el venv: `venv/Scripts/python -m pip install cryptography`.

- [ ] **Step 4: Correr y ver que pasa** (mismo comando).

- [ ] **Step 5: Commit** `git add app/deteccion/firma.py app/deteccion/datos/clave_publica_catalogo.txt scripts/firmar_catalogo.py requirements.txt .gitignore tests/deteccion/test_firma.py && git commit -m "feat: firma Ed25519 del catalogo y herramienta del mantenedor"`

---

### Task 2: Avisos de firmware

**Files:**
- Create: `app/deteccion/avisos.py`
- Modify: `app/deteccion/catalogo.py` (validar cada aviso en `validar`)
- Test: `tests/deteccion/test_avisos.py`, `tests/deteccion/test_catalogo.py`

**Interfaces:**
- Consumes: `catalogo.Catalogo` (`.avisos: list`), `catalogo.validar`, `catalogo.CatalogoInvalido`, `modelos.limpiar_texto`.
- Produces (en `avisos.py`):
  - `evaluar(catalogo: Catalogo, marca: Optional[str], modelo: Optional[str], firmware: Optional[str]) -> dict`: `{"estado": "sin_avisos" | "aviso" | "no_evaluable", "avisos": list[dict]}`. Un aviso del catálogo es `{marca, patron_modelo, firmware_hasta, id_publico, resumen, fuente_url}`.
  - `texto_para_tarjeta(resultado: dict) -> str`: `""` si `sin_avisos`; si `no_evaluable`: `"Firmware: no se pudo evaluar (falta usuario y clave)."`; si `aviso`: una línea por aviso `"Posible vulnerabilidad conocida (sugerencia, no certeza): {id_publico} — {resumen} Fuente: {fuente_url}"`, limpiada con `limpiar_texto(…, 400)`.
- Reglas de `evaluar`: solo cuentan los avisos de la misma marca (sin distinguir mayúsculas); si la marca no tiene avisos → `sin_avisos` (así el catálogo incluido, sin avisos, no muestra nada). Con avisos para la marca: si falta el modelo o el firmware no tiene ningún dígito → `no_evaluable`. El aviso aplica si `re.search(patron_modelo, modelo)` y el firmware es **menor o igual** a `firmware_hasta`. Comparación: números enteros extraídos con `re.findall(r"\d+", texto)`; si `firmware_hasta` tiene N números se comparan solo los **primeros N** del firmware (rellenando con ceros) como tupla — así `V5.5.82 build 190121` ≤ `5.5.82`.
- Esquema de `validar` para cada aviso: diccionario con `marca` (en `marcas`), `patron_modelo` (compila, ≤120), `firmware_hasta` (texto 1–40 con algún dígito), `id_publico` (texto 1–40), `resumen` (texto 1–300) y `fuente_url` (`https://`); si no, `CatalogoInvalido`.

- [ ] **Step 1: Escribir los tests.**
  - `test_avisos.py` (catálogo armado con `validar` y un aviso `{"marca": "Hikvision", "patron_modelo": "^DS-2CD", "firmware_hasta": "5.5.82", "id_publico": "CVE-2021-36260", "resumen": "r", "fuente_url": "https://nvd.nist.gov/x"}`):
    - `test_firmware_igual_o_menor_avisa_y_mayor_no`: `"5.5.82"`, `"5.4.0"` → `aviso`; `"5.5.83"`, `"5.6.0"` → `sin_avisos`.
    - `test_el_formato_raro_de_firmware_se_compara_por_prefijo`: `"V5.5.82 build 190121"` → `aviso`; `"V5.5.83 build 190121"` → `sin_avisos`; `"5.5"` (menos números) → `aviso` (rellena con ceros: 5.5.0 ≤ 5.5.82).
    - `test_firmware_vacio_none_o_sin_digitos_es_no_evaluable`: `""`, `None`, `"N/A"` → `no_evaluable` y `texto_para_tarjeta` dice «falta usuario y clave».
    - `test_modelo_none_es_no_evaluable_y_modelo_que_no_coincide_es_sin_avisos`.
    - `test_la_marca_no_distingue_mayusculas_y_otra_marca_no_avisa_ni_pide_evaluar`: `"HIKVISION"` → `aviso`; `"Dahua"` con firmware vacío → `sin_avisos` y texto `""`.
    - `test_el_catalogo_incluido_no_trae_avisos_y_no_muestra_nada`: `evaluar(cargar_incluido(), "Hikvision", "DS-2CD", "")` → `sin_avisos`.
    - `test_el_texto_de_la_tarjeta_limpia_control_y_trae_la_fuente`: un `resumen` con `chr(27)` no deja caracteres de control y el texto contiene la URL.
  - `test_catalogo.py` (agregar): un aviso válido pasa `validar`; parametrizado, un aviso sin `fuente_url` https, con patrón que no compila, con marca inexistente, con `firmware_hasta` sin dígitos y con `resumen` de 301 caracteres lanza `CatalogoInvalido` (Review Focus 7).

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/deteccion/test_avisos.py tests/deteccion/test_catalogo.py -q -p no:cacheprovider`.

- [ ] **Step 3: Implementar** `avisos.py` y la validación de avisos dentro de `catalogo.validar` (una función `_aviso(a, marcas)` junto a `_fuente`/`_patron`).

- [ ] **Step 4: Correr y ver que pasa** (mismo comando).

- [ ] **Step 5: Commit** `git commit -m "feat: avisos de firmware como sugerencia, con su esquema validado"`

---

### Task 3: Descarga, verificación, caché y catálogo vigente

**Files:**
- Create: `app/deteccion/actualizacion.py`
- Modify: `app/services/radar_service.py` (usar `cargar_catalogo` en lugar de `cargar_incluido`, ~línea 259-267), `app/services/registro_camaras_service.py` (`_catalogo`)
- Test: `tests/deteccion/test_actualizacion.py`

**Interfaces:**
- Consumes: `firma.cargar_clave_publica`, `firma.verificar_firma`, `catalogo.cargar_incluido`, `catalogo.validar`, `catalogo.Catalogo`, `catalogo.CatalogoInvalido`, `app.config.BASE_DIR`.
- Produces (en `actualizacion.py`):
  - `URL_CATALOGO = "https://raw.githubusercontent.com/ati60884341-bit/proyecto-cam/main/catalogo/catalogo_huellas.json"`, `URL_FIRMA = URL_CATALOGO + ".sig"`
  - `RUTA_CACHE = os.path.join(BASE_DIR, "catalogo_huellas.json")` (la firma va en `RUTA_CACHE + ".sig"`), `MAXIMO_BYTES = 2 * 1024 * 1024`, `TIMEOUT_SEG = 5`
  - `@dataclass ResultadoActualizacion`: `estado: str` (`"actualizado" | "al_dia" | "sin_internet" | "firma_invalida" | "catalogo_invalido" | "sin_clave"`), `version: int` (la vigente tras el intento), `mensaje: str` (en español, para la pantalla)
  - `descargar_https(url: str, maximo: int = MAXIMO_BYTES, timeout: float = TIMEOUT_SEG) -> Optional[bytes]`: `requests.get(url, timeout=…, stream=True, allow_redirects=False, headers={"User-Agent": "CAM-Catalogo"})`; `None` si no es `https://`, si el estado no es 200, si pasa de `maximo` (se corta leyendo por trozos) o ante cualquier excepción.
  - `cargar_catalogo(ruta_cache: str = RUTA_CACHE, clave_publica: Optional[bytes] = None) -> Catalogo`: el incluido, o el de la caché si su firma valida con la clave, pasa `validar` y su versión es **mayor** que la del incluido. Nunca lanza.
  - `actualizar_catalogo(descargar=descargar_https, clave_publica: Optional[bytes] = None, ruta_cache: str = RUTA_CACHE) -> ResultadoActualizacion`.
  - `clave_publica=None` significa «usar `firma.cargar_clave_publica()`»; si esa devuelve `None` → `sin_clave`.
- Orden en `actualizar_catalogo`: sin clave → `sin_clave` **sin descargar**; descargar JSON y firma (cualquiera `None` → `sin_internet`); firma inválida → `firma_invalida`; `json.loads` + `validar` fallan → `catalogo_invalido`; versión ≤ la vigente (`cargar_catalogo(...)`) → `al_dia` (cubre el rollback); si no, escribir caché (JSON y `.sig`, cada uno a un archivo temporal y `os.replace`) → `actualizado`.

- [ ] **Step 1: Escribir los tests** (descarga falsa `lambda url: bytes_o_None`, par de claves de `firma.generar_par()`, catálogo mínimo con `validar`, `tmp_path` como caché):
  - `test_actualiza_con_firma_valida_y_version_mayor`: estado `actualizado`, `version` nueva, y `cargar_catalogo` ya devuelve la nueva.
  - `test_misma_version_o_menor_es_al_dia_y_no_cambia_la_cache` (Review Focus 1): firmado válido con versión igual y con una menor.
  - `test_firma_valida_con_esquema_invalido_se_rechaza_y_no_toca_la_cache` (Focus 2): JSON firmado con una marca sin puertos → `catalogo_invalido`; los archivos de la caché no existen o no cambiaron.
  - `test_firma_incorrecta_se_rechaza`: contenido alterado tras firmar → `firma_invalida`.
  - `test_sin_internet_o_firma_ausente_deja_todo_como_esta`: la descarga devuelve `None` (de uno o de ambos) → `sin_internet`.
  - `test_sin_clave_publica_no_descarga_nada` (Focus 5): `clave_publica=None` con `firma.cargar_clave_publica` parcheada a `None` → `sin_clave` y la descarga falsa nunca se llamó.
  - `test_cache_corrupta_o_con_firma_que_ya_no_valida_se_ignora` (Focus 4): JSON ilegible, firma de otra clave, y par con JSON nuevo y firma vieja (Focus 8) → `cargar_catalogo` devuelve el incluido sin lanzar.
  - `test_la_cache_valida_pero_de_version_menor_que_el_incluido_se_ignora`.
  - `test_descargar_https_rechaza_http_redirecciones_errores_y_respuestas_enormes` (Focus 3): `requests.get` parcheado: URL `http://` → `None` sin llamar; estado 302 y 404 → `None`; cuerpo en trozos que suma más de `maximo` → `None` y se dejó de leer en cuanto pasó el tope; excepción → `None`; 200 con cuerpo pequeño → los bytes; se llamó con `allow_redirects=False`, `timeout` y sin parámetros en la URL.

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/deteccion/test_actualizacion.py -q -p no:cacheprovider`.

- [ ] **Step 3: Implementar** `actualizacion.py` y cambiar `radar_service` y `registro_camaras_service._catalogo` para usar `cargar_catalogo()`.

- [ ] **Step 4: Correr y ver que pasa:** `venv/Scripts/python -m pytest tests/deteccion tests/services -q -p no:cacheprovider` (las pruebas existentes del radar no se rompen).

- [ ] **Step 5: Commit** `git commit -m "feat: actualizar el catalogo de huellas desde un archivo firmado, con cache y reglas de aceptacion"`

---

### Task 4: Radar — «Actualizar catálogo» y avisos en la tarjeta

**Files:**
- Modify: `app/services/salud_service.py` (`ActualizarCatalogoThread`), `app/views/radar_view.py`, `app/controllers/radar_controller.py`
- Test: `tests/services/test_salud_service.py`, `tests/views/test_radar_view.py`, `tests/controllers/test_radar_controller.py`

**Interfaces:**
- Consumes: `actualizacion.actualizar_catalogo`, `actualizacion.cargar_catalogo`, `avisos.evaluar`, `avisos.texto_para_tarjeta`, `RadarController._es_admin()`, `_denegar()`, `_on_aviso(texto)`, `_infos`, `view.actualizar_progreso(texto)`.
- Produces:
  - `ActualizarCatalogoThread(QThread)`: `__init__(self, actualizar=None, parent=None)`, señal `resultado = Signal(dict)` con `{"estado", "version", "mensaje"}`; `run` llama a `actualizar()` (por omisión `actualizacion.actualizar_catalogo`) y atrapa cualquier excepción emitiendo `estado="sin_internet"`.
  - `RadarView`: señales `abierto = Signal()` (la primera vez que se muestra en la sesión, en `showEvent`) y `actualizar_catalogo_solicitado = Signal()`; un botón «Actualizar catálogo» en la fila de acciones del radar, junto a «Escanear».
  - `RadarController.__init__(…, actualizar=None, catalogo_actual=None)` (`None` = los reales) y `RadarController.actualizar_catalogo()`: solo Administrador, no en modo demostración, un hilo a la vez. Conecta `view.abierto` y `view.actualizar_catalogo_solicitado` a ese método.
  - Mensajes: al terminar, `view.actualizar_progreso(mensaje)`; en la bitácora (`_on_aviso`) solo para `actualizado` («[RADAR] Catálogo actualizado a la versión N»), `firma_invalida` y `catalogo_invalido` (puede ser una manipulación); nunca para `al_dia`, `sin_internet` ni `sin_clave` (no llenar la bitácora cada vez que se abre el radar).
  - Avisos en la tarjeta: antes de guardar y pintar una ficha (`_al_encontrar` y `_al_reintentar`), `info["aviso_firmware"] = texto_para_tarjeta(evaluar(catalogo, info["marca"], info["modelo"], info["firmware"]))`. `TarjetaEquipo` muestra esa línea (texto plano, en el mismo color ámbar que los motivos) solo si no está vacía.

- [ ] **Step 1: Escribir los tests.**
  - Hilo: `test_el_hilo_emite_el_resultado` y `test_una_excepcion_se_vuelve_sin_internet` (llamando a `run()` directo).
  - Vista: `test_abierto_se_emite_una_sola_vez_por_sesion` (mostrar, ocultar y volver a mostrar → una emisión); `test_el_boton_actualizar_catalogo_emite_la_senal`; `test_la_tarjeta_muestra_el_aviso_de_firmware_como_texto_plano`: con `chr(27)` y `<b>` en el texto no queda control y la etiqueta es `PlainText`; sin `aviso_firmware` no hay esa etiqueta.
  - Controlador: `test_solo_el_administrador_actualiza_el_catalogo`; `test_en_demostracion_no_descarga` (la función inyectada lanza `AssertionError` si se llama); `test_un_solo_hilo_a_la_vez`; `test_actualizado_firma_invalida_y_catalogo_invalido_van_a_la_bitacora_y_los_demas_no` (parametrizado por estado); `test_el_progreso_muestra_el_mensaje`; `test_una_ficha_con_firmware_afectado_trae_el_aviso`: catálogo inyectado con un aviso y una ficha `{"marca": "Hikvision", "modelo": "DS-2CD", "firmware": "5.4.0"}` → la tarjeta lleva «Posible vulnerabilidad conocida»; `test_sin_avisos_en_el_catalogo_la_tarjeta_no_dice_nada` (catálogo incluido).
  - Al final de cada test del controlador que cree tarjetas, llamar a `tarjetas(c)` para vaciar los `deleteLater` pendientes (si no, caen en el test siguiente y cierran el intérprete).

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/services/test_salud_service.py tests/views/test_radar_view.py tests/controllers/test_radar_controller.py -q -p no:cacheprovider`.

- [ ] **Step 3: Implementar** el hilo, la vista y el controlador según las interfaces. `RadarController.detener()` también espera a este hilo (como a los demás).

- [ ] **Step 4: Correr y ver que pasa** (mismo comando).

- [ ] **Step 5: Commit** `git commit -m "feat: actualizar el catalogo desde el radar y mostrar avisos de firmware en la tarjeta"`

---

### Task 5: Empaquetado, documentación y verificación final

**Files:**
- Modify: `CAM.spec` (datos del instalador), `README.md` (sección del radar), `docs/resultados/prueba_manual_cuidado.md` (casillas de 2B)
- Test: `tests/test_empaquetado_catalogo.py`

**Interfaces:**
- Consumes: nada nuevo.
- Produces: el instalador incluye el catálogo incluido y la clave pública; guía para el mantenedor.

- [ ] **Step 1: Escribir el test** `tests/test_empaquetado_catalogo.py`: lee `CAM.spec` como texto y comprueba que contiene `catalogo_huellas.json` y `clave_publica_catalogo.txt`, ambos con destino `app/deteccion/datos`; y que `requirements.txt` lista `cryptography`. (Motivo: hoy `CAM.spec` **no incluye** `app/deteccion/datos/catalogo_huellas.json`; en el `.exe` el radar no encontraría su catálogo incluido.)

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/test_empaquetado_catalogo.py -q -p no:cacheprovider`.

- [ ] **Step 3: Implementar**: agregar a `datas` de `CAM.spec` las dos entradas (mismo formato que las demás, destino `app/deteccion/datos`); documentar en el README la actualización firmada (qué se descarga, las reglas de aceptación, que sin internet se usa el último catálogo bueno, que los avisos de firmware son sugerencias y que el incluido no trae ninguno) y el procedimiento del mantenedor: `python scripts/firmar_catalogo.py generar-clave --salida C:\ruta\privada.key` (guardar fuera del repo), pegar la pública impresa en `app/deteccion/datos/clave_publica_catalogo.txt`, subir `catalogo/catalogo_huellas.json` y su `.sig` a `main`, y cómo agregar un aviso (con su `fuente_url`). Agregar a `prueba_manual_cuidado.md` las casillas: abrir el radar con internet y ver «catálogo al día»; publicar una versión mayor y ver «actualizado»; alterar un byte del JSON publicado y ver que se rechaza; sin internet se sigue usando el último; una cámara con firmware afectado muestra el aviso; construir el instalador (`pyinstaller CAM.spec`) y comprobar que el radar escanea.

- [ ] **Step 4: Verificación final:** `venv/Scripts/python -m pytest -q -p no:cacheprovider` → todos pasan (3217 + los nuevos). Nota: el proceso puede salir con código 127 por el cierre defectuoso del intérprete que ya existía en `main`; lo que cuenta es la línea de resumen.

- [ ] **Step 5: Commit** `git commit -m "build+docs: incluir el catalogo y la clave publica en el instalador; guia del mantenedor y prueba manual"`
