# CAM — Sistema Inteligente de Videovigilancia y Auditoria

Software de escritorio (Python + PySide6, arquitectura **MVC**) con base de datos
**SQL Server** (triggers de auditoria) para el proyecto "Sistema Inteligente de
Videovigilancia y Auditoria" (4 zonas: Ingreso, Patio, Estacionamiento, Pasillo).

## Estructura (MVC)

```
ProyectoCAM/
  db/                    scripts SQL Server (schema, triggers, seed)
  app/
    database/             conexion_bd.py: conexion a SQL Server (pyodbc)
    models/                Modelo: una clase/archivo por entidad (consultas SQL)
    views/                 Vista: pantallas PySide6 (login, dashboard, tablas, etc.)
      UI/                   frames y dialogos reutilizables (QFrame, QDialog)
    controllers/           Controlador: logica que conecta vista <-> modelo
    services/              camara (QThread), sabotaje, voz, panico, fatiga, SHA-256
    main.py                punto de entrada
  evidencias/              fotos/videos capturados (se crea solo)
```

## 1. Base de datos

Requiere SQL Server (local, autenticacion de Windows); sirve SQL Server Express, gratuito.

**No hay que ejecutar nada a mano:** al abrir CAM por primera vez, si la base no existe la crea, y pide la cuenta del
administrador. Entra con 8 zonas genericas y la webcam del equipo, sin usuarios ni camaras de ejemplo. Al iniciar sesion
tambien aplica solo los cambios que le falten a la base de una version anterior. Nunca borra una base existente.
(Con `CAM_DB_USER`, es decir, contra un servidor central, no crea la base.)

Los scripts siguientes son para preparar la base a mano o con los datos de demostracion. **Atencion:**
`01_schema.sql` ejecutado a mano **borra** la base si ya existe:

```bash
sqlcmd -S localhost -E -C -i db/01_schema.sql
sqlcmd -S localhost -E -C -i db/02_triggers.sql
sqlcmd -S localhost -E -C -i db/03_seed.sql
```

Si ya tenia la base creada con una version anterior, ejecute tambien las migraciones
incrementales (son seguras de re-ejecutar), **en este orden y despues de las 05-13 de abajo**: `db/14_alter_amenaza.sql` (tambien deja
en el CHECK de `Tipo` el valor `Simulacro`) y
`db/15_auditoria_comandos.sql` (agrega a `ComandosVoz` el origen de cada orden de Jarvis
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

Para la pestana "NVR / DVR" (alta masiva de canales, ver seccion 4) corra
tambien `db/06_dispositivos_dvr.sql` una vez (agrega la tabla
`cam.DispositivosDVR` y dos columnas en `cam.Camaras`, no borra nada de lo
existente), y `db/07_capacidades_camara.sql` (agrega la columna `TienePTZ`).

Para los "Perfiles de sitio" y la "Bitacora de instalacion" de la misma
pestana (ver seccion 4) corra tambien `db/10_perfiles_sitio.sql` (agrega
`cam.PerfilesSitio`) y `db/11_bitacora_instalacion.sql` (agrega
`cam.BitacoraInstalacion`) — ninguna borra nada existente.

Para que el Centro de Monitoreo agrupe cada grabador como "DVR" o "NVR",
corra `db/12_tipo_grabador.sql` (agrega la columna `Tipo`; obligatoria: sin
ella la app no lista las camaras).

Para que el boton "simular incidente" de la app de Android funcione contra la
base real, corra `db/13_tipo_simulacro.sql` (agrega `Simulacro` a los tipos
de incidencia; sin el, el INSERT choca contra el CHECK de `Tipo`).

Si ya probo la app con los datos de ejemplo de `03_seed.sql` (zonas
Ingreso/Patio/Estacionamiento/Pasillo con camaras simuladas) y ahora va a
trabajar con camaras reales, corra `db/08_zonas_ejemplo.sql` y despues
`db/09_reactivar_webcam_pc.sql`: desactivan las 3 camaras RTSP de muestra
(IPs inventadas, sin borrarlas) y renombran sus zonas a "Zona de prueba
1-4" para que no choquen con los nombres reales que usted escriba despues,
agregan varias zonas genericas mas (Recepcion, Almacen, Oficina principal,
etc.), y dejan **activa** la webcam USB real de la PC ("Cam-Ingreso-01",
indice 0) — esa si funciona de verdad (deteccion de gesto/panico y
sabotaje la usan), no es una camara simulada como las otras 3.

Si otras laptops van a conectarse a esta base por red (no desde esta misma
PC), vea `db/05_acceso_red.sql` y la seccion 7 de este documento.

## 2. Dependencias de Python

```bash
pip install -r requirements.txt
```

Incluye: `pyodbc`, `PySide6`, `opencv-python`, `pyttsx3`, `SpeechRecognition`,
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
   y su recuadro **desaparece por completo** del Centro de Monitoreo (no
   queda ningun rastro, ni placeholder de "camara quitada") y de la lista
   de "Camaras" (puede agregar una nueva para esa zona de inmediato, que
   arma un recuadro nuevo desde cero).

   **Conectar un DVR/NVR Hikvision o Dahua:** al elegir esa marca con
   conexion RTSP aparece un "Asistente de conexion al DVR" (IP, puerto,
   usuario, clave, canal y calidad) que arma la URL RTSP solo — no hace
   falta escribirla ni saber su formato. Antes de agregarla, use **"Probar
   conexion"**: intenta abrir el canal y avisa si conecto o que falla (red,
   credenciales, numero de canal), sin tener que ir al Centro de Monitoreo
   ni abrir VLC. El DVR debe estar en la misma red (WiFi o UTP al mismo
   router/switch) que esta PC, con el servicio RTSP habilitado en su
   configuracion de red (puerto por defecto `554`).

   **Un DVR/NVR entero de una sola vez (pestana "NVR / DVR"):** la pestana
   "Camaras" agrega una camara a la vez; si lo que tiene es un grabador con
   varios canales (un DVR para camaras analogicas, o un NVR para camaras
   IP — cada canal es una camara conectada al grabador), use la pestana
   "NVR / DVR" en vez: registre el grabador UNA sola vez (nombre, marca,
   IP, usuario, clave y **cuantos canales tiene**) y pulse "Registrar y
   detectar todos los canales". El sistema prueba cada canal (igual que
   hace el software del fabricante — iVMS-4200 de Hikvision, SmartPSS de
   Dahua — al "buscar" camaras) y agrega solo una camara por cada uno que
   responda, cada una en su propia zona (`<Nombre> Canal N`), visibles de
   inmediato en el Centro de Monitoreo. Si despues conecta canales nuevos
   al mismo grabador, seleccionelo en la tabla y pulse "Detectar canales
   nuevos" (salta los que ya tiene, no los duplica). "Quitar grabador y
   sus camaras" detiene todas sus camaras en vivo y las marca inactivas de
   una sola vez (solo Administrador).

   **Checklist de red al entrar por primera vez:** la primera vez en cada
   sesion que se abre la pestana "NVR / DVR" aparece un dialogo con 3
   casillas (cable UTP puesto, esta PC en la misma red, internet portatil
   en otro adaptador) que hay que marcar antes de poder seguir — evita
   perder tiempo armando una conexion que la red ni siquiera deja llegar.
   Tiene un boton para abrir el manual ilustrado completo.

   **Columna "En esta red":** la tabla de grabadores registrados compara
   la IP de cada uno contra las redes activas de esta PC (mismo calculo
   que el panel "Mi red") y marca en rojo los que estan en otra subred —
   util cuando el DVR usa DHCP y el router le reasigno otra IP distinta a
   la guardada.

   **Perfiles de sitio:** si ya se instalo antes en un taller/cliente,
   el combo "Perfil de sitio" precarga su IP, puerto, marca y usuario
   tipicos (no la clave, esa se escribe a mano cada vez); "Guardar datos
   de abajo como perfil nuevo" lo crea a partir de lo que haya en el
   formulario. Se guarda en la base central (`cam.PerfilesSitio`), visible
   para todo el equipo.

   **Bitacora de instalacion compartida:** al seleccionar un grabador en
   la tabla, el panel de abajo muestra sus notas (`cam.BitacoraInstalacion`)
   y deja agregar una nueva — para que el siguiente tecnico no repita un
   diagnostico que otro ya hizo (ej. "este DVR necesita el puerto 8000, no
   el 554"). Las notas quedan ligadas al usuario y la fecha, y las ve todo
   el equipo, no solo quien las escribio.

   **Camaras USB/integradas en otra laptop:** el indice de la webcam no es
   siempre 0 (varia segun el equipo). Con conexion "USB" seleccionada,
   pulse **"Detectar camaras USB disponibles"**: prueba los indices 0 a 4
   y los lista con su resolucion para elegir el correcto, sin tener que
   adivinar ni probar uno por uno.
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
12. **Manuales ilustrados**: la pestana **"Manuales"** trae tres guias con
    diagramas para quien recien usa el programa — "Conectar tus camaras"
    (IP/WiFi, DVR/NVR completo, USB), "Comandos de voz" y "Conectar la
    camara, el DVR y la red" (que cable va en cada puerto del DVR y como
    dejarlo en la misma red que la PC, antes de abrir el programa). Se
    abren en el navegador del sistema y funcionan **sin internet** (vienen
    guardadas dentro del programa, en `app/manuales/`). Cada una tambien tiene un
    "Copiar enlace" a su version web (publicada como Artifact), por si hay
    que compartirla con alguien que aun no tiene el programa instalado, o
    pedir que se le agregue contenido (ej. el usuario/clave real de un
    equipo a modo de ejemplo) sin editar el archivo a mano.

    **"Cámaras" vs. "NVR / DVR", cuándo usar cada una**: no son lo mismo.
    "Cámaras" agrega una cámara/canal a la vez (útil para una IP suelta, o
    sumar una cámara a un grabador que ya registró); "NVR / DVR" registra
    el grabador completo y agrega todos sus canales de una sola vez. El
    propio asistente de "Cámaras" avisa cuándo conviene usar la otra
    pestaña en su lugar.

## 5. Manual de comandos de voz

Habla como a una persona (seccion 5c): por voz di **"jarvis"** y la orden; el campo de texto manual del
dashboard acepta las mismas frases sin esa palabra y sin microfono. Las frases cortas "zona + accion" de
versiones anteriores (*patio ampliar*, *ingreso capturar*, *estacionamiento acercar*, *patio mover derecha*)
**ya no se interpretan como comando**: ahora van al asistente de datos como una pregunta (y "ingreso capturar" ya
no captura). Usa la forma con verbo. Zonas reconocidas: `ingreso`, `patio`, `estacionamiento`, `pasillo`, y
cualquier zona nueva que haya agregado desde la pestana "Camaras". El reconocimiento usa espanol latino (`es-PE`).

**Zonas de un DVR/NVR, con nombres largos**: esas zonas se llaman
"`<Nombre del grabador>` Canal N" (ej. "DVR Patio Central Canal 3"). Repetir
el nombre completo del grabador por voz es incomodo, asi que si hay una
sola zona que termine en "Canal N", alcanza con decir `"canal N"` seguido
de la accion — ej. *"canal 3 ampliar"*.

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

**Funciones de cada cámara** (si la cámara las tiene; Imou por la nube necesita `CAM_IMOU_APP_ID` y `CAM_IMOU_APP_SECRET`):

| Quiero... | Digo... |
|---|---|
| Ir a una posición guardada (preset 1-9) | "ve al preset 2 del patio" / "lleva la cámara del patio al preset 2" |
| Guardar la posición actual | "guarda el preset 2 del patio" (la posición de inicio es el preset 8: "guarda la posición de inicio del patio") |
| Volver al inicio / al centro real | "vuelve al inicio del patio" / "centra la cámara del patio" |
| Seguimiento automático | "sigue a la persona en el patio" / "deja de seguir en el patio" |
| Patrulla de la propia cámara | "patrulla el patio" / "deja de patrullar el patio" (**«ronda» a secas es la vuelta de Jarvis por las zonas**) |
| Luz, luz indicadora, micrófono | "enciende la luz del patio" / "apaga la luz indicadora del patio" / "apaga el micrófono de la cámara del patio" |
| Visión nocturna, contraluz, imagen | "pon la visión a color en el patio" / "apaga la visión nocturna del patio" / "activa el contraluz del patio" / "voltea la imagen del patio" |
| Recuadro sobre personas | "marca a las personas en el patio" |
| **Sirena** y **privacidad** (tapa el lente) | "enciende la sirena del patio" / "activa la privacidad en el patio": **piden confirmación**; apagarlas es directo |

**Por número de cámara:** el número del circulo de cada recuadro vale como nombre: *"acerca la camara 3"*, *"camara 2 preset 1 guardar"*,
*"canal 5 ampliar"*. Guardar una posición solo se hace con una orden explícita y una cámara que gire; una fija responde que no se mueve.
Con el boton redondo del microfono (mantener apretado) no hace falta decir «jarvis»; en manos libres sí.

Ejemplos por voz: *"jarvis, acerca el patio"*, *"jarvis, toma una foto del ingreso"*,
*"jarvis, mueve la cámara del pasillo a la derecha"*.

**Mover la camara** solo funciona con camaras RTSP de motor Pan/Tilt que
soporten ONVIF (como la Tapo C510W): usa el mismo usuario/clave de la "Cuenta
de camara" (RTSP) configurados en la app Tapo, contra el puerto ONVIF 2020.
Si la camara no tiene motor, o el puerto/credenciales no son correctos, el
sistema lo informa en la bitacora de eventos sin interrumpir el resto de la
app.

**Camaras Imou (ej. Cruiser IPC-K7F):** se agregan como marca **Dahua**,
RTSP, usuario `admin` y como clave el *codigo de seguridad* de la etiqueta.
Girar y presets van por ONVIF local (puerto 80; guarda 8 presets, y el 8 es
el "inicio"). **Sirena, luz, privacidad, seguimiento, ronda, centrar,
vision nocturna, contraluz, voltear, recuadro de personas, microfono y luz
indicadora** (todas confirmadas con `device.capability.list` en la IPC-K7F)
esta camara no los expone en la red local, asi que van por la nube oficial de Imou
(`app/services/imou_cloud.py`): requieren internet y una aplicacion en
<https://open.imoulife.com> creada con la misma cuenta de la app Imou.
Defina antes de abrir el programa:

```bash
setx CAM_IMOU_APP_ID "su_app_id"
setx CAM_IMOU_APP_SECRET "su_app_secret"
```

(opcional `CAM_IMOU_REGION` = `sg` / `eu` / `na`; si falta se prueban las
tres). La nube da 30.000 llamadas gratis al mes; cada comando usa 1-2.

**Importante — el PTZ se declara por CAMARA, no por marca.** Al agregar una
camara (pestana "Camaras") o un grabador (pestana "NVR / DVR") hay una
casilla "tiene motor PTZ": una misma marca vende tanto domos PTZ como
camaras fijas, asi que el programa nunca asume la capacidad por marca —
solo ofrece mover/presets en las camaras donde usted marco que si tienen
motor. Esta es la base para que, mas adelante, cada camara pueda tener su
propio set de funciones (en vez de un comportamiento fijo igual para
todas, como en el software propio de cada fabricante).

El boton **"Ver manual de comandos"** del dashboard refleja esto: la
seccion de mover/presets solo aparece (y lista las zonas exactas donde
funciona) si al menos una camara registrada ahora mismo tiene el motor
marcado; si no, explica que falta marcarlo en vez de listar comandos que
no van a hacer nada. Se recalcula solo cada vez que se agrega o se quita
una camara.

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
- **Tanda 2 — Telegram, reporte, ronda y alias** (`db/16_alias_zonas.sql` para los alias; la app funciona sin correrlo):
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
  texto, boton, directa); requiere correr `db/15_auditoria_comandos.sql` (la app funciona sin ella).
- **Limites medidos** (ver `docs/resultados/medicion_voz_y_latencia.md`): audio sintetico, no la voz ni el
  microfono reales; el reconocimiento usa Google (internet); lo no verificado en hardware esta en
  `docs/resultados/prueba_manual_jarvis_1c.md`.

## 5d. Radar de cámaras

El administrador encuentra las cámaras de su red sin escribir nada a mano: pestaña **Radar de cámaras** (el radar animado). Cada
hallazgo es una tarjeta que muestra, con un icono por categoría (cámara fija, PTZ, cámara de tipo por confirmar, NVR, DVR, canal de DVR y desconocido), la
**IP, la marca, el modelo, el tipo y el acceso** de cada equipo, y la razón de lo que no se pudo saber.

- **Cómo identifica (por capas):** WS-Discovery de ONVIF, prefijo de la MAC (registro público del IEEE), puertos propios de cada
  marca, banners HTTP/RTSP **sin enviar nunca credenciales**, y las reglas del catálogo (`app/deteccion/datos/catalogo_huellas.json`,
  generado con `scripts/generar_catalogo.py`; cada dato cita su fuente y lo que no se pudo verificar no se incluye). Si las pistas se
  contradicen o no alcanzan, la marca es «Desconocida» con su motivo: nunca se elige una al azar.
- **Credenciales:** un equipo que pide usuario y clave queda como «pide usuario y clave» con su motivo; el botón **«Probar con
  usuario/clave»** de su tarjeta (o escribirlos en «Opciones» antes de buscar) lee su perfil ONVIF (marca, modelo, firmware, si
  gira, cuántos canales). **Nunca se prueban claves por defecto.** La clave no se guarda en la ficha ni se muestra. «Agregar como
  cámara / DVR-NVR» lleva el hallazgo ya precargado a su pestaña, donde se confirman el nombre y la clave.
- **DVR y NVR:** las cámaras **analógicas** solo existen como **canales de su DVR** (solas no están en la red). El radar marca el
  equipo como NVR o DVR y, con credenciales, dice cuántos canales tiene; los canales se dan de alta en la pestaña «NVR / DVR».
- **Jarvis se adapta a cada cámara:** «mueve la cámara del patio» solo funciona con una PTZ; una fija responde que no se mueve. Las
  cámaras anteriores al radar se comportan como siempre. **Buscar, escanear o agregar cámaras por voz es siempre «eso se hace a mano».**
- **Seguridad:** solo el **Administrador** escanea; solo redes privadas y como máximo una /22; uno solo a la vez y cancelable; los datos que
  llegan de la red son hostiles (se recortan, se limpian y se muestran como texto plano). Esta fase **no hace ninguna petición a
  internet**; la actualización del catálogo y el cuidado de la instalación (cambio de IP, hora, firmware, auditoría pasiva) son la
  Fase 2.
- **Modo demostración (para probar sin equipos reales):** en el radar, abre «Opciones» y marca **«Modo demostración (equipos de
  prueba simulados)»** (solo el Administrador). Aparecen 15 equipos simulados de 10 marcas (Hikvision, Dahua, Tapo, Imou, EZVIZ, Reolink, Axis, Uniview, Hanwha,
  Amcrest): cámaras fijas, PTZ, de tipo por confirmar, un **NVR de 16 canales**, un **DVR de 8 canales** y un equipo desconocido.
  Para darles credenciales usa usuario `admin` y clave `demo1234` (solo valen en la demostración). **No toca la red ni la base de
  datos y no arranca video**; al desmarcarla vuelve al escáner real. («Agregar como cámara» sí precarga el formulario: si pulsas
  «Agregar camara» ahí, se crea de verdad.) Sirve para ver los iconos, los motivos, el
  flujo de credenciales y los canales del grabador; no mide la precisión real.
- **Base de datos:** `db/17_camaras_perfil.sql` (la app funciona sin correrlo).
- **Medición (honesta):** `docs/resultados/evaluacion_deteccion.md` evalúa 33 dispositivos **simulados** (10 marcas, tres escenarios).
  Con prefijos MAC reales pero modelos, scopes y banners escritos por el implementador: sin clave la marca sale bien pero el
  modelo y el tipo exacto casi nunca se conocen («por confirmar», lo honesto); con clave marca y modelo salen exactos; hay **0 marcas
  erróneas** y un error conocido (un DVR se ve como NVR sin una regla de modelo verificada). **La precisión sobre equipos reales
  no está medida**: la guía `docs/resultados/prueba_manual_deteccion.md` queda lista para hacerlo.
- **Límites:** ONVIF apagado o cámaras de nube sin ONVIF no dan modelo ni tipo (Imou y EZVIZ de consumo suelen necesitar activar ONVIF
  y crear su usuario ONVIF); las cámaras en otra VLAN no aparecen; el cliente ONVIF real no se probó contra hardware. Los scripts SQL
  13 y 17 sí se probaron contra SQL Server 2022 (12 dic 2026): la cadena `db/01` a `db/17` (sin el 05, que crea un login del
  servidor) corre desde cero en una base descartable y el 13 y el 17 se pueden re-ejecutar sin error; la base real ya los tenía aplicados.
- **Cuidado de la instalación (Fase 2A, sin internet obligatorio):**
  - **Cambio de IP:** una cámara con MAC conocida que cae a «sin señal» se busca por MAC en la red local (como máximo una vez por
    minuto por cámara, una a la vez). Si apareció en otra IP, la app **pregunta** si actualizarla; si aceptas, se actualizan su dirección y su URL, se reconecta y la bitácora dice
    «[CAMARA] Patio cambió de IP: a → b» (sin la clave). Si dices que no, no se toca nada ni se vuelve a preguntar por esa IP. Si sigue en la misma IP, no se toca nada.
  - **Revisar hora y seguridad:** botón en cada tarjeta del radar. La **hora** exige usuario y clave (los de «Opciones») y se compara con
    internet (SNTP) o, sin internet, con el reloj de esta PC (indicándolo); se avisa en la bitácora si difiere más de 5 s. La **auditoría
    pasiva** no necesita clave ni envía ninguna: marca RTSP que entrega video sin clave, Telnet o FTP abiertos, administración web solo por
    HTTP y ONVIF que responde sin clave. Son sugerencias con su recomendación, no un pentest.
  - **Corregir hora:** solo el Administrador, solo si la hora está desviada **y** hay internet (sin internet no hay una referencia verificada).
    Nunca es automático. Jarvis no corrige la hora ni audita por voz: «eso se hace a mano».
  - **Pendiente de probar con equipos reales:** nada de esto se probó contra hardware (guía: `docs/resultados/prueba_manual_cuidado.md`).
- **Catálogo actualizable y avisos de firmware (Fase 2B):**
  - **Actualización firmada:** al abrir el radar (solo el Administrador) y con el botón «Actualizar catálogo», CAM descarga
    `catalogo/catalogo_huellas.json` y su `.sig` del repo en GitHub. Solo se acepta si la **firma Ed25519 es válida**, su **versión es
    mayor** que la vigente y cumple el esquema; si algo falla o no hay internet, se sigue con el **último catálogo bueno** (la caché
    `catalogo_huellas_cache.json` y, si no hay, el incluido). La descarga es un GET sin parámetros (solo https, sin redirecciones, con
    tope de tamaño): nunca envía datos de la instalación. **Sin clave pública configurada la actualización está desactivada.**
  - **Avisos de firmware:** si el catálogo trae avisos para la marca y el firmware de la cámara es igual o menor al indicado, la tarjeta
    dice «Posible vulnerabilidad conocida (sugerencia, no certeza)» con su fuente; sin firmware (falta usuario y clave) dice que no se
    pudo evaluar. El catálogo incluido **no trae ningún aviso**: no se inventa ninguno.
  - **Para el mantenedor (una sola vez):** `python scripts/firmar_catalogo.py generar-clave --salida C:\ruta\privada.key` (la privada se
    guarda FUERA del repo; `*.key` está en `.gitignore`), pegar la clave pública que imprime en
    `app/deteccion/datos/clave_publica_catalogo.txt` y publicar el catálogo con
    `python scripts/firmar_catalogo.py firmar app/deteccion/datos/catalogo_huellas.json --clave C:\ruta\privada.key --salida catalogo`
    (sube `catalogo/catalogo_huellas.json` y `catalogo/catalogo_huellas.json.sig` a `main`). Para publicar una versión nueva: sube el
    número `version`, agrega avisos a `avisos` (cada uno con `marca`, `patron_modelo`, `id_publico`, `resumen` y su `fuente_url` https
    tomada de listas públicas como CISA KEV o NVD, más los límites del firmware afectado), vuelve a firmar y sube ambos archivos.
    El firmware afectado se delimita con **exactamente uno** de `firmware_hasta` («igual o menor que», inclusivo) o `firmware_antes_de`
    («estrictamente menor que»: la versión corregida **no** se marca) y, opcional, `firmware_desde` («igual o mayor que»). Se comparan los
    números de la versión, solo tantos como tenga el límite (`V5.5.82 build 190121` es igual a `5.5.82`). Usa el límite tal como lo
    dice el **aviso del fabricante**, no el de NVD: NVD a veces pone «hasta X» inclusive cuando el fabricante dice «por debajo de X», y
    eso marcaría como vulnerables las cámaras ya parcheadas. Si el fabricante da un número de build (`por debajo de V5.3.0 build 230215`),
    ponlo en el límite (`"firmware_antes_de": "5.3.0 build 230215"`). `catalogo_huellas.json` firmado con una versión del programa anterior
    a esta ampliación rechaza un aviso que use `firmware_antes_de` o `firmware_desde`: esas instalaciones siguen con su último catálogo bueno
    hasta que se actualice el programa; `scripts/firmar_catalogo.py firmar` ya valida el catálogo antes de firmarlo.
  - **Instalador:** `CAM.spec` ahora incluye `catalogo_huellas.json` y la clave pública (antes faltaban y el radar no habría encontrado
    su catálogo en el `.exe`). Nada de esto se probó contra GitHub real ni con un instalador construido (guía de prueba manual).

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

## 7. Generar el instalador (.exe) para llevar el programa a otra PC

Para no depender de instalar Python ni las librerias en cada laptop, el
programa se empaqueta con **PyInstaller** y se distribuye como instalador
con **Inno Setup**.

**Paso 1: generar la carpeta del programa**

```bash
venv\Scripts\pip install pyinstaller
venv\Scripts\pyinstaller.exe CAM.spec
```

Esto crea `dist\ProyectoCAM\` (unos 400 MB: incluye PySide6, OpenCV, mediapipe
y el resto de dependencias). Pruebe que arranca con
`dist\ProyectoCAM\ProyectoCAM.exe` antes de seguir.

**Paso 2: armar el instalador**

1. Instale [Inno Setup](https://jrsoftware.org/isdl.php) (gratis) en esta PC
   de desarrollo (no en la PC destino).
2. Abra `installer.iss` con Inno Setup y pulse "Compile" (o
   `iscc installer.iss` por linea de comandos). Genera
   `installer_output\ProyectoCAM_Setup.exe`.
3. Ese `ProyectoCAM_Setup.exe` es el unico archivo que se lleva a la otra
   PC/laptop: lo ejecuta, elige una carpeta (por defecto no pide ser
   administrador) y queda listo con acceso directo en el escritorio.

**Lo que la PC destino necesita tener instalado aparte** (no viaja dentro
del `.exe` porque son componentes del sistema, no paquetes de Python):

- **ODBC Driver 18 for SQL Server** (lo usa `pyodbc` para hablar con SQL
  Server) — <https://go.microsoft.com/fwlink/?linkid=2278537>.
- **Visual C++ Redistributable x64** (lo usan OpenCV/mediapipe) —
  <https://aka.ms/vs/17/release/vc_redist.x64.exe>. La mayoria de PCs con
  Windows 10/11 actualizado ya lo tiene.

`installer.iss` tiene comentada la seccion para que el propio instalador
descargue/instale esos dos automaticamente (descomentarla una vez que
tenga los `.exe`/`.msi` oficiales guardados en una carpeta `prereqs\`).

**Base de datos:** el instalador NO incluye SQL Server. Lo recomendado es
tener **un solo** SQL Server central (puede ser SQL Server Express, gratis)
en una PC del local, y que las demas laptops solo lleven el `.exe`
conectandose por red. Por defecto la app usa autenticacion de Windows
(`Trusted_Connection`, solo sirve si la app corre en la misma PC que el SQL
Server, o en el mismo dominio). Para conectarse desde otra laptop por red,
corra una vez `db/05_acceso_red.sql` en el servidor (trae los pasos previos
que hay que hacer a mano: habilitar autenticacion mixta en el SQL Server y
el puerto 1433 en el Firewall) y defina estas variables de entorno en cada
laptop antes de abrir `ProyectoCAM.exe`:

```bash
set CAM_DB_SERVER=192.168.1.X
set CAM_DB_NAME=bd_cam_seguridad
set CAM_DB_USER=cam_app
set CAM_DB_PASSWORD=la_clave_que_puso_en_05_acceso_red.sql
```

**Actualizaciones:** el `.exe` es una foto fija del codigo al momento de
compilarlo. Cada cambio en `app/` requiere repetir el Paso 1 y el Paso 2 y
reinstalar en cada laptop; los cambios de esquema de base de datos (carpeta
`db/`) se corren aparte, una sola vez contra el SQL Server central, sin
tocar el `.exe`.

## 8. Radar de cámaras

Es la pestaña **Radar de cámaras** (el radar animado): ver la sección **5d**. Lo que cambió al unir las dos líneas del programa:
el escaneo ya no consulta solo ONVIF, usa el motor de detección por capas (WS-Discovery, MAC, puertos, banners y catálogo de
huellas), y cada tarjeta dice marca, modelo, tipo con su icono, el acceso y el motivo de lo que no se pudo saber. El botón
«Usar en Cámaras / NVR-DVR» y los campos opcionales de usuario y clave siguen igual.

## 9. Notas

- Las URLs RTSP de Patio/Estacionamiento/Pasillo en `db/03_seed.sql` son de
  ejemplo (IPs ficticias). Reemplacelas por las de camaras reales
  (Hikvision/Dahua/Tapo) en la tabla `cam.Camaras` para que transmitan en vivo.
- La contrasena de los usuarios de demo es `123456` (SHA-256 almacenado).
- La ventana principal y la vista ampliada de una zona se achican solas si
  la laptop tiene una pantalla chica (ej. 1366x768, muy comun), para que
  siempre entren completas sin tapar la barra de tareas de Windows.
