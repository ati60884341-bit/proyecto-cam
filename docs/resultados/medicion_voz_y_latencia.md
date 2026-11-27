# Medición: reconocimiento de "jarvis" y latencia del LLM bajo carga

Fecha: 2026-11-27. Máquina: 4 CPU lógicas, sin GPU, Windows 10, Ollama 0.40.18 con
`qwen2.5:1.5b-instruct`. Datos que alimentan las decisiones de
[`docs/specs/2026-11-27-jarvis-habla-natural-design.md`](../specs/2026-11-27-jarvis-habla-natural-design.md).
Se miden **aproximaciones**; los límites de cada una están declarados abajo.

## 1. Reconocimiento de la palabra de activación (Google, `es-PE`)

Script: `scripts/medir_reconocimiento_jarvis.py`. Audio **sintético** (voces de Windows,
`System.Speech`): "jarvis" leído en español (voz Helena) o pronunciado en inglés (voz Zira),
más el resto de la frase en español; 8 frases × 3 condiciones (limpio, ruido blanco a SNR
10 dB y 5 dB). Se cuenta como acierto que **alguna** de las hipótesis del reconocedor
(`show_all=True`) contenga una variante de "jarvis".

| "jarvis" dicho | Limpio | SNR 10 dB | SNR 5 dB |
|---|---|---|---|
| leído en español | 8/8 | 8/8 | 6/8 |
| **pronunciado en inglés** | **0/8** | **0/8** | **0/8** |

- Con la pronunciación en inglés el reconocedor devuelve **siempre "Charles"**
  ("Hola Charles acerca la cámara del patio"); el resto de la frase se reconoce bien (8/8).
- Con ruido fuerte la **primera** hipótesis del nombre en español pasa a "ya Hardy"
  ("Oye ya Hardy marca esa incidencia como atendida"); en 6 de 8 casos la lista de hipótesis
  alternativas todavía contenía "jarvis". Mirar solo la primera hipótesis habría perdido esos casos.
- Consecuencias de diseño: usar las hipótesis alternativas, aceptar "charles" como variante y
  **calibrar** la palabra de activación con la voz y el micrófono reales.

**Límites.** No es una voz humana ni el micrófono del usuario: el audio sintético es más limpio
y regular que el real, así que estas cifras son optimistas para el caso en español y no dicen
nada de acentos reales. La voz inglesa (Zira) es una aproximación de cómo un hablante pronunciaría
"Jarvis" a la inglesa. El ruido es blanco, no voces de fondo. Solo se probó 1 voz en español
(Helena, es-ES) porque es la única instalada. Se envió a Google únicamente audio sintético de
frases fijas, sin datos del usuario.

Nota de proceso: el primer intento usó `pyttsx3.save_to_file`, que con esta voz produce un WAV
vacío (46 bytes); se descartó y se usó `System.Speech` directamente.

## 2. Latencia de la narración del LLM con carga del detector YOLO

Scripts: `scripts/carga_yolo.py` y `scripts/medir_latencia_con_carga.py`. La carga reproduce el
detector de amenazas de la app: el mismo modelo (`modelos/amenazas_best.pt`), `torch` con 2 hilos,
inferencia continua (el detector real siempre tiene un frame esperando, lo alimentan 4 cámaras) y
4 hilos que simulan la captura de las cámaras. Se miden los 9 casos de narración de
`scripts/evaluar_asistente.py`.

| Condición | Mediana | Máximo | Timeouts (60 s) | LLM aceptado por el guardarraíl |
|---|---|---|---|---|
| Sin carga | 7,2 s | **28,9 s** | 0 | 3/9 |
| Con carga YOLO | 7,4 s | 14,3 s | 0 | 3/9 |

- La carga mantuvo ~1,5 inferencias/s de YOLO durante la medición.
- El máximo de 28,9 s de la corrida "sin carga" es el **arranque en frío**: la primera llamada tras
  un rato de inactividad paga la carga del modelo en memoria (Ollama lo descarga a los 5 minutos
  por defecto). Con carga el modelo ya estaba residente.
- Consecuencias de diseño: `keep_alive` largo y una llamada de calentamiento al abrir sesión.

**Límites.** Las cámaras son simuladas: la app real suma el decodificado RTSP real, la interfaz de
Qt y, si se activan, MediaPipe (gesto) y la detección de fatiga, así que la carga real es mayor y
estas cifras son **optimistas**. Una sola corrida por condición; 4 CPU lógicas (otras máquinas
darán otros números). La latencia de las **acciones** no depende del LLM: solo las respuestas de
datos y las sugerencias, que además tienen una plantilla de respaldo.

## 3. Lo que sigue sin medirse

- La voz real del usuario y su micrófono (la calibración propuesta en el diseño lo resuelve en uso).
- Ruido ambiente con voces de fondo (sala, feria).
- La carga completa de la app con cámaras RTSP reales.
