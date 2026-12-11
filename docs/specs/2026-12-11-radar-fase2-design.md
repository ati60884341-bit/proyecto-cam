# Radar Fase 2 — cuidado de la instalación (diseño)

Continúa `2026-11-29-deteccion-camaras-design.md` (sección 6). Aquí solo se fijan las decisiones de esta fase y cómo se entrega.

## 1. Intención
La Fase 1 encuentra y clasifica los equipos. La Fase 2 **cuida lo ya instalado**: sigue una cámara si cambia su IP, vigila su reloj,
avisa de firmware con fallas conocidas y revisa la seguridad de la red de cámaras. El motivo (del spec): bajar la fricción de cada
instalación y sostener el argumento de venta de CAM, con rigor de tesis (medición honesta, nada prometido que no se mida).

## 2. Objetivos, no objetivos y anti-objetivos
**Objetivos:** cambio de IP, hora de la cámara, auditoría pasiva, actualización firmada del catálogo y avisos de firmware, con
interfaz en el radar y avisos en la bitácora.
**No objetivos:** pentesting activo, OTA del programa, copia en la nube, configuración masiva, acceso remoto unificado.
**Anti-objetivos (fallaría aunque "funcione"):** probar claves por defecto o cualquier clave; enviar datos de la red de la
instalación a internet; corregir la hora o cambiar una IP sin que el Administrador lo pida; presentar un aviso de firmware como
certeza; inventar vulnerabilidades; que algo de esto bloquee o rompa la vigilancia si no hay internet.

## 3. Restricciones
- Sin equipos reales: todo se prueba con relojes, redes y cámaras ONVIF falsos. La precisión real sigue sin medirse y se declara.
- `app/deteccion/` queda **puro (sin Qt)**; hilos y vistas van en servicios, controladores y vistas, como en la Fase 1.
- Solo redes privadas y como máximo una /22 (guardas de la Fase 1). Un solo escaneo o tarea de red a la vez.
- Los logs y la bitácora **nunca** contienen la clave (hay un test que la busca en todo lo emitido).
- Con SQL Server: los scripts nuevos siguen el patrón de `db/17` (la app funciona sin correrlos).

## 4. Enfoques considerados
1. Un solo plan con las cinco piezas. Simple, pero nada se estrena hasta el final y la criptografía queda mezclada con lo demás.
2. **Dos entregas (elegido por el usuario).** 2A cuidado local; 2B catálogo firmado y avisos. Aísla lo delicado (clave, dependencia
   nueva) de lo que no depende de internet, y cada entrega se revisa y se mergea por separado.
3. Cinco mini-planes. Más ordenado, pero el costo de revisión y de merge es el mayor.

Catálogo actualizable: **A, un archivo en el repo de GitHub, firmado** (elegido por el usuario). Descartados: servidor propio (hay que
mantenerlo) y consulta en vivo por equipo (frágil y filtra datos de la red).

## 5. Entrega 2A — cuidado local (sin internet, sin dependencias nuevas)
- **Cambio de IP** (`app/deteccion/salud.py`): una cámara con `Mac` conocida que cae a `sin_senal` se busca en la subred (barrido
  corto + ARP), como máximo una búsqueda por minuto por cámara. Si aparece en otra IP: se reescribe el host de la URL, se actualiza
  `cam.Camaras.Ip`, se reconecta y la bitácora dice «[CAMARA] Patio cambió de IP: a → b». Si no aparece, no se hace nada.
- **Hora de la cámara** (`salud.py`): se compara `GetSystemDateAndTime` (ya existe `fecha_hora` en `ClienteOnvifReal`) con una
  referencia: SNTP (cliente mínimo, UDP 123) si hay internet; si no, el reloj del equipo, **indicándolo**. Se avisa en bitácora si la
  diferencia supera 5 s (configurable) y también si el reloj del equipo difiere de internet. Botón «Corregir hora» (solo
  Administrador, con credenciales) que fija la hora por ONVIF (`SetSystemDateAndTime`, método nuevo del cliente). Nunca automático.
- **Auditoría pasiva** (`app/deteccion/auditoria.py`): sin enviar una clave, marca (a) RTSP que responde `200` a `DESCRIBE` sin
  credenciales, (b) ONVIF que entrega `GetDeviceInformation` sin credenciales (informativo), (c) Telnet 23 o FTP 21 abiertos,
  (d) administración web solo por HTTP. Cada hallazgo con gravedad, explicación y recomendación, en el detalle del equipo.
- **Vista:** el detalle del equipo en el radar muestra la hora (diferencia), los hallazgos de auditoría y el botón «Corregir hora».
- **Jarvis:** «corrige la hora», «busca la cámara de nuevo» y «audita la red» son PROHIBIDAS por voz ("eso se hace a mano"), igual
  que buscar o agregar cámaras en la Fase 1.

## 6. Entrega 2B — catálogo firmado y avisos de firmware
- **Publicación:** `catalogo/catalogo_huellas.json` y `catalogo/catalogo_huellas.json.sig` en el repo de GitHub, leídos desde su URL
  raw. Los publica el mantenedor; CAM solo los lee.
- **Firma:** Ed25519 con la librería `cryptography`. La clave **pública** va dentro de la app; la **privada** la guarda el
  mantenedor fuera del repo y nunca se sube. Un script `scripts/firmar_catalogo.py` firma y verifica.
- **Reglas de aceptación** (se mantienen las de la Fase 1: un catálogo inválido se rechaza entero): firma válida; `version` mayor que
  la guardada; esquema válido. Si algo falla o no hay internet, **se queda con el último bueno** (cache local; si no hay, el incluido).
- **Cuándo:** al abrir el radar y a pedido; solo descarga, nunca envía datos de la instalación (una petición GET sin parámetros).
- **Avisos de firmware** (`app/deteccion/avisos.py`): `{marca, patron_modelo, firmware_hasta, id_publico, resumen, fuente_url}`. Con el
  firmware que la cámara informa se muestra «posible vulnerabilidad conocida» como **sugerencia**, con enlace a la fuente. Sin
  firmware: «no se pudo evaluar (falta usuario y clave)». **El catálogo incluido sigue sin avisos**: el mantenedor los carga desde
  listas públicas (CISA KEV/NVD) con su enlace y llegan por la actualización firmada.
- **Empaquetado:** `requirements.txt`, `CAM.spec` e `installer.iss` incorporan `cryptography`.

## 7. Pruebas y evaluación
TDD con relojes, redes y cámaras falsos. 2A: IP (aparece en otra IP / no aparece / límite por minuto), hora (diferencia, sin internet,
corrección solo a pedido), auditoría (cada hallazgo y el caso limpio), clave nunca en lo emitido, órdenes de Jarvis prohibidas.
2B: firma válida, firma inválida, versión que no sube, descarga que falla ⇒ último bueno, sin internet, aviso sí/no por rango de
firmware. Guía manual nueva en `docs/resultados/` para probar con equipos reales; el reporte declara lo simulado.

## 8. Lo que queda al constructor
Nombres exactos de funciones, formato de las señales Qt, diseño visual del detalle del equipo, intervalo de la vigilancia de hora,
servidor NTP por defecto (uno público estándar, configurable) y el orden de las tareas dentro de cada entrega.
No puede cambiar: nunca probar claves, nunca enviar datos de la red, solo redes privadas, nada se corrige sin pedirlo.

## 9. Decisiones que tomó el redactor (el usuario las puede cambiar)
Ed25519 con `cryptography`; rutas `catalogo/…` en el repo; 5 s de tolerancia de hora; una búsqueda por minuto por cámara; las tres
órdenes nuevas de Jarvis como PROHIBIDAS; descarga solo al abrir el radar o a pedido.
