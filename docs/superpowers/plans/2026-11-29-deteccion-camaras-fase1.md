# Detección de cámaras — Fase 1 («Radar») Implementation Plan

> Estado: **implementado** (commits y merges en `main`; la suite de tests pasa). Las casillas `[ ]` de abajo no se marcaron retroactivamente: sirven como guia del proceso, no como lista de pendientes. Pendiente: probar el radar con equipos reales (`docs/resultados/prueba_manual_deteccion.md`) y la Fase 2 del catalogo.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el administrador pulse «Buscar cámaras» y vea en un radar, con un icono por categoría, los equipos de video de su red (IP, marca, modelo, tipo, acceso), registre cada uno en una zona, le dé usuario y clave si los pide, y que Jarvis se adapte a lo que cada cámara puede hacer.

**Architecture:** Paquete puro `app/deteccion/` (sin Qt, con red y clientes inyectables) que reúne pistas por capas (WS-Discovery, barrido TCP, ARP, banners HTTP/RTSP, reglas del catálogo) y las convierte en un `Dispositivo`; con credenciales del usuario un perfil ONVIF rellena modelo, capacidades y URL. Un `QThread` ejecuta el escaneo, una vista con `QPainter` lo muestra, un script SQL incremental guarda el perfil en `cam.Camaras` y `EntornoMonitoreo.mover` consulta las capacidades.

**Tech Stack:** Python 3.12, PyQt6 6.12.1 (+`QtSvg`), onvif-zeep/zeep (ya instalados), pytest, SQL Server (script incremental). Sin dependencias nuevas en esta fase (`cryptography` llega en la Fase 2 con la actualización firmada).

**Spec:** `docs/specs/2026-11-29-deteccion-camaras-design.md` (secciones 1–5, 7–11; la Fase 2 —actualización firmada, cambio de IP, hora, avisos de firmware, auditoría pasiva— es otro plan). Rama: `deteccion-camaras`. Línea base: 2653 tests.

## Global Constraints

- **Nunca probar claves:** el código de descubrimiento y huella **no envía ninguna credencial**; solo `perfil_onvif` usa usuario/clave y solo los que escribe el usuario. Ninguna clave aparece en `repr`, `str`, `a_dict()`, logs, bitácora, mensajes de error ni señales Qt (test que busca la clave en todo lo emitido).
- **Nada de datos de la red sale a internet:** esta fase no hace ninguna petición a internet.
- **Solo rangos privados** (10/8, 172.16/12, 192.168/16), como máximo /22 (1022 hosts); loopback, link-local, multicast, públicas y `0.0.0.0` se rechazan. Escanear y registrar es **solo del Administrador**.
- **Por voz** buscar/escanear/agregar cámaras es PROHIBIDA («eso se hace a mano en pantalla»); las credenciales jamás se piden ni se dicen por voz.
- Todo texto que viene de la red (nombre, modelo, banner) es **hostil**: se recorta a 100 caracteres, se le quitan los caracteres de control y se muestra como texto plano (nunca HTML).
- Una fuente que falla (timeout, XML roto, puerto cerrado) **no tumba** a las demás; cada dato que falta lleva su motivo en `Dispositivo.motivos`.
- Convenciones del repo: identificadores en español sin tildes; tests en `tests/<área>/` sin `__init__.py` y con **nombres de archivo únicos**; `git add` por ruta explícita (hay archivos ajenos sin versionar en `docs/`); commits terminan con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`; tests: `venv/Scripts/python.exe -m pytest <ruta> -q -p no:cacheprovider` desde `C:\Users\USER\Desktop\claude\ProyectoCAM`; parches grandes con la herramienta Write a un `.py` del scratchpad (los heredocs de Bash con acentos o comillas fallan; algunos archivos del repo son CRLF); aridad de señales Qt = la de sus conexiones y fakes; estado global nuevo se restablece en una fixture `autouse` de `conftest.py`.

## Decisiones del plan (el diseñador; su costo si están mal)

| # | Decisión | Costo si está mal |
|---|---|---|
| D1 | Se añade la categoría `camara` («es una cámara; si es fija o PTZ se confirma con usuario y clave») a las del spec: `fija, ptz, camara, nvr, dvr, canal_dvr, desconocida`, con su icono. | Sin ella, una cámara ONVIF sin clave saldría como «desconocida» y confunde. |
| D2 | Rango por defecto = la /24 de la IP local (se detecta con un socket UDP sin enviar nada); el administrador puede editarlo en el diálogo (validado). | Una red /16 o VLAN distinta exige escribir el rango a mano. |
| D3 | Las reglas de modelo y los puertos del catálogo incluido **solo entran con una `fuente` (URL) verificada durante la construcción**; sin fuente verificada la regla no se incluye. La tabla OUI sale del registro público del IEEE con un script, no de memoria. | Catálogo más corto al principio, pero sin datos inventados. |
| D4 | El perfil ONVIF real (`ClienteOnvifReal`) no se puede probar sin equipos: se prueba con un cliente falso y se declara no verificado en hardware. | Un fallo con un equipo real aparece recién en la prueba manual. |
| D5 | La actualización por internet y el estado de internet NO se hacen aquí: la barra del radar muestra la fecha del catálogo incluido y «actualización: Fase 2». | Ninguno. |

## Review Focus

1. **Claves:** ninguna sale en logs/bitácora/`repr`/señales, y el descubrimiento jamás las usa.
2. **Rangos:** `/16`, públicas, `0.0.0.0`, loopback, `8.8.8.0/24`, texto raro o vacío se rechazan antes de abrir un solo socket.
3. **Entradas hostiles de la red:** datagramas WS-Discovery con `<!DOCTYPE`/`<!ENTITY`, de más de 64 KB, XML roto, scopes con `%` inválidos, banners enormes, modelos con HTML o caracteres de control, dos respuestas de la misma IP.
4. **Cámara sin credenciales:** registrada pero sin URL **no arranca hilo ni aparece en el dashboard** ni rompe `AppController`/`MonitoreoController`; una BD sin el script 08 sigue funcionando como hoy.
5. **Escaneo:** uno solo a la vez, cancelable, sin hilos colgados al cerrar el diálogo o la sesión; el botón no existe para quien no es Administrador y el controlador también lo niega.

---

### Task 1: Base del paquete — modelos y guardas de red

**Files:**
- Create: `app/deteccion/__init__.py`, `app/deteccion/modelos.py`, `app/deteccion/red.py`, `tests/deteccion/test_red_y_modelos.py`

**Interfaces:**
- Produces: `modelos.CATEGORIAS = ("fija","ptz","camara","nvr","dvr","canal_dvr","desconocida")`, `modelos.ACCESOS = ("completo","sin_credenciales","sin_onvif")`, `modelos.limpiar_texto(valor, maximo=100) -> str` (recorta, quita caracteres de control, `None`→`""`); `@dataclass Dispositivo` (`ip: str`, `mac: Optional[str]=None`, `marca: str="Desconocida"`, `modelo: Optional[str]=None`, `categoria: str="desconocida"`, `confianza: str="baja"` (`alta|media|baja`), `fuentes: list`, `acceso: str="sin_onvif"`, `motivos: dict` (campo→texto), `puertos: list`, `canales: int=0`, `xaddr: Optional[str]=None`, `url_rtsp_sugerida: Optional[str]=None`, método `a_dict() -> dict` sin ningún secreto); `@dataclass Capacidades` (`ptz: bool`, `ptz_zoom: bool`, `canales: int`, `firmware: Optional[str]`, `hora_camara_utc: Optional[datetime]`, `perfiles: list`, `a_dict()`/`desde_dict()` para guardarlas como JSON). `red.RangoNoPermitido(ValueError)`; `red.es_privada(ip: str) -> bool`; `red.hosts_del_rango(texto: str, prefijo_minimo: int = 22) -> list[str]`; `red.ip_local(abrir_socket=socket.socket) -> Optional[str]`; `red.rango_local(ip: Optional[str] = None) -> Optional[str]`.
- [ ] **Step 1: tests (rojo).** `es_privada` cierto para `192.168.1.5`, `10.0.0.1`, `172.16.5.1`, `172.31.255.255` y falso para `8.8.8.8`, `172.32.0.1`, `127.0.0.1`, `169.254.1.1`, `0.0.0.0`, `224.0.0.1`, `no-ip`, `""`. `hosts_del_rango("192.168.1.0/24")` → 254 hosts (`.1` a `.254`); `"192.168.1.5/24"` igual (host bits ignorados); `"10.0.0.0/22"` → 1022; `"192.168.1.7"` → `["192.168.1.7"]`; levantan `RangoNoPermitido`: `"10.0.0.0/21"`, `"192.168.0.0/16"`, `"8.8.8.0/24"`, `"127.0.0.0/24"`, `"0.0.0.0/0"`, `"abc"`, `""`, `"192.168.1.0/24, 8.8.8.8"`. `rango_local("192.168.1.20")` → `"192.168.1.0/24"`; `rango_local("8.8.8.8")` → `None`; `ip_local` con un socket falso que devuelve `("192.168.1.20", 5)` → `"192.168.1.20"` y con uno que lanza `OSError` → `None`, sin enviar datos. `limpiar_texto("a\x00b\x1b[31m<b>x</b>" + "z"*200)` → sin control, 100 caracteres máximo, el `<b>` queda literal. `Dispositivo.a_dict()` es serializable a JSON y no contiene las claves `clave`/`password`/`usuario`.
- [ ] **Step 2: correr** `pytest tests/deteccion/test_red_y_modelos.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** con `ipaddress` (`ip_network(strict=False)`, comparar con las redes privadas permitidas; rechazar `is_loopback/is_link_local/is_multicast/is_unspecified`); `ip_local` hace `connect(("192.0.2.1", 9))` en un socket UDP (no envía) y lee `getsockname()`.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS (2653 + nuevos).
- [ ] **Step 5: commit** `git add app/deteccion/__init__.py app/deteccion/modelos.py app/deteccion/red.py tests/deteccion/test_red_y_modelos.py` — `feat: base del radar (modelos y guardas de red privadas)`.

---

### Task 2: Catálogo incluido y su generador

**Files:**
- Create: `app/deteccion/catalogo.py`, `app/deteccion/datos/catalogo_huellas.json`, `scripts/generar_catalogo.py`, `tests/deteccion/test_catalogo.py`, `tests/scripts/test_generar_catalogo.py`

**Interfaces:**
- Consumes: Task 1 (`modelos`).
- Produces: `catalogo.CatalogoInvalido(ValueError)`; `@dataclass Catalogo` (`version: int`, `generado: str`, `oui: dict` (6 hex en mayúsculas → marca), `marcas: dict`, `avisos: list`); `catalogo.validar(datos: dict) -> Catalogo`; `catalogo.cargar_incluido() -> Catalogo`; `Catalogo.marca_por_mac(mac: str) -> Optional[str]` (acepta `A4:14:37:..`, `a4-14-37-..`, `A41437..`); `Catalogo.config_de(marca: str) -> dict` (`puertos` (list[int]), `puerto_onvif` (int, 80 por defecto), `banners` (list de patrones regex), `rtsp` (list de plantillas con `{ip}`, `{puerto}`), `modelos` (list de `{"patron","categoria","fuente"}`)). Formato JSON: `{"version":1,"generado":"AAAA-MM-DD","oui":{"A41437":"Hikvision"},"marcas":{"Hikvision":{...}},"avisos":[]}`; `avisos` siempre `[]` en esta fase.
- [ ] **Step 1: tests (rojo).** `validar` rechaza (`CatalogoInvalido`): falta `version`, `version` no entera o ≤ 0, `oui` con clave que no son 6 hex, marca sin `puertos`, puerto fuera de 1–65535, patrón regex que no compila o de más de 120 caracteres, `categoria` fuera de `modelos.CATEGORIAS`, regla de modelo **sin `fuente`** o con `fuente` que no empieza por `https://`, más de 5000 entradas `oui`. `marca_por_mac` con las tres formas de escribir la MAC y con `None`/`""`/basura → `None`. `cargar_incluido()` devuelve `version >= 1`, `avisos == []`, incluye las marcas Hikvision, Dahua, Tapo, Imou, EZVIZ, Reolink, Uniview, Axis y Hanwha, y **todas** sus reglas de modelo y puertos con fuente `https://`. `generar_catalogo.py --oui archivo.csv --salida ruta` con un CSV de ejemplo del **formato real del IEEE** (`Registry,Assignment,Organization Name,Organization Address`, 3–4 filas inventadas SOLO para el test, una de ellas de un fabricante que no es de video) incluye únicamente las organizaciones que casan con los patrones de fabricante del script y escribe un JSON que `validar` acepta.
- [ ] **Step 2: correr** `pytest tests/deteccion/test_catalogo.py tests/scripts/test_generar_catalogo.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** `catalogo.py` y el script. **Datos reales (D3):** descargar el CSV público del IEEE (`https://standards-oui.ieee.org/oui/oui.csv`), generar la sección `oui` con el script y fusionar con las reglas a mano; buscar y verificar cada puerto de marca y cada regla de modelo en documentación pública del fabricante (WebFetch/WebSearch), guardando su `fuente`; lo que no se pueda verificar **no se incluye**. Anotar en el ledger cada fuente usada.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/deteccion/catalogo.py app/deteccion/datos/catalogo_huellas.json scripts/generar_catalogo.py tests/deteccion/test_catalogo.py tests/scripts/test_generar_catalogo.py` — `feat: catalogo de huellas incluido (OUI del IEEE y reglas con fuente) y su generador`.

---

### Task 3: WS-Discovery (sonda ONVIF)

**Files:**
- Create: `app/deteccion/ws_discovery.py`, `tests/deteccion/test_ws_discovery.py`

**Interfaces:**
- Consumes: Task 1 (`red.es_privada`, `modelos.limpiar_texto`).
- Produces: `construir_probe(id_mensaje: str) -> bytes`; `interpretar_respuesta(datos: bytes) -> Optional[dict]` (`{"ip","xaddrs": list[str],"scopes": list[str],"tipos": list[str]}`); `parsear_scopes(scopes: list) -> dict` (`name`, `hardware`, `location`, `type: list` — de los scopes `onvif://www.onvif.org/<clave>/<valor>`, con `%xx` decodificado y `limpiar_texto`); `descubrir_onvif(abrir_socket=socket.socket, espera=3.0, reloj=time.monotonic, nuevo_id=uuid.uuid4) -> list[dict]` (resultados únicos por IP).
- [ ] **Step 1: tests (rojo).** El probe contiene `http://schemas.xmlsoap.org/ws/2005/04/discovery` y el tipo `NetworkVideoTransmitter`. Con una respuesta `ProbeMatches` realista (escrita según la estructura del estándar ONVIF) `interpretar_respuesta` devuelve `ip == "192.168.1.10"` (host del primer XAddr), los `scopes` y los `tipos`. Devuelve `None` para: bytes que no son XML, XML sin `ProbeMatch`, datagrama de **más de 65 536 bytes**, uno con `<!DOCTYPE` o `<!ENTITY` (también en minúsculas y con espacios), XAddr con IP pública o sin host. `parsear_scopes` con `onvif://www.onvif.org/name/Cam%20Patio`, `.../hardware/DS-2CD2043G0-I`, `.../type/NetworkVideoTransmitter` y un scope ajeno (`http://x/y`) → `{"name":"Cam Patio","hardware":"DS-2CD2043G0-I","type":["NetworkVideoTransmitter"]}`; un `%ZZ` inválido no lanza; un valor de 5000 caracteres sale recortado. `descubrir_onvif` con un socket falso: envía el probe a `("239.255.255.250", 3702)`, entrega 2 respuestas válidas de IPs distintas + 1 basura + 1 duplicada y devuelve 2 resultados; termina cuando el reloj falso supera `espera`; cierra siempre el socket (también si `sendto` lanza `OSError`, y entonces devuelve `[]`).
- [ ] **Step 2: correr** `pytest tests/deteccion/test_ws_discovery.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** con `xml.etree.ElementTree` **solo después** de rechazar `<!DOCTYPE`/`<!ENTITY` y el tamaño; socket UDP con `SO_REUSEADDR`, `IP_MULTICAST_TTL=2`, `settimeout` corto en bucle.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/deteccion/ws_discovery.py tests/deteccion/test_ws_discovery.py` — `feat: sonda WS-Discovery (ONVIF) con parser a prueba de datagramas hostiles`.

---

### Task 4: ARP, barrido TCP y banners

**Files:**
- Create: `app/deteccion/sondas.py`, `tests/deteccion/test_sondas.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `parsear_arp(texto: str) -> dict` (IP → MAC en mayúsculas con `:`; ignora broadcast, multicast `01-00-5e…`, IPs `224.`–`239.` y `255.`); `leer_tabla_arp(ejecutar=subprocess.run) -> dict` (corre `arp -a`, atrapa cualquier error → `{}`); `barrer_puertos(hosts: list, puertos: list, conectar=None, concurrencia=64, timeout=0.4, cancelar=lambda: False, progreso=None) -> dict` (IP → lista ordenada de puertos abiertos; `conectar(ip, puerto, timeout) -> bool`); `leer_banner_http(ip, puerto, abrir=None, timeout=2.0) -> Optional[dict]` (`codigo`, `server`, `titulo`, `www_authenticate`; lee a lo sumo 8 KiB; usa HTTPS si el puerto es 443/8443 con verificación desactivada; todo `limpiar_texto`); `leer_banner_rtsp(ip, puerto, abrir=None, timeout=2.0) -> Optional[dict]` (`codigo` del `DESCRIBE`, `server`, `sin_clave: bool` = `codigo == 200`).
- [ ] **Step 1: tests (rojo).** `parsear_arp` con salidas de ejemplo de Windows en inglés y en español (`Interface: 192.168.1.20 --- 0x4`, entradas `a4-14-37-aa-bb-cc  dynamic` / `dinámico`, `ff-ff-ff-ff-ff-ff`, `01-00-5e-00-00-16`, `224.0.0.22`, `255.255.255.255`) → solo los hosts unicast reales; texto vacío o basura → `{}`. `leer_tabla_arp` con `ejecutar` que lanza `FileNotFoundError` → `{}`. `barrer_puertos` con `conectar` falso: devuelve solo los abiertos, respeta `concurrencia` (nunca más hilos simultáneos), se detiene al activarse `cancelar` (devuelve lo hecho hasta ahí), llama `progreso(hechos, total)` y un `conectar` que lanza `OSError` cuenta el puerto como cerrado. `leer_banner_http` con un `abrir` falso que entrega `HTTP/1.1 401 ...\r\nServer: Hikvision-Webs\r\nWWW-Authenticate: Digest realm="x"\r\n\r\n<title>Cam</title>` → los 4 campos; respuesta de **1 MB** → no lee más de 8 KiB; `<title>` con HTML y caracteres de control → texto limpio; respuesta que no es HTTP → `None`; `OSError` → `None`. `leer_banner_rtsp`: el `DESCRIBE` enviado **no contiene** `Authorization`; `RTSP/1.0 401` → `sin_clave False`; `RTSP/1.0 200` → `sin_clave True`; basura → `None`.
- [ ] **Step 2: correr** `pytest tests/deteccion/test_sondas.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** (`concurrent.futures.ThreadPoolExecutor`; la tabla ARP se llena justo después del barrido).
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/deteccion/sondas.py tests/deteccion/test_sondas.py` — `feat: sondas de red (ARP, barrido TCP y banners HTTP/RTSP sin credenciales)`.

---

### Task 5: Huella — de pistas a `Dispositivo`

**Files:**
- Create: `app/deteccion/huella.py`, `tests/deteccion/test_huella.py`

**Interfaces:**
- Consumes: Tasks 1–4 (`Catalogo`, `Dispositivo`, `parsear_scopes`).
- Produces: `huella.identificar(crudo: dict, catalogo: Catalogo) -> Dispositivo`, con `crudo = {"ip", "mac", "scopes": list, "tipos": list, "xaddr", "puertos": list, "http": Optional[dict], "rtsp": Optional[dict], "onvif_info": Optional[dict] (Manufacturer, Model, FirmwareVersion; solo si el equipo contestó sin clave)}` (todas las claves opcionales salvo `ip`). `huella.PESOS` (dict fuente→peso; los valores iniciales se ajustan con el conjunto simulado de la Tarea 11 y se documentan) y `UMBRAL`/`DIFERENCIA_MINIMA`.
- [ ] **Step 1: tests (rojo)** con un **catálogo de prueba construido en el test** (no el incluido): OUI `A41437→Hikvision`, `3C:E3:6B→Dahua`; Hikvision con puerto 8000 y banner `Hikvision-Webs`; Dahua con puerto 37777 y banner `Dahua|DH`; reglas de modelo `DS-2DE`→`ptz`, `DS-2CD`→`fija`, `DS-7`→`dvr` y `SD`→`ptz` (con `fuente` ficticia solo para el test). Casos: solo MAC `A4:14:37:…` → `marca="Hikvision"`, `confianza="media"`, `modelo=None`, `motivos["modelo"]` explica «pide usuario y clave»; scopes `name`+`hardware=DS-2DE4425IW-DE` + MAC → marca Hikvision, modelo `DS-2DE4425IW-DE`, `categoria="ptz"`, `confianza="alta"`; puerto 37777 + banner Dahua sin MAC → `Dahua`; **pistas contradictorias** (MAC Hikvision + banner Dahua de peso parecido) → `marca="Desconocida"` y `motivos["marca"]` lo dice, nunca una marca elegida al azar; tipo ONVIF `NetworkVideoRecorder` → `categoria="nvr"`; modelo `DS-7216HGHI` → `dvr`; tipo `NetworkVideoTransmitter` sin regla de modelo → `categoria="camara"` (D1) con motivo «fija o PTZ se confirma con usuario y clave»; ONVIF respondió 401 → `acceso="sin_credenciales"`; ONVIF respondió sin clave (`onvif_info`) → `acceso="completo"` y modelo/firmware de ahí; sin xaddr ni puertos ONVIF → `acceso="sin_onvif"`; sin ninguna pista → `desconocida`, `motivos["marca"]="no responde a ninguna prueba"`; **entradas hostiles**: modelo `<b>x</b>` + 5000 caracteres + `\x00` → recortado a 100 y sin control, banner con `Server` de 10 000 caracteres, MAC en minúsculas con guiones, puertos duplicados, `scopes` con valores `None`; el mismo `crudo` dos veces da el mismo resultado (determinista); ninguna rama usa credenciales (el módulo no importa `onvif`).
- [ ] **Step 2: correr** `pytest tests/deteccion/test_huella.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** `identificar`: cada pista suma peso a una marca; gana la mayor si pasa `UMBRAL` y supera a la segunda por `DIFERENCIA_MINIMA`; modelo de `onvif_info > scopes.hardware > scopes.name > título HTTP`; categoría por tipo ONVIF, regla de modelo, `canales` (>1 ⇒ grabador) y, si nada, `camara`/`desconocida`; confianza `alta` con ≥2 fuentes independientes que coinciden, `media` con una fuerte, `baja` si no. Todo texto con `limpiar_texto`.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/deteccion/huella.py tests/deteccion/test_huella.py` — `feat: huella por capas (marca, modelo y categoria con su motivo)`.

---

### Task 6: Perfil ONVIF con credenciales

**Files:**
- Create: `app/deteccion/perfil_onvif.py`, `tests/deteccion/test_perfil_onvif.py`

**Interfaces:**
- Consumes: Task 1 (`Capacidades`, `limpiar_texto`).
- Produces: `ErrorAutenticacion`, `ErrorSinOnvif`, `ErrorPerfil` (todas `Exception`, mensajes **sin la clave**); `@dataclass PerfilOnvif` (`marca`, `modelo`, `firmware`, `capacidades: Capacidades`, `url_rtsp: str` con `repr=False`, `a_dict() -> dict` con `url_rtsp_enmascarada` y sin credenciales); `perfil_onvif.perfilar(ip: str, puerto: int, usuario: str, clave: str, cliente_fabrica=None) -> PerfilOnvif`; `perfil_onvif.enmascarar_url(url: str) -> str` (`rtsp://***:***@host/…`); `perfil_onvif.url_con_credenciales(url, usuario, clave) -> str` (cita caracteres especiales con `urllib.parse.quote`); `ClienteOnvifReal(ip, puerto, usuario, clave)` (adaptador sobre `onvif.ONVIFCamera` con `info()`, `servicios()`, `perfiles()`, `stream_uri(token)`, `nodos_ptz()`, `fecha_hora()`; los fallos de autenticación del SOAP se traducen a `ErrorAutenticacion`, la ausencia del servicio a `ErrorSinOnvif`, el resto a `ErrorPerfil`).
- [ ] **Step 1: tests (rojo)** con un `ClienteFalso` inyectado: cámara PTZ con zoom (`servicios` incluye `ptz`, un nodo con pan-tilt y zoom) → `capacidades.ptz and ptz_zoom`, `canales == 1`; fija (sin servicio PTZ) → `ptz False`; servicio PTZ presente pero nodo sin pan-tilt → `ptz False`; 8 fuentes de video → `canales == 8` (grabador); `stream_uri` devuelve `rtsp://192.168.1.10:554/Streaming/Channels/101` y la clave `p@ss:/#?` queda **citada** dentro de `url_rtsp`; `ClienteFalso` que lanza `ErrorAutenticacion` → se propaga como tal y el mensaje no contiene la clave; que lanza `ErrorSinOnvif` y `TimeoutError` → `ErrorSinOnvif`/`ErrorPerfil`; modelo/firmware hostiles recortados y limpios; `hora_camara_utc` se lee si existe. **Review Focus 1:** con una clave centinela (`ZZ-CLAVE-ZZ`) ni `repr(perfil)`, ni `str(perfil)`, ni `perfil.a_dict()`, ni el mensaje de **ninguna** excepción, ni lo capturado por `caplog` contienen la centinela; `enmascarar_url("rtsp://u:ZZ@10.0.0.5/x")` → sin `u` ni `ZZ`.
- [ ] **Step 2: correr** `pytest tests/deteccion/test_perfil_onvif.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** `ClienteOnvifReal` reutiliza los puertos del catálogo (Tapo 2020 como hoy en `ptz_service`) y declara en su docstring que **no se probó contra hardware real** (D4); un test solo comprueba que se construye con `ONVIFCamera` sustituida y traduce una excepción de autenticación.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/deteccion/perfil_onvif.py tests/deteccion/test_perfil_onvif.py` — `feat: perfil ONVIF con credenciales del usuario (capacidades, URL RTSP y sin filtrar la clave)`.

---

### Task 7: Orquestador del escaneo

**Files:**
- Create: `app/deteccion/escaneo.py`, `tests/deteccion/test_escaneo.py`

**Interfaces:**
- Consumes: Tasks 1–5.
- Produces: `escaneo.PUERTOS_BASE = (554, 80, 443, 8000, 8080, 8899, 2020, 37777)`; `escaneo.RedReal` (métodos `descubrir_onvif()`, `tabla_arp()`, `barrer(hosts, puertos, cancelar, progreso)`, `http(ip, puerto)`, `rtsp(ip, puerto)`, `onvif_info_sin_clave(ip, xaddr) -> Optional[dict]`, todos delegando en las Tareas 3–4; `onvif_info_sin_clave` hace `GetDeviceInformation` **sin credenciales** y devuelve `None` si pide autenticación); `escaneo.escanear(rango: str, catalogo, red=None, progreso=None, cancelar=lambda: False, maximo=512) -> list[Dispositivo]`; `escaneo.ErrorEscaneo(Exception)`. El escaneo solo ve el equipo grabador; sus canales (las cámaras analógicas) se conocen al dar credenciales (Tarea 8).
- [ ] **Step 1: tests (rojo)** con una `RedFalsa` de 5 equipos (una Hikvision PTZ con scopes, una Dahua solo por puerto 37777+banner, una Tapo solo por MAC, un NVR, un host con solo ARP y ningún puerto): devuelve 4 dispositivos (el host que solo está en ARP **no** es un equipo de video) con marca/categoría esperadas; `escanear("8.8.8.0/24", …)` y `"192.168.0.0/16"` lanzan `RangoNoPermitido` **antes de llamar a la red** (la `RedFalsa` cuenta sus llamadas = 0); dos respuestas de la misma IP y de la misma MAC con IP distinta no duplican; `cancelar` activado a mitad devuelve lo hecho sin lanzar; `progreso(hechos, total)` llega con valores crecientes y termina en `(total, total)`; una fuente que lanza (`descubrir_onvif` con `OSError`) no impide el resultado de las demás y queda en `motivos["descubrimiento"]` de cada dispositivo; más de `maximo` candidatos → se recorta y no explota; **Review Focus 1:** `RedFalsa.onvif_info_sin_clave` registra los argumentos que recibe y ninguno es una credencial (el orquestador no tiene parámetros `usuario`/`clave`).
- [ ] **Step 2: correr** `pytest tests/deteccion/test_escaneo.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** (orden: validar rango → WS-Discovery y barrido en paralelo → ARP → banners solo de hosts candidatos → `huella.identificar`).
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/deteccion/escaneo.py tests/deteccion/test_escaneo.py` — `feat: orquestador del escaneo (descubrimiento, sondas y huella, cancelable y sin credenciales)`.

---

### Task 8: Persistencia y registro de cámaras detectadas

**Files:**
- Create: `db/08_camaras_perfil.sql`, `app/services/registro_camaras_service.py`, `tests/models/test_camara_model_perfil.py`, `tests/services/test_registro_camaras_service.py`, `tests/controllers/test_app_camaras_sin_credenciales.py`
- Modify: `app/models/camara_model.py`, `app/controllers/app_controller.py`, `app/controllers/camara_controller.py`, `app/views/camaras_view.py` (`MARCAS`, columnas Modelo/Tipo/Acceso)

**Interfaces:**
- Consumes: Tasks 1, 6 (`Dispositivo`, `PerfilOnvif`, `Capacidades`).
- Produces: `db/08_camaras_perfil.sql` (mismo estilo que el 07, seguro de re-ejecutar: quita el `CHECK` de `Marca` buscándolo en `sys.check_constraints` —es anónimo— y agrega `Modelo NVARCHAR(100)`, `Ip NVARCHAR(45)`, `Mac NVARCHAR(17)`, `Categoria NVARCHAR(12)`, `Firmware NVARCHAR(60)`, `Acceso NVARCHAR(16)`, `Capacidades NVARCHAR(MAX)`, `IdEquipoPadre INT NULL REFERENCES cam.Camaras`, `Canal INT NULL`, todas NULL). `camara_model.listar(incluir_inactivas=False)` devuelve las columnas nuevas si existen y **cae a la consulta anterior si la BD no tiene el script 08** (atrapa el error de columna inexistente); `camara_model.crear_detectada(id_zona, nombre, marca, modelo, ip, mac, categoria, acceso, url, capacidades_json, firmware=None, id_equipo_padre=None, canal=None) -> int`; `camara_model.actualizar_perfil(id_camara, url, modelo, firmware, categoria, capacidades_json, acceso) -> None`. `registro_camaras_service.registrar(dispositivo: Dispositivo, zona: str, nombre: Optional[str] = None, perfil: Optional[PerfilOnvif] = None) -> dict` (devuelve la fila de cámara con las claves de `listar`; sin `perfil` queda `acceso="sin_credenciales"` y `UrlConexion` vacía; con `perfil` queda `completo` con la URL y las capacidades); `registro_camaras_service.dar_credenciales(id_camara: int, perfil: PerfilOnvif) -> dict`; `registro_camaras_service.requiere_video(camara: dict) -> bool` (`False` si `Acceso == "sin_credenciales"`); `registro_camaras_service.canales_de(equipo: dict, perfil: PerfilOnvif) -> list[Dispositivo]` (un `Dispositivo` por canal con `categoria="canal_dvr"`, `ip` del equipo, `motivos["canal"]="canal N de <modelo>"`; vacío si `perfil.capacidades.canales <= 1`) y `registrar(...)` acepta `id_equipo_padre`/`canal` para guardarlos (cada canal se registra en su propia zona, como una cámara).
- [ ] **Step 1: tests (rojo).** Modelo (con `query/execute` falsos, estilo `test_zona_alias_model.py`): `listar` pide las columnas nuevas; si la primera consulta lanza un error de columna inexistente reintenta con la anterior y devuelve filas sin las claves nuevas; `crear_detectada` y `actualizar_perfil` envían el SQL y los parámetros esperados. Servicio (modelos falsos): `registrar` sin perfil → `Acceso="sin_credenciales"`, `UrlConexion` vacía/None, zona creada con `zona_model.obtener_o_crear`, la capacidad `None`; con perfil → `completo`, URL del perfil y `Capacidades` como JSON válido; una cámara de marca no incluida en la lista vieja (`"Imou"`) se registra sin error; `dar_credenciales` actualiza la fila y devuelve `completo`; **la clave nunca aparece** en lo que devuelve `registrar`/`dar_credenciales` salvo dentro de `UrlConexion` (que es donde ya vive hoy) ni en las excepciones. `requiere_video` falso para `sin_credenciales` y verdadero para filas antiguas sin la clave `Acceso`; `canales_de` con un perfil de 8 canales devuelve 8 dispositivos `canal_dvr` numerados 1–8 y con uno solo devuelve `[]`; registrar el canal 3 guarda `IdEquipoPadre` y `Canal=3`. En el radar (Tarea 9) tras dar credenciales a un grabador sus canales aparecen bajo él, cada uno con el icono `canal_dvr` y registrable en una zona. **Review Focus 4** (`test_app_camaras_sin_credenciales.py`, con el `app` de `test_app_cableado_fase2`): con una cámara `sin_credenciales` en `camara_model.listar`, `AppController` arranca, el dashboard no tiene un cuadro de video para ella, `MonitoreoController` no crea un `CamaraThread` para ella, y la pestaña Cámaras sí la lista con su estado; una BD sin el script 08 (filas sin las claves nuevas) sigue arrancando igual.
- [ ] **Step 2: correr** `pytest tests/models/test_camara_model_perfil.py tests/services/test_registro_camaras_service.py tests/controllers/test_app_camaras_sin_credenciales.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** `AppController` filtra con `requiere_video` antes de pasar las cámaras a `MainWindow` y `MonitoreoController`; `CamaraController.cargar` muestra todas; `CamarasView.MARCAS` pasa a una lista abierta (el combo sigue editable) y la tabla gana columnas Modelo, Tipo y Acceso.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add db/08_camaras_perfil.sql app/services/registro_camaras_service.py app/models/camara_model.py app/controllers/app_controller.py app/controllers/camara_controller.py app/views/camaras_view.py tests/models/test_camara_model_perfil.py tests/services/test_registro_camaras_service.py tests/controllers/test_app_camaras_sin_credenciales.py` — `feat: guardar el perfil de la camara (script 08) y registrar las detectadas, con o sin credenciales`.

---

### Task 9: El radar — iconos, vista, hilo y controlador

**Files:**
- Create: `app/views/UI/iconos_camara.py`, `app/views/radar_view.py`, `app/controllers/radar_controller.py`, `tests/views/test_iconos_camara.py`, `tests/views/test_radar_view.py`, `tests/controllers/test_radar_controller.py`
- Modify: `app/views/camaras_view.py` (botón «Buscar cámaras (Radar)» y señal), `app/controllers/camara_controller.py`, `app/controllers/app_controller.py` (aviso a la bitácora), `conftest.py` (fakes/estado)

**Interfaces:**
- Consumes: Tasks 1, 2, 6, 7, 8.
- Produces: `iconos_camara.icono(categoria: str, tamano: int = 32) -> QIcon` (SVG propios embebidos como texto, dibujados con `QSvgRenderer`; una categoría desconocida devuelve el icono de `desconocida`) y `iconos_camara.CATEGORIAS_CON_ICONO` (las 7 de `modelos.CATEGORIAS`). `RadarView(QWidget)`: señales `escanear_solicitado = pyqtSignal(str)` (rango), `cancelar_solicitado = pyqtSignal()`, `registrar_solicitado = pyqtSignal(dict)` (`{"ip","zona"}`), `credenciales_solicitadas = pyqtSignal(dict)` (`{"ip","usuario","clave"}`); métodos `set_rango(texto)`, `set_zonas(list)`, `set_estado(texto)`, `set_catalogo(texto)`, `set_escaneando(bool)`, `limpiar()`, `mostrar_dispositivo(d: dict)` (fila: icono, IP, marca, modelo, tipo, acceso, confianza, motivo; **texto plano**), `permitir_escanear(bool)`; el dibujo del barrido es un `RadarWidget` interno que gira con un `QTimer` mientras `set_escaneando(True)` y **se detiene** al terminar/cerrar. `RadarController(view, usuario, escanear=escaneo.escanear, perfilar=perfil_onvif.perfilar, registrar=registro_camaras_service.registrar, dar_credenciales=…, on_camara_agregada, on_aviso)` con `HiloEscaneo(QThread)` (señales `dispositivo = pyqtSignal(dict)`, `progreso = pyqtSignal(int, int)`, `terminado = pyqtSignal(int)`, `fallo = pyqtSignal(str)`). `CamarasView.radar_solicitado = pyqtSignal()`; `CamaraController` abre el radar como diálogo solo para Administrador.
- [ ] **Step 1: tests (rojo).** Iconos: los 7 devuelven un `QIcon` no nulo, con pixmaps **distintos entre sí** (compara las imágenes) y `icono("loquesea")` == el de `desconocida`; funciona sin `QApplication` extra (la de `conftest`). Vista: `mostrar_dispositivo` agrega una fila con el icono de su categoría y los textos; un modelo `<b>x</b>` queda literal en `item.text()` (sin HTML); `set_escaneando(True)` deshabilita «Escanear», habilita «Cancelar» y arranca el temporizador, `False` lo detiene (`QTimer.isActive()`); un rango vacío no emite; «Registrar» sin fila seleccionada o sin zona no emite y con ambos emite `{"ip","zona"}`; «Dar credenciales» emite `{"ip","usuario","clave"}` y **limpia** el campo de clave tras emitir; `permitir_escanear(False)` oculta los controles de escaneo; la barra muestra la fecha del catálogo y «actualización: Fase 2». Controlador (con `escanear` falso, sin red): un escaneo emite un `dispositivo` por equipo y `terminado(n)`; **no apila** (un segundo `escanear_solicitado` mientras corre no crea otro hilo); `cancelar_solicitado` activa el `cancelar` del escáner y el hilo termina; un rango no permitido muestra el motivo y no inicia el hilo (`RangoNoPermitido`); un `Operador` no escanea ni registra aunque emita la señal; cerrar el controlador/diálogo cancela y espera el hilo (sin hilos colgados al terminar el test); `registrar_solicitado` sin credenciales llama `registrar` sin perfil y `on_aviso` recibe **exactamente** «Cámara <marca> <modelo> detectada y registrada en <zona>. Para ver su video y usar sus comandos, ingresa su usuario y clave en Cámaras > Radar.» y **no** llama `on_camara_agregada`; `credenciales_solicitadas` con credenciales buenas (perfilar falso) llama `dar_credenciales` y luego `on_camara_agregada(camara)`; con `ErrorAutenticacion` muestra «Usuario o clave incorrectos» y no registra; la clave **no aparece** en el aviso, en la bitácora ni en ninguna señal emitida (centinela).
- [ ] **Step 2: correr** `pytest tests/views/test_iconos_camara.py tests/views/test_radar_view.py tests/controllers/test_radar_controller.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** SVG sencillos y reconocibles (cámara fija, domo PTZ, cámara genérica, caja NVR, caja DVR, canal de DVR, interrogación), sin recursos externos; barrido con `QPainter` (círculos concéntricos y un sector que gira; los equipos se colocan en ángulos deterministas por IP); `QMessageBox` solo para errores y mockeado en tests. Verificar a mano que `RadarView()` y `RadarDialog` se construyen: `venv/Scripts/python.exe -c "from PyQt6.QtWidgets import QApplication; import sys; a=QApplication(sys.argv); from app.views.radar_view import RadarView; RadarView(); print('ok')"` → Expected: `ok`.
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/views/UI/iconos_camara.py app/views/radar_view.py app/controllers/radar_controller.py app/views/camaras_view.py app/controllers/camara_controller.py app/controllers/app_controller.py conftest.py tests/views/test_iconos_camara.py tests/views/test_radar_view.py tests/controllers/test_radar_controller.py` — `feat: radar de camaras (iconos por categoria, escaneo cancelable, registro y credenciales)`.

---

### Task 10: Jarvis se adapta a cada cámara

**Files:**
- Modify: `app/controllers/entorno_monitoreo.py` (o `monitoreo_controller._mover_camara`), `app/jarvis/acciones.py` (`_REGLAS_PROHIBIDAS`, `MENSAJE_AYUDA`), `app/views/dashboard_view.py` (manual), `tests/controllers/test_entorno_monitoreo.py`, `tests/jarvis/test_acciones.py`, `tests/jarvis/test_interprete.py`, `tests/jarvis/test_propiedades_seguridad.py`, `tests/views/test_manual_jarvis.py`

**Interfaces:**
- Consumes: Tasks 1, 8 (`Capacidades`, filas con `Categoria`/`Capacidades`).
- Produces: `EntornoMonitoreo.mover(zona, direccion)` consulta la cámara de la zona: si su `Categoria` es `fija`/`canal_dvr` o sus `Capacidades` (JSON) dicen `ptz: false`, responde `«La cámara de <zona> no se mueve (es fija).»` **sin lanzar el hilo ONVIF**; con `ptz: true` o **sin capacidades guardadas** (cámaras anteriores a esta función) se comporta exactamente como hoy. Nueva regla en `_REGLAS_PROHIBIDAS`: verbos de buscar/escanear/detectar/descubrir/agregar/registrar/conectar + objetos `camara`, `camaras`, `red`, `radar`, `nvr`, `dvr`. La ayuda y el manual dicen que los comandos se adaptan a cada cámara y que buscar/agregar cámaras se hace a mano en Cámaras > Radar.
- [ ] **Step 1: tests (rojo).** Entorno: cámara con `Categoria="fija"` → mover devuelve el mensaje y el hilo PTZ **no se crea** (fake que cuenta); `Capacidades='{"ptz": false,…}'` → igual; `ptz: true` → crea el hilo como hoy; fila **sin** `Categoria`/`Capacidades` → crea el hilo como hoy (regresión: los tests existentes de mover siguen verdes); `Capacidades` con JSON roto → como hoy (no explota). Prohibidas: «busca cámaras», «escanea la red», «detecta las cámaras», «descubre cámaras en la red», «agrega la cámara del patio», «registra un nvr», «conecta el dvr» → `es_prohibida`; **no** lo son «reconecta la cámara del patio», «¿qué cámaras están caídas?», «cuántas cámaras hay», «muestra la cámara del patio»; el test existente `test_ningun_par_prohibido_deja_de_serlo_tras_normalizar` sigue verde con la regla nueva; en `test_propiedades_seguridad.py` ninguna de esas frases llega al entorno ni crea pendiente. Ayuda/manual: mencionan «Radar» y que los comandos se adaptan a cada cámara; `MENSAJE_AYUDA_VOZ` no cambia.
- [ ] **Step 2: correr** `pytest tests/controllers/test_entorno_monitoreo.py tests/jarvis tests/views/test_manual_jarvis.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar** (leer `camaras_por_zona[zona]`; helper `_puede_moverse(camara) -> Optional[bool]`: `None` = no se sabe ⇒ como hoy).
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS.
- [ ] **Step 5: commit** `git add app/controllers/entorno_monitoreo.py app/jarvis/acciones.py app/views/dashboard_view.py tests/controllers/test_entorno_monitoreo.py tests/jarvis/test_acciones.py tests/jarvis/test_interprete.py tests/jarvis/test_propiedades_seguridad.py tests/views/test_manual_jarvis.py` — `feat: Jarvis se adapta a las capacidades de cada camara y buscar o agregar camaras es a mano`.

---

### Task 11: Evaluación simulada, documentación y prueba manual

**Files:**
- Create: `scripts/data/dispositivos_simulados.json`, `scripts/evaluar_deteccion.py`, `tests/scripts/test_evaluar_deteccion.py`, `docs/resultados/prueba_manual_deteccion.md`
- Modify: `README.md` (sección «5d. Radar de cámaras»), `tests/views/test_manual_jarvis.py`

**Interfaces:**
- Consumes: Tasks 2, 5, 6, 7.
- Produces: `evaluar_deteccion.evaluar(items: list, catalogo) -> dict` (por campo `marca`, `modelo`, `categoria` y por escenario `sin_clave`/`con_clave`/`onvif_apagado`: `{"total","correctos"}` y la lista de `errores` con el dispositivo y lo obtenido) y `main()` que escribe `docs/resultados/evaluacion_deteccion.md`. Cada ítem de `dispositivos_simulados.json`: `{"id","escenario","crudo": {...como en Tarea 5...},"esperado": {"marca","modelo","categoria"},"fuente"}`.
- [ ] **Step 1: tests (rojo).** El conjunto tiene **≥ 30** ítems, ≥ 8 marcas, los tres escenarios y las seis categorías; cada ítem cita una `fuente` `https://` (documentación pública del fabricante, verificada al construirlo) o la marca `"sintetico"` solo para casos adversos (pistas contradictorias, sin respuesta, banners hostiles); `evaluar` calcula los totales correctamente sobre un conjunto de 3 ítems de prueba; **ninguna ejecución errónea de seguridad**: ningún ítem produce una marca elegida cuando hay pistas contradictorias; el reporte generado contiene la frase literal «simulación escrita por el implementador» y la tabla por campo y escenario. README: la sección dice qué hace el radar, que **la precisión sobre equipos reales no está medida**, los límites del spec (analógicas solo como canales de DVR, ONVIF apagado, nube) y enlaza la guía manual.
- [ ] **Step 2: correr** `pytest tests/scripts/test_evaluar_deteccion.py tests/views/test_manual_jarvis.py -q -p no:cacheprovider` → Expected: FAIL.
- [ ] **Step 3: implementar.** Construir el conjunto con datos de documentación pública (cada banner, scope o prefijo de modelo con su fuente; lo que no se pueda sustentar se marca `"sintetico"` y se declara); ajustar `huella.PESOS`/`UMBRAL` con este conjunto **y documentar los valores finales**; correr `venv/Scripts/python.exe scripts/evaluar_deteccion.py` y anotar la tabla. `docs/resultados/prueba_manual_deteccion.md`: pasos para quien tenga equipos (ejecutar `db/08_camaras_perfil.sql`; abrir Cámaras > Radar con un equipo de cada marca disponible: Tapo, Imou/EZVIZ, Hikvision/Dahua, un DVR y un NVR; comprobar IP, marca, modelo, tipo e icono; registrar sin credenciales y ver el aviso en la bitácora; dar credenciales y ver el video y que «mueve el patio» funcione o responda «no se mueve» según la cámara; probar un equipo con ONVIF apagado; confirmar que «jarvis, busca cámaras» responde «eso se hace a mano»; confirmar que la clave no aparece en la bitácora; cancelar un escaneo; cerrar el diálogo a mitad de escaneo).
- [ ] **Step 4: correr** `pytest tests -q -p no:cacheprovider` → Expected: PASS (anotar la cifra total).
- [ ] **Step 5: commit** `git add scripts/data/dispositivos_simulados.json scripts/evaluar_deteccion.py tests/scripts/test_evaluar_deteccion.py tests/views/test_manual_jarvis.py docs/resultados/evaluacion_deteccion.md docs/resultados/prueba_manual_deteccion.md README.md app/deteccion/huella.py` — `feat: evaluacion simulada del radar, README y guia de prueba manual`.
