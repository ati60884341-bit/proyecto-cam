# Detección y perfilado de cámaras («Radar») — diseño

Estado: **borrador para aprobación del usuario**. Fecha: 2026-11-29. Posición en la hoja de ruta del usuario: punto 4
(«auto-detección de cámaras, de cualquier marca»), después de Pilar 1 (visión), Pilar 2 (Jarvis); el pentesting queda para el
final por decisión del usuario.

## 1. Intención

Hoy el administrador agrega una cámara a mano: elige la zona, escribe marca y URL RTSP (con usuario y clave dentro). El programa
tampoco sabe **qué puede hacer** cada cámara: si pides «mueve la cámara del patio» a una fija, lo intenta y falla.

Se quiere que el programa **encuentre solo los equipos de video de la red local** y diga, de cada uno: IP, marca, modelo, **qué
tipo es** (cámara fija, PTZ, NVR, DVR o, para las analógicas, un canal de su DVR) y qué puede hacer; que el administrador solo
indique a qué zona va; y que **Jarvis se adapte a cada cámara** (solo mover una PTZ, etc.). Además, con internet y las cámaras en
la misma red, el programa cuida la instalación: la sigue encontrando si cambia su IP, vigila que su reloj sea correcto, avisa de
firmware con fallas conocidas y revisa la seguridad de la red de cámaras. Sin internet todo lo esencial sigue funcionando.

El motivo: bajar la fricción de cada instalación nueva y el argumento de venta de CAM («une cualquier marca»), con rigor de tesis
(medición honesta, nada prometido que no se mida).

## 2. Objetivos, no objetivos y anti-objetivos

**Objetivos**
- Radar que descubre y clasifica equipos con un icono por categoría y la razón de lo que no se pudo saber.
- Identificación **por capas** (varias fuentes suman pistas) de marca, modelo y tipo; perfilado completo al dar credenciales.
- Catálogo de huellas **local con actualización opcional** por internet.
- Capacidades por cámara guardadas en la BD y usadas por Jarvis.
- Cuatro funciones de cuidado (Fase 2): cambio de IP, hora, firmware vulnerable, auditoría pasiva de seguridad.

**No objetivos** (decisiones del usuario): copia de evidencias en la nube, acceso remoto unificado, configuración masiva, OTA del
programa y el pentesting activo (capítulo final de la tesis).

**Anti-objetivos (lo que lo haría fracasar aunque «funcione»)**
- Probar claves por defecto o adivinar credenciales, ni siquiera en la red propia.
- Enviar a internet datos de la red del usuario (IP, MAC completa, serie, credenciales). El catálogo solo se **descarga**.
- Escanear fuera de la red privada del propio equipo.
- Dejar un «Desconocido» mudo: cada dato que no se logra lleva su motivo.
- Prometer una precisión que no se midió con equipos reales.

## 3. Restricciones

- **Offline primero:** sin internet el radar usa el catálogo que ya tiene (el incluido o el último descargado) y lo dice:
  «Sin internet: catálogo del <fecha>. Conéctate para reconocer más modelos».
- Escaneo **solo en rangos privados** (10/8, 172.16/12, 192.168/16) y de la propia interfaz del equipo; máximo una subred /22 (1022
  hosts); tiempo y concurrencia acotados; solo el rol **Administrador**; antes de escanear un aviso con el rango que se va a mirar.
- **Credenciales** del usuario: nunca en logs ni en la bitácora; se guardan como hoy (dentro de la URL de la cámara en la BD) por
  decisión del usuario; el endurecimiento queda como límite documentado.
- Por **voz** no se busca, escanea ni se dan credenciales: «eso se hace a mano en pantalla» (acción PROHIBIDA, igual que configurar
  Telegram o crear alias). Jarvis solo **usa** lo que el radar ya registró.
- Convenciones del repo: identificadores en español sin tildes; tests en `tests/<área>/` sin `__init__.py` y con nombres de archivo
  únicos; commits con `Co-Authored-By`; `git add` por ruta explícita; el estado global nuevo se restablece en `conftest.py`.
- Dependencias: `onvif-zeep`, `requests`, `zeep` ya están. **Nueva:** `cryptography` (firma Ed25519 del catálogo). Sin
  `python-wsdiscovery`: la sonda WS-Discovery es un datagrama UDP a 239.255.255.250:3702 y se escribe a mano (menos dependencias).

## 4. Enfoques considerados

| Enfoque | Qué es | Por qué sí / no |
|---|---|---|
| **A. Por capas + catálogo actualizable (elegido)** | ONVIF sin clave + MAC + puertos + banners HTTP/RTSP + reglas por modelo; con clave, perfil ONVIF completo; catálogo local que se refresca por internet | Cada capa cubre el hueco de otra; funciona offline; no filtra datos de la red |
| B. Solo ONVIF | Probe ONVIF y listo | Falla en Imou/EZVIZ y en cualquier cámara con ONVIF apagado: «se vería mal» |
| C. Consulta en vivo a internet por equipo | Buscar el modelo en la web | Frágil, filtra datos de la red, no se puede probar sin equipos |

El usuario eligió A y las cuatro funciones de cuidado.

## 5. Arquitectura

Paquete nuevo `app/deteccion/` (puro, **sin Qt**, para probar sin red ni BD); los hilos y la vista están en controladores y vistas.

```
 Radar (vista)  ──señales──  RadarController (QThread por escaneo)
                                   │
        descubrimiento.py ──► evidencias crudas por IP ──► huella.py ──► Dispositivo
        (WS-Discovery, barrido TCP,        │                    ▲
         tabla ARP, banners)               │                    │ reglas
                                           │              catalogo.py (local + cache + actualización firmada)
   credenciales ──► perfil_onvif.py ──► Capacidades ──► BD (cam.Camaras) ──► Jarvis (EntornoMonitoreo)
   Fase 2: salud.py (IP, hora) · avisos.py (firmware) · auditoria.py (pasiva)
```

### 5.1 Modelos de datos (dataclasses, `app/deteccion/modelos.py`)
- `Evidencia`: una pista (`fuente`, `campo`, `valor`, `peso`). Fuentes: `onvif_scopes`, `onvif_info`, `mac_oui`, `puertos`,
  `banner_http`, `banner_rtsp`, `modelo_reglas`.
- `Dispositivo`: `ip`, `mac` (o None), `marca`, `modelo`, `categoria` (`fija|ptz|nvr|dvr|canal_dvr|desconocida`), `confianza`
  (`alta|media|baja`), `fuentes` (lista), `acceso` (`completo|sin_credenciales|sin_onvif`), `motivos` (por qué falta cada dato,
  p. ej. «pide usuario y clave», «ONVIF apagado»), `puertos` abiertos, `url_rtsp_sugerida`.
- `Capacidades`: `ptz` (bool), `ptz_zoom` (bool), `canales` (n), `firmware`, `serie_parcial` (solo para mostrar; nunca se envía),
  `hora_camara_utc`, `perfiles` (lista de nombre, resolución, URI).

### 5.2 Descubrimiento (`descubrimiento.py`)
1. **WS-Discovery:** sonda `Probe` (tipo `NetworkVideoTransmitter` y sin tipo) por UDP multicast; se leen `XAddrs` y los *scopes*
   (`onvif://www.onvif.org/name/…`, `hardware/…`, `type/…`, `location/…`). Es la fuente que más datos da sin credenciales.
2. **Barrido TCP** de la subred permitida a los puertos 554, 80, 443, 8000, 8080, 8899, 2020 y 37777 (conexión con timeout corto,
   concurrencia acotada). Un host con alguno abierto es candidato.
3. **MAC** por la tabla ARP del sistema (`arp -a` en Windows; se parsea y se prueba el parser con salidas reales de ejemplo).
4. **Banners:** `GET /` por HTTP/HTTPS (cabecera `Server`, `<title>`, rutas conocidas del catálogo) y `OPTIONS`/`DESCRIBE` RTSP sin
   credenciales (cabecera `Server`; el código 401 vs 200 también es una pista: 200 sin clave es un hallazgo de seguridad).
Todo con timeouts; un fallo de una fuente no tumba las otras. Las funciones de red reciben **sockets/clientes inyectables** para
probarlas con dispositivos simulados.

### 5.3 Huella (`huella.py`)
Función pura `identificar(evidencias, catalogo) -> Dispositivo`: cada evidencia suma peso a una hipótesis de marca; gana la de mayor
suma si supera un umbral y la diferencia con la segunda es clara (si no: `marca="Desconocida"` y se explica). El **modelo** sale de
`onvif_scopes`/`onvif_info`/banners; la **categoría** sale de: tipo ONVIF (`NetworkVideoRecorder` ⇒ NVR), reglas por modelo del
catálogo (p. ej. prefijos que ya dicen su tipo), número de canales (más de uno ⇒ NVR/DVR), y, con credenciales, el servicio PTZ real.
Un DVR/NVR con N canales genera N `canal_dvr`: **las analógicas aparecen como canales de su DVR** (decisión del usuario).
Nunca se inventa: si un dato falta, `None` y su motivo en `motivos`.

### 5.4 Perfil con credenciales (`perfil_onvif.py`)
Con usuario/clave que **escribe el usuario**: `GetDeviceInformation` (fabricante, modelo, firmware), `GetCapabilities/GetServices`
(PTZ), `GetProfiles` y `GetStreamUri` (URL RTSP real), `GetPtzConfigurations`/nodos (pan-tilt, zoom), `GetSystemDateAndTime`.
Puerto ONVIF desde el catálogo (Tapo 2020, etc., como hoy en `ptz_service`). Un fallo de autenticación se distingue de «ONVIF
apagado» y de «sin respuesta». Para equipos sin ONVIF usable, plantillas RTSP por marca del catálogo, verificadas con `DESCRIBE`.

### 5.5 Catálogo (`catalogo.py`, datos en `app/deteccion/datos/catalogo_huellas.json`)
JSON versionado: `version` (entero creciente), `generado`, `oui` (prefijo de 3 bytes → fabricante), `marcas` (puertos, banners como
patrones, plantillas RTSP, puerto ONVIF, reglas de modelo `{patron, categoria}`), `avisos` (firmware; ver 6.3).
- **Incluido** en el repositorio y generado por script (`scripts/generar_catalogo.py`): la tabla OUI sale del **registro público
  del IEEE** filtrada a fabricantes de video, **no de memoria**; las reglas de modelo se escriben a mano, cada una con su fuente.
- **Actualización** (opcional, apagable desde Cámaras): descarga de una URL configurable (`CAM_CATALOGO_URL`; **por defecto vacía**
  porque el repo no tiene remoto: sin URL, la pantalla dice «sin fuente de actualización configurada»). Se valida: tamaño máximo,
  esquema, `version` mayor que la actual y **firma Ed25519** (la clave pública va en el programa; sin clave de firma válida no se
  acepta, porque un hash publicado en el mismo servidor solo prueba integridad, no autoría). Se guarda en una caché local y, si
  la actualización falla, se sigue con el último catálogo bueno. Nunca se envía nada: solo `GET`.
- El script de firma del mantenedor (`scripts/firmar_catalogo.py`) y el procedimiento de publicación se documentan.

### 5.6 Persistencia (`db/08_camaras_perfil.sql`, seguro de re-ejecutar; la app funciona si no se corrió)
- Quita el `CHECK` de `Marca` (se busca su nombre en `sys.check_constraints`: es anónimo) para admitir cualquier marca.
- Columnas nuevas en `cam.Camaras`, todas NULL: `Modelo`, `Ip`, `Mac`, `Categoria`, `Firmware`, `Acceso`, `Capacidades` (JSON),
  `IdEquipoPadre` y `Canal` (los canales de un DVR/NVR apuntan al equipo).
- `camara_model.listar` devuelve las columnas nuevas si existen; una BD sin el script 08 sigue funcionando como hoy.

### 5.7 Radar (vista y controlador)
- Pestaña/diálogo **«Radar»** dentro de Cámaras. Dibujo con `QPainter` (barrido circular animado; los equipos aparecen al
  detectarse) y una tabla al lado: icono, IP, marca, modelo, tipo, acceso, confianza, motivo. **Iconos vectoriales propios** (SVG
  embebidos como texto, `QtSvg`) para fija, PTZ, NVR, DVR, canal de DVR y desconocida, más un distintivo de «pide clave».
- Barra de estado: red que se escanea, hosts revisados, **estado de internet y fecha del catálogo**.
- Escaneo en un `QThread` con señal por dispositivo (aridad de señales y fakes en `conftest.py`, como el resto del repo);
  se puede cancelar; no apila escaneos.
- Acciones sobre un equipo: **Registrar en una zona** (combo de zonas existentes o nueva) y **Dar credenciales** (diálogo usuario/
  clave → perfil ONVIF → rellena modelo, capacidades y URL RTSP → la cámara pasa a `Acceso=completo`).
- Al registrar sin credenciales, la cámara queda `Acceso=sin_credenciales` (sin URL de video) y la bitácora dice: «Cámara <marca
  modelo> detectada y registrada en <zona>. Para ver su video y usar sus comandos, ingresa su usuario y clave en Cámaras > Radar».
- Una cámara `sin_credenciales` (sin URL de video) **no arranca hilo ni aparece en el dashboard** hasta tener credenciales; en la
  lista de Cámaras figura con su estado. Al darlas pasa a `completo` y entra al monitoreo como cualquier cámara agregada.
- Solo Administrador. Los demás roles no ven el botón de escanear.

### 5.8 Jarvis y capacidades
- `EntornoMonitoreo.mover(zona, direccion)` consulta las capacidades de esa cámara: si es **fija o canal sin PTZ**, responde «La
  cámara de <zona> no se mueve (es fija)» sin lanzar el hilo ONVIF; si no hay capacidades guardadas (cámara anterior a esta
  función) **se comporta como hoy**. El zoom por voz sigue siendo digital (sirve a cualquier cámara).
- «Busca cámaras», «escanea la red» y «agrega la cámara» son PROHIBIDAS por voz (nueva regla en `_REGLAS_PROHIBIDAS`).
- La ayuda y el manual mencionan que los comandos se adaptan a cada cámara.

## 6. Fase 2 — cuidado de la instalación

### 6.1 Cambio de IP
Cámara con `Mac` conocida que cae a `sin_senal`: se busca esa MAC en la subred (ARP tras un barrido corto, con límite de una
búsqueda por minuto por cámara). Si aparece en otra IP: se reescribe el host de la URL, se actualiza la BD, se reconecta y la
bitácora dice «[CAMARA] Patio cambió de IP: a → b». Si no aparece, no se hace nada.

### 6.2 Hora de la cámara
Comparar `GetSystemDateAndTime` con una hora de referencia: **SNTP** contra un servidor NTP si hay internet (cliente SNTP mínimo,
UDP 123) y, sin internet, contra el reloj del equipo (indicándolo). Se avisa en bitácora si la diferencia supera 5 s (configurable)
y también si **el reloj del propio equipo** difiere de internet. Un botón «Corregir hora» (Administrador, con credenciales) fija la
hora de la cámara por ONVIF con la referencia verificada. Nunca se corrige sin pedirlo.

### 6.3 Avisos de firmware
`avisos` del catálogo: `{marca, patron_modelo, firmware_hasta, id_publico, resumen, fuente_url}`. Con el firmware que la cámara
informa se muestra «posible vulnerabilidad conocida» como **sugerencia**, nunca como certeza. **El catálogo incluido empieza sin
avisos**: no se inventa ninguna vulnerabilidad; el mantenedor las carga desde listas públicas (CISA KEV/NVD) con su enlace, y
llegan a los equipos por la actualización firmada. Sin firmware informado: «no se pudo evaluar (falta usuario y clave)».

### 6.4 Auditoría pasiva
Sin enviar una sola clave: marca como hallazgo (a) RTSP que responde `200` a `DESCRIBE` sin credenciales, (b) ONVIF que entrega
`GetDeviceInformation` sin credenciales (informativo), (c) puertos de administración inseguros abiertos (Telnet 23, FTP 21) y (d)
administración web solo por HTTP. Cada hallazgo con gravedad, explicación y recomendación en el detalle del equipo; sin base de
datos de intrusión ni pruebas activas (eso es el capítulo de pentesting final).

## 7. Evaluación (honesta)
No hay equipos reales. Se construye un **conjunto de dispositivos simulados** (`scripts/data/dispositivos_simulados.json`, al
menos 30, de varias marcas y categorías, cada uno con lo que respondería: scopes, banners, MAC, puertos y respuestas ONVIF) con la
etiqueta correcta, y `scripts/evaluar_deteccion.py` mide por campo (marca, modelo, categoría) y por escenario (sin clave / con
clave / ONVIF apagado / sin internet). El reporte **declara que es simulación escrita por el implementador**, no precisión sobre
equipos reales. Una guía `docs/resultados/prueba_manual_deteccion.md` queda lista para cuando haya equipos (Tapo, Imou/EZVIZ,
Hikvision/Dahua, un DVR, un NVR). Los banners y scopes simulados se toman de documentación pública de cada fabricante, citada.

## 8. Pruebas
TDD con red y BD falsas: parser WS-Discovery con respuestas de ejemplo; parser ARP; huella (cada regla y los empates); catálogo
(carga, esquema inválido, versión que no sube, firma inválida, descarga que falla ⇒ se queda con el último bueno, sin internet);
guardas de red (rango público rechazado, /16 rechazado); perfil ONVIF con un cliente simulado; migración 08 (script revisado y
`camara_model` con y sin columnas); radar (señales, cancelación, un solo escaneo); registro sin y con credenciales; Jarvis (mover
una fija, una PTZ, una cámara sin capacidades; las nuevas órdenes PROHIBIDAS); y para la Fase 2 sus servicios con relojes y redes
falsos. Seguridad: los logs y la bitácora **nunca** contienen la clave (test que busca la clave en todo lo emitido).

## 9. Fases
1. **Fase 1 — Radar:** catálogo (incluido, sin actualización), descubrimiento, huella, perfil ONVIF, migración 08, vista y
   controlador del radar con iconos, registro con/sin credenciales, capacidades en Jarvis, evaluación simulada, documentación y guía
   de prueba manual.
2. **Fase 2 — Cuidado:** actualización firmada del catálogo, cambio de IP, hora, avisos de firmware, auditoría pasiva.
(Cada fase con su plan, ejecución, revisión final independiente y merge solo con el «Haz merge» del usuario.)

## 10. Riesgos y lo que no se sabe
- **Sin equipos reales:** la precisión sobre dispositivos de verdad es desconocida hasta probar; se declara.
- Muchas Imou/EZVIZ de consumo traen ONVIF apagado o solo funcionan por nube: se verán por MAC/puertos/banner, a veces solo como
  «Desconocida» con su motivo.
- El firmware exacto y la serie casi siempre exigen credenciales.
- La tabla ARP de Windows solo conoce hosts con los que el equipo ya habló: el barrido TCP previo la llena.
- Hay que elegir dónde se publica el catálogo y quién guarda la clave de firma (el repo no tiene remoto).
- Las credenciales siguen en la URL en la BD (decisión del usuario); queda como límite de seguridad documentado.
- Firewalls/VLAN: solo se ve la subred del equipo; cámaras en otra VLAN no aparecen.

## 11. Lo que queda al constructor
Nombres de módulos y funciones exactos, el formato exacto de las señales Qt, el diseño gráfico de los iconos y del radar, el umbral y
los pesos de la huella (se ajustan con el conjunto simulado y se documentan), la lista inicial de reglas de modelo con sus fuentes y
el orden de las tareas dentro de cada fase. No puede cambiar: nunca probar claves, nunca enviar datos de la red, solo rangos
privados, Administrador para escanear, nada de buscar/escanear/credenciales por voz, ni «no inventar vulnerabilidades».
