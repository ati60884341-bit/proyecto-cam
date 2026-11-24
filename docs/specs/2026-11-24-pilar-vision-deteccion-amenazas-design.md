# Pilar 1 — Detección de Amenazas por Visión (CAM, proyecto de tesis)

## Contexto y por qué

CAM existe hoy como demo de feria: software de videovigilancia en Python/PyQt6
(arquitectura MVC) con SQL Server y 5 triggers de auditoría, cámaras
multimarca, anti-sabotaje por heurística de brillo/movimiento, modo pánico
por gesto (MediaPipe), alertas a Telegram, comandos de voz y reportes. El
objetivo ahora es elevarlo a proyecto final/tesis: necesita rigor defendible
(un modelo entrenado, una evaluación con números), no solo funciones
vistosas para impresionar a un jurado en 10 minutos.

La tesis se organiza en dos pilares más un capítulo de apoyo:

- **Pilar 1 (este documento):** detección de amenazas por visión.
- **Pilar 2 (diseño aparte, después):** asistente conversacional sobre los
  datos del sistema (preguntas en lenguaje natural + resúmenes de
  incidentes, hablado).
- **Capítulo de apoyo (diseño aparte, al final):** pentesting del propio
  sistema (fuerza bruta al login, saturar la API, cortar la red a mitad de
  una captura de evidencia).

Este documento cubre **solo el Pilar 1**, que se construye primero.

## Goals

- Agregar un módulo de detección de amenazas (armas: pistola y cuchillo
  como mínimo) sobre el feed de cámara en vivo, usando un modelo entrenado
  (fine-tuning), no una heurística.
- Al detectar una amenaza, disparar el mismo pipeline de incidencias que ya
  existe: nuevo tipo de incidencia ("Amenaza"), evidencia firmada SHA-256,
  alerta crítica, envío a Telegram — reutilizando ese pipeline, no
  reescribiéndolo.
- Producir una evaluación formal y reproducible del modelo (precisión,
  recall, F1, matriz de confusión) como capítulo de resultados de tesis,
  incluyendo desempeño comparado bajo distintas condiciones de luz.
- Integrar el módulo en las 4 zonas (mismo código), aunque la evaluación en
  vivo real solo sea posible con la cámara real de Ingreso.
- Mostrar recuadro + etiqueta de clase en vivo en el Centro de Monitoreo
  cuando el modelo detecta algo (valor demostrativo para la defensa).

## Non-goals (por ahora)

- No se construyen el Pilar 2 (asistente conversacional) ni el capítulo de
  pentesting en este documento — van en su propio diseño, después.
- No se agrega hardware nuevo (Raspberry Pi, sensores, botón de pánico BLE,
  Jetson, etc.) — explícitamente fuera de alcance por ahora.
- No se rediseña la arquitectura de cámaras hacia edge computing,
  multi-sitio o puente en la nube — quedan como trabajo futuro mencionado
  en la tesis, no construidos.
- No se reemplaza la heurística de sabotaje (tapar cámara) que ya funciona
  bien — el detector de amenazas es adicional, no sustituto.

## Anti-goals

- No convertir esto en otro "efecto wow" sin sustancia medible — es
  justamente lo que se quiere dejar atrás al pasar de feria a tesis. Toda
  función nueva debe tener una métrica que la respalde.
- No optimizar prematuramente para producción multi-cliente: esto es una
  tesis, no un producto comercial todavía.

## Constraints

- Sin presupuesto de hardware nuevo: debe correr en el PC existente,
  asumiendo que puede no tener GPU dedicada.
- Stack existente: Python, PyQt6, SQL Server vía pyodbc, arquitectura MVC
  ya definida en `app/` (`models/`, `views/`, `controllers/`, `services/`).
- Solo la zona "Ingreso" tiene cámara real; Patio/Estacionamiento/Pasillo
  son RTSP simuladas sin señal. La evaluación de precisión/recall real
  solo es posible con un dataset/clips separados, no con las 3 zonas
  simuladas.
- Tiempo disponible: amplio — no hay fecha de entrega apremiante.

## Approaches considered

1. **Modelo propio entrenado desde cero** — descartado: exige un dataset
   propio enorme y cómputo que no se justifica cuando ya existen datasets
   públicos razonables para este dominio.
2. **Fine-tuning de un modelo YOLO preentrenado sobre un dataset público de
   armas (elegido).** Balance correcto entre rigor académico (se entrena y
   se evalúa de verdad, hay números que defender en la tesis) y
   factibilidad (no requiere GPU potente; los datasets ya existen en
   formato YOLO, listos para usar).
3. **Usar un modelo de terceros ya entrenado, sin fine-tuning** —
   descartado como único camino: es más rápido de integrar, pero no deja
   nada de trabajo propio de ajuste/evaluación que defender ante un jurado.

Se elige la opción 2.

## Decisiones ya tomadas

- **Clases a detectar:** pistola y cuchillo como mínimo; se amplía a rifle
  si el dataset elegido lo incluye sin costo adicional de curación.
- **Modelo base:** una variante "nano/small" de YOLO (YOLOv8n o YOLOv11n),
  elegida para poder correr razonablemente en CPU si el PC no tiene GPU.
- **Dataset:** partir de un dataset público en formato YOLO (Roboflow
  Universe, licencia CC BY 4.0) y, si el tiempo lo permite, complementarlo
  con clips propios grabados con la webcam de Ingreso para mejorar la
  generalización al entorno real de la demo.
- **Integración con incidencias:** nuevo tipo de incidencia ("Amenaza")
  que dispara el mismo camino ya existente de evidencia + alerta crítica +
  Telegram — igual patrón que usan hoy sabotaje y pánico.
- **Evaluación:** precisión, recall, F1 y matriz de confusión sobre un
  conjunto de prueba separado del de entrenamiento, repetido en condiciones
  de buena luz vs. poca luz para tener ese eje de comparación en el
  capítulo de resultados.

## Decisiones de arquitectura de ejecución (llamada propia, por precedente del código)

Una revisión del código existente (`camera_service.py`) encontró que ya hay
un patrón establecido para modelos pesados sobre el video: el detector de
pánico (MediaPipe) corre en su **propio QThread** separado de
`CamaraThread`, arrancado de forma serializada (`_programar_arranque_nativo`)
porque arrancar varias librerías nativas en paralelo causó crashes antes.
El detector de amenazas sigue el mismo patrón, por las mismas razones de
estabilidad:

- **Hilo propio**, igual que `DetectorPanicoThread`, no inline dentro del
  loop de captura de `CamaraThread` (ese loop ya está ajustado al límite
  contra lag/staleness; correr YOLO ahí lo rompería).
- **Activo por defecto, con casilla para apagarlo.** El detector de gesto
  de pánico es opt-in (apagado hasta que el usuario marca la casilla)
  precisamente porque un hilo nativo pesado que arranca solo causó crashes
  antes y gasta CPU/RAM de más por defecto (ver comentario en
  `monitoreo_controller.py`, método `__init__`). El detector de amenazas
  corre el mismo riesgo al ser también un modelo pesado. Decisión
  consciente de apartarse de ese precedente: arranca solo (es protección
  central, no debería depender de que alguien lo active a mano), pero se
  agrega una casilla "Desactivar detección de amenazas" como válvula de
  escape si en un equipo sin GPU genera lag perceptible en la demo.
- **Muestreo cada N frames** (no cada frame) para no competir por CPU con
  la cámara en vivo, especialmente sin GPU dedicada. El valor exacto de N
  se ajusta durante la implementación según el costo real del modelo.
- **Arranque serializado**, igual que el detector de pánico, para evitar
  el mismo tipo de crash ya observado con arranques concurrentes.

**Cooldown/anti-flood:** igual patrón que el sabotaje (`enfriamiento_activo`
de 15s) — tras disparar una incidencia de "Amenaza", el detector entra en
enfriamiento por un tiempo similar antes de poder disparar otra, para que
un arma visible por varios segundos/minutos no genere una fila de
incidencia + evidencia + Telegram por cada frame procesado.

**Forma del paquete de evidencia:** foto + video del buffer previo (8s),
igual que sabotaje (no solo una foto como pánico) — una amenaza con arma
merece el mismo contexto forense de "qué pasó justo antes" que un
sabotaje, no el mínimo de pánico.

## Preguntas resueltas

1. **Bloqueo de borrado de evidencia para "Amenaza": sí.** Igual que
   "Pánico" — `02_triggers.sql` se extiende (`trg_RegistroNuevaIncidencia`
   y `trg_BloqueoBorradoEvidencias`, o lógica equivalente) para que
   "Amenaza" también entre en `cam.AlertasPanico` y bloquee el borrado de
   evidencia mientras esté activa. Esto es trabajo de SQL además de los 3
   archivos Python ya mencionados.
2. **Recuadro/etiqueta en vivo en el Centro de Monitoreo: sí.** El
   detector dibuja el recuadro + etiqueta de clase sobre el video cuando
   detecta algo, no solo al disparar la incidencia — da feedback visual
   en tiempo real para la demo/defensa.

## Datasets candidatos (a revisar antes de elegir uno)

Encontrados en Roboflow Universe, formato YOLO, licencia declarada CC BY
4.0 — la documentación de cada proyecto es dispareja, así que hay que
revisar manualmente cantidad de imágenes, clases exactas y calidad del
etiquetado de cada uno antes de descargar:

- https://universe.roboflow.com/allrounder-b/weapon-detection-e6otc-yjol7
- https://universe.roboflow.com/deep-learning-lt4yl/weapon-detection-m7qso-70d2y
- https://universe.roboflow.com/weapon-detection-capstone/weapon-detection-vy7v6
- https://universe.roboflow.com/objectdetection-lf6ng/weapon-detection-g3knt
- https://universe.roboflow.com/ganesh-lbmbj/weapons-detection-xtbsk
- https://universe.roboflow.com/torque-un7fd/weapon-detection-xymx2
- https://universe.roboflow.com/thesis-hmo2v/weapon-detection-ipl7p-mjdlw
- https://universe.roboflow.com/akekykyky/detect-weapon-ifwqf
- https://universe.roboflow.com/weapon-detect-qbsiw/yolo-weapon-detection
- https://universe.roboflow.com/detect-weaponse/weapons-detection-vvgop

Uno de ellos se describe como pistola+cuchillo con ~5,155 imágenes y un
modelo YOLOv11 ya referenciado en su página — buen candidato por tamaño,
pero debe confirmarse al momento de elegir, no asumirse.

## Lo que queda para la siguiente conversación / para quien lo construya

- Elegir el dataset específico de la lista anterior (o combinar varios).
- Confirmar el framework de entrenamiento (ultralytics YOLOv8/v11 vía pip
  es la opción natural dado que el dataset ya viene en ese formato).
- Diseñar el proceso de entrenamiento/validación: división
  train/val/test, aumentos de datos, número de épocas.
- Definir el nombre exacto del nuevo tipo de incidencia y los cambios
  mínimos en `incidencia_model.py`, `incidencia_controller.py` y
  `camera_service.py` para enchufar el detector sin tocar el resto del
  pipeline.
- Protocolo exacto de la prueba de luz: cuántas condiciones, cómo se
  capturan, cuántas imágenes por condición.
