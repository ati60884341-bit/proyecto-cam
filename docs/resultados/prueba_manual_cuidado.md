# Prueba manual — cuidado local del radar (Fase 2A)

Todo esto se probó solo con relojes, redes y cámaras simulados. Esta guía es para cuando haya equipos reales. Marca cada casilla
al probarla y anota lo que veas distinto.

## Cambio de IP
- [ ] Cámara IP real registrada **desde el radar** (así guarda su MAC). Apágala o desconéctala: la zona pasa a «sin señal».
- [ ] Reconéctala con **otra IP** (cámbiala en el router por DHCP o a mano). En menos de ~1–2 minutos aparece la pregunta «Cambio de IP»; al aceptar, la bitácora dice
      «[CAMARA] … cambió de IP: a → b» y el video vuelve solo. Si dices que no, no cambia nada y no vuelve a preguntar por esa IP. La bitácora **no** muestra la clave.
- [ ] Apágala y enciéndela **con la misma IP**: no aparece ningún aviso de cambio y no se reinicia nada.
- [ ] Con varias cámaras caídas a la vez: se busca de a una y nunca más de una vez por minuto por cámara.
- [ ] Una webcam USB que se desconecta no dispara ninguna búsqueda.

## Hora de la cámara (pestaña Radar → tarjeta → «Revisar hora y seguridad»)
- [ ] Sin usuario y clave: dice «Falta usuario y clave para leer la hora.» y muestra la auditoría.
- [ ] Con usuario y clave correctos y la cámara en hora: «en hora (±N s de internet)».
- [ ] Desajusta la hora de la cámara más de 5 s: la tarjeta dice «difiere N s de internet», la bitácora lo registra y aparece **Corregir hora**.
- [ ] «Corregir hora» (con clave escrita en Opciones): la hora de la cámara queda en orden y la bitácora dice «hora corregida».
- [ ] Sin internet (desconecta el equipo de internet, no de la red de cámaras): la revisión usa el reloj de la PC y lo dice;
      **no** aparece «Corregir hora»; si se fuerza, explica que sin internet no hay referencia verificada.
- [ ] Cambia a propósito el reloj de esta PC más de 5 s: con internet, la bitácora avisa que el reloj de la PC difiere.
- [ ] Clave incorrecta: mensaje claro, sin mostrar la clave.

## Auditoría pasiva (no necesita clave)
- [ ] Equipo con **Telnet** abierto (puerto 23): hallazgo grave.
- [ ] Equipo con **FTP** (21): hallazgo medio.
- [ ] Cámara cuyo **RTSP entrega video sin pedir clave**: hallazgo grave.
- [ ] Equipo con administración **solo por HTTP** (sin 443): hallazgo bajo. Con HTTPS disponible no aparece.
- [ ] Cámara cuyo **ONVIF responde sin clave**: hallazgo informativo.
- [ ] Un equipo bien configurado: «Sin hallazgos de seguridad.»
- [ ] Modo demostración: el botón no toca la red y lo dice.

## Jarvis
- [ ] «corrige la hora de la cámara», «audita la red», «revisa la seguridad de la cámara»: responde que eso se hace a mano y no ejecuta nada.
- [ ] «¿qué hora es?», «revisa las cámaras» y «acerca el patio» siguen funcionando como siempre.

## Catálogo firmado y avisos de firmware (Fase 2B)
- [ ] Mantenedor: `generar-clave`, pegar la pública en `app/deteccion/datos/clave_publica_catalogo.txt`, firmar y subir `catalogo/catalogo_huellas.json` y su `.sig` a `main`.
- [ ] Sin clave pública configurada (archivo vacío): el radar dice que la actualización está desactivada y no descarga nada.
- [ ] Abrir el radar con internet y el catálogo publicado igual al incluido: dice «ya está al día».
- [ ] Publicar una versión mayor (firmada): al abrir el radar o pulsar «Actualizar catálogo» dice «actualizado a la versión N» y la bitácora lo registra; un nuevo escaneo ya usa el catálogo nuevo.
- [ ] Alterar un solo byte del JSON publicado (sin volver a firmar): se rechaza («firma no válida») y se sigue con el catálogo anterior.
- [ ] Publicar una versión menor o igual (firmada): «al día», sin cambios.
- [ ] Sin internet: «no se pudo consultar; se usa el guardado» y el radar escanea igual.
- [ ] Un aviso de firmware (con su fuente) para una marca que tengas: una cámara con firmware igual o menor muestra «Posible vulnerabilidad conocida (sugerencia, no certeza)» con el enlace; con firmware mayor no muestra nada.
- [ ] Esa misma cámara sin usuario y clave: «Firmware: no se pudo evaluar (falta usuario y clave)».
- [ ] Una marca sin avisos en el catálogo no muestra ninguna línea de firmware.
- [ ] Construir el instalador (`pyinstaller CAM.spec`), instalarlo y comprobar que el radar escanea (el catálogo incluido viaja dentro del `.exe`).
