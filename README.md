# CAM — Sistema Inteligente de Videovigilancia y Auditoria

Software de escritorio (Python + PyQt6, arquitectura **MVC**) con base de datos
**SQL Server** (triggers de auditoria) para el proyecto "Sistema Inteligente de
Videovigilancia y Auditoria" (4 zonas: Ingreso, Patio, Estacionamiento, Pasillo).

## Estructura (MVC)

```
ProyectoCAM/
  db/                    scripts SQL Server (schema, triggers, seed)
  app/
    database/             conexion_bd.py: conexion a SQL Server (pyodbc)
    models/                Modelo: una clase/archivo por entidad (consultas SQL)
    views/                 Vista: pantallas PyQt6 (login, dashboard, tablas, etc.)
      UI/                   frames y dialogos reutilizables (QFrame, QDialog)
    controllers/           Controlador: logica que conecta vista <-> modelo
    services/              camara (QThread), sabotaje, voz, panico, fatiga, SHA-256
    main.py                punto de entrada
  evidencias/              fotos/videos capturados (se crea solo)
```

## 1. Base de datos

Requiere SQL Server (local, autenticacion de Windows). Ejecutar en orden:

```bash
sqlcmd -S localhost -E -C -i db/01_schema.sql
sqlcmd -S localhost -E -C -i db/02_triggers.sql
sqlcmd -S localhost -E -C -i db/03_seed.sql
```

Si ya tenia la base creada con una version anterior, ejecute tambien las migraciones
incrementales (son seguras de re-ejecutar): `db/05_alter_amenaza.sql` y
`db/06_auditoria_comandos.sql` (agrega a `ComandosVoz` el origen de cada orden de Jarvis
y como se confirmo; la aplicacion funciona aunque no la corra, solo no guarda esos datos).

Esto crea la base `bd_cam_seguridad`, el esquema `cam` y **5 triggers**:

| Trigger | Evento | Que hace |
|---|---|---|
| `trg_HistorialIncidencias` | AFTER UPDATE en Incidencias | Bitacora de cambios de estado/severidad |
| `trg_RegistroNuevaIncidencia` | AFTER INSERT en Incidencias | Si es tipo `Panico`, crea la alerta con bloqueo de borrado |
| `trg_BloqueoBorradoEvidencias` | INSTEAD OF DELETE en Evidencias | Cadena de custodia: bloquea el borrado si hay panico activo en la zona |
| `trg_EscalamientoSabotajeRepetido` | AFTER INSERT en Incidencias | 3+ sabotajes en 10 min en una zona -> incidencia critica automatica |
| `trg_CierreTurno` | AFTER UPDATE en Turnos | Al cerrar un turno, calcula y registra su duracion |

Puede probarlos con `db/04_test_triggers.sql`.

## 2. Dependencias de Python

```bash
pip install -r requirements.txt
```

Incluye: `pyodbc`, `PyQt6`, `opencv-python`, `pyttsx3`, `SpeechRecognition`,
`pyaudio`, `mediapipe`, `matplotlib`.

Si `pyaudio` o `mediapipe` no instalan en su equipo, la app sigue funcionando:
el asistente de voz y la deteccion de gesto se desactivan solos y quedan los
reemplazos manuales (campo de texto de comandos, boton "Simular Modo Panico").

## 3. Ejecutar

```bash
python app/main.py
```

Usuarios de demo (clave para ambos: `123456`):

- `admin` — rol Administrador (puede eliminar evidencias)
- `vigilante` — rol Vigilante

## 4. Guion de demo sugerido (en vivo ante el jurado)

1. **Login** con `vigilante` / `123456`.
2. **Centro de monitoreo**: la zona "Ingreso" usa la webcam real (camara 0);
   las otras 3 son RTSP simuladas (marcan "SIN SENAL", representando
   Hikvision/Dahua/Tapo del adaptador universal multimarca).
3. **Abrir turno** en la pestana "Turnos".
4. **Captura de evidencia**: clic en "Capturar evidencia" en Ingreso -> se
   guarda una foto, se firma SHA-256 y aparece en "Evidencias".
5. **Anti-sabotaje**: tapar la camara con la mano 2-3 segundos -> el marco se
   pone rojo, suena una alerta y se exporta automaticamente un video con los
   8 segundos previos + una foto del "culpable acercandose" (2s antes del
   bloqueo), ambos firmados SHA-256. Se crea una incidencia tipo `Sabotaje`.
6. **Hablarle a Jarvis**: activar el checkbox del microfono y decir
   *"jarvis, acerca el patio"* (o escribir la frase en el campo de texto, sin
   la palabra "jarvis"). Ver la seccion 5c de este documento, o el boton
   "Ver manual de comandos" del panel derecho.
7. **Modo panico silencioso**: levantar una mano (o ambas) frente a la camara
   de Ingreso por 3 segundos — el panel muestra en vivo "mano detectada,
   sosteniendo X.Xs / 3.0s" (o usar el boton manual). No suena nada; se crea
   una alerta critica y queda bloqueado el borrado de evidencias de esa zona.
   Si la camara o la iluminacion no cooperan, use el boton manual.
7b. **Agregar una camara de cualquier marca**: en la pestana "Camaras",
   complete zona, nombre, marca (Hikvision/Dahua/Tapo/WebcamUSB/Generico),
   tipo de conexion (RTSP o USB) y la URL/indice, y pulse "Agregar camara".
   La camara arranca en caliente y aparece de inmediato en el Centro de
   Monitoreo (sin reiniciar la app), demostrando el adaptador universal
   multimarca. Para quitar una, selecciónela en la tabla (el boton "Quitar
   camara seleccionada" se activa) y confirme: la camara deja de transmitir
   y desaparece de la lista (puede agregar una nueva para esa zona de
   inmediato).
8. **Cadena de custodia**: en "Evidencias", como `admin`, intentar borrar una
   evidencia de Ingreso mientras el panico esta activo -> el trigger de SQL
   Server lo rechaza con el mensaje de cadena de custodia.
9. **Auditor de fatiga**: cada 90 segundos pide confirmacion; si se ignora
   15 segundos, suena una alerta y se registra la falta.
10. **Reportes**: graficos de incidencias por tipo y por zona.
11. **Alertas instantaneas a Telegram (efecto "wow" para el jurado)**: antes
    de empezar, configure el bot en la pestana "Alertas Telegram" (ver
    seccion 6) y muestre el QR para que el jurado se una desde su celular.
    Cuando tape la camara o active el modo panico, la foto + firma SHA-256
    le llega al instante a su propio telefono.

## 5. Manual de comandos de voz

Habla como a una persona (seccion 5c): por voz di **"jarvis"** y la orden; el campo de texto manual del
dashboard acepta las mismas frases sin esa palabra y sin microfono. Las frases cortas "zona + accion" de
versiones anteriores (*patio ampliar*, *ingreso capturar*, *estacionamiento acercar*, *patio mover derecha*)
**ya no se interpretan como comando**: ahora van al asistente de datos como una pregunta (y "ingreso capturar" ya
no captura). Usa la forma con verbo. Zonas reconocidas: `ingreso`, `patio`, `estacionamiento`, `pasillo`, y
cualquier zona nueva que haya agregado desde la pestana "Camaras". El reconocimiento usa espanol latino (`es-PE`).

**Si no reconoce bien**: el desplegable sobre la casilla de activar microfono
lista todos los dispositivos de entrada de audio detectados — elija su
microfono real en vez de "por defecto de Windows" (que puede quedarse
apuntando a un Bluetooth desconectado). Hable claro, cerca del microfono y
con el menor ruido de fondo posible. Al activar la casilla, abrir el
microfono puede tardar hasta 15-20 segundos en algunos equipos (negociacion
del driver de audio + hilos de camara activos); mientras tanto se muestra
"Conectando microfono...", es normal — espere a que diga "escuchando".

| Intencion | Frases de ejemplo |
|---|---|
| Ver una zona en pantalla completa | "amplía el patio" / "muéstrame el ingreso" |
| Capturar evidencia (verbo de captura + zona) | "toma una foto del patio" / "captura el ingreso" |
| Acercar (zoom in) | "acerca el patio" / "haz zoom en el ingreso" |
| Alejar (zoom out) | "aleja el estacionamiento" |
| Restablecer el zoom | "regresa el zoom a normal en el patio" |
| Mover la camara (PTZ real) | "mueve la cámara del pasillo a la derecha" (izquierda / derecha / arriba / abajo) |
| Vista general | "vista general" (no necesita zona) |
| Deteccion de amenazas | "activa la detección de amenazas" / "apaga la detección de amenazas" (esta pide confirmacion) |

Ejemplos por voz: *"jarvis, acerca el patio"*, *"jarvis, toma una foto del ingreso"*,
*"jarvis, mueve la cámara del pasillo a la derecha"*.

**Mover la camara** solo funciona con camaras RTSP de motor Pan/Tilt que
soporten ONVIF (como la Tapo C510W): usa el mismo usuario/clave de la "Cuenta
de camara" (RTSP) configurados en la app Tapo, contra el puerto ONVIF 2020.
Si la camara no tiene motor, o el puerto/credenciales no son correctos, el
sistema lo informa en la bitacora de eventos sin interrumpir el resto de la
app.

El zoom es digital (recorta y escala la imagen en vivo), de x1.0 a x3.0 en
pasos de x0.5, y se aplica tanto al recuadro de la zona como a su vista
ampliada si esta abierta; la evidencia y la deteccion de sabotaje siempre
usan la imagen original sin recortar.

El **modo panico silencioso** deliberadamente NO es un comando de voz (para
no delatar al operador frente a un asaltante): se activa con el gesto de
mano(s) arriba 3 segundos frente a la camara de Ingreso, o con el boton
manual "Simular Modo Panico".

## 5b. Asistente conversacional local (Pilar 2)

Responde preguntas libres sobre incidencias, evidencias y turnos sin enviar
datos a la nube. **Unas reglas deterministas interpretan la pregunta** (zona,
ventana de tiempo, tipo de consulta) y ejecutan una de 5 funciones de lectura
ya existentes; **un LLM local (Ollama) solo redacta la respuesta** con los
datos obtenidos. Nunca escribe SQL ni modifica datos.

> Por que asi: se midio que `qwen2.5:1.5b-instruct` no elige funciones por si
> solo (0/12 en el spike; ver la adenda de `docs/specs/2026-11-27-pilar-conversacional-design.md`).

**Requisitos previos:** instalar [Ollama](https://ollama.com/download) y
descargar el modelo (configurable en `app/config.py`, `OLLAMA_MODELO`):

```
ollama pull qwen2.5:1.5b-instruct
```

- **Preguntas:** escribirlas en el campo de comandos o decirlas por voz, ej.
  *"que paso en el patio en la ultima hora"*, *"cuantas evidencias hay en el
  ingreso"*. La respuesta se muestra en el registro y se habla.
- **Resumen de turno:** boton "Generar resumen del turno" (usa el turno
  abierto; sin turno, las ultimas 8 horas) y, ademas, se genera solo al
  cerrar el turno, sin hacerlo esperar.
- **Guardarrail (filtro heuristico, no una garantia de verdad):** el LLM redacta
  y el codigo revisa su respuesta. La rechaza si trae cifras que no estan en los
  *datos* (una cifra escrita en la pregunta no cuenta), si omite tipos/zonas/totales
  de las primeras filas, si niega (*"no hubo..."*), si afirma estado o gravedad que
  no puede comprobar (*"ya atendido", "leve"*), si incluye HTML o enlaces, o si es
  muy larga o tiene letras sueltas. En esos casos, y si Ollama no esta corriendo,
  responde con una **plantilla determinista** con los mismos datos (los listados de
  mas de 3 filas van directo a la plantilla, sin LLM). **No verifica** que cada
  hecho este asociado a la fila correcta (*"dos videos y una foto"* cuando es uno
  de cada) ni la calidad de la prosa. El resto de los comandos (zoom, mover,
  capturar...) no depende de esto.
- **Que entiende:** una zona (Ingreso, Patio...; tambien *entrada*, *parqueo*),
  un tipo (*sabotaje, panico, amenaza, fatiga*) y un tiempo (*ultima hora*,
  *media hora*, *hace 2 horas*, *ultimos 30 min*, *hoy*). Lo que no sabe
  traducir (*ayer, esta tarde, el lunes, hace 3 dias, hace mas de una hora*,
  dos zonas, dos intenciones en una pregunta) responde *"no entendi"* en vez
  de adivinar.
- **Siempre dice que consulto:** cada respuesta termina con
  *"(Consulta: incidencias de tipo Panico, zona Patio, ultima hora.)"*. Si
  nombra una zona que no existe (*"la cocina"*), la consulta sale sin filtro de
  zona y eso se ve ahi. Los listados leen como maximo 20 filas: al llegar al
  tope la respuesta dice *"al menos 20"*, no un total falso.
- **Evaluacion:** `python scripts/evaluar_asistente.py` mide la clasificacion
  (conjuntos de desarrollo y de prueba por separado) y la narracion (latencia y
  fidelidad numerica); escribe `docs/resultados/evaluacion_asistente.md`.
- **Limitacion conocida:** solo el LLM es local. El reconocimiento de voz
  sigue usando Google (necesita internet); el asistente por texto escrito
  funciona 100% sin conexion.

## 5c. Jarvis: hablarle al programa como a una persona

Toda frase, escrita o hablada, pasa por un **unico punto** (el nucleo de Jarvis) que la entiende con reglas
deterministas (sin LLM), le asigna un **nivel de riesgo** y decide: ejecutar, pedir confirmacion o rechazar.
El LLM local solo redacta las respuestas de datos (seccion 5b).

- **Por voz** se activa con *"jarvis"* (o *"Charles"*: en ingles el reconocedor lo transcribe asi, medido 0/8
  como "jarvis" y 8/8 como "Charles"; ver `docs/resultados/medicion_voz_y_latencia.md`). El texto escrito
  no la exige. La interfaz muestra **Escuché: «...»** con lo que reconocio.
- **Calibrar**: boton "Calibrar «jarvis»", 5 intentos; las transcripciones que aparecen en al menos 2 se guardan
  como alias en `jarvis_config.json` (local por equipo, ignorado por git; se borra para quitar los alias). La
  calibracion nunca acepta palabras comunes, verbos de comando, zonas ni confirmaciones como alias. **La palabra
  de activacion no es un control de acceso**: quien diga "Charles, toma una foto" ejecuta.
- **Acciones**: acercar, alejar, restablecer zoom, mover, ampliar, vista general, capturar evidencia y
  activar / apagar la deteccion de amenazas (*"jarvis, apaga la detección de amenazas"*). Apagarla (y todo lo
  de alto impacto) **pide confirmacion**: tarjeta amarilla visible desde cualquier pantalla, 15 segundos, se acepta con *"jarvis, si"* / *"dale"*, un "si" escrito o el
  boton; **al vencer no se ejecuta nada**.
- **Fase 2 — pantallas, registros y evidencia**:
  - *Abrir pantallas con filtros* (*"abre incidencias"*, *"ve a evidencias"*...): *"abre las incidencias del patio sin atender"*, *"muéstrame la última evidencia del patio"* (zona, tipo, sin atender y un tiempo que se entienda). Hay que decir **abre** o **ve a**:
    *"muéstrame las incidencias del patio"* sigue siendo una **pregunta** (se responde en voz alta, no cambia de
    pantalla). Un filtro que no se entiende (*"de ayer"*, una zona que no existe) no se adivina.
  - *Atender incidencias*: *"atiende todas las incidencias de sabotaje"*, *"atiende la última del patio"*. Siempre
    con tarjeta de confirmación que dice cuántas y de qué tipos, hasta 50 por confirmación; **Pánico y Amenaza no
    se atienden por voz** (se atienden a mano en pantalla; "atiende todas" las deja fuera y no las nombra). La
    referencia suelta (*"atiende esa"*) se resuelve con el contexto de la Fase 3 (ver abajo).
  - *Turnos*: *"abre el turno"*, *"cierra el turno"* (con confirmación; cerrar genera el resumen) y
    *"cuánto llevo de turno"*.
  - *Fatiga*: *"jarvis, sigo atento"* confirma el control **solo con una solicitud activa**; un "sí" nunca lo
    confirma y "sigo atento" nunca resuelve una confirmación pendiente.
  - *Estado*: *"qué cámaras están caídas"* (cámaras caídas) y *"reconecta la cámara del patio"*.
  - *Evidencia*: *"verifica la evidencia 5"* recalcula el SHA-256 y lo compara con el guardado; si es de pánico o
    amenaza, solo se ve en pantalla.
- **Fase 3 — conversar** (`app/jarvis/{contexto,dialogo,aclaracion,sugerencias}.py`, sin Qt ni BD ni LLM):
  - *Contexto (5 minutos)*: recuerda la última zona, acción, incidencias mostradas y consulta. *"acerca el patio"* →
    *"acércalo más"*, *"regrésalo"*, *"otra vez"*, *"¿y en el ingreso?"*, *"un poco más a la derecha"* (tras mover). Lo
    resuelto con contexto **nunca sube de riesgo**: *"tómale una foto"* con la zona del contexto pide confirmación.
    Límite: *"¿y ayer?"* no se entiende (solo cambia la zona).
  - *Aclaraciones (10 segundos)*: si falta la zona, la dirección o el número, **pregunta**; responder con la palabra sola
    vale para cámaras y pantallas, pero para lo que escribe (capturar, atender) **exige «jarvis»**. Una frase nueva la
    cancela; una respuesta que no se entiende se repregunta una vez.
  - *"atiende esa"*: una incidencia mostrada → propone; varias → *"¿Cuál? 1) … 2) …"* (*"la primera"*, *"la del patio"*).
    Pánico y Amenaza nunca se ofrecen.
  - *Sugerencias*: *"¿qué me recomiendas?"* → las **reglas** (pánico/amenaza, sabotaje, cámara caída, nada) proponen una o
    dos acciones con tarjeta y **pide confirmación**; la de pánico/amenaza es sensible (la voz solo dice "La información
    está en pantalla"). El LLM local solo redacta una frase `[SUGERENCIA]` en la bitácora, nunca la tarjeta.
  - *Voz*: *"silencio"* / *"habla otra vez"* (sincronizan la casilla), *"ayuda"*, saludos, y *"jarvis"* solo responde
    *"Te escucho."* en pantalla.
  - *Medición*: `scripts/evaluar_jarvis_audio.py` (voz sintética → reconocedor → Jarvis; **no es tu voz**) y
    `scripts/conjunto_ciego.py` (frases que aportas tú; **pendiente** hasta 30 etiquetadas, ver
    `docs/resultados/instrucciones_conjunto_ciego.md`). Lista de prueba manual: `docs/resultados/prueba_manual_jarvis_fase3.md`.
- **Tanda 2 — Telegram, reporte, ronda y alias** (`db/07_alias_zonas.sql` para los alias; la app funciona sin correrlo):
  - *Telegram* (**siempre con confirmación**, nunca directo): *"manda una prueba a telegram"*, *"manda la última
    evidencia del patio al celular"*, *"manda la evidencia 5 al celular"*. Solo envía **fotos cuya firma SHA-256 sigue
    íntegra** (se recalcula al proponer y otra vez al enviar); un video o una foto alterada se rechaza con aviso. El envío
    es asíncrono: Jarvis dice «Enviando…» y el resultado real llega a la bitácora como `[TELEGRAM] …`. Sin Telegram
    configurado no se propone nada. Si la evidencia es de pánico o amenaza, la voz solo dice «La información está en
    pantalla». **Configurar** Telegram sigue siendo a mano.
  - *Reporte*: *"genera el reporte de hoy"* (o *"de la última hora"*, *"de las últimas 3 horas"*) crea un **PDF de
    incidencias** (por tipo, por zona y la lista, hasta 200 filas) en `reportes/` (ignorada por git), con un nombre nuevo
    cada vez. Se arma en un hilo aparte (con 200 filas tarda varios segundos): la voz dice «Generando…» y el archivo
    aparece en la bitácora como `[REPORTE] …`. Con orden explícita se ejecuta sin confirmación (escribe un archivo nuevo, nada en la BD). *"De ayer"* y
    *"de personal"* no se entienden: la app no tiene reporte de personal y no se inventó.
  - *Ronda*: *"inicia la ronda"* amplía cada zona con cámara activa **10 s**, **una vuelta**, y termina sola; *"detén la
    ronda"* la para. Un *"amplía el patio"* o *"vista general"* tuyos la cancelan.
  - *Alias de zona*: en **Cámaras**, el Administrador le da otro nombre a una zona (*"depósito"* para el Patio) y Jarvis lo
    entiende además de los de fábrica (*entrada*, *parqueo*...). Se validan (3 a 40 letras, sin palabras que Jarvis ya
    entiende ni nombres de otra zona) y **solo se crean o quitan a mano**; por voz es «eso se hace a mano».
  - *Medición* (conjunto conversacional de 86 frases escritas por el implementador, **no ciegas**, `scripts/data/
    preguntas_conversacional.json`; **0 ejecuciones erróneas**): Telegram 5/5, reporte 4/4, ronda 4/4, alias 2/2; las
    71 anteriores siguen igual (comandos 14/14, sugerencias 7/7, diálogo 18/18, registros 17/17).
  - *Límites*: Telegram **no probado contra la red real** (solo con servicio falso); el PDF se comprobó como archivo y
    dibujando sus páginas a imagen, **no abierto en un visor real**; la ronda sin cámaras reales; el script SQL 07 sin
    ejecutar contra SQL Server. Lista de prueba manual: `docs/resultados/prueba_manual_jarvis_tanda2.md`.
- **Siempre a mano** (por voz solo responde "Eso se hace a mano en pantalla"): activar el panico, eliminar
  evidencias, quitar camaras, configurar Telegram, crear alias de zona, la deteccion de gesto y crear usuarios.
- **Voz de salida**: un gestor con cola; el microfono se ignora mientras Jarvis habla y hasta 0,7 s despues, y
  una respuesta con un panico o una amenaza se muestra solo en pantalla (la voz dice "La informacion esta en
  pantalla"). La casilla "Silenciar la voz de Jarvis" deja todo en pantalla.
- **Auditoria**: cada accion queda en `ComandosVoz` con `Origen` (voz, texto, boton) y `ConfirmadaPor` (voz,
  texto, boton, directa); requiere correr `db/06_auditoria_comandos.sql` (la app funciona sin ella).
- **Limites medidos** (ver `docs/resultados/medicion_voz_y_latencia.md`): audio sintetico, no la voz ni el
  microfono reales; el reconocimiento usa Google (internet); lo no verificado en hardware esta en
  `docs/resultados/prueba_manual_jarvis_1c.md`.

## 5d. Radar de cámaras

El administrador encuentra las cámaras de su red sin escribir nada a mano: **Cámaras > Buscar cámaras (Radar)**. El radar
muestra, con un icono por categoría (cámara fija, PTZ, cámara de tipo por confirmar, NVR, DVR, canal de DVR y desconocido), la
**IP, la marca, el modelo, el tipo y el acceso** de cada equipo, y la razón de lo que no se pudo saber.

- **Cómo identifica (por capas):** WS-Discovery de ONVIF, prefijo de la MAC (registro público del IEEE), puertos propios de cada
  marca, banners HTTP/RTSP **sin enviar nunca credenciales**, y las reglas del catálogo (`app/deteccion/datos/catalogo_huellas.json`,
  generado con `scripts/generar_catalogo.py`; cada dato cita su fuente y lo que no se pudo verificar no se incluye). Si las pistas se
  contradicen o no alcanzan, la marca es «Desconocida» con su motivo: nunca se elige una al azar.
- **Credenciales:** un equipo que pide usuario y clave se registra en una zona como «detectado, sin acceso» (sin video) y la bitácora
  avisa; al darle el usuario y la clave que escribe el administrador se lee su perfil ONVIF (modelo, firmware, si gira y hace zoom,
  cuántos canales) y arranca su video. **Nunca se prueban claves por defecto.** La clave solo vive en la URL de la cámara (como
  antes); en pantalla y en la bitácora se ve enmascarada (`rtsp://***:***@…`).
- **DVR y NVR:** las cámaras **analógicas** solo se ven como **canales de su DVR** (solas no existen en la red). Tras dar credenciales
  al grabador aparecen sus canales y cada uno se registra en una zona (la URL del canal se deduce solo en Hikvision y Dahua).
- **Jarvis se adapta a cada cámara:** «mueve la cámara del patio» solo funciona con una PTZ; una fija responde que no se mueve. Las
  cámaras anteriores al radar se comportan como siempre. **Buscar, escanear o agregar cámaras por voz es siempre «eso se hace a mano».**
- **Seguridad:** solo el **Administrador**; solo redes privadas y como máximo una /22; uno solo a la vez y cancelable; los datos que
  llegan de la red son hostiles (se recortan, se limpian y se muestran como texto plano). Esta fase **no hace ninguna petición a
  internet**; la actualización del catálogo y el cuidado de la instalación (cambio de IP, hora, firmware, auditoría pasiva) son la
  Fase 2.
- **Modo demostración (para probar sin equipos reales):** en el radar, marca **«Modo demostración (equipos de prueba)»** (solo el
  Administrador). Aparecen 15 equipos simulados de 10 marcas (Hikvision, Dahua, Tapo, Imou, EZVIZ, Reolink, Axis, Uniview, Hanwha,
  Amcrest): cámaras fijas, PTZ, de tipo por confirmar, un **NVR de 16 canales**, un **DVR de 8 canales** y un equipo desconocido.
  Para darles credenciales usa usuario `admin` y clave `demo1234` (solo valen en la demostración). **No toca la red ni la base de
  datos, no arranca video y no guarda nada**; al desmarcarla vuelve al escáner real. Sirve para ver los iconos, los motivos, el
  flujo de credenciales y los canales del grabador; no mide la precisión real.
- **Base de datos:** `db/08_camaras_perfil.sql` (la app funciona sin correrlo, solo que no guarda ni usa el perfil).
- **Medición (honesta):** `docs/resultados/evaluacion_deteccion.md` evalúa 33 dispositivos **simulados** (10 marcas, tres escenarios).
  Con prefijos MAC reales pero modelos, scopes y banners escritos por el implementador: sin clave la marca sale bien pero el
  modelo y el tipo exacto casi nunca se conocen («por confirmar», lo honesto); con clave marca y modelo salen exactos; hay **0 marcas
  erróneas** y un error conocido (un DVR se ve como NVR sin una regla de modelo verificada). **La precisión sobre equipos reales
  no está medida**: la guía `docs/resultados/prueba_manual_deteccion.md` queda lista para hacerlo.
- **Límites:** ONVIF apagado o cámaras de nube sin ONVIF no dan modelo ni tipo (Imou y EZVIZ de consumo suelen necesitar activar ONVIF
  y crear su usuario ONVIF); las cámaras en otra VLAN no aparecen; el cliente ONVIF real no se probó contra hardware; el script SQL 08
  no se ejecutó contra SQL Server.

## 6. Alertas instantaneas a Telegram

Cuando el sistema detecta un sabotaje o activa el modo panico, puede enviar
de inmediato la foto de evidencia + su firma SHA-256 a un chat/canal de
Telegram — ideal para que el jurado reciba la alerta en su propio celular
durante la demo en vivo, sin tocar nada.

**Paso 1: crear el bot (2 minutos, gratis)**
1. Abra Telegram y busque el usuario oficial `@BotFather`.
2. Envie el comando `/newbot`, elija un nombre y un usuario para su bot
   (debe terminar en "bot", ej. `CentinelaFeriaBot`).
3. BotFather le entrega un **Token** (una cadena larga tipo
   `123456789:AAH...`). Guardelo.

**Paso 2: conseguir el Chat ID**
- Para un chat de prueba: hablele a su bot primero (busquelo por su usuario
  y envie cualquier mensaje), luego visite en el navegador
  `https://api.telegram.org/bot<SU_TOKEN>/getUpdates` y busque el campo
  `"chat":{"id": ...}` en la respuesta — ese numero es el Chat ID.
- Para un canal/grupo: agregue el bot como administrador del canal/grupo y
  use el mismo metodo (`getUpdates`) o un bot auxiliar como `@userinfobot`.

**Paso 3: configurar en la app**
1. Inicie sesion y vaya a la pestana **"Alertas Telegram"**.
2. Pegue el **Bot Token** y el **Chat ID**, y el usuario del bot (sin `@`).
3. Pulse **"Guardar configuracion"**, luego **"Enviar mensaje de prueba"**
   para confirmar que llega.
4. Pulse **"Generar QR"**: aparece un codigo QR hacia `https://t.me/<su_bot>`
   — proyectelo o imprimalo para que el jurado lo escanee con la camara de
   su celular y se una al chat del bot antes de la demo.

A partir de ahi, cada sabotaje detectado o activacion del modo panico envia
automaticamente la foto + hash SHA-256 a ese chat, sin intervencion manual.
Si no configura Telegram, el resto de la app funciona exactamente igual (el
envio simplemente se omite y queda registrado en la bitacora).

## 7. Notas

- Las URLs RTSP de Patio/Estacionamiento/Pasillo en `db/03_seed.sql` son de
  ejemplo (IPs ficticias). Reemplacelas por las de camaras reales
  (Hikvision/Dahua/Tapo) en la tabla `cam.Camaras` para que transmitan en vivo.
- La contrasena de los usuarios de demo es `123456` (SHA-256 almacenado).
