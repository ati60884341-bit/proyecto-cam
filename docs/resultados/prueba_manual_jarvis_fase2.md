# Prueba manual de Jarvis — Fase 2 (pantallas, registros y evidencia)

Lo que `pytest` **no** puede comprobar: audio real, micrófono, SQL Server, Ollama y cómo se ven las pantallas
filtradas. Hazla con la app abierta (`python app/main.py`), sesión iniciada y, para lo hablado, el micrófono activo.
Si no hiciste todavía `docs/resultados/prueba_manual_jarvis_1c.md`, hazla antes. Anota, ante cualquier fallo: **qué
dijiste, qué mostró "Escuché: «…»" y qué pasó**.

Antes: ten incidencias de varios tipos y zonas **sin atender** (puedes crear sabotajes tapando una cámara, una
fatiga dejando vencer la confirmación y un **pánico** con el botón "Simular Modo Panico"); y al menos una
evidencia de cada tipo (manual, sabotaje y la de pánico).

## 1. Abrir pantallas con filtros
- [ ] `abre incidencias` → abre la pestaña Incidencias sin filtros.
- [ ] `abre las incidencias del patio sin atender` → Zona = Patio, "Solo sin atender" marcado, tabla filtrada.
- [ ] `abre incidencias de sabotaje de la última hora` → Tipo = Sabotaje y "Últimos N min" = 60.
- [ ] `muéstrame la última evidencia del patio` → pestaña Evidencias, Zona = Patio y la primera fila marcada.
- [ ] `abre telegram`, `abre cámaras`, `abre turnos`, `abre reportes` → cada pestaña (sin filtros).
- [ ] `abre incidencias de ayer` y `abre las incidencias de la cocina` → **no** cambian de pantalla (van al asistente: "no entendí").
- [ ] `muéstrame las incidencias del patio` → responde en voz alta y **no** cambia de pantalla.

## 2. Atender incidencias
- [ ] `atiende las incidencias del patio` → aparece la tarjeta con "Atender N incidencias sin atender de Patio (tipos…)". Nada cambia aún.
- [ ] Acepta con **Aceptar**, otra vez con `jarvis, sí` hablado y otra con `sí` escrito → las incidencias quedan "Atendida = Sí"; revisa en SQL: `SELECT TOP 20 * FROM cam.ComandosVoz ORDER BY 1 DESC` (origen y quién confirmó).
- [ ] Deja vencer los 15 s → no se atiende nada.
- [ ] Con un **pánico** y una **amenaza** sin atender: `atiende todas` → la tarjeta **no** los cuenta ni los nombra; tras aceptar siguen "Atendida = No". La voz no dice la palabra pánico.
- [ ] Con **solo** pánico/amenaza pendientes: `atiende todas` → "No hay incidencias sin atender que pueda atender por voz; las demás se atienden a mano en pantalla." (el mismo mensaje que si no hubiera nada).
- [ ] `atiende la de pánico` → "Eso se hace a mano en pantalla."
- [ ] `atiende esa` → pide indicar cuáles (no actúa).
- [ ] Atiende el pánico **a mano** en la pestaña Incidencias para confirmar que sigue funcionando.

## 3. Turnos
- [ ] `abre el turno` → tarjeta; acepta → pestaña Turnos muestra "Turno ABIERTO". `abre el turno` otra vez → "Ya hay un turno abierto" (sin tarjeta).
- [ ] `¿cuánto llevo de turno?` → "Llevas N min de turno."
- [ ] `cierra el turno` → tarjeta; acepta → turno cerrado en Turnos y se genera el resumen (si es sensible, la voz solo dice "La información está en pantalla").

## 4. Fatiga
- [ ] Sin solicitud: `jarvis, sigo atento` → "No hay ninguna solicitud de atención pendiente."
- [ ] Espera la solicitud de fatiga (cada 90 s) y di `jarvis, sigo atento` antes de los 15 s → "Gracias, confirmado." y no se registra falta.
- [ ] Con una solicitud de fatiga activa di `jarvis, sí` → **no** la confirma (se registra la falta si vence).
- [ ] Con una tarjeta de confirmación abierta, `sigo atento` no la acepta ni la cancela.

## 5. Estado y cámaras
- [ ] `¿qué cámaras están caídas?` con todo conectado → "Todas las cámaras están conectadas."
- [ ] Desconecta una cámara (cable/USB) y repite → la nombra. `reconecta la cámara del <zona>` → "Reconexión solicitada…" y vuelve el video.

## 6. Verificar evidencias
- [ ] `verifica la evidencia <n>` con una evidencia manual → "está íntegra: la firma SHA-256 coincide."
- [ ] Cambia el archivo de esa evidencia (abre la foto y guárdala de nuevo) y repite → "ATENCIÓN: … fue alterada o reemplazada".
- [ ] Mueve o borra el archivo y repite → "No encuentro el archivo…". Un número inexistente → "No existe la evidencia N."
- [ ] Con la evidencia del **pánico** (archivo `panico_…`) por voz → la voz solo dice "La información está en pantalla" y el texto completo está en la bitácora.

## Qué anotar si algo falla
Frase dicha o escrita · lo que mostró "Escuché" · lo que dijo/hizo Jarvis · si la tarjeta estaba visible · el mensaje
de la bitácora (`[VOZ]`, `[COMANDO]`, `[CONFIRMACION]`, `[AUDITORIA]`) · el filtro que quedó en la pantalla. Cada
fallo se convierte en un caso de prueba (y en parte del conjunto ciego de la Fase 3).
