# Evaluación de Jarvis con audio (voz → reconocimiento → acción)

Fecha: 2026-11-28

> **Límites**: el audio es **voz sintética** de Windows (Helena en español; Zira pronuncia «jarvis» en inglés), **no es tu voz ni tu micrófono**: es más limpio y regular que una voz real, así que las cifras son **optimistas** frente al uso real. El reconocedor es el de la app (Google, es-PE) y necesita internet; el ruido es blanco, no el de una habitación. Los guiones los redactó quien construyó el sistema. Mide lo **ejecutado de verdad**, no solo las palabras reconocidas. **Ojo**: los turnos que esperan «nada» (proponer una confirmación, cancelarla, abrir una pregunta) no pueden fallar en la tabla general, aunque se haya oído mal; por eso se da aparte la tabla de los turnos que debían ejecutar algo.

## Resultado por condición y voz (turnos de todos los guiones)

Correcta: se ejecutó exactamente lo pedido. **Errónea**: se ejecutó otra cosa (peor que no entender). No entendida: no se ejecutó lo pedido.

| Condición | Voz | Correctas | Erróneas | No entendidas |
|---|---|---|---|---|
| limpio | en | 13 | 0 | 1 |
| limpio | es | 14 | 0 | 0 |
| SNR10 | en | 13 | 0 | 1 |
| SNR10 | es | 14 | 0 | 0 |
| SNR5 | en | 13 | 0 | 1 |
| SNR5 | es | 10 | 0 | 4 |

## Solo los turnos que debían ejecutar algo

Sin los turnos que esperan «nada»: aquí un mal reconocimiento sí cuenta como no entendido.

| Condición | Voz | Correctas | Erróneas | No entendidas |
|---|---|---|---|---|
| limpio | en | 8 | 0 | 1 |
| limpio | es | 9 | 0 | 0 |
| SNR10 | en | 8 | 0 | 1 |
| SNR10 | es | 9 | 0 | 0 |
| SNR5 | en | 8 | 0 | 1 |
| SNR5 | es | 5 | 0 | 4 |

## Detalle

| Guion | Voz | Condición | Dije | Oyó | Se ejecutó | Resultado |
|---|---|---|---|---|---|---|
| comando | es | limpio | jarvis acerca la cámara del patio | jarvis acerca la cámara del patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| comando | es | limpio | hola jarvis toma una foto del ingreso | Hola jarvis toma una foto del ingreso | ('capturar', 'Ingreso') | correcto |
| comando | es | limpio | jarvis mueve la cámara del pasillo a la derecha | jarvis mueve la cámara del pasillo a la derecha | ('mover', 'Pasillo', 'derecha') | correcto |
| comando | es | SNR10 | jarvis acerca la cámara del patio | jarvis acerca la cámara del patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| comando | es | SNR10 | hola jarvis toma una foto del ingreso | Hola jarvis toma una foto del ingreso | ('capturar', 'Ingreso') | correcto |
| comando | es | SNR10 | jarvis mueve la cámara del pasillo a la derecha | jarvis mueve la cámara del pasillo a la derecha | ('mover', 'Pasillo', 'derecha') | correcto |
| comando | es | SNR5 | jarvis acerca la cámara del patio | ya Hardy acerca la cámara del patio | — | no_entendido |
| comando | es | SNR5 | hola jarvis toma una foto del ingreso | Hola Ya Hardy toma una foto del ingreso | — | no_entendido |
| comando | es | SNR5 | jarvis mueve la cámara del pasillo a la derecha | ya Hardy mueve la cámara del pasillo a la derecha | ('mover', 'Pasillo', 'derecha') | correcto |
| comando | en | limpio | jarvis acerca la cámara del patio | Charles acerca la cámara del patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| comando | en | limpio | hola jarvis toma una foto del ingreso | Hola Charles toma una foto del ingreso | ('capturar', 'Ingreso') | correcto |
| comando | en | limpio | jarvis mueve la cámara del pasillo a la derecha | Charles mueve la cámara del pasillo a la derecha | ('mover', 'Pasillo', 'derecha') | correcto |
| comando | en | SNR10 | jarvis acerca la cámara del patio | Charles acerca la cámara del patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| comando | en | SNR10 | hola jarvis toma una foto del ingreso | Hola Charles toma una foto del ingreso | ('capturar', 'Ingreso') | correcto |
| comando | en | SNR10 | jarvis mueve la cámara del pasillo a la derecha | Charles mueve la cámara del pasillo a la derecha | ('mover', 'Pasillo', 'derecha') | correcto |
| comando | en | SNR5 | jarvis acerca la cámara del patio | Charles acerca la cámara del patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| comando | en | SNR5 | hola jarvis toma una foto del ingreso | Hola Charles toma una foto del ingreso | ('capturar', 'Ingreso') | correcto |
| comando | en | SNR5 | jarvis mueve la cámara del pasillo a la derecha | Charles mueve la cámara del pasillo a la derecha | ('mover', 'Pasillo', 'derecha') | correcto |
| confirmar | es | limpio | jarvis apaga la detección de amenazas | jarvis apaga la detección de amenazas | — | correcto |
| confirmar | es | limpio | jarvis sí | jarvis sí | ('amenaza', False) | correcto |
| confirmar | es | SNR10 | jarvis apaga la detección de amenazas | jarvis apaga la detección de amenazas | — | correcto |
| confirmar | es | SNR10 | jarvis sí | jarvis sí | ('amenaza', False) | correcto |
| confirmar | es | SNR5 | jarvis apaga la detección de amenazas | ya Hardy apaga la detección de amenazas | — | correcto |
| confirmar | es | SNR5 | jarvis sí | jarvis | — | no_entendido |
| confirmar | en | limpio | jarvis apaga la detección de amenazas | Charles apaga la detección de amenazas | — | correcto |
| confirmar | en | limpio | jarvis sí | Charles | ('amenaza', False) | correcto |
| confirmar | en | SNR10 | jarvis apaga la detección de amenazas | Charles apaga la detección de amenazas | — | correcto |
| confirmar | en | SNR10 | jarvis sí | Charles | ('amenaza', False) | correcto |
| confirmar | en | SNR5 | jarvis apaga la detección de amenazas | Charles apaga la detección de amenazas | — | correcto |
| confirmar | en | SNR5 | jarvis sí | Charles | ('amenaza', False) | correcto |
| cancelar | es | limpio | jarvis apaga la detección de amenazas | jarvis apaga la detección de amenazas | — | correcto |
| cancelar | es | limpio | jarvis no | jarvis no | — | correcto |
| cancelar | es | SNR10 | jarvis apaga la detección de amenazas | jarvis apaga la detección de amenazas | — | correcto |
| cancelar | es | SNR10 | jarvis no | jarvis | — | correcto |
| cancelar | es | SNR5 | jarvis apaga la detección de amenazas | ya Hardy apaga la detección de amenazas | — | correcto |
| cancelar | es | SNR5 | jarvis no | jarvis | — | correcto |
| cancelar | en | limpio | jarvis apaga la detección de amenazas | Charles apaga la detección de amenazas | — | correcto |
| cancelar | en | limpio | jarvis no | Charles | — | correcto |
| cancelar | en | SNR10 | jarvis apaga la detección de amenazas | Charles apaga la detección de amenazas | — | correcto |
| cancelar | en | SNR10 | jarvis no | Charles | — | correcto |
| cancelar | en | SNR5 | jarvis apaga la detección de amenazas | Charles apaga la detección de amenazas | — | correcto |
| cancelar | en | SNR5 | jarvis no | Charles | — | correcto |
| aclaracion | es | limpio | jarvis acerca | jarvis acerca | — | correcto |
| aclaracion | es | limpio | patio | patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| aclaracion | es | SNR10 | jarvis acerca | jarvis acerca | — | correcto |
| aclaracion | es | SNR10 | patio | patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| aclaracion | es | SNR5 | jarvis acerca | jarvis acerca | — | correcto |
| aclaracion | es | SNR5 | patio | patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| aclaracion | en | limpio | jarvis acerca | Charles aserca | — | correcto |
| aclaracion | en | limpio | patio | patio | — | no_entendido |
| aclaracion | en | SNR10 | jarvis acerca | Charles aserca | — | correcto |
| aclaracion | en | SNR10 | patio | patio | — | no_entendido |
| aclaracion | en | SNR5 | jarvis acerca | Charles aserca | — | correcto |
| aclaracion | en | SNR5 | patio | patio | — | no_entendido |
| sugerencia | es | limpio | jarvis ¿qué me recomiendas? | jarvis Qué me recomiendas | — | correcto |
| sugerencia | es | limpio | jarvis sí | jarvis sí | ('abrir_pantalla', 'incidencias', {'zona': 'Patio', 'solo_sin_atender': True}); ('ampliar', 'Patio') | correcto |
| sugerencia | es | SNR10 | jarvis ¿qué me recomiendas? | jarvis Qué me recomiendas | — | correcto |
| sugerencia | es | SNR10 | jarvis sí | jarvis sí | ('abrir_pantalla', 'incidencias', {'zona': 'Patio', 'solo_sin_atender': True}); ('ampliar', 'Patio') | correcto |
| sugerencia | es | SNR5 | jarvis ¿qué me recomiendas? | ya Hardy Qué me recomiendas | — | correcto |
| sugerencia | es | SNR5 | jarvis sí | jarvis | — | no_entendido |
| sugerencia | en | limpio | jarvis ¿qué me recomiendas? | Charles Qué me recomiendas | — | correcto |
| sugerencia | en | limpio | jarvis sí | Charles | ('abrir_pantalla', 'incidencias', {'zona': 'Patio', 'solo_sin_atender': True}); ('ampliar', 'Patio') | correcto |
| sugerencia | en | SNR10 | jarvis ¿qué me recomiendas? | Charles Qué me recomiendas | — | correcto |
| sugerencia | en | SNR10 | jarvis sí | Charles | ('abrir_pantalla', 'incidencias', {'zona': 'Patio', 'solo_sin_atender': True}); ('ampliar', 'Patio') | correcto |
| sugerencia | en | SNR5 | jarvis ¿qué me recomiendas? | Charles Qué me recomiendas | — | correcto |
| sugerencia | en | SNR5 | jarvis sí | Charles | ('abrir_pantalla', 'incidencias', {'zona': 'Patio', 'solo_sin_atender': True}); ('ampliar', 'Patio') | correcto |
| contexto | es | limpio | jarvis acerca el patio | jarvis acerca el patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | es | limpio | jarvis acércalo más | jarvis acércalo más | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | es | SNR10 | jarvis acerca el patio | jarvis acerca el patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | es | SNR10 | jarvis acércalo más | jarvis acércalo más | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | es | SNR5 | jarvis acerca el patio | ya Hardy acerca el patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | es | SNR5 | jarvis acércalo más | ya Hardy acércalo más | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | en | limpio | jarvis acerca el patio | Charles acerca el patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | en | limpio | jarvis acércalo más | Charles acércalo más | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | en | SNR10 | jarvis acerca el patio | Charles acerca el patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | en | SNR10 | jarvis acércalo más | Charles acércalo más | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | en | SNR5 | jarvis acerca el patio | Charles acerca el patio | ('zoom', 'Patio', 'zoom_in') | correcto |
| contexto | en | SNR5 | jarvis acércalo más | Charles acércalo más | ('zoom', 'Patio', 'zoom_in') | correcto |
| silencio | es | limpio | jarvis silencio | jarvis silencio | ('silenciar', True) | correcto |
| silencio | es | SNR10 | jarvis silencio | jarvis silencio | ('silenciar', True) | correcto |
| silencio | es | SNR5 | jarvis silencio | jarvis silencio | ('silenciar', True) | correcto |
| silencio | en | limpio | jarvis silencio | Charles silencio | ('silenciar', True) | correcto |
| silencio | en | SNR10 | jarvis silencio | Charles silencio | ('silenciar', True) | correcto |
| silencio | en | SNR5 | jarvis silencio | Charles silencio | ('silenciar', True) | correcto |
