# Prueba manual — cuidado local del radar (Fase 2A)

Todo esto se probó solo con relojes, redes y cámaras simulados. Esta guía es para cuando haya equipos reales. Marca cada casilla
al probarla y anota lo que veas distinto.

## Cambio de IP
- [ ] Cámara IP real registrada **desde el radar** (así guarda su MAC). Apágala o desconéctala: la zona pasa a «sin señal».
- [ ] Reconéctala con **otra IP** (cámbiala en el router por DHCP o a mano). En menos de ~1–2 minutos la bitácora dice
      «[CAMARA] … cambió de IP: a → b» y el video vuelve solo. La bitácora **no** muestra la clave.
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
