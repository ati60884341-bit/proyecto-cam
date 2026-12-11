# Radar Fase 2A — cuidado local (IP, hora, auditoría pasiva) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que CAM siga a una cámara que cambia de IP, compare la hora de la cámara con una referencia (y la corrija a pedido del Administrador) y revise de forma pasiva la seguridad de cada equipo del radar, sin internet obligatorio ni dependencias nuevas.

**Architecture:** Lógica pura sin Qt en `app/deteccion/salud.py` y `app/deteccion/auditoria.py` (red y relojes inyectables, como `escaneo.py`); hilos Qt en un `app/services/salud_service.py` nuevo; el cambio de IP se engancha en `MonitoreoController._on_estado`; hora y auditoría aparecen en la tarjeta del radar vía `RadarController`/`RadarView`. Jarvis solo recibe reglas «a mano».

**Tech Stack:** Python 3, PySide6, `onvif-zeep` (ya en uso), `socket` para SNTP, pytest.

**Spec:** `docs/specs/2026-12-11-radar-fase2-design.md` (sección 5) y `docs/specs/2026-11-29-deteccion-camaras-design.md` (sección 6).

## Global Constraints

- Nunca probar claves ni enviar datos de la red de la instalación a internet (SNTP solo envía el paquete estándar de 48 bytes a UDP 123).
- Solo redes privadas, como máximo una /22 (`app/deteccion/red.py`: `es_privada`, `hosts_del_rango`, `RangoNoPermitido`).
- Nada se corrige ni se cambia sin que el Administrador lo pida; el cambio de IP es automático solo porque no toca la cámara, solo su dirección guardada, y lo dice la bitácora.
- La clave nunca aparece en logs, bitácora, mensajes ni excepciones (usar `perfil_onvif._sin_clave`).
- Todo texto que llega de la red es hostil: se limpia con `modelos.limpiar_texto` y la vista lo muestra como texto plano.
- Tolerancia de hora `UMBRAL_HORA_SEG = 5.0`; una búsqueda de IP por minuto por cámara (`INTERVALO_BUSQUEDA_IP_SEG = 60`); `SERVIDOR_NTP = "pool.ntp.org"`.
- Textos de interfaz y bitácora en español, como el resto de la app. TDD: cada tarea empieza por su test.
- Estilo del repo: el cambio más chico que resuelve la tarea (CLAUDE.md, «ponytail»).

## Review Focus

1. La MAC de la tabla ARP llega en otro formato (minúsculas, guiones) que la guardada: debe coincidir igual (Tarea 1).
2. `sin_senal` se emite en cada reintento de la cámara: una sola búsqueda por cámara por minuto y una a la vez; nunca se acumulan hilos (Tarea 4).
3. La cámara reaparece en la misma IP (solo estuvo caída): no se toca la BD ni se reinicia su hilo (Tarea 4).
4. SNTP responde con basura, corto o no responde: se cae al reloj del equipo, sin excepción y diciéndolo (Tarea 2).
5. Sin internet, «Corregir hora» no corrige con un reloj sin verificar: explica por qué (Tarea 2 y 5).
6. IP pública en la auditoría: se rechaza antes de tocar la red (Tarea 3).
7. Un banner o título hostil con HTML o caracteres de control no llega crudo a la tarjeta (Tarea 5).

---

### Task 1: Búsqueda de la nueva IP por MAC

**Files:**
- Create: `app/deteccion/salud.py`
- Test: `tests/deteccion/test_salud.py`

**Interfaces:**
- Produces (en `salud.py`):
  - `INTERVALO_BUSQUEDA_IP_SEG = 60`
  - `class LimiteBusqueda: __init__(self, intervalo: float = INTERVALO_BUSQUEDA_IP_SEG, reloj=time.monotonic)`; `permitir(self, clave) -> bool` (True y registra el instante si pasó el intervalo para esa clave; False si no).
  - `buscar_ip_por_mac(mac: str, rango: str, red=None, cancelar=lambda: False) -> Optional[str]`. `red` tiene `barrer(hosts, puertos, cancelar, progreso)` y `tabla_arp() -> {ip: MAC}` (como `escaneo.RedReal`; por omisión `RedReal()`).

- [ ] **Step 1: Escribir los tests** en `tests/deteccion/test_salud.py` con una `RedFalsa` (`barrer` devuelve `{}` y anota que se llamó; `tabla_arp` devuelve un dict fijo):
  - `test_busca_la_mac_aunque_venga_en_otro_formato`: ARP `{"192.168.1.50": "AA:BB:CC:DD:EE:01"}`, se busca `"aa-bb-cc-dd-ee-01"` en `"192.168.1.0/24"` → `"192.168.1.50"`.
  - `test_barre_antes_de_leer_arp`: `RedFalsa` registra el orden: `barrer` y luego `tabla_arp`.
  - `test_devuelve_none_si_la_mac_no_aparece_o_el_rango_es_publico`: MAC ausente → `None`; rango `"8.8.8.0/24"` → lanza `RangoNoPermitido` sin llamar a `barrer`.
  - `test_cancelar_se_pasa_al_barrido`.
  - `test_limite_una_busqueda_por_minuto_por_camara`: reloj falso; `permitir("a")` True, otra vez False, `permitir("b")` True, a los 60 s `permitir("a")` True.

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/deteccion/test_salud.py -v` → FAIL (módulo inexistente).

- [ ] **Step 3: Implementar** `LimiteBusqueda` y `buscar_ip_por_mac`. Normalizar la MAC con `re.sub(r"[^0-9A-Fa-f]", "", mac).upper()` en ambos lados; barrer `PUERTOS_BASE` de `escaneo.py` sobre `hosts_del_rango(rango)` (llena la ARP) y comparar contra `red.tabla_arp()`.

- [ ] **Step 4: Correr y ver que pasa** (mismo comando).

- [ ] **Step 5: Commit** `git add app/deteccion/salud.py tests/deteccion/test_salud.py && git commit -m "feat: buscar la nueva IP de una camara por su MAC, con limite por minuto"`

---

### Task 2: Hora de la cámara (referencia, comparación y corrección)

**Files:**
- Modify: `app/deteccion/salud.py`, `app/deteccion/perfil_onvif.py` (método `ClienteOnvifReal.fijar_hora`)
- Test: `tests/deteccion/test_salud.py`

**Interfaces:**
- Consumes: `perfil_onvif.ClienteOnvifReal(ip, puerto, usuario, clave)` con `.fecha_hora() -> datetime` (UTC, sin tzinfo; ya existe), `perfil_onvif._sin_clave(texto, clave)`, `perfil_onvif.ErrorAutenticacion/ErrorSinOnvif/ErrorPerfil`.
- Produces (en `salud.py`):
  - `UMBRAL_HORA_SEG = 5.0`, `SERVIDOR_NTP = "pool.ntp.org"`
  - `consultar_sntp(servidor: str = SERVIDOR_NTP, timeout: float = 2.0, fabrica_socket=socket.socket) -> Optional[datetime]`: UTC sin tzinfo, o `None` ante cualquier fallo.
  - `hora_de_referencia(sntp=consultar_sntp, reloj=datetime.utcnow) -> tuple[datetime, str, Optional[bool]]`: `(hora_utc, fuente, reloj_equipo_desviado)`; `fuente` es `"internet"` o `"equipo"`; el tercer valor es `None` sin internet, y con internet `abs(reloj() - sntp) > UMBRAL_HORA_SEG`.
  - `revisar_hora_camara(ip, puerto, usuario, clave, cliente_fabrica=None, sntp=consultar_sntp, reloj=datetime.utcnow) -> dict` con claves `hora_camara_utc` (iso), `referencia_utc` (iso), `fuente`, `diferencia_seg` (float con signo: cámara − referencia), `desviada` (bool, `abs(dif) > UMBRAL_HORA_SEG`), `reloj_equipo_desviado`.
  - `corregir_hora_camara(ip, puerto, usuario, clave, cliente_fabrica=None, sntp=consultar_sntp, reloj=datetime.utcnow) -> dict`: igual que arriba pero con la diferencia ya corregida; lanza `ErrorHora(str)` (clase nueva) si la `fuente` no es `"internet"` o si el cliente falla.
  - `ClienteOnvifReal.fijar_hora(self, utc: datetime) -> None` (`SetSystemDateAndTime` con `DateTimeType: "Manual"`, `DaylightSavings: False`, `UTCDateTime` con `Date`/`Time`).

- [ ] **Step 1: Escribir los tests** (cliente falso con `fecha_hora()` y `fijar_hora(dt)`; `sntp` falso que devuelve un datetime o `None`):
  - `test_sntp_decodifica_el_segundo_de_transmision`: socket falso cuyo `recvfrom` devuelve 48 bytes con los segundos 3_900_000_000 en los bytes 40-43 → el datetime esperado `datetime(1970,1,1) + timedelta(seconds=3_900_000_000 - 2_208_988_800)`.
  - `test_sntp_con_basura_corta_o_timeout_devuelve_none` (tres casos: 10 bytes, `socket.timeout`, `OSError`).
  - `test_sin_internet_la_referencia_es_el_reloj_del_equipo`: `sntp=lambda: None` → `fuente == "equipo"`, tercer valor `None`.
  - `test_con_internet_avisa_si_el_reloj_del_equipo_esta_desviado`: reloj del equipo 30 s distinto → `True`; 2 s → `False`.
  - `test_revisar_hora_marca_desviada_solo_sobre_el_umbral`: cámara +4 s → `desviada False`; +6 s → `True`; −6 s → `True` y `diferencia_seg == -6.0`.
  - `test_corregir_fija_la_hora_de_internet`: el cliente falso recibe `fijar_hora(referencia)`.
  - `test_corregir_sin_internet_no_toca_la_camara`: lanza `ErrorHora`, `fijar_hora` no se llamó.
  - `test_errores_de_onvif_no_filtran_la_clave`: cliente falso que lanza `ErrorAutenticacion("clave s3creta incorrecta")` con `clave="s3creta"` → el `ErrorHora`/excepción resultante no contiene `"s3creta"`.

- [ ] **Step 2: Correr y ver que falla** (mismo comando que la Tarea 1).

- [ ] **Step 3: Implementar.** SNTP: enviar `b"\x1b" + 47 * b"\0"` por UDP al puerto 123; la respuesta válida tiene ≥ 48 bytes; el segundo de transmisión son los bytes 40-43 big-endian (segundos desde 1900; Unix = segundos − 2_208_988_800). `ClienteOnvifReal.fijar_hora` usa `self._llamar(...)` como los demás métodos. Las excepciones de ONVIF se re-lanzan sin clave con `_sin_clave`.

- [ ] **Step 4: Correr y ver que pasa.**

- [ ] **Step 5: Commit** `git commit -m "feat: hora de la camara contra SNTP o el reloj del equipo, y correccion solo con referencia de internet"`

---

### Task 3: Auditoría pasiva

**Files:**
- Create: `app/deteccion/auditoria.py`
- Test: `tests/deteccion/test_auditoria.py`

**Interfaces:**
- Consumes: `escaneo.RedReal` (métodos `barrer`, `http(ip, puerto) -> {"codigo","server","titulo","www_authenticate"} | None`, `rtsp(ip, puerto) -> {"codigo","server","sin_clave"} | None`, `onvif_info_sin_clave(ip, xaddr) -> dict | None`); `red.es_privada`, `red.RangoNoPermitido`.
- Produces:
  - `@dataclass Hallazgo`: `codigo: str`, `gravedad: str` (`"alta" | "media" | "baja" | "info"`), `titulo: str`, `explicacion: str`, `recomendacion: str`; método `a_dict() -> dict`.
  - `auditar(ip: str, puerto_onvif: Optional[int] = None, red=None, cancelar=lambda: False) -> list[Hallazgo]`. Lanza `RangoNoPermitido` si `ip` no es privada, antes de tocar la red.
  - Códigos y gravedad: `rtsp_sin_clave` alta (RTSP 554 responde 200 a `DESCRIBE`); `telnet_abierto` alta (puerto 23); `ftp_abierto` media (puerto 21); `web_solo_http` baja (responde HTTP en 80 u 8080 y no hay 443 ni 8443 abiertos); `onvif_sin_clave` info (`onvif_info_sin_clave` devuelve datos con `xaddr = f"http://{ip}:{puerto_onvif}/onvif/device_service"`; solo se prueba si `puerto_onvif` viene).

- [ ] **Step 1: Escribir los tests** con `RedFalsa` configurable (puertos abiertos, banners):
  - Un test por cada código: la red falsa que lo provoca devuelve exactamente ese hallazgo con su gravedad.
  - `test_equipo_limpio_no_devuelve_hallazgos`: 554 pide clave (`sin_clave False`), 443 abierto, sin 21/23.
  - `test_solo_barre_los_puertos_de_la_auditoria`: el barrido recibe `[21, 23, 80, 443, 554, 8080, 8443]` y solo esa IP.
  - `test_ip_publica_se_rechaza_antes_de_tocar_la_red`: `auditar("8.8.8.8")` lanza `RangoNoPermitido` y la red falsa no recibió llamadas.
  - `test_un_banner_hostil_no_llega_en_el_hallazgo`: `server` con `"\x1b[31m<script>"` → ningún campo del `Hallazgo` contiene caracteres de control (los textos de un hallazgo son fijos; el banner no se copia).
  - `test_nunca_se_envia_una_clave`: la red falsa registra todas las llamadas y ninguna lleva credenciales (solo `ip`, `puerto`, `xaddr`).

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/deteccion/test_auditoria.py -v`.

- [ ] **Step 3: Implementar `auditar` y `Hallazgo`.** Textos fijos en español con explicación y recomendación de una frase cada uno (p. ej. `rtsp_sin_clave`: «Cualquiera en la red puede ver el video sin clave» / «Active la autenticación RTSP en la cámara»).

- [ ] **Step 4: Correr y ver que pasa.**

- [ ] **Step 5: Commit** `git commit -m "feat: auditoria pasiva del equipo (RTSP sin clave, Telnet, FTP, web solo HTTP, ONVIF sin clave)"`

---

### Task 4: Cambio de IP en la aplicación

**Files:**
- Create: `app/services/salud_service.py` (con `BusquedaIpThread`)
- Modify: `app/models/camara_model.py` (función `actualizar_ip`), `app/controllers/monitoreo_controller.py` (`_on_estado` y manejo del resultado)
- Test: `tests/services/test_salud_service.py`, `tests/controllers/test_monitoreo_cambio_ip.py`

**Interfaces:**
- Consumes: `salud.buscar_ip_por_mac`, `salud.LimiteBusqueda`, `red.rango_local()`, `perfil_onvif._con_host(url, ip) -> str`, `MonitoreoController._retirar_hilo(hilo)`, `MonitoreoController._iniciar_hilo_camara(camara)`, `camaras_por_zona[zona]` (dict de `camara_model.listar` con `IdCamara`, `Clave`, `TipoConexion`, `UrlConexion`, `Ip`, `Mac`).
- Produces:
  - `camara_model.actualizar_ip(id_camara: int, ip: str, url_conexion: str) -> None`. Si la columna `Ip` no existe (BD sin script 17) actualiza solo `UrlConexion`.
  - `salud_service.BusquedaIpThread(QThread)`: `__init__(self, zona, mac, rango, buscar=None, parent=None)`; señal `encontrada = Signal(str, str)` (zona, ip) y `terminada = Signal()`; `run` emite `encontrada` solo si `buscar(mac, rango)` devuelve una IP (`buscar` por omisión `salud.buscar_ip_por_mac`).
  - En `MonitoreoController`: `self._limite_ip = LimiteBusqueda()`, `self._hilo_ip = None`, método `_buscar_nueva_ip(zona)` y `_al_encontrar_ip(zona, ip)`.

- [ ] **Step 1: Escribir los tests.**
  - `test_salud_service.py::test_el_hilo_emite_la_ip_si_aparece_y_nada_si_no`: `buscar` falso que devuelve `"10.0.0.9"` y otro que devuelve `None`; esperar con `hilo.wait()` y comprobar las señales.
  - `test_monitoreo_cambio_ip.py` (con `construir_controlador`, una cámara RTSP con `Mac="AA:BB:CC:DD:EE:01"`, `Ip="192.168.1.10"`, `UrlConexion="rtsp://u:p@192.168.1.10:554/s"`; `BusquedaIpThread` y `camara_model.actualizar_ip` parcheados):
    - `test_sin_senal_con_mac_lanza_una_busqueda`: `_on_estado(zona, "sin_senal")` crea un hilo.
    - `test_sin_senal_repetida_no_lanza_otra_en_un_minuto_ni_con_una_en_curso` (Review Focus 2): dos llamadas seguidas → un solo hilo creado.
    - `test_camara_usb_o_sin_mac_no_busca`.
    - `test_al_encontrar_otra_ip_actualiza_bd_url_y_reinicia`: `_al_encontrar_ip(zona, "192.168.1.77")` → `actualizar_ip(id, "192.168.1.77", "rtsp://u:p@192.168.1.77:554/s")`, el diccionario de la cámara queda con la nueva URL e `Ip`, y se retiró el hilo anterior y se arrancó otro; la bitácora recibe `[CAMARA] <zona> cambió de IP: 192.168.1.10 → 192.168.1.77` **sin** la clave.
    - `test_si_reaparece_en_la_misma_ip_no_toca_nada` (Review Focus 3): `actualizar_ip` no se llama y el hilo no se reinicia.

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/services/test_salud_service.py tests/controllers/test_monitoreo_cambio_ip.py -v`.

- [ ] **Step 3: Implementar** `actualizar_ip` (mismo patrón de `guardar_ficha_radar`), `BusquedaIpThread` y el enganche: en `_on_estado`, tras guardar el estado, si `estado == "sin_senal"` y la cámara no es USB, tiene `Mac` y no hay `_hilo_ip` corriendo y `_limite_ip.permitir(zona)`, llamar `_buscar_nueva_ip(zona)`. El hilo se desconecta y se espera al cerrar la sesión (junto a `_cortar_asistente`/cierre, como los otros hilos).

- [ ] **Step 4: Correr y ver que pasa** (mismo comando).

- [ ] **Step 5: Commit** `git commit -m "feat: la camara que cambia de IP se vuelve a encontrar por su MAC y se reconecta"`

---

### Task 5: «Revisar hora y seguridad» en el radar

**Files:**
- Modify: `app/services/salud_service.py` (`RevisionThread`, `CorregirHoraThread`), `app/views/radar_view.py`, `app/controllers/radar_controller.py`
- Test: `tests/services/test_salud_service.py`, `tests/controllers/test_radar_controller.py`, `tests/views/` (el archivo de pruebas del radar que ya exista)

**Interfaces:**
- Consumes: `salud.revisar_hora_camara`, `salud.corregir_hora_camara`, `salud.ErrorHora`, `auditoria.auditar`, `Hallazgo.a_dict()`, `RadarController._infos[ip]` (ficha con `puerto_onvif`), `RadarController._es_admin()`, `_denegar()`, `RadarController._on_aviso(texto)` (va a la bitácora).
- Produces:
  - `RevisionThread(QThread)`: `__init__(self, ip, puerto_onvif, usuario, clave, revisar_hora=None, auditar=None, parent=None)`; señal `resultado = Signal(dict)` con `{"ip", "hora": dict | None, "mensaje_hora": str | None, "hallazgos": list[dict]}`. Sin usuario o sin clave: `hora None` y `mensaje_hora = "Falta usuario y clave para leer la hora."`. Siempre borra la clave al terminar (como `ReintentoCredencialesThread`).
  - `CorregirHoraThread(QThread)`: `__init__(self, ip, puerto_onvif, usuario, clave, corregir=None, parent=None)`; señales `corregida = Signal(dict)` y `fallo = Signal(str)`.
  - `RadarView`: señales `revisar_solicitado = Signal(dict)` y `corregir_hora_solicitado = Signal(dict)` (`{ip, usuario, clave}`, mismo origen de credenciales que «Probar con usuario/clave»); método `mostrar_cuidado(ip: str, resultado: dict) -> None` que pinta, en la tarjeta de esa IP, la diferencia de hora y los hallazgos como texto plano. La tarjeta gana el botón «Revisar hora y seguridad» y, solo si la hora está desviada y la fuente fue internet, «Corregir hora».
  - `RadarController.revisar(datos)` y `RadarController.corregir_hora(datos)`: solo Administrador; un hilo a la vez; escriben en la bitácora con `_on_aviso` (`[RADAR] <ip>: la hora de la cámara difiere 12 s del internet`, `[RADAR] <ip>: el reloj de este equipo difiere de internet`, `[RADAR] <ip>: hora corregida`).

- [ ] **Step 1: Escribir los tests.**
  - Hilos: `test_revision_sin_credenciales_solo_audita` y `test_revision_con_credenciales_trae_hora_y_hallazgos` (funciones `revisar_hora`/`auditar` falsas); `test_el_hilo_borra_la_clave`.
  - Controlador (con vista falsa o la real, según el patrón de `test_radar_controller.py`): `test_solo_el_administrador_revisa_y_corrige`; `test_un_solo_hilo_a_la_vez`; `test_hora_desviada_se_avisa_en_la_bitacora`; `test_reloj_del_equipo_desviado_se_avisa`; `test_corregir_sin_internet_muestra_por_que_no` (Review Focus 5); `test_la_clave_no_aparece_en_nada_de_lo_emitido`: se busca la clave en todos los textos pasados a `on_aviso` y a la vista, incluido el caso de error.
  - Vista: `test_un_hallazgo_con_html_o_control_se_muestra_como_texto_plano` (Review Focus 7), y `test_el_boton_corregir_solo_aparece_con_hora_desviada_de_internet`.

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/services/test_salud_service.py tests/controllers/test_radar_controller.py tests/views -v -k "revis or corregir or cuidado or hora"`.

- [ ] **Step 3: Implementar** los hilos, las señales y `mostrar_cuidado` (etiquetas con `_texto_plano` de `radar_view.py`; el texto de cada hallazgo es el fijo de `auditoria.py`), y conectar en `RadarController.__init__` junto a las demás señales. La bitácora recibe un mensaje por cada hecho de esa revisión (hora desviada, reloj del equipo desviado, hora corregida).

- [ ] **Step 4: Correr y ver que pasa** (mismo comando).

- [ ] **Step 5: Commit** `git commit -m "feat: revisar hora y seguridad de un equipo desde el radar, y corregir la hora a pedido"`

---

### Task 6: Jarvis «a mano», documentación y verificación final

**Files:**
- Modify: `app/jarvis/acciones.py` (`_REGLAS_PROHIBIDAS` y el texto del manual cerca de la línea 102), `README.md` (sección del radar), `tests/jarvis/test_acciones.py`
- Create: `docs/resultados/prueba_manual_cuidado.md`

**Interfaces:**
- Consumes: `acciones.es_prohibida(texto_normalizado) -> bool`.
- Produces: dos reglas nuevas en `_REGLAS_PROHIBIDAS`:
  - `({"corrige", "corregir", "ajusta", "ajustar", "sincroniza", "sincronizar", "actualiza", "actualizar", "cambia", "cambiar", "pon", "poner", "fija", "fijar"}, {"hora", "reloj"})`
  - `({"audita", "auditar", "analiza", "analizar", "revisa", "revisar"}, {"seguridad", "vulnerabilidades", "auditoria"})` más `({"audita", "auditar"}, {"red", "camara", "camaras"})`.

- [ ] **Step 1: Escribir los tests** en `tests/jarvis/test_acciones.py`, junto a la lista de frases prohibidas existente:
  - Prohibidas: `"corrige la hora de la camara"`, `"ajusta el reloj del patio"`, `"sincroniza la hora"`, `"audita la red"`, `"audita las camaras"`, `"revisa la seguridad de la camara"`.
  - No prohibidas (regresión): `"que hora es"`, `"revisa las camaras"`, `"acerca el patio"`, `"cambia a la camara 1"`.

- [ ] **Step 2: Correr y ver que falla:** `venv/Scripts/python -m pytest tests/jarvis/test_acciones.py -v`.

- [ ] **Step 3: Implementar** las reglas, la frase de ayuda («corregir la hora y auditar la red se hace a mano en Cámaras > Radar»), un párrafo en el README del radar (qué hace cada pieza, límites: sin equipos reales, la corrección de hora exige internet) y la guía `prueba_manual_cuidado.md` (casillas `[ ]` para: cambiar la IP de una cámara real, hora desviada a propósito, corrección con y sin internet, auditoría contra un equipo con Telnet o RTSP abierto).

- [ ] **Step 4: Verificación final:** `venv/Scripts/python -m pytest -q -p no:cacheprovider` → todos pasan (la suite tenía 3122 + los nuevos).

- [ ] **Step 5: Commit** `git commit -m "docs+feat: Jarvis deja hora y auditoria a mano; README y guia de prueba manual del cuidado local"`
