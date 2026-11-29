# Prueba manual de Jarvis (plan 1C) — lista para el usuario

Lo que `pytest` **no** puede comprobar: el audio real, el micrófono, la base SQL Server real, Ollama y cómo se ve
la ventana. Hazla en tu equipo con la app abierta (`python app/main.py`), sesión iniciada, micrófono elegido en el
desplegable y las cámaras (o al menos una) corriendo. Marca cada punto y, si algo falla, anota **qué dijiste, qué
apareció en "Escuché: «…»" y qué pasó**.

Antes: corre `db/15_auditoria_comandos.sql` en tu base si no lo hiciste (la app funciona sin ella, pero no guarda
el origen de las órdenes). Ollama debe estar corriendo (`ollama serve`) con el modelo descargado.

## 1. Órdenes escritas (no necesitan micrófono)

- [ ] Escribe `acerca el patio` → el recuadro de Patio se acerca (x1.5) y la bitácora muestra `[COMANDO] … Zoom en Patio…`. **No** se oye nada (las órdenes escritas no se dicen).
- [ ] `regresa el zoom a normal en el patio` → vuelve a x1.0 (antes hacía zoom in).
- [ ] `toma una foto del patio` → aparece una evidencia nueva en la pestaña "Evidencias".
- [ ] `foto del patio` (sin verbo) → **no** captura: lo trata como pregunta.
- [ ] Estando en la pestaña "Incidencias", escribe `vista general` → vuelve al Centro de monitoreo y se cierran las ventanas ampliadas.
- [ ] `elimina las evidencias del patio` y `activa el pánico` → responde "Eso se hace a mano en pantalla" y **no** hace nada.

## 2. Confirmación (tarjeta amarilla)

- [ ] Escribe `apaga la detección de amenazas` → aparece la tarjeta arriba de la ventana con cuenta regresiva (15 → 0) y la detección **sigue activa**.
- [ ] Cambia de pestaña mientras la tarjeta está visible → la tarjeta sigue ahí.
- [ ] Pulsa **Aceptar** → la detección se apaga y la casilla del panel queda desmarcada. Repite y pulsa **Cancelar** → sigue activa.
- [ ] Repite y escribe `sí` → se apaga. Repite y espera 15 s → la tarjeta desaparece, la bitácora dice que venció y **no** se apagó.
- [ ] `activa la detección de amenazas` → se enciende sin tarjeta.

## 3. Voz (activa el micrófono y espera "Asistente activo")

- [ ] Di *"jarvis, acerca el patio"* → "Escuché: «…»" muestra lo reconocido, se acerca el patio y Jarvis dice "Zoom en Patio ajustado…".
- [ ] Di *"acerca el patio"* **sin** decir jarvis → no pasa nada (pero "Escuché" sí lo muestra).
- [ ] Dilo pronunciando "jarvis" a la inglesa (se transcribe "Charles") → también ejecuta.
- [ ] Di *"jarvis, apaga la detección de amenazas"*, luego *"jarvis, sí"* → se apaga. Anota si alguna vez dice "jarvis, sí" y no confirma, y qué mostró "Escuché".
- [ ] Mientras Jarvis habla, **no** debe reaccionar a su propia voz (no debe aparecer su frase en "Escuché").
- [ ] Marca "Silenciar la voz de Jarvis" → las respuestas quedan solo en pantalla.
- [ ] Pregunta *"jarvis, ¿hubo pánico hoy?"* (con incidencias de pánico) → la voz solo dice "La información está en pantalla"; la respuesta completa está en la bitácora.

## 3b. Reglas nuevas del barrido de menores

- [ ] Di *"dile a jarvis que cierre el turno"* → no hace nada y la bitácora dice «Di «jarvis» al principio o al final de la frase» (la voz no dice nada).
- [ ] Di *"acerca el patio, jarvis"* y *"hola jarvis, acerca el patio"* → ambas ejecutan. Repite el nombre: *"jarvis jarvis sí"* con una confirmación abierta → confirma.
- [ ] Di *"apaga la detección de amenazas y toma una foto del patio"* → responde «Dime una orden a la vez.» y no ejecuta ninguna.
- [ ] Con una tarjeta abierta, escribe *"¿sí?"* → no confirma; escribe *"¿no?"* → cancela.
- [ ] Si Jarvis está hablando y dices una orden encima, el estado muestra «descarté el audio: Jarvis estaba hablando» (repítela). Si la orden salió de otra hipótesis, «Escuché» muestra «(usé: «…»)».

## 4. Calibración

- [ ] Sin micrófono activo, pulsa "Calibrar «jarvis»" → pide activar el micrófono.
- [ ] Con micrófono: pulsa el botón y di "jarvis" 5 veces (una por intento) → muestra el resumen ("Reconocí «jarvis» en N de 5…" y los alias nuevos si los hay). Durante la calibración ninguna orden hablada se ejecuta (las escritas sí).
- [ ] Revisa `jarvis_config.json` en la carpeta del proyecto: solo alias plausibles (ninguna palabra común como "toma" o "sí").

## 5. Auditoría y datos

- [ ] En SQL Server: `SELECT TOP 20 * FROM cam.ComandosVoz ORDER BY 1 DESC` → las órdenes nuevas traen `Origen` (voz/texto/boton) y `ConfirmadaPor` (directa/voz/texto/boton).
- [ ] Pregunta `qué pasó en el patio en la última hora` → responde (Ollama) con "(Consulta: …)".

## Qué anotar si algo falla

Frase dicha o escrita · lo que mostró "Escuché" · lo que dijo/hizo Jarvis · si la tarjeta estaba visible · el
mensaje de la bitácora (`[VOZ]`, `[COMANDO]`, `[CONFIRMACION]`, `[AUDITORIA]`, `[CALIBRACION]`). Eso permite
convertirlo en un caso de prueba (y en parte del conjunto ciego de la Fase 3).
