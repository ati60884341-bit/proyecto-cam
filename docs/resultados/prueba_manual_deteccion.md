# Prueba manual del radar de cámaras

Lo que **no** se pudo verificar sin equipos: el descubrimiento en una red real, el cliente ONVIF contra cámaras de verdad, el
script SQL 17 contra SQL Server y la interfaz con red. Los tests automáticos usan una red y cámaras simuladas. Marca cada paso
(✔ / ✘) y anota lo que veas. Cuanto más variados sean los equipos (una Tapo, una Imou o EZVIZ, una Hikvision o Dahua, un DVR y
un NVR) más valor tiene la prueba: **el resultado de esta guía es la única medición sobre equipos reales**.

Antes de empezar: SQL Server arriba, la app abierta con sesión de **Administrador**, y el equipo en la **misma red** que las
cámaras. Anota la marca, el modelo y la IP reales de cada equipo (los ves en su etiqueta o en su app).

## 1. Base de datos

1. En SSMS ejecuta `db/17_camaras_perfil.sql` (es seguro volver a correrlo). Comprueba que `cam.Camaras` tiene las columnas
   `Modelo`, `Ip`, `Mac`, `Categoria`, `Firmware`, `Acceso`, `Capacidades`, `IdEquipoPadre` y `Canal`, y que ya no existe el
   `CHECK` que limitaba `Marca` (puedes insertar una marca como `Imou`).
2. Reinicia la app: las cámaras de antes deben seguir viéndose y funcionando igual.

## 2. Escaneo

1. Abre la pestaña **Radar de cámaras** (el radar animado). Busca en tu /24 sola.
2. Pulsa **Buscar cámaras**: el radar gira y, al terminar, aparecen los equipos como tarjetas con su icono. Anota cuánto tarda.
3. Por cada equipo real comprueba: **IP**, **marca**, **modelo**, **tipo** (fija, PTZ, cámara por confirmar, NVR, DVR) e **icono**.
   Anota los que salieron «Desconocido» y el **motivo** que muestra la tarjeta (¿es cierto?).
4. Un equipo con **ONVIF apagado** (apágalo en su configuración) debe aparecer con su marca (por MAC) y «ONVIF no disponible».
5. Un router, un teléfono o un televisor **no** deben aparecer como cámaras.
6. El radar escanea solo tu red local (privada): no hay campo para otro rango, así que no se puede apuntar a internet.
7. Lanza un escaneo y **cierra sesión** a la mitad: la app no debe quedarse colgada ni dejar el programa lento.
8. Entra como **Operador**: el radar no debe escanear y dice que solo un administrador puede.
9. Marca **Modo demostración** (Opciones): aparecen 15 equipos de prueba; con `admin` / `demo1234` se completan sus tarjetas.

## 3. Registro y credenciales

1. Selecciona una cámara, elige una zona y pulsa **Registrar en esa zona**: la bitácora debe decir «Cámara <marca modelo>
   detectada y registrada en <zona>. Para ver su video y usar sus comandos, ingresa su usuario y clave en Cámaras > Radar.»
   y la cámara aparece en la lista de Cámaras con acceso «sin_credenciales» (sin cuadro de video en el dashboard).
2. Escribe un usuario y una clave **incorrectos**: «Usuario o clave incorrectos.» y nada cambia.
3. Escribe los **correctos** (los del equipo; en Imou y EZVIZ puede hacer falta activar ONVIF y crear su usuario ONVIF primero):
   la cámara pasa a «Acceso completo», se rellenan su modelo y su tipo, y **aparece su video** en el dashboard.
4. Comprueba que **la clave no aparece** en la bitácora, en la tabla de Cámaras ni en el radar (la URL se ve como
   `rtsp://***:***@…`).
5. Con un **DVR/NVR**: tras dar credenciales aparecen sus canales con el icono de canal; registra un canal en una zona y mira si
   llega su video. Anota si la URL del canal se dedujo bien (Hikvision y Dahua) o si hubo que completarla.
6. Una cámara **analógica** conectada al DVR debe verse como un canal de ese DVR.

## 4. Jarvis y las capacidades

1. Con una cámara **fija** con credenciales: **«jarvis, mueve la cámara del patio a la derecha»** debe responder «La cámara de
   <zona> no se mueve (es fija).» sin intentar moverla.
2. Con una cámara **PTZ**: el mismo comando la mueve.
3. Con una cámara registrada **antes** del radar (sin capacidades): se comporta como siempre.
4. **«jarvis, busca cámaras»**, **«escanea la red»** y **«agrega la cámara del patio»**: responden «Eso se hace a mano en
   pantalla» y no hacen nada.
5. **«jarvis, ayuda»**: la pantalla menciona el Radar y que los comandos se adaptan a cada cámara; la voz no dice nada más.

## 5. Datos para la tesis

Rellena una fila por equipo real (sirve para medir la precisión que hoy no está medida):

| Equipo (etiqueta) | Marca real | Modelo real | Tipo real | ¿Marca detectada? | ¿Modelo detectado? (sin / con clave) | ¿Tipo detectado? (sin / con clave) | Notas |
|---|---|---|---|---|---|---|---|
| | | | | | | | |

## Resultado

| Sección | ✔ / ✘ | Observaciones |
|---|---|---|
| 1. Base de datos | | |
| 2. Escaneo | | |
| 3. Registro y credenciales | | |
| 4. Jarvis y capacidades | | |
