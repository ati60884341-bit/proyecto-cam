# Prueba manual de la fusión (main + master)

Lo que **no** pude verificar sin tu equipo (cámaras, micrófono, SQL Server con tus datos, pantalla). Marca cada paso.

## 0. Antes de abrir
1. `pip install -r requirements.txt` (ahora usa **PySide6**, no PyQt6; también `fastapi`, `uvicorn`, `pyjwt`).
2. En SSMS, sobre tu base `bd_cam_seguridad` (todas son seguras de volver a correr): si no lo habías hecho, `db/05` a `db/13` de la
   rama anterior y luego **`db/14_alter_amenaza.sql`**, `db/15_auditoria_comandos.sql`, `db/16_alias_zonas.sql` y
   `db/17_camaras_perfil.sql`. (Los de master se **renumeraron**: el 05→14, 06→15, 07→16 y 08→17.)
3. `python app/main.py`.

## 1. La interfaz animada (main)
- [ ] Splash, login (incluido el login por QR) e **Inicio** animado se ven como antes; la barra lateral aparece al entrar.
- [ ] Centro de monitoreo: cada cámara en su recuadro con su número; grupos por DVR/NVR; Ocultar / Mostrar.
- [ ] Mapa del lugar, Búsqueda de personas, línea virtual e IA de personas (la casilla en la vista ampliada).
- [ ] Manuales y Alertas al celular abren.

## 2. Radar (animado + motor por capas)
- [ ] «Radar de cámaras» → Opciones → marca **Modo demostración**: aparecen 15 equipos (cámaras fijas y PTZ, NVR de 16 canales, DVR
      de 8) con su icono y su motivo. Dar usuario `admin` y clave `demo1234` completa la tarjeta; una clave mala dice «incorrectos».
- [ ] Sin demostración y con una cámara real: marca, modelo y tipo, o el motivo de lo que no se supo. «Agregar como cámara» precarga el
      formulario de Cámaras. Con un usuario que **no** es Administrador el radar no escanea.

## 3. Jarvis + voz de main
- [ ] Manos libres: «jarvis, acerca el patio», calibrar «jarvis», silencio, tarjeta amarilla para lo que pide confirmación.
- [ ] Botón redondo (mantener apretado): «camara 1 acerca» o «acerca la camara 1» funciona **sin** decir «jarvis».
- [ ] Una cámara con PTZ: «ve al preset 2 del patio», «guarda el preset 2 del patio». Una fija responde que no se mueve.
- [ ] Imou (con `CAM_IMOU_APP_ID` / `CAM_IMOU_APP_SECRET`): «enciende la luz del patio», «sigue a la persona en el patio». La sirena
      y la privacidad **piden confirmación**.
- [ ] Alerta silenciosa de personas: avisa por la voz de Jarvis (si lo silencias, solo pantalla).

## 4. Pilar 1 y Telegram
- [ ] Detección de amenazas activa por defecto y la casilla para apagarla; al detectar, incidencia `Amenaza` con evidencia.
- [ ] Telegram: prueba y envío de evidencia con confirmación.

## Lo que sé que queda pendiente
- No probé con cámaras reales, micrófono ni la app Android (Flutter); la API móvil se prueba con `tests/test_api_service.py`.
- `tests/test_tipo_simulacro.py` se salta si tu base no tiene corrido `db/13_tipo_simulacro.sql`.
- El cierre de algunos scripts de main termina con un código de error de Windows (también en el `main` original); `tests/test_scripts_de_main.py` lo tolera solo si el script dijo OK.
