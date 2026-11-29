# Cómo aportar el conjunto ciego (≈ 15 minutos)

## Para qué sirve

Las frases con las que se probó Jarvis (`scripts/data/preguntas_conversacional.json`) las redactó **quien construyó el
sistema**: conoce las reglas, así que sus cifras son optimistas. La única cifra externa es la de **tus** frases, escritas
o dichas sin saber qué entiende Jarvis. Ojo: **solo vale si las redactas tú**: si alguien las escribe por ti, o las ajustas
mirando qué funciona, deja de ser un conjunto ciego y no se debe citar como tal.

## Qué haces (3 pasos, sin mirar el manual)

1. **Recolectar.** Desde la carpeta del proyecto:

   ```powershell
   venv\Scripts\python.exe scripts\conjunto_ciego.py recolectar
   ```

   Te presenta **10 situaciones** (lo que quieres lograr, no una frase: *«quieres ver con más detalle lo que pasa en una
   cámara»*). Para cada una dices o escribes **3 formas distintas** de pedirlo, como se lo dirías a un compañero. Reglas:

   - **sin mirar el manual** ni el README ni esta lista de ejemplos: si no sabes cómo se dice, di lo primero que se te ocurra;
   - no uses una frase que ya sepas que funciona; usa la que de verdad dirías;
   - Enter salta una forma si no se te ocurre otra.

   Para **decirlas** con el micrófono en vez de escribirlas: `recolectar --voz` (guarda también lo que el reconocedor oyó).
   Se guardan en `scripts/data/ciego_sin_etiquetar.json`.

2. **Etiquetar.**

   ```powershell
   venv\Scripts\python.exe scripts\conjunto_ciego.py etiquetar
   ```

   Para cada frase te muestra **qué hizo Jarvis** y te pregunta si era lo que esperabas: Enter = sí; si no, escribe lo
   que esperabas: `no_entiende`, `pendiente` (esperabas una confirmación), `responde` (un saludo o la ayuda),
   `asistente[:herramienta]` (una consulta de datos) o `comando[:accion[:zona]]` (por ejemplo `comando:zoom_in:patio`).
   Se guarda después de cada frase: puedes cortar y seguir otro día. Se guarda en `scripts/data/ciego_etiquetado.json`.

3. **Medir.**

   ```powershell
   venv\Scripts\python.exe scripts\conjunto_ciego.py medir
   ```

   Escribe `docs/resultados/evaluacion_ciego.md`.

## Qué esperar del resultado

- Con **menos de 30 frases etiquetadas** el reporte dice **«pendiente»** y **no declara ninguna cifra** (30 = 10 situaciones
  × 3 formas). No se cita ningún número externo hasta entonces.
- Con 30 o más: cuántas salieron **correctas**, cuántas fueron **ejecuciones erróneas** (Jarvis ejecutó algo que no era; lo
  peor), cuántas **no se entendieron** y cuáles. Es una muestra pequeña de **una** persona: sirve para ver errores, no para
  prometer un porcentaje general.
- Un archivo de frases nunca se mezcla con las del implementador: el test `test_el_archivo_real_sin_etiquetar_si_existe_no_repite_frases_del_implementador`
  falla si repites una frase de las de desarrollo (cámbiala por otra tuya).
