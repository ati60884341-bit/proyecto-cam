# Prueba manual de la Tanda 2 de Jarvis (Telegram, reporte, ronda y alias)

Lo que **no** se pudo verificar sin el equipo real: Telegram contra la red, el PDF en un visor, la ronda con cámaras y el
script SQL contra SQL Server. Los tests automáticos usan servicios falsos. Marca cada paso (✔ / ✘) y anota lo que veas.

Antes de empezar: SQL Server arriba, la app abierta con sesión de **Administrador**, el micrófono funcionando y el
volumen alto. Para los pasos de Telegram, el bot y el chat configurados en la pestaña Telegram.

## 1. Alias de zona

1. En SSMS ejecuta `db/16_alias_zonas.sql` (es seguro volver a correrlo). Comprueba que existe `cam.ZonaAlias`.
2. Abre **Cámaras** → grupo «Alias de zona». Elige **Patio**, escribe `depósito` y pulsa «Agregar alias». Debe aparecer
   en la tabla como `deposito`.
3. Di **«jarvis, acerca el depósito»**: debe acercar la cámara del Patio.
4. Intenta crear alias inválidos y comprueba que cada uno muestra un aviso y no se guarda: `entrada`, `patio` (para
   Ingreso), `todas`, `jarvis`, `ab`, `patio2`.
5. Di **«jarvis, agrega un alias al patio»**: solo debe responder «Eso se hace a mano en pantalla».
6. Cierra la sesión, entra como **Operador**: el formulario de alias no debe verse (la lista sí).
7. Reinicia la app: el alias `deposito` debe seguir funcionando.
8. Selecciona el alias y pulsa «Quitar alias seleccionado»: «acerca el depósito» ya no debe reconocer la zona.

## 2. Telegram

1. Di **«jarvis, manda una prueba a telegram»**: debe aparecer la tarjeta de confirmación; **nada llega al celular
   todavía**. Di **«jarvis, sí»**: la voz dice «Enviando…» y, segundos después, la bitácora muestra
   `[TELEGRAM] Mensaje de prueba enviado.` y el mensaje llega al celular.
2. Di lo mismo y espera 15 s sin confirmar: «La confirmación venció; no se ejecutó nada» y nada llega.
3. Captura una evidencia del Patio (**«jarvis, toma una foto del patio»**). Di **«jarvis, manda la última evidencia del
   patio al celular»** → tarjeta con el número de evidencia → **«jarvis, sí»**: llega la foto con su `SHA-256` en el pie.
4. Di **«manda la evidencia al celular»** (sin número): pregunta el número. Responde `5` **por voz sin decir «jarvis»**:
   no debe proponer nada; con **«jarvis, cinco»** tampoco (solo se entienden dígitos): usa **«jarvis, 5»**.
5. Altera a propósito el archivo de una evidencia (cámbiale un byte) y pide enviarla: debe decir que está alterada y
   **no** enviarla. Con un video: «solo envío fotos».
6. Evidencia de **pánico** (de prueba): pídela por voz; la voz solo debe decir «La información está en pantalla» al
   proponer y al confirmar; en pantalla se ve el detalle. Comprueba que la voz **nunca** dice «pánico» ni «amenaza».
7. Con Telegram **sin configurar**: **«jarvis, manda una prueba a telegram»** → «Telegram no está configurado; se
   configura a mano en la pestaña Telegram.» y **no** aparece tarjeta.
8. Di **«jarvis, configura telegram»**: «Eso se hace a mano en pantalla».
9. Tras un envío confirmado di **«otra vez»**: no debe volver a enviar.

## 3. Reporte

1. Di **«jarvis, genera el reporte de hoy»**: se ejecuta sin tarjeta; la voz dice «Generando el reporte…» (la interfaz
   no debe congelarse: las cámaras siguen moviéndose) y unos segundos después la bitácora muestra
   `[REPORTE] Reporte guardado: reportes\reporte_AAAAMMDD_HHMMSS.pdf`; la carpeta `reportes/` contiene ese archivo.
2. Ábrelo en un visor de PDF: portada con título, periodo, total y las dos gráficas (por tipo y por zona), y las
   páginas siguientes con la tabla (zona, tipo, fecha, atendida). Anota si algo se corta o se ve mal.
3. Repite la orden: debe crearse un **segundo archivo**, no sobrescribir el primero.
4. **«jarvis, genera el reporte de la última hora»** y **«…de las últimas 3 horas»**: el periodo del PDF cambia.
5. **«jarvis, genera el reporte de ayer»** y **«…de personal de hoy»**: no se entienden y no se crea ningún archivo.
6. Sin incidencias en el periodo: el PDF se genera igual y dice «Sin incidencias en el periodo».
7. Con la carpeta `reportes/` de solo lectura (o el disco lleno): debe avisar en la bitácora «[REPORTE] No pude guardar el reporte…» sin cerrar la app.
8. Comprueba que la voz del reporte **no** dice tipos ni conteos ni lee errores técnicos.
9. Prueba con muchas incidencias (200 o más): la generación puede tardar varios segundos, pero la app debe seguir fluida.

## 4. Ronda

1. Con las 4 cámaras activas di **«jarvis, inicia la ronda»**: se amplía la primera zona al instante y cada 10 s pasa a
   la siguiente; tras la última termina sola, cierra las ventanas y la bitácora dice `[RONDA] terminada`.
2. A mitad de ronda di **«jarvis, detén la ronda»**: se cierran las ventanas y no queda nada moviéndose.
3. Inicia otra ronda y di **«jarvis, amplía el pasillo»**: la ronda se cancela y solo queda el Pasillo.
4. Inicia otra y di **«jarvis, vista general»**: la ronda se cancela.
5. Di **«inicia la ronda»** dos veces seguidas: la segunda responde «Ya hay una ronda en curso».
6. Desconecta una cámara durante la ronda: esa zona se salta.
7. Sin ninguna cámara activa: «No hay cámaras activas».
8. Provoca una alerta (sabotaje de prueba) durante la ronda: la alerta aparece normal y la ronda sigue.
9. Cierra la aplicación a mitad de ronda: debe cerrarse limpia (sin quedarse colgada).

## 5. Ayuda y manual

1. **«jarvis, ayuda»**: la pantalla nombra Telegram, reporte, ronda y alias; la voz solo dice el resumen corto y «el
   detalle está en pantalla» (sin nombrar Telegram ni pánico).
2. Abre el manual de comandos del Dashboard: debe describir lo mismo.

## Resultado

| Sección | ✔ / ✘ | Observaciones |
|---|---|---|
| 1. Alias | | |
| 2. Telegram | | |
| 3. Reporte | | |
| 4. Ronda | | |
| 5. Ayuda y manual | | |
